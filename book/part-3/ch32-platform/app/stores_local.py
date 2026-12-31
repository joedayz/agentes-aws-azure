"""Local storage for the platform: SQLite and a JSON-lines audit file. Cloud adapters implement the same methods."""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

from agentlab.durable import ApprovalStore, Journal, Ledger
from agentlab.security import AuditLog


class SessionStore:
    """Conversation memory per session: the last turns as (role, text), never tool payloads."""

    def __init__(self, path: Path, max_turns: int = 3):
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.execute("CREATE TABLE IF NOT EXISTS turns (session TEXT, seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                          "user_text TEXT, answer TEXT)")
        self.max_turns = max_turns
        self._lock = threading.Lock()

    def append(self, session: str, user_text: str, answer: str) -> None:
        with self._lock:
            self.conn.execute("INSERT INTO turns (session, user_text, answer) VALUES (?, ?, ?)", (session, user_text, answer))

    def history(self, session: str) -> list[tuple[str, str]]:
        rows = self.conn.execute("SELECT user_text, answer FROM turns WHERE session = ? ORDER BY seq DESC LIMIT ?",
                                 (session, self.max_turns)).fetchall()
        out = []
        for user_text, answer in reversed(rows):
            out += [("user", user_text), ("assistant", answer)]
        return out

    def forget(self, session: str) -> int:
        return self.conn.execute("DELETE FROM turns WHERE session = ?", (session,)).rowcount


@dataclass
class LocalStores:
    journal: Journal
    approvals: ApprovalStore
    ledger: Ledger
    audit: AuditLog
    sessions: SessionStore

    @classmethod
    def at(cls, folder: Path) -> "LocalStores":
        folder.mkdir(parents=True, exist_ok=True)
        return cls(Journal(folder / "journal.db"), ApprovalStore(folder / "approvals.db"), Ledger(folder / "ledger.db"),
                   AuditLog(folder / "audit.jsonl"), SessionStore(folder / "sessions.db"))
