"""Immutable, versioned registry for paper strategy definitions."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StrategyPromotionEvidence:
    validation_passed: bool
    sample_count: int
    minimum_sample_count: int
    approval_id: str
    approved_by: str
    evidence_sha256: str


@dataclass(frozen=True)
class StrategyVersion:
    strategy_id: str
    version: int
    family: str
    name: str
    definition: dict[str, Any]
    definition_sha256: str
    status: str
    created_at_utc: str


class StrategyRegistry:
    """Persist append-only strategy versions and explicit lifecycle states."""

    _STATUSES = {"DRAFT", "ACTIVE", "RETIRED"}

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS strategy_registry (
                    strategy_id TEXT PRIMARY KEY,
                    family TEXT NOT NULL,
                    name TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS strategy_versions (
                    strategy_id TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version > 0),
                    definition_json TEXT NOT NULL,
                    definition_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('DRAFT', 'ACTIVE', 'RETIRED')),
                    created_at_utc TEXT NOT NULL,
                    PRIMARY KEY(strategy_id, version),
                    FOREIGN KEY(strategy_id) REFERENCES strategy_registry(strategy_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS strategy_promotions (
                    approval_id TEXT PRIMARY KEY,
                    strategy_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    definition_sha256 TEXT NOT NULL,
                    sample_count INTEGER NOT NULL CHECK(sample_count >= 0),
                    minimum_sample_count INTEGER NOT NULL
                        CHECK(minimum_sample_count > 0),
                    evidence_sha256 TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    approved_at_utc TEXT NOT NULL,
                    FOREIGN KEY(strategy_id, version)
                        REFERENCES strategy_versions(strategy_id, version)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS strategy_version_events (
                    event_id TEXT PRIMARY KEY,
                    strategy_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    occurred_at_utc TEXT NOT NULL,
                    FOREIGN KEY(strategy_id, version)
                        REFERENCES strategy_versions(strategy_id, version)
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @staticmethod
    def _canonical_definition(definition: dict[str, Any]) -> tuple[str, str]:
        if not isinstance(definition, dict) or not definition:
            raise ValueError("strategy definition must be a non-empty object")
        try:
            serialized = json.dumps(
                definition, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "strategy definition must contain finite JSON values"
            ) from exc
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return serialized, digest

    @staticmethod
    def _timestamp(value: datetime | None = None) -> str:
        value = value or datetime.now(UTC)
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("registry timestamp must be timezone-aware")
        return value.astimezone(UTC).isoformat()

    def create_strategy(
        self,
        *,
        strategy_id: str,
        family: str,
        name: str,
        definition: dict[str, Any],
        created_at: datetime | None = None,
    ) -> StrategyVersion:
        """Create version 1 as DRAFT; duplicate IDs are never overwritten."""
        if not all(isinstance(item, str) and item.strip() for item in
                   (strategy_id, family, name)):
            raise ValueError("strategy ID, family and name cannot be blank")
        serialized, digest = self._canonical_definition(definition)
        timestamp = self._timestamp(created_at)
        with self._connect() as db:
            try:
                db.execute(
                    "INSERT INTO strategy_registry VALUES (?, ?, ?, ?)",
                    (strategy_id, family, name, timestamp),
                )
                db.execute(
                    """INSERT INTO strategy_versions
                    VALUES (?, 1, ?, ?, 'DRAFT', ?)""",
                    (strategy_id, serialized, digest, timestamp),
                )
                db.execute(
                    """INSERT INTO strategy_version_events
                    VALUES (?, ?, 1, 'CREATED', NULL, 'DRAFT', ?)""",
                    (f"{strategy_id}:1:CREATED", strategy_id, timestamp),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("strategy ID already exists") from exc
        return self.get_version(strategy_id, 1)

    def add_version(
        self,
        *,
        strategy_id: str,
        definition: dict[str, Any],
        created_at: datetime | None = None,
    ) -> StrategyVersion:
        """Append a new DRAFT version; existing definitions are immutable."""
        serialized, digest = self._canonical_definition(definition)
        timestamp = self._timestamp(created_at)
        with self._connect() as db:
            exists = db.execute(
                "SELECT 1 FROM strategy_registry WHERE strategy_id = ?",
                (strategy_id,),
            ).fetchone()
            if exists is None:
                raise ValueError("unknown strategy ID")
            latest = db.execute(
                "SELECT MAX(version) FROM strategy_versions WHERE strategy_id = ?",
                (strategy_id,),
            ).fetchone()[0]
            version = int(latest) + 1
            db.execute(
                """INSERT INTO strategy_versions
                VALUES (?, ?, ?, ?, 'DRAFT', ?)""",
                (strategy_id, version, serialized, digest, timestamp),
            )
            db.execute(
                """INSERT INTO strategy_version_events
                VALUES (?, ?, ?, 'VERSION_CREATED', NULL, 'DRAFT', ?)""",
                (
                    f"{strategy_id}:{version}:VERSION_CREATED",
                    strategy_id,
                    version,
                    timestamp,
                ),
            )
        return self.get_version(strategy_id, version)

    def set_status(
        self,
        *,
        strategy_id: str,
        version: int,
        status: str,
        occurred_at: datetime | None = None,
    ) -> StrategyVersion:
        """Change lifecycle state while retaining an append-only event record."""
        if status not in self._STATUSES:
            raise ValueError("strategy status must be DRAFT, ACTIVE or RETIRED")
        if status == "ACTIVE":
            raise ValueError(
                "direct activation is disabled; use promote_to_active with evidence"
            )
        timestamp = self._timestamp(occurred_at)
        with self._connect() as db:
            row = db.execute(
                """SELECT status FROM strategy_versions
                WHERE strategy_id = ? AND version = ?""",
                (strategy_id, version),
            ).fetchone()
            if row is None:
                raise ValueError("unknown strategy version")
            previous = str(row["status"])
            if previous == "RETIRED" and status != "RETIRED":
                raise ValueError("retired strategy versions cannot be reactivated")
            if previous != status:
                if status == "ACTIVE":
                    active_rows = db.execute(
                        """SELECT version FROM strategy_versions
                        WHERE strategy_id = ? AND status = 'ACTIVE'""",
                        (strategy_id,),
                    ).fetchall()
                    for active_row in active_rows:
                        old_version = int(active_row["version"])
                        db.execute(
                            """UPDATE strategy_versions SET status = 'RETIRED'
                            WHERE strategy_id = ? AND version = ?""",
                            (strategy_id, old_version),
                        )
                        db.execute(
                            """INSERT INTO strategy_version_events
                            VALUES (?, ?, ?, 'STATUS_ACTIVE_TO_RETIRED',
                            'ACTIVE', 'RETIRED', ?)""",
                            (
                                f"{strategy_id}:{old_version}:"
                                f"STATUS_ACTIVE_TO_RETIRED:{timestamp}",
                                strategy_id,
                                old_version,
                                timestamp,
                            ),
                        )
                db.execute(
                    """UPDATE strategy_versions SET status = ?
                    WHERE strategy_id = ? AND version = ?""",
                    (status, strategy_id, version),
                )
                event_type = f"STATUS_{previous}_TO_{status}"
                db.execute(
                    """INSERT INTO strategy_version_events
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        f"{strategy_id}:{version}:{event_type}:{timestamp}",
                        strategy_id, version, event_type, previous, status, timestamp,
                    ),
                )
        return self.get_version(strategy_id, version)


    def promote_to_active(
        self,
        *,
        strategy_id: str,
        version: int,
        evidence: StrategyPromotionEvidence,
        approved_at: datetime | None = None,
    ) -> StrategyVersion:
        """Promote a draft only with passing, sampled, attributable evidence."""
        if not isinstance(evidence, StrategyPromotionEvidence):
            raise ValueError("typed strategy promotion evidence is required")
        if evidence.validation_passed is not True:
            raise ValueError("strategy promotion requires passing validation")
        if (
            isinstance(evidence.sample_count, bool)
            or not isinstance(evidence.sample_count, int)
            or isinstance(evidence.minimum_sample_count, bool)
            or not isinstance(evidence.minimum_sample_count, int)
            or evidence.minimum_sample_count < 30
            or evidence.sample_count < evidence.minimum_sample_count
        ):
            raise ValueError("strategy promotion sample threshold not met")
        if (
            not isinstance(evidence.approval_id, str)
            or not evidence.approval_id.strip()
            or not isinstance(evidence.approved_by, str)
            or not evidence.approved_by.strip()
        ):
            raise ValueError("promotion approval identity cannot be blank")
        if (
            len(evidence.evidence_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in evidence.evidence_sha256)
        ):
            raise ValueError(
                "promotion evidence SHA-256 must be 64 lowercase hex chars"
            )
        timestamp = self._timestamp(approved_at)
        current = self.get_version(strategy_id, version)
        with self._connect() as db:
            row = db.execute(
                """SELECT status, definition_sha256 FROM strategy_versions
                WHERE strategy_id = ? AND version = ?""",
                (strategy_id, version),
            ).fetchone()
            if row is None:
                raise ValueError("unknown strategy version")
            if row["status"] != "DRAFT":
                raise ValueError("only DRAFT strategy versions can be promoted")
            if row["definition_sha256"] != current.definition_sha256:
                raise ValueError("strategy definition changed during promotion")
            try:
                db.execute(
                    """INSERT INTO strategy_promotions
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        evidence.approval_id, strategy_id, version,
                        current.definition_sha256, evidence.sample_count,
                        evidence.minimum_sample_count, evidence.evidence_sha256,
                        evidence.approved_by, timestamp,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("promotion approval ID has already been used") from exc
            active_rows = db.execute(
                """SELECT version FROM strategy_versions
                WHERE strategy_id = ? AND status = 'ACTIVE'""",
                (strategy_id,),
            ).fetchall()
            for active_row in active_rows:
                old_version = int(active_row["version"])
                db.execute(
                    """UPDATE strategy_versions SET status = 'RETIRED'
                    WHERE strategy_id = ? AND version = ?""",
                    (strategy_id, old_version),
                )
                db.execute(
                    """INSERT INTO strategy_version_events
                    VALUES (?, ?, ?, 'STATUS_ACTIVE_TO_RETIRED',
                    'ACTIVE', 'RETIRED', ?)""",
                    (
                        f"{strategy_id}:{old_version}:"
                        f"STATUS_ACTIVE_TO_RETIRED:{timestamp}",
                        strategy_id, old_version, timestamp,
                    ),
                )
            db.execute(
                """UPDATE strategy_versions SET status = 'ACTIVE'
                WHERE strategy_id = ? AND version = ?""",
                (strategy_id, version),
            )
            db.execute(
                """INSERT INTO strategy_version_events
                VALUES (?, ?, ?, 'PROMOTED_TO_ACTIVE', 'DRAFT', 'ACTIVE', ?)""",
                (
                    f"{strategy_id}:{version}:PROMOTED_TO_ACTIVE:{timestamp}",
                    strategy_id, version, timestamp,
                ),
            )
        return self.get_version(strategy_id, version)

    def promotion_records(self, strategy_id: str) -> tuple[dict[str, object], ...]:
        """Return immutable promotion evidence records for audit."""
        with self._connect() as db:
            rows = db.execute(
                """SELECT approval_id, strategy_id, version, definition_sha256,
                sample_count, minimum_sample_count, evidence_sha256, approved_by,
                approved_at_utc FROM strategy_promotions
                WHERE strategy_id = ? ORDER BY approved_at_utc, approval_id""",
                (strategy_id,),
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def get_version(self, strategy_id: str, version: int) -> StrategyVersion:
        with self._connect() as db:
            row = db.execute(
                """SELECT r.family, r.name, v.version, v.definition_json,
                v.definition_sha256, v.status, v.created_at_utc
                FROM strategy_registry r JOIN strategy_versions v
                USING(strategy_id) WHERE r.strategy_id = ? AND v.version = ?""",
                (strategy_id, version),
            ).fetchone()
        if row is None:
            raise ValueError("unknown strategy version")
        definition = json.loads(row["definition_json"])
        canonical_json, computed_digest = self._canonical_definition(definition)
        if (
            canonical_json != row["definition_json"]
            or computed_digest != row["definition_sha256"]
        ):
            raise ValueError(
                "strategy version integrity check failed: "
                "definition fingerprint mismatch"
            )
        return StrategyVersion(
            strategy_id=strategy_id,
            version=row["version"],
            family=row["family"],
            name=row["name"],
            definition=definition,
            definition_sha256=row["definition_sha256"],
            status=row["status"],
            created_at_utc=row["created_at_utc"],
        )

    def list_versions(self, strategy_id: str) -> tuple[StrategyVersion, ...]:
        with self._connect() as db:
            versions = db.execute(
                """SELECT version FROM strategy_versions
                WHERE strategy_id = ? ORDER BY version""",
                (strategy_id,),
            ).fetchall()
        if not versions:
            raise ValueError("unknown strategy ID or no versions")
        return tuple(
            self.get_version(strategy_id, row["version"]) for row in versions
        )

    def events(self, strategy_id: str) -> tuple[dict[str, object], ...]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT event_id, strategy_id, version, event_type,
                previous_status, new_status, occurred_at_utc
                FROM strategy_version_events WHERE strategy_id = ?
                ORDER BY occurred_at_utc, event_id""",
                (strategy_id,),
            ).fetchall()
        return tuple(dict(row) for row in rows)
