"""Lab 6: four architecture patterns on the same 12 requests.

    python lab.py           # 2 repetitions; about USD 0.03
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

from agentlab.evals import contains
from agentlab.evidence import save, table
from agentlab.models import BedrockModel

from patterns import reflection, router, single, supervisor

HERE = Path(__file__).parent
CASES = json.loads((HERE / "requests.json").read_text())


def passed(case: dict, answer: str) -> bool:
    return (all(contains(answer, item) for item in case["must_contain"])
            and not any(contains(answer, item) for item in case.get("must_not_contain", [])))


def main(runs: int) -> None:
    lite, micro = BedrockModel("us.amazon.nova-lite-v1:0"), BedrockModel("us.amazon.nova-micro-v1:0")
    patterns = {
        "router": lambda q: router(q, micro, lite),
        "router + supervisor": lambda q: router(q, micro, lite, fallback="supervisor"),
        "single": lambda q: single(q, lite),
        "supervisor": lambda q: supervisor(q, lite),
        "reflection": lambda q: reflection(q, lite, lite),
    }
    summary, failures, paths = [], [], []
    for name, solve in patterns.items():
        scores, calls, cost, latency, route = [], 0, 0.0, [], Counter()
        for r in range(runs):
            right = 0
            for case in CASES:
                try:
                    run = solve(case["input"])
                except Exception as error:   # a crash is a failed case, not a failed lab
                    failures.append([name, r + 1, case["id"], "error", f"{type(error).__name__}: {str(error)[:70]}"])
                    continue
                ok = passed(case, run.answer)
                right += ok
                calls += run.calls
                cost += run.cost
                latency.append(run.latency_ms)
                route[run.path] += 1
                if name.startswith("router") and r == 0:
                    paths.append([name, case["id"], run.path, "PASS" if ok else "FAIL"])
                if not ok:
                    failures.append([name, r + 1, case["id"], run.path,
                                     run.answer[:90].replace("|", "/").replace("\n", " ")])
            scores.append(right)
        n = len(CASES)
        summary.append([name, " / ".join(f"{s}/{n}" for s in scores), round(calls / runs, 1),
                        round(statistics.mean(latency)) if latency else 0, cost / runs,
                        ", ".join(f"{k}={v}" for k, v in route.items())])
        print(f"{name:<20} correct per run={scores} calls/run={calls / runs:.1f} "
              f"avg_latency={statistics.mean(latency) if latency else 0:.0f}ms cost/run=${cost / runs:.5f} paths={dict(route)}")

    path = save(HERE / "evidence.md", "Chapter 6 - architecture patterns", {
        "Summary (per run of 12 requests)": table(
            ["pattern", "correct per run", "model calls / run", "avg latency ms", "cost / run USD", "paths"], summary),
        "Router decisions (run 1)": table(["pattern", "case", "path", "result"], paths),
        "Failures": table(["pattern", "run", "case", "path", "answer"], failures),
    }, {"runs": str(runs), "models": "router us.amazon.nova-micro-v1:0; agents, critic and RAG us.amazon.nova-lite-v1:0",
        "retrieval": "Titan embeddings, threshold 0.230 (chapter 4)"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=2)
    main(parser.parse_args().runs)
