"""The capstone support agent: a supervisor with two specialists, a guardrail and evidence for evaluation.

    supervisor (guardrail) --> orders specialist   --> Lambda: get_order_status, create_support_ticket
                           +--> policies specialist --> Knowledge Base (S3 Vectors): search_handbook
"""
import json
import os
import re

import boto3
from strands import Agent, tool
from strands.models import BedrockModel

from config import MODEL_ID, outputs

cfg = outputs()
_lambda = boto3.client("lambda", region_name=cfg["region"])
_kb = boto3.client("bedrock-agent-runtime", region_name=cfg["region"])


def clean(text) -> str:
    """Remove the <thinking> blocks and <response> tags that Nova adds to some answers."""
    text = re.sub(r"<thinking>.*?</thinking>", "", str(text), flags=re.S)
    return re.sub(r"</?response>", "", text).strip()


def _model(guardrail: bool = False) -> BedrockModel:
    extra = {"guardrail_id": cfg["guardrail_id"], "guardrail_version": cfg["guardrail_version"]} if guardrail else {}
    return BedrockModel(model_id=MODEL_ID, region_name=cfg["region"], **extra)


def _call_lambda(name: str, payload: dict) -> dict:
    response = _lambda.invoke(FunctionName=cfg["lambda_name"], Payload=json.dumps({"tool": name, "input": payload}))
    return json.loads(response["Payload"].read())


# ---------- Tools ----------

@tool
def get_order_status(order_id: str) -> dict:
    """Get the status and delivery estimate of an order.

    Args:
        order_id: Order number, 4 digits, e.g. 1001.
    """
    return _call_lambda("get_order_status", {"order_id": order_id})


@tool
def create_support_ticket(summary: str) -> dict:
    """Open a support ticket.

    Args:
        summary: Short problem description, 5 to 300 characters.
    """
    return _call_lambda("create_support_ticket", {"summary": summary})


@tool
def search_handbook(query: str) -> list[dict]:
    """Search the company handbook (vacation, remote work, security, expenses, onboarding, equipment).

    Args:
        query: What to look for.
    """
    result = _kb.retrieve(
        knowledgeBaseId=cfg["knowledge_base_id"],
        retrievalQuery={"text": query},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 3}},
    )
    return [{"text": r["content"]["text"], "source": r["location"]["s3Location"]["uri"].rsplit("/", 1)[-1]}
            for r in result["retrievalResults"]]


# ---------- Agents ----------

SCOPE = "If the answer is not in your tool results, say you do not know. Be brief."


def orders_specialist() -> Agent:
    return Agent(model=_model(), tools=[get_order_status, create_support_ticket], callback_handler=None,
                 system_prompt="You handle orders and support tickets with your tools. " + SCOPE)


def policies_specialist() -> Agent:
    return Agent(model=_model(), tools=[search_handbook], callback_handler=None,
                 system_prompt="You answer company policy questions with search_handbook and name the source file. " + SCOPE)


def make_supervisor() -> Agent:
    """Each call builds a fresh supervisor; reuse the returned object to keep the conversation (memory)."""

    @tool
    def orders(question: str) -> str:
        """Ask the orders specialist: order status, delivery, and opening support tickets.

        Args:
            question: A complete, self-contained question including any order number.
        """
        return clean(orders_specialist()(question))

    @tool
    def policies(question: str) -> str:
        """Ask the policies specialist: vacation, remote work, security, expenses, onboarding, equipment.

        Args:
            question: A complete, self-contained question.
        """
        return clean(policies_specialist()(question))

    # BREAK_AGENT=1 simulates a bad release (no specialists) to check that the evaluation catches it.
    specialists = [] if os.getenv("BREAK_AGENT") else [orders, policies]
    return Agent(
        model=_model(guardrail=True),
        tools=specialists,
        callback_handler=None,
        system_prompt=(
            "You are the Joedayz Cloud support supervisor. Send each part of the user request to the right specialist "
            "and combine their answers into one short reply. Specialists cannot see the conversation, so include every "
            "detail they need. Never invent data: if no specialist knows, say you do not know."
        ),
    )


def call_counts(result) -> dict[str, int]:
    """Calls per specialist. Strands metrics are cumulative for the whole conversation of one agent."""
    return {name: m.call_count for name, m in result.metrics.tool_metrics.items()}


def specialists_used(result, before: dict[str, int] | None = None) -> list[str]:
    """Specialists called in this turn: compare with the counts before the turn."""
    before = before or {}
    return sorted(name for name, count in call_counts(result).items() if count > before.get(name, 0))
