"""Chapter 25 controls: architecture fitness functions. Each test fails if an architectural rule stops holding,
so the architecture is enforced by CI instead of by a diagram."""
import ast
import json
import re
from pathlib import Path

import pytest

from agentlab.costmodel import TurnProfile, monthly, per_turn
from agentlab.governance import deployed_from_code
from agentlab.support import TOOLS, SupportAgent

BOOK = Path(__file__).parent.parent
POLICY = json.loads((BOOK / "data/policy.json").read_text())
PRICES = json.loads((BOOK / "data/prices.json").read_text())
ADR_DIR = BOOK / "docs" / "adr"
NEUTRAL_CORE = ["tools", "loop", "security", "durable", "governance", "agent_evals", "slo", "federation", "support",
                "memory", "guards", "evals", "prompts", "resilience", "costs", "costmodel"]
PROVIDER_SDKS = {"boto3", "botocore", "openai", "azure"}


def test_every_side_effect_tool_is_covered_by_the_policy():
    """A write tool without a rule would be denied by default; a rule without the tool is dead policy."""
    ruled = {t for rule in POLICY["rules"] for t in rule["tools"]}
    for t in TOOLS:
        if t.side_effect != "none":
            assert t.name in ruled, f"{t.name} has side effects and no policy rule"


def test_the_agent_reaches_tools_only_through_the_gateway(tmp_path):
    agent = SupportAgent(model=None, audit_path=tmp_path / "a.jsonl")
    token = agent.issuer.issue(__import__("agentlab.support", fromlist=["USERS"]).USERS["ana"], {"refund_order"})
    registry = agent.gateway.registry_for(token)
    assert type(registry).__name__ == "_GatedRegistry" and [t.name for t in registry] == ["refund_order"]


@pytest.mark.parametrize("module", NEUTRAL_CORE)
def test_the_core_does_not_import_provider_sdks_at_module_level(module):
    """Provider SDKs live in adapters (models.py, rag.py, bedrock_guardrail.py) or inside functions."""
    tree = ast.parse((BOOK / "agentlab" / f"{module}.py").read_text())
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    names = {(a.name if isinstance(n, ast.Import) else (n.module or "")).split(".")[0] for n in top for a in n.names}
    assert not names & PROVIDER_SDKS, f"{module} imports {names & PROVIDER_SDKS}"


def test_every_model_in_the_code_has_a_price():
    """A model without a price is a cost nobody sees."""
    missing = [m for m in deployed_from_code()["models"] if m not in PRICES]
    assert missing == []


def test_every_part_3_chapter_has_readme_lab_evidence_and_controls():
    for chapter in sorted((BOOK / "part-3").iterdir()):
        if not chapter.is_dir() or chapter.name.startswith(("_", ".")):
            continue
        number = chapter.name.split("-")[0][2:]
        for f in ("README.md", "lab.py", "evidence.md"):
            assert (chapter / f).exists(), f"{chapter.name}/{f} is missing"
        assert list((BOOK / "tests").glob(f"test_ch{number}_*.py")), f"no controls for {chapter.name}"


REQUIRED_SECTIONS = ["## Contexto", "## Opciones consideradas", "## Decisión", "## Motivo", "## Consecuencias",
                     "## Control", "## Cuándo revisarla"]


def adrs():
    return sorted(ADR_DIR.glob("ADR-*.md"))


def test_adrs_follow_the_template_and_name_an_existing_control():
    assert len(adrs()) >= 8
    for adr in adrs():
        text = adr.read_text()
        for section in REQUIRED_SECTIONS:
            assert section in text, f"{adr.name}: missing {section}"
        assert re.search(r"\*\*Estado:\*\* (propuesta|aceptada|reemplazada por ADR-\d{3})", text), adr.name
        control = text.split("## Control", 1)[1].split("\n## ", 1)[0]
        nodes = re.findall(r"`(tests/test_[a-z0-9_]+\.py)::([a-z0-9_]+)`", control)
        assert nodes, f"{adr.name}: the Control section names no test"
        for path, name in nodes:
            tree = ast.parse((BOOK / path).read_text())
            assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.walk(tree)), f"{adr.name}: {path}::{name}"
        for link in re.findall(r"\]\((\.\./\.\./[^)#]+)", text):
            assert (ADR_DIR / link).resolve().exists(), f"{adr.name}: broken link {link}"


def test_cost_model_is_linear_and_dominated_by_the_measured_inputs():
    profile = TurnProfile(turns=1, input_tokens=2000, output_tokens=100, model_calls=2, tool_calls=1, state_writes=6,
                          state_write_kb=0.3, state_reads=4, telemetry_bytes=4000, duration_s=1.5)
    one = monthly(profile, "aws", "us.amazon.nova-lite-v1:0", 1000)
    ten = monthly(profile, "aws", "us.amazon.nova-lite-v1:0", 10_000)
    assert ten["total"] == pytest.approx(10 * one["total"])
    unit = per_turn(profile, "aws", "us.amazon.nova-lite-v1:0")
    assert unit["model"] == pytest.approx(2000 / 1000 * PRICES["us.amazon.nova-lite-v1:0"]["input"]
                                          + 100 / 1000 * PRICES["us.amazon.nova-lite-v1:0"]["output"])
    bigger = per_turn(TurnProfile(**{**profile.__dict__, "state_write_kb": 2.5}), "aws", "us.amazon.nova-lite-v1:0")
    assert bigger["state"] > unit["state"]                # items above 1 KB use more write units
