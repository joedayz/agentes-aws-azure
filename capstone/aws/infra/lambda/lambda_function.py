"""Order tools for the capstone agent. Invoked directly: {"tool": name, "input": {...}}."""
import json
import os
import re
from pathlib import Path

ORDERS = json.loads((Path(__file__).parent / "orders.json").read_text())
ORDER_ID = re.compile(r"^[0-9]{4}$")  # ASCII only: \d also matches non-ASCII digits


def get_order_status(order_id: str) -> dict:
    if not ORDER_ID.match(str(order_id)):
        return {"error": "order_id must be 4 digits"}
    order = ORDERS.get(str(order_id))
    return {"order_id": order_id, **order} if order else {"error": f"order {order_id} not found"}


def create_support_ticket(summary: str) -> dict:
    summary = str(summary).strip()
    if not 5 <= len(summary) <= 300:
        return {"error": "summary must have 5 to 300 characters"}
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


TOOLS = {"get_order_status": get_order_status, "create_support_ticket": create_support_ticket}


def lambda_handler(event, context):
    tool = TOOLS.get(event.get("tool"))
    if tool is None:
        return {"error": f"unknown tool {event.get('tool')}"}
    try:
        return tool(**event.get("input", {}))
    except TypeError as error:  # missing or extra arguments from the model
        return {"error": str(error)}
