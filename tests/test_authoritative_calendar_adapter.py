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
    repeated = validate_versioned_exchange_calendar(_calendar())
    assert first["calendar_sha256"] == repeated["calendar_sha256"]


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


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda item: item.pop("provider"), "missing required"),
        (lambda item: item.update({"calendar_id": " "}), "non-empty string"),
        (lambda item: item.update({"timezone": None}), "valid IANA timezone"),
        (lambda item: item.update({"effective_from": "bad-date"}), "effective dates"),
        (lambda item: item.update({"sessions": "not-a-list"}), "sessions must be a sequence"),
        (lambda item: item.update({"holidays": "not-a-list"}), "holidays must be a sequence"),
        (lambda item: item.update({"holidays": [4]}), "holiday entries"),
        (lambda item: item.update({"holidays": ["bad-date"]}), "invalid holiday"),
        (lambda item: item.update({"sessions": [None]}), "must be a mapping"),
    ],
)
def test_invalid_calendar_shapes_fail_closed(change, message: str) -> None:
    item = _calendar()
    change(item)
    with pytest.raises(ValueError, match=message):
        validate_versioned_exchange_calendar(item)


@pytest.mark.parametrize(
    "sessions, message",
    [
        ([{"session_id": "S"}], "invalid session_date"),
        ([{
            "session_id": "S", "session_date": "2026-02-01",
            "open": "2026-02-01T09:15:00+05:30",
            "close": "2026-02-01T15:30:00+05:30",
        }], "outside effective range"),
        ([{
            "session_id": "S", "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00",
            "close": "2026-01-05T15:30:00+05:30",
        }], "include a timezone"),
        ([{
            "session_id": "S", "session_date": "2026-01-05",
            "open": "2026-01-05T15:30:00+05:30",
            "close": "2026-01-05T09:15:00+05:30",
        }], "close must follow open"),
        ([{
            "session_id": "S", "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00+05:30",
            "close": "2026-01-05T15:30:00+05:30",
            "breaks": "bad",
        }], "breaks must be a list"),
    ],
)
def test_invalid_session_records_fail_closed(sessions, message: str) -> None:
    item = _calendar()
    item["sessions"] = sessions
    with pytest.raises(ValueError, match=message):
        validate_versioned_exchange_calendar(item)


def test_duplicate_session_ids_and_dates_are_rejected() -> None:
    item = _calendar()
    session = dict(item["sessions"][0])
    item["sessions"] = [session, {**session, "session_date": "2026-01-06"}]
    with pytest.raises(ValueError, match="duplicate session_id"):
        validate_versioned_exchange_calendar(item)
    item["sessions"] = [session, {**session, "session_id": "S2"}]
    with pytest.raises(ValueError, match="multiple sessions"):
        validate_versioned_exchange_calendar(item)


def test_overlapping_breaks_are_rejected() -> None:
    item = _calendar()
    item["sessions"][0]["breaks"] = [
        {"start": "2026-01-05T11:00:00+05:30", "end": "2026-01-05T12:00:00+05:30"},
        {"start": "2026-01-05T11:30:00+05:30", "end": "2026-01-05T12:30:00+05:30"},
    ]
    with pytest.raises(ValueError, match="breaks overlap"):
        validate_versioned_exchange_calendar(item)
