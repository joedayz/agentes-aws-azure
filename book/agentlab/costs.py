"""Token economics: price a run with versioned prices (data/prices.json), never with numbers from memory."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .models import Usage

PRICES_FILE = Path(__file__).parent.parent / "data" / "prices.json"


@lru_cache(maxsize=1)
def prices() -> dict:
    return json.loads(PRICES_FILE.read_text())


def cost_usd(model_id: str, usage: Usage) -> float:
    if model_id.startswith("scripted"):   # offline test models are free
        return 0.0
    table = prices().get(model_id)
    if table is None:
        raise KeyError(f"no price for {model_id} in {PRICES_FILE.name}; refresh it with tools/fetch_prices.py")
    return usage.input_tokens / 1000 * table["input"] + usage.output_tokens / 1000 * table["output"]


def monthly_cost(model_id: str, usage_per_request: Usage, requests_per_day: int) -> float:
    return cost_usd(model_id, usage_per_request) * requests_per_day * 30
