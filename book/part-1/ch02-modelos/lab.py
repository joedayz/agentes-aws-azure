"""Lab 2: measure three models with naive and engineered prompts, and let a rule choose the model.

    python lab.py             # Nova Micro, Lite and Pro; 3 repetitions; about USD 0.02

A model is never measured alone: it is measured with a prompt. The selection uses the engineered prompts,
because those are the ones that would go to production.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from agentlab import Message
from agentlab.costs import cost_usd
from agentlab.evals import contains
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.selection import ModelMeasurement, Requirements, percentile, select_model

HERE = Path(__file__).parent
TASKS = json.loads((HERE / "tasks.json").read_text())
MODELS = ["us.amazon.nova-micro-v1:0", "us.amazon.nova-lite-v1:0", "us.amazon.nova-pro-v1:0"]
REQUIREMENTS = Requirements(min_accuracy=0.9, max_p95_latency_ms=3000)


def final_answer(text: str) -> str:
    """Value after the last 'Answer:' line, or the whole text."""
    lines = [l for l in text.strip().splitlines() if l.lower().strip().startswith("answer:")]
    return lines[-1].split(":", 1)[1].strip() if lines else text.strip()


def correct(task: dict, text: str) -> bool:
    if "expect_json" in task:
        match = re.search(r"\{.*\}", text, re.S)
        try:
            got = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            return False
        return all(got.get(k) == v for k, v in task["expect_json"].items())   # null is not "": strict contract
    if "expect_number" in task:
        numbers = re.findall(r"-?\d+(?:\.\d+)?", final_answer(text).replace(",", ""))
        return bool(numbers) and float(numbers[-1]) == task["expect_number"]
    if "expect_answer" in task:
        return final_answer(text).lower().strip(" .") == task["expect_answer"]
    if "expect_start" in task:
        return text.strip().lower().startswith(task["expect_start"])
    return all(contains(text, item) for item in task["must_contain"])


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def measure(model_id: str, prompt_set: str, runs: int, temperature: float) -> dict:
    model = BedrockModel(model_id)
    tasks = [t for t in TASKS if t["set"] in (prompt_set, "both")]
    latencies, cost, right, total, consistent, by_kind, failures = [], 0.0, 0, 0, 0, {}, []
    for task in tasks:
        answers = []
        for _ in range(runs):
            r = model.complete([Message("user", task["prompt"])], max_tokens=400, temperature=temperature)
            ok = correct(task, r.text)
            right += ok
            total += 1
            by_kind.setdefault(task["kind"], []).append(ok)
            latencies.append(r.latency_ms)
            cost += cost_usd(model_id, r.usage)
            answers.append(normalize(r.text))
            if not ok:
                failures.append([model_id.split(".")[2], prompt_set, task["id"], final_answer(r.text)[:70].replace("|", "/").replace("\n", " ")])
        consistent += len(set(answers)) == 1
    return {"accuracy": right / total, "p50": percentile(latencies, 50), "p95": percentile(latencies, 95),
            "cost_per_request": cost / total, "consistency": consistent / len(tasks),
            "by_kind": {k: sum(v) / len(v) for k, v in by_kind.items()}, "failures": failures}


def main(runs: int) -> None:
    rows, measured, failures = [], [], []
    for model_id in MODELS:
        for prompt_set in ("naive", "engineered"):
            m = measure(model_id, prompt_set, runs, temperature=0)
            failures += m["failures"]
            if prompt_set == "engineered":
                measured.append(ModelMeasurement(model_id, m["accuracy"], m["p95"], m["cost_per_request"]))
            kinds = ", ".join(f"{k} {v:.0%}" for k, v in m["by_kind"].items())
            rows.append([model_id, prompt_set, f"{m['accuracy']:.0%}", kinds, round(m["p50"]), round(m["p95"]),
                         m["cost_per_request"], f"{m['consistency']:.0%}"])
            print(f"{model_id:<28} {prompt_set:<10} accuracy={m['accuracy']:.0%} ({kinds}) p50={m['p50']:.0f}ms "
                  f"p95={m['p95']:.0f}ms cost/request=${m['cost_per_request']:.7f} consistent={m['consistency']:.0%}")

    hot = measure("us.amazon.nova-lite-v1:0", "engineered", runs, temperature=1.0)
    print(f"nova-lite engineered, temperature 1.0: accuracy={hot['accuracy']:.0%} consistent={hot['consistency']:.0%}")

    best, rejected = select_model(measured, REQUIREMENTS)
    decision = (f"Selected: **{best.model_id}**, the cheapest model that meets accuracy >= "
                f"{REQUIREMENTS.min_accuracy:.0%} and p95 <= {REQUIREMENTS.max_p95_latency_ms:.0f} ms with the "
                f"engineered prompts." if best else "No model meets the requirements.")
    decision += "\n\nRejected:\n" + ("\n".join(f"- {r}" for r in rejected) or "- none")
    print("\n" + decision)

    path = save(HERE / "evidence.md", "Chapter 2 - model selection", {
        "Temperature 0": table(["model", "prompts", "accuracy", "by kind", "p50 ms", "p95 ms", "cost / request USD",
                                "same answer across runs"], rows),
        "Temperature 1.0 (nova-lite, engineered prompts)": table(
            ["accuracy", "same answer across runs"], [[f"{hot['accuracy']:.0%}", f"{hot['consistency']:.0%}"]]),
        "Decision": decision,
        "Failures": table(["model", "prompts", "task", "final answer"], failures),
    }, {"runs per task": str(runs), "region": "us-east-1", "prices": "data/prices.json (AWS Price List API)"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    main(parser.parse_args().runs)
