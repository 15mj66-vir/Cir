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

    def __init__(
        self, path: str | Path | None = None, *, connection: sqlite3.Connection | None = None
    ) -> None:
        if (path is None) == (connection is None):
            raise GuardianNonceLedgerError("provide exactly one database path or shared connection")
        self._owns_connection = connection is None
        self._db = connection or sqlite3.connect(
            str(path), isolation_level=None, timeout=10, check_same_thread=False
        )
        if self._owns_connection:
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute("PRAGMA foreign_keys=ON")
        self._initialize_or_validate()

    def _initialize_or_validate(self) -> None:
        # Never take ownership of, or roll back, a transaction supplied by a caller.
        if self._db.in_transaction:
            raise GuardianNonceLedgerError(
                "nonce ledger initialization requires an idle SQLite connection"
            )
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
            expected = {
                "guardian_id": ("TEXT", 1, 1),
                "nonce": ("TEXT", 1, 2),
                "proposal_hash": ("TEXT", 1, 0),
                "consumed_at": ("TEXT", 1, 0),
            }
            actual = {
                row[1]: (
                    row[2].upper() if isinstance(row[2], str) else "",
                    row[3],
                    row[5],
                )
                for row in columns
            }
            if actual != expected:
                raise GuardianNonceLedgerError(
                    "Guardian nonce ledger schema is corrupt"
                )
            self._db.execute("COMMIT")
        except BaseException:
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
        if not isinstance(guardian_id, str) or not guardian_id.strip():
            raise GuardianNonceLedgerError("Guardian identity is required")
        if not isinstance(nonce, str) or len(nonce) < 16:
            raise GuardianNonceLedgerError("Guardian nonce is invalid")
        if (
            not isinstance(proposal_hash, str)
            or len(proposal_hash) != 64
            or any(c not in "0123456789abcdef" for c in proposal_hash)
        ):
            raise GuardianNonceLedgerError("proposal hash must be a lowercase SHA-256 digest")
        if consumed_at is not None and not isinstance(consumed_at, datetime):
            raise GuardianNonceLedgerError("nonce consumption time must be a datetime")
        stamp = consumed_at or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise GuardianNonceLedgerError("nonce consumption time must be timezone-aware")
        # A shared connection may already be inside PaperBroker's transaction.
        # The standalone API must reject nesting without rolling back caller work.
        if self._db.in_transaction:
            raise GuardianNonceLedgerError(
                "consume() requires an idle SQLite connection; "
                "use consume_in_transaction() inside a caller-owned transaction"
            )
        try:
            self._db.execute("BEGIN IMMEDIATE")
            self.consume_in_transaction(
                guardian_id, nonce, proposal_hash, consumed_at=stamp
            )
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def consume_in_transaction(
        self,
        guardian_id: str,
        nonce: str,
        proposal_hash: str,
        *,
        consumed_at: datetime | None = None,
    ) -> None:
        """Insert a nonce inside a caller-owned transaction.

        The caller must use this ledger's exact SQLite connection and commit or
        roll back the nonce together with the protected paper-state mutation.
        This method deliberately never begins, commits, or rolls back a transaction.
        """
        if not self._db.in_transaction:
            raise GuardianNonceLedgerError("an active caller-owned SQLite transaction is required")
        if not isinstance(guardian_id, str) or not guardian_id.strip():
            raise GuardianNonceLedgerError("Guardian identity is required")
        if not isinstance(nonce, str) or len(nonce) < 16:
            raise GuardianNonceLedgerError("Guardian nonce is invalid")
        if (
            not isinstance(proposal_hash, str)
            or len(proposal_hash) != 64
            or any(c not in "0123456789abcdef" for c in proposal_hash)
        ):
            raise GuardianNonceLedgerError("proposal hash must be a lowercase SHA-256 digest")
        if consumed_at is not None and not isinstance(consumed_at, datetime):
            raise GuardianNonceLedgerError("nonce consumption time must be a datetime")
        stamp = consumed_at or datetime.now(UTC)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise GuardianNonceLedgerError("nonce consumption time must be timezone-aware")
        try:
            self._db.execute(
                "INSERT INTO guardian_nonce "
                "(guardian_id, nonce, proposal_hash, consumed_at) VALUES (?, ?, ?, ?)",
                (guardian_id.strip(), nonce, proposal_hash, stamp.isoformat()),
            )
        except sqlite3.IntegrityError as exc:
            raise GuardianNonceReplayError("Risk Guardian nonce was already consumed") from exc

    def contains(self, guardian_id: str, nonce: str, proposal_hash: str) -> bool:
        """Return whether this exact binding has been consumed."""
        row = self._db.execute(
            "SELECT proposal_hash FROM guardian_nonce WHERE guardian_id=? AND nonce=?",
            (guardian_id, nonce),
        ).fetchone()
        return row is not None and row[0] == proposal_hash

    def close(self) -> None:
        if self._owns_connection:
            self._db.close()
