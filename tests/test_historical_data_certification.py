from __future__ import annotations

import hashlib

from akhand_arth.historical_data_certification import certify_historical_dataset


def _source(source_id: str, close: float = 100.0) -> dict[str, object]:
    artifact = f"synthetic:{source_id}".encode()
    bars = [{
        "timestamp": "2026-01-05T09:15:00+05:30",
        "session_id": "S1",
        "is_complete": True,
        "open": close - 0.5,
        "high": close + 1,
        "low": close - 1,
        "close": close,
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


def test_certification_passes_when_all_gates_and_sources_match() -> None:
    result = certify_historical_dataset({
        "source_a": _source("source_a"),
        "source_b": _source("source_b"),
    })
    assert result["status"] == "certified_for_research"
    assert result["source_gate_count_passed"] == 2
    assert result["reconciliation_status"] == "matched"
    assert result["canonical_source_selected"] is None
    assert result["live_trading_enabled"] is False


def test_provenance_failure_blocks_certification() -> None:
    source_a = _source("source_a")
    source_a["artifact"] = b"tampered"
    result = certify_historical_dataset({
        "source_a": source_a,
        "source_b": _source("source_b"),
    })
    assert result["status"] == "blocked"
    assert result["source_reports"]["source_a"]["provenance"]["is_valid"] is False


def test_cross_source_conflict_blocks_certification() -> None:
    result = certify_historical_dataset({
        "source_a": _source("source_a", 100),
        "source_b": _source("source_b", 105),
    })
    assert result["status"] == "blocked"
    assert result["reconciliation_status"] == "review_required"


def test_manifest_record_count_mismatch_blocks_source() -> None:
    source_a = _source("source_a")
    source_a["manifest"]["record_count"] = 2
    result = certify_historical_dataset({
        "source_a": source_a,
        "source_b": _source("source_b"),
    })
    assert result["status"] == "blocked"
    assert result["source_reports"]["source_a"]["issues"][0]["code"] == "RECORD_COUNT_MISMATCH"


def test_missing_required_source_input_blocks_certification() -> None:
    result = certify_historical_dataset({
        "source_a": _source("source_a"),
        "source_b": {"bars": []},
    })
    assert result["status"] == "blocked"
    assert result["source_reports"]["source_b"]["issues"][0]["code"] == "MISSING_INPUT"


def test_invalid_session_calendar_blocks_certification() -> None:
    source_a = _source("source_a")
    source_a["sessions"] = []
    result = certify_historical_dataset({
        "source_a": source_a,
        "source_b": _source("source_b"),
    })
    assert result["status"] == "blocked"
    assert result["source_reports"]["source_a"]["session_integrity"]["is_valid"] is False
