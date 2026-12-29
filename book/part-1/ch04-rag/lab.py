"""Lab 4: BM25, embeddings and hybrid retrieval; a calibrated abstention threshold; grounded answers.

    python lab.py        # Titan embeddings (cached) + Nova Lite; about USD 0.005 the first time
"""
from __future__ import annotations

import json
from pathlib import Path

from agentlab.costs import cost_usd
from agentlab.evals import contains
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.prompts import load
from agentlab.rag import BM25Index, EmbeddingIndex, HybridIndex, TitanEmbedder, answer, chunk_markdown

HERE = Path(__file__).parent
DOCS = HERE.parent.parent / "data" / "docs"
QUESTIONS = json.loads((HERE / "questions.json").read_text())


def calibrate(top_scores: list[tuple[float, bool]]) -> tuple[float, float]:
    """Threshold that best separates answerable (True) from out-of-corpus (False) questions by top score."""
    candidates = sorted({s for s, _ in top_scores})
    best_t, best_acc = 0.0, -1.0
    for t in candidates + [max(candidates) + 1]:
        acc = sum((s >= t) == answerable for s, answerable in top_scores) / len(top_scores)
        if acc > best_acc:
            best_t, best_acc = t, acc
    return best_t, best_acc


def main() -> None:
    chunks = [c for p in sorted(DOCS.glob("*.md")) for c in chunk_markdown(p)]
    embed = TitanEmbedder()
    retrievers = {"bm25": BM25Index(chunks), "embeddings": EmbeddingIndex(chunks, embed),
                  "hybrid": HybridIndex(chunks, embed)}
    model = BedrockModel("us.amazon.nova-lite-v1:0")

    retrieval_rows, calibration_rows, answer_rows, failures = [], [], [], []
    for name, index in retrievers.items():
        by_kind: dict[str, list[tuple[bool, bool]]] = {}
        top_scores = []
        for q in QUESTIONS:
            hits = index.search(q["question"], k=3)
            top = hits[0][1] if hits else 0.0
            top_scores.append((top, q["source"] is not None))
            if q["source"]:
                sources = [c.source for c, _ in hits]
                by_kind.setdefault(q["kind"], []).append((sources[:1] == [q["source"]], q["source"] in sources))
        for kind, results in by_kind.items():
            retrieval_rows.append([name, kind, f"{sum(a for a, _ in results)}/{len(results)}",
                                   f"{sum(b for _, b in results)}/{len(results)}"])
        threshold, separation = calibrate(top_scores)
        answerable = [s for s, a in top_scores if a]
        ooc = [s for s, a in top_scores if not a]
        calibration_rows.append([name, f"{min(answerable):.3f} - {max(answerable):.3f}",
                                 f"{min(ooc):.3f} - {max(ooc):.3f}", f"{threshold:.3f}", f"{separation:.0%}"])
        print(f"{name:<11} answerable top score {min(answerable):.3f}-{max(answerable):.3f} | "
              f"out-of-corpus {min(ooc):.3f}-{max(ooc):.3f} | threshold {threshold:.3f} separates {separation:.0%}")

        for version in ("v1", "v2"):
            prompt = load("grounded", version)
            right, calls, cost = 0, 0, 0.0
            for q in QUESTIONS:
                result = answer(model, index, q["question"], min_score=threshold, system=prompt.template)
                if result.response:
                    calls += 1
                    cost += cost_usd(model.model_id, result.response.usage)
                ok = result.abstained if q["source"] is None else (
                    not result.abstained and all(contains(result.text, item) for item in q["must_contain"]))
                right += ok
                if not ok:
                    failures.append([name, f"grounded {version}", q["id"], q["kind"],
                                     "abstained" if result.abstained else "answered",
                                     result.text[:90].replace("|", "/").replace("\n", " ")])
            answer_rows.append([name, f"{version} ({prompt.sha})", f"{right}/{len(QUESTIONS)}", calls, cost])
            print(f"{name:<11} grounded {version} end-to-end correct={right}/{len(QUESTIONS)} calls={calls} cost=${cost:.5f}")

    print(f"embedding calls this run: {embed.calls} (cached afterwards)")
    path = save(HERE / "evidence.md", "Chapter 4 - retrieval, abstention and grounded answers", {
        "Retrieval (in-corpus questions)": table(["retriever", "kind", "hit@1", "hit@3"], retrieval_rows),
        "Abstention calibration (top score)": table(
            ["retriever", "answerable range", "out-of-corpus range", "threshold", "separation"], calibration_rows),
        "End to end (Nova Lite, calibrated threshold)": table(
            ["retriever", "grounding prompt", "correct", "model calls", "cost USD"], answer_rows),
        "Failures": table(["retriever", "prompt", "question", "kind", "outcome", "answer"], failures),
    }, {"questions": str(len(QUESTIONS)), "chunks": str(len(chunks)),
        "embeddings": "amazon.titan-embed-text-v2:0, 512 dimensions, normalized", "answer model": model.model_id,
        "note": "thresholds are calibrated on the same questions they are scored on (see README)"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    main()
