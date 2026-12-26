from __future__ import annotations

import hashlib

from akhand_arth.historical_data_certification import certify_historical_artifacts


def _source() -> dict[str, object]:
    artifact = (
        "timestamp,session_id,is_complete,open,high,low,close,volume\\n"
        "2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\\n"
    ).encode()
    manifest = {
        "provider": "fixture",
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
        "artifact": artifact,
        "manifest": manifest,
        "sessions": sessions,
        "bar_interval_seconds": 60,
        "expected_interval_seconds": 60,
    }


def test_certification_uses_only_bars_parsed_from_artifacts() -> None:
    result = certify_historical_artifacts({
        "source_a": _source(),
        "source_b": _source(),
    })
    assert result["status"] == "certified_for_research"
    assert set(result["lineage"]) == {"source_a", "source_b"}
    assert result["certification"]["source_count"] == 2
    assert result["live_trading_enabled"] is False


def test_parse_failure_blocks_certification() -> None:
    first = _source()
    second = _source()
    second["artifact"] = b"not a canonical csv"
    result = certify_historical_artifacts({
        "source_a": first,
        "source_b": second,
    })
    assert result["status"] == "blocked"
    assert result["certification"] is None
    assert "source_b" in result["parse_issues"]


def test_missing_artifact_input_blocks_certification() -> None:
    first = _source()
    second = {"sessions": first["sessions"]}
    result = certify_historical_artifacts({
        "source_a": first,
        "source_b": second,
    })
    assert result["status"] == "blocked"
    assert "source_b" in result["parse_issues"]
