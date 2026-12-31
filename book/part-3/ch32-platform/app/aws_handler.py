"""AWS Lambda entry point of the platform (Function URL with AWS_IAM auth).

Two layers of identity: the SigV4 signature (Function URL, AWS_IAM) says the caller may invoke the function;
the X-User-Token header (signed by the platform's authorization server, key in SSM) says which user, with which
scopes. The user is never taken from the body.

    POST /chat     {"run_id", "message", "session"?, "faults"?}          scope support:chat
    POST /decide   {"approval_id", "approve"}                            scope support:approve
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import boto3
from botocore.config import Config

AUDIENCE = os.environ.get("AUDIENCE", "joedayz-platform")
_state: dict = {}


class LambdaCarrier:
    """The carrier API is another Lambda. Throttling it to zero concurrency is a real outage (scenario 5)."""

    def __init__(self, function_name: str):
        self.name = function_name
        self.client = boto3.client("lambda", config=Config(retries={"total_max_attempts": 1, "mode": "standard"},
                                                            read_timeout=5, connect_timeout=3))

    def tracking(self, order_id: str) -> dict:
        r = self.client.invoke(FunctionName=self.name, Payload=json.dumps({"order_id": order_id}).encode())
        if r.get("FunctionError"):
            raise RuntimeError(f"carrier error: {r['Payload'].read()[:100]!r}")
        return json.loads(r["Payload"].read())


def _boot():
    if _state:
        return _state
    from agentlab.federation import AuthorizationServer
    from agentlab.models import BedrockModel
    from agentlab.rag import TitanEmbedder
    from agentlab.telemetry import Telemetry
    from app.platform import Platform
    from app.stores_dynamodb import DynamoStores

    key = boto3.client("ssm").get_parameter(Name=os.environ["SSM_KEY"], WithDecryption=True)["Parameter"]["Value"]
    cache = Path("/tmp/embeddings-512.json")
    if not cache.exists():
        shutil.copy(Path(__file__).parent / "kb" / "embeddings-512.json", cache)
    tel = Telemetry("joedayz-platform", os.environ.get("VERSION", "1.0.0"))
    _state["auth"] = AuthorizationServer({AUDIENCE: {"support:chat", "support:approve"}}, key=key.encode())
    _state["tel"] = tel
    _state["platform"] = Platform(DynamoStores.from_names(json.loads(os.environ["TABLES"])),
                                  BedrockModel("us.amazon.nova-lite-v1:0"), BedrockModel("us.amazon.nova-micro-v1:0"),
                                  TitanEmbedder(cache=cache), LambdaCarrier(os.environ["CARRIER_FUNCTION"]),
                                  telemetry=tel, chaos=os.environ.get("CHAOS") == "1", hard_crash=True)
    return _state


def _export_spans(tel) -> None:
    """One JSON line per span in CloudWatch Logs; the lab computes the SLIs from these lines."""
    for s in tel.finished():
        print(json.dumps({"otel_span": s.name, "trace_id": format(s.context.trace_id, "032x"),
                          "span_id": format(s.context.span_id, "016x"),
                          "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                          "kind": s.kind.name, "status": s.status.status_code.name,
                          "duration_s": (s.end_time - s.start_time) / 1e9,
                          "service_version": s.resource.attributes.get("service.version"),
                          "attributes": dict(s.attributes or {})}, default=str))
    tel.spans.clear()


def _response(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(body, default=str)}


def handler(event, context):
    from dataclasses import asdict
    from agentlab.durable import ApprovalError
    from agentlab.federation import TokenRejected
    from app.platform import Faults

    state = _boot()
    path = event.get("rawPath", "")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    body = json.loads(event.get("body") or "{}")
    try:
        scope = "support:approve" if path == "/decide" else "support:chat"
        claims = state["auth"].verify(headers.get("x-user-token", ""), audience=AUDIENCE, required_scopes={scope})
    except TokenRejected as exc:
        return _response(exc.status, {"error": exc.reason})
    from app.platform import APPROVERS, USERS
    if claims["sub"] not in (APPROVERS if path == "/decide" else USERS):
        return _response(403, {"error": "unknown user"})
    try:
        if path == "/chat":
            result = state["platform"].handle(body["run_id"], claims["sub"], body["message"], body.get("session"),
                                              Faults(**body.get("faults", {})))
            return _response(200, asdict(result))
        if path == "/decide":
            return _response(200, state["platform"].decide(body["approval_id"], claims["sub"], bool(body["approve"])))
        return _response(404, {"error": f"unknown path {path}"})
    except ApprovalError as exc:
        return _response(409, {"error": str(exc)})
    finally:
        _export_spans(state["tel"])


def carrier_handler(event, context):
    """The carrier's tracking API (a separate function)."""
    carriers = {"1001": "FastShip", "1002": "AirParcel", "1003": "RoadRunner"}
    order = str(event.get("order_id", ""))
    carrier = carriers.get(order, "unknown")
    return {"carrier": carrier, "url": f"https://tracking.example.com/{carrier.lower()}/{order}"}
