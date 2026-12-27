"""Shared building blocks: model, local data tools, and the three specialist agents."""
import os
import re

from strands import Agent, tool
from strands.models import BedrockModel

REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")

ORDERS = {"1001": "shipped, arrives in 2 days", "1002": "processing, arrives in 5 days"}
INVOICES = {"1001": "paid on 2026-11-02", "1002": "charged twice, refund pending"}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance; carry over up to 10 days.",
    "remote": "Remote work up to 3 days per week; Tuesday and Wednesday on-site; 80 USD monthly internet stipend.",
    "security": "Report incidents within 1 hour to security@joedayz.example; rotate credentials within 24 hours.",
}


def make_model() -> BedrockModel:
    return BedrockModel(model_id=MODEL_ID, region_name=REGION)


def clean(text: str) -> str:
    """Remove <thinking> blocks that some models add to their answers."""
    return re.sub(r"<thinking>.*?</thinking>", "", str(text), flags=re.S).strip()


@tool
def lookup_order(order_id: str) -> str:
    """Return the shipping status of an order.

    Args:
        order_id: Order number, e.g. 1001.
    """
    return ORDERS.get(order_id, "order not found")


@tool
def lookup_invoice(order_id: str) -> str:
    """Return the billing status of an order.

    Args:
        order_id: Order number, e.g. 1001.
    """
    return INVOICES.get(order_id, "invoice not found")


@tool
def lookup_policy(topic: str) -> str:
    """Return a company policy.

    Args:
        topic: One of vacation, remote, security.
    """
    return POLICIES.get(topic.lower(), "policy not found")


def order_agent() -> Agent:
    return Agent(
        name="order_agent", description="Answers shipping and delivery questions about orders.",
        model=make_model(), tools=[lookup_order], callback_handler=None,
        system_prompt="You answer shipping questions using lookup_order. Be brief. Do not show reasoning.",
    )


def billing_agent() -> Agent:
    return Agent(
        name="billing_agent", description="Answers invoice, payment and refund questions.",
        model=make_model(), tools=[lookup_invoice], callback_handler=None,
        system_prompt="You answer billing questions using lookup_invoice. Be brief. Do not show reasoning.",
    )


def policy_agent() -> Agent:
    return Agent(
        name="policy_agent", description="Answers questions about company policies.",
        model=make_model(), tools=[lookup_policy], callback_handler=None,
        system_prompt="You answer policy questions using lookup_policy. Be brief. Do not show reasoning.",
    )
