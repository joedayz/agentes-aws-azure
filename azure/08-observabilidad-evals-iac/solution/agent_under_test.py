"""The agent that we trace and evaluate. Local tools; the model runs on the Bicep deployment."""
import os
from typing import Annotated

from agent_framework import Agent, tool
from pydantic import Field

from config import make_client

ORDERS = {"1001": "shipped, arrives in 2 days", "1002": "processing, arrives in 5 days"}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance.",
    "remote": "Remote work up to 3 days per week; 80 USD monthly internet stipend.",
}


@tool
def lookup_order(order_id: Annotated[str, Field(description="Order number, e.g. 1001")]) -> str:
    """Return the shipping status of an order."""
    return ORDERS.get(order_id, "order not found")


@tool
def lookup_policy(topic: Annotated[str, Field(description="One of: vacation, remote")]) -> str:
    """Return a company policy."""
    return POLICIES.get(topic.lower(), "policy not found")


def make_agent() -> Agent:
    return Agent(
        client=make_client(),
        name="support-agent",
        instructions=("You are a support assistant. Use lookup_order for orders and lookup_policy for policies. "
                      "If you do not have the data, say you do not know. Be brief."),
        # BREAK_AGENT=1 simulates a bad release (tools not registered) so you can watch the evaluation fail.
        tools=[] if os.getenv("BREAK_AGENT") else [lookup_order, lookup_policy],
    )
