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


# TODO: decorate each function with @tool. The docstring and type hints become the tool schema.
raise NotImplementedError
