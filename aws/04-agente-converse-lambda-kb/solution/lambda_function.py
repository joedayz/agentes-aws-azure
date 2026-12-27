"""Tools Lambda. The agent invokes it directly with {"tool": name, "input": {...}}."""
import os

import boto3

ORDERS = {
    "1001": {"status": "shipped", "eta": "2 days"},
    "1002": {"status": "processing", "eta": "5 days"},
}


def get_order_status(order_id: str) -> dict:
    order = ORDERS.get(str(order_id))
    if not order:
        return {"found": False, "message": f"Order {order_id} was not found."}
    return {"found": True, "order_id": str(order_id), **order}


def create_support_ticket(summary: str) -> dict:
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


def search_policies(query: str) -> dict:
    """Search the lesson 03 Knowledge Base. Used by lesson 06, where the Gateway cannot front an S3 Vectors KB."""
    kb_id = os.environ.get("KB_ID")
    if not kb_id:
        return {"error": "KB_ID is not configured"}
    client = boto3.client("bedrock-agent-runtime")
    result = client.retrieve(
        knowledgeBaseId=kb_id,
        retrievalQuery={"text": query},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 3}},
    )
    return {"passages": [r["content"]["text"] for r in result["retrievalResults"]]}


TOOLS = {
    "get_order_status": get_order_status,
    "create_support_ticket": create_support_ticket,
    "search_policies": search_policies,
}


def lambda_handler(event, context):
    # Direct call from the agent (lesson 04): {"tool": name, "input": {...}}
    name, args = event.get("tool"), event.get("input", {})
    if name is None:
        # Call from AgentCore Gateway (lesson 06): the event holds the arguments and the
        # tool name is in the client context, formatted "<target>___<tool>".
        custom = getattr(getattr(context, "client_context", None), "custom", None) or {}
        name, args = custom.get("bedrockAgentCoreToolName", "").split("___")[-1], event
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"Unknown tool {name}"}
    try:
        return tool(**args)
    except TypeError as e:  # wrong or missing arguments from the model
        return {"error": str(e)}
