"""Let the lesson 04 Lambda search the lesson 03 Knowledge Base (tool `search_policies`).

Adds a least-privilege inline policy and the KB_ID variable. Safe to run more than once.
"""
import json
import time
from pathlib import Path

import boto3

REGION = "us-east-1"
LAMBDA_NAME = "course-agent-tools"
LAMBDA_ROLE = "course-agent-lambda-role"
LESSON_03 = Path(__file__).parent.parent.parent / "03-bedrock-knowledge-bases"
LESSON_04 = Path(__file__).parent.parent.parent / "04-agente-converse-lambda-kb" / "solution"

kb_id = next(json.loads(p.read_text())["kb_id"] for p in
             [LESSON_03 / "solution" / ".state.json", LESSON_03 / "start" / ".state.json"] if p.exists())
account = boto3.client("sts").get_caller_identity()["Account"]
iam = boto3.client("iam")
lam = boto3.client("lambda", region_name=REGION)

# TODO: allow bedrock:Retrieve on this Knowledge Base only and set KB_ID on the function
raise NotImplementedError
lam.get_waiter("function_updated_v2").wait(FunctionName=LAMBDA_NAME)
time.sleep(8)  # IAM propagation

result = lam.invoke(FunctionName=LAMBDA_NAME, Payload=json.dumps({"tool": "search_policies", "input": {"query": "vacation"}}))
print("search_policies ->", result["Payload"].read().decode()[:120])
