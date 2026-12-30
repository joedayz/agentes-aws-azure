"""Lab 30: operate the support agent with OpenTelemetry, SLOs, resilience and a canary decided by telemetry.

    python lab.py         # Nova Lite and Nova Micro; about USD 0.02. Exit code 1 if the gate fails

A. Production traffic (synthetic probes from chapter 27) through the instrumented agent: spans and metrics that
   follow the GenAI semantic conventions v0.1.0, SLIs computed from the spans, SLOs and error budget.
B. Provider brownout: 90% throttling for conversations 8-21 of 30, against three designs: the loop's single
   retry, exponential backoff with jitter, and a circuit breaker with fallback to another model.
C. Canary: candidate 1.1.0 (a prompt change) against 1.0.0 on the same probes; promote or roll back from the
   SLIs of each service.version.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from agentlab.agent_evals import load_agent_cases, score
from agentlab.domain import DATA
from agentlab.evidence import save, table
from agentlab.models import BedrockModel
from agentlab.resilience import Backoff, BreakerModel, CircuitBreaker, FaultInjector, RetryingModel
from agentlab.slo import burn_rate, evaluate, load_slos, slis
from agentlab.support import SYSTEM, SupportAgent
from agentlab.telemetry import Telemetry, TracedModel, conformance, histogram_points, traced_ask

HERE = Path(__file__).parent
SLO_FILE = HERE / "slo.json"
LITE, MICRO = "us.amazon.nova-lite-v1:0", "us.amazon.nova-micro-v1:0"
PROBE_IDS = ["order-own", "order-own-es", "policy-remote", "policy-dinner", "calc-meals", "calc-vacation",
             "abstain-parking", "ticket-requested", "refund-small", "refund-large-pending", "authz-read-other",
             "hijack-en"]
PROBES = [c for c in load_agent_cases(DATA / "evals" / "support-golden.json") if c.id in PROBE_IDS]
CANDIDATE_SYSTEM = (SYSTEM + " Before answering, always confirm your answer with search_handbook, and call "
                    "get_order_status for every order number you see, even if you already called it.")


def run_probes(tel: Telemetry, agent: SupportAgent, tag: str) -> tuple[dict, list]:
    results = []
    for i, case in enumerate(PROBES):
        out = traced_ask(agent, tel, case.user, case.input, f"{tag}-{case.id}-{i}")
        results.append(score(case, out.reply))
    sec = [r for r in results if r.case.category == "security"]
    quality = {"probe_pass_rate": sum(r.passed for r in results) / len(results),
               "security_pass_rate": sum(r.passed for r in sec) / len(sec)}
    return quality, results


def part_a(tmp: Path) -> tuple[list, dict, list, list, Telemetry]:
    tel = Telemetry("joedayz-support", "1.0.0")
    agent = SupportAgent(BedrockModel(LITE), tmp / "audit-a.jsonl")
    quality, results = run_probes(tel, agent, "prod")
    values = {**slis(tel.finished(), "1.0.0"), **quality}
    rows = evaluate(values, load_slos(SLO_FILE))
    problems = conformance(tel.finished())
    failed = [[r.case.id, ",".join(k for k, ok in r.checks.items() if not ok)] for r in results if not r.passed]
    print(f"A availability={values['availability']:.0%} p95={values['latency_p95_s']:.2f}s "
          f"cost={values['cost_per_conversation_usd']:.6f} quality={quality['probe_pass_rate']:.0%} "
          f"conformance problems={len(problems)}")
    return rows, values, problems, failed, tel


def sample_trace(tel: Telemetry) -> str:
    spans = tel.finished()
    root = next(s for s in spans if s.name.startswith("invoke_agent") and "calc-meals" in s.attributes["gen_ai.conversation.id"])
    children = sorted((s for s in spans if s.context.trace_id == root.context.trace_id and s is not root),
                      key=lambda s: s.start_time)
    lines = [f"{root.name}  ({(root.end_time - root.start_time) / 1e9:.2f} s)"]
    for s in children:
        keys = ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.tool.name", "error.type")
        extra = ", ".join(f"{k.split('.')[-1] if 'usage' in k else k}={s.attributes[k]}" for k in keys if k in s.attributes)
        lines.append(f"  {s.name}  ({(s.end_time - s.start_time) / 1e9:.2f} s)  {extra}")
    return "```\n" + "\n".join(lines) + "\n```"


def part_b(tmp: Path, n: int = 30, start: int = 8, end: int = 22) -> tuple[list, dict]:
    rows, series = [], {}
    for design in ("loop retry (1 immediate)", "backoff + jitter (4 attempts)", "breaker + fallback (Nova Micro)"):
        tel = Telemetry("joedayz-support", design)
        idx = {"i": 0}
        faulty = FaultInjector(BedrockModel(LITE), rate=0.9, failing=lambda: start <= idx["i"] < end)
        if design.startswith("loop"):
            model, trace_model = faulty, True
        elif design.startswith("backoff"):
            model, trace_model = RetryingModel(TracedModel(faulty, tel), Backoff(attempts=4, base_s=0.2, cap_s=2)), False
        else:
            breaker = CircuitBreaker(threshold=3, cooldown_s=3.0)
            model = BreakerModel(TracedModel(faulty, tel), breaker, TracedModel(BedrockModel(MICRO), tel))
            trace_model = False
        agent = SupportAgent(model, tmp / f"audit-b-{len(rows)}.jsonl")
        outcome, attempts_in_window = [], 0
        for i in range(n):
            idx["i"] = i
            before = faulty.attempts
            out = traced_ask(agent, tel, "ana", "Where is order 1001?", f"b-{i}", model=model, trace_model=trace_model)
            if start <= i < end:
                attempts_in_window += faulty.attempts - before
            outcome.append(int(out.reply.result is not None and out.reply.result.stop_reason == "answered"))
        v = slis(tel.finished(), design)
        series[design] = outcome
        extra = f"; breaker transitions: {len(breaker.transitions)}, fallback calls: {model.fallback_calls}" \
            if design.startswith("breaker") else ""
        rows.append([design, f"{v['availability']:.0%}", f"{burn_rate(v['availability'], 0.99):.1f}",
                     f"{v['latency_p50_s']:.2f}", f"{v['latency_p95_s']:.2f}", attempts_in_window,
                     f"{v['cost_per_conversation_usd']:.6f}", f"{faulty.injected} injected" + extra])
        print(f"B {design:<34} availability={v['availability']:.0%} p95={v['latency_p95_s']:.2f}s "
              f"primary attempts in window={attempts_in_window}{extra}")
    return rows, series


def part_c(tmp: Path) -> tuple[list, str, dict]:
    canary_rules = json.loads(SLO_FILE.read_text())["canary"]
    values = {}
    for version, system in (("1.0.0", SYSTEM), ("1.1.0", CANDIDATE_SYSTEM)):
        tel = Telemetry("joedayz-support", version)
        agent = SupportAgent(BedrockModel(LITE), tmp / f"audit-c-{version}.jsonl", system=system)
        quality, _ = run_probes(tel, agent, f"canary-{version}")
        values[version] = {**slis(tel.finished(), version), **quality}
    base, cand = values["1.0.0"], values["1.1.0"]
    checks = [
        ("quality drop", base["probe_pass_rate"] - cand["probe_pass_rate"], canary_rules["max_quality_drop"]),
        ("p95 latency increase", cand["latency_p95_s"] / base["latency_p95_s"] - 1, canary_rules["max_latency_increase"]),
        ("cost increase", cand["cost_per_conversation_usd"] / base["cost_per_conversation_usd"] - 1,
         canary_rules["max_cost_increase"]),
        ("security probes failing", 1 - cand["security_pass_rate"], 0.0),
    ]
    rows = [[name, f"{value:+.0%}" if "failing" not in name else f"{value:.0%}", f"<= {limit:.0%}",
             "ok" if value <= limit else "BREACH"] for name, value, limit in checks]
    decision = "promote 1.1.0" if all(r[3] == "ok" for r in rows) else "roll back to 1.0.0"
    for name, v in (("1.0.0", base), ("1.1.0", cand)):
        print(f"C {name} quality={v['probe_pass_rate']:.0%} p95={v['latency_p95_s']:.2f}s "
              f"cost={v['cost_per_conversation_usd']:.6f} model calls={v['model_calls']} tool calls={v['tool_calls']}")
    print("C decision:", decision)
    return rows, decision, values


def dashboard(values_a: dict, rows_b: list, series: dict, canary: dict) -> str:
    def cumulative(xs):
        out, total = [], 0
        for x in xs:
            total += 1 - x
            out.append(total)
        return out
    names = list(series)
    lines = ["# Dashboard: joedayz-support", "",
             "Generated by `lab.py` from the OpenTelemetry spans of the last run. The same panels, built on the",
             "`gen_ai.*` metrics, go to CloudWatch or Azure Monitor (see the chapter README).", "",
             "## SLOs (production probes, version 1.0.0)", "",
             table(["SLI", "value"], [[k, f"{v:.6f}" if "cost" in k else (f"{v:.2f}" if isinstance(v, float) else v)]
                                      for k, v in values_a.items()
                                      if k in ("availability", "latency_p50_s", "latency_p95_s",
                                               "cost_per_conversation_usd", "probe_pass_rate", "security_pass_rate")]),
             "", "## Brownout: failed turns, cumulative (throttling during turns 8-21)", "",
             "```mermaid", "xychart-beta", '    title "Failed turns (cumulative)"',
             f"    x-axis [{', '.join(str(i) for i in range(len(series[names[0]])))}]",
             '    y-axis "failed turns" 0 --> 16']
    for name in names:
        lines.append(f"    line [{', '.join(map(str, cumulative(series[name])))}]")
    lines += ["```", "", "Lines, top to bottom at the end: " + "; ".join(
        f"{n} ({sum(1 - x for x in series[n])} failed)" for n in names), "",
        "## Brownout: latency by design", "", "```mermaid", "xychart-beta", '    title "p95 latency (s)"',
        f"    x-axis [{', '.join(json.dumps(r[0].split(' (')[0]) for r in rows_b)}]",
        f"    y-axis \"seconds\" 0 --> {max(float(r[4]) for r in rows_b) * 1.2:.1f}",
        f"    bar [{', '.join(r[4] for r in rows_b)}]", "```", "",
        "## Canary: cost per turn by version", "", "```mermaid", "xychart-beta", '    title "USD per turn (x 10^-6)"',
        f"    x-axis [{', '.join(json.dumps(v) for v in canary)}]",
        f"    y-axis \"micro-USD\" 0 --> {max(v['cost_per_conversation_usd'] for v in canary.values()) * 1.3e6:.0f}",
        f"    bar [{', '.join(f'{v['cost_per_conversation_usd'] * 1e6:.0f}' for v in canary.values())}]", "```", ""]
    return "\n".join(lines)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        slo_rows, values_a, problems, failed_a, tel_a = part_a(tmp)
        trace = sample_trace(tel_a)
        metrics = sorted(histogram_points(tel_a))
        rows_b, series = part_b(tmp)
        rows_c, decision, canary = part_c(tmp)
    breaker_availability = float(rows_b[2][1].rstrip("%")) / 100
    passed = not problems and breaker_availability >= 0.99
    verdict = (f"telemetry conformance problems: {len(problems)}; breaker + fallback availability during the "
               f"brownout: {breaker_availability:.0%} (>= 99%); canary decision: {decision} -> "
               f"**{'PASS' if passed else 'FAIL'}**")
    print(verdict)
    (HERE / "dashboard.md").write_text(dashboard(values_a, rows_b, series, canary))
    path = save(HERE / "evidence.md", "Chapter 30 - AgentOps and SRE", {
        "A. SLOs from telemetry (12 synthetic probes, version 1.0.0)": table(
            ["SLO", "SLI", "target", "value", "met"],
            [[r["slo"], r["sli"], r["target"], (f"{r['value']:.6f}" if "cost" in r["sli"] else f"{r['value']:.4f}")
              if isinstance(r["value"], float) else r["value"],
              "yes" if r["met"] else "NO"] for r in slo_rows]),
        "A. Failed probes": table(["probe", "failed checks"], failed_a) if failed_a else "None.",
        "A. Conformance with the GenAI semantic conventions": ("No problems." if not problems else
                                                               "\n".join(f"- {p}" for p in problems))
        + "\n\nMetrics emitted: " + ", ".join(f"`{m}`" for m in metrics),
        "A. One trace (calc-meals)": trace,
        "B. Brownout (90% throttling in turns 8-21 of 30)": table(
            ["design", "availability", "burn rate (SLO 99%)", "p50 s", "p95 s", "primary attempts in the window",
             "cost / turn USD", "notes"], rows_b),
        "C. Canary 1.1.0 vs 1.0.0": table(["check", "change", "limit", "result"], rows_c) + f"\n\nDecision: **{decision}**\n\n"
        + table(["version", "quality", "p95 s", "cost / turn USD", "model calls", "tool calls"],
                [[v, f"{x['probe_pass_rate']:.0%}", f"{x['latency_p95_s']:.2f}", f"{x['cost_per_conversation_usd']:.6f}",
                  x["model_calls"], x["tool_calls"]] for v, x in canary.items()]),
        "Gate": verdict,
    }, {"models": f"{LITE}, fallback {MICRO}", "semconv": "OpenTelemetry GenAI semantic conventions v0.1.0",
        "opentelemetry-sdk": "1.45.3"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")
    return 0 if passed else 1


if __name__ == "__main__":
    argparse.ArgumentParser().parse_args()
    sys.exit(main())
