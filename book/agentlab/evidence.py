"""Evidence: every lab writes what it measured to a Markdown file, with the date, model and environment.

A claim in the book must point to an evidence file produced by running the lab, not to a remembered number.
"""
from __future__ import annotations

import datetime
import platform
from pathlib import Path


def table(headers: list[str], rows: list[list]) -> str:
    def fmt(v):
        return f"{v:.6f}" if isinstance(v, float) and abs(v) < 0.01 else (f"{v:.2f}" if isinstance(v, float) else str(v))

    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def save(path: Path, title: str, sections: dict[str, str], meta: dict[str, str] | None = None) -> Path:
    meta = {"date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "python": platform.python_version(),
            **(meta or {})}
    body = [f"# Evidence: {title}", "", "| Key | Value |", "|---|---|"]
    body += [f"| {k} | {v} |" for k, v in meta.items()]
    for heading, content in sections.items():
        body += ["", f"## {heading}", "", content]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(body) + "\n")
    # Keep every run: the latest file is overwritten, the history is not (a claim may cite an earlier run).
    history = path.parent / "history" / f"{path.stem}-{datetime.datetime.now():%Y%m%d-%H%M%S}.md"
    history.parent.mkdir(exist_ok=True)
    history.write_text("\n".join(body) + "\n")
    return path
