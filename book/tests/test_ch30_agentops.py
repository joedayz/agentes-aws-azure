"""Chapter 30 controls: telemetry that follows the GenAI conventions, SLIs from spans, and resilience logic."""
import random

import pytest

pytest.importorskip("opentelemetry.sdk")

from opentelemetry.trace import SpanKind                                         # noqa: E402

from agentlab import ModelResponse, ToolCall                                     # noqa: E402
from agentlab.domain import search_handbook                                     # noqa: E402
from agentlab.models import ScriptedModel                                       # noqa: E402
from agentlab.resilience import (Backoff, BreakerModel, CircuitBreaker, CircuitOpen, FaultInjector,   # noqa: E402
                                 InjectedThrottling, RetryingModel)
from agentlab.slo import SLO, burn_rate, evaluate, percentile, slis             # noqa: E402
from agentlab.support import TOOLS, SupportAgent                                # noqa: E402
from agentlab.telemetry import (Telemetry, TracedModel, conformance, histogram_points,  # noqa: E402
                                traced_ask)

OFFLINE = [search_handbook if t.name == "search_handbook" else t for t in TOOLS]


def order_model(order_id="1001"):
    def rule(m):
        if not any(x.role == "tool" for x in m):
            return ModelResponse(tool_calls=[ToolCall("c1", "get_order_status", {"order_id": order_id})])
        return ModelResponse(text="Your order: " + m[-1].content)
    return ScriptedModel([rule], model_id="scripted-lite")


def agent(model, tmp_path):
    return SupportAgent(model, tmp_path / "audit.jsonl", tools=OFFLINE)


def test_spans_follow_the_genai_conventions(tmp_path):
    tel = Telemetry("support", "1.0.0")
    out = traced_ask(agent(order_model(), tmp_path), tel, "ana", "Where is order 1001?", "conv-1")
    spans = {s.name: s for s in tel.finished()}
    assert set(spans) == {"invoke_agent joedayz-support", "chat scripted-lite", "execute_tool get_order_status"}
    chat = spans["chat scripted-lite"]
    assert chat.kind == SpanKind.CLIENT and chat.attributes["gen_ai.provider.name"] == "aws.bedrock"
    assert chat.attributes["gen_ai.conversation.id"] == "conv-1" and chat.attributes["gen_ai.usage.input_tokens"] > 0
    tool = spans["execute_tool get_order_status"]
    assert tool.kind == SpanKind.INTERNAL and tool.attributes["gen_ai.tool.name"] == "get_order_status"
    assert tool.parent.span_id == spans["invoke_agent joedayz-support"].context.span_id
    assert conformance(tel.finished()) == [] and out.reply.answer.startswith("Your order")
    assert format(chat.context.trace_id, "032x") == out.trace_id


def test_content_is_opt_in(tmp_path):
    tel = Telemetry("support", "1.0.0")
    traced_ask(agent(order_model(), tmp_path), tel, "ana", "Where is order 1001?", "c")
    assert not any("gen_ai.input.messages" in s.attributes for s in tel.finished())
    loud = Telemetry("support", "1.0.0", capture_content=True)
    traced_ask(agent(order_model(), tmp_path), loud, "ana", "Where is order 1001?", "c")
    assert conformance(loud.finished())                       # flagged unless explicitly allowed
    assert conformance(loud.finished(), content_allowed=True) == []


def test_policy_denials_and_model_errors_are_typed(tmp_path):
    tel = Telemetry("support", "1.0.0")
    traced_ask(agent(order_model("1002"), tmp_path), tel, "ana", "Where is order 1002?", "c-denied")
    tool = next(s for s in tel.finished() if s.name.startswith("execute_tool"))
    assert tool.attributes["error.type"] == "denied"

    def broken(_):
        raise InjectedThrottling("slow down")
    traced_ask(agent(ScriptedModel([broken], "scripted-lite"), tmp_path), tel, "ana", "hi", "c-error")
    errors = [s for s in tel.finished() if s.attributes.get("gen_ai.conversation.id") == "c-error"]
    assert {s.attributes.get("error.type") for s in errors} == {"InjectedThrottling", "model_error"}
    assert conformance(tel.finished()) == []


def test_metric_names_and_units_follow_the_conventions(tmp_path):
    tel = Telemetry("support", "1.0.0")
    traced_ask(agent(order_model(), tmp_path), tel, "ana", "Where is order 1001?", "c")
    points = histogram_points(tel)
    assert {"gen_ai.client.inference.duration", "gen_ai.client.inference.operation.input_tokens",
            "gen_ai.client.inference.operation.output_tokens", "gen_ai.execute_tool.duration",
            "gen_ai.invoke_agent.duration", "gen_ai.invoke_agent.inference_calls",
            "gen_ai.invoke_agent.tool_calls"} <= set(points)
    assert points["gen_ai.invoke_agent.inference_calls"][0][2] == 2       # two model calls in the turn


def test_slis_come_from_spans(tmp_path):
    tel = Telemetry("support", "2.0.0")
    for i in range(3):
        traced_ask(agent(order_model(), tmp_path), tel, "ana", "Where is order 1001?", f"ok-{i}")

    def broken(_):
        raise InjectedThrottling("x")
    traced_ask(agent(ScriptedModel([broken], "scripted-lite"), tmp_path), tel, "ana", "hi", "bad")
    v = slis(tel.finished(), "2.0.0")
    assert v["conversations"] == 4 and v["availability"] == 0.75 and v["model_call_errors"] == 2
    assert slis(tel.finished(), "1.0.0")["conversations"] == 0


def test_slo_evaluation_and_burn_rate():
    assert percentile([1, 2, 3, 4, 100], 95) == 100 and percentile([1, 2, 3, 4], 50) == 2
    slos = [SLO("availability", "availability", 0.99, ">="), SLO("p95", "latency_p95_s", 8, "<=")]
    rows = evaluate({"availability": 0.995, "latency_p95_s": float("nan")}, slos)
    assert [r["met"] for r in rows] == [True, False]                       # no data is not a pass
    assert burn_rate(0.99, 0.99) == pytest.approx(1.0) and burn_rate(0.856, 0.99) == pytest.approx(14.4)


# ---------- resilience ----------

class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_circuit_breaker_opens_probes_and_closes():
    clock = Clock()
    b = CircuitBreaker(threshold=3, cooldown_s=5, clock=clock)
    for _ in range(3):
        assert b.allow()
        b.failure()
    assert b.state == "open" and not b.allow()
    clock.t = 5
    assert b.allow() and b.state == "half_open"
    b.failure()
    assert b.state == "open"
    clock.t = 10
    assert b.allow()
    b.success()
    assert [t[2] for t in b.transitions] == ["open", "half_open", "open", "half_open", "closed"]


def test_breaker_sends_traffic_to_the_fallback_and_stops_hitting_the_primary():
    clock = Clock()
    always = ScriptedModel([lambda m: ModelResponse(text="primary")], "scripted-lite")
    faulty = FaultInjector(always, rate=1.0, failing=lambda: True, latency_s=0)
    fallback = ScriptedModel([lambda m: ModelResponse(text="fallback")], "scripted-micro")
    model = BreakerModel(faulty, CircuitBreaker(threshold=2, cooldown_s=60, clock=clock), fallback)
    answers = [model.complete([]).text for _ in range(10)]
    assert answers == ["fallback"] * 10
    assert faulty.attempts == 2 and model.short_circuited == 8          # the primary saw 2 calls, not 10
    with pytest.raises(CircuitOpen):
        BreakerModel(faulty, CircuitBreaker(threshold=1, clock=clock)).complete([])


def test_retries_only_transient_errors_with_bounded_jittered_backoff():
    sleeps = []
    flaky = FaultInjector(ScriptedModel([lambda m: ModelResponse(text="ok")]), rate=1.0,
                          failing=lambda: flaky.attempts <= 2, latency_s=0)
    r = RetryingModel(flaky, Backoff(attempts=4, base_s=0.2, cap_s=2), sleep=sleeps.append).complete([])
    assert r.text == "ok" and flaky.attempts == 3 and len(sleeps) == 2
    assert all(0 <= s <= 0.2 * 2 ** i for i, s in enumerate(sleeps))

    def permanent(_):
        raise ValueError("bad request")
    calls = []
    with pytest.raises(ValueError):
        RetryingModel(ScriptedModel([lambda m: calls.append(1) or permanent(m)]), Backoff(), sleep=sleeps.append).complete([])
    assert len(calls) == 1
    rng = random.Random(1)
    assert Backoff(jitter=False).delay(10, rng) == 2.0                  # capped


def test_fallback_calls_get_their_own_spans_with_the_model_that_answered(tmp_path):
    tel = Telemetry("support", "1.0.0")
    faulty = FaultInjector(order_model(), rate=1.0, failing=lambda: True, latency_s=0)
    model = BreakerModel(TracedModel(faulty, tel), CircuitBreaker(threshold=1), TracedModel(order_model(), tel))
    model.model_id = "scripted-lite"
    a = SupportAgent(model, tmp_path / "a.jsonl", tools=OFFLINE)
    traced_ask(a, tel, "ana", "Where is order 1001?", "fb", model=model, trace_model=False)
    chats = [s for s in tel.finished() if s.name.startswith("chat")]
    assert [s.attributes.get("error.type") for s in chats] == ["InjectedThrottling", None, None]
    assert conformance(tel.finished()) == []
