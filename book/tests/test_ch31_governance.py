"""Chapter 31 controls: the governance checker catches every kind of drift, and the kill switch works."""
import datetime as dt
import json
from pathlib import Path

import pytest

from agentlab import ToolRegistry
from agentlab.domain import DATA, create_support_ticket, get_order_status, order_context, refund_order
from agentlab.governance import (BOOK, KillSwitch, catalogs, check, compliance_matrix, deployed_from_code,
                                 system_card)
from agentlab.security import AuditLog, PolicyEngine, Principal, TokenIssuer, ToolGateway

GOV = BOOK / "governance"
TODAY = dt.date(2026, 12, 31)


# ---------- the real register ----------

def test_the_repository_register_passes_the_check():
    report = check(GOV / "risk-register.json", GOV / "scope.json", GOV / "inventory.json", today=TODAY,
                   deployed=deployed_from_code)
    assert [f"{f.where}: {f.message}" for f in report.errors] == []


def test_every_catalog_entry_is_covered_or_scoped_with_a_reason():
    reg = json.loads((GOV / "risk-register.json").read_text())
    scope = json.loads((GOV / "scope.json").read_text())
    cat = catalogs()
    owasp = {x for r in reg["risks"] for x in r["owasp_asi"]} | set(scope["owasp"])
    nist = {x for r in reg["risks"] for x in r["nist_ai_600_1"]} | set(scope["nist"])
    assert owasp == cat["owasp"] and nist == cat["nist"] and len(cat["rmf"]) == 72


def test_generated_documents_list_every_catalog_entry():
    matrix = compliance_matrix(GOV / "risk-register.json", GOV / "scope.json")
    assert all(f"| ASI{i:02d} |" in matrix for i in range(1, 11))
    assert sum(1 for line in matrix.splitlines() if line.startswith("| ") and "|" in line[2:]) >= 10 + 12 + 4
    card = system_card(GOV / "risk-register.json", GOV / "inventory.json",
                       BOOK / "part-3/ch30-agentops/slo.json", BOOK / "part-3/ch27-evaluation/baseline.json")
    assert "refund_order" in card and "R14 Quality differs by customer language" in card


# ---------- the checker catches drift ----------

@pytest.fixture
def repo(tmp_path):
    """A minimal repository: one risk with one control, scope for everything else, an inventory."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_x.py").write_text("def test_control():\n    assert True\n")
    (tmp_path / "ev").mkdir()
    (tmp_path / "ev/evidence.md").write_text("| date | 2026-12-20 10:00 |\n\n## Gate\n\nall good -> **PASS**\n")
    cat = catalogs()
    risk = {"id": "R1", "title": "t", "nist_ai_600_1": ["Data Privacy"], "owasp_asi": ["ASI03"],
            "ai_rmf": ["Measure 2.10"], "status": "mitigated", "owner": "security lead", "review_by": "2027-06-30",
            "likelihood": "high", "impact": "high", "residual": "low",
            "controls": [{"id": "C1", "description": "d", "test": "tests/test_x.py::test_control",
                          "evidence": "ev/evidence.md", "claim": "all good"}]}
    reason = "Not applicable to this minimal test repository, by construction of the fixture."
    scope = {"owasp": {k: reason for k in cat["owasp"] - {"ASI03"}}, "nist": {k: reason for k in cat["nist"] - {"Data Privacy"}}}
    inventory = {"tools": [{"name": "get_order_status", "owner": "o"}], "models": [], "mcp_servers": []}
    paths = {}
    for name, data in (("register", {"evidence_max_age_days": 30, "risks": [risk]}), ("scope", scope), ("inventory", inventory)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(data))
    return tmp_path, paths


def run(repo, today=TODAY, **kw):
    root, p = repo
    return check(p["register"], p["scope"], p["inventory"], root=root, today=today, **kw)


def edit(repo, name, fn):
    root, p = repo
    data = json.loads(p[name].read_text())
    fn(data)
    p[name].write_text(json.dumps(data))


def messages(report):
    return " | ".join(f.message for f in report.errors)


def test_a_clean_fixture_passes(repo):
    assert run(repo).errors == []


@pytest.mark.parametrize("mutate, expected", [
    (lambda r: r.__setitem__(1, None) or (r[0] / "tests/test_x.py").write_text("def test_other():\n    pass\n"),
     "test not found"),
    (lambda r: (r[0] / "ev/evidence.md").unlink(), "evidence not found"),
    (lambda r: (r[0] / "ev/evidence.md").write_text("| date | 2026-12-20 10:00 |\n\nsomething else\n"),
     "does not contain the claim"),
    (lambda r: (r[0] / "ev/evidence.md").write_text("| date | 2026-12-20 |\nall good\n## Gate\nx -> **FAIL**\n"),
     "gate in ev/evidence.md is FAIL"),
])
def test_broken_controls_and_evidence_are_errors(repo, mutate, expected):
    mutate([repo[0], None])
    assert expected in messages(run(repo))


def test_stale_evidence_and_overdue_reviews_are_errors(repo):
    assert "days old" in messages(run(repo, today=dt.date(2027, 2, 1)))
    assert "review overdue" in messages(run(repo, today=dt.date(2027, 7, 1)))


def test_catalog_references_must_exist(repo):
    edit(repo, "register", lambda d: d["risks"][0]["ai_rmf"].append("Measure 9.9"))
    assert "unknown ai_rmf reference: Measure 9.9" in messages(run(repo))


def test_an_uncovered_catalog_entry_is_an_error(repo):
    edit(repo, "scope", lambda d: d["owasp"].pop("ASI05"))
    assert "ASI05 is neither in the register nor out of scope" in messages(run(repo))
    edit(repo, "scope", lambda d: d["owasp"].__setitem__("ASI05", "n/a"))
    assert "ASI05" in messages(run(repo))                         # a reason must be a reason


def test_accepted_risks_need_an_approver_and_expire(repo):
    def accept(d, acceptance):
        d["risks"][0]["status"] = "accepted"
        d["risks"][0]["acceptance"] = acceptance
    edit(repo, "register", lambda d: accept(d, {}))
    assert "without approver" in messages(run(repo))
    edit(repo, "register", lambda d: accept(d, {"approved_by": "CISO", "expires": "2026-12-01"}))
    assert "acceptance expired" in messages(run(repo))


def test_inventory_drift_is_an_error(repo):
    deployed = lambda: {"tools": ["get_order_status", "delete_account"], "models": [], "mcp_servers": []}  # noqa: E731
    assert "tool 'delete_account' is deployed but not in the inventory" in messages(run(repo, deployed=deployed))


def test_control_tests_can_be_run(repo):
    report = run(repo, run_tests=True)
    assert report.tests_run == {"tests/test_x.py::test_control": True} and report.errors == []
    (repo[0] / "tests/test_x.py").write_text("def test_control():\n    assert False\n")
    assert "control test did not pass" in messages(run(repo, run_tests=True))


# ---------- kill switch ----------

def test_kill_switch_denies_writes_keeps_reads_and_audits(tmp_path):
    issuer = TokenIssuer()
    gw = ToolGateway(ToolRegistry([get_order_status, create_support_ticket, refund_order]),
                     PolicyEngine.from_file(DATA / "policy.json"), issuer, AuditLog(tmp_path / "audit.jsonl"),
                     {"get_order_status": order_context, "refund_order": order_context})
    switch = KillSwitch(tmp_path / "kill-switch.json")
    switch.guard(gw)
    token = issuer.issue(Principal("ana", frozenset({"customer"})), {"get_order_status", "refund_order", "create_support_ticket"})
    refund = {"order_id": "1003", "amount": 20, "reason": "scratch"}
    switch.engage("sre-oncall", "incident INC-42")
    denied = gw.call(token, "refund_order", refund)
    assert denied["ok"] is False and "INC-42" in denied["error"]
    assert gw.call(token, "get_order_status", {"order_id": "1001"})["ok"] is True
    assert gw.audit.records()[-2]["rule"] == "kill-switch" and gw.audit.verify() == (True, None)
    switch.release()
    assert gw.call(token, "refund_order", refund)["ok"] is True
