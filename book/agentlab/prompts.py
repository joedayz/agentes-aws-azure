"""Prompts as versioned, testable artifacts.

A prompt lives in a file (prompts/<name>/<version>.md) with a small header, is identified by a content
hash that goes into traces and evidence, renders strictly (a missing variable is an error), and is
promoted only when it does not regress on any model that uses it.
"""
from __future__ import annotations

import hashlib
import string
from dataclasses import dataclass, field
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


@dataclass(frozen=True)
class PromptVersion:
    name: str
    version: str
    template: str
    meta: dict = field(default_factory=dict)

    @property
    def sha(self) -> str:
        return hashlib.sha256(self.template.encode()).hexdigest()[:12]

    @property
    def variables(self) -> set[str]:
        return {m.group("named") or m.group("braced") for m in string.Template.pattern.finditer(self.template)
                if m.group("named") or m.group("braced")}

    def render(self, **values: str) -> str:
        """Strict: a missing variable raises KeyError instead of sending '$message' to the model."""
        return string.Template(self.template).substitute(**values)


def _parse(path: Path) -> PromptVersion:
    text = path.read_text()
    meta = {}
    if text.startswith("---\n"):
        header, text = text[4:].split("\n---\n", 1)
        for line in header.splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return PromptVersion(path.parent.name, path.stem, text.strip(), meta)


def load(name: str, version: str, root: Path = PROMPTS_DIR) -> PromptVersion:
    return _parse(root / name / f"{version}.md")


def versions(name: str, root: Path = PROMPTS_DIR) -> list[str]:
    return sorted(p.stem for p in (root / name).glob("*.md"))


def regression_gate(baseline: dict[str, float], candidate: dict[str, float], min_accuracy: float,
                    tolerance: float = 0.0) -> tuple[bool, list[str]]:
    """A candidate prompt is promoted only if no model gets worse and every model meets the bar.

    baseline and candidate map model id -> accuracy on the same dataset.
    """
    problems = []
    for model_id, accuracy in candidate.items():
        before = baseline.get(model_id)
        if before is not None and accuracy < before - tolerance:
            problems.append(f"{model_id}: regressed {before:.0%} -> {accuracy:.0%}")
        if accuracy < min_accuracy:
            problems.append(f"{model_id}: {accuracy:.0%} < {min_accuracy:.0%}")
    return not problems, problems
