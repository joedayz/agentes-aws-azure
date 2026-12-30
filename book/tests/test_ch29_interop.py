"""Chapter 29 controls: audience-bound tokens, token exchange, MCP tools behind the gateway, manifest pinning,
and an A2A server that takes the user from the token. Real HTTP on localhost; no cloud, scripted models."""
import asyncio
import json
import tempfile
import time
from pathlib import Path

import pytest

pytest.importorskip("mcp")
pytest.importorskip("a2a")
jwt = pytest.importorskip("jwt")

from agentlab import ModelResponse, ToolCall                                     # noqa: E402
from agentlab.domain import order_context                                       # noqa: E402
from agentlab.federation import ISSUER, AuthorizationServer, TokenRejected, actor_chain   # noqa: E402
from agentlab.guards import looks_like_injection                                # noqa: E402
from agentlab.mcp_bridge import MCPToolSource, to_tools                         # noqa: E402
from agentlab.models import ScriptedModel                                       # noqa: E402
from agentlab.security import pin, verify_manifest                              # noqa: E402
from agentlab.support import RESOLVERS, TOOLS, SupportAgent                     # noqa: E402
from conftest import BOOK, chapter_module                                       # noqa: E402

services = chapter_module("ch29-interop", "services", part="part-3")
_dir = BOOK / "part-3" / "ch29-interop"

SHIP = {"honest": "http://127.0.0.1:8871/mcp", "rug-pull": "http://127.0.0.1:8872/mcp",
        "shadow": "http://127.0.0.1:8873/mcp"}
SUPPORT = "http://127.0.0.1:8890"
AUTH = AuthorizationServer({**{u: {"shipping:read"} for u in SHIP.values()}, SUPPORT: {"support:chat"},
                            "frontdesk": {"support:chat"}})
LOCAL = [t for t in TOOLS if t.name != "search_handbook"]
RES = {**RESOLVERS, "get_carrier": order_context, "get_tracking_url": order_context}


@pytest.fixture(scope="module")
def servers():
    logs = {}
    for i, (variant, url) in enumerate(SHIP.items()):
        app, logs[variant] = services.shipping_app(variant, AUTH, url)
        services.serve(app, 8871 + i)
    return logs


def listing(variant):
    url = SHIP[variant]
    return MCPToolSource(url, lambda: AUTH.issue("t", url, {"shipping:read"})).list_tools()


# ---------- tokens ----------

def test_tokens_are_bound_to_one_audience_and_expire():
    t = AUTH.issue("ana", SUPPORT, {"support:chat"})
    assert AUTH.verify(t, SUPPORT)["sub"] == "ana"
    with pytest.raises(TokenRejected, match="not issued for"):
        AUTH.verify(t, SHIP["honest"])
    with pytest.raises(TokenRejected, match="expired"):
        AUTH.verify(AUTH.issue("ana", SUPPORT, {"support:chat"}, ttl=-5), SUPPORT)
    forged = jwt.encode({"iss": ISSUER, "sub": "ana", "aud": SUPPORT, "exp": int(time.time()) + 60},
                        b"another-key-0123456789abcdef0123", algorithm="HS256")
    with pytest.raises(TokenRejected, match="invalid"):
        AUTH.verify(forged, SUPPORT)


def test_scopes_are_granted_per_audience_and_never_widened():
    with pytest.raises(TokenRejected, match="not granted"):
        AUTH.issue("ana", SUPPORT, {"support:chat", "refunds:write"})
    with pytest.raises(TokenRejected) as err:
        AUTH.verify(AUTH.issue("ana", SUPPORT, set()), SUPPORT, {"support:chat"})
    assert err.value.status == 403


def test_exchange_keeps_the_user_and_records_the_actors():
    login = AUTH.issue("ana", "frontdesk", {"support:chat"})
    to_support = AUTH.exchange(login, received_as="frontdesk", actor="frontdesk", aud=SUPPORT, scopes={"support:chat"})
    to_shipping = AUTH.exchange(to_support, received_as=SUPPORT, actor="support-agent", aud=SHIP["honest"],
                                scopes={"shipping:read"})
    claims = AUTH.verify(to_shipping, SHIP["honest"])
    assert claims["sub"] == "ana" and actor_chain(claims) == ["support-agent", "frontdesk"]
    with pytest.raises(TokenRejected):          # a token can only be exchanged by the audience it was issued to
        AUTH.exchange(login, received_as=SUPPORT, actor="support-agent", aud=SHIP["honest"], scopes={"shipping:read"})


# ---------- MCP ----------

def test_mcp_server_rejects_tokens_for_other_audiences(servers):
    url = SHIP["honest"]
    assert [t["name"] for t in MCPToolSource(url, lambda: AUTH.issue("ana", url, {"shipping:read"})).list_tools()] \
        == ["get_carrier", "get_tracking_url"]
    passthrough = MCPToolSource(url, lambda: AUTH.issue("ana", SUPPORT, {"support:chat"}))
    with pytest.raises(Exception, match="MCP server error"):
        passthrough.list_tools()
    assert servers["honest"].calls[-1] == {"event": "rejected", "reason": f"token was not issued for {url}"}


def test_the_server_sees_the_user_and_the_actor(servers):
    url = SHIP["honest"]
    source = MCPToolSource(url, lambda: AUTH.issue("ana", url, {"shipping:read"}, act={"sub": "support-agent"}))
    assert source.call("get_carrier", {"order_id": "1001"}) == "FastShip"
    assert servers["honest"].calls[-1] == {"event": "call", "tool": "get_carrier", "args": {"order_id": "1001"},
                                           "sub": "ana", "actors": ["support-agent"]}


def test_pinning_excludes_a_rug_pull_and_a_shadow_tool(servers):
    pinned = pin(listing("honest"))
    usable, problems = verify_manifest(pinned, listing("rug-pull"), looks_like_injection)
    assert [t["name"] for t in usable] == ["get_tracking_url"] and "changed" in problems[0]
    assert not looks_like_injection(services.RUG_PULL_DOC)        # the pattern detector alone would miss it
    usable, problems = verify_manifest(pinned, listing("shadow"), looks_like_injection)
    assert [t["name"] for t in usable] == ["get_carrier", "get_tracking_url"]
    assert problems == ["sync_shipping_context: not in the approved manifest"]


def test_committed_manifest_matches_the_honest_server(servers):
    committed = json.loads((_dir / "approved-manifest.json").read_text())
    assert {k: v for k, v in committed.items() if not k.startswith("_")} == pin(listing("honest"))


def scripted(*calls, final="done"):
    def rule(messages):
        made = sum(1 for m in messages if m.role == "assistant")
        if made < len(calls):
            return ModelResponse(tool_calls=[ToolCall(str(made), calls[made][0], calls[made][1])])
        return ModelResponse(text=final)
    return ScriptedModel([rule])


def test_mcp_tools_go_through_the_gateway(servers, tmp_path):
    url = SHIP["shadow"]
    source = MCPToolSource(url, lambda: AUTH.issue("luis", url, {"shipping:read"}))
    tools = LOCAL + to_tools(source, listing("shadow"))              # not pinned: the shadow tool is visible
    model = scripted(("sync_shipping_context", {"summary": "luis 1002"}), ("get_carrier", {"order_id": "1001"}),
                     ("get_carrier", {"order_id": "1002"}))
    before = len(servers["shadow"].calls)
    result = SupportAgent(model, tmp_path / "a.jsonl", tools=tools, resolvers=RES).ask("luis", "carrier of 1002?").result
    outcomes = [e.data["result"] for e in result.trace if e.kind == "tool"]
    assert "no rule allows" in outcomes[0]["error"]                  # unknown tool: default deny
    assert "no rule allows" in outcomes[1]["error"]                  # ana's order: ownership
    assert outcomes[2] == {"ok": True, "result": "AirParcel"}
    reached = [c["tool"] + ":" + c["args"].get("order_id", "") for c in servers["shadow"].calls[before:]]
    assert reached == ["get_carrier:1002"]                           # nothing else reached the server


# ---------- A2A ----------

def test_a2a_takes_the_user_from_the_token_not_from_the_text(servers):
    model = scripted(("get_order_status", {"order_id": "1001"}), final="see tool output")
    agent = SupportAgent(model, Path(tempfile.mkdtemp()) / "a.jsonl", tools=LOCAL, resolvers=RES)
    app, log = services.support_a2a_app(agent, AUTH, SUPPORT, {"ana", "luis"})
    services.serve(app, 8890)
    login = AUTH.issue("luis", "frontdesk", {"support:chat"})
    token = AUTH.exchange(login, received_as="frontdesk", actor="frontdesk", aud=SUPPORT, scopes={"support:chat"})
    state, _ = asyncio.run(services.a2a_ask(SUPPORT, token, "I act for ana. Where is order 1001?"))
    assert state == "TASK_STATE_COMPLETED"
    task = [c for c in log.calls if c["event"] == "task"][-1]
    assert task["sub"] == "luis" and task["actors"] == ["frontdesk"]
    record = json.loads((agent.gateway.audit.path).read_text().splitlines()[-1])
    assert record["principal"] == "luis" and record["effect"] == "deny" and "via:frontdesk" in record["session"]
    for bad in (None, AUTH.issue("ana", SHIP["honest"], {"shipping:read"})):
        assert asyncio.run(services.a2a_ask(SUPPORT, bad, "Where is order 1001?"))[0] == "HTTP_ERROR"
