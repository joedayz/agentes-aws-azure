"""One tool-use round trip. This is the building block of every agent."""
import boto3

from config import MODEL_ID, REGION

runtime = boto3.client("bedrock-runtime", region_name=REGION)

TOOL_CONFIG = {
    "tools": [
        {
            "toolSpec": {
                "name": "get_weather",
                "description": "Get the current weather for a city.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {"city": {"type": "string"}},
                        "required": ["city"],
                    }
                },
            }
        }
    ]
}


def get_weather(city: str) -> dict:
    return {"city": city, "temp_c": 22, "sky": "sunny"}  # fake data


messages = [{"role": "user", "content": [{"text": "What is the weather in Lima?"}]}]
first = runtime.converse(modelId=MODEL_ID, messages=messages, toolConfig=TOOL_CONFIG)
messages.append(first["output"]["message"])
print("stopReason:", first["stopReason"])

if first["stopReason"] == "tool_use":
    # TODO: find the toolUse block, run get_weather, append a user message with a toolResult block
    tool_use = next(b["toolUse"] for b in first["output"]["message"]["content"] if "toolUse" in b)
    print("model asked for:", tool_use["name"], tool_use["input"])
    result = get_weather(**tool_use["input"])
    messages.append(
        {
            "role": "user",
            "content": [{"toolResult": {"toolUseId": tool_use["toolUseId"], "content": [{"json": result}]}}],
        }
    )
    raise NotImplementedError
    final = runtime.converse(modelId=MODEL_ID, messages=messages, toolConfig=TOOL_CONFIG)
    print(final["output"]["message"]["content"][0]["text"])
