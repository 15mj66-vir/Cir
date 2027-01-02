"""Independent durable emergency kill latch for paper execution.

Provision the database explicitly before runtime. Opening a missing path must
never create a fresh, untripped latch and accidentally clear a prior kill.
This is not a substitute for an external hardware or broker-side kill control.
"""
from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path
from threading import RLock


class EmergencyKillLatch:
    """Persist a single fail-closed kill state in a dedicated SQLite database."""

    _SCHEMA = """
        CREATE TABLE emergency_kill_latch (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            tripped INTEGER NOT NULL CHECK (tripped IN (0, 1)),
            actor TEXT NOT NULL,
            reason TEXT NOT NULL,
            generation INTEGER NOT NULL DEFAULT 0 CHECK (generation >= 0),
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        try:
            metadata = self.path.lstat()
        except FileNotFoundError:
            raise FileNotFoundError(
                "emergency kill latch database is not provisioned"
            ) from None
        if not stat.S_ISREG(metadata.st_mode):
            raise RuntimeError("emergency kill latch path must be a regular file")
        self._lock = RLock()
        # Path.as_uri percent-encodes ?, # and other URI-significant characters.
        uri = f"{self.path.resolve().as_uri()}?mode=rw"
        self._db = sqlite3.connect(
            uri, uri=True, isolation_level=None, check_same_thread=False, timeout=5.0
        )
        try:
            self._db.execute("PRAGMA busy_timeout=5000")
            self._db.execute("PRAGMA synchronous=FULL")
            # Do not change journal mode during runtime open: concurrent legacy
            # openers can race while SQLite upgrades the journal and fail with
            # SQLITE_BUSY before the serialized BEGIN IMMEDIATE migration.
            # Explicit provisioning already configures WAL for newly created DBs.
            existing = self._db.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type='table' AND name='emergency_kill_latch'"
            ).fetchone()
            if existing is None:
                raise RuntimeError("emergency kill latch schema is missing")
            # Serialize legacy-schema migration across independent connections.
            # Re-read the schema only after acquiring the write reservation so a
            # second opener cannot race into a duplicate-column ALTER TABLE.
            self._db.execute("BEGIN IMMEDIATE")
            try:
                columns = {
                    row[1]
                    for row in self._db.execute(
                        "PRAGMA table_info(emergency_kill_latch)"
                    ).fetchall()
                }
                if "generation" not in columns:
                    self._db.execute(
                        "ALTER TABLE emergency_kill_latch "
                        "ADD COLUMN generation INTEGER NOT NULL DEFAULT 0 "
                        "CHECK (generation >= 0)"
                    )
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise
        except BaseException:
            self._db.close()
            raise

    @classmethod
    def provision(cls, path: str | Path) -> EmergencyKillLatch:
        """Create a private new latch database; refuse to overwrite an existing path."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        flags |= getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(target, flags, 0o600)
        created = os.fstat(descriptor)
        os.close(descriptor)
        db = None
        try:
            db = sqlite3.connect(target)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute(cls._SCHEMA)
            db.execute(
                "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
                "VALUES(1,0,'provisioner','initialised')"
            )
            db.commit()
        except BaseException:
            if db is not None:
                db.close()
            try:
                current = os.stat(target, follow_symlinks=False)
                if (
                    stat.S_ISREG(current.st_mode)
                    and (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino)
                ):
                    os.unlink(target)
            except FileNotFoundError:
                pass
            raise
        else:
            db.close()
        return cls(target)

    @property
    def generation(self) -> int:
        """Return the durable monotonic generation used to fence stale resumes."""
        with self._lock:
            row = self._db.execute(
                "SELECT generation FROM emergency_kill_latch WHERE id=1"
            ).fetchone()
            if row is None or type(row[0]) is not int or row[0] < 0:
                raise RuntimeError("emergency kill latch generation is corrupt")
            return row[0]

    @property
    def tripped(self) -> bool:
        with self._lock:
            integrity = self._db.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError("emergency kill latch integrity check failed")
            row = self._db.execute(
                "SELECT tripped FROM emergency_kill_latch WHERE id=1"
            ).fetchone()
            if row is None:
                raise RuntimeError("emergency kill latch record is missing")
            if type(row[0]) is not int or row[0] not in (0, 1):
                raise RuntimeError("emergency kill latch value is corrupt")
            return bool(row[0])

    def trip(self, actor: str, reason: str) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("kill actor is required")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("kill reason is required")
        with self._lock:
            cursor = self._db.execute(
                "UPDATE emergency_kill_latch SET tripped=1, actor=?, reason=?, "
                "generation=generation+1, "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=1",
                (actor, reason),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("emergency kill latch record is missing")

    def reset(self, actor: str, expected_generation: int | None = None) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("resume actor is required")
        if expected_generation is not None and (
            type(expected_generation) is not int or expected_generation < 0
        ):
            raise ValueError("expected_generation must be a non-negative integer")
        with self._lock:
            cursor = self._db.execute(
                "UPDATE emergency_kill_latch SET tripped=0, actor=?, reason='explicit resume', "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE id=1 AND tripped=1 AND (? IS NULL OR generation=?)",
                (actor, expected_generation, expected_generation),
            )
            if cursor.rowcount != 1:
                if expected_generation is not None:
                    raise RuntimeError(
                        "emergency kill latch generation changed; stale resume rejected"
                    )
                raise RuntimeError("emergency kill latch record is missing")

    def close(self) -> None:
        with self._lock:
            self._db.close()
