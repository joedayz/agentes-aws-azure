"""Evaluate the agent with a dataset: expected tools, expected facts, and an LLM judge."""
import json
import sys
from pathlib import Path

from pydantic import BaseModel, Field
from strands import Agent
from strands.models import BedrockModel

from agent_under_test import MODEL_ID, REGION, clean, make_agent

PASS_THRESHOLD = 0.8  # share of cases that must pass


class Judgement(BaseModel):
    """Score of an answer."""

    score: int = Field(description="1 (useless or wrong) to 5 (correct, complete and brief)")
    reason: str = Field(description="One short sentence")


judge = Agent(
    model=BedrockModel(model_id=MODEL_ID, region_name=REGION), callback_handler=None,
    system_prompt="You grade answers of a support assistant. Be strict and honest about invented facts.",
)

cases = json.loads((Path(__file__).parent / "dataset.json").read_text())
results = []

for case in cases:
    agent = make_agent()  # fresh agent per case: no shared memory
    result = agent(case["question"])
    answer = clean(result)
    used = list(result.metrics.tool_metrics.keys())

    # >>> SOLUTION: check (1) the expected tools were used, (2) every must_contain text appears in the answer (case-insensitive)
    tools_ok = set(case["expect_tools"]) == set(used)
    facts_ok = all(text.lower() in answer.lower() for text in case["must_contain"])
    # <<< SOLUTION

    # >>> SOLUTION: ask the judge for a Judgement with structured_output_model and keep result.structured_output
    verdict = judge(
        f"Question: {case['question']}\nTool results available to the assistant: {used}\nAnswer: {answer}",
        structured_output_model=Judgement,
    ).structured_output
    # <<< SOLUTION

    passed = tools_ok and facts_ok and verdict.score >= 4
    results.append(passed)
    print(f"{'PASS' if passed else 'FAIL'} {case['id']:<16} tools={'ok' if tools_ok else used} "
          f"facts={'ok' if facts_ok else 'missing'} judge={verdict.score} ({verdict.reason})")

rate = sum(results) / len(results)
print(f"\npass rate: {rate:.0%} ({sum(results)}/{len(results)}), threshold {PASS_THRESHOLD:.0%}")
sys.exit(0 if rate >= PASS_THRESHOLD else 1)  # a non-zero exit code lets CI block the release
