"""Run the agent and publish custom metrics (latency, tokens, tool calls) to CloudWatch."""
import time

import boto3

from agent_under_test import REGION, make_agent

NAMESPACE = "CourseAgents"
cloudwatch = boto3.client("cloudwatch", region_name=REGION)
QUESTIONS = ["Where is order 1001?", "How many vacation days do I have?", "Where is order 1002?"]

for question in QUESTIONS:
    agent = make_agent()
    start = time.perf_counter()
    result = agent(question)
    latency_ms = (time.perf_counter() - start) * 1000
    usage = result.metrics.accumulated_usage
    tool_calls = sum(t.call_count for t in result.metrics.tool_metrics.values())

    # >>> SOLUTION: call cloudwatch.put_metric_data() with LatencyMs, InputTokens, OutputTokens and ToolCalls under dimension Agent=support
    dims = [{"Name": "Agent", "Value": "support"}]
    cloudwatch.put_metric_data(
        Namespace=NAMESPACE,
        MetricData=[
            {"MetricName": "LatencyMs", "Value": latency_ms, "Unit": "Milliseconds", "Dimensions": dims},
            {"MetricName": "InputTokens", "Value": usage["inputTokens"], "Unit": "Count", "Dimensions": dims},
            {"MetricName": "OutputTokens", "Value": usage["outputTokens"], "Unit": "Count", "Dimensions": dims},
            {"MetricName": "ToolCalls", "Value": tool_calls, "Unit": "Count", "Dimensions": dims},
        ],
    )
    # <<< SOLUTION
    print(f"published: {question!r} latency={latency_ms:.0f}ms in={usage['inputTokens']} out={usage['outputTokens']} tools={tool_calls}")
