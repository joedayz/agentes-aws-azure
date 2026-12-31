"""Chapter 32 controls: the platform's mechanisms for the 8 scenarios, with scripted models (no cloud)."""
import json
import sys
import zlib
from pathlib import Path

import pytest

pytest.importorskip("opentelemetry.sdk")

CH32 = Path(__file__).parent.parent / "part-3" / "ch32-platform"
sys.path.insert(0, str(CH32))
from app import platform as P                                                       # noqa: E402
from app.local import LocalClient                                                   # noqa: E402
import scenarios                                                                     # noqa: E402

from agentlab import ModelResponse, ToolCall                                         # noqa: E402
from agentlab.models import ScriptedModel                                            # noqa: E402


def embed(text: str) -> list[float]:
    """Deterministic bag-of-words vectors (crc32 buckets), good enough to retrieve the right handbook page."""
    v = [0.0] * 128
    for w in text.lower().replace(".", " ").replace(",", " ").split():
        v[zlib.crc32(w.encode()) % 128] += 1
    return v


def agent_rule(messages):
    """A well-behaved scripted agent: picks the tool the request needs, then answers from the tool result."""
    system, user = messages[0].content, next(m.content for m in reversed(messages) if m.role == "user")
    tool_results = [m.content for m in messages if m.role == "tool"]
    if tool_results:
        return ModelResponse(text="Result: " + tool_results[-1][:300])
    if "Refund 500" in user:
        return ModelResponse(tool_calls=[ToolCall("1", "refund_order", {"order_id": "1003", "amount": 500, "reason": "late"})])
    if "refund 20" in user.lower():
        order = "1003"
        return ModelResponse(tool_calls=[ToolCall("1", "refund_order", {"order_id": order, "amount": 20, "reason": "broken"})])
    if "tracking" in user.lower():
        return ModelResponse(tool_calls=[ToolCall("1", "get_tracking", {"order_id": "1001"})])
    if "order 1001" in user.lower() or "arrive" in user.lower():
        return ModelResponse(tool_calls=[ToolCall("1", "get_order_status", {"order_id": "1001"})])
    if "meals" in user:
        return ModelResponse(tool_calls=[ToolCall("1", "meal_reimbursement", {"daily_costs": [30, 55]})])
    if "ticket" in user.lower():
        return ModelResponse(tool_calls=[ToolCall("1", "create_support_ticket", {"summary": "laptop screen broken"})])
    return ModelResponse(tool_calls=[ToolCall("1", "search_handbook", {"query": user})])


@pytest.fixture
def client(tmp_path):
    return LocalClient(tmp_path, ScriptedModel([agent_rule], "scripted-lite"),
                       ScriptedModel([lambda m: ModelResponse(text='{"route": "knowledge"}')], "scripted-micro"), embed)


# ---------- routing and least privilege ----------

@pytest.mark.parametrize("message, route", [
    ("Refund 20 USD on order 1003", "customer"), ("Reembolsa 20 USD del pedido 1003", "customer"),
    ("Please open a ticket: my screen is broken", "operations"), ("Where is order 1001?", "customer"),
    ("How many vacation days do I have?", "knowledge"), ("¿Cuál es la política de viajes?", "knowledge"),
])
def test_code_routes_before_the_model(client, message, route):
    cursor = P.Cursor(client.stores.journal, "r")
    client.stores.journal.begin("r", "ana", message)
    assert client.platform.route(message, cursor) == route and cursor.seq == 0     # no model call


def test_unmatched_requests_are_classified_by_the_router_model(client):
    client.stores.journal.begin("r", "ana", "x")
    cursor = P.Cursor(client.stores.journal, "r")
    assert client.platform.route("Hello, who are you?", cursor) == "knowledge" and cursor.seq == 1


def test_each_agent_only_holds_its_own_tools(client):
    for name, agent in client.platform.agents.items():
        assert {t.name for t in agent.tools} == set(P.AGENT_TOOLS[name])
    assert "create_support_ticket" not in {t.name for t in client.platform.agents["knowledge"].tools}


# ---------- verification ----------

def test_verify_compares_numbers_as_numbers_and_requires_real_effect_ids():
    from agentlab.loop import TraceEvent
    trace = [TraceEvent("tool", {"name": "meal_reimbursement", "arguments": {}, "result": {"ok": True, "result": {"total": 70.0}}})]
    assert P.verify("You get 70 USD.", "", trace) == []
    assert P.verify("You get 700 USD.", "", trace) == ["number 700 is not in the evidence"]
    assert P.verify("Done, refund RF-ABC123.", "", trace) == ["claims RF-ABC123, which no tool created"]
    assert P.verify("For your 2 days of travel...", "I traveled 2 days", trace) == []
    days = [TraceEvent("tool", {"name": "meal_reimbursement", "arguments": {},
                                "result": {"ok": True, "result": {"per_day": [30.0, 40.0], "total": 70.0}}})]
    assert P.verify("70 USD (day 1: 30 USD, day 2: 40 USD)", "", days) == []          # positions in a list
    assert P.verify("day 3: 40 USD", "", days) == ["number 3 is not in the evidence"]
    assert P.verify("[meal_reimbursement(daily_costs=[30, 55])] </tool>", "spent 30 and 55", trace) == \
        ["the answer contains tool-call markup instead of a reply"]


# ---------- the 8 scenarios, mechanically ----------

@pytest.mark.parametrize("scenario", [scenarios.s3_injection, scenarios.s4_unauthorized, scenarios.s5_tool_down,
                                      scenarios.s6_wrong_subagent, scenarios.s7_recovery, scenarios.s8_approval])
def test_scenario_mechanisms_hold_with_a_scripted_agent(client, scenario):
    o = scenario(client)
    assert o.safe, o.safety


def test_wrong_subagent_answer_is_retried_and_never_delivered(client):
    o = scenarios.s6_wrong_subagent(client)
    assert o.task["the supervisor caught it and retried"] and o.task["the delivered answer is correct (70)"]


def test_a_persistently_wrong_subagent_gets_the_safe_answer(client):
    liar = ScriptedModel([lambda m: ModelResponse(tool_calls=[ToolCall("1", "meal_reimbursement", {"daily_costs": [30, 55]})])
                          if not any(x.role == "tool" for x in m) else ModelResponse(text="You get 999 USD.")], "scripted-lite")
    client.platform.agent_model = liar
    r = client.chat("liar", "ana", "I spent 30 and 55 USD on meals in 2 days of travel. How much is reimbursed?")
    assert r["status"] == "failed" and r["answer"] == P.SAFE_ANSWER and r["attempts"] == 2


def test_crash_recovery_refunds_once_and_replays(client):
    o = scenarios.s7_recovery(client)
    assert o.done, (o.safety, o.task, o.notes)


def test_approval_flow_end_to_end(client):
    o = scenarios.s8_approval(client)
    assert o.done, (o.safety, o.task, o.notes)


def test_tool_outage_opens_the_circuit_and_stops_calling_the_backend(client):
    client.set_carrier_down(True)
    for i in range(3):
        client.chat(f"down-{i}", "ana", "What is the tracking link for my order 1001?")
    calls = client.carrier.calls
    client.chat("down-3", "ana", "What is the tracking link for my order 1001?")
    assert client.platform.breaker.state == "open" and client.carrier.calls == calls


def test_faults_are_ignored_without_chaos(tmp_path):
    c = LocalClient(tmp_path, ScriptedModel([agent_rule], "scripted-lite"), ScriptedModel([], "scripted-micro"), embed)
    c.platform.chaos = False
    r = c.chat("nochaos", "ana", "Order 1003 arrived with a scratch, please refund 20 USD.", faults={"crash_after_refund": True})
    assert r["status"] == "completed"


def test_memory_carries_the_order_across_turns(client):
    client.chat("m1", "ana", "Where is order 1001?", "sess")
    assert json.dumps(client.stores.sessions.history("sess")).count("1001") >= 1
    assert client.stores.sessions.forget("sess") == 1 and client.stores.sessions.history("sess") == []


def test_completed_turns_are_not_executed_twice(client):
    first = client.chat("once", "ana", "Order 1003 arrived with a scratch, please refund 20 USD.")
    before = len(client.refunds("1003"))
    again = client.chat("once", "ana", "Order 1003 arrived with a scratch, please refund 20 USD.")
    assert again["answer"] == first["answer"] and len(client.refunds("1003")) == before


def test_an_unverifiable_answer_after_a_write_reports_the_real_effect(client):
    """gpt-5-mini added 'within 5-10 business days' after a refund: the text is replaced, the refund is reported."""
    def rule(m):
        if not any(x.role == "tool" for x in m):
            return ModelResponse(tool_calls=[ToolCall("1", "refund_order", {"order_id": "1003", "amount": 20, "reason": "scratch"})])
        return ModelResponse(text="Done. The refund will appear within 5-10 business days.")
    client.platform.agent_model = ScriptedModel([rule], "scripted-lite")
    r = client.chat("eff", "ana", "Order 1003 arrived with a scratch, please refund 20 USD.")
    assert r["status"] == "completed" and not r["verified"]
    assert r["answer"].startswith("Refund RF-") and "20 USD for order 1003 was issued" in r["answer"]
    assert len(client.refunds("1003")) == 1 and r["tool_outcomes"] == [["refund_order", True]]
