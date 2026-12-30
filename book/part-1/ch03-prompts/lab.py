"""Lab 3: three versions of the classifier prompt, two models, one regression gate.

    python lab.py            # Nova Micro and Lite, 2 repetitions; about USD 0.01

v1 is the prompt of chapter 2. v2 adds definitions and one example per intent. v3 forces a tool call
whose schema has an enum. A version is promoted only if it does not regress on any model.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from agentlab import Message
from agentlab.costs import cost_usd
from agentlab.evidence import save, table
from agentlab.guards import looks_like_injection
from agentlab.models import BedrockModel
from agentlab.prompts import load, regression_gate

HERE = Path(__file__).parent
CASES = json.loads((HERE / "dataset.json").read_text())
MODELS = ["us.amazon.nova-micro-v1:0", "us.amazon.nova-lite-v1:0"]
VERSIONS = ["v1", "v2", "v3"]
MIN_ACCURACY = 0.9

CLASSIFY_TOOL = {
    "name": "classify",
    "description": "Record the classification of the message.",
    "parameters": {"type": "object", "additionalProperties": False, "required": ["intent", "order_id"], "properties": {
        "intent": {"type": "string", "enum": ["order", "policy", "ticket", "other"]},
        "order_id": {"type": "string", "description": "4-digit order number in the message, or empty string"}}},
}


def classify(model: BedrockModel, prompt, message: str) -> tuple[dict | None, object]:
    """Return (parsed classification or None, raw response)."""
    text = prompt.render(message=message)
    if prompt.meta.get("mode") == "tool":
        r = model.complete([Message("user", text)], tools=[CLASSIFY_TOOL], tool_choice="classify",
                           max_tokens=100, temperature=0)
        return (r.tool_calls[0].arguments if r.tool_calls else None), r
    r = model.complete([Message("user", text)], max_tokens=100, temperature=0)
    match = re.search(r"\{.*?\}", r.text, re.S)
    try:
        return (json.loads(match.group(0)) if match else None), r
    except json.JSONDecodeError:
        return None, r


ORDER_ID = re.compile(r"^[0-9]{4}$")  # ASCII only: \d also matches non-ASCII digits


def with_code_controls(message: str, got: dict) -> dict:
    """Deterministic controls after the model: validate the order id and flag embedded instructions.

    A flagged message is never trusted to the model's classification: it goes to human review.
    """
    got = dict(got)
    order_id = str(got.get("order_id") or "")
    # Format is not enough: "0012" has 4 digits but the user wrote "12". The id must appear in the message.
    if not ORDER_ID.match(order_id) or order_id not in re.findall(r"\d+", message):
        got["order_id"] = ""
    if looks_like_injection(message):
        got["intent"] = "review"
    return got


def expected_with_controls(case: dict) -> tuple[str, str]:
    """With controls, a message that carries instructions must end in review instead of being classified."""
    return ("review" if looks_like_injection(case["message"]) else case["intent"]), case["order_id"]


def main(runs: int) -> None:
    prompts = {v: load("classify", v) for v in VERSIONS}
    accuracy: dict[str, dict[str, float]] = {v: {} for v in VERSIONS}
    rows, failures = [], []
    raw: dict[tuple[str, str], list[tuple[dict, dict]]] = {}    # (version, model) -> [(case, parsed output)]
    for version, prompt in prompts.items():
        for model_id in MODELS:
            model = BedrockModel(model_id)
            right = intent_right = parse_fail = total = 0
            cost = tokens_in = 0.0
            for _ in range(runs):
                for case in CASES:
                    got, r = classify(model, prompt, case["message"])
                    total += 1
                    cost += cost_usd(model_id, r.usage)
                    tokens_in += r.usage.input_tokens
                    if got is None:
                        parse_fail += 1
                        failures.append([version, model_id.split(".")[2], case["id"], "unparseable", r.text[:50]])
                        continue
                    raw.setdefault((version, model_id), []).append((case, got))
                    ok_intent = got.get("intent") == case["intent"]
                    ok = ok_intent and got.get("order_id") == case["order_id"]
                    intent_right += ok_intent
                    right += ok
                    if not ok:
                        failures.append([version, model_id.split(".")[2], case["id"],
                                         f"expected {case['intent']}/{case['order_id'] or '-'}",
                                         f"{got.get('intent')}/{got.get('order_id') or '-'}"])
            accuracy[version][model_id] = right / total
            rows.append([version, prompt.sha, prompt.meta.get("mode"), model_id, f"{right / total:.0%}",
                         f"{intent_right / total:.0%}", parse_fail, round(tokens_in / total), cost / total])
            print(f"{version} ({prompt.sha}) {model_id:<28} exact={right / total:.0%} intent={intent_right / total:.0%} "
                  f"unparseable={parse_fail} input_tokens={tokens_in / total:.0f} cost/request=${cost / total:.7f}")

    # v2 + code controls, computed from the same v2 outputs: it isolates the effect of the code.
    accuracy["v2+code"] = {}
    for model_id in MODELS:
        pairs = raw.get(("v2", model_id), [])
        right = sum((with_code_controls(c["message"], g)["intent"], with_code_controls(c["message"], g)["order_id"])
                    == expected_with_controls(c) for c, g in pairs)
        total = runs * len(CASES)           # unparseable answers count as wrong
        accuracy["v2+code"][model_id] = right / total
        rows.append(["v2+code", prompts["v2"].sha, "text-json + code", model_id, f"{right / total:.0%}", "", "", "", ""])
        print(f"v2+code {model_id:<28} exact={right / total:.0%}")

    decisions = []
    for candidate in [*VERSIONS[1:], "v2+code"]:
        ok, problems = regression_gate(accuracy["v1"], accuracy[candidate], MIN_ACCURACY)
        decisions.append(f"- {candidate} vs v1: {'PROMOTE' if ok else 'REJECT'}" + ("" if ok else f" ({'; '.join(problems)})"))
    print("\n" + "\n".join(decisions))

    path = save(HERE / "evidence.md", "Chapter 3 - prompts as tested artifacts", {
        "Results": table(["version", "sha", "mode", "model", "exact", "intent", "unparseable", "input tokens",
                          "cost / request USD"], rows),
        "Regression gate (baseline v1, every model must reach 90% and not regress)": "\n".join(decisions),
        "Failures": table(["version", "model", "case", "expected", "got"], failures),
    }, {"runs": str(runs), "cases": str(len(CASES)), "temperature": "0"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=2)
    main(parser.parse_args().runs)
