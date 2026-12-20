"""Immutable SQLite-backed research artifacts with content fingerprints."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from .contracts import Contract


class ResearchArtifact(Contract):
    artifact_id: str = Field(min_length=1, max_length=180)
    correlation_id: str = Field(min_length=1, max_length=128)
    department_id: str = Field(min_length=1, max_length=80)
    schema_version: Literal[1] = 1
    source_refs: list[str] = Field(default_factory=list, max_length=100)
    created_at: datetime
    payload: dict[str, Any]


class ResearchArtifactStore:
    """Single-host append-only artifact store; duplicate IDs must be identical."""

    def __init__(self, database: str | Path) -> None:
        self._database = str(database)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA synchronous = FULL")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS research_artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    correlation_id TEXT NOT NULL,
                    department_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    body_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_research_artifacts_correlation "
                "ON research_artifacts(correlation_id, created_at, artifact_id)"
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self._database, isolation_level=None, timeout=5.0)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 5000")
        db.execute("PRAGMA synchronous = FULL")
        return db

    @staticmethod
    def _canonical(artifact: ResearchArtifact) -> tuple[str, str]:
        body = json.dumps(
            artifact.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return body, hashlib.sha256(body.encode("utf-8")).hexdigest()

    def put(self, artifact: ResearchArtifact) -> bool:
        """Insert once; return False for an identical retry, reject changed content."""
        if not isinstance(artifact, ResearchArtifact):
            raise TypeError("artifact must be a ResearchArtifact")
        if artifact.created_at.tzinfo is None or artifact.created_at.utcoffset() is None:
            raise ValueError("artifact timestamp must be timezone-aware")
        body, digest = self._canonical(artifact)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT content_hash FROM research_artifacts WHERE artifact_id = ?",
                (artifact.artifact_id,),
            ).fetchone()
            if previous is not None:
                if previous["content_hash"] != digest:
                    db.rollback()
                    raise ValueError("artifact ID reused with different content")
                db.commit()
                return False
            db.execute(
                """
                INSERT INTO research_artifacts
                    (
                        artifact_id, correlation_id, department_id,
                        content_hash, body_json, created_at
                    )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact.artifact_id,
                    artifact.correlation_id,
                    artifact.department_id,
                    digest,
                    body,
                    artifact.created_at.astimezone(UTC).isoformat(),
                ),
            )
            db.commit()
        return True

    def get(
        self, artifact_id: str, *, department_id: str | None = None
    ) -> ResearchArtifact | None:
        with closing(self._connect()) as db:
            if department_id is None:
                row = db.execute(
                    "SELECT body_json, content_hash FROM research_artifacts WHERE artifact_id = ?",
                    (artifact_id,),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT body_json, content_hash FROM research_artifacts "
                    "WHERE artifact_id = ? AND department_id = ?",
                    (artifact_id, department_id),
                ).fetchone()
        if row is None:
            return None
        artifact = ResearchArtifact.model_validate_json(row["body_json"])
        _, digest = self._canonical(artifact)
        if digest != row["content_hash"]:
            raise ValueError("research artifact integrity check failed")
        return artifact

    def list_correlation(
        self, correlation_id: str, *, department_id: str | None = None
    ) -> list[ResearchArtifact]:
        with closing(self._connect()) as db:
            if department_id is None:
                rows = db.execute(
                    "SELECT artifact_id FROM research_artifacts "
                    "WHERE correlation_id = ? ORDER BY created_at, artifact_id",
                    (correlation_id,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT artifact_id FROM research_artifacts "
                    "WHERE correlation_id = ? AND department_id = ? "
                    "ORDER BY created_at, artifact_id",
                    (correlation_id, department_id),
                ).fetchall()
        artifacts = [
            self.get(row["artifact_id"], department_id=department_id) for row in rows
        ]
        return [item for item in artifacts if item is not None]
