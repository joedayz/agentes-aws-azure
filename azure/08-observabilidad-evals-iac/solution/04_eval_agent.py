"""Evaluate the agent with a dataset: expected tools, expected facts and an LLM judge. Exit code 1 blocks a release."""
import asyncio
import json
import sys
from pathlib import Path

from agent_framework import Agent
from pydantic import BaseModel, Field

from agent_under_test import make_agent
from config import make_client, tools_used

PASS_THRESHOLD = 0.8


class Judgement(BaseModel):
    score: int = Field(description="1 (useless or wrong) to 5 (correct, complete and brief)")
    reason: str = Field(description="One short sentence")


judge = Agent(client=make_client(), name="judge",
              instructions=("You grade answers of a support assistant. Penalize facts that are not in the tool results. "
                            "Do not penalize brevity."))


async def evaluate(case: dict) -> bool:
    response = await make_agent().run(case["question"])  # fresh agent per case: no shared memory
    answer, used = response.text, tools_used(response)
    # What the tools returned: the judge needs it to tell a grounded answer from an invented one.
    evidence = [str(c.result) for m in response.messages for c in m.contents if c.type == "function_result"]

    # >>> SOLUTION: tools_ok when the set of used tools equals expect_tools; facts_ok when every must_contain text is in the answer (case-insensitive)
    tools_ok = set(case["expect_tools"]) == set(used)
    facts_ok = all(text.lower() in answer.lower() for text in case["must_contain"])
    # <<< SOLUTION

    # >>> SOLUTION: ask the judge with options={"response_format": Judgement} and read .value
    verdict = (await judge.run(
        f"Question: {case['question']}\nTool results the assistant received: {evidence or 'none'}\n"
        f"Answer: {answer}\n\nAn answer is grounded when its facts come from the tool results or are common knowledge.",
        options={"response_format": Judgement},
    )).value
    # <<< SOLUTION

    passed = tools_ok and facts_ok and verdict.score >= 4
    print(f"{'PASS' if passed else 'FAIL'} {case['id']:<16} tools={'ok' if tools_ok else used} "
          f"facts={'ok' if facts_ok else 'missing'} judge={verdict.score} ({verdict.reason})")
    return passed


async def main() -> int:
    cases = json.loads((Path(__file__).parent / "dataset.json").read_text())
    results = await asyncio.gather(*(evaluate(case) for case in cases))  # cases run in parallel
    rate = sum(results) / len(results)
    print(f"\npass rate: {rate:.0%} ({sum(results)}/{len(results)}), threshold {PASS_THRESHOLD:.0%}")
    return 0 if rate >= PASS_THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
