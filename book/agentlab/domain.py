"""The example domain used by every lab: Joedayz Cloud customer support.

Orders, tickets and a company handbook. The data is local and fictitious, so the labs focus on
engineering decisions instead of on setting up systems.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .rag import BM25Index, load_index
from .tools import ToolError, tool

DATA = Path(__file__).parent.parent / "data"
ORDER_ID = re.compile(r"^[0-9]{4}$")  # ASCII only: \d also matches non-ASCII digits


@lru_cache(maxsize=1)
def orders() -> dict:
    return json.loads((DATA / "orders.json").read_text())


@lru_cache(maxsize=1)
def handbook() -> BM25Index:
    return load_index(DATA / "docs")


@tool
def get_order_status(order_id: str) -> dict:
    """Get the status and delivery estimate of an order.

    Args:
        order_id: Order number, 4 digits, e.g. 1001.
    """
    if not ORDER_ID.match(order_id):
        raise ToolError("order_id must be 4 digits")
    order = orders().get(order_id)
    if order is None:
        raise ToolError(f"order {order_id} not found")
    return {"order_id": order_id, **order}


@tool(side_effect="write")
def create_support_ticket(summary: str) -> dict:
    """Open a support ticket and return its id.

    Args:
        summary: Short problem description, 5 to 300 characters.
    """
    summary = summary.strip()
    if not 5 <= len(summary) <= 300:
        raise ToolError("summary must have 5 to 300 characters")
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


@tool
def search_handbook(query: str) -> list[dict]:
    """Search the company handbook: vacation, remote work, security, expenses, onboarding, equipment.

    Args:
        query: What to look for.
    """
    return [{"source": c.source, "text": c.text} for c, _ in handbook().search(query, k=3)]


@lru_cache(maxsize=1)
def semantic_handbook():
    """Embedding index over the handbook (the retrieval chosen in chapter 4). Needs Bedrock; cached on disk."""
    from .rag import EmbeddingIndex, TitanEmbedder, chunk_markdown

    chunks = [c for p in sorted((DATA / "docs").glob("*.md")) for c in chunk_markdown(p)]
    return EmbeddingIndex(chunks, TitanEmbedder())


HANDBOOK_MIN_COSINE = 0.230   # calibrated in chapter 4


@tool(name="search_handbook")
def semantic_search_handbook(query: str) -> list[dict]:
    """Search the company handbook: vacation, remote work, security, expenses, onboarding, equipment.

    Args:
        query: What to look for.
    """
    hits = [(c, s) for c, s in semantic_handbook().search(query, k=3) if s >= HANDBOOK_MIN_COSINE]
    if not hits:
        raise ToolError("no handbook passage is relevant to this query")
    return [{"source": c.source, "text": c.text} for c, _ in hits]


# ---------- Policy arithmetic as deterministic tools (chapter 5) ----------

ANNUAL_VACATION_DAYS, MAX_CARRY_OVER, DAILY_MEAL_CAP = 30, 10, 40.0


@tool
def vacation_balance(used_days: int, carried_in: int = 0) -> dict:
    """Vacation days available next year under the policy (30 per year, up to 10 unused days carry over).

    Args:
        used_days: Vacation days used this year.
        carried_in: Days carried over from last year into this year.
    """
    if used_days < 0 or carried_in < 0 or carried_in > MAX_CARRY_OVER:
        raise ToolError("used_days must be >= 0 and carried_in between 0 and 10")
    available = ANNUAL_VACATION_DAYS + carried_in
    if used_days > available:
        raise ToolError(f"used_days ({used_days}) exceeds the days available this year ({available})")
    carry = min(MAX_CARRY_OVER, available - used_days)
    return {"unused_this_year": available - used_days, "carried_over": carry, "next_year": ANNUAL_VACATION_DAYS + carry}


@tool
def meal_reimbursement(daily_costs: list[float]) -> dict:
    """Total meal reimbursement for a trip: each day is reimbursed up to 40 USD.

    Args:
        daily_costs: Meal cost of each travel day in USD.
    """
    if not daily_costs or any(c < 0 for c in daily_costs):
        raise ToolError("daily_costs must be a non-empty list of non-negative amounts")
    per_day = [min(DAILY_MEAL_CAP, c) for c in daily_costs]
    return {"per_day": per_day, "total": round(sum(per_day), 2), "not_reimbursed": round(sum(daily_costs) - sum(per_day), 2)}


# ---------- Ownership and refunds (Part III, chapter 26) ----------

@lru_cache(maxsize=1)
def order_owners() -> dict:
    return json.loads((DATA / "order_owners.json").read_text())


def order_context(arguments: dict) -> dict:
    """Resource attributes for the policy engine, looked up by the gateway, never supplied by the model."""
    order_id = str(arguments.get("order_id", ""))
    order = orders().get(order_id, {})
    return {"owner": order_owners().get(order_id), "status": order.get("status")}


@tool(side_effect="write")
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
    return {"refund_id": f"RF-{sum(map(ord, order_id + reason)) % 10000:04d}", "order_id": order_id, "amount": amount}


SUPPORT_SYSTEM = ("You are the Joedayz Cloud support assistant. Use get_order_status for orders, "
                  "search_handbook for company policies and create_support_ticket only when the user asks for a "
                  "ticket. If the tools do not have the answer, say you do not know. Be brief.")
