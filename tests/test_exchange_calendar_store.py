# ruff: noqa: I001

import datetime
import sqlite3

import pytest

import akhand_arth.exchange_calendar_store as exchange_calendar_store


HEADER = (
    "exchange,segment,session_date,status,session_start,session_end\n"
)


def calendar_csv():
    return (
        HEADER
        + "NSE,CASH,2026-12-28,OPEN,"
        + "2026-12-28T09:15:00+05:30,2026-12-28T15:30:00+05:30\n"
        + "NSE,CASH,2026-12-29,CLOSED,,\n"
        + "NSE,CASH,2026-12-30,OPEN,"
        + "2026-12-30T09:15:00+05:30,2026-12-30T15:30:00+05:30\n"
    ).encode()


def verified_provenance():
    return exchange_calendar_store.ExchangeCalendarProvenance(
        source_name="test calendar source",
        source_reference="calendar-file-2026",
        verification_status="verified",
        verified_by="test-reviewer",
        verified_at=datetime.datetime(2026, 12, 27, tzinfo=datetime.UTC),
    )


def test_import_and_load_verified_exchange_sessions(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    report = store.import_csv(calendar_csv(), provenance=verified_provenance())
    assert report.exchange == "NSE"
    assert report.segment == "CASH"
    assert report.row_count == 3
    assert report.open_sessions == 2
    assert report.closed_sessions == 1
    sessions = store.load_sessions(
        report.dataset_sha256,
        start_date=datetime.date(2026, 12, 28),
        end_date=datetime.date(2026, 12, 30),
    )
    assert len(sessions) == 2
    assert sessions[0].start.isoformat() == "2026-12-28T09:15:00+05:30"
    assert sessions[1].end.isoformat() == "2026-12-30T15:30:00+05:30"


def test_unverified_calendar_cannot_authorize_signal_coverage(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    provenance = exchange_calendar_store.ExchangeCalendarProvenance(
        source_name="unverified upload",
        source_reference="local-file",
        verification_status="unverified",
    )
    report = store.import_csv(calendar_csv(), provenance=provenance)
    with pytest.raises(ValueError, match="unverified calendar"):
        store.load_sessions(
            report.dataset_sha256,
            start_date=datetime.date(2026, 12, 28),
            end_date=datetime.date(2026, 12, 30),
        )
    assert len(
        store.load_sessions(
            report.dataset_sha256,
            start_date=datetime.date(2026, 12, 28),
            end_date=datetime.date(2026, 12, 30),
            require_verified=False,
        )
    ) == 2


def test_duplicate_import_and_unknown_fingerprint_are_rejected(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    report = store.import_csv(calendar_csv(), provenance=verified_provenance())
    with pytest.raises(ValueError, match="already imported"):
        store.import_csv(calendar_csv(), provenance=verified_provenance())
    with pytest.raises(ValueError, match="unknown calendar"):
        store.load_sessions(
            "0" * 64,
            start_date=datetime.date(2026, 12, 28),
            end_date=datetime.date(2026, 12, 30),
        )
    assert len(report.dataset_sha256) == 64


@pytest.mark.parametrize(
    "row, message",
    [
        (
            "NSE,CASH,2026-12-28,OPEN,,",
            "requires session start and end",
        ),
        (
            "NSE,CASH,2026-12-28,CLOSED,"
            "2026-12-28T09:15:00+05:30,",
            "closed day must not have session times",
        ),
        (
            "NSE,CASH,2026-12-28,OPEN,"
            "2026-12-28T09:15:00,2026-12-28T15:30:00",
            "must include timezone",
        ),
        (
            "NSE,CASH,2026-12-28,OPEN,"
            "2026-12-28T15:30:00+05:30,2026-12-28T09:15:00+05:30",
            "session end must be later than start",
        ),
    ],
)
def test_invalid_calendar_rows_are_rejected(tmp_path, row, message):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    with pytest.raises(ValueError, match=message):
        store.import_csv(
            (HEADER + row + "\n").encode(),
            provenance=verified_provenance(),
        )


def test_verified_provenance_requires_reviewer_and_timestamp():
    with pytest.raises(ValueError, match="verified_by"):
        exchange_calendar_store.ExchangeCalendarProvenance(
            source_name="source",
            source_reference="reference",
            verification_status="verified",
        )


def test_calendar_source_bytes_are_verified_on_read(tmp_path):
    path = tmp_path / "calendar.sqlite"
    store = exchange_calendar_store.ExchangeCalendarStore(path)
    report = store.import_csv(calendar_csv(), provenance=verified_provenance())
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE exchange_calendar_datasets SET source_bytes = ? "
            "WHERE dataset_sha256 = ?",
            (sqlite3.Binary(b"tampered"), report.dataset_sha256),
        )
    with pytest.raises(ValueError, match="source fingerprint mismatch"):
        store.read_provenance(report.dataset_sha256)


def test_load_rejects_reversed_date_range(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    report = store.import_csv(calendar_csv(), provenance=verified_provenance())
    with pytest.raises(ValueError, match="must not be after"):
        store.load_sessions(
            report.dataset_sha256,
            start_date=datetime.date(2026, 12, 31),
            end_date=datetime.date(2026, 12, 28),
        )


def test_calendar_supports_explicit_overnight_commodity_session(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    source = (
        HEADER
        + "MCX,COMMODITY,2026-12-28,OPEN,"
        + "2026-12-28T17:00:00+05:30,2026-12-29T23:30:00+05:30\n"
    ).encode()
    report = store.import_csv(source, provenance=verified_provenance())
    sessions = store.load_sessions(
        report.dataset_sha256,
        start_date=datetime.date(2026, 12, 28),
        end_date=datetime.date(2026, 12, 28),
    )
    assert len(sessions) == 1
    assert sessions[0].end.date() == datetime.date(2026, 12, 29)


def test_loaded_exchange_calendar_sessions_feed_coverage_validator(tmp_path):
    from akhand_arth.historical_session_validator import validate_session_coverage

    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    source = (
        HEADER
        + "NSE,CASH,2026-12-28,OPEN,"
        + "2026-12-28T09:15:00+05:30,2026-12-28T09:18:00+05:30\n"
    ).encode()
    report = store.import_csv(source, provenance=verified_provenance())
    sessions = store.load_sessions(
        report.dataset_sha256,
        start_date=datetime.date(2026, 12, 28),
        end_date=datetime.date(2026, 12, 28),
    )
    session_timezone = datetime.datetime.fromisoformat(
        "2026-12-28T09:15:00+05:30"
    ).tzinfo
    observed = tuple(
        datetime.datetime(2026, 12, 28, 9, minute, tzinfo=session_timezone)
        for minute in (15, 16, 17)
    )
    validation = validate_session_coverage(
        observed, sessions=sessions, interval=datetime.timedelta(minutes=1)
    )
    assert validation.ready


def test_calendar_rejects_missing_date_rows(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    source = (
        HEADER
        + "NSE,CASH,2026-12-28,OPEN,"
        + "2026-12-28T09:15:00+05:30,2026-12-28T15:30:00+05:30\n"
        + "NSE,CASH,2026-12-30,OPEN,"
        + "2026-12-30T09:15:00+05:30,2026-12-30T15:30:00+05:30\n"
    ).encode()
    with pytest.raises(ValueError, match="explicitly cover every date"):
        store.import_csv(source, provenance=verified_provenance())


@pytest.mark.parametrize(
    "provenance_values, message",
    [
        (
            {
                "source_name": "",
                "source_reference": "ref",
                "verification_status": "unverified",
            },
            "source name and reference",
        ),
        (
            {
                "source_name": "source",
                "source_reference": "",
                "verification_status": "unverified",
            },
            "source name and reference",
        ),
        (
            {
                "source_name": "source",
                "source_reference": "ref",
                "verification_status": "pending",
            },
            "verification_status",
        ),
        (
            {
                "source_name": "source",
                "source_reference": "ref",
                "verification_status": "verified",
                "verified_by": "reviewer",
                "verified_at": None,
            },
            "requires verified_at",
        ),
        (
            {
                "source_name": "source",
                "source_reference": "ref",
                "verification_status": "verified",
                "verified_by": "reviewer",
                "verified_at": datetime.datetime(2026, 12, 27),
            },
            "timezone-aware",
        ),
    ],
)
def test_invalid_calendar_provenance_is_rejected(provenance_values, message):
    with pytest.raises(ValueError, match=message):
        exchange_calendar_store.ExchangeCalendarProvenance(**provenance_values)



@pytest.mark.parametrize(
    "payload, message",
    [
        (b"", "non-empty bytes"),
        (b"\xff", "UTF-8"),
        (b"wrong,header\n", "columns must exactly match"),
        (
            (
                HEADER
                + "NFO,CASH,2026-12-28,OPEN,"
                + "2026-12-28T09:15:00+05:30,2026-12-28T15:30:00+05:30\n"
            ).encode(),
            "unsupported exchange",
        ),
        (
            (
                "exchange,segment,session_date,status,session_start,session_end\n"
                + "NSE,,2026-12-28,CLOSED,,\n"
            ).encode(),
            "segment is required",
        ),
        (
            (
                HEADER
                + "NSE,CASH,not-a-date,CLOSED,,\n"
            ).encode(),
            "invalid session_date",
        ),
        (
            (
                HEADER
                + "NSE,CASH,2026-12-28,UNKNOWN,,\n"
            ).encode(),
            "status must be OPEN or CLOSED",
        ),
        (
            (
                HEADER
                + "NSE,CASH,2026-12-28,OPEN,"
                + "not-a-timestamp,2026-12-28T15:30:00+05:30\n"
            ).encode(),
            "invalid session_start",
        ),
        (
            (
                HEADER
                + "NSE,CASH,2026-12-28,OPEN,"
                + "2026-12-28T09:15:00+05:30,2026-12-28T15:30:00+05:30\n"
                + "BSE,CASH,2026-12-29,CLOSED,,\n"
            ).encode(),
            "one calendar import must contain one exchange/segment",
        ),
        (HEADER.encode(), "no session dates"),
    ],
)
def test_calendar_parser_rejects_malformed_sources(tmp_path, payload, message):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    with pytest.raises(ValueError, match=message):
        store.import_csv(payload, provenance=verified_provenance())


def test_unverified_provenance_can_be_read_back(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    provenance = exchange_calendar_store.ExchangeCalendarProvenance(
        source_name="manual draft",
        source_reference="draft-calendar",
        verification_status="unverified",
    )
    report = store.import_csv(calendar_csv(), provenance=provenance)
    assert store.read_provenance(report.dataset_sha256) == provenance



def test_read_provenance_rejects_unknown_fingerprint(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    with pytest.raises(ValueError, match="unknown calendar"):
        store.read_provenance("0" * 64)


def test_closed_only_calendar_returns_no_open_sessions(tmp_path):
    store = exchange_calendar_store.ExchangeCalendarStore(tmp_path / "calendar.sqlite")
    source = (HEADER + "NSE,CASH,2026-12-28,CLOSED,,\n").encode()
    report = store.import_csv(source, provenance=verified_provenance())
    assert store.load_sessions(
        report.dataset_sha256,
        start_date=datetime.date(2026, 12, 28),
        end_date=datetime.date(2026, 12, 28),
    ) == ()
