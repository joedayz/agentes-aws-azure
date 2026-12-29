"""The agent loop with explicit limits and a full trace.

An agent is a model in a loop: it decides, a tool runs, the result comes back, until it answers or a
limit stops it. Limits (steps, tokens, wall time) are not optional: they bound cost and failure.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .models import Message, Model, Usage
from .tools import ToolRegistry, to_text


@dataclass
class Budget:
    max_steps: int = 6
    max_tokens: int = 20_000
    max_seconds: float = 60.0
    model_retries: int = 1         # transient provider errors are retried, then reported (never raised)


@dataclass
class TraceEvent:
    kind: str                      # "model" | "tool" | "guard" | "stop"
    data: dict[str, Any]


@dataclass
class AgentResult:
    answer: str
    stop_reason: str               # "answered" | "max_steps" | "max_tokens" | "max_seconds" | "model_error"
    steps: int
    usage: Usage
    trace: list[TraceEvent] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)

    @property
    def tools_called(self) -> list[str]:
        return [e.data["name"] for e in self.trace if e.kind == "tool"]

    @property
    def tool_results(self) -> list[dict]:
        return [e.data["result"] for e in self.trace if e.kind == "tool"]


# A hook can inspect a tool call before it runs and return a refusal message to block it (chapter 8).
ToolHook = Callable[[str, dict], str | None]


def run_agent(model: Model, tools: ToolRegistry, user: str, system: str = "",
              history: list[Message] | None = None, budget: Budget | None = None,
              before_tool: ToolHook | None = None) -> AgentResult:
    budget = budget or Budget()
    messages = ([Message("system", system)] if system else []) + list(history or []) + [Message("user", user)]
    usage, trace, start = Usage(), [], time.perf_counter()

    for step in range(1, budget.max_steps + 1):
        response, error = None, None
        for attempt in range(budget.model_retries + 1):
            try:
                response = model.complete(messages, tools.schemas() if len(tools) else None)
                break
            except Exception as exc:  # provider errors: throttling, malformed tool use, timeouts
                error = f"{type(exc).__name__}: {str(exc)[:200]}"
                trace.append(TraceEvent("model_error", {"step": step, "attempt": attempt + 1, "error": error}))
        if response is None:
            return _stop("model_error", step, usage, trace, messages)
        usage = usage + response.usage
        trace.append(TraceEvent("model", {"step": step, "tool_calls": [c.name for c in response.tool_calls],
                                          "input_tokens": response.usage.input_tokens,
                                          "output_tokens": response.usage.output_tokens,
                                          "latency_ms": round(response.latency_ms, 1)}))
        messages.append(Message("assistant", response.text, response.tool_calls))

        if not response.tool_calls:
            return AgentResult(response.text, "answered", step, usage, trace, messages)

        for call in response.tool_calls:
            refusal = before_tool(call.name, call.arguments) if before_tool else None
            if refusal:
                result = {"ok": False, "error": refusal}
                trace.append(TraceEvent("guard", {"name": call.name, "arguments": call.arguments, "reason": refusal}))
            else:
                result = tools.invoke(call.name, call.arguments)
            trace.append(TraceEvent("tool", {"name": call.name, "arguments": call.arguments, "result": result}))
            messages.append(Message("tool", to_text(result), tool_call_id=call.id))

        if usage.input_tokens + usage.output_tokens > budget.max_tokens:
            return _stop("max_tokens", step, usage, trace, messages)
        if time.perf_counter() - start > budget.max_seconds:
            return _stop("max_seconds", step, usage, trace, messages)

    return _stop("max_steps", budget.max_steps, usage, trace, messages)


def _stop(reason, steps, usage, trace, messages) -> AgentResult:
    trace.append(TraceEvent("stop", {"reason": reason}))
    return AgentResult(f"Stopped: {reason}.", reason, steps, usage, trace, messages)
