"""Durable one-time Risk Guardian nonce ledger.

This module provides an atomic SQLite primitive. Callers must invoke
consume() in the same transaction boundary as the paper order-state mutation,
or use a reservation/commit protocol; using it after order submission is unsafe.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path


class GuardianNonceLedgerError(ValueError):
    """The Guardian nonce could not be safely consumed."""


class GuardianNonceReplayError(GuardianNonceLedgerError):
    """A Guardian nonce has already been consumed."""


class GuardianNonceLedger:
    """Fail-closed, restart-safe nonce ledger scoped to a Guardian identity."""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(
            str(path), isolation_level=None, timeout=10, check_same_thread=False
        )
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._initialize_or_validate()

    def _initialize_or_validate(self) -> None:
        try:
            self._db.execute("BEGIN IMMEDIATE")
            integrity = self._db.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise GuardianNonceLedgerError("Guardian nonce database integrity check failed")
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                self._db.execute(
                    """CREATE TABLE IF NOT EXISTS guardian_nonce (
                        guardian_id TEXT NOT NULL,
                        nonce TEXT NOT NULL,
                        proposal_hash TEXT NOT NULL,
                        consumed_at TEXT NOT NULL,
                        PRIMARY KEY (guardian_id, nonce)
                    )"""
                )
                self._db.execute(f"PRAGMA user_version={self.SCHEMA_VERSION}")
            elif version != self.SCHEMA_VERSION:
                raise GuardianNonceLedgerError("unsupported Guardian nonce ledger schema version")
            columns = self._db.execute("PRAGMA table_info(guardian_nonce)").fetchall()
            names = {row[1] for row in columns}
            if names != {"guardian_id", "nonce", "proposal_hash", "consumed_at"}:
                raise GuardianNonceLedgerError("Guardian nonce ledger schema is corrupt")
            self._db.execute("COMMIT")
        except Exception:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def consume(
        self,
        guardian_id: str,
        nonce: str,
        proposal_hash: str,
        *,
        consumed_at: datetime | None = None,
    ) -> None:
        """Atomically consume a nonce once, bound to its Guardian and proposal.

        Duplicate use is rejected even after process restart. A reused nonce
        with a different proposal is also rejected, not rebound.
        """
        if not guardian_id or not guardian_id.strip():
            raise GuardianNonceLedgerError("Guardian identity is required")
        if not nonce or len(nonce) < 16:
            raise GuardianNonceLedgerError("Guardian nonce is invalid")
        if (
            not isinstance(proposal_hash, str)
            or len(proposal_hash) != 64
            or any(c not in "0123456789abcdef" for c in proposal_hash)
        ):
            raise GuardianNonceLedgerError("proposal hash must be a lowercase SHA-256 digest")
        stamp = consumed_at or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise GuardianNonceLedgerError("nonce consumption time must be timezone-aware")
        try:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute(
                "INSERT INTO guardian_nonce "
                "(guardian_id, nonce, proposal_hash, consumed_at) VALUES (?, ?, ?, ?)",
                (guardian_id.strip(), nonce, proposal_hash, stamp.isoformat()),
            )
            self._db.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise GuardianNonceReplayError("Risk Guardian nonce was already consumed") from exc
        except Exception:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def contains(self, guardian_id: str, nonce: str, proposal_hash: str) -> bool:
        """Return whether this exact binding has been consumed."""
        row = self._db.execute(
            "SELECT proposal_hash FROM guardian_nonce WHERE guardian_id=? AND nonce=?",
            (guardian_id, nonce),
        ).fetchone()
        return row is not None and row[0] == proposal_hash

    def close(self) -> None:
        self._db.close()
