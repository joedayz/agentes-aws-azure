"""Evaluate the Azure capstone agent with the shared dataset. Exit code 1 when the pass rate is below the threshold."""
import asyncio
import json
import sys

from agent_framework import Agent
from pydantic import BaseModel, Field

from config import SHARED
from support import evidence, make_client, make_supervisor, specialists_used

PASS_THRESHOLD = 0.8
LIMIT = asyncio.Semaphore(4)  # parallel cases, without hitting the model rate limit


class Judgement(BaseModel):
    score: int = Field(description="1 (wrong or invented) to 5 (correct, grounded and brief)")
    reason: str = Field(description="One short sentence")


def contains(answer: str, item) -> bool:
    """An item is a text, or a list of alternative texts (any of them is enough). Case-insensitive."""
    options = item if isinstance(item, list) else [item]
    text = answer.lower().replace("\u2019", "'")  # models often write typographic apostrophes: couldn’t
    return any(option.lower() in text for option in options)


async def evaluate(case: dict) -> tuple[bool, str]:
    async with LIMIT:
        try:
            response = await make_supervisor().run(case["question"])  # fresh agent per case
        except Exception as error:  # a crash of the agent is a failed case, not a failed run
            return False, f"FAIL {case['id']:<14} agent error: {type(error).__name__}: {str(error)[:90]}"
        answer, used = response.text, specialists_used(response)

        expected = case["expect_specialists"]  # null: any specialist is acceptable
        specialists_ok = expected is None or set(used) == set(expected)
        facts_ok = all(contains(answer, item) for item in case["must_contain"])

        # Only gpt-5-mini is deployed, so the judge is the same model as the agent (see the README).
        judge = Agent(client=make_client(), name="judge",
                      instructions="You grade a support assistant. Penalize facts that are not in the evidence. "
                                   "Do not penalize brevity or honest 'I do not know' answers when the evidence has no data.")
        try:
            verdict = (await judge.run(
                f"Question: {case['question']}\nEvidence from specialists: {evidence(response) or 'none'}\nAnswer: {answer}",
                options={"response_format": Judgement})).value
        except Exception as error:
            return False, f"FAIL {case['id']:<14} judge error: {type(error).__name__}"

        passed = specialists_ok and facts_ok and verdict.score >= 4
        line = (f"{'PASS' if passed else 'FAIL'} {case['id']:<14} specialists={'ok' if specialists_ok else used} "
                f"facts={'ok' if facts_ok else 'missing'} judge={verdict.score} ({verdict.reason[:90]})")
        if not passed:
            line += f"\n     answer: {answer[:200]!r}"
        return passed, line


async def main() -> int:
    cases = json.loads((SHARED / "dataset.json").read_text())
    results = await asyncio.gather(*(evaluate(case) for case in cases))
    for _, line in results:
        print(line)
    passed = sum(ok for ok, _ in results)
    rate = passed / len(results)
    print(f"\npass rate: {rate:.0%} ({passed}/{len(results)}), threshold {PASS_THRESHOLD:.0%}")
    return 0 if rate >= PASS_THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
