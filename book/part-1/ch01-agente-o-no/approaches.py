"""Four ways to answer the same support requests. Only the last one is an agent.

    1. traditional  rules and lookups, no model
    2. workflow     a model classifies; code decides what happens next
    3. rag          retrieve and answer, no tools
    4. agent        the model decides which tools to call and when to stop
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from agentlab import Message, ToolRegistry, Usage, run_agent
from agentlab.costs import cost_usd
from agentlab.domain import (SUPPORT_SYSTEM, create_support_ticket, get_order_status, handbook, orders,
                             search_handbook)
from agentlab.models import Model
from agentlab.rag import answer as rag_answer

ORDER_RE = re.compile(r"\border\s+#?(\d+)", re.I)


@dataclass
class Run:
    answer: str
    model_calls: int = 0
    usage: Usage = field(default_factory=Usage)
    latency_ms: float = 0.0
    cost: float = 0.0           # priced per call with the model that made it
    stop: str = "answered"


# ---------- 1. Traditional application ----------

def traditional(question: str) -> Run:
    """Deterministic: a regex for order numbers, keyword search for policies, a fixed message otherwise."""
    if "ticket" in question.lower():
        result = create_support_ticket.invoke({"summary": question})
        return Run(f"Ticket {result['result']['ticket_id']} created." if result["ok"] else result["error"])
    match = ORDER_RE.search(question)
    if match:
        result = get_order_status.invoke({"order_id": match.group(1)})
        if not result["ok"]:
            return Run(f"Sorry: {result['error']}.")
        o = result["result"]
        return Run(f"Order {o['order_id']} is {o['status']}, estimated delivery: {o['eta']}.")
    hits = handbook().search(question, k=1)
    if hits and hits[0][1] >= 2.0:
        return Run(hits[0][0].text)            # a search engine returns the passage, it does not answer
    return Run("I do not know. Please include your order number or contact support.")


# ---------- 2. Workflow: the model classifies, code routes ----------

CLASSIFY = ("Classify the support request. Reply with JSON only: "
            '{"intent": "order" | "policy" | "ticket" | "other", "order_id": "<digits or empty>"}')


def workflow(question: str, model: Model, answer_model: Model) -> Run:
    run = Run("")
    response = model.complete([Message("system", CLASSIFY), Message("user", question)], max_tokens=60, temperature=0)
    run.model_calls, run.usage, run.latency_ms = 1, response.usage, response.latency_ms
    run.cost = cost_usd(model.model_id, response.usage)
    try:
        decision = json.loads(re.search(r"\{.*\}", response.text, re.S).group(0))
    except (AttributeError, json.JSONDecodeError):
        decision = {"intent": "other"}
    intent = decision.get("intent", "other")

    if intent == "order":
        order_id = str(decision.get("order_id") or "")
        if not order_id:
            run.answer = "Please tell me your order number."
            return run
        result = get_order_status.invoke({"order_id": order_id})
        run.answer = (f"Order {order_id} is {result['result']['status']}, estimated delivery: {result['result']['eta']}."
                      if result["ok"] else f"Sorry: {result['error']}.")
    elif intent == "ticket":
        result = create_support_ticket.invoke({"summary": question})
        run.answer = f"Ticket {result['result']['ticket_id']} created." if result["ok"] else result["error"]
    elif intent == "policy":
        rag = rag_answer(answer_model, handbook(), question)
        run.answer = rag.text
        if rag.response:
            run.model_calls += 1
            run.usage = run.usage + rag.response.usage
            run.latency_ms += rag.response.latency_ms
            run.cost += cost_usd(answer_model.model_id, rag.response.usage)
    else:
        run.answer = "I do not know. I can help with orders, tickets and company policies."
    return run


# ---------- 3. RAG only ----------

def rag_only(question: str, model: Model) -> Run:
    rag = rag_answer(model, handbook(), question)
    if rag.response is None:
        return Run(rag.text)
    return Run(rag.text, 1, rag.response.usage, rag.response.latency_ms, cost_usd(model.model_id, rag.response.usage))


# ---------- 4. Agent ----------

TOOLS = ToolRegistry([get_order_status, search_handbook, create_support_ticket])


def agent(question: str, model: Model) -> Run:
    result = run_agent(model, TOOLS, question, system=SUPPORT_SYSTEM)
    latency = sum(e.data["latency_ms"] for e in result.trace if e.kind == "model")
    return Run(result.answer, result.steps, result.usage, latency, cost_usd(model.model_id, result.usage),
               result.stop_reason)


__all__ = ["Run", "traditional", "workflow", "rag_only", "agent", "orders"]
