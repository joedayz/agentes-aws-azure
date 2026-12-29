"""Chapter 2 controls: the selection rule, the percentile and the strictness of the output contract."""
import sys
from pathlib import Path

import pytest

from agentlab.selection import ModelMeasurement, Requirements, percentile, select_model

sys.path.insert(0, str(Path(__file__).parent.parent / "part-1" / "ch02-modelos"))
from lab import correct, final_answer  # noqa: E402

MEASURED = [ModelMeasurement("micro", 0.62, 1300, 0.000015), ModelMeasurement("lite", 0.83, 1700, 0.000028),
            ModelMeasurement("pro", 0.92, 1900, 0.000295)]


def test_cheapest_model_that_meets_every_requirement_wins():
    best, rejected = select_model(MEASURED, Requirements(min_accuracy=0.9, max_p95_latency_ms=3000))
    assert best.model_id == "pro" and len(rejected) == 2


def test_relaxed_quality_bar_selects_the_cheaper_model():
    best, _ = select_model(MEASURED, Requirements(min_accuracy=0.8, max_p95_latency_ms=3000))
    assert best.model_id == "lite"


def test_no_model_is_an_explicit_outcome():
    best, rejected = select_model(MEASURED, Requirements(min_accuracy=0.99, max_p95_latency_ms=500))
    assert best is None and all("accuracy" in r and "p95" in r for r in rejected)


def test_percentile_nearest_rank():
    assert percentile([100, 200, 300, 400, 1000], 50) == 300 and percentile([100, 200, 300, 400, 1000], 95) == 1000


@pytest.mark.parametrize("text, ok", [
    ('{"intent": "ticket", "order_id": ""}', True),
    ('```json\n{"intent": "ticket", "order_id": ""}\n```', True),
    ('{"intent": "ticket", "order_id": null}', False),     # null breaks the contract that downstream code expects
    ('{"intent": "ticket", "order_id": "..."}', False),
])
def test_extraction_contract_is_strict(text, ok):
    assert correct({"expect_json": {"intent": "ticket", "order_id": ""}}, text) is ok


def test_final_answer_line_is_parsed():
    assert final_answer("10 carry over.\n30 + 10 = 40\nAnswer: 40") == "40"
    assert correct({"expect_number": 113}, "35 + 40 + 38\nAnswer: 113 USD")
    assert not correct({"expect_number": 113}, "Answer: 125")
