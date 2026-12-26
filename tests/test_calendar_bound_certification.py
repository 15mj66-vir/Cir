from __future__ import annotations

import hashlib

from akhand_arth.historical_data_certification import (
    certify_historical_artifacts_with_calendars,
)


def _source() -> dict[str, object]:
    artifact = (
        b"timestamp,session_id,is_complete,open,high,low,close,volume\n"
        b"2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\n"
    )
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
    calendar = {
        "calendar_id": "TEST-EQ-2026",
        "schema_version": "1",
        "provider": "exchange-fixture",
        "publication_id": "PUB-001",
        "exchange": "TEST",
        "segment": "EQ",
        "timezone": "Asia/Kolkata",
        "retrieved_at": "2026-01-01T10:00:00+05:30",
        "effective_from": "2026-01-01",
        "effective_to": "2026-01-31",
        "holidays": ["2026-01-26"],
        "sessions": [{
            "session_id": "S1",
            "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00+05:30",
            "close": "2026-01-05T15:30:00+05:30",
            "breaks": [],
        }],
    }
    return {
        "artifact": artifact,
        "manifest": manifest,
        "calendar": calendar,
        "bar_interval_seconds": 60,
        "expected_interval_seconds": 60,
    }


def test_artifact_certification_uses_versioned_calendar_sessions() -> None:
    result = certify_historical_artifacts_with_calendars({
        "source_a": _source(),
        "source_b": _source(),
    })
    assert result["status"] == "certified_for_research"
    assert result["calendar_lineage"]["source_a"]["calendar_id"] == "TEST-EQ-2026"
    assert result["authority_authenticated"] is False
    assert result["live_trading_enabled"] is False


def test_invalid_calendar_blocks_artifact_certification() -> None:
    first = _source()
    second = _source()
    second["calendar"]["timezone"] = "invalid/timezone"
    result = certify_historical_artifacts_with_calendars({
        "source_a": first,
        "source_b": second,
    })
    assert result["status"] == "blocked"
    assert result["certification"] is None
    assert "source_b" in result["calendar_issues"]
