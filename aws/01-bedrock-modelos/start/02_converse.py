"""Single-turn call with the Converse API."""
import boto3

from config import MODEL_ID, REGION

runtime = boto3.client("bedrock-runtime", region_name=REGION)

# TODO: call runtime.converse() with modelId, a system prompt, one user message and inferenceConfig
response = runtime.converse(
    modelId=MODEL_ID,
    system=[{"text": "You are a concise assistant. Answer in one sentence."}],
    messages=[{"role": "user", "content": [{"text": "What is an AI agent?"}]}],
    inferenceConfig={"maxTokens": 200, "temperature": 0.2},
)
raise NotImplementedError

print(response["output"]["message"]["content"][0]["text"])
usage = response["usage"]
print(f"\ntokens in={usage['inputTokens']} out={usage['outputTokens']} stop={response['stopReason']}")
