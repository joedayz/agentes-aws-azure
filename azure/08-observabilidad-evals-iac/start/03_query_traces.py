"""Query Application Insights with KQL: one row per request, with model calls, tool calls, tokens and latency."""
import json
import os
import subprocess

import config  # noqa: F401  (loads .iac.env)

# TODO: a KQL query over the dependencies table that groups the spans of the last hour by operation_Id (one trace per request)
raise NotImplementedError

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
