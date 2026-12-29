"""Model selection as a rule, not a preference: the cheapest model that meets every requirement wins."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModelMeasurement:
    model_id: str
    accuracy: float          # 0..1 on the task set
    p95_latency_ms: float
    cost_per_request: float  # USD


@dataclass
class Requirements:
    min_accuracy: float
    max_p95_latency_ms: float
    max_cost_per_request: float = float("inf")


def select_model(measured: list[ModelMeasurement], req: Requirements) -> tuple[ModelMeasurement | None, list[str]]:
    """Return the cheapest model that meets the requirements, and the reasons each other model was rejected."""
    reasons, eligible = [], []
    for m in measured:
        problems = []
        if m.accuracy < req.min_accuracy:
            problems.append(f"accuracy {m.accuracy:.0%} < {req.min_accuracy:.0%}")
        if m.p95_latency_ms > req.max_p95_latency_ms:
            problems.append(f"p95 {m.p95_latency_ms:.0f}ms > {req.max_p95_latency_ms:.0f}ms")
        if m.cost_per_request > req.max_cost_per_request:
            problems.append(f"cost ${m.cost_per_request:.6f} > ${req.max_cost_per_request:.6f}")
        (reasons.append(f"{m.model_id}: {', '.join(problems)}") if problems else eligible.append(m))
    best = min(eligible, key=lambda m: m.cost_per_request) if eligible else None
    return best, reasons


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile; enough for small lab samples."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(p / 100 * len(ordered) + 0.5) - 1))
    return ordered[index]
