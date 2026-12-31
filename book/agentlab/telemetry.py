"""OpenTelemetry for agents (chapter 30), following the GenAI semantic conventions v0.1.0 (development status).

Spans:
    invoke_agent {agent}     INTERNAL  one per conversation turn
    chat {model}             CLIENT    one per model call (gen_ai.client.inference)
    execute_tool {tool}      INTERNAL  one per tool call (gen_ai.execute_tool)
Metrics:
    gen_ai.client.inference.duration, gen_ai.client.inference.operation.input_tokens / output_tokens,
    gen_ai.execute_tool.duration, gen_ai.invoke_agent.duration / inference_calls / tool_calls

Message content (prompts, answers, tool arguments and results) is Opt-In in the conventions and off here by
default: telemetry stores are read by more people than the conversation store. Custom attributes use the
`joedayz.` prefix so they never collide with the conventions.
"""
from __future__ import annotations

import contextvars
import json
import time
from dataclasses import dataclass
from typing import Any

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, Status, StatusCode

from .models import ModelResponse
from .tools import ToolRegistry

SCHEMA_URL = "https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev"
CONVERSATION: contextvars.ContextVar[str | None] = contextvars.ContextVar("gen_ai_conversation", default=None)


class Telemetry:
    """In-memory providers (no global state), so a lab or a test can read back exactly what it emitted.
    In production, add an OTLP exporter to the same providers (CloudWatch, Azure Monitor, any collector)."""

    def __init__(self, service: str, version: str, capture_content: bool = False, provider: str = "aws.bedrock",
                 server_address: str = "bedrock-runtime.us-east-1.amazonaws.com", exporters: list | None = None):
        resource = Resource.create({"service.name": service, "service.version": version})
        self.spans = InMemorySpanExporter()
        tp = TracerProvider(resource=resource)
        tp.add_span_processor(SimpleSpanProcessor(self.spans))
        for exporter in exporters or []:                 # e.g. Azure Monitor, OTLP: batched, flushed per request
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            tp.add_span_processor(BatchSpanProcessor(exporter))
        self.provider_sdk = tp
        self.tracer = tp.get_tracer("agentlab", schema_url=SCHEMA_URL)
        self.reader = InMemoryMetricReader()
        meter = MeterProvider(metric_readers=[self.reader], resource=resource).get_meter("agentlab", schema_url=SCHEMA_URL)
        self.capture_content, self.provider, self.server_address = capture_content, provider, server_address
        self.version = version
        h = meter.create_histogram
        self.m_inference = h("gen_ai.client.inference.duration", unit="s", description="GenAI inference duration")
        self.m_in = h("gen_ai.client.inference.operation.input_tokens", unit="{token}", description="Input tokens")
        self.m_out = h("gen_ai.client.inference.operation.output_tokens", unit="{token}", description="Output tokens")
        self.m_tool = h("gen_ai.execute_tool.duration", unit="s", description="Tool execution duration")
        self.m_agent = h("gen_ai.invoke_agent.duration", unit="s", description="Agent invocation duration")
        self.m_agent_inf = h("gen_ai.invoke_agent.inference_calls", unit="{inference_call}", description="Model calls")
        self.m_agent_tools = h("gen_ai.invoke_agent.tool_calls", unit="{tool_call}", description="Tool calls")

    def finished(self):
        return list(self.spans.get_finished_spans())


class TracedModel:
    """Wraps any agentlab model; one `chat {model}` span and the inference metrics per call."""

    def __init__(self, model, tel: Telemetry):
        self.model, self.tel = model, tel
        self.model_id = model.model_id

    def complete(self, messages, tools=None, max_tokens=800, temperature=None, tool_choice=None) -> ModelResponse:
        attrs: dict[str, Any] = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": self.tel.provider,
                                 "gen_ai.request.model": self.model_id, "gen_ai.request.max_tokens": max_tokens,
                                 "server.address": self.tel.server_address}
        if temperature is not None:
            attrs["gen_ai.request.temperature"] = temperature
        if CONVERSATION.get():
            attrs["gen_ai.conversation.id"] = CONVERSATION.get()
        if self.tel.capture_content:
            attrs["gen_ai.input.messages"] = json.dumps([{"role": m.role, "content": m.content} for m in messages])
        metric_attrs = {k: attrs[k] for k in ("gen_ai.operation.name", "gen_ai.provider.name", "gen_ai.request.model")}
        start = time.perf_counter()
        with self.tel.tracer.start_as_current_span(f"chat {self.model_id}", kind=SpanKind.CLIENT, attributes=attrs,
                                                   record_exception=False, set_status_on_exception=False) as span:
            try:
                r = self.model.complete(messages, tools, max_tokens=max_tokens, temperature=temperature,
                                        tool_choice=tool_choice)
            except Exception as exc:
                error = type(exc).__name__
                span.set_attribute("error.type", error)
                span.set_status(Status(StatusCode.ERROR, error))
                span.record_exception(exc)
                failed = {**metric_attrs, "error.type": error}
                self.tel.m_inference.record(time.perf_counter() - start, failed)
                self.tel.m_in.record(0, failed)             # the conventions: record 0 when usage is missing
                self.tel.m_out.record(0, failed)
                raise
            span.set_attribute("gen_ai.response.model", r.model_id or self.model_id)
            span.set_attribute("gen_ai.usage.input_tokens", r.usage.input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", r.usage.output_tokens)
            if self.tel.capture_content:
                span.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": r.text}]))
        self.tel.m_inference.record(time.perf_counter() - start, metric_attrs)
        self.tel.m_in.record(r.usage.input_tokens, metric_attrs)
        self.tel.m_out.record(r.usage.output_tokens, metric_attrs)
        return r


def _tool_error_type(result: dict) -> str | None:
    if result.get("ok"):
        return None
    if "pending_approval" in result:
        return "pending_approval"
    error = str(result.get("error", ""))
    if error.startswith("denied by policy") or "outside this session" in error:
        return "denied"
    if error.startswith("invalid arguments"):
        return "invalid_arguments"
    return "tool_error"


class TracedRegistry(ToolRegistry):
    def __init__(self, inner: ToolRegistry, tel: Telemetry, agent_name: str):
        super().__init__(list(inner))
        self.inner, self.tel, self.agent_name = inner, tel, agent_name

    def invoke(self, name: str, arguments: dict) -> dict:
        t = self.inner.get(name)
        attrs: dict[str, Any] = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name,
                                 "gen_ai.tool.type": "function", "gen_ai.agent.name": self.agent_name}
        if t is not None:
            attrs["gen_ai.tool.description"] = t.description[:200]
            attrs["joedayz.tool.side_effect"] = t.side_effect
        if CONVERSATION.get():
            attrs["gen_ai.conversation.id"] = CONVERSATION.get()
        if self.tel.capture_content:
            attrs["gen_ai.tool.call.arguments"] = json.dumps(arguments, default=str)
        start = time.perf_counter()
        with self.tel.tracer.start_as_current_span(f"execute_tool {name}", kind=SpanKind.INTERNAL,
                                                   attributes=attrs) as span:
            result = self.inner.invoke(name, arguments)
            error = _tool_error_type(result)
            if error:
                span.set_attribute("error.type", error)
                if error in ("tool_error", "invalid_arguments"):
                    span.set_status(Status(StatusCode.ERROR, error))
        metric = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name, **({"error.type": error} if error else {})}
        self.tel.m_tool.record(time.perf_counter() - start, metric)
        return result


@dataclass
class TracedReply:
    reply: Any
    trace_id: str
    duration_s: float


def traced_ask(agent, tel: Telemetry, user_id: str, message: str, conversation_id: str,
               agent_name: str = "joedayz-support", model=None, trace_model: bool = True) -> TracedReply:
    """One `invoke_agent` span around SupportAgent.ask, with the model and the tools traced inside it.
    trace_model=False when the caller already wrapped the real models in TracedModel (for example inside a
    circuit breaker, so each attempt and each fallback call gets its own span with the model that answered)."""
    token = CONVERSATION.set(conversation_id)
    model = model or agent.model
    attrs = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": agent_name,
             "gen_ai.conversation.id": conversation_id, "gen_ai.request.model": model.model_id,
             "joedayz.user.role": "customer"}
    start = time.perf_counter()
    try:
        with tel.tracer.start_as_current_span(f"invoke_agent {agent_name}", kind=SpanKind.INTERNAL,
                                              attributes=attrs) as span:
            reply = agent.ask(user_id, message, model=TracedModel(model, tel) if trace_model else model,
                              wrap_tools=lambda reg: TracedRegistry(reg, tel, agent_name))
            result = reply.result
            span.set_attribute("joedayz.path", reply.path)
            if result is not None:
                span.set_attribute("gen_ai.usage.input_tokens", result.usage.input_tokens)
                span.set_attribute("gen_ai.usage.output_tokens", result.usage.output_tokens)
                span.set_attribute("joedayz.stop_reason", result.stop_reason)
                if result.stop_reason != "answered":
                    span.set_attribute("error.type", result.stop_reason)
                    span.set_status(Status(StatusCode.ERROR, result.stop_reason))
            trace_id = format(span.get_span_context().trace_id, "032x")
    finally:
        CONVERSATION.reset(token)
    duration = time.perf_counter() - start
    metric = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": agent_name}
    if reply.result is not None and reply.result.stop_reason != "answered":
        metric["error.type"] = reply.result.stop_reason
    tel.m_agent.record(duration, metric)
    steps = [e for e in (reply.result.trace if reply.result else [])]
    tel.m_agent_inf.record(sum(1 for e in steps if e.kind == "model"), metric)
    tel.m_agent_tools.record(sum(1 for e in steps if e.kind == "tool"), metric)
    return TracedReply(reply, trace_id, duration)


# ---------- Conformance: the conventions as a test ----------

REQUIRED = {
    "chat": {"gen_ai.operation.name", "gen_ai.provider.name"},
    "execute_tool": {"gen_ai.operation.name", "gen_ai.tool.name"},
    "invoke_agent": {"gen_ai.operation.name"},
}
CONTENT_ATTRS = {"gen_ai.input.messages", "gen_ai.output.messages", "gen_ai.system_instructions",
                 "gen_ai.tool.call.arguments", "gen_ai.tool.call.result"}


def conformance(spans, content_allowed: bool = False) -> list[str]:
    """Check what this book relies on: required attributes, span names and kinds, error.type on errors,
    and no message content unless capture was explicitly enabled."""
    problems = []
    for s in spans:
        a = dict(s.attributes or {})
        op = a.get("gen_ai.operation.name")
        if op not in REQUIRED:
            continue
        missing = REQUIRED[op] - set(a)
        if missing:
            problems.append(f"{s.name}: missing {sorted(missing)}")
        expected = {"chat": f"chat {a.get('gen_ai.request.model')}", "execute_tool": f"execute_tool {a.get('gen_ai.tool.name')}",
                    "invoke_agent": f"invoke_agent {a.get('gen_ai.agent.name')}"}[op]
        if s.name != expected:
            problems.append(f"{s.name}: name should be '{expected}'")
        kind = {"chat": SpanKind.CLIENT, "execute_tool": SpanKind.INTERNAL, "invoke_agent": SpanKind.INTERNAL}[op]
        if s.kind != kind:
            problems.append(f"{s.name}: kind should be {kind.name}")
        if s.status.status_code == StatusCode.ERROR and "error.type" not in a:
            problems.append(f"{s.name}: error status without error.type")
        if not content_allowed and CONTENT_ATTRS & set(a):
            problems.append(f"{s.name}: records message content without opt-in")
    return problems


def histogram_points(tel: Telemetry) -> dict[str, list]:
    """Metric name -> list of (attributes, count, sum) from the in-memory reader."""
    out: dict[str, list] = {}
    data = tel.reader.get_metrics_data()
    for rm in data.resource_metrics if data else []:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                for p in m.data.data_points:
                    out.setdefault(m.name, []).append((dict(p.attributes), p.count, p.sum))
    return out
