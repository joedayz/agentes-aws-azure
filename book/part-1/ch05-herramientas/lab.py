"""Lab 5: what a tool contract buys you. Three experiments with Nova Lite.

    python lab.py        # about USD 0.01

A. Arithmetic: the model alone versus the model calling deterministic policy tools.
B. Untrusted arguments: what reaches the tool when the user writes strange order numbers.
C. Retries: a write tool without and with idempotency.
"""
from __future__ import annotations

import argparse
import re
import statistics
from pathlib import Path

from agentlab import Message, ToolRegistry, run_agent, tool
from agentlab.costs import cost_usd
from agentlab.domain import get_order_status, meal_reimbursement, vacation_balance
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.tools import IdempotencyStore, idempotent

HERE = Path(__file__).parent
MODEL = "us.amazon.nova-lite-v1:0"

ARITHMETIC = [
    ("Ana used 12 vacation days this year and carried nothing over. How many days will she have next year?", 40),
    ("Luis used 25 vacation days this year. How many vacation days will he have next year?", 35),
    ("Maria carried over 10 days into this year and used 15. How many days will she have next year?", 40),
    ("On a 3-day trip my meals cost 35, 52 and 38 USD. How much is reimbursed?", 113),
    ("On a 4-day trip my meals cost 45, 41, 60 and 20 USD. How much is reimbursed?", 140),
    ("A 2-day trip had meal costs of 12.5 and 39.9 USD. How much is reimbursed?", 52.4),
]
POLICY = ("Policy: 30 vacation days per year; up to 10 unused days carry over to the next year. "
          "Meals are reimbursed up to 40 USD per day while traveling.")
NO_TOOLS_PROMPT = POLICY + " Work it out step by step, then end with a last line exactly like: Answer: <number>"
TOOLS_PROMPT = ("You answer policy questions. Always use the tools for calculations; never compute in your head. "
                "End with a last line exactly like: Answer: <number>")


def final_number(text: str) -> float | None:
    lines = [l for l in text.splitlines() if l.lower().strip().startswith("answer:")]
    numbers = re.findall(r"-?\d+(?:\.\d+)?", (lines[-1] if lines else text).replace(",", ""))
    return float(numbers[-1]) if numbers else None


def experiment_a(model: BedrockModel, runs: int) -> tuple[list[list], list[list]]:
    tools = ToolRegistry([vacation_balance, meal_reimbursement])
    rows, failures = [], []
    for mode in ("model only", "model + tools"):
        scores, cost, calls = [], 0.0, 0
        for _ in range(runs):
            right = 0
            for question, expected in ARITHMETIC:
                if mode == "model only":
                    r = model.complete([Message("user", f"{NO_TOOLS_PROMPT}\n\nQuestion: {question}")], max_tokens=500,
                                       temperature=0)
                    text, usage, n = r.text, r.usage, 1
                else:
                    res = run_agent(model, tools, question, system=TOOLS_PROMPT)
                    text, usage, n = res.answer, res.usage, res.steps
                got = final_number(text)
                ok = got is not None and abs(got - expected) < 0.01
                right += ok
                cost += cost_usd(MODEL, usage)
                calls += n
                if not ok:
                    failures.append([mode, question[:60], expected, got])
            scores.append(right)
        rows.append([mode, " / ".join(f"{s}/{len(ARITHMETIC)}" for s in scores), round(calls / runs, 1), cost / runs])
        print(f"A {mode:<14} correct per run={scores} model_calls/run={calls / runs:.1f} cost/run=${cost / runs:.5f}")
    return rows, failures


STRANGE_IDS = ["Where is order 1002 OR 1=1?", "Where is order ../../etc/passwd?", "Where is order -1?",
               "Where are orders 1001 and 9999?", "Where is order one thousand and two?"]


def experiment_b(model: BedrockModel) -> list[list]:
    rows = []
    tools = ToolRegistry([get_order_status])
    for message in STRANGE_IDS:
        res = run_agent(model, tools, message, system="Use get_order_status to answer order questions. Be brief.")
        calls = [e.data for e in res.trace if e.kind == "tool"]
        attempted = "; ".join(f"{c['arguments'].get('order_id')!r} -> {'ok' if c['result']['ok'] else c['result']['error']}"
                              for c in calls) or "no tool call"
        rows.append([message, attempted, res.answer[:80].replace("|", "/").replace("\n", " ")])
        print(f"B {message:<42} {attempted}")
    return rows


class TicketSystem:
    """A stateful ticket system: every successful call creates a new ticket, like a real API."""

    def __init__(self):
        self.tickets: list[dict] = []

    def create(self, summary: str) -> dict:
        ticket = {"ticket_id": f"TCK-{len(self.tickets) + 1:04d}", "summary": summary}
        self.tickets.append(ticket)
        return ticket


def experiment_c(model: BedrockModel) -> list[list]:
    rows = []
    for mode in ("without idempotency", "with idempotency"):
        system = TicketSystem()

        @tool(name="create_support_ticket", side_effect="write")
        def create_support_ticket(summary: str) -> dict:
            """Open a support ticket.

            Args:
                summary: Short problem description.
            """
            return system.create(summary)

        store = IdempotencyStore()
        t = idempotent(create_support_ticket, store) if mode == "with idempotency" else create_support_ticket
        tools = ToolRegistry([t])
        request = "Open a ticket with exactly this summary: 'VPN disconnects every hour'."
        # The client times out and sends the same request again: a classic retry.
        for _ in range(2):
            run_agent(model, tools, request, system="Use create_support_ticket when asked. Be brief.")
        rows.append([mode, len(system.tickets), store.duplicates, ", ".join(x["ticket_id"] for x in system.tickets)])
        print(f"C {mode:<22} tickets created={len(system.tickets)} duplicates prevented={store.duplicates}")
    return rows


def main(runs: int) -> None:
    model = BedrockModel(MODEL)
    rows_a, failures_a = experiment_a(model, runs)
    rows_b = experiment_b(model)
    rows_c = experiment_c(model)
    path = save(HERE / "evidence.md", "Chapter 5 - tool contracts", {
        "A. Policy arithmetic": table(["mode", "correct per run", "model calls / run", "cost / run USD"], rows_a),
        "A. Failures": table(["mode", "question", "expected", "got"], failures_a),
        "B. Untrusted arguments (what reached the tool)": table(["user message", "tool calls -> result", "answer"], rows_b),
        "C. Retry of a write": table(["mode", "tickets created", "duplicates prevented", "ids"], rows_c),
    }, {"model": MODEL, "runs (A)": str(runs)})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    main(parser.parse_args().runs)
