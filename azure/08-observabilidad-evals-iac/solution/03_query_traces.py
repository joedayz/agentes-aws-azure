"""Query Application Insights with KQL: one row per request, with model calls, tool calls, tokens and latency."""
import json
import os
import subprocess

import config  # noqa: F401  (loads .iac.env)

# >>> SOLUTION: a KQL query over the dependencies table that groups the spans of the last hour by operation_Id (one trace per request)
QUERY = """
dependencies
| where timestamp > ago(1h)
| extend tokens_in = toint(customDimensions['gen_ai.usage.input_tokens']),
         tokens_out = toint(customDimensions['gen_ai.usage.output_tokens'])
| summarize
    started = min(timestamp),
    question = anyif(tostring(customDimensions['course.question_id']), name == 'support-request'),
    latency_ms = maxif(duration, name == 'support-request'),
    model_calls = countif(name startswith 'chat '),
    tools = make_set_if(substring(name, 13), name startswith 'execute_tool '),
    tokens_in = sumif(tokens_in, name startswith 'chat '),
    tokens_out = sumif(tokens_out, name startswith 'chat ')
    by operation_Id
| where isnotempty(question)
| order by started asc
"""
# <<< SOLUTION

result = subprocess.run(
    ["az", "monitor", "app-insights", "query", "-g", os.environ["RG_IAC"], "-a", os.environ["INSIGHTS"],
     "--analytics-query", QUERY, "-o", "json"],
    capture_output=True, text=True, check=True)
table = json.loads(result.stdout)["tables"][0]
columns = [c["name"] for c in table["columns"]]
rows = [dict(zip(columns, row)) for row in table["rows"]]

print(f"{'question':<34} {'latency':>8} {'model':>5} {'in':>5} {'out':>5}  tools")
for r in rows:
    print(f"{r['question']:<34} {r['latency_ms']:>6.0f}ms {r['model_calls']:>5} {r['tokens_in']:>5} {r['tokens_out']:>5}  {r['tools']}")
print(f"\n{len(rows)} requests, {sum(r['tokens_in'] + r['tokens_out'] for r in rows)} tokens in total."
      " Telemetry can take 2 to 5 minutes to appear.")
