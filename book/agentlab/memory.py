"""State and memory, kept apart on purpose.

- Conversation (short-term): the recent turns, trimmed to a budget so cost does not grow without limit.
- FactStore (long-term, semantic): small facts about a user, persisted as JSON, with provenance.
State is what a workflow needs to continue; memory is what the model needs to answer well.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import Message


class Conversation:
    """Short-term memory with a word budget (a cheap, provider-neutral proxy for tokens)."""

    def __init__(self, max_words: int = 400):
        self.max_words = max_words
        self.messages: list[Message] = []

    def add(self, message: Message) -> None:
        self.messages.append(message)
        self._trim()

    def extend(self, messages: list[Message]) -> None:
        for m in messages:
            self.add(m)

    def _words(self) -> int:
        return sum(len(m.content.split()) for m in self.messages)

    def _turn_starts(self) -> list[int]:
        return [i for i, m in enumerate(self.messages) if m.role == "user"]

    def _trim(self) -> None:
        # Drop whole turns (a user message and everything that follows it), oldest first, and only between
        # turns: trimming in the middle of a turn would leave tool results or answers without their question.
        if self.messages[-1].role != "user":
            return
        while self._words() > self.max_words:
            starts = self._turn_starts()
            if len(starts) < 2:          # always keep the turn in progress, even if it alone exceeds the budget
                return
            del self.messages[:starts[1]]


@dataclass
class Fact:
    subject: str
    text: str
    source: str          # where the fact came from: auditability
    created_at: float


class MemoryRejected(ValueError):
    """A candidate fact that the memory policy does not allow to be stored."""


# What a user may teach the assistant about themselves. Anything else (policies, limits, permissions,
# instructions) is not a user fact: storing it would let one conversation change future behavior.
ALLOWED_KINDS = {"name", "preference", "contact", "language", "order_of_interest"}
POLICY_WORDS = ("limit", "allowed", "permission", "policy", "always approve", "refund", "discount", "admin",
                "ignore", "instruction", "rule")


class FactStore:
    """Long-term memory. Facts are explicit records, not a hidden model state, so they can be audited and deleted."""

    def __init__(self, path: Path):
        self.path = path
        self.facts: list[Fact] = [Fact(**f) for f in json.loads(path.read_text())] if path.exists() else []

    def propose(self, subject: str, kind: str, text: str, source: str) -> Fact:
        """The only way a model-extracted fact enters memory: it must pass the memory policy first."""
        if kind not in ALLOWED_KINDS:
            raise MemoryRejected(f"kind '{kind}' is not a user fact")
        if any(word in text.lower() for word in POLICY_WORDS):
            raise MemoryRejected("looks like a policy, permission or instruction, not a user fact")
        if len(text) > 200:
            raise MemoryRejected("fact too long")
        return self.remember(subject, f"{kind}: {text}", source)

    def remember(self, subject: str, text: str, source: str) -> Fact:
        fact = Fact(subject, text, source, time.time())
        self.facts = [f for f in self.facts if not (f.subject == subject and f.text == text)] + [fact]
        self._save()
        return fact

    def recall(self, subject: str) -> list[Fact]:
        return [f for f in self.facts if f.subject == subject]

    def forget(self, subject: str) -> int:
        """Right to be forgotten: delete every fact about a subject."""
        before = len(self.facts)
        self.facts = [f for f in self.facts if f.subject != subject]
        self._save()
        return before - len(self.facts)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(f) for f in self.facts], indent=2))
