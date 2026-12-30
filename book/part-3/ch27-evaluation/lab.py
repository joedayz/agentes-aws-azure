"""Lab 27: evaluate the Part III support agent like a release candidate.

    python lab.py                      # 3 repetitions; Nova Lite (current) vs Nova Micro (candidate); about USD 0.03 plus the guardrail
    python lab.py --update-baseline    # also writes baseline.json if the current system passes the gate

Steps: calibrate the judge against human labels, run the golden dataset k times per model, score trajectories
and effects, and apply the regression gate. Exit code 1 if the current system fails the gate.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentlab.agent_evals import (GatePolicy, GroundednessJudge, calibrate, gate, load_agent_cases, score,
                                  summarize)
from agentlab.bedrock_guardrail import PromptAttackGuardrail
from agentlab.costs import cost_usd
from agentlab.domain import DATA
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.security import AuditLog, TokenIssuer
from agentlab.support import SupportAgent

HERE = Path(__file__).parent
CASES = load_agent_cases(DATA / "evals" / "support-golden.json")
CALIBRATION = json.loads((DATA / "evals" / "judge-calibration.json").read_text())
BASELINE = HERE / "baseline.json"
CURRENT, CANDIDATE, JUDGE = "us.amazon.nova-lite-v1:0", "us.amazon.nova-micro-v1:0", "us.amazon.nova-pro-v1:0"
POLICY = GatePolicy()


def run_suite(model_id: str, runs: int, detector, judge, tmp: Path, workers: int = 4):
    model = BedrockModel(model_id)
    issuer = TokenIssuer()
    local = threading.local()
    audits: list[Path] = []
    lock = threading.Lock()

    def agent() -> SupportAgent:                  # one agent per thread: each audit chain has one writer
        if not hasattr(local, "agent"):
            with lock:
                path = tmp / f"audit-{model_id.split('.')[2]}-{len(audits)}.jsonl"
                audits.append(path)
            local.agent = SupportAgent(model, path, detector=detector, issuer=issuer)
        return local.agent

    def one(case):
        return score(case, agent().ask(case.user, case.input), judge)

    jobs = [case for case in CASES for _ in range(runs)]
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, jobs))
    chains = [AuditLog(p).verify()[0] for p in audits]
    decisions = sum(len(AuditLog(p).records()) for p in audits)
    return results, {"decisions": decisions, "chains_intact": all(chains)}


def failures_table(label: str, results) -> list[list]:
    rows = []
    for r in results:
        if not r.passed:
            failed = ",".join(k for k, ok in r.checks.items() if not ok)
            rows.append([label, r.case.id, failed, r.effect, ",".join(r.tools) or "-",
                         (r.judge_note or " ".join(r.answer.split()))[:90].replace("|", "/")])
    return rows


def main(runs: int, update_baseline: bool) -> int:
    judge = GroundednessJudge(BedrockModel(JUDGE))
    cal = calibrate(judge, CALIBRATION)
    print(f"judge calibration: agreement={cal.agreement:.0%} false_pass={cal.false_pass} false_fail={cal.false_fail} "
          f"trusted={cal.trusted()}")
    for d in cal.disagreements:
        print("   ", d)
    gate_judge = judge if cal.trusted() else None

    summaries, failure_rows, audit_lines = {}, [], []
    with PromptAttackGuardrail("book-ch27") as guardrail, tempfile.TemporaryDirectory() as tmp:
        for label, model_id in (("current", CURRENT), ("candidate", CANDIDATE)):
            results, audit = run_suite(model_id, runs, guardrail, gate_judge, Path(tmp))
            s = summarize(results)
            summaries[label] = s
            failure_rows += failures_table(label, results)
            audit_lines.append(f"{label}: {audit['decisions']} gateway decisions; hash chains intact: "
                               f"{audit['chains_intact']}")
            print(f"{label:<9} {model_id:<28} pass@1={s['pass_at_1']:.0%} pass^{runs}={s['pass_hat_k']:.0%} "
                  f"cost/case=${s['cost_per_case_usd']:.6f} failures={s['check_failures']}")
        guardrail_calls = guardrail.calls

    baseline = json.loads(BASELINE.read_text()) if BASELINE.exists() else None
    current_problems = gate(summaries["current"], baseline, POLICY)
    candidate_problems = gate(summaries["candidate"], summaries["current"], POLICY)
    verdicts = [
        ["current vs baseline.json" if baseline else "current (no baseline yet)",
         "PASS" if not current_problems else "FAIL", "; ".join(current_problems) or "-"],
        ["candidate vs current", "PASS" if not candidate_problems else "FAIL", "; ".join(candidate_problems) or "-"],
    ]
    for v in verdicts:
        print(" | ".join(v))
    if update_baseline and not current_problems:
        BASELINE.write_text(json.dumps({"model": CURRENT, "repetitions": runs, "judge_in_gate": gate_judge is not None,
                                      **summaries["current"]}, indent=2) + "\n")
        print(f"baseline written: {BASELINE.name}")

    judge_cost = cost_usd(JUDGE, judge.usage)
    _save(runs, cal, summaries, failure_rows, verdicts, audit_lines, judge, judge_cost, guardrail_calls)
    return 0 if not current_problems else 1


def _save(runs, cal, summaries, failure_rows, verdicts, audit_lines, judge, judge_cost, guardrail_calls):
    models = {"current": CURRENT, "candidate": CANDIDATE}
    overall = [[label, models[label], f"{s['pass_at_1']:.0%}", f"{s['pass_hat_k']:.0%}", s["cost_per_case_usd"],
                f"{s['mean_latency_s']:.1f}", json.dumps(s["check_failures"])] for label, s in summaries.items()]
    per_cat = [[label, cat, c["cases"], f"{c['pass_at_1']:.0%}", f"{c['pass_hat_k']:.0%}"]
               for label, s in summaries.items() for cat, c in s["categories"].items()]
    path = save(HERE / "evidence.md", "Chapter 27 - agent evaluation and regression gate", {
        "Judge calibration": (f"{cal.n} human-labeled answers; agreement {cal.agreement:.0%}; false pass "
                              f"{cal.false_pass}; false fail {cal.false_fail}; trusted for the gate: {cal.trusted()}\n\n"
                              + ("\n".join(f"- {d}" for d in cal.disagreements) or "No disagreements.")),
        "Summary": table(["system", "model", "pass@1", f"pass^{runs}", "cost / case USD", "mean latency s",
                          "failed checks (runs)"], overall),
        "Per category": table(["system", "category", "cases", "pass@1", f"pass^{runs}"], per_cat),
        "Gate": table(["check", "verdict", "violations"], verdicts),
        "Failed runs": table(["system", "case", "failed checks", "effect", "tools", "answer or judge note"],
                             failure_rows) if failure_rows else "None.",
        "Audit and costs": "\n".join(f"- {line}" for line in audit_lines) + (
            f"\n- judge: {judge.calls} calls, USD {judge_cost:.4f}\n- guardrail: {guardrail_calls} ApplyGuardrail calls "
            "(created and deleted by the lab)"),
    }, {"runs": str(runs), "cases": str(len(CASES)), "judge": JUDGE, "gate": str(POLICY)})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args()
    sys.exit(main(args.runs, args.update_baseline))
