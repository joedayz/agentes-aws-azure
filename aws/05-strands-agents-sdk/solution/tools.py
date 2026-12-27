"""Tools of the support agent. Same behavior as lesson 04, written with the @tool decorator."""
import json

import boto3
from strands import tool

from config import LAMBDA_NAME, REGION, knowledge_base_id

_lambda = boto3.client("lambda", region_name=REGION)
_kb = boto3.client("bedrock-agent-runtime", region_name=REGION)


def _call_lambda(tool_name: str, payload: dict) -> dict:
    response = _lambda.invoke(FunctionName=LAMBDA_NAME, Payload=json.dumps({"tool": tool_name, "input": payload}))
    return json.loads(response["Payload"].read())


# >>> SOLUTION: decorate each function with @tool. The docstring and type hints become the tool schema.
@tool
def get_order_status(order_id: str) -> dict:
    """Get status and delivery estimate of an order.

    Args:
        order_id: Order number, e.g. 1001.
    """
    return _call_lambda("get_order_status", {"order_id": order_id})


@tool
def create_support_ticket(summary: str) -> dict:
    """Open a support ticket.

    Args:
        summary: Short problem description.
    """
    return _call_lambda("create_support_ticket", {"summary": summary})


@tool
def search_policies(query: str) -> list[dict]:
    """Search the company handbook (vacation, remote work, security incidents).

    Args:
        query: What to look for.
    """
    result = _kb.retrieve(
        knowledgeBaseId=knowledge_base_id(),
        retrievalQuery={"text": query},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 3}},
    )
    return [{"text": r["content"]["text"], "source": r["location"]["s3Location"]["uri"]}
            for r in result["retrievalResults"]]
# <<< SOLUTION
