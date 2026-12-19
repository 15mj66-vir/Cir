"""SQLite storage for paper-trading state, so a restart never forgets a position or kill.

Not safe for concurrent calls: the caller holds a lock (see `api.py`).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class SqliteStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK (id = 1), body TEXT)"
        )

    def load(self) -> dict[str, Any] | None:
        row = self._db.execute("SELECT body FROM state WHERE id = 1").fetchone()
        return json.loads(row[0]) if row else None

    def save(self, state: dict[str, Any]) -> None:
        body = json.dumps(state, allow_nan=False)
        self._db.execute("INSERT OR REPLACE INTO state VALUES (1, ?)", (body,))

    def close(self) -> None:
        self._db.close()
