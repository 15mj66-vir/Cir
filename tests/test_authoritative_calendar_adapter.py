from __future__ import annotations

import pytest

from akhand_arth.authoritative_calendar_adapter import (
    validate_versioned_exchange_calendar,
)


def _calendar() -> dict[str, object]:
    return {
        "calendar_id": "TEST-EQ-2026",
        "schema_version": "1",
        "provider": "exchange-publication-fixture",
        "publication_id": "PUB-001",
        "exchange": "TEST",
        "segment": "EQ",
        "timezone": "Asia/Kolkata",
        "retrieved_at": "2026-01-01T10:00:00+05:30",
        "effective_from": "2026-01-01",
        "effective_to": "2026-01-31",
        "holidays": ["2026-01-26"],
        "sessions": [{
            "session_id": "TEST-EQ-20260105",
            "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00+05:30",
            "close": "2026-01-05T15:30:00+05:30",
            "breaks": [],
        }],
    }


def test_valid_calendar_is_normalized_for_session_validator() -> None:
    result = validate_versioned_exchange_calendar(_calendar())
    assert result["status"] == "validated"
    assert result["session_count"] == 1
    assert result["holiday_count"] == 1
    assert result["sessions"][0]["exchange"] == "TEST"
    assert result["authority_authenticated"] is False


def test_calendar_digest_is_deterministic_and_changes_with_content() -> None:
    first = validate_versioned_exchange_calendar(_calendar())
    changed = _calendar()
    changed["holidays"] = ["2026-01-26", "2026-01-27"]
    second = validate_versioned_exchange_calendar(changed)
    assert first["calendar_sha256"] != second["calendar_sha256"]
    repeated = validate_versioned_exchange_calendar(_calendar())\n    assert first["calendar_sha256"] == repeated["calendar_sha256"]


@pytest.mark.parametrize("mutate", [
    lambda item: item.update({"timezone": "not/a-zone"}),
    lambda item: item.update({"retrieved_at": "2026-01-01T10:00:00"}),
    lambda item: item.update({"effective_to": "2025-12-31"}),
    lambda item: item.update({"holidays": ["2026-02-01"]}),
])
def test_invalid_calendar_metadata_fails_closed(mutate) -> None:
    item = _calendar()
    mutate(item)
    with pytest.raises(ValueError):
        validate_versioned_exchange_calendar(item)


def test_session_on_declared_holiday_is_rejected() -> None:
    item = _calendar()
    item["sessions"] = [{
        "session_id": "HOLIDAY",
        "session_date": "2026-01-26",
        "open": "2026-01-26T09:15:00+05:30",
        "close": "2026-01-26T15:30:00+05:30",
        "breaks": [],
    }]
    with pytest.raises(ValueError, match="declared holiday"):
        validate_versioned_exchange_calendar(item)


def test_special_session_metadata_is_preserved() -> None:
    item = _calendar()
    item["sessions"][0]["session_type"] = "special"
    result = validate_versioned_exchange_calendar(item)
    assert result["sessions"][0]["session_type"] == "special"


def test_break_outside_session_is_rejected() -> None:
    item = _calendar()
    item["sessions"][0]["breaks"] = [{
        "start": "2026-01-05T08:00:00+05:30",
        "end": "2026-01-05T08:30:00+05:30",
    }]
    with pytest.raises(ValueError, match="outside session bounds"):
        validate_versioned_exchange_calendar(item)
