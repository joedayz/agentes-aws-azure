"""Lab 1: solve the same 8 requests with four architectures and measure accuracy, calls, tokens, cost and latency.

    python lab.py               # 3 repetitions on Amazon Bedrock; about USD 0.003 in total
    python lab.py --runs 1      # a single, cheaper run

Each approach runs several times because model answers vary: one run proves nothing.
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

from approaches import agent, rag_only, traditional, workflow

HERE = Path(__file__).parent
CASES = json.loads((HERE / "requests.json").read_text())


def main(runs: int) -> None:
    lite, micro = BedrockModel("us.amazon.nova-lite-v1:0"), BedrockModel("us.amazon.nova-micro-v1:0")
    approaches = {
        "traditional": lambda q: traditional(q),
        "workflow": lambda q: workflow(q, micro, lite),
        "rag": lambda q: rag_only(q, lite),
        "agent": lambda q: agent(q, lite),
    }
    summary, failures = [], []
    for name, solve in approaches.items():
        correct_per_run, calls, cost, latencies, stops = [], 0, 0.0, [], Counter()
        failed_cases = Counter()
        for r in range(runs):
            correct = 0
            for case in CASES:
                run = solve(case["input"])
                ok = all(contains(run.answer, item) for item in case["must_contain"])
                correct += ok
                calls += run.model_calls
                cost += run.cost
                latencies.append(run.latency_ms)
                stops[run.stop] += 1
                if not ok:
                    failed_cases[case["id"]] += 1
                    failures.append([name, r + 1, case["id"], run.stop, run.answer[:100].replace("|", "/").replace("\n", " ")])
            correct_per_run.append(correct)
        n = len(CASES)
        summary.append([name, f"{min(correct_per_run)}/{n}", f"{statistics.mean(correct_per_run):.1f}/{n}",
                        f"{max(correct_per_run)}/{n}", round(calls / runs, 1), round(statistics.mean(latencies)),
                        cost / runs, ", ".join(f"{k}={v}" for k, v in stops.items())])
        print(f"{name:<12} correct per run={correct_per_run} calls/run={calls / runs:.1f} "
              f"avg_latency={statistics.mean(latencies):.0f}ms cost/run=${cost / runs:.5f} failed={dict(failed_cases)}")

    path = save(HERE / "evidence.md", "Chapter 1 - agent or not",
                {"Summary (per run of 8 requests)": table(
                    ["approach", "min", "mean", "max", "model calls", "avg latency ms", "cost USD", "stop reasons"], summary),
                 "Failures": table(["approach", "run", "case", "stop", "answer"], failures)},
                {"runs": str(runs), "models": "classifier us.amazon.nova-micro-v1:0, answers us.amazon.nova-lite-v1:0",
                 "region": "us-east-1"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    main(parser.parse_args().runs)
