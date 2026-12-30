"""Lab 25: measure what one turn of the reference architecture consumes, and turn it into a monthly cost.

    python ../../tools/fetch_infra_prices.py     # refresh prices (AWS Price List API, Azure Retail Prices API)
    python lab.py                                # 3 passes over the 24 golden cases; Nova Lite; about USD 0.01

Pass 1 (telemetry): tokens, model and tool calls, duration and serialized span bytes per turn.
Pass 2 (durable): journal steps, run records and audit records per turn, with their sizes.
Pass 3 (telemetry with content capture): how much the Opt-In content attributes add.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import sys
import tempfile
from pathlib import Path

from agentlab.agent_evals import load_agent_cases
from agentlab.costmodel import ASSUMPTIONS, TurnProfile, load_prices, monthly, per_turn, profile_dict
from agentlab.domain import DATA
from agentlab.durable import Journal, run_durable
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.support import SupportAgent
from agentlab.telemetry import Telemetry, traced_ask

HERE = Path(__file__).parent
MODEL = "us.amazon.nova-lite-v1:0"
CASES = load_agent_cases(DATA / "evals" / "support-golden.json")
VOLUMES = [10_000, 100_000, 1_000_000]
PROBES_PER_MONTH = 12 * 4 * 24 * 30          # 12 synthetic probes every 15 minutes (chapter 30)
EVAL_TURNS_PER_MONTH = 24 * 3 * 30           # nightly release evaluation, 24 cases x 3 repetitions (chapter 27)


def telemetry_pass(tmp: Path, capture: bool) -> dict:
    tel = Telemetry("joedayz-support", "1.0.0", capture_content=capture)
    agent = SupportAgent(BedrockModel(MODEL), tmp / f"audit-t{int(capture)}.jsonl")
    for i, c in enumerate(CASES):
        traced_ask(agent, tel, c.user, c.input, f"t{int(capture)}-{i}")
    spans = tel.finished()
    by_conv: dict[str, dict] = {}
    for s in spans:
        conv = s.attributes.get("gen_ai.conversation.id")
        d = by_conv.setdefault(conv, {"bytes": 0, "in": 0, "out": 0, "model": 0, "tools": 0, "dur": 0.0})
        d["bytes"] += len(s.to_json(indent=None))
        op = s.attributes.get("gen_ai.operation.name")
        if op == "chat":
            d["model"] += 1
            d["in"] += s.attributes.get("gen_ai.usage.input_tokens", 0)
            d["out"] += s.attributes.get("gen_ai.usage.output_tokens", 0)
        elif op == "execute_tool":
            d["tools"] += 1
        elif op == "invoke_agent":
            d["dur"] = (s.end_time - s.start_time) / 1e9
    rows = list(by_conv.values())
    mean = lambda k: statistics.mean(r[k] for r in rows)        # noqa: E731
    return {"turns": len(rows), "bytes": mean("bytes"), "in": mean("in"), "out": mean("out"),
            "model": mean("model"), "tools": mean("tools"), "dur": mean("dur"),
            "dur_p95": sorted(r["dur"] for r in rows)[int(0.95 * len(rows)) - 1]}


def durable_pass(tmp: Path) -> dict:
    agent = SupportAgent(BedrockModel(MODEL), tmp / "audit-d.jsonl")
    journal = Journal(tmp / "journal.db")
    for i, c in enumerate(CASES):
        run_durable(agent, journal, f"d-{i}", c.user, c.input)
    db = sqlite3.connect(tmp / "journal.db")
    steps = db.execute("SELECT length(payload) + length(fingerprint) + 40 FROM steps").fetchall()
    audit = (tmp / "audit-d.jsonl").read_text().splitlines()
    n = len(CASES)
    step_sizes = [s[0] for s in steps]
    audit_sizes = [len(x) for x in audit]
    run_writes = 3 * n                        # insert, attempt update, finish update
    writes = len(step_sizes) + len(audit_sizes) + run_writes
    mean_kb = (sum(step_sizes) + sum(audit_sizes) + run_writes * 200) / writes / 1024
    return {"steps": len(step_sizes) / n, "audit": len(audit_sizes) / n, "writes": writes / n, "kb": mean_kb,
            "reads": (len(step_sizes) + n) / n, "max_step_kb": max(step_sizes) / 1024}


def main() -> int:
    prices = load_prices()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        t = telemetry_pass(tmp, capture=False)
        d = durable_pass(tmp)
        t_content = telemetry_pass(tmp, capture=True)
    profile = TurnProfile(turns=t["turns"], input_tokens=t["in"], output_tokens=t["out"], model_calls=t["model"],
                          tool_calls=t["tools"], state_writes=d["writes"], state_write_kb=d["kb"],
                          state_reads=d["reads"], telemetry_bytes=t["bytes"], duration_s=t["dur"])
    with_content = TurnProfile(**{**profile_dict(profile), "telemetry_bytes": t_content["bytes"]})
    print("profile", profile_dict(profile))
    fixed = PROBES_PER_MONTH + EVAL_TURNS_PER_MONTH

    unit_rows = []
    for cloud, model_id in (("aws", MODEL), ("azure", "gpt-5-mini")):
        u = per_turn(profile, cloud, model_id, prices)
        total = sum(u.values())
        unit_rows.append([cloud, *(f"{u[k]:.8f}" for k in ("model", "compute", "state", "telemetry", "api")),
                          f"{total:.8f}", f"{u['model'] / total:.0%}"])
    month_rows = []
    for volume in VOLUMES:
        for cloud, model_id in (("aws", MODEL), ("azure", "gpt-5-mini")):
            m = monthly(profile, cloud, model_id, volume, fixed, prices=prices)
            c = m["components"]
            month_rows.append([f"{volume:,}", cloud, *(f"{c[k]:.2f}" for k in ("model", "compute", "state", "telemetry", "api")),
                               f"{m['total']:.2f}", f"{m['model_share']:.0%}"])
    sens = []
    for label, kw, prof in [
        ("baseline", {}, profile),
        ("message content in telemetry (Opt-In on)", {}, with_content),
        ("function memory 2 GB instead of 0.5 GB", {"assumptions": {"function_memory_gb": 2.0}}, profile),
        ("gpt-5-mini uses 2x the measured tokens (reasoning)", {"assumptions": {"azure_tokens_factor": 2.0}}, profile),
        ("Cosmos DB writes at 12 RU per KB", {"assumptions": {"cosmos_write_ru_per_kb": 12.0}}, profile),
    ]:
        row = [label]
        for cloud, model_id in (("aws", MODEL), ("azure", "gpt-5-mini")):
            row.append(f"{monthly(prof, cloud, model_id, 100_000, fixed, prices=prices, **kw)['total']:.2f}")
        sens.append(row)
    for r in month_rows:
        print("month", r)
    for r in sens:
        print("sens", r)

    measured = [
        ["turns measured", t["turns"]], ["input tokens / turn", f"{t['in']:.0f}"], ["output tokens / turn", f"{t['out']:.0f}"],
        ["model calls / turn", f"{t['model']:.2f}"], ["tool calls / turn", f"{t['tools']:.2f}"],
        ["duration / turn (mean, p95) s", f"{t['dur']:.2f}, {t['dur_p95']:.2f}"],
        ["telemetry bytes / turn (content off)", f"{t['bytes']:.0f}"],
        ["telemetry bytes / turn (content on)", f"{t_content['bytes']:.0f}"],
        ["journal steps / turn", f"{d['steps']:.2f}"], ["audit records / turn", f"{d['audit']:.2f}"],
        ["state writes / turn (steps + audit + run record)", f"{d['writes']:.2f}"],
        ["mean KB per write (max step KB)", f"{d['kb']:.2f} ({d['max_step_kb']:.1f})"],
        ["state reads / turn", f"{d['reads']:.2f}"],
    ]
    path = save(HERE / "evidence.md", "Chapter 25 - cost of the reference architecture", {
        "Measured per turn (24 golden cases, Nova Lite)": table(["measure", "value"], measured),
        "Assumptions (not measured, not from a price list)": table(
            ["name", "value", "why"], [[k, v[0], v[1]] for k, v in ASSUMPTIONS.items()]),
        "Cost per turn by component (USD)": table(
            ["cloud", "model", "compute", "state", "telemetry", "api", "total", "model share"], unit_rows),
        "Monthly cost (USD)": f"User turns plus {fixed:,} fixed turns per month ({PROBES_PER_MONTH:,} synthetic probes, "
                              f"{EVAL_TURNS_PER_MONTH:,} nightly evaluation turns). Free tiers not applied.\n\n" + table(
            ["user turns / month", "cloud", "model", "compute", "state", "telemetry", "api", "total", "model share"], month_rows),
        "Sensitivity at 100,000 turns / month (USD)": table(["change", "aws", "azure"], sens),
        "Prices": f"Retrieved {prices['_retrieved']} (infra) and from data/prices.json (Bedrock models).\n\n" + table(
            ["cloud", "item", "USD", "unit"], [[c, k, f"{v['usd']:.10g}", v["unit"]] for c in ("aws", "azure")
                                               for k, v in prices[c].items()]),
    }, {"model": MODEL, "azure model": "gpt-5-mini (Global Standard)", "regions": "us-east-1, eastus2"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
