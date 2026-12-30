"""SLIs computed from telemetry, SLOs and error budgets (chapter 30).

The SLIs are computed from the spans, the same data a production backend would have, not from counters kept
by the lab. If an SLI cannot be computed from telemetry, the telemetry is missing something.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .costs import cost_usd
from .models import Usage


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = max(0, math.ceil(p / 100 * len(ordered)) - 1)       # nearest-rank
    return ordered[k]


def _dur(span) -> float:
    return (span.end_time - span.start_time) / 1e9


def slis(spans, version: str | None = None) -> dict:
    """Per service.version when given. One conversation = one invoke_agent span."""
    def keep(s):
        return version is None or s.resource.attributes.get("service.version") == version
    agents = [s for s in spans if keep(s) and s.attributes.get("gen_ai.operation.name") == "invoke_agent"]
    chats = [s for s in spans if keep(s) and s.attributes.get("gen_ai.operation.name") == "chat"]
    tools = [s for s in spans if keep(s) and s.attributes.get("gen_ai.operation.name") == "execute_tool"]
    cost: dict[str, float] = {}
    for c in chats:
        conv = c.attributes.get("gen_ai.conversation.id", "?")
        usage = Usage(c.attributes.get("gen_ai.usage.input_tokens", 0), c.attributes.get("gen_ai.usage.output_tokens", 0))
        model = c.attributes.get("gen_ai.response.model") or c.attributes.get("gen_ai.request.model")
        cost[conv] = cost.get(conv, 0.0) + cost_usd(model, usage)
    n = len(agents)
    failed = [s for s in agents if "error.type" in s.attributes]
    durations = [_dur(s) for s in agents]
    chat_errors = [c for c in chats if "error.type" in c.attributes]
    tool_errors = [t for t in tools if t.attributes.get("error.type") in ("tool_error", "invalid_arguments")]
    return {
        "conversations": n,
        "availability": 1 - len(failed) / n if n else float("nan"),
        "latency_p50_s": percentile(durations, 50),
        "latency_p95_s": percentile(durations, 95),
        "cost_per_conversation_usd": sum(cost.values()) / n if n else float("nan"),
        "model_calls": len(chats),
        "model_call_errors": len(chat_errors),
        "tool_calls": len(tools),
        "tool_error_rate": len(tool_errors) / len(tools) if tools else 0.0,
        "denied_tool_calls": sum(1 for t in tools if t.attributes.get("error.type") == "denied"),
    }


@dataclass
class SLO:
    name: str
    sli: str
    target: float
    direction: str          # ">=" or "<="
    window: str = "28d"

    def met(self, value: float) -> bool:
        if value != value:   # NaN: no data is not a pass
            return False
        return value >= self.target if self.direction == ">=" else value <= self.target


def load_slos(path: Path) -> list[SLO]:
    return [SLO(**s) for s in json.loads(path.read_text())["slos"]]


def evaluate(values: dict, slos: list[SLO]) -> list[dict]:
    return [{"slo": s.name, "sli": s.sli, "target": f"{s.direction} {s.target}", "value": values.get(s.sli),
             "met": s.met(values.get(s.sli, float("nan")))} for s in slos]


def burn_rate(availability: float, target: float) -> float:
    """How fast the error budget burns: 1.0 spends exactly the budget over the window; 14.4 spends 2% of a
    30-day budget in one hour (the usual fast-burn page threshold)."""
    budget = 1 - target
    return (1 - availability) / budget if budget > 0 else float("inf")
