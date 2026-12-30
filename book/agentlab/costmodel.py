"""Cost model of the support platform (chapter 25): measured usage per turn x price lists = monthly cost.

Every input is either measured by the lab (tokens, model and tool calls, journal and audit writes, telemetry
bytes, duration) or a price read from a provider API (data/prices.json, data/infra-prices.json). The few
values that are neither are explicit assumptions in ASSUMPTIONS, shown in the evidence next to the result.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from .costs import cost_usd
from .models import Usage

DATA = Path(__file__).parent.parent / "data"

ASSUMPTIONS = {
    "function_memory_gb": (0.5, "memory of the function that runs a turn (both clouds)"),
    "cosmos_write_ru_per_kb": (6.0, "RU per ~1 KB write with default indexing; Cosmos DB does not publish a fixed "
                                    "value (point reads of 1 KB are 1 RU); measure with x-ms-request-charge"),
    "azure_tokens_factor": (1.0, "gpt-5-mini tokens per turn relative to the Nova Lite measurement; not measured, "
                                 "different tokenizer and reasoning tokens"),
}


@dataclass
class TurnProfile:
    """What one turn consumes, measured."""
    turns: int
    input_tokens: float
    output_tokens: float
    model_calls: float
    tool_calls: float
    state_writes: float           # journal steps + run record + audit records
    state_write_kb: float         # mean size per write
    state_reads: float
    telemetry_bytes: float        # serialized spans per turn
    duration_s: float


def load_prices() -> dict:
    return json.loads((DATA / "infra-prices.json").read_text())


def _write_units(kb: float, unit_kb: float) -> int:
    return max(1, math.ceil(kb / unit_kb))


def per_turn(profile: TurnProfile, cloud: str, model_id: str, prices: dict | None = None,
             assumptions: dict | None = None) -> dict[str, float]:
    """USD per turn by component."""
    p = (prices or load_prices())[cloud]
    a = {k: v[0] for k, v in ASSUMPTIONS.items()} | (assumptions or {})
    gb_s = profile.duration_s * a["function_memory_gb"]
    gb_telemetry = profile.telemetry_bytes / 1e9
    if cloud == "aws":
        model = cost_usd(model_id, Usage(round(profile.input_tokens), round(profile.output_tokens)))
        return {
            "model": model,
            "compute": p["lambda_request"]["usd"] + gb_s * p["lambda_gb_second"]["usd"],
            "state": profile.state_writes * _write_units(profile.state_write_kb, 1) * p["dynamodb_write_request_unit"]["usd"]
                     + profile.state_reads * p["dynamodb_read_request_unit"]["usd"],
            "telemetry": gb_telemetry * p["cloudwatch_logs_ingested_gb"]["usd"],
            "api": p["http_api_request"]["usd"],
        }
    f = a["azure_tokens_factor"]
    model = (profile.input_tokens * f / 1000 * p["gpt-5-mini_input_1k"]["usd"]
             + profile.output_tokens * f / 1000 * p["gpt-5-mini_output_1k"]["usd"])
    return {
        "model": model,
        "compute": p["functions_flex_execution"]["usd"] + gb_s * p["functions_flex_gb_second"]["usd"],
        "state": (profile.state_writes * a["cosmos_write_ru_per_kb"] * max(1.0, profile.state_write_kb)
                  + profile.state_reads) * p["cosmos_serverless_ru"]["usd"],
        "telemetry": gb_telemetry * p["log_analytics_ingested_gb"]["usd"],
        "api": p["apim_consumption_call"]["usd"],
    }


def monthly(profile: TurnProfile, cloud: str, model_id: str, turns_per_month: int, fixed_turns: int = 0,
            **kw) -> dict:
    """Monthly cost for user turns plus fixed operational turns (synthetic probes, nightly evaluation)."""
    unit = per_turn(profile, cloud, model_id, **kw)
    total_turns = turns_per_month + fixed_turns
    by_component = {k: v * total_turns for k, v in unit.items()}
    return {"cloud": cloud, "turns": turns_per_month, "fixed_turns": fixed_turns, "per_turn": sum(unit.values()),
            "components": by_component, "total": sum(by_component.values()),
            "model_share": by_component["model"] / sum(by_component.values())}


def profile_dict(profile: TurnProfile) -> dict:
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in asdict(profile).items()}
