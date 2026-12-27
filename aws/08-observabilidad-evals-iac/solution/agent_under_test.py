"""The agent that we observe and evaluate in this lesson. Local tools, no cloud resources."""
import os
import re

from strands import Agent, tool
from strands.models import BedrockModel

REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")

ORDERS = {"1001": "shipped, arrives in 2 days", "1002": "processing, arrives in 5 days"}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance.",
    "remote": "Remote work up to 3 days per week; 80 USD monthly internet stipend.",
}


@tool
def lookup_order(order_id: str) -> str:
    """Return the shipping status of an order.

    Args:
        order_id: Order number, e.g. 1001.
    """
    return ORDERS.get(order_id, "order not found")


@tool
def lookup_policy(topic: str) -> str:
    """Return a company policy.

    Args:
        topic: One of vacation, remote.
    """
    return POLICIES.get(topic.lower(), "policy not found")


def clean(text) -> str:
    return re.sub(r"<thinking>.*?</thinking>", "", str(text), flags=re.S).strip()


def make_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id=MODEL_ID, region_name=REGION),
        # BREAK_AGENT=1 simulates a bad release (tools not registered) so you can watch the evaluation fail.
        tools=[] if os.getenv("BREAK_AGENT") else [lookup_order, lookup_policy],
        callback_handler=None,
        system_prompt=(
            "You are a support assistant. Use lookup_order for orders and lookup_policy for policies. "
            "If you do not have the data, say you do not know. Be brief. Do not show reasoning."
        ),
    )
