"""Immutable SQLite persistence for historical regime mapping artifacts."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any


_SCHEMA = """
CREATE TABLE IF NOT EXISTS historical_regime_mappings (
    mapping_id TEXT PRIMARY KEY,
    instrument_id TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    session_id TEXT NOT NULL,
    source_data_sha256 TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    created_at_utc TEXT NOT NULL
)
"""


class MappingConflictError(ValueError):
    """Raised when an existing immutable mapping ID has different content."""


class HistoricalRegimeStore:
    """Store immutable mapping artifacts in a caller-owned SQLite connection.

    The caller owns connection lifecycle and durability configuration. Writes
    use the connection's transaction context. Existing IDs are idempotent only
    when their canonical payload digest matches exactly; rows are never updated.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError("connection must be a sqlite3.Connection")
        self._connection = connection
        self._connection.execute(_SCHEMA)
        self._connection.commit()

    @staticmethod
    def _canonical_payload(mapping: dict[str, Any]) -> tuple[str, str]:
        payload = json.dumps(
            mapping, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return payload, digest

    def save(self, mapping: dict[str, Any]) -> bool:
        """Insert a mapping once; return False for an identical existing row."""
        if not isinstance(mapping, dict):
            raise TypeError("mapping must be a dictionary")
        mapping_id = mapping.get("mapping_id")
        if not isinstance(mapping_id, str) or not re.fullmatch(
            r"[0-9a-f]{64}", mapping_id
        ):
            raise ValueError("mapping_id must be a lowercase 64-character SHA-256")
        if mapping.get("research_only") is not True:
            raise ValueError("only research_only mapping artifacts may be stored")
        if mapping.get("persistence_status") != "not_persisted":
            raise ValueError("mapping must be an unpersisted artifact")
        required = (
            "instrument_id",
            "timeframe",
            "session_id",
            "source_data_sha256",
        )
        for field in required:
            if not isinstance(mapping.get(field), str) or not mapping[field]:
                raise ValueError(f"{field} must be a non-empty string")
        source_hash = mapping["source_data_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", source_hash):
            raise ValueError("source_data_sha256 must be a lowercase SHA-256")

        payload, payload_hash = self._canonical_payload(mapping)
        created_at = datetime.now(UTC).isoformat()
        values = (
            mapping_id,
            mapping["instrument_id"],
            mapping["timeframe"],
            mapping["session_id"],
            source_hash,
            payload,
            payload_hash,
            1,
            created_at,
        )
        with self._connection:
            existing = self._connection.execute(
                "SELECT payload_sha256 FROM historical_regime_mappings "
                "WHERE mapping_id = ?",
                (mapping_id,),
            ).fetchone()
            if existing is not None:
                if existing[0] != payload_hash:
                    raise MappingConflictError(
                        "mapping_id already exists with different canonical content"
                    )
                return False
            self._connection.execute(
                """
                INSERT INTO historical_regime_mappings (
                    mapping_id, instrument_id, timeframe, session_id,
                    source_data_sha256, payload_json, payload_sha256,
                    schema_version, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
        return True

    def load(self, mapping_id: str) -> dict[str, Any] | None:
        """Load and verify one immutable mapping; return None when absent."""
        if not isinstance(mapping_id, str) or not re.fullmatch(
            r"[0-9a-f]{64}", mapping_id
        ):
            raise ValueError("mapping_id must be a lowercase 64-character SHA-256")
        row = self._connection.execute(
            "SELECT payload_json, payload_sha256 "
            "FROM historical_regime_mappings WHERE mapping_id = ?",
            (mapping_id,),
        ).fetchone()
        if row is None:
            return None
        payload_json, expected_hash = row
        actual_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        if actual_hash != expected_hash:
            raise MappingConflictError("stored mapping payload digest mismatch")
        value = json.loads(payload_json)
        if value.get("mapping_id") != mapping_id:
            raise MappingConflictError("stored mapping ID does not match row key")
        return value

    def count(self) -> int:
        """Return the number of persisted mapping artifacts."""
        row = self._connection.execute(
            "SELECT COUNT(*) FROM historical_regime_mappings"
        ).fetchone()
        return int(row[0])
