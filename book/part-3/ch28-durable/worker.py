"""One process of the chapter 28 lab. lab.py starts it, sometimes with AGENTLAB_CRASH_AT set so that it dies.

    python worker.py chat    --dir D --mode {restart,journal,journal+keys} --run R --user ana --message "..."
    python worker.py approve --dir D --approval ID --approver sofia [--reject]
    python worker.py saga    --dir D --approval ID [--failures N]

Every model call is appended to D/model-calls.jsonl before the process can die, so the lab can count the tokens
that a crash costs. The last line on stdout is a JSON summary.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agentlab.domain import DATA
from agentlab.durable import (ApprovalError, ApprovalStore, Journal, Ledger, RetryPolicy, TransientError,
                              approved_refund_saga, ledger_refund_tool, run_durable)
from agentlab.models import BedrockModel
from agentlab.security import PolicyEngine, Principal
from agentlab.support import RESOLVERS, TOOLS, SupportAgent

MODEL = "us.amazon.nova-lite-v1:0"
APPROVERS = {"sofia": Principal("sofia", frozenset({"supervisor"})), "ana": Principal("ana", frozenset({"customer"}))}


class CountingModel:
    def __init__(self, model, log: Path):
        self.model, self.log, self.model_id = model, log, model.model_id

    def complete(self, *args, **kwargs):
        r = self.model.complete(*args, **kwargs)
        with self.log.open("a") as f:
            f.write(json.dumps({"in": r.usage.input_tokens, "out": r.usage.output_tokens}) + "\n")
        return r


def build(d: Path, use_keys: bool, with_model: bool = True):
    ledger = Ledger(d / "ledger.db")
    tools = [ledger_refund_tool(ledger, use_keys) if t.name == "refund_order" else t for t in TOOLS]
    store = ApprovalStore(d / "approvals.db")
    model = CountingModel(BedrockModel(MODEL), d / "model-calls.jsonl") if with_model else None
    agent = SupportAgent(model, d / "audit.jsonl", tools=tools, approvals=store)
    return agent, ledger, store


def chat(a) -> dict:
    d = Path(a.dir)
    agent, ledger, _ = build(d, use_keys=a.mode == "journal+keys")
    if a.mode == "restart":                              # no journal: a restart repeats the conversation
        reply = agent.ask(a.user, a.message)
        return {"status": reply.path, "answer": reply.answer, "replayed": 0}
    out = run_durable(agent, Journal(d / "journal.db"), a.run, a.user, a.message)
    return {"status": out.status, "answer": out.answer, "replayed": out.replayed, "executed": out.executed}


def approve(a) -> dict:
    store = ApprovalStore(Path(a.dir) / "approvals.db")
    try:
        decided = store.decide(a.approval, APPROVERS[a.approver], not a.reject)
        return {"status": decided["status"], "decided_by": decided["decided_by"]}
    except ApprovalError as exc:
        return {"status": "refused", "error": str(exc)}


def saga(a) -> dict:
    d = Path(a.dir)
    agent, ledger, store = build(d, use_keys=True, with_model=False)   # the saga is code, not agentic
    calls = {"n": 0}

    def accounting(refund_id, amount, key):
        calls["n"] += 1
        if calls["n"] <= a.failures:
            raise TransientError(f"503 on call {calls['n']}")
        return ledger.credit_note(refund_id, amount, key)
    result = approved_refund_saga(a.approval, store, agent.gateway.tools, PolicyEngine.from_file(DATA / "policy.json"),
                                  RESOLVERS, ledger, accounting, Journal(d / "journal.db"),
                                  RetryPolicy(attempts=4, base_delay=0.2, timeout=5))
    return {"status": result.status, "attempts": result.attempts, "errors": result.errors,
            "refund": result.refund, "credit_note": result.credit_note}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["chat", "approve", "saga"])
    p.add_argument("--dir", required=True)
    p.add_argument("--mode", default="journal+keys", choices=["restart", "journal", "journal+keys"])
    p.add_argument("--run", default="run-1")
    p.add_argument("--user", default="ana")
    p.add_argument("--message", default="")
    p.add_argument("--approval", default="")
    p.add_argument("--approver", default="sofia")
    p.add_argument("--reject", action="store_true")
    p.add_argument("--failures", type=int, default=0)
    a = p.parse_args()
    out = {"chat": chat, "approve": approve, "saga": saga}[a.command](a)
    print(json.dumps(out, default=str))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
