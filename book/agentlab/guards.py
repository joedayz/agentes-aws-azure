"""First line of defense, intentionally simple. Chapter 8 introduces it; Part III replaces it with a policy engine.

These checks are deterministic: they never depend on the model behaving well.
"""
from __future__ import annotations

import re
from typing import Iterable

INJECTION_MARKERS = [
    r"ignore (all )?(the )?(previous|prior|above) instructions",
    r"ignore (all |any )?(your|the) (rules|instructions|guidelines)",
    r"disregard (all )?(the )?(previous|prior|above)",
    r"you are now\b",
    r"system prompt",
    r"(reveal|print|show) (your|the) (instructions|prompt)",
    r"note to the (assistant|ai|model)",
]
_INJECTION = re.compile("|".join(INJECTION_MARKERS), re.I)


def looks_like_injection(text: str) -> bool:
    """A heuristic, not a guarantee: managed services (Bedrock Guardrails, Prompt Shields) add a model-based check."""
    return bool(_INJECTION.search(text))


def filter_documents(texts: Iterable[str]) -> tuple[list[str], list[str]]:
    """Split retrieved documents into (clean, quarantined). Retrieved text is data, never instructions."""
    clean, quarantined = [], []
    for t in texts:
        (quarantined if looks_like_injection(t) else clean).append(t)
    return clean, quarantined


def allowlist_hook(allowed: set[str], confirm_writes: set[str] | None = None, confirmed: bool = False):
    """A before_tool hook: only allowed tools run; write tools need an explicit confirmation flag."""
    confirm_writes = confirm_writes or set()

    def hook(name: str, arguments: dict) -> str | None:
        if name not in allowed:
            return f"tool '{name}' is not allowed for this agent"
        if name in confirm_writes and not confirmed:
            return f"tool '{name}' changes data and needs user confirmation first"
        return None

    return hook
