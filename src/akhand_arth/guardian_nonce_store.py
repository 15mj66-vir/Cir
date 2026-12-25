"""Durable one-time consumption of signed Risk Guardian verdict nonces.

This store is a paper-safety primitive. Callers must consume the nonce in the
same transaction boundary as the state change it authorizes; a standalone
consume followed by a separate order write is not an atomic order protocol.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
import re

_NONCE_RE = re.compile(r"^[A-Za-z0-9._~-]{16,128}$")
_DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
_SCHEMA_VERSION = 1


class GuardianNonceError(ValueError):
    """Nonce ledger cannot prove a fresh, correctly bound Guardian verdict."""


class GuardianNonceReplay(GuardianNonceError):
    """A Guardian nonce has already been consumed."""


class GuardianNonceStore:
    """SQLite-backed nonce ledger with serialized, durable one-time writes."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if str(self.path) == ":memory:":
            raise ValueError("guardian nonce ledger requires a durable file path")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS guardian_nonce_meta "
                    "(id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)"
                )
                row = db.execute(
                    "SELECT version FROM guardian_nonce_meta WHERE id = 1"
                ).fetchone()
                if row is None:
                    db.execute(
                        "INSERT INTO guardian_nonce_meta(id, version) VALUES (1, ?)",
                        (_SCHEMA_VERSION,),
                    )
                elif row[0] != _SCHEMA_VERSION:
                    raise GuardianNonceError("unsupported Guardian nonce ledger version")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS guardian_nonce_consumptions ("
                    "guardian_id TEXT NOT NULL, nonce TEXT NOT NULL, "
                    "proposal_hash TEXT NOT NULL, consumed_at TEXT NOT NULL, "
                    "PRIMARY KEY (guardian_id, nonce))"
                )
                db.execute("COMMIT")
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def consume(
        self,
        *,
        guardian_id: str,
        nonce: str,
        proposal_hash: str,
        consumed_at: datetime,
    ) -> None:
        """Atomically record one nonce; duplicates and invalid bindings fail closed."""
        if guardian_id != "independent-risk-guardian":
            raise GuardianNonceError("unexpected Guardian identity")
        if not _NONCE_RE.fullmatch(nonce):
            raise GuardianNonceError("Guardian nonce format is invalid")
        if not _DIGEST_RE.fullmatch(proposal_hash):
            raise GuardianNonceError("proposal digest is invalid")
        if consumed_at.tzinfo is None or consumed_at.utcoffset() is None:
            raise GuardianNonceError("nonce consumption time must be timezone-aware")
        timestamp = consumed_at.isoformat()
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT proposal_hash FROM guardian_nonce_consumptions "
                    "WHERE guardian_id = ? AND nonce = ?",
                    (guardian_id, nonce),
                ).fetchone()
                if row is not None:
                    raise GuardianNonceReplay("Guardian nonce has already been consumed")
                db.execute(
                    "INSERT INTO guardian_nonce_consumptions "
                    "(guardian_id, nonce, proposal_hash, consumed_at) VALUES (?, ?, ?, ?)",
                    (guardian_id, nonce, proposal_hash, timestamp),
                )
                db.execute("COMMIT")
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def contains(self, *, guardian_id: str, nonce: str) -> bool:
        """Read-only diagnostic; authorization must still use consume()."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT 1 FROM guardian_nonce_consumptions "
                "WHERE guardian_id = ? AND nonce = ?",
                (guardian_id, nonce),
            ).fetchone()
        return row is not None
