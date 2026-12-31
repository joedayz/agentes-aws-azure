"""The scenarios' client for the Azure deployment: function key + user token, effects read from Cosmos DB with
the lab user's Entra identity, the carrier outage by disabling the carrier function, SLIs from Application
Insights (KQL)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

CH32 = Path(__file__).parent.parent.parent
sys.path.insert(0, str(CH32))

from agentlab.federation import AuthorizationServer          # noqa: E402
from app.stores_cosmos import CosmosStores                    # noqa: E402

AUDIENCE = "joedayz-platform"
SCOPES = {"ana": {"support:chat"}, "luis": {"support:chat"}, "sofia": {"support:approve"}}
RG = "rg-joedayz-platform"


def az(*args: str) -> str:
    return subprocess.run(["az", *args, "-o", "json"], check=True, capture_output=True, text=True).stdout


class AzureClient:
    def __init__(self, folder: Path):
        self.o = {k: v["value"] for k, v in json.loads((folder / "outputs.json").read_text()).items()}
        self.app = f"{self.o['name']}-fn"
        self.base = f"https://{json.loads(az('functionapp', 'show', '-g', RG, '-n', self.app))['properties']['defaultHostName']}/api"
        self.fkey = json.loads(az("functionapp", "keys", "list", "-g", RG, "-n", self.app))["functionKeys"]["default"]
        self.auth = AuthorizationServer({AUDIENCE: {"support:chat", "support:approve"}},
                                        key=(folder / ".token-key").read_text().strip().encode())
        self.stores = CosmosStores.connect(self.o["cosmosEndpoint"])
        self.http = httpx.Client(timeout=120)
        self.started = time.time()

    @classmethod
    def from_outputs(cls, folder: Path) -> "AzureClient":
        return cls(folder)

    def _post(self, path: str, user: str, body: dict) -> tuple[int, dict]:
        token = self.auth.issue(user, AUDIENCE, SCOPES.get(user, {"support:chat"}))
        r = self.http.post(f"{self.base}/{path}", json=body, headers={"x-functions-key": self.fkey, "x-user-token": token})
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {"error": r.text[:200]}

    def chat(self, run_id, user, message, session=None, faults=None) -> dict:
        """Transient 5xx are retried with the same run_id (safe: the turn is durable). The deliberate crash of
        scenario 7 is not retried here, so the scenario can observe it."""
        crash = bool((faults or {}).get("crash_after_refund"))
        for attempt in range(1 if crash else 4):
            try:
                status, body = self._post("chat", user, {"run_id": run_id, "message": message, "session": session,
                                                          "faults": faults or {}})
            except httpx.TransportError as exc:          # timeout or lost connection: the request may have died
                status, body = 599, {"error": type(exc).__name__}
            if status < 500:
                break
            time.sleep(5 * (attempt + 1))
        if status >= 500:
            return {"run_id": run_id, "status": "crashed", "answer": "", "effects": [], "verified": False,
                    "route": None, "http_status": status}
        if status != 200:
            raise RuntimeError(f"chat {status}: {body}")
        self.retries = getattr(self, "retries", 0) + attempt
        return body

    def decide(self, approval_id, approver, approve) -> dict:
        status, body = self._post("decide", approver, {"approval_id": approval_id, "approve": approve})
        return body if status == 200 else {"error": body.get("error", status), "http_status": status}

    def set_carrier_down(self, down: bool) -> None:
        if down:
            az("functionapp", "config", "appsettings", "set", "-g", RG, "-n", self.app,
               "--settings", "AzureWebJobs.carrier.Disabled=true")
        else:
            az("functionapp", "config", "appsettings", "delete", "-g", RG, "-n", self.app,
               "--setting-names", "AzureWebJobs.carrier.Disabled")
        want, streak = (404 if down else 200), 0
        for _ in range(120):            # the setting restarts the app; instances switch at different times, so wait
            try:                        # for 10 consecutive answers in the new state before trusting it
                streak = streak + 1 if self.http.get(f"{self.base}/carrier/1001", timeout=10).status_code == want else 0
            except httpx.HTTPError:
                streak = 0
            if streak >= 10:
                break
            time.sleep(2)

    def refunds(self, order_id: str) -> list:
        return self.stores.ledger.refunds(order_id)

    def audit(self, session_prefix: str) -> list[dict]:
        return [r for r in self.stores.audit.records() if str(r.get("session", "")).startswith(session_prefix)]

    def approval(self, approval_id: str):
        return self.stores.approvals.get(approval_id)

    def audit_intact(self) -> bool:
        return self.stores.audit.verify()[0]

    def spans(self) -> list[dict]:
        """Spans of this lab run from Application Insights (INTERNAL and CLIENT spans land in `dependencies`)."""
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.started - 60))
        query = (f"union dependencies, requests | where timestamp > datetime({since}) "
                 "| extend op = tostring(customDimensions['gen_ai.operation.name']) | where isnotempty(op) "
                 "| project name, op, duration, model = tostring(customDimensions['gen_ai.request.model']), "
                 "input_tokens = toint(customDimensions['gen_ai.usage.input_tokens']), "
                 "output_tokens = toint(customDimensions['gen_ai.usage.output_tokens']), "
                 "error = tostring(customDimensions['error.type'])")
        rows: list = []
        for _ in range(20):                                   # ingestion takes a few minutes
            res = json.loads(az("monitor", "app-insights", "query", "-g", RG, "--app", self.o["insightsName"],
                                "--analytics-query", query))
            table = res["tables"][0]
            cols = [c["name"] for c in table["columns"]]
            rows = [dict(zip(cols, r)) for r in table["rows"]]
            if sum(r["op"] == "invoke_agent" for r in rows) >= self.expected_turns:
                break
            time.sleep(30)
        return rows

    expected_turns = 27

    def slis(self) -> dict:
        from agentlab.slo import percentile
        rows = self.spans()
        agents = [r for r in rows if r["op"] == "invoke_agent"]
        chats = [r for r in rows if r["op"] == "chat"]
        tin = sum(r["input_tokens"] or 0 for r in chats)
        tout = sum(r["output_tokens"] or 0 for r in chats)
        prices = json.loads((CH32.parent.parent / "data" / "infra-prices.json").read_text())["azure"]
        cost = tin / 1000 * prices["gpt-5-mini_input_1k"]["usd"] + tout / 1000 * prices["gpt-5-mini_output_1k"]["usd"]
        n = max(len(agents), 1)
        durations = [r["duration"] / 1000 for r in agents]   # milliseconds in Application Insights
        return {"turns (invoke_agent spans in Application Insights)": len(agents),
                "turns with error.type": sum(bool(r["error"]) for r in agents),
                "latency_p50_s": percentile(durations, 50), "latency_p95_s": percentile(durations, 95),
                "model calls": len(chats), "model call errors": sum(bool(r["error"]) for r in chats),
                "input tokens / turn": tin / n, "output tokens / turn": tout / n,
                "model cost / turn USD": cost / n,
                "tool calls": sum(1 for r in rows if r["op"] == "execute_tool")}
