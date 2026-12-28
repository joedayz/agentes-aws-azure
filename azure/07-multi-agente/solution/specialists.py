"""Shared data, tools and the three specialist agents. Local data: no cloud resources besides the model."""
from typing import Annotated

from agent_framework import Agent, tool
from pydantic import Field

from config import make_client

ORDERS = {"1001": "shipped, arrives in 2 days", "1002": "processing, arrives in 5 days"}
INVOICES = {"1001": "paid on 2026-11-02", "1002": "charged twice, refund pending"}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance; carry over up to 10 days.",
    "remote": "Remote work up to 3 days per week; Tuesday and Wednesday on-site; 80 USD monthly internet stipend.",
    "security": "Report incidents within 1 hour to security@joedayz.example; rotate credentials within 24 hours.",
}

OrderId = Annotated[str, Field(description="Order number, e.g. 1001")]


@tool
def lookup_order(order_id: OrderId) -> str:
    """Return the shipping status of an order."""
    return ORDERS.get(order_id, "order not found")


@tool
def lookup_invoice(order_id: OrderId) -> str:
    """Return the billing status of an order."""
    return INVOICES.get(order_id, "invoice not found")


@tool
def lookup_policy(topic: Annotated[str, Field(description="One of: vacation, remote, security")]) -> str:
    """Return a company policy."""
    return POLICIES.get(topic.lower(), "policy not found")


NOT_MINE = "NOT MY AREA"
SCOPE_RULE = f" If no part of the request is about your area, reply exactly: {NOT_MINE}. Be brief."


def _specialist(name: str, description: str, instructions: str, tools, extra: str = "") -> Agent:
    # require_per_service_call_history_persistence is mandatory for handoff workflows (04_handoff.py)
    return Agent(client=make_client(), name=name, description=description,
                 instructions=instructions + (extra or SCOPE_RULE), tools=tools,
                 require_per_service_call_history_persistence=True)


def order_agent(extra: str = "") -> Agent:
    return _specialist("order_agent", "Shipping and delivery of orders.",
                       "You answer only the shipping part of a request, with lookup_order.", [lookup_order], extra)


def billing_agent(extra: str = "") -> Agent:
    return _specialist("billing_agent", "Invoices, payments and refunds.",
                       "You answer only the billing part of a request, with lookup_invoice.", [lookup_invoice], extra)


def policy_agent(extra: str = "") -> Agent:
    return _specialist("policy_agent", "Company policies: vacation, remote work, security.",
                       "You answer only the company policy part of a request, with lookup_policy.", [lookup_policy], extra)
