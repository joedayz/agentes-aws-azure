"""Chat with the deployed AgentCore Runtime using boto3 and print the answer and tool calls."""
import json
import os
import re
import subprocess
import sys
import uuid

import boto3

REGION = os.getenv("AWS_REGION", "us-east-1")
PROJECT_DIR = os.path.join(os.path.dirname(__file__), "SupportAgent")


def resource_arn(kind: str) -> str:
    """ARN of a deployed resource ("runtime", "memory", ...) from `agentcore status --json`."""
    out = subprocess.run(["agentcore", "status", "--json"], cwd=PROJECT_DIR, capture_output=True, text=True, check=True)
    resources = json.loads(out.stdout[out.stdout.index("{"):])["resources"]
    return next(r["arn"] for r in resources if r["resourceType"] == kind)


def runtime_arn() -> str:
    """Runtime ARN from RUNTIME_ARN, or from the deployed project."""
    return os.getenv("RUNTIME_ARN") or resource_arn("runtime")


def ask(client, arn: str, session_id: str, actor_id: str, prompt: str) -> tuple[str, list[str]]:
    # >>> SOLUTION: call client.invoke_agent_runtime() with runtimeSessionId and a JSON payload {"prompt", "actorId"}
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        payload=json.dumps({"prompt": prompt, "actorId": actor_id}).encode(),
    )
    # <<< SOLUTION
    text, tools = "", []
    for line in response["response"].iter_lines():
        if not line.startswith(b"data: "):
            continue
        try:
            event = json.loads(line[6:]).get("event", {})
        except json.JSONDecodeError:
            continue
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        text += delta.get("text", "")
        start = event.get("contentBlockStart", {}).get("start", {})
        if "toolUse" in start:
            tools.append(start["toolUse"]["name"])
    text = re.sub(r"<thinking>.*?</thinking>", "", text, flags=re.S)  # some models add their reasoning
    return text.strip(), tools


if __name__ == "__main__":
    client = boto3.client("bedrock-agentcore", region_name=REGION)
    arn = runtime_arn()
    session = sys.argv[1] if len(sys.argv) > 1 else f"course-session-{uuid.uuid4().hex}"
    actor = "ana"
    for question in ["What is the status of order 1001?", "Open a ticket: my invoice is wrong.",
                     "What was the number of the first order I asked about?", "How many vacation days do employees get?"]:
        answer, tools = ask(client, arn, session, actor, question)
        print(f"Q: {question}\n   tools: {tools}\n   A: {answer}\n")
