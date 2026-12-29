"""Open-ended, provenance-preserving strategy and setup registry.

The registry has no catalogue-size limit. Discovery is not evidence of edge:
test evidence and promotion stages are recorded separately.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import Field

from .contracts import Contract


class EntityKind(StrEnum):
    FAMILY = "family"
    STRATEGY = "strategy"
    VARIANT = "variant"
    SETUP = "setup"


class EvidenceStage(StrEnum):
    DISCOVERED = "discovered"
    DEFINED = "defined"
    RESEARCH = "research"
    BACKTEST = "backtest"
    INDEPENDENT_REVIEW = "independent_review"
    PAPER_FORWARD = "paper_forward"
    HUMAN_REVIEW = "human_review"


class TestStatus(StrEnum):
    NOT_TESTED = "not_tested"
    BLOCKED = "blocked"
    INCONCLUSIVE = "inconclusive"
    FAILED = "failed"
    PASSED = "passed"


class Provenance(Contract):
    source_type: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1, max_length=200)
    source_uri: str | None = Field(default=None, max_length=2000)
    note: str = Field(default="", max_length=2000)


class StrategyEntity(Contract):
    kind: EntityKind
    name: str = Field(min_length=1, max_length=200)
    definition: str = Field(min_length=1, max_length=10000)
    aliases: tuple[str, ...] = ()
    provenance: tuple[Provenance, ...] = ()
    markets: tuple[str, ...] = ()
    instruments: tuple[str, ...] = ()
    timeframes: tuple[str, ...] = ()
    data_requirements: tuple[str, ...] = ()
    entry_exit_invalidation: str = Field(default="", max_length=10000)
    stop_target_rules: str = Field(default="", max_length=5000)
    execution_assumptions: str = Field(default="", max_length=5000)
    limitations: tuple[str, ...] = ()
    test_status: TestStatus = TestStatus.NOT_TESTED
    blocked_reason: str | None = Field(default=None, max_length=2000)
    parent_id: str | None = None

    @classmethod
    def stable_id(cls, kind: EntityKind, name: str) -> str:
        normalized = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
        if not normalized:
            raise ValueError("name must contain letters or digits")
        digest = hashlib.sha256(f"{kind.value}:{normalized}".encode()).hexdigest()[:16]
        return f"{kind.value}-{digest}"


class StrategyRegistry:
    """SQLite registry with stable identities, aliases, provenance and versions."""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        try:
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.execute("PRAGMA synchronous=FULL")
            self._initialize()
        except BaseException:
            self._db.close()
            raise

    def _initialize(self) -> None:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            integrity = self._db.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise ValueError("strategy registry integrity check failed")
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, self.SCHEMA_VERSION):
                raise ValueError("unsupported strategy registry schema version")
            statements = [
                """CREATE TABLE IF NOT EXISTS strategy_entity (
                    entity_id TEXT PRIMARY KEY, kind TEXT NOT NULL, canonical_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    current_version INTEGER NOT NULL CHECK(current_version > 0),
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
                """CREATE TABLE IF NOT EXISTS strategy_alias (
                    kind TEXT NOT NULL, alias_key TEXT NOT NULL,
                    entity_id TEXT NOT NULL REFERENCES strategy_entity(entity_id),
                    PRIMARY KEY(kind, alias_key))""",
                """CREATE TABLE IF NOT EXISTS strategy_provenance (
                    entity_id TEXT NOT NULL REFERENCES strategy_entity(entity_id),
                    source_type TEXT NOT NULL, source_id TEXT NOT NULL, source_uri TEXT NOT NULL,
                    note TEXT NOT NULL, PRIMARY KEY(entity_id, source_type, source_id))""",
                """CREATE TABLE IF NOT EXISTS strategy_version (
                    entity_id TEXT NOT NULL REFERENCES strategy_entity(entity_id),
                    version INTEGER NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    PRIMARY KEY(entity_id, version))""",
                """CREATE TABLE IF NOT EXISTS strategy_evidence (
                    run_id TEXT PRIMARY KEY,
                    entity_id TEXT NOT NULL REFERENCES strategy_entity(entity_id),
                    stage TEXT NOT NULL, outcome TEXT NOT NULL, metrics_json TEXT NOT NULL,
                    note TEXT NOT NULL, created_at TEXT NOT NULL)""",
            ]
            for statement in statements:
                self._db.execute(statement)
            self._db.execute(f"PRAGMA user_version={self.SCHEMA_VERSION}")
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    @staticmethod
    def _alias_key(value: str) -> str:
        key = re.sub(r"\s+", " ", value.strip().casefold())
        if not key:
            raise ValueError("aliases cannot be blank")
        return key

    def register(self, entity: StrategyEntity) -> str:
        entity_id = StrategyEntity.stable_id(entity.kind, entity.name)
        now = datetime.now(UTC).isoformat()
        payload = entity.model_dump_json()
        alias_values = {entity.name, *entity.aliases}
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT current_version, payload_json FROM strategy_entity WHERE entity_id=?",
                (entity_id,),
            ).fetchone()
            if row is None:
                version = 1
                self._db.execute(
                    "INSERT INTO strategy_entity VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (entity_id, entity.kind.value, entity.name, payload, version, now, now),
                )
            else:
                version = row[0]
                if row[1] != payload:
                    version += 1
                    self._db.execute(
                        "UPDATE strategy_entity SET payload_json=?, "
                        "current_version=?, updated_at=? WHERE entity_id=?",
                        (payload, version, now, entity_id),
                    )
            self._db.execute(
                "INSERT OR IGNORE INTO strategy_version VALUES (?, ?, ?, ?)",
                (entity_id, version, payload, now),
            )
            for alias in alias_values:
                key = self._alias_key(alias)
                existing = self._db.execute(
                    "SELECT entity_id FROM strategy_alias WHERE kind=? AND alias_key=?",
                    (entity.kind.value, key),
                ).fetchone()
                if existing and existing[0] != entity_id:
                    raise ValueError(f"alias already belongs to another entity: {alias}")
                self._db.execute(
                    "INSERT OR IGNORE INTO strategy_alias VALUES (?, ?, ?)",
                    (entity.kind.value, key, entity_id),
                )
            for item in entity.provenance:
                self._db.execute(
                    "INSERT OR IGNORE INTO strategy_provenance VALUES (?, ?, ?, ?, ?)",
                    (entity_id, item.source_type, item.source_id, item.source_uri or "", item.note),
                )
            self._db.execute("COMMIT")
            return entity_id
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def resolve(self, kind: EntityKind, name_or_alias: str) -> str | None:
        if not isinstance(kind, EntityKind):
            raise ValueError("kind must be an EntityKind")
        if not isinstance(name_or_alias, str):
            raise ValueError("name_or_alias must be text")
        row = self._db.execute(
            "SELECT entity_id FROM strategy_alias WHERE kind=? AND alias_key=?",
            (kind.value, self._alias_key(name_or_alias)),
        ).fetchone()
        return row[0] if row else None

    def record_evidence(
        self,
        entity_id: str,
        run_id: str,
        stage: EvidenceStage,
        outcome: TestStatus,
        *,
        metrics: dict[str, Any] | None = None,
        note: str = "",
    ) -> None:
        if not isinstance(entity_id, str) or not entity_id.strip():
            raise ValueError("entity_id is required")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id is required")
        if not isinstance(stage, EvidenceStage):
            raise ValueError("stage must be an EvidenceStage")
        if not isinstance(outcome, TestStatus):
            raise ValueError("outcome must be a TestStatus")
        if metrics is not None and not isinstance(metrics, dict):
            raise ValueError("metrics must be a JSON object")
        if not isinstance(note, str):
            raise ValueError("note must be text")
        metrics_json = json.dumps(
            metrics if metrics is not None else {}, sort_keys=True, allow_nan=False
        )
        self._db.execute(
            "INSERT INTO strategy_evidence VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, entity_id, stage.value, outcome.value, metrics_json, note,
             datetime.now(UTC).isoformat()),
        )

    def list_evidence(
        self,
        entity_id: str,
        *,
        after: tuple[str, str] | None = None,
        stage: EvidenceStage | None = None,
        outcome: TestStatus | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return an ordered evidence page without imposing a history-size cap.

        The exclusive cursor is (created_at, run_id), matching the stable SQL
        ordering. Filters are applied before the cursor and page limit.
        """
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        if stage is not None and not isinstance(stage, EvidenceStage):
            raise ValueError("stage must be an EvidenceStage")
        if outcome is not None and not isinstance(outcome, TestStatus):
            raise ValueError("outcome must be a TestStatus")
        if after is not None and (
            not isinstance(after, tuple)
            or len(after) != 2
            or any(not isinstance(value, str) or not value for value in after)
        ):
            raise ValueError("evidence cursor requires two non-empty strings")
        clauses = ["entity_id=?"]
        parameters: list[Any] = [entity_id]
        if stage is not None:
            clauses.append("stage=?")
            parameters.append(stage.value)
        if outcome is not None:
            clauses.append("outcome=?")
            parameters.append(outcome.value)
        if after is not None:
            created_at, run_id = after
            if not created_at or not run_id:
                raise ValueError("evidence cursor requires created_at and run_id")
            clauses.append("(created_at>? OR (created_at=? AND run_id>?))")
            parameters.extend((created_at, created_at, run_id))
        rows = self._db.execute(
            "SELECT run_id, stage, outcome, metrics_json, note, created_at "
            "FROM strategy_evidence WHERE " + " AND ".join(clauses) +
            " ORDER BY created_at, run_id LIMIT ?",
            (*parameters, limit),
        ).fetchall()
        return [
            {"run_id": row[0], "stage": row[1], "outcome": row[2],
             "metrics": json.loads(row[3]), "note": row[4], "created_at": row[5]}
            for row in rows
        ]

    def get(self, entity_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT payload_json, current_version FROM strategy_entity WHERE entity_id=?",
            (entity_id,),
        ).fetchone()
        if row is None:
            return None
        return {"entity": json.loads(row[0]), "version": row[1]}

    def evidence(self, entity_id: str) -> list[dict[str, Any]]:
        rows = self._db.execute(
            "SELECT run_id, stage, outcome, metrics_json, note, created_at "
            "FROM strategy_evidence WHERE entity_id=? ORDER BY created_at, run_id",
            (entity_id,),
        ).fetchall()
        return [
            {"run_id": r[0], "stage": r[1], "outcome": r[2],
             "metrics": json.loads(r[3]), "note": r[4], "created_at": r[5]}
            for r in rows
        ]


    def list_entities(
        self,
        *,
        kind: EntityKind | None = None,
        after_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return a deterministic page; the registry itself has no catalogue-size cap.

        after_id is an exclusive keyset cursor. Callers can keep requesting pages
        until an empty page is returned; the page-size bound is not a total-result cap.
        """
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        if kind is not None and not isinstance(kind, EntityKind):
            raise ValueError("kind must be an EntityKind")
        if after_id is not None and (
            not isinstance(after_id, str) or not after_id
        ):
            raise ValueError("after_id must be a non-empty string")
        clauses: list[str] = []
        parameters: list[Any] = []
        if kind is not None:
            clauses.append("kind=?")
            parameters.append(kind.value)
        if after_id is not None:
            clauses.append("entity_id>?")
            parameters.append(after_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._db.execute(
            "SELECT entity_id, payload_json, current_version "
            "FROM strategy_entity" + where + " ORDER BY entity_id LIMIT ?",
            (*parameters, limit),
        ).fetchall()
        return [
            {"entity_id": row[0], "entity": json.loads(row[1]), "version": row[2]}
            for row in rows
        ]

    def __enter__(self) -> StrategyRegistry:
        """Return this registry for deterministic context-managed ownership."""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Close the SQLite connection on normal and exceptional exits."""
        self.close()

    def close(self) -> None:
        self._db.close()


def seed_builtin_strategies(registry: StrategyRegistry) -> tuple[str, ...]:
    """Import the existing benchmark rule catalogue without claiming validated edge."""
    from .strategies import library

    ids: list[str] = []
    for name, factory in library().items():
        strategy = factory()
        entity = StrategyEntity(
            kind=EntityKind.STRATEGY,
            name=strategy.name,
            definition=(
                f"Built-in benchmark rule '{strategy.name}' version {strategy.version}; "
                "registered as a research hypothesis, not a proven profitable strategy."
            ),
            aliases=(name,),
            provenance=(
                Provenance(
                    source_type="repository_seed",
                    source_id=f"strategies.py:{strategy.name}:{strategy.version}",
                    note="Imported from the existing benchmark strategy library.",
                ),
            ),
            markets=("NSE", "BSE", "MCX"),
            instruments=("equity", "index", "futures", "options", "commodity"),
            timeframes=("1m", "5m", "15m", "1h", "daily"),
            data_requirements=("OHLCV", "volume"),
            entry_exit_invalidation=(
                "See the versioned benchmark rule implementation; signal is advisory only."
            ),
            stop_target_rules=(
                f"Rule emits stop distance using configured ATR multiple; "
                f"lookback={strategy.lookback}."
            ),
            execution_assumptions="Paper-only research; apply instrument costs and slippage.",
            limitations=(
                "Seed hypothesis only; no validated out-of-sample edge is implied.",
                "Institutional participation cannot be inferred from OHLCV volume alone.",
            ),
            test_status=TestStatus.NOT_TESTED,
        )
        ids.append(registry.register(entity))
    return tuple(ids)
