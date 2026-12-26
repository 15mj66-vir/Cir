from datetime import date, datetime
from pathlib import Path

import pytest

from akhand_arth.market_calendar import MarketCalendar, SessionRecord
from akhand_arth.market_data import Venue


def make_calendar(records=None, *, entitled=True):
    rows = records or [
        SessionRecord(
            session_date=date(2026, 12, 28),
            venue=Venue.NSE,
            status="open",
            timezone_name="Asia/Kolkata",
            open_time="09:15",
            close_time="15:30",
            session_type="regular",
        ),
        SessionRecord(
            session_date=date(2026, 12, 27),
            venue=Venue.NSE,
            status="closed",
            timezone_name="Asia/Kolkata",
        ),
    ]
    return MarketCalendar(
        rows,
        source="official calendar export",
        as_of=date(2026, 12, 26),
        covered_from=date(2026, 12, 27),
        covered_to=date(2026, 12, 28),
        entitled=entitled,
    )


def test_open_session_timestamp_is_eligible():
    result = make_calendar().check(Venue.NSE, datetime.fromisoformat("2026-12-28T10:00:00+05:30"))
    assert result.eligible
    assert result.session_type == "regular"


def test_closed_day_is_rejected():
    result = make_calendar().check(Venue.NSE, datetime.fromisoformat("2026-12-27T10:00:00+05:30"))
    assert not result.eligible
    assert "venue is explicitly closed" in result.reasons


@pytest.mark.parametrize("stamp", ["2026-12-28T09:14:59+05:30", "2026-12-28T15:30:00+05:30"])
def test_outside_session_boundaries_are_rejected(stamp):
    result = make_calendar().check(Venue.NSE, datetime.fromisoformat(stamp))
    assert not result.eligible
    assert "timestamp is outside the declared trading session" in result.reasons


def test_missing_calendar_row_fails_closed():
    result = make_calendar().check(Venue.BSE, datetime.fromisoformat("2026-12-28T10:00:00+05:30"))
    assert not result.eligible
    assert "calendar row missing for venue and date" in result.reasons


def test_unverified_calendar_entitlement_fails_closed():
    result = make_calendar(entitled=False).check(
        Venue.NSE, datetime.fromisoformat("2026-12-28T10:00:00+05:30")
    )
    assert not result.eligible
    assert "calendar entitlement is not verified" in result.reasons


def test_naive_timestamp_is_rejected():
    result = make_calendar().check(Venue.NSE, datetime(2026, 12, 28, 10, 0))
    assert not result.eligible
    assert "timestamp must be timezone-aware" in result.reasons


def test_duplicate_calendar_rows_are_rejected():
    row = SessionRecord(
        session_date=date(2026, 12, 28), venue=Venue.NSE, status="open",
        timezone_name="Asia/Kolkata", open_time="09:15", close_time="15:30",
    )
    with pytest.raises(ValueError, match="duplicate venue/session date"):
        make_calendar([row, row])


def test_invalid_session_hours_are_rejected():
    with pytest.raises(ValueError, match="open_time must precede close_time"):
        SessionRecord(
            session_date=date(2026, 12, 28), venue=Venue.NSE, status="open",
            timezone_name="Asia/Kolkata", open_time="15:30", close_time="09:15",
        )


def test_csv_import_preserves_explicit_closed_days(tmp_path: Path):
    path = tmp_path / "calendar.csv"
    path.write_text(
        "session_date,venue,status,timezone_name,open_time,close_time,session_type\n"
        "2026-12-27,NSE,closed,Asia/Kolkata,,,holiday\n"
        "2026-12-28,NSE,open,Asia/Kolkata,09:15,15:30,regular\n",
        encoding="utf-8",
    )
    calendar = MarketCalendar.from_csv(
        path, source="calendar.csv", as_of=date(2026, 12, 26),
        covered_from=date(2026, 12, 27), covered_to=date(2026, 12, 28), entitled=True,
    )
    assert not calendar.check(
        Venue.NSE, datetime.fromisoformat("2026-12-27T10:00:00+05:30")
    ).eligible


def test_timestamp_is_resolved_in_exchange_timezone():
    result = make_calendar().check(
        Venue.NSE, datetime.fromisoformat("2026-12-28T04:30:00+00:00")
    )
    assert result.eligible
