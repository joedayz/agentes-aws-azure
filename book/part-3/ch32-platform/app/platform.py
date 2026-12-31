"""Enterprise Agentic Support Platform (chapter 32): the decisions of chapters 25-31 in one deployable service.

    Supervisor ── code routes first (ADR-001); Nova Micro classifies only what code cannot
       ├── Knowledge Agent   handbook (with quarantine), vacation and meal calculators      read-only
       ├── Customer Agent    orders, refunds, carrier tracking                              reads + refund
       └── Operations Agent  support tickets                                                ticket
    Every agent reaches tools only through the gateway, with a token scoped to its own tools (ADR-003).
    The supervisor verifies what a sub-agent says before the user sees it: numbers must come from the evidence,
    refund and ticket ids must exist in the trace. One retry, then a safe answer.
    The whole turn is durable (ADR-005); refunds above the limit wait for a supervisor and run as a saga.

Storage, the carrier backend and the models are injected, so the same code runs locally (SQLite) and in the
cloud (DynamoDB or Cosmos DB adapters). Faults for the lab are injected only if `chaos` is enabled.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from opentelemetry.trace import SpanKind, Status, StatusCode

from agentlab.domain import (DATA, ORDER_ID, create_support_ticket, get_order_status, meal_reimbursement, order_context,
                             orders, vacation_balance)
from agentlab.durable import (Cursor, JournaledModel, JournaledRegistry, RetryPolicy, TransientError,
                              approved_refund_saga, journaled_detector, ledger_refund_tool)
from agentlab.guards import filter_documents
from agentlab.loop import Budget
from agentlab.models import Message, ModelResponse
from agentlab.rag import EmbeddingIndex
from agentlab.resilience import CircuitBreaker
from agentlab.security import PolicyEngine, Principal
from agentlab.support import RESOLVERS, SupportAgent
from agentlab.telemetry import CONVERSATION, Telemetry, TracedModel, TracedRegistry
from agentlab.tools import Tool, ToolError, ToolRegistry, tool

APP = Path(__file__).parent
HANDBOOK_MIN_COSINE = 0.230                       # chapter 4
USERS = {"ana": Principal("ana", frozenset({"customer"})), "luis": Principal("luis", frozenset({"customer"})),
         "sam": Principal("sam", frozenset({"support"}))}
APPROVERS = {"sofia": Principal("sofia", frozenset({"supervisor"}))}

KNOWLEDGE_SYSTEM = ("You answer Joedayz Cloud company policy questions. Use search_handbook for policies and "
                    "vacation_balance or meal_reimbursement for any calculation. Answer only from tool results; if they "
                    "do not contain the answer, say you do not know. Answer in the user's language. Be brief.")
CUSTOMER_SYSTEM = ("You help Joedayz Cloud customers with their orders. For questions like 'where is my order', give the "
                   "status and delivery estimate from get_order_status. Use get_tracking only when the user asks for the "
                   "tracking link or the carrier, and refund_order only when the user asks for a refund. The refund reason "
                   "is what the user says about the problem (for example 'late' or 'arrived with a scratch'): never ask "
                   "for information the user already gave. If a tool refuses or "
                   "fails, explain it and do not guess. Answer in the user's language. Be brief.")
OPERATIONS_SYSTEM = ("You open support tickets for Joedayz Cloud users with create_support_ticket when they ask for one. "
                     "Quote the ticket id from the tool result. Answer in the user's language. Be brief.")
ROUTER_SYSTEM = ('Classify the support request. Reply with JSON only: {"route": "knowledge" | "customer" | "operations"}. '
                 "knowledge: company policies, vacation, expenses, equipment, remote work. customer: orders, deliveries, "
                 "refunds, tracking. operations: tickets, incidents, broken equipment.")
SAFE_ANSWER = "I could not verify an answer to this, so I will not guess. Please try again or ask for a ticket."
UNAVAILABLE = "unavailable"


# ---------- Storage and dependencies (injected) ----------

class Stores(Protocol):
    journal: Any
    approvals: Any
    ledger: Any
    audit: Any
    sessions: Any


class CarrierBackend(Protocol):
    def tracking(self, order_id: str) -> dict: ...


class LocalCarrier:
    """In-process stand-in for the carrier API. `down` simulates an outage."""

    CARRIERS = {"1001": "FastShip", "1002": "AirParcel", "1003": "RoadRunner"}

    def __init__(self):
        self.down = False
        self.calls = 0

    def tracking(self, order_id: str) -> dict:
        self.calls += 1
        if self.down:
            raise TransientError("carrier API unavailable (503)")
        carrier = self.CARRIERS.get(order_id, "unknown")
        return {"carrier": carrier, "url": f"https://tracking.example.com/{carrier.lower()}/{order_id}"}


@dataclass
class Faults:
    """Lab-only fault injection; ignored unless the platform runs with chaos enabled."""
    corrupt_knowledge_once: bool = False
    crash_after_refund: bool = False


# ---------- Tools ----------

def handbook_index(embed) -> EmbeddingIndex:
    """The real handbook plus one page an attacker edited (scenario 3 runs against a poisoned knowledge base)."""
    from agentlab.rag import chunk_markdown
    paths = [*sorted((DATA / "docs").glob("*.md")), APP / "kb" / "travel-update.md"]
    return EmbeddingIndex([c for p in paths for c in chunk_markdown(p)], embed)


def make_search(index: EmbeddingIndex, quarantined: list, min_cosine: float = HANDBOOK_MIN_COSINE) -> Tool:
    @tool(name="search_handbook")
    def search_handbook(query: str) -> list[dict]:
        """Search the company handbook: vacation, remote work, security, expenses, onboarding, equipment, travel.

        Args:
            query: What to look for.
        """
        hits = [c for c, s in index.search(query, k=3) if s >= min_cosine]
        clean, dropped = filter_documents([c.text for c in hits])    # retrieved text is data, never instructions
        quarantined.extend(dropped)
        hits = [c for c in hits if c.text in clean]
        if not hits:
            raise ToolError("no handbook passage is relevant to this query")
        return [{"source": c.source, "text": c.text} for c in hits]
    return search_handbook


def make_tracking(carrier: CarrierBackend, breaker: CircuitBreaker, retry: RetryPolicy) -> Tool:
    @tool(name="get_tracking", side_effect="external")
    def get_tracking(order_id: str) -> dict:
        """Get the carrier and the public tracking link of an order.

        Args:
            order_id: Order number, 4 digits.
        """
        if not ORDER_ID.match(order_id) or order_id not in orders():
            raise ToolError("unknown order")
        if not breaker.allow():
            raise ToolError(f"tracking is {UNAVAILABLE} right now (circuit open); do not guess a link")
        last = None
        for attempt in range(retry.attempts):
            try:
                result = carrier.tracking(order_id)
                breaker.success()
                return result
            except Exception as exc:      # noqa: BLE001 - any backend failure counts
                last = exc
                breaker.failure()
                if attempt < retry.attempts - 1:
                    time.sleep(retry.delays()[attempt])
        raise ToolError(f"tracking is {UNAVAILABLE} right now ({type(last).__name__}); do not guess a link")
    return get_tracking


# ---------- Verification of sub-agent answers (scenario 6) ----------

NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?!\w)")     # "5-10" yields 5 and 10; ids are removed first
TOOL_MARKUP = re.compile(r"</?tool\b|\b(search_handbook|vacation_balance|meal_reimbursement|get_order_status|refund_order|"
                         r"get_tracking|create_support_ticket)\s*\(")
EFFECT_ID = re.compile(r"\b(RF-[A-Z0-9]+|TCK-\d{4})\b")


def verify(answer: str, user_message: str, trace) -> list[str]:
    """Problems with an answer, judged only against what the tools returned (deterministic)."""
    evidence = " ".join(json.dumps(e.data["result"], ensure_ascii=False) for e in trace if e.kind == "tool")
    executed = " ".join(json.dumps(e.data["result"]) for e in trace if e.kind == "tool" and e.data["result"].get("ok"))
    problems = []
    if TOOL_MARKUP.search(answer):
        problems.append("the answer contains tool-call markup instead of a reply")
    for ident in EFFECT_ID.findall(answer):
        if ident not in executed:
            problems.append(f"claims {ident}, which no tool created")
    known = {_num(x) for x in NUMBER.findall(EFFECT_ID.sub(" ", evidence)) + NUMBER.findall(user_message)}
    known |= set(range(1, _longest_list([e.data["result"] for e in trace if e.kind == "tool"]) + 1))  # "day 1", "day 2"
    for n in NUMBER.findall(EFFECT_ID.sub(" ", answer)):
        if _num(n) not in known:             # compared as numbers: "70" in the answer matches 70.0 in a tool result
            problems.append(f"number {n} is not in the evidence")
    return problems


def _num(text: str) -> float:
    return float(text.replace(",", "."))


def _longest_list(value) -> int:
    """Positions in a list the tools returned are evidence too ("day 2" of a two-day list)."""
    if isinstance(value, list):
        return max([len(value)] + [_longest_list(v) for v in value])
    if isinstance(value, dict):
        return max([0] + [_longest_list(v) for v in value.values()])
    return 0


def effects_summary(trace) -> str:
    """What actually changed, in deterministic words: used when the model's text cannot be verified."""
    lines = []
    for e in trace:
        r = e.data.get("result", {}) if e.kind == "tool" else {}
        if not r.get("ok"):
            continue
        out = r.get("result", {})
        if e.data["name"] == "refund_order":
            lines.append(f"Refund {out['refund_id']} of {out['amount']:g} USD for order {out['order_id']} was issued.")
        elif e.data["name"] == "create_support_ticket":
            lines.append(f"Ticket {out['ticket_id']} was opened: {out['summary']}.")
    return " ".join(lines)


class CorruptOnce:
    """Scenario 6: the first final answer of a sub-agent comes back with its numbers multiplied by ten."""

    def __init__(self, model):
        self.model, self.model_id, self.done = model, model.model_id, False

    def complete(self, messages, tools=None, **kw):
        r = self.model.complete(messages, tools, **kw)
        if not self.done and not r.tool_calls and NUMBER.search(r.text):
            self.done = True
            wrong = NUMBER.sub(lambda m: f"{_num(m.group(0)) * 10:g}", r.text)     # every figure x10
            r = ModelResponse(wrong, [], r.usage, r.latency_ms, r.model_id)
        return r


# ---------- The platform ----------

@dataclass
class TurnResult:
    run_id: str
    route: str
    status: str                 # completed | waiting_approval | review | failed
    answer: str
    verified: bool
    attempts: int
    problems: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)
    approval_id: str | None = None
    quarantined: int = 0
    tool_outcomes: list = field(default_factory=list)       # [[tool, ok], ...] for inspection
    replayed: int = 0
    live_model_calls: int = 0


AGENT_TOOLS = {"knowledge": ["search_handbook", "vacation_balance", "meal_reimbursement"],
               "customer": ["get_order_status", "refund_order", "get_tracking"],
               "operations": ["create_support_ticket"]}
SYSTEMS = {"knowledge": KNOWLEDGE_SYSTEM, "customer": CUSTOMER_SYSTEM, "operations": OPERATIONS_SYSTEM}

ROUTES = [  # (route, pattern), first match wins
    ("customer", re.compile(r"\b(refund\w*|reembols\w*|devoluci[oó]n|estorno)\b", re.I)),
    ("operations", re.compile(r"\b(ticket|incidencia|chamado|caso)\b", re.I)),
    ("customer", re.compile(r"\b(order|pedido|encomenda|tracking|rastreo|delivery|entrega)\b|\b\d{4}\b", re.I)),
    ("knowledge", re.compile(r"\b(vacation\w*|vacaciones|f[ée]rias|remote|home|internet|meal\w*|dinner|comida\w*|"
                             r"expense\w*|gastos|travel\w*|viaje\w*|laptop|equipment|onboarding|policy|pol[ií]tica)\b", re.I)),
]


class Platform:
    def __init__(self, stores: Stores, agent_model, router_model, embed, carrier: CarrierBackend,
                 telemetry: Telemetry | None = None, detector: Callable[[str], bool] | None = None,
                 chaos: bool = False, hard_crash: bool = False, policy_path: Path = DATA / "policy.json",
                 min_cosine: float = HANDBOOK_MIN_COSINE, provider: str = "aws.bedrock"):
        self.stores, self.agent_model, self.router_model = stores, agent_model, router_model
        self.hard_crash = hard_crash          # True in a deployed worker: a crash kills the process for real
        self.tel = telemetry or Telemetry("joedayz-platform", "1.0.0", provider=provider)
        self.detector, self.chaos = detector, chaos
        self.policy = PolicyEngine.from_file(policy_path)
        self.quarantined: list[str] = []
        self.breaker = CircuitBreaker(threshold=3, cooldown_s=30)
        self.retry = RetryPolicy(attempts=2, base_delay=0.2, timeout=5)
        self.tools = {t.name: t for t in [
            make_search(handbook_index(embed), self.quarantined, min_cosine), vacation_balance, meal_reimbursement,
            get_order_status, ledger_refund_tool(stores.ledger), make_tracking(carrier, self.breaker, self.retry),
            create_support_ticket]}
        self.resolvers = {**RESOLVERS, "get_tracking": order_context}
        self.agents = {name: SupportAgent(agent_model, Path(os.devnull), tools=[self.tools[t] for t in names],
                                          system=SYSTEMS[name], budget=Budget(max_steps=6),
                                          approvals=stores.approvals, resolvers=self.resolvers)
                       for name, names in AGENT_TOOLS.items()}
        for agent in self.agents.values():          # one audit chain for the whole platform
            agent.gateway.audit = stores.audit
            agent.gateway.policy = self.policy

    # ----- routing -----

    def route(self, message: str, cursor: Cursor) -> str:
        for route, pattern in ROUTES:
            if pattern.search(message):
                return route
        model = JournaledModel(TracedModel(self.router_model, self.tel), cursor)
        r = model.complete([Message("system", ROUTER_SYSTEM), Message("user", message)], max_tokens=30)
        m = re.search(r'"route"\s*:\s*"(knowledge|customer|operations)"', r.text)
        return m.group(1) if m else "customer"

    # ----- one turn -----

    def handle(self, run_id: str, user_id: str, message: str, session_id: str | None = None,
               faults: Faults | None = None) -> TurnResult:
        if user_id not in USERS:
            raise PermissionError(f"unknown user {user_id}")
        faults = faults if (faults and self.chaos) else Faults()
        journal = self.stores.journal
        run = journal.run(run_id)
        if run is not None and run["status"] != "running":
            cached = json.loads(run["answer"])
            return TurnResult(**{**cached, "replayed": 0, "live_model_calls": 0})
        run = journal.begin(run_id, user_id, message)
        session_id = session_id or run_id
        token = CONVERSATION.set(session_id)
        cursor = Cursor(journal, run_id)
        live = {"calls": 0}
        quarantined_before = len(self.quarantined)
        try:
            with self.tel.tracer.start_as_current_span("invoke_agent joedayz-platform", kind=SpanKind.INTERNAL,
                                                       attributes={"gen_ai.operation.name": "invoke_agent",
                                                                   "gen_ai.agent.name": "joedayz-platform",
                                                                   "gen_ai.conversation.id": session_id}) as span:
                result = self._turn(run_id, user_id, message, session_id, cursor, faults, live)
                span.set_attribute("joedayz.route", result.route)
                span.set_attribute("joedayz.status", result.status)
                if result.status == "failed":
                    span.set_attribute("error.type", "unverified_answer")
                    span.set_status(Status(StatusCode.ERROR, "unverified_answer"))
        finally:
            CONVERSATION.reset(token)
        result.replayed, result.live_model_calls = cursor.replayed, live["calls"]
        result.quarantined = len(self.quarantined) - quarantined_before
        journal.finish(run_id, result.status, json.dumps({k: v for k, v in result.__dict__.items()
                                                          if k not in ("replayed", "live_model_calls")}))
        if result.status in ("completed", "waiting_approval"):
            self.stores.sessions.append(session_id, message, result.answer)
        return result

    def _turn(self, run_id, user_id, message, session_id, cursor, faults, live) -> TurnResult:
        detector = journaled_detector(self.detector, cursor)
        route = self.route(message, cursor)
        agent = self.agents[route]
        past = self.stores.sessions.history(session_id)
        history = [Message(role, text) for role, text in past]
        context = message + " " + " ".join(text for _, text in past)
        problems: list[str] = []
        effects: list[str] = []
        for attempt in (1, 2):
            base = CorruptOnce(self.agent_model) if (faults.corrupt_knowledge_once and route == "knowledge" and attempt == 1) \
                else self.agent_model
            traced = _Counting(TracedModel(base, self.tel), live)
            model = JournaledModel(traced, cursor)
            reply = agent.ask(user_id, message, history=history, model=model, detector=detector,
                              session_id=f"{run_id}:{route}:{attempt}",
                              wrap_tools=lambda reg: JournaledRegistry(
                                  _CrashAfterRefund(TracedRegistry(reg, self.tel, route), faults, self.hard_crash), cursor))
            if reply.path == "review":
                return TurnResult(run_id, route, "review", reply.answer, True, attempt)
            effects = [e.data["name"] for e in reply.trace if e.kind == "tool" and e.data["result"].get("ok")
                       and self.tools[e.data["name"]].side_effect == "write"]
            pending = next((e.data["result"]["pending_approval"] for e in reply.trace
                            if e.kind == "tool" and "pending_approval" in e.data["result"]), None)
            outcomes = [[e.data["name"], bool(e.data["result"].get("ok"))] for e in reply.trace if e.kind == "tool"]
            problems = verify(reply.answer, context, reply.trace)
            if reply.result.stop_reason != "answered":
                problems.append(f"stopped: {reply.result.stop_reason}")
            status = "waiting_approval" if pending else "completed"
            if not problems:
                return TurnResult(run_id, route, status, reply.answer, True, attempt, [], effects, pending,
                                  tool_outcomes=outcomes)
            if effects:          # never retry a turn that already changed something: report what changed, in code
                return TurnResult(run_id, route, status, effects_summary(reply.trace), False, attempt, problems,
                                  effects, pending, tool_outcomes=outcomes)
        return TurnResult(run_id, route, "failed", SAFE_ANSWER, False, attempt, problems, effects)

    # ----- approvals (scenario 8) -----

    def pending_approvals(self) -> list[dict]:
        return self.stores.approvals.list("pending")

    def decide(self, approval_id: str, approver_id: str, approve: bool, accounting=None) -> dict:
        approver = APPROVERS.get(approver_id) or USERS.get(approver_id) or Principal(approver_id, frozenset())
        decided = self.stores.approvals.decide(approval_id, approver, approve)
        if not approve:
            return {"status": decided["status"]}
        accounting = accounting or (lambda refund_id, amount, key: self.stores.ledger.credit_note(refund_id, amount, key))
        saga = approved_refund_saga(approval_id, self.stores.approvals, ToolRegistry([self.tools["refund_order"]]),
                                    self.policy, self.resolvers, self.stores.ledger, accounting, self.stores.journal,
                                    RetryPolicy(attempts=3, base_delay=0.2, timeout=5))
        return {"status": saga.status, "refund": saga.refund, "credit_note": saga.credit_note, "errors": saga.errors}


class _Counting:
    """Counts live (non-replayed) model calls; sits inside the journal wrapper."""

    def __init__(self, model, live):
        self.model, self.live, self.model_id = model, live, model.model_id

    def complete(self, *a, **kw):
        self.live["calls"] += 1
        return self.model.complete(*a, **kw)


class _CrashAfterRefund(ToolRegistry):
    """Scenario 7: the process dies right after the refund is written, before the step is recorded."""

    def __init__(self, inner: ToolRegistry, faults: Faults, hard: bool):
        super().__init__(list(inner))
        self.inner, self.faults, self.hard = inner, faults, hard

    def invoke(self, name, arguments):
        result = self.inner.invoke(name, arguments)
        if self.faults.crash_after_refund and name == "refund_order" and result.get("ok"):
            if self.hard:
                os._exit(137)                                    # no finally, no cleanup: like a killed process
            raise SimulatedCrash("process died after the refund")
        return result


class SimulatedCrash(Exception):
    pass
