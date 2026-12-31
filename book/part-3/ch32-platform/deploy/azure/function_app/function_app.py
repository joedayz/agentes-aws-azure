"""Azure Functions entry point of the platform (Flex Consumption, Python v2 model).

Identity: the function key (x-functions-key) lets the caller reach the app; the X-User-Token header, signed
with the key in Key Vault (app setting resolved through a Key Vault reference), says which user. The carrier
route stands in for a public carrier API and is anonymous; disabling it is the outage of scenario 5.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path

import azure.functions as func
import httpx

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)
AUDIENCE = "joedayz-platform"
_state: dict = {}


class HttpCarrier:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")
        self.http = httpx.Client(timeout=5)

    def tracking(self, order_id: str) -> dict:
        r = self.http.get(f"{self.base}/{order_id}")
        r.raise_for_status()
        return r.json()


def _boot() -> dict:
    if _state:
        return _state
    from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter
    from agentlab.federation import AuthorizationServer
    from agentlab.models import AzureOpenAIModel
    from agentlab.rag import AzureOpenAIEmbedder
    from agentlab.telemetry import Telemetry
    from app.platform import Platform
    from app.stores_cosmos import CosmosStores

    endpoint = os.environ["AI_ENDPOINT"]
    cache = Path("/tmp/embeddings-azure.json")
    if not cache.exists():
        shutil.copy(Path(__file__).parent / "app" / "kb" / "embeddings-azure.json", cache)
    tel = Telemetry("joedayz-platform", os.environ.get("VERSION", "1.0.0"), provider="azure.ai.openai",
                    server_address=endpoint.split("//")[1].strip("/"),
                    exporters=[AzureMonitorTraceExporter(connection_string=os.environ["APPLICATIONINSIGHTS_CONNECTION_STRING"])])
    from opentelemetry import trace
    trace.set_tracer_provider(tel.provider_sdk)          # the exporter reads the global provider's resource
    chat = os.environ["CHAT_DEPLOYMENT"]
    _state["auth"] = AuthorizationServer({AUDIENCE: {"support:chat", "support:approve"}}, key=os.environ["TOKEN_KEY"].encode())
    _state["tel"] = tel
    _state["platform"] = Platform(
        CosmosStores.connect(os.environ["COSMOS_ENDPOINT"]),
        AzureOpenAIModel(endpoint, chat, reasoning_effort="minimal"), AzureOpenAIModel(endpoint, chat, reasoning_effort="minimal"),
        AzureOpenAIEmbedder(endpoint, os.environ["EMBED_DEPLOYMENT"], cache=cache),
        HttpCarrier(f"https://{os.environ['WEBSITE_HOSTNAME']}/api/carrier"), telemetry=tel,
        chaos=os.environ.get("CHAOS") == "1", hard_crash=True, min_cosine=float(os.environ["MIN_COSINE"]),
        provider="azure.ai.openai")
    return _state


def _json(status: int, body: dict) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body, default=str), status_code=status, mimetype="application/json")


def _handle(req: func.HttpRequest, path: str) -> func.HttpResponse:
    from agentlab.durable import ApprovalError
    from agentlab.federation import TokenRejected
    from app.platform import APPROVERS, USERS, Faults

    state = _boot()
    try:
        scope = "support:approve" if path == "decide" else "support:chat"
        claims = state["auth"].verify(req.headers.get("x-user-token", ""), audience=AUDIENCE, required_scopes={scope})
    except TokenRejected as exc:
        return _json(exc.status, {"error": exc.reason})
    if claims["sub"] not in (APPROVERS if path == "decide" else USERS):
        return _json(403, {"error": "unknown user"})
    body = req.get_json()
    try:
        if path == "chat":
            result = state["platform"].handle(body["run_id"], claims["sub"], body["message"], body.get("session"),
                                              Faults(**body.get("faults", {})))
            return _json(200, asdict(result))
        return _json(200, state["platform"].decide(body["approval_id"], claims["sub"], bool(body["approve"])))
    except ApprovalError as exc:
        return _json(409, {"error": str(exc)})
    finally:
        state["tel"].provider_sdk.force_flush(5000)      # ship this request's spans to Application Insights
        state["tel"].spans.clear()


@app.route(route="chat", methods=["POST"])
def chat(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "chat")


@app.route(route="decide", methods=["POST"])
def decide(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "decide")


@app.route(route="carrier/{order_id}", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def carrier(req: func.HttpRequest) -> func.HttpResponse:
    carriers = {"1001": "FastShip", "1002": "AirParcel", "1003": "RoadRunner"}
    order = req.route_params.get("order_id", "")
    name = carriers.get(order, "unknown")
    return _json(200, {"carrier": name, "url": f"https://tracking.example.com/{name.lower()}/{order}"})
