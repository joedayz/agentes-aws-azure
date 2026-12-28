"""Evaluate the capstone agent with the shared dataset. Exit code 1 when the pass rate is below the threshold."""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field
from strands import Agent
from strands.models import BedrockModel

from config import SHARED
from support import cfg, clean, make_supervisor

PASS_THRESHOLD = 0.8
# A stronger, different model grades the agent: it avoids self-grading, and Nova Lite sometimes ran out of tokens
# while producing the structured judgement.
JUDGE_MODEL_ID = os.getenv("JUDGE_MODEL_ID", "us.amazon.nova-pro-v1:0")


class Judgement(BaseModel):
    score: int = Field(description="1 (wrong or invented) to 5 (correct, grounded and brief)")
    reason: str = Field(description="One short sentence")


def evidence(supervisor: Agent) -> list[str]:
    """What the specialists answered: the facts the supervisor was allowed to use."""
    return [part["text"] for message in supervisor.messages for block in message["content"]
            if "toolResult" in block for part in block["toolResult"]["content"] if "text" in part]


def contains(answer: str, item) -> bool:
    """An item is a text, or a list of alternative texts (any of them is enough). Case-insensitive."""
    options = item if isinstance(item, list) else [item]
    text = answer.lower().replace("\u2019", "'")  # models often write typographic apostrophes: couldn’t
    return any(option.lower() in text for option in options)


def evaluate(case: dict) -> tuple[bool, str]:
    supervisor = make_supervisor()  # fresh agent per case: no shared memory
    try:
        answer = clean(supervisor(case["question"]))
    except Exception as error:  # a crash of the agent is a failed case, not a failed evaluation run
        return False, f"FAIL {case['id']:<14} agent error: {type(error).__name__}: {str(error)[:90]}"
    used = sorted(supervisor.event_loop_metrics.tool_metrics)  # one turn per case, so counts are per question

    expected = case["expect_specialists"]  # null in the dataset: any specialist is acceptable
    specialists_ok = expected is None or set(used) == set(expected)
    facts_ok = all(contains(answer, item) for item in case["must_contain"])

    judge = Agent(model=BedrockModel(model_id=JUDGE_MODEL_ID, region_name=cfg["region"], max_tokens=1024),
                  callback_handler=None,
                  system_prompt="You grade a support assistant. Penalize facts that are not in the evidence. "
                                "Do not penalize brevity or honest 'I do not know' answers when the evidence has no data.")
    try:
        verdict = judge(
            f"Question: {case['question']}\nEvidence from specialists: {evidence(supervisor) or 'none'}\nAnswer: {answer}",
            structured_output_model=Judgement,
        ).structured_output
    except Exception as error:
        return False, f"FAIL {case['id']:<14} judge error: {type(error).__name__}"

    passed = specialists_ok and facts_ok and verdict.score >= 4
    line = (f"{'PASS' if passed else 'FAIL'} {case['id']:<14} specialists={'ok' if specialists_ok else used} "
            f"facts={'ok' if facts_ok else 'missing'} judge={verdict.score} ({verdict.reason[:90]})")
    if not passed:
        line += f"\n     answer: {answer[:200]!r}"
    return passed, line


def main() -> int:
    cases = json.loads((SHARED / "dataset.json").read_text())
    with ThreadPoolExecutor(max_workers=4) as pool:  # cases are independent: run them in parallel
        results = list(pool.map(evaluate, cases))
    for _, line in results:
        print(line)
    passed = sum(ok for ok, _ in results)
    rate = passed / len(results)
    print(f"\npass rate: {rate:.0%} ({passed}/{len(results)}), threshold {PASS_THRESHOLD:.0%}")
    return 0 if rate >= PASS_THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
