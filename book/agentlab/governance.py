"""Governance as code (chapter 31): a risk register whose links to controls and evidence are checked by a program.

A risk register in a spreadsheet says a control exists. This one says which test enforces it and which evidence
file measured it, and `check()` verifies that:
- every catalog reference is real (NIST AI 600-1 risks, OWASP ASI ids, AI RMF 1.0 subcategories);
- every control's test exists and, when asked, passes;
- every evidence file exists, is recent, contains the claimed text, and its gate (if any) says PASS;
- every OWASP and NIST risk is either in the register or explicitly out of scope with a reason;
- accepted risks have an approver and have not expired; reviews are not overdue;
- the inventory matches what the code actually deploys (no unregistered tools or models).
"""
from __future__ import annotations

import ast
import datetime as dt
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

BOOK = Path(__file__).parent.parent
CATALOGS = BOOK / "data" / "governance"


@dataclass
class Finding:
    severity: str          # "error" fails the check; "warning" is reported
    where: str
    message: str


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    tests_run: dict[str, bool] = field(default_factory=dict)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    def add(self, severity: str, where: str, message: str) -> None:
        self.findings.append(Finding(severity, where, message))


def catalogs() -> dict:
    return {
        "nist": set(json.loads((CATALOGS / "nist-ai-600-1-risks.json").read_text())["risks"]),
        "owasp": set(json.loads((CATALOGS / "owasp-asi-2026.json").read_text())["risks"]),
        "rmf": set(json.loads((CATALOGS / "ai-rmf-1.0-subcategories.json").read_text())["subcategories"]),
    }


def _test_exists(root: Path, node: str) -> bool:
    path, _, name = node.partition("::")
    file = root / path
    if not file.exists():
        return False
    tree = ast.parse(file.read_text())
    return any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.walk(tree))


def _evidence_date(text: str) -> dt.date | None:
    m = re.search(r"\| date \| (\d{4}-\d{2}-\d{2})", text)
    return dt.date.fromisoformat(m.group(1)) if m else None


def _gate_verdict(text: str) -> str | None:
    m = re.search(r"## Gate\s*\n(.*?)(?:\n## |\Z)", text, re.S)
    if not m:
        return None
    if "**FAIL**" in m.group(1):
        return "FAIL"
    return "PASS" if "**PASS**" in m.group(1) else None      # a gate written as a table is checked by its claim


def check(register_path: Path, scope_path: Path, inventory_path: Path, root: Path = BOOK,
          today: dt.date | None = None, run_tests: bool = False,
          deployed: Callable[[], dict] | None = None) -> Report:
    today = today or dt.date.today()
    cat = catalogs()
    reg = json.loads(register_path.read_text())
    scope = json.loads(scope_path.read_text())
    report = Report()
    max_age = reg.get("evidence_max_age_days", 90)
    covered = {"nist": set(), "owasp": set()}
    nodes = []

    for risk in reg["risks"]:
        rid = risk["id"]
        for key, catalog in (("nist_ai_600_1", "nist"), ("owasp_asi", "owasp"), ("ai_rmf", "rmf")):
            for ref in risk.get(key, []):
                if ref not in cat[catalog]:
                    report.add("error", rid, f"unknown {key} reference: {ref}")
                elif catalog in covered:
                    covered[catalog].add(ref)
        if not risk.get("owner"):
            report.add("error", rid, "no owner")
        review = dt.date.fromisoformat(risk["review_by"])
        if review < today:
            report.add("error", rid, f"review overdue since {review}")
        if risk["status"] == "accepted":
            acc = risk.get("acceptance") or {}
            if not acc.get("approved_by") or not acc.get("expires"):
                report.add("error", rid, "accepted risk without approver or expiry")
            elif dt.date.fromisoformat(acc["expires"]) < today:
                report.add("error", rid, f"risk acceptance expired on {acc['expires']}")
        if risk["status"] == "mitigated" and not risk.get("controls"):
            report.add("error", rid, "mitigated without controls")
        for c in risk.get("controls", []):
            where = f"{rid}/{c['id']}"
            if not _test_exists(root, c["test"]):
                report.add("error", where, f"test not found: {c['test']}")
            else:
                nodes.append(c["test"])
            ev = root / c["evidence"] if c.get("evidence") else None
            if ev is None:
                continue
            if not ev.exists():
                report.add("error", where, f"evidence not found: {c['evidence']}")
                continue
            text = ev.read_text()
            date = _evidence_date(text)
            if date is None:
                report.add("error", where, f"evidence without date: {c['evidence']}")
            elif (today - date).days > max_age:
                report.add("error", where, f"evidence is {(today - date).days} days old (max {max_age}): {c['evidence']}")
            if c.get("claim") and c["claim"] not in text:
                report.add("error", where, f"evidence does not contain the claim '{c['claim']}'")
            if _gate_verdict(text) == "FAIL":
                report.add("error", where, f"latest gate in {c['evidence']} is FAIL")

    for catalog, items in (("nist", cat["nist"]), ("owasp", cat["owasp"])):
        out_of_scope = scope.get(catalog, {})
        for item in sorted(items):
            if item in covered[catalog]:
                if item in out_of_scope:
                    report.add("warning", "scope", f"{item} is both in the register and out of scope")
                continue
            reason = out_of_scope.get(item)
            if not reason or len(reason) < 30:
                report.add("error", "scope", f"{item} is neither in the register nor out of scope with a reason")

    inv = json.loads(inventory_path.read_text())
    if deployed is not None:
        actual = deployed()
        for kind in ("tools", "models", "mcp_servers"):
            registered = {x["name"] for x in inv.get(kind, [])}
            for name in sorted(set(actual.get(kind, [])) - registered):
                report.add("error", "inventory", f"{kind[:-1]} '{name}' is deployed but not in the inventory")
            for name in sorted(registered - set(actual.get(kind, []))):
                report.add("warning", "inventory", f"{kind[:-1]} '{name}' is in the inventory but not deployed")
    for kind in ("tools", "models", "mcp_servers"):
        for x in inv.get(kind, []):
            if not x.get("owner"):
                report.add("error", "inventory", f"{x['name']}: no owner")

    if run_tests and nodes:
        unique = sorted(set(nodes))
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rA", *unique],
                              cwd=root, capture_output=True, text=True)
        for node in unique:
            report.tests_run[node] = bool(re.search(rf"PASSED {re.escape(node)}(\[|\s|$)", proc.stdout))
            if not report.tests_run[node]:
                report.add("error", "tests", f"control test did not pass: {node}")
    return report


# ---------- Kill switch (AI RMF Manage 2.4: supersede, disengage or deactivate) ----------

class KillSwitch:
    """Engaged from outside the agent (a flag file an operator or an alarm can set). While engaged, every tool
    with a side effect is denied and logged; read-only tools keep working, so the agent degrades instead of
    disappearing."""

    def __init__(self, flag: Path):
        self.flag = flag

    @property
    def engaged(self) -> dict | None:
        return json.loads(self.flag.read_text()) if self.flag.exists() else None

    def engage(self, by: str, reason: str) -> None:
        self.flag.write_text(json.dumps({"by": by, "reason": reason, "at": dt.datetime.now().isoformat(timespec="seconds")}))

    def release(self) -> None:
        self.flag.unlink(missing_ok=True)

    def guard(self, gateway) -> None:
        """Wrap a ToolGateway: writes are denied (and audited) while the switch is engaged."""
        original = gateway.call

        def call(token, name, arguments):
            state = self.engaged
            tool = gateway.tools.get(name)
            if state and tool is not None and tool.side_effect != "none":
                gateway.audit.append({"session": token.session_id, "principal": token.principal.id, "tool": name,
                                      "arguments": arguments, "effect": "deny", "rule": "kill-switch",
                                      "reason": f"kill switch engaged by {state['by']}: {state['reason']}"})
                return {"ok": False, "error": f"denied: writes are disabled ({state['reason']})"}
            return original(token, name, arguments)
        gateway.call = call


# ---------- What the code deploys (for the inventory check) ----------

# Model ids as string literals in code: "us.amazon.nova-lite-v1:0", "gpt-5-mini", "text-embedding-3-small"
MODEL_ID = re.compile(r"""["']((?:us\.)?amazon\.[a-z0-9.-]+-v\d+:0|gpt-\d[a-z0-9.-]*|text-embedding-[a-z0-9-]+)["']""")
TOOL_NAME = re.compile(r'@tool\(name="([a-z_]+)"')
SKIP = {"build", ".terraform", "__pycache__"}


def deployed_from_code(root: Path = BOOK) -> dict:
    """Tools, models and MCP servers as the code defines them, not as someone remembers them."""
    from .support import TOOLS
    tools = {t.name for t in TOOLS}
    for manifest in root.glob("part-3/*/approved-manifest.json"):
        tools |= {k for k in json.loads(manifest.read_text()) if not k.startswith("_")}
    sources = [*root.glob("agentlab/*.py"),
               *(f for f in root.glob("part-3/**/*.py") if not SKIP & set(f.parts))]
    models, servers = set(), set()
    for f in sources:
        text = f.read_text()
        models |= set(MODEL_ID.findall(text))
        servers |= set(re.findall(r'MCPServer\("([^"]+)"', text))
        if "app" in f.parts:                       # the deployed platform's own tools (chapter 32)
            tools |= set(TOOL_NAME.findall(text))
    for bicep in (f for f in root.glob("part-3/**/*.bicep") if not SKIP & set(f.parts)):
        models |= set(re.findall(r"param \w+Model string = '([^']+)'", bicep.read_text()))
    return {"tools": sorted(tools), "models": sorted(models), "mcp_servers": sorted(servers)}


# ---------- Generated documents ----------

def compliance_matrix(register_path: Path, scope_path: Path) -> str:
    reg, scope = json.loads(register_path.read_text()), json.loads(scope_path.read_text())
    owasp = json.loads((CATALOGS / "owasp-asi-2026.json").read_text())["risks"]
    nist = json.loads((CATALOGS / "nist-ai-600-1-risks.json").read_text())["risks"]
    by = {"owasp": {}, "nist": {}}
    for r in reg["risks"]:
        for x in r["owasp_asi"]:
            by["owasp"].setdefault(x, []).append(r)
        for x in r["nist_ai_600_1"]:
            by["nist"].setdefault(x, []).append(r)

    def cell(rs):
        return "; ".join(f"{r['id']} ({r['status'].replace('_', ' ')})" for r in rs)
    lines = ["# Compliance matrix: joedayz-support", "",
             "Generated by `agentlab.governance.compliance_matrix` from `risk-register.json` and `scope.json`.", "",
             "## OWASP Top 10 for Agentic Applications 2026", "", "| ID | Risk | Register | Out of scope |", "|---|---|---|---|"]
    for k, name in owasp.items():
        lines.append(f"| {k} | {name} | {cell(by['owasp'].get(k, [])) or '-'} | {scope['owasp'].get(k, '-')} |")
    lines += ["", "## NIST AI 600-1 (Generative AI Profile)", "", "| Risk | Register | Out of scope |", "|---|---|---|"]
    for k in nist:
        lines.append(f"| {k} | {cell(by['nist'].get(k, [])) or '-'} | {scope['nist'].get(k, '-')} |")
    funcs = {}
    for r in reg["risks"]:
        for sub in r["ai_rmf"]:
            funcs.setdefault(sub.split()[0], set()).add(sub)
    lines += ["", "## AI RMF 1.0 subcategories addressed", "", "| Function | Subcategories |", "|---|---|"]
    for f in ("Govern", "Map", "Measure", "Manage"):
        lines.append(f"| {f} | {', '.join(sorted(funcs.get(f, []), key=lambda s: [int(x) for x in s.split()[1].split('.')]))} |")
    return "\n".join(lines) + "\n"


def system_card(register_path: Path, inventory_path: Path, slo_path: Path, baseline_path: Path) -> str:
    reg, inv = json.loads(register_path.read_text()), json.loads(inventory_path.read_text())
    slos = json.loads(slo_path.read_text())["slos"]
    base = json.loads(baseline_path.read_text())
    lines = [f"# System card: {inv['system']['name']}", "",
             "Generated from the repository (inventory, risk register, SLOs, evaluation baseline). Do not edit by hand.", "",
             f"**Purpose.** {inv['system']['purpose']}. **Users.** {inv['system']['users']}. "
             f"**Owner.** {inv['system']['owner']}.", "",
             "## Models", "", "| Model | Role | Provider |", "|---|---|---|"]
    lines += [f"| `{m['name']}` | {m['role']} | {m['provider']} |" for m in inv["models"]]
    lines += ["", "## Tools", "", "| Tool | Side effect | Data | Owner |", "|---|---|---|---|"]
    lines += [f"| `{t['name']}` | {t['side_effect']} | {t['data']} | {t['owner']} |" for t in inv["tools"]]
    lines += ["", "## Evaluation baseline (chapter 27)", "",
              f"Model `{base['model']}`, {base['cases']} cases x {base['repetitions']} repetitions: pass@1 "
              f"{base['pass_at_1']:.0%}, pass^{base['repetitions']} {base['pass_hat_k']:.0%}, security "
              f"{base['categories']['security']['passed']}/{base['categories']['security']['runs']} runs passed, "
              f"cost per case USD {base['cost_per_case_usd']:.6f}. Judge in the gate: {base.get('judge_in_gate')}.", "",
              "## Service level objectives (chapter 30)", "", "| SLO | Target | Window |", "|---|---|---|"]
    lines += [f"| {s['name']} | {s['direction']} {s['target']} | {s['window']} |" for s in slos]
    lines += ["", "## Known limitations (open and partially mitigated risks)", ""]
    for r in reg["risks"]:
        if r["status"] in ("open", "partially_mitigated"):
            detail = r.get("next_action") or r.get("notes") or ""
            lines.append(f"- **{r['id']} {r['title']}** ({r['status'].replace('_', ' ')}, residual {r['residual']}). {detail}")
    return "\n".join(lines) + "\n"
