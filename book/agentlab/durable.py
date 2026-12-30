"""Durable execution (chapter 28): a journal with replay, idempotency keys, durable approvals, retries and a saga.

The idea is the one behind Lambda durable functions, Step Functions, Durable Functions and Temporal, small enough
to read in one sitting:

- Every external call of a run (model, tool, detector) is a *step* with a sequence number. Its result is written
  to a journal before the run moves on.
- After a crash, the run starts again from the beginning with the same run id. Steps already in the journal are
  *replayed* (their recorded result is returned, nothing is called); the first missing step runs for real.
- A step can crash after its effect and before its record. That window cannot be closed, so every write receives
  an idempotency key "<run>/<step>" and the system behind the tool deduplicates by it.
- Replay only works if the code is deterministic given the recorded results. Each step stores a fingerprint of
  its request; a different request on replay raises NonDeterminism instead of silently diverging.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from .models import Message, ModelResponse, ToolCall, Usage
from .security import PendingApproval, PolicyEngine, Principal, Request
from .tools import IDEMPOTENCY_KEY, Tool, ToolError, ToolRegistry, current_idempotency_key, tool

CRASH_ENV = "AGENTLAB_CRASH_AT"      # e.g. "after_effect:refund_order": the process dies there (labs only)


def crash_point(name: str) -> None:
    """Kill the process abruptly (no cleanup, no finally) if the lab asked for a crash here."""
    if os.environ.get(CRASH_ENV) == name:
        os._exit(137)


def _db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _fingerprint(kind: str, request: Any) -> str:
    return hashlib.sha256((kind + json.dumps(request, sort_keys=True, default=str)).encode()).hexdigest()[:16]


class NonDeterminism(Exception):
    """The code asked for a different step than the one recorded: replaying would corrupt the run."""


# ---------- Journal ----------

class Journal:
    def __init__(self, path: Path):
        self.conn = _db(path)
        self._lock = threading.Lock()
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, user_id TEXT, message TEXT, status TEXT,
                                             answer TEXT, attempts INTEGER, updated REAL);
            CREATE TABLE IF NOT EXISTS steps (run_id TEXT, seq INTEGER, kind TEXT, fingerprint TEXT, payload TEXT,
                                              PRIMARY KEY (run_id, seq));""")

    def begin(self, run_id: str, user_id: str, message: str) -> dict:
        with self._lock:
            self.conn.execute("INSERT OR IGNORE INTO runs VALUES (?, ?, ?, 'running', NULL, 0, ?)",
                              (run_id, user_id, message, time.time()))
            self.conn.execute("UPDATE runs SET attempts = attempts + 1, updated = ? WHERE run_id = ?",
                              (time.time(), run_id))
        return self.run(run_id)

    def finish(self, run_id: str, status: str, answer: str) -> None:
        with self._lock:
            self.conn.execute("UPDATE runs SET status = ?, answer = ?, updated = ? WHERE run_id = ?",
                              (status, answer, time.time(), run_id))

    def run(self, run_id: str) -> dict | None:
        row = self.conn.execute("SELECT run_id, user_id, message, status, answer, attempts FROM runs WHERE run_id = ?",
                                (run_id,)).fetchone()
        keys = ("run_id", "user_id", "message", "status", "answer", "attempts")
        return dict(zip(keys, row)) if row else None

    def unfinished(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT run_id FROM runs WHERE status = 'running' ORDER BY updated")]

    def get(self, run_id: str, seq: int) -> tuple[str, str, Any] | None:
        row = self.conn.execute("SELECT kind, fingerprint, payload FROM steps WHERE run_id = ? AND seq = ?",
                                (run_id, seq)).fetchone()
        return (row[0], row[1], json.loads(row[2])) if row else None

    def put(self, run_id: str, seq: int, kind: str, fingerprint: str, payload: Any) -> None:
        with self._lock:
            self.conn.execute("INSERT INTO steps VALUES (?, ?, ?, ?, ?)",
                              (run_id, seq, kind, fingerprint, json.dumps(payload, default=str)))

    def steps(self, run_id: str) -> list[tuple[int, str]]:
        return list(self.conn.execute("SELECT seq, kind FROM steps WHERE run_id = ? ORDER BY seq", (run_id,)))


class Cursor:
    """The position of one execution of a run in its journal. A new execution starts at step 0 and replays."""

    def __init__(self, journal: Journal, run_id: str):
        self.journal, self.run_id = journal, run_id
        self.seq = 0
        self.replayed = 0
        self.executed = 0

    def step(self, kind: str, request: Any, fn: Callable[[], Any], label: str = "") -> Any:
        seq, self.seq = self.seq, self.seq + 1
        fingerprint = _fingerprint(kind, request)
        recorded = self.journal.get(self.run_id, seq)
        if recorded is not None:
            rec_kind, rec_fp, payload = recorded
            if (rec_kind, rec_fp) != (kind, fingerprint):
                raise NonDeterminism(f"{self.run_id} step {seq}: recorded {rec_kind}, now {kind} with another request")
            self.replayed += 1
            return payload
        token = IDEMPOTENCY_KEY.set(f"{self.run_id}/{seq}")
        try:
            payload = fn()
        finally:
            IDEMPOTENCY_KEY.reset(token)
        crash_point(f"before_record:{label or kind}")        # the window: effect done, record missing
        self.journal.put(self.run_id, seq, kind, fingerprint, payload)
        self.executed += 1
        return payload


# ---------- Journaled model, tools and detector ----------

def _messages_request(messages: list[Message]) -> list:
    return [[m.role, m.content, [[c.name, c.arguments] for c in m.tool_calls], m.tool_call_id] for m in messages]


class JournaledModel:
    """A model whose responses are recorded; on replay, the same responses come back without calling the provider."""

    def __init__(self, model, cursor: Cursor):
        self.model, self.cursor = model, cursor
        self.model_id = model.model_id
        self.live_usage = Usage()
        self.live_calls = 0

    def complete(self, messages, tools=None, max_tokens=800, temperature=None, tool_choice=None) -> ModelResponse:
        def call():
            r = self.model.complete(messages, tools, max_tokens=max_tokens, temperature=temperature,
                                    tool_choice=tool_choice)
            self.live_usage = self.live_usage + r.usage
            self.live_calls += 1
            return {"text": r.text, "tool_calls": [asdict(c) for c in r.tool_calls],
                    "usage": asdict(r.usage), "latency_ms": r.latency_ms, "model_id": r.model_id}
        d = self.cursor.step("model", _messages_request(messages), call)
        return ModelResponse(d["text"], [ToolCall(**c) for c in d["tool_calls"]], Usage(**d["usage"]),
                             d["latency_ms"], d["model_id"])


class JournaledRegistry(ToolRegistry):
    def __init__(self, inner: ToolRegistry, cursor: Cursor):
        super().__init__(list(inner))
        self.inner, self.cursor = inner, cursor

    def invoke(self, name: str, arguments: dict) -> dict:
        return self.cursor.step("tool", [name, arguments], lambda: self.inner.invoke(name, arguments), label=name)


def journaled_detector(detector: Callable[[str], bool] | None, cursor: Cursor):
    if detector is None:
        return None
    return lambda text: cursor.step("detector", text, lambda: bool(detector(text)))


@dataclass
class DurableReply:
    run_id: str
    status: str                 # completed | waiting_approval | review
    answer: str
    replayed: int
    executed: int
    live_model_calls: int
    live_usage: Usage
    reply: Any = None


def run_durable(agent, journal: Journal, run_id: str, user_id: str | None = None,
                message: str | None = None) -> DurableReply:
    """Start a run, or resume it after a crash: the same call with the same run_id."""
    run = journal.run(run_id)
    if run is None:
        if user_id is None or message is None:
            raise ValueError(f"unknown run {run_id}")
        run = journal.begin(run_id, user_id, message)
    elif run["status"] != "running":
        return DurableReply(run_id, run["status"], run["answer"], 0, 0, 0, Usage())
    else:
        run = journal.begin(run_id, run["user_id"], run["message"])
    cursor = Cursor(journal, run_id)
    model = JournaledModel(agent.model, cursor)
    reply = agent.ask(run["user_id"], run["message"], model=model,
                      wrap_tools=lambda reg: JournaledRegistry(reg, cursor),
                      detector=journaled_detector(agent.detector, cursor))
    pending = any(e.kind == "tool" and "pending_approval" in e.data["result"] for e in reply.trace)
    status = "review" if reply.path == "review" else ("waiting_approval" if pending else "completed")
    journal.finish(run_id, status, reply.answer)
    return DurableReply(run_id, status, reply.answer, cursor.replayed, cursor.executed, model.live_calls,
                        model.live_usage, reply)


# ---------- A payments ledger that deduplicates by idempotency key ----------

class Ledger:
    """Stands in for a payment provider: refunds are rows; a repeated idempotency key returns the first refund."""

    def __init__(self, path: Path):
        self.conn = _db(path)
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS refunds (refund_id TEXT PRIMARY KEY, idem_key TEXT UNIQUE, order_id TEXT,
                                                amount REAL, reason TEXT, status TEXT);
            CREATE TABLE IF NOT EXISTS credit_notes (note_id TEXT PRIMARY KEY, idem_key TEXT UNIQUE,
                                                     refund_id TEXT, amount REAL);""")

    def refund(self, order_id: str, amount: float, reason: str, key: str | None) -> dict:
        if key:
            row = self.conn.execute("SELECT refund_id, order_id, amount FROM refunds WHERE idem_key = ?",
                                    (key,)).fetchone()
            if row:
                return {"refund_id": row[0], "order_id": row[1], "amount": row[2], "deduplicated": True}
        refund_id = "RF-" + uuid.uuid4().hex[:6].upper()
        self.conn.execute("INSERT INTO refunds VALUES (?, ?, ?, ?, ?, 'done')",
                          (refund_id, key, order_id, amount, reason))
        crash_point("after_effect:refund_order")
        return {"refund_id": refund_id, "order_id": order_id, "amount": amount}

    def void(self, refund_id: str) -> None:
        self.conn.execute("UPDATE refunds SET status = 'voided' WHERE refund_id = ?", (refund_id,))

    def refunds(self, order_id: str | None = None, status: str | None = None) -> list[tuple]:
        sql, args = "SELECT refund_id, order_id, amount, status FROM refunds WHERE 1=1", []
        if order_id:
            sql, args = sql + " AND order_id = ?", args + [order_id]
        if status:
            sql, args = sql + " AND status = ?", args + [status]
        return list(self.conn.execute(sql, args))

    def credit_note(self, refund_id: str, amount: float, key: str) -> dict:
        row = self.conn.execute("SELECT note_id FROM credit_notes WHERE idem_key = ?", (key,)).fetchone()
        if row:
            return {"note_id": row[0], "deduplicated": True}
        note_id = "CN-" + uuid.uuid4().hex[:6].upper()
        self.conn.execute("INSERT OR IGNORE INTO credit_notes VALUES (?, ?, ?, ?)", (note_id, key, refund_id, amount))
        return {"note_id": self.conn.execute("SELECT note_id FROM credit_notes WHERE idem_key = ?",
                                             (key,)).fetchone()[0]}

    def credit_notes(self) -> list[tuple]:
        return list(self.conn.execute("SELECT note_id, refund_id, amount FROM credit_notes"))


def ledger_refund_tool(ledger: Ledger, use_keys: bool = True) -> Tool:
    """refund_order backed by the ledger. With use_keys=False the idempotency key is dropped (the naive design)."""
    from .domain import ORDER_ID, orders

    @tool(name="refund_order", side_effect="write")
    def refund_order(order_id: str, amount: float, reason: str) -> dict:
        """Refund part or all of an order.

        Args:
            order_id: Order number, 4 digits.
            amount: Amount to refund in USD.
            reason: Why the customer is refunded.
        """
        if not ORDER_ID.match(order_id) or order_id not in orders():
            raise ToolError("unknown order")
        if amount <= 0:
            raise ToolError("amount must be positive")
        return ledger.refund(order_id, amount, reason, current_idempotency_key() if use_keys else None)
    return refund_order


# ---------- Durable approvals ----------

class ApprovalError(Exception):
    pass


class ApprovalStore:
    """Pending approvals that survive restarts. The gateway writes into it like a dict; humans decide later.

    Rules: an approval expires; the approver must hold an approver role and cannot be the requester; a decision is
    taken once; execution re-checks the policy with current data and runs at most once.
    """

    def __init__(self, path: Path, ttl_seconds: float = 24 * 3600, approver_roles: frozenset[str] = frozenset({"supervisor"}),
                 clock: Callable[[], float] = time.time):
        self.conn, self.ttl, self.approver_roles, self.clock = _db(path), ttl_seconds, approver_roles, clock
        self.conn.execute("""CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, tool TEXT, arguments TEXT,
            args_sha TEXT, principal TEXT, roles TEXT, reason TEXT, session TEXT, status TEXT, created REAL,
            expires REAL, decided_by TEXT, decided_at REAL, result TEXT)""")

    # dict interface used by ToolGateway
    def __setitem__(self, approval_id: str, a: PendingApproval) -> None:
        now = self.clock()
        args = json.dumps(a.arguments, sort_keys=True)
        self.conn.execute("INSERT OR IGNORE INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, NULL, NULL, NULL)",
                          (approval_id, a.tool, args, hashlib.sha256(args.encode()).hexdigest(), a.principal,
                           json.dumps(list(a.roles)), a.reason, a.session, now, now + self.ttl))

    def __contains__(self, approval_id: str) -> bool:
        return self.get(approval_id) is not None

    def __getitem__(self, approval_id: str) -> dict:
        row = self.get(approval_id)
        if row is None:
            raise KeyError(approval_id)
        return row

    def get(self, approval_id: str) -> dict | None:
        cur = self.conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,))
        row = cur.fetchone()
        if row is None:
            return None
        d = dict(zip([c[0] for c in cur.description], row))
        d["arguments"], d["roles"] = json.loads(d["arguments"]), json.loads(d["roles"])
        d["result"] = json.loads(d["result"]) if d["result"] else None
        return d

    def list(self, status: str | None = None) -> list[dict]:
        ids = [r[0] for r in self.conn.execute(
            "SELECT id FROM approvals" + (" WHERE status = ?" if status else "") + " ORDER BY created",
            (status,) if status else ())]
        return [self.get(i) for i in ids]

    def _set(self, approval_id: str, **values) -> None:
        cols = ", ".join(f"{k} = ?" for k in values)
        self.conn.execute(f"UPDATE approvals SET {cols} WHERE id = ?", (*values.values(), approval_id))

    def decide(self, approval_id: str, approver: Principal, approve: bool) -> dict:
        a = self.get(approval_id)
        if a is None:
            raise ApprovalError(f"unknown approval {approval_id}")
        if a["status"] != "pending":
            raise ApprovalError(f"approval {approval_id} is already {a['status']}")
        if self.clock() > a["expires"]:
            self._set(approval_id, status="expired")
            raise ApprovalError(f"approval {approval_id} expired")
        if approver.id == a["principal"]:
            raise ApprovalError("the requester cannot approve their own request")
        if not approver.roles & self.approver_roles:
            raise ApprovalError(f"{approver.id} has no approver role")
        self._set(approval_id, status="approved" if approve else "rejected", decided_by=approver.id,
                  decided_at=self.clock())
        return self.get(approval_id)

    def execute(self, approval_id: str, tools: ToolRegistry, policy: PolicyEngine,
                resolvers: dict[str, Callable[[dict], dict]]) -> dict:
        """Run the approved call exactly as it was frozen. Safe to call again: it returns the first result."""
        a = self.get(approval_id)
        if a is None:
            raise ApprovalError(f"unknown approval {approval_id}")
        if a["status"] == "executed":
            return a["result"]
        if a["status"] != "approved":
            raise ApprovalError(f"approval {approval_id} is {a['status']}, not approved")
        if hashlib.sha256(json.dumps(a["arguments"], sort_keys=True).encode()).hexdigest() != a["args_sha"]:
            raise ApprovalError("the arguments changed after the request")
        t = tools.get(a["tool"])
        principal = Principal(a["principal"], frozenset(a["roles"]))
        context = resolvers.get(a["tool"], lambda _: {})(a["arguments"])
        decision = policy.decide(Request(principal, t, a["arguments"], context))
        if decision.effect == "deny":            # the world changed since the request: the approval is not enough
            result = {"ok": False, "error": f"denied at execution: {decision.reason}"}
            self._set(approval_id, status="denied_at_execution", result=json.dumps(result))
            return result
        token = IDEMPOTENCY_KEY.set(f"approval/{approval_id}")
        try:
            result = t.invoke(a["arguments"])
        finally:
            IDEMPOTENCY_KEY.reset(token)
        self._set(approval_id, status="executed", result=json.dumps(result))
        return result


# ---------- Retries with backoff and timeouts ----------

class TransientError(Exception):
    """A failure worth retrying: throttling, a timeout, a 5xx. Anything else is permanent."""


@dataclass
class RetryPolicy:
    attempts: int = 4
    base_delay: float = 0.1
    factor: float = 2.0
    timeout: float = 1.0               # per attempt

    def delays(self) -> list[float]:
        return [self.base_delay * self.factor ** i for i in range(self.attempts - 1)]


@dataclass
class CallReport:
    ok: bool
    attempts: int
    result: Any = None
    errors: list[str] = field(default_factory=list)


_pool = ThreadPoolExecutor(8)


def call_with_retries(fn: Callable[[], Any], policy: RetryPolicy, sleep: Callable[[float], None] = time.sleep) -> CallReport:
    """Retry transient failures with exponential backoff. A timeout counts as transient, but the timed-out call
    may still complete later: that is why the call itself must be idempotent."""
    errors = []
    delays = policy.delays()
    for attempt in range(1, policy.attempts + 1):
        future = _pool.submit(fn)
        try:
            return CallReport(True, attempt, future.result(timeout=policy.timeout), errors)
        except FutureTimeout:
            errors.append(f"attempt {attempt}: timeout after {policy.timeout}s")
        except TransientError as exc:
            errors.append(f"attempt {attempt}: {exc}")
        except Exception as exc:          # permanent: do not retry
            errors.append(f"attempt {attempt}: permanent {type(exc).__name__}: {exc}")
            return CallReport(False, attempt, None, errors)
        if attempt < policy.attempts:
            sleep(delays[attempt - 1])
    return CallReport(False, policy.attempts, None, errors)


# ---------- Saga: approved refund + credit note, with compensation ----------

@dataclass
class SagaResult:
    status: str                  # completed | compensated | not_executed
    refund: dict | None
    credit_note: dict | None
    attempts: int
    errors: list[str]


def approved_refund_saga(approval_id: str, store: ApprovalStore, tools: ToolRegistry, policy: PolicyEngine,
                         resolvers: dict, ledger: Ledger, accounting: Callable[[str, float, str], dict],
                         journal: Journal, retry: RetryPolicy = RetryPolicy()) -> SagaResult:
    """Step 1 runs the approved refund. Step 2 posts the credit note to accounting (an external system that can
    fail). If step 2 fails for good, step 1 is compensated (the refund is voided) and a human is told why.
    Each step is journaled, so a crash between steps resumes without refunding twice."""
    run_id = f"saga/{approval_id}"
    journal.begin(run_id, "system", f"approved refund {approval_id}")
    cursor = Cursor(journal, run_id)
    refund = cursor.step("refund", approval_id, lambda: store.execute(approval_id, tools, policy, resolvers),
                         label="saga_refund")
    if not refund.get("ok"):
        journal.finish(run_id, "not_executed", refund.get("error", ""))
        return SagaResult("not_executed", refund, None, 0, [refund.get("error", "")])
    r = refund["result"]
    key = f"{run_id}/credit-note"

    def post():
        report = call_with_retries(lambda: accounting(r["refund_id"], r["amount"], key), retry)
        return asdict(report)
    report = cursor.step("credit_note", [r["refund_id"], r["amount"]], post)
    if report["ok"]:
        journal.finish(run_id, "completed", report["result"]["note_id"])
        return SagaResult("completed", r, report["result"], report["attempts"], report["errors"])
    cursor.step("compensate", r["refund_id"], lambda: ledger.void(r["refund_id"]) or {"voided": r["refund_id"]})
    journal.finish(run_id, "compensated", "; ".join(report["errors"]))
    return SagaResult("compensated", r, None, report["attempts"], report["errors"])
