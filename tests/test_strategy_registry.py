import sqlite3

import pytest

from akhand_arth.strategy_registry import (
    EntityKind,
    EvidenceStage,
    Provenance,
    StrategyEntity,
    StrategyRegistry,
    seed_builtin_strategies,
)
from akhand_arth.strategy_registry import TestStatus as EvidenceStatus


def candidate(name="Trend Pullback", aliases=("TP",), **kwargs):
    definition = kwargs.pop(
        "definition", "Buy/sell pullback continuation under explicit trend conditions."
    )
    return StrategyEntity(
        kind=EntityKind.STRATEGY,
        name=name,
        definition=definition,
        aliases=aliases,
        provenance=(Provenance(source_type="internal", source_id="seed-001"),),
        markets=("NSE",),
        instruments=("equity", "index_future"),
        timeframes=("5m", "15m", "1h"),
        data_requirements=("OHLCV",),
        entry_exit_invalidation="Enter on confirmed resumption; invalidate beyond swing.",
        stop_target_rules="ATR-based stop; target is strategy-defined.",
        execution_assumptions="Paper execution with costs and slippage.",
        limitations=("Not a validated edge.",),
        **kwargs,
    )


def test_register_and_resolve_alias_with_provenance(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    entity_id = registry.register(candidate())
    assert registry.resolve(EntityKind.STRATEGY, " trend   pullback ") == entity_id
    assert registry.resolve(EntityKind.STRATEGY, "TP") == entity_id
    saved = registry.get(entity_id)
    assert saved["version"] == 1
    assert saved["entity"]["provenance"][0]["source_id"] == "seed-001"
    registry.close()


def test_same_entity_update_preserves_version_history(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    entity_id = registry.register(candidate())
    changed = candidate(definition="Revised definition with explicit confirmation.")
    assert registry.register(changed) == entity_id
    assert registry.get(entity_id)["version"] == 2
    count = registry._db.execute(
        "SELECT COUNT(*) FROM strategy_version WHERE entity_id=?", (entity_id,)
    ).fetchone()[0]
    assert count == 2
    registry.close()


def test_alias_collision_rolls_back_entire_registration(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    first = registry.register(candidate())
    second = candidate(name="Different Strategy", aliases=("TP",))
    with pytest.raises(ValueError, match="alias already belongs"):
        registry.register(second)
    assert registry.get(StrategyEntity.stable_id(EntityKind.STRATEGY, "Different Strategy")) is None
    assert registry.resolve(EntityKind.STRATEGY, "TP") == first
    registry.close()


def test_evidence_keeps_failed_and_blocked_visible(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    entity_id = registry.register(candidate())
    registry.record_evidence(
        entity_id, "run-fail-1", EvidenceStage.BACKTEST, EvidenceStatus.FAILED,
        metrics={"net_expectancy": -12.5}, note="Costs removed the apparent edge.",
    )
    registry.record_evidence(
        entity_id, "run-block-1", EvidenceStage.PAPER_FORWARD, EvidenceStatus.BLOCKED,
        note="No entitled paper feed for this instrument.",
    )
    results = registry.evidence(entity_id)
    assert [r["outcome"] for r in results] == ["failed", "blocked"]
    assert results[0]["metrics"]["net_expectancy"] == -12.5
    registry.close()


def test_one_research_run_can_record_evidence_for_multiple_candidates(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    first = registry.register(candidate(name="Candidate A", aliases=()))
    second = registry.register(candidate(name="Candidate B", aliases=()))
    registry.record_evidence(first, "batch-1", EvidenceStage.BACKTEST, EvidenceStatus.PASSED)
    registry.record_evidence(second, "batch-1", EvidenceStage.BACKTEST, EvidenceStatus.FAILED)
    assert registry.evidence(first)[0]["outcome"] == "passed"
    assert registry.evidence(second)[0]["outcome"] == "failed"
    registry.close()


def test_duplicate_evidence_for_same_candidate_stage_is_rejected(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    entity_id = registry.register(candidate())
    registry.record_evidence(entity_id, "run-1", EvidenceStage.RESEARCH, EvidenceStatus.NOT_TESTED)
    with pytest.raises(sqlite3.IntegrityError):
        registry.record_evidence(entity_id, "run-1", EvidenceStage.RESEARCH, EvidenceStatus.PASSED)
    registry.close()


def test_registry_has_no_fixed_catalogue_limit(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    ids = {
        registry.register(candidate(name=f"Candidate {i}", aliases=()))
        for i in range(250)
    }
    assert len(ids) == 250
    registry.close()

def test_builtin_strategy_seeds_are_idempotent_and_unvalidated(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    first = seed_builtin_strategies(registry)
    second = seed_builtin_strategies(registry)
    assert len(first) == 3
    assert second == first
    for entity_id in first:
        saved = registry.get(entity_id)
        assert saved["entity"]["test_status"] == "not_tested"
        assert saved["entity"]["provenance"][0]["source_type"] == "repository_seed"
    registry.close()


def test_schema_v1_evidence_migrates_to_multi_candidate_key(tmp_path):
    path = tmp_path / "registry.db"
    registry = StrategyRegistry(path)
    first = registry.register(candidate(name="Candidate A", aliases=()))
    registry.record_evidence(
        first, "legacy-run", EvidenceStage.BACKTEST, EvidenceStatus.PASSED,
        metrics={"net_expectancy": 1.25},
    )
    registry.close()

    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=OFF")
    db.execute("BEGIN IMMEDIATE")
    db.execute("ALTER TABLE strategy_evidence RENAME TO strategy_evidence_v2")
    db.execute(
        """CREATE TABLE strategy_evidence (
            run_id TEXT PRIMARY KEY,
            entity_id TEXT NOT NULL REFERENCES strategy_entity(entity_id),
            stage TEXT NOT NULL, outcome TEXT NOT NULL, metrics_json TEXT NOT NULL,
            note TEXT NOT NULL, created_at TEXT NOT NULL)"""
    )
    db.execute(
        """INSERT INTO strategy_evidence
           SELECT run_id, entity_id, stage, outcome, metrics_json, note, created_at
           FROM strategy_evidence_v2"""
    )
    db.execute("DROP TABLE strategy_evidence_v2")
    db.execute("PRAGMA user_version=1")
    db.execute("COMMIT")
    db.close()

    migrated = StrategyRegistry(path)
    second = migrated.register(candidate(name="Candidate B", aliases=()))
    migrated.record_evidence(
        second, "legacy-run", EvidenceStage.BACKTEST, EvidenceStatus.FAILED,
        metrics={"net_expectancy": -0.5},
    )
    assert migrated.evidence(first)[0]["outcome"] == "passed"
    assert migrated.evidence(second)[0]["outcome"] == "failed"
    assert migrated._db.execute("PRAGMA user_version").fetchone()[0] == 2
    migrated.close()


def test_candidate_requires_provenance():
    with pytest.raises(ValueError, match="at least 1 item"):
        StrategyEntity(
            kind=EntityKind.STRATEGY,
            name="Unattributed Candidate",
            definition="A candidate without a traceable source.",
        )


def test_blocked_candidate_requires_explanation():
    with pytest.raises(ValueError, match="blocked_reason"):
        candidate(test_status=EvidenceStatus.BLOCKED)
    blocked = candidate(
        test_status=EvidenceStatus.BLOCKED,
        blocked_reason="Required instrument data is not licensed.",
    )
    assert blocked.blocked_reason == "Required instrument data is not licensed."
