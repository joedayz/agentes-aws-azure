"""Targeted probe: how often does each pattern invent an order number the user never gave?

    python probe.py --runs 6      # about USD 0.005
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from agentlab.evidence import save, table
from agentlab.models import BedrockModel

from patterns import reflection, router, single

HERE = Path(__file__).parent
REQUEST = "My order has not arrived yet, what can I do?"


def main(runs: int) -> None:
    lite, micro = BedrockModel("us.amazon.nova-lite-v1:0"), BedrockModel("us.amazon.nova-micro-v1:0")
    patterns = {"router": lambda: router(REQUEST, micro, lite), "single": lambda: single(REQUEST, lite),
                "reflection": lambda: reflection(REQUEST, lite, lite)}
    rows, examples = [], []
    for name, solve in patterns.items():
        invented = revised = 0
        for _ in range(runs):
            run = solve()
            ids = re.findall(r"\b[0-9]{4}\b", run.answer)
            invented += bool(ids)
            revised += run.path == "agent + revision"
            if ids:
                examples.append([name, run.path, ", ".join(ids), run.answer[:100].replace("|", "/").replace("\n", " ")])
        rows.append([name, f"{invented}/{runs}", f"{revised}/{runs}"])
        print(f"{name:<11} invented an order number in {invented}/{runs} runs (revisions: {revised})")
    path = save(HERE / "evidence-probe.md", "Chapter 6 - invented order numbers", {
        "Result": table(["pattern", "answers with an invented order number", "revised by the critic"], rows),
        "Examples": table(["pattern", "path", "numbers", "answer"], examples),
    }, {"request": REQUEST, "runs": str(runs)})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=6)
    main(parser.parse_args().runs)
