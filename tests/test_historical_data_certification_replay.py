from __future__ import annotations

import hashlib

import pytest

from akhand_arth.historical_data_certification_replay import (
    verify_historical_data_certification_replay,
)


def _source(source_id: str) -> dict[str, object]:
    artifact = f"synthetic:{source_id}".encode()
    bars = [{
        "timestamp": "2026-01-05T09:15:00+05:30",
        "session_id": "S1",
        "is_complete": True,
        "open": 99.5,
        "high": 101.0,
        "low": 99.0,
        "close": 100.0,
        "volume": 1000,
    }]
    manifest = {
        "provider": source_id,
        "instrument_id": "TEST",
        "timeframe": "1m",
        "session_id": "S1",
        "schema_version": "1",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "record_count": 1,
        "byte_size": len(artifact),
        "sha256": hashlib.sha256(artifact).hexdigest(),
    }
    sessions = [{
        "session_id": "S1",
        "exchange": "TEST",
        "segment": "EQ",
        "open": "2026-01-05T09:15:00+05:30",
        "close": "2026-01-05T15:30:00+05:30",
        "breaks": [],
    }]
    return {
        "bars": bars,
        "sessions": sessions,
        "artifact": artifact,
        "manifest": manifest,
        "bar_interval_seconds": 60,
        "expected_session_id": "S1",
        "expected_interval_seconds": 60,
    }


def _sources() -> dict[str, dict[str, object]]:
    return {"source_a": _source("source_a"), "source_b": _source("source_b")}


def test_identical_certification_replay_is_verified() -> None:
    sources = _sources()
    from akhand_arth.historical_data_certification import certify_historical_dataset

    original = certify_historical_dataset(sources)
    result = verify_historical_data_certification_replay(
        sources, expected_certification_id=original["certification_id"]
    )
    assert result["status"] == "verified"
    assert result["matched"] is True
    assert result["replay_id"]


def test_changed_but_consistent_bars_produce_replay_mismatch() -> None:
    sources = _sources()
    from akhand_arth.historical_data_certification import certify_historical_dataset

    original = certify_historical_dataset(sources)
    for source in sources.values():
        bar = source["bars"][0]
        bar.update({"open": 100.5, "high": 102.0, "low": 99.5, "close": 101.0})
    result = verify_historical_data_certification_replay(
        sources, expected_certification_id=original["certification_id"]
    )
    assert result["status"] == "mismatch"
    assert result["matched"] is False


def test_blocked_current_data_does_not_verify_replay() -> None:
    sources = _sources()
    from akhand_arth.historical_data_certification import certify_historical_dataset

    original = certify_historical_dataset(sources)
    sources["source_a"]["bars"][0]["is_complete"] = False
    result = verify_historical_data_certification_replay(
        sources, expected_certification_id=original["certification_id"]
    )
    assert result["status"] == "blocked"
    assert result["matched"] is False


@pytest.mark.parametrize("expected_id", ["", "not-a-hash", "a" * 63, "g" * 64])
def test_invalid_expected_certification_id_is_rejected(expected_id: str) -> None:
    with pytest.raises(ValueError, match="64-character SHA-256"):
        verify_historical_data_certification_replay(
            _sources(), expected_certification_id=expected_id
        )


def test_replay_id_is_deterministic_for_same_result() -> None:
    sources = _sources()
    from akhand_arth.historical_data_certification import certify_historical_dataset

    original = certify_historical_dataset(sources)
    first = verify_historical_data_certification_replay(
        sources, expected_certification_id=original["certification_id"]
    )
    second = verify_historical_data_certification_replay(
        sources, expected_certification_id=original["certification_id"]
    )
    assert first["replay_id"] == second["replay_id"]
