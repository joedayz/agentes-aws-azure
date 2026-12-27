"""Streaming response with converse_stream."""
import boto3

from config import MODEL_ID, REGION

runtime = boto3.client("bedrock-runtime", region_name=REGION)

# TODO: call runtime.converse_stream() with a user message asking for a 3-line poem about the cloud
response = runtime.converse_stream(
    modelId=MODEL_ID,
    messages=[{"role": "user", "content": [{"text": "Write a 3-line poem about the cloud."}]}],
    inferenceConfig={"maxTokens": 200},
)
raise NotImplementedError

for event in response["stream"]:
    if "contentBlockDelta" in event:
        print(event["contentBlockDelta"]["delta"].get("text", ""), end="", flush=True)
print()
