from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from akhand_arth.historical_regime_store import (
    HistoricalRegimeStore,
    MappingConflictError,
)


def sample_mapping() -> dict[str, object]:
    return {
        "mapping_id": "a" * 64,
        "instrument_id": "NSE:TEST",
        "timeframe": "5m",
        "session_id": "NSE-2026-01-01",
        "source_data_sha256": "b" * 64,
        "persistence_status": "not_persisted",
        "research_only": True,
        "config": {"lookback": 20},
        "snapshots": [{"trend_state": "bullish"}],
        "transitions": [],
    }


def test_save_load_and_idempotent_repeat() -> None:
    connection = sqlite3.connect(":memory:")
    store = HistoricalRegimeStore(connection)
    mapping = sample_mapping()
    assert store.save(mapping) is True
    assert store.save(mapping) is False
    assert store.count() == 1
    assert store.load(mapping["mapping_id"]) == mapping


def test_different_payload_for_same_id_is_rejected() -> None:
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    mapping = sample_mapping()
    store.save(mapping)
    changed = dict(mapping)
    changed["snapshots"] = [{"trend_state": "bearish"}]
    with pytest.raises(MappingConflictError, match="different canonical content"):
        store.save(changed)
    assert store.count() == 1


def test_tampered_payload_is_detected() -> None:
    connection = sqlite3.connect(":memory:")
    store = HistoricalRegimeStore(connection)
    mapping = sample_mapping()
    store.save(mapping)
    tampered = json.dumps({**mapping, "research_only": False})
    connection.execute(
        "UPDATE historical_regime_mappings SET payload_json = ? WHERE mapping_id = ?",
        (tampered, mapping["mapping_id"]),
    )
    with pytest.raises(MappingConflictError, match="digest mismatch"):
        store.load(mapping["mapping_id"])


def test_rejects_non_research_or_malformed_provenance() -> None:
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    mapping = sample_mapping()
    mapping["research_only"] = False
    with pytest.raises(ValueError, match="research_only"):
        store.save(mapping)
    mapping["research_only"] = True
    mapping["source_data_sha256"] = "bad"
    with pytest.raises(ValueError, match="source_data_sha256"):
        store.save(mapping)


def test_missing_mapping_returns_none() -> None:
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    assert store.load("c" * 64) is None


def test_rejects_non_finite_json_values() -> None:
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    mapping = sample_mapping()
    mapping["config"] = {"bad": float("nan")}
    with pytest.raises(ValueError):
        store.save(mapping)
