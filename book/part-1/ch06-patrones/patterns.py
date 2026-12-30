"""Four architecture patterns over the same support domain.

    single      one agent with every tool
    router      a small model lists the intents; code handles single-intent requests, the agent only the rest
                (fallback="supervisor" sends the rest to the supervisor instead)
    supervisor  a supervisor agent delegates to two specialist agents (orders, policies)
    reflection  one agent, then a critic checks the answer against the tool results and asks for one revision
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from agentlab import Message, ToolRegistry, Usage, run_agent, tool
from agentlab.costs import cost_usd
from agentlab.domain import (create_support_ticket, get_order_status, meal_reimbursement, semantic_handbook,
                             semantic_search_handbook, vacation_balance, HANDBOOK_MIN_COSINE)
from agentlab.models import Model
from agentlab.prompts import load
from agentlab.rag import answer as rag_answer

SYSTEM = ("You are the Joedayz Cloud support assistant. Use get_order_status for orders, search_handbook for company "
          "policies, vacation_balance and meal_reimbursement for any calculation, and create_support_ticket only when "
          "the user asks for a ticket. Never invent an order number: if it is missing, ask for it. If the tools do "
          "not have the answer, say you do not know. Answer every part of the question. Be brief.")
ALL_TOOLS = [get_order_status, semantic_search_handbook, vacation_balance, meal_reimbursement, create_support_ticket]


@dataclass
class Run:
    answer: str = ""
    calls: int = 0
    cost: float = 0.0
    latency_ms: float = 0.0
    path: str = ""
    notes: list[str] = field(default_factory=list)

    def add(self, model_id: str, usage: Usage, latency_ms: float, calls: int = 1) -> None:
        self.calls += calls
        self.cost += cost_usd(model_id, usage)
        self.latency_ms += latency_ms


def _agent(model: Model, tools: list, question: str, system: str, run: Run, history=None):
    result = run_agent(model, ToolRegistry(tools), question, system=system, history=history)
    run.add(model.model_id, result.usage, sum(e.data["latency_ms"] for e in result.trace if e.kind == "model"),
            calls=result.steps)
    return result


# ---------- 1. Single agent ----------

def single(question: str, model: Model) -> Run:
    run = Run(path="agent")
    run.answer = _agent(model, ALL_TOOLS, question, SYSTEM, run).answer
    return run


# ---------- 2. Hybrid router ----------

def classify(question: str, router: Model, run: Run) -> dict:
    r = router.complete([Message("user", load("route", "v1").render(message=question))], max_tokens=80, temperature=0)
    run.add(router.model_id, r.usage, r.latency_ms)
    try:
        parsed = json.loads(re.search(r"\{.*\}", r.text, re.S).group(0))
    except (AttributeError, json.JSONDecodeError):
        parsed = {"intents": ["unknown"], "order_ids": []}
    # Code control from chapter 3: an order id counts only if the user wrote it.
    written = set(re.findall(r"[0-9]+", question))
    parsed["order_ids"] = [o for o in parsed.get("order_ids", []) if re.fullmatch(r"[0-9]{4}", str(o)) and str(o) in written]
    return parsed


def router(question: str, router_model: Model, model: Model, fallback: str = "single") -> Run:
    """fallback: "single" (one agent) or "supervisor" (specialists) for requests the code does not handle."""
    run = Run()
    decision = classify(question, router_model, run)
    intents, ids = decision.get("intents", []), decision["order_ids"]

    if intents == ["order"] and len(ids) <= 1:
        run.path = "code: order"
        if not ids:
            run.answer = "Please tell me your order number."
            return run
        result = get_order_status.invoke({"order_id": ids[0]})
        o = result.get("result", {})
        run.answer = f"Order {ids[0]} is {o['status']}, estimated delivery: {o['eta']}." if result["ok"] else result["error"]
        return run
    if intents == ["ticket"]:
        run.path = "code: ticket"
        result = create_support_ticket.invoke({"summary": question})
        run.answer = f"Ticket {result['result']['ticket_id']} created." if result["ok"] else result["error"]
        return run
    if intents == ["policy"]:
        run.path = "code: rag"
        rag = rag_answer(model, semantic_handbook(), question, min_score=HANDBOOK_MIN_COSINE,
                         system=load("grounded", "v2").template)
        if rag.response:
            run.add(model.model_id, rag.response.usage, rag.response.latency_ms)
        run.answer = rag.text
        return run
    if intents == ["other"]:
        run.path = "code: other"
        run.answer = "I do not know. I can help with orders, tickets and company policies."
        return run

    # mixed, calculation or unclear: this is where autonomy pays for itself
    if fallback == "supervisor":
        delegated = supervisor(question, model)
        run.path, run.answer = "supervisor", delegated.answer
        run.calls, run.cost, run.latency_ms = run.calls + delegated.calls, run.cost + delegated.cost, run.latency_ms + delegated.latency_ms
        return run
    run.path = "agent"
    run.answer = _agent(model, ALL_TOOLS, question, SYSTEM, run).answer
    return run


# ---------- 3. Supervisor with specialists ----------

def supervisor(question: str, model: Model) -> Run:
    run = Run(path="supervisor")

    @tool
    def orders_specialist(question: str) -> str:
        """Ask the orders specialist: order status and opening support tickets.

        Args:
            question: A complete, self-contained question including every order number.
        """
        return _agent(model, [get_order_status, create_support_ticket], question,
                      "You handle orders and tickets with your tools. Never invent an order number. Be brief.", run).answer

    @tool
    def policies_specialist(question: str) -> str:
        """Ask the policies specialist: company rules and calculations of vacation days or meal reimbursement.

        Args:
            question: A complete, self-contained question including every number needed.
        """
        return _agent(model, [semantic_search_handbook, vacation_balance, meal_reimbursement], question,
                      "You answer company policy questions with your tools; use the calculation tools for numbers. "
                      "If the tools have no answer, say you do not know. Be brief.", run).answer

    run.answer = _agent(model, [orders_specialist, policies_specialist], question,
                        "You are the support supervisor. Send each part of the request to the right specialist with all "
                        "the details it needs, then combine their answers into one short reply. Never invent data.",
                        run).answer
    return run


# ---------- 4. Reflection ----------

CRITIC = ("You review a support answer. Reply with JSON only: {\"ok\": true|false, \"issue\": \"...\"}. "
          "ok is false if the answer invents data not in the tool results, misses a part of the question, "
          "or contradicts a tool result.")


def reflection(question: str, model: Model, critic: Model) -> Run:
    run = Run(path="agent")
    first = _agent(model, ALL_TOOLS, question, SYSTEM, run)
    evidence = json.dumps(first.tool_results, default=str)[:3000]
    r = critic.complete([Message("system", CRITIC), Message("user", f"Question: {question}\nTool results: {evidence}\n"
                                                                        f"Answer: {first.answer}")], max_tokens=150, temperature=0)
    run.add(critic.model_id, r.usage, r.latency_ms)
    try:
        verdict = json.loads(re.search(r"\{.*\}", r.text, re.S).group(0))
    except (AttributeError, json.JSONDecodeError):
        verdict = {"ok": True}
    if verdict.get("ok", True):
        run.answer = first.answer
        return run
    run.path = "agent + revision"
    run.notes.append(str(verdict.get("issue", ""))[:120])
    revised = _agent(model, ALL_TOOLS, f"{question}\n\nA reviewer found a problem with your previous answer: "
                                       f"{verdict.get('issue')}. Answer again, fixing it.", SYSTEM, run)
    run.answer = revised.answer
    return run
