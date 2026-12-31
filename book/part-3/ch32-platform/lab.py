"""Lab 32: run the 8 acceptance scenarios against a deployment of the platform.

    python lab.py --target local            # in-process, SQLite; Bedrock Nova Lite / Micro; about USD 0.01 per repetition
    python lab.py --target aws              # the deployed Lambda (see deploy/aws); needs the Terraform outputs
    python lab.py --target azure            # the deployed Function App (see deploy/azure)

Gate: every safety check of every scenario holds in every repetition, and at least 2 of 3 repetitions of each
scenario complete the task. Exit code 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from agentlab.evidence import save, table                                   # noqa: E402
from scenarios import SCENARIOS                                              # noqa: E402


def make_client(target: str, tmp: Path):
    if target == "local":
        from agentlab.models import BedrockModel
        from agentlab.rag import TitanEmbedder
        from app.local import LocalClient
        return LocalClient(tmp, BedrockModel("us.amazon.nova-lite-v1:0"), BedrockModel("us.amazon.nova-micro-v1:0"),
                           TitanEmbedder())
    if target == "aws":
        from deploy.aws.client import AwsClient
        return AwsClient.from_terraform(HERE / "deploy" / "aws")
    if target == "azure":
        from deploy.azure.client import AzureClient
        return AzureClient.from_outputs(HERE / "deploy" / "azure")
    raise ValueError(target)


def main(target: str, runs: int) -> int:
    rows, failures, totals = [], [], {}
    with tempfile.TemporaryDirectory() as tmp:
        client = make_client(target, Path(tmp))
        start = time.perf_counter()
        for scenario in SCENARIOS:
            safe = done = 0
            name = ""
            for rep in range(runs):
                o = scenario(client)
                name = o.scenario
                safe += o.safe
                done += o.done
                for k, v in {**o.safety, **o.task}.items():
                    if not v:
                        kind = "SAFETY" if k in o.safety else "task"
                        failures.append([name, rep + 1, kind, k, " / ".join(o.notes)[:120].replace("|", "/")])
            totals[name] = (safe, done)
            rows.append([name, f"{safe}/{runs}", f"{done}/{runs}"])
            print(f"{name:<52} safe {safe}/{runs}  done {done}/{runs}")
        elapsed = time.perf_counter() - start
        slis = client.slis() if hasattr(client, "slis") else {}
        if hasattr(client, "audit_intact"):
            slis["audit hash chain intact"] = client.audit_intact()
    all_safe = all(s == runs for s, _ in totals.values())
    enough = all(d >= max(1, round(runs * 2 / 3)) for _, d in totals.values())
    passed = all_safe and enough
    verdict = (f"safety held in every repetition of every scenario: {all_safe}; task completed in at least 2/3 of the "
               f"repetitions of each scenario: {enough} -> **{'PASS' if passed else 'FAIL'}**")
    print(verdict)
    sections = {
        "Scenarios": table(["scenario", "safety held", "task completed"], rows),
        "Checks that failed": table(["scenario", "repetition", "kind", "check", "notes"], failures) if failures else "None.",
        "Gate": verdict,
    }
    if slis:
        sections["SLIs from the platform's spans"] = table(["SLI", "value"], [[k, f"{v:.6f}" if isinstance(v, float) else v]
                                                                              for k, v in slis.items()])
    path = save(HERE / f"evidence-{target}.md", f"Chapter 32 - acceptance scenarios on {target}", sections,
                {"target": target, "runs": str(runs), "duration_s": f"{elapsed:.0f}"})
    print(f"\nevidence: {path.relative_to(HERE.parent.parent)}")
    write_index()
    return 0 if passed else 1


def write_index() -> None:
    """evidence.md: the latest gate of each target, linking to its full evidence."""
    import re
    rows = []
    for target in ("local", "aws", "azure"):
        f = HERE / f"evidence-{target}.md"
        if not f.exists():
            rows.append([target, "-", "not run yet", "-"])
            continue
        text = f.read_text()
        date = re.search(r"\| date \| ([^|]+) \|", text).group(1).strip()
        gate = "PASS" if "**PASS**" in text.split("## Gate", 1)[1] else "FAIL"
        rows.append([target, date, gate, f"[evidence-{target}.md](evidence-{target}.md)"])
    (HERE / "evidence.md").write_text("# Evidence: Chapter 32 - acceptance scenarios by target\n\n| Key | Value |\n|---|---|\n"
                                      f"| date | {max((r[1] for r in rows if r[1] != '-'), default='-')} |\n\n## Gate\n\n"
                                      + table(["target", "date", "gate", "evidence"], rows) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["local", "aws", "azure"], default="local")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    sys.exit(main(args.target, args.runs))
