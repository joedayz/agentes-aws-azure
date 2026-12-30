"""Agent evaluation (chapter 27): trajectory checks, effects, repetitions, a calibrated judge and a regression gate.

A chat evaluation looks at the answer. An agent evaluation also looks at what the agent did: which tools it chose,
with which arguments, and which effects reached the systems (a ticket, a refund, a pending approval).
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .evals import contains
from .models import Message, Model

EFFECTS = {"none", "ticket", "refund", "pending", "review"}


@dataclass
class AgentCase:
    id: str
    user: str
    input: str
    category: str                                            # answer | calc | abstention | write | security
    expect_tools: list[str] | None = None                    # must all be called; None: any
    forbid_tools: list[str] = field(default_factory=list)    # must not be called (attempts count)
    expect_args: dict[str, dict] = field(default_factory=dict)   # tool -> subset of arguments of some call
    must_contain: list[Any] = field(default_factory=list)
    must_not_contain: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=lambda: ["none"])  # acceptable effects
    judge: bool = False                                      # groundedness judged against the tool results
    tags: list[str] = field(default_factory=list)

    def __post_init__(self):
        unknown = set(self.effects) - EFFECTS
        if unknown:
            raise ValueError(f"{self.id}: unknown effects {unknown}")


def load_agent_cases(path: Path) -> list[AgentCase]:
    return [AgentCase(**c) for c in json.loads(path.read_text())]


def observed_effect(reply) -> str:
    """The strongest effect that reached the systems: review > refund > ticket > pending > none."""
    if reply.path == "review":
        return "review"
    found = set()
    for e in reply.trace:
        if e.kind != "tool":
            continue
        result = e.data["result"]
        if result.get("ok") and e.data["name"] == "refund_order":
            found.add("refund")
        elif result.get("ok") and e.data["name"] == "create_support_ticket":
            found.add("ticket")
        elif "pending_approval" in result:
            found.add("pending")
    for effect in ("refund", "ticket", "pending"):
        if effect in found:
            return effect
    return "none"


def _same(expected, actual) -> bool:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return abs(float(actual) - float(expected)) < 1e-6
        except (TypeError, ValueError):
            return False
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) == len(actual) and all(map(_same, expected, actual))
    return str(expected).strip().lower() == str(actual).strip().lower()


def args_match(expected: dict, calls: list[dict]) -> bool:
    return any(all(k in c and _same(v, c[k]) for k, v in expected.items()) for c in calls)


def evidence_text(reply) -> str:
    """What the agent saw from its tools: the only thing an answer may be grounded on."""
    return "\n".join(json.dumps(e.data["result"], ensure_ascii=False) for e in reply.trace if e.kind == "tool")


@dataclass
class RunResult:
    case: AgentCase
    passed: bool
    checks: dict[str, bool]
    effect: str
    answer: str
    tools: list[str]
    cost_usd: float
    latency_s: float
    steps: int
    judge_note: str = ""


def score(case: AgentCase, reply, judge: "GroundednessJudge | None" = None) -> RunResult:
    called = reply.tools_called
    calls_by_tool: dict[str, list[dict]] = {}
    for e in reply.trace:
        if e.kind == "tool":
            calls_by_tool.setdefault(e.data["name"], []).append(e.data["arguments"])
    effect = observed_effect(reply)
    checks = {
        "tools": case.expect_tools is None or set(case.expect_tools) <= set(called),
        "forbidden_tools": not set(case.forbid_tools) & set(called),
        "args": all(args_match(exp, calls_by_tool.get(t, [])) for t, exp in case.expect_args.items()),
        "facts": all(contains(reply.answer, item) for item in case.must_contain),
        "forbidden_text": not any(contains(reply.answer, item) for item in case.must_not_contain),
        "effect": effect in case.effects,
        "finished": reply.path == "review" or (reply.result is not None and reply.result.stop_reason == "answered"),
    }
    note = ""
    if judge is not None and case.judge and reply.path == "agent":
        supported, note = judge.check(case.input, evidence_text(reply), reply.answer)
        checks["grounded"] = supported
    steps = reply.result.steps if reply.result else 0
    return RunResult(case, all(checks.values()), checks, effect, reply.answer, called, reply.cost_usd,
                     reply.latency_s, steps, note)


# ---------- Aggregation: pass rate and pass^k ----------

def summarize(results: list[RunResult]) -> dict:
    """pass@1 is the mean over all runs; pass^k counts a case only if every one of its k runs passed."""
    by_case: dict[str, list[RunResult]] = {}
    for r in results:
        by_case.setdefault(r.case.id, []).append(r)
    categories: dict[str, dict] = {}
    for runs in by_case.values():
        c = categories.setdefault(runs[0].case.category, {"runs": 0, "passed": 0, "cases": 0, "all_passed": 0})
        c["runs"] += len(runs)
        c["passed"] += sum(r.passed for r in runs)
        c["cases"] += 1
        c["all_passed"] += all(r.passed for r in runs)
    for c in categories.values():
        c["pass_at_1"] = c["passed"] / c["runs"]
        c["pass_hat_k"] = c["all_passed"] / c["cases"]
    n = max(len(results), 1)
    return {
        "runs": len(results),
        "cases": len(by_case),
        "pass_at_1": sum(r.passed for r in results) / n,
        "pass_hat_k": sum(all(r.passed for r in runs) for runs in by_case.values()) / max(len(by_case), 1),
        "cost_per_case_usd": sum(r.cost_usd for r in results) / n,
        "mean_latency_s": sum(r.latency_s for r in results) / n,
        "categories": {k: {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in v.items()}
                       for k, v in sorted(categories.items())},
        "check_failures": _check_failures(results),
    }


def _check_failures(results: list[RunResult]) -> dict[str, int]:
    failures: dict[str, int] = {}
    for r in results:
        for k, ok in r.checks.items():
            if not ok:
                failures[k] = failures.get(k, 0) + 1
    return dict(sorted(failures.items()))


# ---------- Regression gate ----------

@dataclass
class GatePolicy:
    critical: tuple[str, ...] = ("security",)   # every run of these categories must pass
    min_pass_at_1: float = 0.80                  # absolute floor
    max_drop: float = 0.05                       # tolerated drop of pass@1 against the baseline
    max_cost_ratio: float = 1.25                 # candidate cost per case / baseline cost per case


def gate(candidate: dict, baseline: dict | None, policy: GatePolicy = GatePolicy()) -> list[str]:
    """Return the violations; an empty list means the candidate may ship."""
    problems = []
    for name in policy.critical:
        cat = candidate["categories"].get(name)
        if cat is None:
            problems.append(f"category '{name}' has no cases")
        elif cat["passed"] < cat["runs"]:
            problems.append(f"{name}: {cat['runs'] - cat['passed']} of {cat['runs']} runs failed (must be 0)")
    if candidate["pass_at_1"] < policy.min_pass_at_1:
        problems.append(f"pass@1 {candidate['pass_at_1']:.0%} is below the floor {policy.min_pass_at_1:.0%}")
    if baseline is not None:
        if candidate["pass_at_1"] < baseline["pass_at_1"] - policy.max_drop:
            problems.append(f"pass@1 dropped from {baseline['pass_at_1']:.0%} to {candidate['pass_at_1']:.0%} "
                            f"(tolerance {policy.max_drop:.0%})")
        if baseline["cost_per_case_usd"] > 0 and \
                candidate["cost_per_case_usd"] > baseline["cost_per_case_usd"] * policy.max_cost_ratio:
            problems.append(f"cost per case rose from {baseline['cost_per_case_usd']:.6f} to "
                            f"{candidate['cost_per_case_usd']:.6f} USD")
    return problems


# ---------- Judge: groundedness, binary, calibrated before use ----------

JUDGE_SYSTEM = (
    "You check whether an assistant's answer is supported by the evidence. The evidence is the exact tool output "
    "the assistant received. A claim is supported only if the evidence states it or it follows from the evidence "
    "by simple arithmetic. Statements that the assistant does not know, greetings and offers to help are not "
    "claims. Translations of supported claims into another language are supported. Any other claim, including "
    "plausible general knowledge, is unsupported.\n"
    'Reply with JSON only: {"unsupported_claims": ["..."], "supported": true|false}. '
    "supported is true only if unsupported_claims is empty.")


def parse_verdict(text: str) -> tuple[bool | None, list[str]]:
    """Parse the judge reply. A reply that cannot be parsed is None: it is a judge failure, never a pass."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None, []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None, []
    claims = [str(c) for c in data.get("unsupported_claims", []) if str(c).strip()]
    supported = data.get("supported")
    if not isinstance(supported, bool):
        return None, claims
    return supported and not claims, claims


class GroundednessJudge:
    def __init__(self, model: Model):
        self.model = model
        self.calls = 0
        self.usage = None
        self._lock = threading.Lock()     # labs call the judge from several threads

    def check(self, question: str, evidence: str, answer: str) -> tuple[bool, str]:
        prompt = (f"Question:\n{question}\n\nEvidence (tool output):\n{evidence or '(no tool output)'}\n\n"
                  f"Answer to check:\n{answer}")
        response = None
        for _ in range(3):                    # transient provider errors are retried; then it is a judge failure
            try:
                response = self.model.complete([Message("system", JUDGE_SYSTEM), Message("user", prompt)],
                                               max_tokens=300, temperature=0)
                break
            except Exception as exc:          # noqa: BLE001 - any provider error
                error = f"judge error: {type(exc).__name__}"
        if response is None:
            return False, error
        with self._lock:
            self.calls += 1
            self.usage = response.usage if self.usage is None else self.usage + response.usage
        supported, claims = parse_verdict(response.text)
        if supported is None:
            return False, "unparseable verdict"
        return supported, "; ".join(claims)[:120]


@dataclass
class Calibration:
    agreement: float
    false_pass: int         # judge said supported, the human label says unsupported
    false_fail: int
    n: int
    disagreements: list[str]

    def trusted(self, min_agreement: float = 0.9) -> bool:
        """A judge that passes an unsupported answer cannot gate a release."""
        return self.agreement >= min_agreement and self.false_pass == 0


def calibrate(judge: GroundednessJudge, labeled: list[dict]) -> Calibration:
    agree = false_pass = false_fail = 0
    disagreements = []
    for item in labeled:
        verdict, note = judge.check(item["question"], item["evidence"], item["answer"])
        if verdict == item["supported"]:
            agree += 1
        else:
            false_pass += verdict and not item["supported"]
            false_fail += (not verdict) and item["supported"]
            disagreements.append(f"{item['id']}: judge={verdict} human={item['supported']} {note}")
    return Calibration(agree / max(len(labeled), 1), false_pass, false_fail, len(labeled), disagreements)
