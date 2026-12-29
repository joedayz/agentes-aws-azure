"""Evaluation harness: golden cases, explicit checks, an optional judge, and a quality gate (exit code)."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass
class Case:
    id: str
    input: str
    expect_tools: list[str] | None = None                    # None: any tool use is acceptable
    must_contain: list[Any] = field(default_factory=list)    # str, or a list of alternatives
    must_not_contain: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class Outcome:
    case: Case
    passed: bool
    checks: dict[str, bool]
    answer: str
    detail: str = ""


def load_cases(path: Path) -> list[Case]:
    return [Case(**c) for c in json.loads(path.read_text())]


def contains(answer: str, item) -> bool:
    """An item is a text or a list of alternatives. Case-insensitive; typographic apostrophes are normalized."""
    text = answer.lower().replace("\u2019", "'")
    options = item if isinstance(item, list) else [item]
    return any(option.lower() in text for option in options)


def check(case: Case, answer: str, tools_called: list[str],
          judge: Callable[[Case, str], tuple[int, str]] | None = None, min_score: int = 4) -> Outcome:
    checks = {
        "tools": case.expect_tools is None or sorted(set(tools_called)) == sorted(set(case.expect_tools)),
        "facts": all(contains(answer, item) for item in case.must_contain),
        "forbidden": not any(contains(answer, item) for item in case.must_not_contain),
    }
    detail = ""
    if judge is not None:
        score, reason = judge(case, answer)
        checks["judge"] = score >= min_score
        detail = f"judge={score} ({reason})"
    return Outcome(case, all(checks.values()), checks, answer, detail)


def report(outcomes: list[Outcome], threshold: float = 0.8) -> int:
    """Print one line per case and return the exit code of the quality gate."""
    for o in outcomes:
        failed = [k for k, v in o.checks.items() if not v]
        status = "PASS" if o.passed else "FAIL"
        print(f"{status} {o.case.id:<22} {'' if o.passed else 'failed=' + ','.join(failed)} {o.detail}".rstrip())
        if not o.passed:
            print(f"     answer: {o.answer[:160]!r}")
    passed = sum(o.passed for o in outcomes)
    rate = passed / max(len(outcomes), 1)
    print(f"\npass rate: {rate:.0%} ({passed}/{len(outcomes)}), threshold {threshold:.0%}")
    return 0 if rate >= threshold else 1


def gate(outcomes: list[Outcome], threshold: float = 0.8) -> None:
    sys.exit(report(outcomes, threshold))
