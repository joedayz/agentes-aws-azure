"""The scenarios' client for the AWS deployment: SigV4-signed calls to the Function URL, user tokens signed with
the platform key, and inspection of effects straight from DynamoDB (as an auditor would)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

CH32 = Path(__file__).parent.parent.parent
sys.path.insert(0, str(CH32))

from agentlab.federation import AuthorizationServer              # noqa: E402
from app.stores_dynamodb import DynamoStores                      # noqa: E402

AUDIENCE = "joedayz-platform"
SCOPES = {"ana": {"support:chat"}, "luis": {"support:chat"}, "sofia": {"support:approve"}}


class AwsClient:
    def __init__(self, outputs: dict, region: str = "us-east-1"):
        self.o, self.region = outputs, region
        self.session = boto3.Session(region_name=region)
        key = self.session.client("ssm").get_parameter(Name=outputs["ssm_key"], WithDecryption=True)["Parameter"]["Value"]
        self.auth = AuthorizationServer({AUDIENCE: {"support:chat", "support:approve"}}, key=key.encode())
        self.stores = DynamoStores.from_names(outputs["tables"], region)
        self.lam = self.session.client("lambda")
        self.http = httpx.Client(timeout=120)
        self.started = time.time()

    @classmethod
    def from_terraform(cls, folder: Path) -> "AwsClient":
        out = json.loads(subprocess.run(["terraform", "output", "-json"], cwd=folder, check=True, capture_output=True,
                                        text=True).stdout)
        return cls({k: v["value"] for k, v in out.items()})

    def _post(self, path: str, user: str, body: dict) -> tuple[int, dict]:
        url = self.o["url"].rstrip("/") + path
        data = json.dumps(body)
        token = self.auth.issue(user, AUDIENCE, SCOPES.get(user, {"support:chat"}))
        req = AWSRequest(method="POST", url=url, data=data,
                         headers={"content-type": "application/json", "x-user-token": token})
        SigV4Auth(self.session.get_credentials().get_frozen_credentials(), "lambda", self.region).add_auth(req)
        r = self.http.post(url, content=data, headers=dict(req.headers))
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
                status, body = self._post("/chat", user, {"run_id": run_id, "message": message, "session": session,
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
        status, body = self._post("/decide", approver, {"approval_id": approval_id, "approve": approve})
        return body if status == 200 else {"error": body.get("error", status), "http_status": status}

    def set_carrier_down(self, down: bool) -> None:
        name = self.o["carrier_function"]
        if down:
            self.lam.put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=0)
        else:
            self.lam.delete_function_concurrency(FunctionName=name)
        time.sleep(3)                                        # let the change propagate

    def refunds(self, order_id: str) -> list:
        return self.stores.ledger.refunds(order_id)

    def audit(self, session_prefix: str) -> list[dict]:
        return [r for r in self.stores.audit.records() if str(r.get("session", "")).startswith(session_prefix)]

    def approval(self, approval_id: str):
        return self.stores.approvals.get(approval_id)

    def spans(self) -> list[dict]:
        """The platform's spans, read back from CloudWatch Logs with Logs Insights."""
        logs = self.session.client("logs")
        time.sleep(10)                                       # log ingestion delay
        q = logs.start_query(logGroupName=self.o["log_group"], startTime=int(self.started) - 60,
                             endTime=int(time.time()) + 60, limit=10000,
                             queryString='fields @message | filter @message like /"otel_span"/')["queryId"]
        while True:
            r = logs.get_query_results(queryId=q)
            if r["status"] in ("Complete", "Failed", "Cancelled"):
                break
            time.sleep(1)
        return [json.loads(next(f["value"] for f in row if f["field"] == "@message")) for row in r["results"]]

    def slis(self) -> dict:
        from agentlab.costs import cost_usd
        from agentlab.models import Usage
        from agentlab.slo import percentile
        spans = self.spans()
        agents = [s for s in spans if s["attributes"].get("gen_ai.operation.name") == "invoke_agent"]
        chats = [s for s in spans if s["attributes"].get("gen_ai.operation.name") == "chat"]
        cost = sum(cost_usd(c["attributes"].get("gen_ai.request.model", ""),
                            Usage(int(c["attributes"].get("gen_ai.usage.input_tokens", 0)),
                                  int(c["attributes"].get("gen_ai.usage.output_tokens", 0)))) for c in chats)
        durations = [s["duration_s"] for s in agents]
        return {"turns (invoke_agent spans in CloudWatch)": len(agents),
                "turns with error.type": sum("error.type" in s["attributes"] for s in agents),
                "latency_p50_s": percentile(durations, 50), "latency_p95_s": percentile(durations, 95),
                "model calls": len(chats), "model call errors": sum("error.type" in c["attributes"] for c in chats),
                "input tokens / turn": sum(int(c["attributes"].get("gen_ai.usage.input_tokens", 0)) for c in chats) / max(len(agents), 1),
                "model cost / turn USD": cost / max(len(agents), 1),
                "tool calls": sum(1 for s in spans if s["attributes"].get("gen_ai.operation.name") == "execute_tool")}

    def audit_intact(self) -> bool:
        return self.stores.audit.verify()[0]
