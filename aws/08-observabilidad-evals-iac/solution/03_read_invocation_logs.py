"""Read Bedrock invocation logs: which model, how many tokens, and whether prompt text was stored."""
import json

import boto3

LOG_GROUP = "/aws/bedrock/course-agent-tf-invocations"
logs = boto3.client("logs", region_name="us-east-1")

# >>> SOLUTION: use the filter_log_events paginator (a single call can return an empty first page)
events = [e for page in logs.get_paginator("filter_log_events").paginate(logGroupName=LOG_GROUP)
          for e in page["events"]]
# <<< SOLUTION

print("log events:", len(events))
for event in events:
    try:
        record = json.loads(event["message"])
    except json.JSONDecodeError:
        continue  # e.g. the permission check message Bedrock writes first
    if "modelId" not in record:
        continue
    print({
        "model": record["modelId"],
        "operation": record.get("operation"),
        "input_tokens": record.get("input", {}).get("inputTokenCount"),
        "output_tokens": record.get("output", {}).get("outputTokenCount"),
        "prompt_text_stored": "inputBodyJson" in record.get("input", {}),
    })
