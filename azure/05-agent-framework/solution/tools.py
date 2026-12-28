"""Support tools. Same data as AWS lesson 05, written with the Agent Framework @tool decorator."""
from typing import Annotated

from agent_framework import tool
from pydantic import Field

ORDERS = {"1001": {"status": "shipped", "eta": "2 days"}, "1002": {"status": "processing", "eta": "5 days"}}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance; carry over up to 10 days.",
    "remote": "Remote work up to 3 days per week; Tuesday and Wednesday on-site; 80 USD monthly internet stipend.",
    "security": "Report incidents within 1 hour to security@joedayz.example; rotate credentials within 24 hours.",
}


# >>> SOLUTION: decorate the three functions with @tool. Annotated + Field(description=...) becomes the parameter schema, the docstring the tool description.
@tool
def get_order_status(order_id: Annotated[str, Field(description="Order number, e.g. 1001")]) -> dict:
    """Get the status and delivery estimate of an order."""
    return ORDERS.get(order_id, {"error": f"order {order_id} not found"})


@tool
def create_support_ticket(summary: Annotated[str, Field(description="Short problem description")]) -> dict:
    """Open a support ticket."""
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


@tool
def lookup_policy(topic: Annotated[str, Field(description="One of: vacation, remote, security")]) -> str:
    """Return a company policy."""
    return POLICIES.get(topic.lower(), "policy not found")
# <<< SOLUTION
