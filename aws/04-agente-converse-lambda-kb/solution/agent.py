"""A support agent built directly on the Converse API: Lambda tools + Knowledge Base."""
import json
import re

import boto3

from config import LAMBDA_NAME, MODEL_ID, REGION, knowledge_base_id

runtime = boto3.client("bedrock-runtime", region_name=REGION)
agent_runtime = boto3.client("bedrock-agent-runtime", region_name=REGION)
lam = boto3.client("lambda", region_name=REGION)

SYSTEM = [{"text": (
    "You are a support assistant for Joedayz Cloud. Use get_order_status for order questions, "
    "create_support_ticket when the user asks to open a ticket, and search_policies for company "
    "policies (vacation, remote work, security incidents). If the answer is not in a tool result, "
    "say you do not know. Answer briefly and do not show your reasoning."
)}]


def tool(name, description, properties, required):
    return {"toolSpec": {"name": name, "description": description,
                         "inputSchema": {"json": {"type": "object", "properties": properties, "required": required}}}}


TOOL_CONFIG = {"tools": [
    tool("get_order_status", "Get status and delivery estimate of an order.",
         {"order_id": {"type": "string", "description": "Order number, e.g. 1001"}}, ["order_id"]),
    tool("create_support_ticket", "Open a support ticket.",
         {"summary": {"type": "string", "description": "Short problem description"}}, ["summary"]),
    tool("search_policies", "Search the company handbook (vacation, remote work, security).",
         {"query": {"type": "string", "description": "What to look for"}}, ["query"]),
]}


def run_tool(name: str, args: dict) -> dict:
    """Execute one tool requested by the model."""
    # >>> SOLUTION: search_policies calls bedrock-agent-runtime retrieve(); the other tools invoke the Lambda with {"tool", "input"}
    if name == "search_policies":
        result = agent_runtime.retrieve(
            knowledgeBaseId=knowledge_base_id(),
            retrievalQuery={"text": args["query"]},
            retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 3}},
        )
        return {"passages": [{"text": r["content"]["text"], "source": r["location"]["s3Location"]["uri"]}
                             for r in result["retrievalResults"]]}
    response = lam.invoke(FunctionName=LAMBDA_NAME, Payload=json.dumps({"tool": name, "input": args}))
    return json.loads(response["Payload"].read())
    # <<< SOLUTION


def clean(text: str) -> str:
    """Remove <thinking> blocks and <response> tags that some models add."""
    text = re.sub(r"<thinking>.*?</thinking>", "", text, flags=re.S)
    return re.sub(r"</?response>", "", text).strip()


def ask(messages: list, user_text: str, max_steps: int = 6) -> str:
    """Run one user turn. `messages` keeps the conversation, so it works as short-term memory."""
    messages.append({"role": "user", "content": [{"text": user_text}]})

    for _ in range(max_steps):
        # >>> SOLUTION: call runtime.converse() with system, messages and toolConfig, and append the assistant message
        response = runtime.converse(modelId=MODEL_ID, system=SYSTEM, messages=messages, toolConfig=TOOL_CONFIG)
        message = response["output"]["message"]
        messages.append(message)
        # <<< SOLUTION

        if response["stopReason"] != "tool_use":
            return clean("".join(b.get("text", "") for b in message["content"]))

        # >>> SOLUTION: run every toolUse block and send all results back in ONE user message
        results = []
        for block in message["content"]:
            if "toolUse" in block:
                use = block["toolUse"]
                print(f"   tool: {use['name']}({use['input']})")
                output = run_tool(use["name"], use["input"])
                results.append({"toolResult": {"toolUseId": use["toolUseId"], "content": [{"json": output}]}})
        messages.append({"role": "user", "content": results})
        # <<< SOLUTION

    return "Stopped: max steps reached."
