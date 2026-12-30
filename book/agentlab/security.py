"""Agent security engineering: delegated identity, a declarative policy engine, a tool gateway,
a tamper-evident audit log, and pinned tool manifests.

Design rules:
- The agent has no privileges of its own. It acts on behalf of a principal, with a short-lived, scoped token.
- Every tool call goes through the gateway. The gateway, not the model and not the prompt, decides.
- Default deny. A call is allowed only if a rule allows it and no rule denies it.
- Consequential actions can require a human approval; the decision says so explicitly.
- Every decision is written to an append-only, hash-chained log.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal

from .tools import Tool, ToolRegistry, current_idempotency_key

Effect = Literal["allow", "deny", "approve"]


# ---------- Identity ----------

@dataclass(frozen=True)
class Principal:
    id: str
    roles: frozenset[str]
    tenant: str = "joedayz"


@dataclass(frozen=True)
class Token:
    principal: Principal
    scopes: frozenset[str]              # tool names this session may call
    expires_at: float
    session_id: str
    signature: str = ""


class TokenIssuer:
    """Issues short-lived, scoped, signed tokens. The secret stays in the issuer, never in the agent or the prompt."""

    def __init__(self, secret: bytes | None = None, ttl_seconds: int = 900):
        self._secret = secret or secrets.token_bytes(32)
        self.ttl = ttl_seconds

    def _sign(self, principal: Principal, scopes: frozenset[str], expires_at: float, session_id: str) -> str:
        payload = json.dumps([principal.id, sorted(principal.roles), principal.tenant, sorted(scopes), expires_at,
                              session_id]).encode()
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def issue(self, principal: Principal, scopes: set[str], session_id: str | None = None,
              now: float | None = None) -> Token:
        now = time.time() if now is None else now
        session_id = session_id or secrets.token_hex(8)
        scopes = frozenset(scopes)
        expires = now + self.ttl
        return Token(principal, scopes, expires, session_id, self._sign(principal, scopes, expires, session_id))

    def verify(self, token: Token, now: float | None = None) -> str | None:
        """Return None if valid, or the reason it is not."""
        now = time.time() if now is None else now
        expected = self._sign(token.principal, token.scopes, token.expires_at, token.session_id)
        if not hmac.compare_digest(expected, token.signature):
            return "invalid token signature"
        if now >= token.expires_at:
            return "token expired"
        return None


# ---------- Policy engine ----------

@dataclass
class Request:
    principal: Principal
    tool: Tool
    arguments: dict[str, Any]
    context: dict[str, Any] = field(default_factory=dict)   # e.g. resource attributes looked up by the gateway


@dataclass
class Decision:
    effect: Effect
    rule: str
    reason: str


@dataclass
class Rule:
    """A declarative rule. All conditions must hold for the rule to match.

    tools        tool names, or ["*"]
    roles        the principal must have one of these roles (empty: any)
    side_effects tool side effects this rule covers (empty: any)
    when         list of conditions: {"attr": "context.owner", "op": "eq", "value": "$principal.id"}
                 ops: eq, ne, gt, gte, lt, lte, in, matches
    """
    id: str
    effect: Effect
    reason: str
    tools: list[str] = field(default_factory=lambda: ["*"])
    roles: list[str] = field(default_factory=list)
    side_effects: list[str] = field(default_factory=list)
    when: list[dict] = field(default_factory=list)

    def matches(self, req: Request) -> bool:
        if self.tools != ["*"] and req.tool.name not in self.tools:
            return False
        if self.roles and not (set(self.roles) & req.principal.roles):
            return False
        if self.side_effects and req.tool.side_effect not in self.side_effects:
            return False
        return all(_condition(c, req) for c in self.when)


def _resolve(path: str, req: Request) -> Any:
    if isinstance(path, str) and path.startswith("$principal."):
        return getattr(req.principal, path.split(".", 1)[1])
    if not isinstance(path, str) or "." not in path:
        return path
    root, _, key = path.partition(".")
    source = {"args": req.arguments, "context": req.context}.get(root)
    return source.get(key) if source is not None else path


def _condition(c: dict, req: Request) -> bool:
    left, right = _resolve(c["attr"], req), _resolve(c["value"], req) if isinstance(c.get("value"), str) else c.get("value")
    op = c["op"]
    try:
        if op == "eq":
            return left == right
        if op == "ne":
            return left != right
        if op == "in":
            return left in right
        if op == "matches":
            return bool(re.search(right, str(left), re.I))
        left_n, right_n = float(left), float(right)
        return {"gt": left_n > right_n, "gte": left_n >= right_n, "lt": left_n < right_n, "lte": left_n <= right_n}[op]
    except (TypeError, ValueError, KeyError):
        return False          # a condition that cannot be evaluated never grants anything


class PolicyEngine:
    """Deny rules win over approval rules, which win over allow rules. No matching allow means deny."""

    def __init__(self, rules: list[Rule]):
        self.rules = rules

    @classmethod
    def from_file(cls, path: Path) -> "PolicyEngine":
        return cls([Rule(**r) for r in json.loads(path.read_text())["rules"]])

    def decide(self, req: Request) -> Decision:
        matched = [r for r in self.rules if r.matches(req)]
        for effect in ("deny", "approve", "allow"):
            for r in matched:
                if r.effect == effect:
                    return Decision(effect, r.id, r.reason)
        return Decision("deny", "default-deny", "no rule allows this call")


# ---------- Audit log ----------

class AuditLog:
    """Append-only JSON lines. Each record includes the hash of the previous one, so edits are detectable."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str:
        if not self.path.exists() or not self.path.read_text().strip():
            return "0" * 64
        return json.loads(self.path.read_text().strip().splitlines()[-1])["hash"]

    def append(self, record: dict) -> dict:
        body = {**record, "ts": time.time(), "prev": self._last_hash()}
        body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        with self.path.open("a") as f:
            f.write(json.dumps(body, default=str) + "\n")
        return body

    def verify(self) -> tuple[bool, int | None]:
        """Return (intact, index of the first broken record)."""
        prev = "0" * 64
        lines = self.path.read_text().strip().splitlines() if self.path.exists() else []
        for i, line in enumerate(lines):
            body = json.loads(line)
            stored = body.pop("hash")
            if body["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest() != stored:
                return False, i
            prev = stored
        return True, None

    def records(self) -> list[dict]:
        return [json.loads(l) for l in self.path.read_text().strip().splitlines()] if self.path.exists() else []


# ---------- Tool gateway ----------

@dataclass
class PendingApproval:
    id: str
    tool: str
    arguments: dict
    principal: str
    reason: str
    roles: tuple[str, ...] = ()
    session: str = ""


class ToolGateway:
    """The only path from the agent to the tools. Verifies the token, looks up resource attributes,
    asks the policy engine, records the decision, and executes only what is allowed."""

    def __init__(self, tools: ToolRegistry, policy: PolicyEngine, issuer: TokenIssuer, audit: AuditLog,
                 resolvers: dict[str, Callable[[dict], dict]] | None = None, approvals=None):
        self.tools, self.policy, self.issuer, self.audit = tools, policy, issuer, audit
        self.resolvers = resolvers or {}          # tool name -> function(arguments) -> resource attributes
        # Pending approvals: a dict by default; chapter 28 passes a durable store with the same interface.
        self.pending = approvals if approvals is not None else {}

    def call(self, token: Token, name: str, arguments: dict) -> dict:
        record = {"session": token.session_id, "principal": token.principal.id, "tool": name, "arguments": arguments}
        problem = self.issuer.verify(token)
        if problem is None and name not in token.scopes:
            problem = f"tool '{name}' is outside this session's scopes"
        tool = self.tools.get(name)
        if problem is None and tool is None:
            problem = f"unknown tool: {name}"
        if problem:
            self.audit.append({**record, "effect": "deny", "rule": "token", "reason": problem})
            return {"ok": False, "error": problem}

        context = self.resolvers.get(name, lambda a: {})(arguments)
        decision = self.policy.decide(Request(token.principal, tool, arguments, context))
        self.audit.append({**record, "effect": decision.effect, "rule": decision.rule, "reason": decision.reason})
        if decision.effect == "deny":
            return {"ok": False, "error": f"denied by policy: {decision.reason}"}
        if decision.effect == "approve":
            key = current_idempotency_key()      # a retried step must not queue a second approval
            approval_id = hashlib.sha256(key.encode()).hexdigest()[:8] if key else secrets.token_hex(4)
            approval = PendingApproval(approval_id, name, arguments, token.principal.id, decision.reason,
                                       tuple(sorted(token.principal.roles)), token.session_id)
            self.pending[approval.id] = approval
            return {"ok": False, "pending_approval": approval.id,
                    "error": f"needs human approval ({decision.reason}); request {approval.id} was created"}
        return tool.invoke(arguments)

    def registry_for(self, token: Token) -> ToolRegistry:
        """A registry for the agent loop: only the tools in the token's scopes, every call through the gateway."""
        return _GatedRegistry([t for t in self.tools if t.name in token.scopes], self, token)


class _GatedRegistry(ToolRegistry):
    """The model sees only in-scope tools. Arguments are validated by the tool contract, then the gateway decides."""

    def __init__(self, tools: list[Tool], gateway: ToolGateway, token: Token):
        super().__init__(tools)
        self._gateway, self._token = gateway, token

    def invoke(self, name: str, arguments: dict) -> dict:
        from pydantic import ValidationError

        tool = self.get(name)
        if tool is None:                                    # unknown or out of scope: still logged by the gateway
            return self._gateway.call(self._token, name, arguments)
        try:
            validated = tool.args_model.model_validate(arguments).model_dump()
        except ValidationError:
            return tool.invoke(arguments)                   # returns the validation error, nothing runs
        return self._gateway.call(self._token, name, validated)


# ---------- Tool manifests: pinning against tool poisoning and rug pulls ----------

def manifest_entry(name: str, description: str, parameters: dict) -> dict:
    canonical = json.dumps({"name": name, "description": description, "parameters": parameters}, sort_keys=True)
    return {"name": name, "sha256": hashlib.sha256(canonical.encode()).hexdigest()}


def pin(tools: list[dict]) -> dict[str, str]:
    """tools: [{"name", "description", "parameters"}] as listed by a server (MCP or other)."""
    return {e["name"]: e["sha256"] for e in (manifest_entry(t["name"], t["description"], t["parameters"]) for t in tools)}


def verify_manifest(pinned: dict[str, str], listed: list[dict], scan: Callable[[str], bool]) -> tuple[list[dict], list[str]]:
    """Return (tools that may be used, problems). A tool is usable only if it is pinned, unchanged, and clean."""
    usable, problems = [], []
    for t in listed:
        entry = manifest_entry(t["name"], t["description"], t["parameters"])
        if t["name"] not in pinned:
            problems.append(f"{t['name']}: not in the approved manifest")
        elif pinned[t["name"]] != entry["sha256"]:
            problems.append(f"{t['name']}: definition changed since it was approved")
        elif scan(t["description"]) or any(scan(str(p.get("description", "")))
                                           for p in t["parameters"].get("properties", {}).values()):
            problems.append(f"{t['name']}: description contains instructions")
        else:
            usable.append(t)
    return usable, problems
