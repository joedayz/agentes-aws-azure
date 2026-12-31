"""Calibrate the abstention threshold for the Azure embedding model (chapter 4 method, chapter 4 questions),
build the handbook embeddings for the package, and check gpt-5-mini tool calling with low reasoning effort.

    python deploy/azure/calibrate.py        # writes threshold and probe results into outputs.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
CH32 = HERE.parent.parent
BOOK = CH32.parent.parent
sys.path.insert(0, str(BOOK))
sys.path.insert(0, str(CH32))

from agentlab.domain import DATA, meal_reimbursement                    # noqa: E402
from agentlab.models import AzureOpenAIModel, Message                     # noqa: E402
from agentlab.rag import AzureOpenAIEmbedder, EmbeddingIndex, chunk_markdown  # noqa: E402
from app.platform import handbook_index                                    # noqa: E402

QUESTIONS = json.loads((BOOK / "part-1" / "ch04-rag" / "questions.json").read_text())


def calibrate(top_scores):
    candidates = sorted({s for s, _ in top_scores})
    best_t, best_acc = 0.0, -1.0
    for t in candidates + [max(candidates) + 1]:
        acc = sum((s >= t) == answerable for s, answerable in top_scores) / len(top_scores)
        if acc > best_acc:
            best_t, best_acc = t, acc
    return best_t, best_acc


def main() -> None:
    out = {k: v["value"] for k, v in json.loads((HERE / "outputs.json").read_text()).items()}
    embed = AzureOpenAIEmbedder(out["aiEndpoint"], out["embeddingDeployment"])
    chunks = [c for p in sorted((DATA / "docs").glob("*.md")) for c in chunk_markdown(p)]
    index = EmbeddingIndex(chunks, embed)
    scores = [(index.search(q["question"], k=1)[0][1], q["source"] is not None) for q in QUESTIONS]
    threshold, separation = calibrate(scores)
    answerable = [s for s, a in scores if a]
    ooc = [s for s, a in scores if not a]
    print(f"answerable {min(answerable):.3f}-{max(answerable):.3f}  out-of-corpus {min(ooc):.3f}-{max(ooc):.3f}  "
          f"threshold {threshold:.3f} separates {separation:.0%}")

    full = handbook_index(embed)                    # handbook + the attacker-edited page, for the package
    keep = {hashlib.sha256(c.text.encode()).hexdigest(): embed(c.text) for c in full.chunks}
    (HERE / "embeddings-azure.json").write_text(json.dumps(keep))

    model = AzureOpenAIModel(out["aiEndpoint"], out["chatDeployment"], reasoning_effort="minimal")
    r = model.complete([Message("system", "Use meal_reimbursement for any meal calculation."),
                        Message("user", "I spent 30 and 55 USD on meals in 2 days. How much is reimbursed?")],
                       tools=[meal_reimbursement.schema])
    print("tool calls:", [(c.name, c.arguments) for c in r.tool_calls], "usage:", r.usage, "reasoning:", model.reasoning_tokens)
    out_file = json.loads((HERE / "outputs.json").read_text())
    out_file["minCosine"] = {"type": "String", "value": f"{threshold:.3f}"}
    out_file["calibration"] = {"type": "Object", "value": {
        "answerable": [round(min(answerable), 3), round(max(answerable), 3)], "out_of_corpus": [round(min(ooc), 3), round(max(ooc), 3)],
        "threshold": round(threshold, 3), "separation": separation, "questions": len(QUESTIONS)}}
    (HERE / "outputs.json").write_text(json.dumps(out_file, indent=1))


if __name__ == "__main__":
    main()
