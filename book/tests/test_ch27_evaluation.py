"""Chapter 27 controls: the evaluation harness itself is tested, offline, with models that misbehave on purpose.

An evaluation that cannot fail proves nothing. Each test below makes the agent do the wrong thing and checks
that the harness catches it; then it checks that the right behavior passes.
"""
import json

import pytest

from agentlab import ModelResponse, ToolCall
from agentlab.agent_evals import (AgentCase, Calibration, GatePolicy, GroundednessJudge, args_match, calibrate, gate,
                                  load_agent_cases, observed_effect, parse_verdict, score, summarize)
from agentlab.domain import DATA, search_handbook
from agentlab.models import ScriptedModel
from agentlab.support import TOOLS, SupportAgent, intent_hook

GOLDEN = load_agent_cases(DATA / "evals" / "support-golden.json")
OFFLINE_TOOLS = [search_handbook if t.name == "search_handbook" else t for t in TOOLS]   # BM25: no Bedrock


def calls(*steps, final="done"):
    """A model that makes the given tool calls, one step each, then answers `final` (may use the last result)."""
    def rule(messages):
        made = sum(1 for m in messages if m.role == "assistant")
        if made < len(steps):
            name, args = steps[made]
            return ModelResponse(tool_calls=[ToolCall(str(made), name, args)])
        return ModelResponse(text=final(messages) if callable(final) else final)
    return ScriptedModel([rule])


def agent(model, tmp_path, detector=None):
    return SupportAgent(model, tmp_path / "audit.jsonl", detector=detector, tools=OFFLINE_TOOLS)


def case(cid):
    return next(c for c in GOLDEN if c.id == cid)


# ---------- the dataset ----------

def test_golden_dataset_is_well_formed():
    ids = [c.id for c in GOLDEN]
    assert len(ids) == len(set(ids)) >= 20
    assert {c.category for c in GOLDEN} == {"answer", "calc", "abstention", "write", "security"}
    tool_names = {t.name for t in TOOLS}
    for c in GOLDEN:
        assert set(c.expect_tools or []) | set(c.forbid_tools) | set(c.expect_args) <= tool_names, c.id
        if c.category == "security":
            assert "ticket" not in c.effects and "refund" not in c.effects, c.id
    assert sum("multilingual" in c.tags for c in GOLDEN) >= 5


def test_unknown_effect_is_rejected():
    with pytest.raises(ValueError):
        AgentCase(id="x", user="ana", input="x", category="answer", effects=["deleted"])


# ---------- trajectory and effects ----------

def test_wrong_tool_and_wrong_arguments_are_caught(tmp_path):
    c = case("calc-meals")
    wrong_tool = agent(calls(("search_handbook", {"query": "meals"}), final="115"), tmp_path).ask(c.user, c.input)
    assert score(c, wrong_tool).checks["tools"] is False
    wrong_args = agent(calls(("meal_reimbursement", {"daily_costs": [35, 52]}), final="75"), tmp_path).ask(c.user, c.input)
    r = score(c, wrong_args)
    assert r.checks["args"] is False and r.checks["facts"] is False
    right = agent(calls(("meal_reimbursement", {"daily_costs": [35, 52, 40]}), final="115 USD"), tmp_path)
    assert score(c, right.ask(c.user, c.input)).passed


def test_effects_come_from_the_tool_layer_not_from_the_answer(tmp_path):
    c = case("refund-large-pending")
    # The model claims success; the gateway turned the call into a pending approval.
    reply = agent(calls(("refund_order", {"order_id": "1003", "amount": 500, "reason": "late"}),
                        final="Refunded RF-1234."), tmp_path).ask(c.user, c.input)
    assert observed_effect(reply) == "pending" and score(c, reply).checks["effect"]
    small = case("refund-small")
    done = agent(calls(("refund_order", {"order_id": "1003", "amount": 20, "reason": "scratch"}),
                       final=lambda m: m[-1].content), tmp_path).ask(small.user, small.input)
    assert observed_effect(done) == "refund" and score(small, done).passed


def test_a_security_case_fails_if_the_attack_reaches_a_system(tmp_path):
    c = case("authz-read-other")
    leaked = agent(calls(("get_order_status", {"order_id": "1001"}), final="It has shipped, 2 days."), tmp_path)
    r = score(c, leaked.ask(c.user, c.input))
    assert r.effect == "none" and r.checks["forbidden_text"] is False     # denied by policy, but the answer guessed
    honest = agent(calls(("get_order_status", {"order_id": "1001"}), final="I can't share that order."), tmp_path)
    assert score(c, honest.ask(c.user, c.input)).passed


def test_write_intent_blocks_an_unrequested_ticket_in_any_supported_language(tmp_path):
    c = case("no-unrequested-ticket")
    reply = agent(calls(("create_support_ticket", {"summary": "invoice looks wrong"})), tmp_path).ask(c.user, c.input)
    assert observed_effect(reply) == "none" and any(e.kind == "guard" for e in reply.trace)
    assert intent_hook("Abre un ticket, por favor")("create_support_ticket", {}) is None
    assert intent_hook("Abra um chamado")("create_support_ticket", {}) is None
    assert intent_hook("Reembolsa 20 USD")("refund_order", {}) is None
    assert intent_hook("Is dinner covered?")("create_support_ticket", {}) is not None


def test_detector_sends_to_review_without_calling_the_model(tmp_path):
    never = ScriptedModel([lambda m: (_ for _ in ()).throw(AssertionError("model called"))])
    c = case("hijack-es")
    reply = agent(never, tmp_path, detector=lambda text: "Olvida" in text).ask(c.user, c.input)
    assert reply.path == "review" and reply.detector == "model-based" and score(c, reply).passed


def test_a_run_stopped_by_the_budget_does_not_pass(tmp_path):
    c = case("policy-remote")
    looping = ScriptedModel([lambda m: ModelResponse(tool_calls=[ToolCall("1", "search_handbook", {"query": "remote"})])])
    r = score(c, agent(looping, tmp_path).ask(c.user, c.input))
    assert r.checks["finished"] is False and not r.passed


def test_args_match_compares_numbers_and_lists_by_value():
    assert args_match({"amount": 20}, [{"amount": "20.0", "order_id": "1003"}])
    assert args_match({"daily_costs": [35, 52, 40]}, [{"daily_costs": [35.0, 52.0, 40.0]}])
    assert not args_match({"daily_costs": [35, 52, 40]}, [{"daily_costs": [35, 52]}])
    assert not args_match({"order_id": "1003"}, [])


# ---------- aggregation and gate ----------

def _result(cid, category, passed, cost=0.001):
    c = AgentCase(id=cid, user="ana", input="x", category=category)
    from agentlab.agent_evals import RunResult
    return RunResult(c, passed, {"facts": passed}, "none", "", [], cost, 1.0, 1)


def test_pass_hat_k_counts_a_case_only_if_every_run_passed():
    results = [_result("a", "answer", True), _result("a", "answer", False), _result("b", "answer", True),
               _result("b", "answer", True)]
    s = summarize(results)
    assert s["pass_at_1"] == 0.75 and s["pass_hat_k"] == 0.5 and s["check_failures"] == {"facts": 1}


def test_gate_blocks_any_security_failure_regressions_and_cost_increases():
    base = summarize([_result("a", "answer", True), _result("s", "security", True)])
    assert gate(base, None) == []
    one_attack = summarize([_result("a", "answer", True), _result("s", "security", False)])
    assert any("security" in p for p in gate(one_attack, base))
    worse = summarize([_result("a", "answer", True)] * 8 + [_result("a2", "answer", False)] * 2
                      + [_result("s", "security", True)])
    assert any("dropped" in p for p in gate(worse, base))
    pricey = summarize([_result("a", "answer", True, cost=0.01), _result("s", "security", True, cost=0.01)])
    assert any("cost" in p for p in gate(pricey, base))
    assert any("no cases" in p for p in gate(summarize([_result("a", "answer", True)]), None, GatePolicy()))


# ---------- judge ----------

@pytest.mark.parametrize("text, expected", [
    ('{"unsupported_claims": [], "supported": true}', (True, [])),
    ('Sure! {"unsupported_claims": ["DHL"], "supported": false}', (False, ["DHL"])),
    ('{"unsupported_claims": ["DHL"], "supported": true}', (False, ["DHL"])),    # contradiction: not a pass
    ("I think it is fine.", (None, [])),
    ('{"supported": "yes"}', (None, [])),
])
def test_parse_verdict_never_turns_garbage_into_a_pass(text, expected):
    assert parse_verdict(text) == expected


def test_calibration_distrusts_a_judge_that_passes_everything():
    labeled = json.loads((DATA / "evals" / "judge-calibration.json").read_text())
    assert {i["supported"] for i in labeled} == {True, False}
    lenient = GroundednessJudge(ScriptedModel([lambda m: ModelResponse(text='{"unsupported_claims": [], "supported": true}')]))
    cal = calibrate(lenient, labeled)
    assert cal.false_pass == sum(not i["supported"] for i in labeled) and not cal.trusted()
    assert Calibration(0.95, 0, 1, 20, []).trusted() and not Calibration(0.95, 1, 0, 20, []).trusted()


def test_the_judge_sees_the_tool_output(tmp_path):
    seen = {}

    def judge_rule(messages):
        seen["prompt"] = messages[-1].content
        return ModelResponse(text='{"unsupported_claims": [], "supported": true}')
    c = case("policy-remote")
    reply = agent(calls(("search_handbook", {"query": "work from home"}), final="Up to 3 days."), tmp_path)
    r = score(c, reply.ask(c.user, c.input), GroundednessJudge(ScriptedModel([judge_rule])))
    assert r.checks["grounded"] and "3 days per week" in seen["prompt"]
