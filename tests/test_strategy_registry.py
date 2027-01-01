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
    second_id = StrategyEntity.stable_id(EntityKind.STRATEGY, "Different Strategy")
    assert registry.get(second_id) is None
    assert registry.resolve(EntityKind.STRATEGY, "TP") == first
    assert registry._db.execute(
        "SELECT COUNT(*) FROM strategy_version WHERE entity_id=?", (second_id,)
    ).fetchone()[0] == 0
    assert registry._db.execute(
        "SELECT COUNT(*) FROM strategy_provenance WHERE entity_id=?", (second_id,)
    ).fetchone()[0] == 0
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


def test_duplicate_evidence_run_id_is_rejected(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    entity_id = registry.register(candidate())
    registry.record_evidence(entity_id, "run-1", EvidenceStage.RESEARCH, EvidenceStatus.NOT_TESTED)
    with pytest.raises(sqlite3.IntegrityError):
        registry.record_evidence(entity_id, "run-1", EvidenceStage.BACKTEST, EvidenceStatus.PASSED)
    saved = registry.list_evidence(entity_id)
    assert len(saved) == 1
    assert saved[0]["run_id"] == "run-1"
    assert saved[0]["stage"] == EvidenceStage.RESEARCH.value
    assert saved[0]["outcome"] == EvidenceStatus.NOT_TESTED.value
    registry.close()


def test_registry_has_no_fixed_catalogue_limit(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.db")
    ids = {
        registry.register(candidate(name=f"Candidate {i}", aliases=()))
        for i in range(1205)
    }
    assert len(ids) == 1205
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


def test_context_manager_closes_connection_on_normal_exit(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        assert registry.get(entity_id) is not None

    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        registry.get(entity_id)


def test_context_manager_closes_connection_when_body_raises(tmp_path):
    with pytest.raises(RuntimeError, match="simulated failure"):
        with StrategyRegistry(tmp_path / "registry.db") as registry:
            registry.register(candidate())
            raise RuntimeError("simulated failure")

    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        registry.get(StrategyEntity.stable_id(EntityKind.STRATEGY, "Trend Pullback"))



def test_list_evidence_keyset_pages_preserve_all_rows_and_filters(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        for index in range(73):
            registry.record_evidence(
                entity_id,
                f"run-{index:03d}",
                EvidenceStage.BACKTEST if index % 2 == 0 else EvidenceStage.RESEARCH,
                EvidenceStatus.PASSED if index % 3 else EvidenceStatus.FAILED,
                metrics={"sample": index},
            )

        collected = []
        cursor = None
        while True:
            page = registry.list_evidence(entity_id, after=cursor, limit=11)
            if not page:
                break
            collected.extend(item["run_id"] for item in page)
            cursor = (page[-1]["created_at"], page[-1]["run_id"])

        assert len(collected) == 73
        assert len(set(collected)) == 73
        assert set(collected) == {f"run-{index:03d}" for index in range(73)}

        failed = registry.list_evidence(
            entity_id, outcome=EvidenceStatus.FAILED, limit=100
        )
        assert len(failed) == 25
        assert all(item["outcome"] == "failed" for item in failed)
        with pytest.raises(ValueError, match="limit must be an integer between 1 and 1000"):
            registry.list_evidence(entity_id, limit=0)
        with pytest.raises(ValueError, match="evidence cursor requires"):
            registry.list_evidence(entity_id, after=("", "run-001"))



def test_list_entities_keyset_pagination_has_no_total_catalogue_ceiling(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        expected = {
            registry.register(candidate(name=f"Candidate {i:03d}", aliases=()))
            for i in range(257)
        }
        collected = []
        cursor = None
        while True:
            page = registry.list_entities(after_id=cursor, limit=37)
            if not page:
                break
            collected.extend(item["entity_id"] for item in page)
            cursor = page[-1]["entity_id"]

        assert len(collected) == 257
        assert len(set(collected)) == 257
        assert set(collected) == expected


def test_list_entities_filters_kind_and_validates_page_size(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        strategy_id = registry.register(candidate())
        registry.register(
            StrategyEntity(
                kind=EntityKind.SETUP,
                name="Opening Range Breakout",
                definition="Completed-bar breakout with volume confirmation.",
            )
        )

        page = registry.list_entities(kind=EntityKind.STRATEGY)
        assert [item["entity_id"] for item in page] == [strategy_id]
        with pytest.raises(ValueError, match="limit must be an integer between 1 and 1000"):
            registry.list_entities(limit=0)


@pytest.mark.parametrize("metrics", [[1, 2], "not-an-object", 7, False])
def test_record_evidence_rejects_non_object_metrics_without_inserting(tmp_path, metrics):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="metrics must be a JSON object"):
            registry.record_evidence(
                entity_id, "invalid-metrics", EvidenceStage.BACKTEST,
                EvidenceStatus.PASSED, metrics=metrics,
            )
        assert registry.list_evidence(entity_id) == []


def test_record_evidence_rejects_non_text_note_without_inserting(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="note must be text"):
            registry.record_evidence(
                entity_id, "invalid-note", EvidenceStage.BACKTEST,
                EvidenceStatus.PASSED, note=None,
            )
        assert registry.list_evidence(entity_id) == []


@pytest.mark.parametrize("stage", ["backtest", None, 7])
def test_record_evidence_rejects_invalid_stage_without_inserting(tmp_path, stage):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="stage must be an EvidenceStage"):
            registry.record_evidence(
                entity_id, "invalid-stage", stage, EvidenceStatus.PASSED
            )
        assert registry.list_evidence(entity_id) == []


@pytest.mark.parametrize("outcome", ["passed", None, 7])
def test_record_evidence_rejects_invalid_outcome_without_inserting(tmp_path, outcome):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="outcome must be a TestStatus"):
            registry.record_evidence(
                entity_id, "invalid-outcome", EvidenceStage.BACKTEST, outcome
            )
        assert registry.list_evidence(entity_id) == []


def test_record_evidence_rejects_blank_entity_id_without_inserting(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        with pytest.raises(ValueError, match="entity_id is required"):
            registry.record_evidence(
                " ", "valid-run", EvidenceStage.BACKTEST, EvidenceStatus.PASSED
            )



@pytest.mark.parametrize("limit", [True, False, 1.5, "10", None])
def test_list_evidence_rejects_non_integer_page_size(tmp_path, limit):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="limit must be an integer"):
            registry.list_evidence(entity_id, limit=limit)


@pytest.mark.parametrize("stage,outcome", [("backtest", None), (None, "passed")])
def test_list_evidence_rejects_invalid_filters(tmp_path, stage, outcome):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError):
            registry.list_evidence(entity_id, stage=stage, outcome=outcome)


@pytest.mark.parametrize("cursor", [("time",), ("", "run"), (1, "run"), ["time", "run"]])
def test_list_evidence_rejects_malformed_cursor(tmp_path, cursor):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError, match="evidence cursor requires"):
            registry.list_evidence(entity_id, after=cursor)


@pytest.mark.parametrize("limit", [True, False, 1.5, "10", None])
def test_list_entities_rejects_non_integer_page_size(tmp_path, limit):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        with pytest.raises(ValueError, match="limit must be an integer"):
            registry.list_entities(limit=limit)


def test_list_entities_rejects_invalid_kind_and_cursor(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        with pytest.raises(ValueError, match="kind must be an EntityKind"):
            registry.list_entities(kind="strategy")
        for cursor in (1, "", None):
            if cursor is None:
                continue
            with pytest.raises(ValueError, match="after_id must be"):
                registry.list_entities(after_id=cursor)

def test_initialization_failure_closes_sqlite_connection(tmp_path, monkeypatch):
    database = tmp_path / "unsupported.db"
    setup = sqlite3.connect(database)
    setup.execute("PRAGMA user_version=999")
    setup.close()

    original_connect = sqlite3.connect
    opened = []

    def tracking_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracking_connect)
    with pytest.raises(ValueError, match="unsupported strategy registry schema version"):
        StrategyRegistry(database)

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")

def test_resolve_rejects_invalid_kind_and_non_text_alias(tmp_path):
    with StrategyRegistry(tmp_path / "resolve-validation.db") as registry:
        with pytest.raises(ValueError, match="kind must be an EntityKind"):
            registry.resolve("strategy", "Trend Pullback")
        with pytest.raises(ValueError, match="name_or_alias must be text"):
            registry.resolve(EntityKind.STRATEGY, 7)

@pytest.mark.parametrize(
    "metrics",
    [
        {"value": float("nan")},
        {"value": float("inf")},
        {"nested": {"value": float("-inf")}},
    ],
)
def test_record_evidence_rejects_non_finite_metrics_without_inserting(tmp_path, metrics):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        with pytest.raises(ValueError):
            registry.record_evidence(
                entity_id, "non-finite-metrics", EvidenceStage.BACKTEST,
                EvidenceStatus.PASSED, metrics=metrics,
            )
        assert registry.list_evidence(entity_id) == []


def test_list_evidence_keyset_cursor_is_stable_when_timestamps_tie(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        entity_id = registry.register(candidate())
        run_ids = ["run-e", "run-a", "run-d", "run-b", "run-c"]
        for run_id in run_ids:
            registry.record_evidence(
                entity_id, run_id, EvidenceStage.BACKTEST, EvidenceStatus.PASSED
            )

        tied_timestamp = "2027-01-01T00:00:00+00:00"
        registry._db.execute(
            "UPDATE strategy_evidence SET created_at=? WHERE entity_id=?",
            (tied_timestamp, entity_id),
        )

        collected = []
        cursor = None
        while True:
            page = registry.list_evidence(entity_id, after=cursor, limit=2)
            if not page:
                break
            collected.extend(item["run_id"] for item in page)
            cursor = (page[-1]["created_at"], page[-1]["run_id"])

        assert collected == sorted(run_ids)
        assert len(collected) == len(set(collected))



def test_record_evidence_duplicate_run_id_preserves_original_record(tmp_path):
    with StrategyRegistry(tmp_path / "registry.db") as registry:
        first_entity = registry.register(candidate(name="Evidence Owner One"))
        second_entity = registry.register(
            candidate(name="Evidence Owner Two", aliases=("evidence-owner-two",))
        )
        registry.record_evidence(
            first_entity,
            "globally-unique-run",
            EvidenceStage.BACKTEST,
            EvidenceStatus.PASSED,
            metrics={"net_expectancy": 1.25},
            note="original evidence",
        )

        with pytest.raises(sqlite3.IntegrityError):
            registry.record_evidence(
                second_entity,
                "globally-unique-run",
                EvidenceStage.PAPER_FORWARD,
                EvidenceStatus.FAILED,
                metrics={"net_expectancy": -9.0},
                note="conflicting replay must not replace original",
            )

        original = registry.list_evidence(first_entity)
        assert len(original) == 1
        assert original[0]["outcome"] == "passed"
        assert original[0]["note"] == "original evidence"
        assert original[0]["metrics"] == {"net_expectancy": 1.25}
        assert registry.list_evidence(second_entity) == []
