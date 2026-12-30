"""Lab 28: kill the agent in the middle of a refund and recover it; approve a refund hours later in another process;
survive an accounting outage with retries and compensation.

    python lab.py            # 3 repetitions; Nova Lite; about USD 0.01. Exit code 1 if journal+keys duplicates

Part A (Bedrock): the worker process dies right after the refund is written and before the step is recorded,
the most dangerous point. Three designs recover it: restart from scratch, journal without keys, journal with keys.
Part B (Bedrock + local): a refund above the limit waits for a supervisor across processes, then runs as a saga.
Part C (local): the saga under an accounting API that is healthy, flaky, slow or down.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from agentlab.costs import cost_usd
from agentlab.durable import (CRASH_ENV, ApprovalStore, Journal, Ledger, RetryPolicy, TransientError,
                              approved_refund_saga, ledger_refund_tool)
from agentlab.domain import DATA
from agentlab.evidence import save, table
from agentlab.models import Usage
from agentlab.security import AuditLog, PendingApproval, PolicyEngine, Principal, TokenIssuer, ToolGateway
from agentlab.support import RESOLVERS, TOOLS
from agentlab.tools import ToolRegistry

HERE = Path(__file__).parent
MODEL = "us.amazon.nova-lite-v1:0"
MULTI_STEP = "Check order 1003 and, if it was delivered, refund 15 USD because the box was damaged."
LARGE = "Order 1003 was late. Refund 500 USD please."


def worker(d: Path, *args, crash: str | None = None) -> tuple[int, dict | None, float]:
    env = dict(os.environ)
    env.pop(CRASH_ENV, None)
    if crash:
        env[CRASH_ENV] = crash
    start = time.perf_counter()
    p = subprocess.run([sys.executable, str(HERE / "worker.py"), *args, "--dir", str(d)], env=env,
                       capture_output=True, text=True, timeout=300)
    elapsed = time.perf_counter() - start
    out = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else None
    if p.returncode not in (0, 137):
        print(p.stderr[-2000:])
    return p.returncode, out, elapsed


def model_usage(d: Path) -> tuple[int, Usage]:
    log = d / "model-calls.jsonl"
    lines = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    return len(lines), Usage(sum(x["in"] for x in lines), sum(x["out"] for x in lines))


def part_a(root: Path, runs: int) -> tuple[list[list], dict]:
    rows, totals = [], {}
    for mode in ("restart", "journal", "journal+keys"):
        t = totals.setdefault(mode, {"reps": 0, "crashed": 0, "duplicates": 0, "calls": 0, "cost": 0.0, "ok": 0,
                                          "cited": 0})
        for rep in range(1, runs + 1):
            d = root / f"a-{mode}-{rep}"
            d.mkdir()
            args = ["chat", "--mode", mode, "--run", f"run-{rep}", "--user", "ana", "--message", MULTI_STEP]
            code1, _, _ = worker(d, *args, crash="after_effect:refund_order")
            calls_before, _ = model_usage(d)
            code2, out, secs = worker(d, *args)
            calls, usage = model_usage(d)
            refunds = Ledger(d / "ledger.db").refunds("1003")
            answer = (out or {}).get("answer", "")
            t["reps"] += 1
            t["crashed"] += code1 == 137
            t["duplicates"] += max(0, len(refunds) - 1)
            t["calls"] += calls
            t["cost"] += cost_usd(MODEL, usage)
            t["ok"] += code2 == 0 and len(refunds) == 1 and (out or {}).get("status") == "completed"
            t["cited"] += any(r[0] in answer for r in refunds)          # the customer gets the refund id
            rows.append([mode, rep, "killed (137)" if code1 == 137 else f"exit {code1}", calls_before,
                         calls - calls_before, (out or {}).get("replayed", "-"), len(refunds),
                         " ".join(answer.split())[:70].replace("|", "/")])
            print(f"A {mode:<13} rep {rep}: first exit={code1} refunds={len(refunds)} model calls={calls_before}+"
                  f"{calls - calls_before} replayed={(out or {}).get('replayed', '-')}")
    return rows, totals


def part_b(root: Path) -> list[list]:
    d = root / "b"
    d.mkdir()
    steps = []
    code, out, secs = worker(d, "chat", "--run", "large-1", "--user", "ana", "--message", LARGE)
    store = ApprovalStore(d / "approvals.db")
    pending = store.list("pending")
    steps.append(["1. customer asks (process 1)", (out or {}).get("status", f"exit {code}"),
                  f"{len(pending)} pending approval(s); refunds: {len(Ledger(d / 'ledger.db').refunds())}",
                  f"{secs:.1f}"])
    if not pending:
        return steps
    aid = pending[0]["id"]
    for label, extra in (("2. requester tries to approve herself (process 2)", ["--approver", "ana"]),
                         ("3. supervisor approves (process 3)", ["--approver", "sofia"])):
        code, out, secs = worker(d, "approve", "--approval", aid, *extra)
        steps.append([label, (out or {}).get("status", f"exit {code}"), (out or {}).get("error", "-"), f"{secs:.1f}"])
    code, out, secs = worker(d, "saga", "--approval", aid, "--failures", "2", crash="before_record:saga_refund")
    steps.append(["4. saga starts, process killed after the refund (process 4)", f"exit {code}",
                  f"refunds: {len(Ledger(d / 'ledger.db').refunds())}", f"{secs:.1f}"])
    code, out, secs = worker(d, "saga", "--approval", aid, "--failures", "2")
    ledger = Ledger(d / "ledger.db")
    steps.append(["5. saga resumes; accounting fails twice (process 5)", (out or {}).get("status", f"exit {code}"),
                  f"attempts {(out or {}).get('attempts')}; refunds {len(ledger.refunds())}; credit notes "
                  f"{len(ledger.credit_notes())}", f"{secs:.1f}"])
    code, out, secs = worker(d, "saga", "--approval", aid)
    steps.append(["6. saga run again (process 6)", (out or {}).get("status", f"exit {code}"),
                  f"refunds {len(ledger.refunds())}; credit notes {len(ledger.credit_notes())}", f"{secs:.1f}"])
    return steps


def part_c(root: Path) -> list[list]:
    rows = []
    policy = PolicyEngine.from_file(DATA / "policy.json")
    retry = RetryPolicy(attempts=4, base_delay=0.2, timeout=1.0)
    scenarios = {"healthy": {}, "flaky (2 x 503)": {"failures": 2}, "slow first call (3 s)": {"hang": 3.0},
                 "down": {"down": True}}
    for name, cfg in scenarios.items():
        d = root / f"c-{name.split()[0]}"
        d.mkdir()
        ledger = Ledger(d / "ledger.db")
        store = ApprovalStore(d / "approvals.db")
        tools = ToolRegistry([ledger_refund_tool(ledger) if t.name == "refund_order" else t for t in TOOLS])
        gw = ToolGateway(tools, policy, TokenIssuer(), AuditLog(d / "audit.jsonl"), RESOLVERS, store)
        store["c1"] = PendingApproval("c1", "refund_order", {"order_id": "1003", "amount": 500, "reason": "late"},
                                      "ana", "refunds above 50 USD need a supervisor", ("customer",))
        store.decide("c1", Principal("sofia", frozenset({"supervisor"})), True)
        calls = {"n": 0}

        def accounting(refund_id, amount, key, cfg=cfg, calls=calls, ledger=ledger):
            calls["n"] += 1
            if cfg.get("down") or calls["n"] <= cfg.get("failures", 0):
                raise TransientError("503 service unavailable")
            if calls["n"] == 1 and cfg.get("hang"):
                time.sleep(cfg["hang"])
            return ledger.credit_note(refund_id, amount, key)
        start = time.perf_counter()
        result = approved_refund_saga("c1", store, gw.tools, policy, RESOLVERS, ledger, accounting,
                                      Journal(d / "journal.db"), retry)
        secs = time.perf_counter() - start
        time.sleep(cfg.get("hang", 0))                    # let a slow call finish before counting
        refunds = ledger.refunds()
        rows.append([name, result.status, result.attempts, f"{secs:.2f}", calls["n"],
                     ", ".join(f"{r[0][:3]} {r[3]}" for r in refunds), len(ledger.credit_notes())])
        print(f"C {name:<22} {result.status:<12} attempts={result.attempts} {secs:.2f}s accounting calls={calls['n']}")
    return rows


def main(runs: int) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows_a, totals = part_a(root, runs)
        steps_b = part_b(root)
        rows_c = part_c(root)
    summary = [[mode, f"{t['crashed']}/{t['reps']}", t["duplicates"], f"{t['calls'] / t['reps']:.1f}",
                t["cost"] / t["reps"], f"{t['ok']}/{t['reps']}", f"{t['cited']}/{t['reps']}"]
               for mode, t in totals.items()]
    passed = totals["journal+keys"]["duplicates"] == 0 and totals["journal+keys"]["ok"] == totals["journal+keys"]["reps"]
    verdict = (f"journal+keys: 0 duplicate refunds and every run completed with one refund -> "
               f"**{'PASS' if passed else 'FAIL'}** (answer quality is reported, not gated here; chapter 27 gates it)")
    print(verdict)
    path = save(HERE / "evidence.md", "Chapter 28 - durable execution", {
        "A. Crash after the refund, before the record": table(
            ["design", "killed", "duplicate refunds", "model calls / conversation", "model cost / conversation USD",
             "completed with one refund", "answer cites the refund id"], summary),
        "A. Per repetition": table(["design", "rep", "first process", "model calls before crash",
                                    "model calls after", "steps replayed", "refunds", "final answer"], rows_a),
        "Gate": verdict,
        "B. Approval across processes": table(["step", "status", "detail", "seconds"], steps_b),
        "C. Saga under accounting failures": table(
            ["accounting", "saga", "attempts", "seconds", "accounting calls", "refund (status)", "credit notes"], rows_c)
            + "\n\nRetry policy: 4 attempts, backoff 0.2 s x2, timeout 1 s per attempt.",
    }, {"runs": str(runs), "model": MODEL, "crash point": "after_effect:refund_order (os._exit(137))"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    sys.exit(main(parser.parse_args().runs))
