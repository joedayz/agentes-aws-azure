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
ORDER_ID = re.compile(r"^\d{4}$")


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


SUPPORT_SYSTEM = ("You are the Joedayz Cloud support assistant. Use get_order_status for orders, "
                  "search_handbook for company policies and create_support_ticket only when the user asks for a "
                  "ticket. If the tools do not have the answer, say you do not know. Be brief.")
