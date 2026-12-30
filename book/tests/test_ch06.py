"""Chapter 6 controls: the router's deterministic paths and its fallback, without cloud calls."""
import json

from agentlab import ModelResponse
from agentlab.models import ScriptedModel
from conftest import chapter_module

patterns = chapter_module("ch06-patrones", "patterns")

FAIL = ScriptedModel([lambda m: (_ for _ in ()).throw(AssertionError("the agent must not be called"))])


def route(intents, order_ids):
    payload = json.dumps({"intents": intents, "order_ids": order_ids})
    return ScriptedModel([lambda m: ModelResponse(text=payload)])


def test_single_order_is_answered_by_code():
    run = patterns.router("Where is order 1002?", route(["order"], ["1002"]), FAIL)
    assert run.path == "code: order" and "processing" in run.answer and run.calls == 1


def test_router_never_uses_an_order_number_the_user_did_not_write():
    run = patterns.router("My order has not arrived", route(["order"], ["1001"]), FAIL)
    assert run.answer == "Please tell me your order number." and "1001" not in run.answer


def test_ticket_and_other_are_handled_by_code():
    assert patterns.router("Open a ticket: broken screen", route(["ticket"], []), FAIL).path == "code: ticket"
    assert patterns.router("Tell me a joke", route(["other"], []), FAIL).path == "code: other"


def test_mixed_requests_fall_back_to_the_agent():
    agent = ScriptedModel([lambda m: ModelResponse(text="Order 1001 is shipped; you have 30 vacation days.")])
    run = patterns.router("Where is order 1001 and how many vacation days?", route(["order", "policy"], ["1001"]), agent)
    assert run.path == "agent" and agent.calls == 1


def test_two_order_numbers_are_not_forced_into_the_single_order_path():
    agent = ScriptedModel([lambda m: ModelResponse(text="1001 shipped, 1002 processing.")])
    run = patterns.router("Status of orders 1001 and 1002?", route(["order"], ["1001", "1002"]), agent)
    assert run.path == "agent"


def test_unparseable_router_output_goes_to_the_agent_not_to_a_guess():
    agent = ScriptedModel([lambda m: ModelResponse(text="ok")])
    run = patterns.router("hello", ScriptedModel([lambda m: ModelResponse(text="not json")]), agent)
    assert run.path == "agent"


def test_critic_approval_keeps_the_first_answer():
    calls = {"n": 0}

    def rule(messages):
        calls["n"] += 1
        if "You review a support answer" in messages[0].content:
            return ModelResponse(text='{"ok": true, "issue": ""}')
        return ModelResponse(text="first answer")

    model = ScriptedModel([rule])
    run = patterns.reflection("question", model, model)
    assert run.answer == "first answer" and run.path == "agent" and calls["n"] == 2
