"""Chapter 4 controls: fusion, calibration and abstention behave as designed, without any cloud call."""
from pathlib import Path

from agentlab import ModelResponse
from agentlab.models import ScriptedModel
from agentlab.prompts import load
from agentlab.rag import Chunk, EmbeddingIndex, HybridIndex, answer, cosine, rrf
from conftest import chapter_module

calibrate = chapter_module("ch04-rag").calibrate

CHUNKS = [Chunk("a", "expenses.md", "Meals are reimbursed up to 40 USD per day while traveling."),
          Chunk("b", "remote-work.md", "Employees may work from home up to 3 days per week."),
          Chunk("c", "vacation-policy.md", "Every employee has 30 days of paid time off per year.")]

# A tiny fake embedding: words mapped to topics, so "dinner" lands near "meals" like a real model would.
TOPICS = {"meal": 0, "meals": 0, "dinner": 0, "food": 0, "home": 1, "remote": 1, "wifi": 1,
          "vacation": 2, "holidays": 2, "time": 2, "salary": 3, "ceo": 3}


def fake_embed(text: str) -> list[float]:
    v = [0.0] * 4
    for word in text.lower().replace("?", " ").replace(".", " ").split():
        if word in TOPICS:
            v[TOPICS[word]] += 1
    return v


def test_rrf_rewards_documents_found_by_both_retrievers():
    # "a" is second in both rankings; "b" and "c" are first in only one each.
    fused = rrf([[(CHUNKS[1], 9.0), (CHUNKS[0], 1.0)], [(CHUNKS[2], 0.9), (CHUNKS[0], 0.8)]], top=3)
    assert fused[0][0].id == "a"


def test_rrf_ignores_the_scale_of_each_score():
    fused = rrf([[(CHUNKS[0], 1000.0)], [(CHUNKS[1], 0.001)]], top=2)
    assert fused[0][1] == fused[1][1]


def test_embeddings_bridge_synonyms_that_keywords_miss():
    hit = EmbeddingIndex(CHUNKS, fake_embed).search("Is dinner covered?", k=1)[0]
    assert hit[0].source == "expenses.md" and cosine(fake_embed("dinner"), fake_embed("meals")) == 1.0


def test_hybrid_reports_cosine_so_thresholds_keep_their_meaning():
    score = HybridIndex(CHUNKS, fake_embed).search("dinner", k=1)[0][1]
    assert 0.0 <= score <= 1.0


def test_calibration_picks_the_threshold_that_separates_best():
    scores = [(0.6, True), (0.4, True), (0.25, True), (0.2, False), (0.1, False)]
    threshold, separation = calibrate(scores)
    assert 0.2 < threshold <= 0.25 and separation == 1.0


def test_out_of_corpus_question_abstains_without_spending_tokens():
    model = ScriptedModel([lambda m: ModelResponse(text="invented")])
    result = answer(model, EmbeddingIndex(CHUNKS, fake_embed), "What is the CEO salary?", min_score=0.5)
    assert result.abstained and model.calls == 0


def test_grounding_prompts_are_versioned_and_v2_allows_equivalent_terms():
    v1, v2 = load("grounded", "v1"), load("grounded", "v2")
    assert v1.sha != v2.sha and "different words" in v2.template and "I do not know" in v2.template
