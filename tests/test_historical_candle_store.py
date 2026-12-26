import sqlite3
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from akhand_arth.historical_candle_store import HistoricalCandleStore

HEADER = (
    "timestamp,instrument,timeframe,open,high,low,close,volume\n"
)


def csv_bytes(rows=None):
    if rows is None:
        rows = (
            "2026-12-01T09:15:00+05:30,NIFTY,1m,100,105,99,103,1200",
            "2026-12-01T09:16:00+05:30,NIFTY,1m,103,107,102,106,1500",
        )
    return (HEADER + "\n".join(rows) + "\n").encode()


def test_import_persists_verified_dataset_and_returns_decimal_candles(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    source = csv_bytes()
    report = store.import_csv(
        source,
        imported_at=datetime(2026, 12, 26, tzinfo=UTC),
    )
    assert report.row_count == 2
    assert report.instrument == "NIFTY"
    assert report.timeframe == "1m"
    assert len(report.dataset_sha256) == 64
    assert store.read_source_bytes(report.dataset_sha256) == source
    candles = store.read_dataset(report.dataset_sha256)
    assert len(candles) == 2
    assert candles[0].timestamp_utc == "2026-12-01T03:45:00+00:00"
    assert candles[0].close == Decimal("103")
    assert candles[1].volume == Decimal("1500")


def test_import_is_idempotency_protected(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    source = csv_bytes()
    report = store.import_csv(source)
    with pytest.raises(ValueError, match="already been imported"):
        store.import_csv(source)
    assert len(store.read_dataset(report.dataset_sha256)) == 2


@pytest.mark.parametrize(
    "row, message",
    [
        (
            "2026-12-01T09:15:00,NIFTY,1m,100,105,99,103,1200",
            "timezone",
        ),
        (
            "2026-12-01T09:15:00+05:30,NIFTY,1m,100,98,99,103,1200",
            "inconsistent OHLC",
        ),
        (
            "2026-12-01T09:15:00+05:30,NIFTY,1m,100,105,99,103,-1",
            "volume cannot be negative",
        ),
        (
            "2026-12-01T09:15:00+05:30,NIFTY,1m,NaN,105,99,103,1200",
            "must be finite",
        ),
    ],
)
def test_parser_rejects_invalid_market_rows(tmp_path, row, message):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    with pytest.raises(ValueError, match=message):
        store.import_csv(csv_bytes((row,)))


def test_parser_rejects_duplicate_or_unsorted_timestamps(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    row = "2026-12-01T09:15:00+05:30,NIFTY,1m,100,105,99,103,1200"
    with pytest.raises(ValueError, match="strictly ordered"):
        store.import_csv(csv_bytes((row, row)))


def test_parser_rejects_mixed_instrument_timeframe_and_wrong_columns(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    mixed = (
        "2026-12-01T09:15:00+05:30,BANKNIFTY,1m,100,105,99,103,1200",
        "2026-12-01T09:16:00+05:30,NIFTY,1m,103,107,102,106,1500",
    )
    with pytest.raises(ValueError, match="exactly one instrument/timeframe"):
        store.import_csv(csv_bytes(mixed))
    with pytest.raises(ValueError, match="columns must exactly match"):
        store.import_csv(b"timestamp,instrument,close\n")


def test_read_detects_persisted_source_byte_tampering(tmp_path):
    path = tmp_path / "market.sqlite"
    store = HistoricalCandleStore(path)
    report = store.import_csv(csv_bytes())
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE historical_datasets SET source_bytes = ? WHERE dataset_sha256 = ?",
            (sqlite3.Binary(b"tampered"), report.dataset_sha256),
        )
    with pytest.raises(ValueError, match="source fingerprint mismatch"):
        store.read_dataset(report.dataset_sha256)


def test_import_rejects_naive_import_timestamp(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    with pytest.raises(ValueError, match="timezone-aware"):
        store.import_csv(
            csv_bytes(),
            imported_at=datetime(2026, 12, 26),
        )


@pytest.mark.parametrize(
    "payload, message",
    [
        (b"", "non-empty bytes"),
        (b"\xff", "UTF-8"),
        (b"", "non-empty bytes"),
        (b"timestamp,instrument,close\n", "columns must exactly match"),
        (
            HEADER.encode() + b"2026-12-01T09:15:00+05:30,NIFTY,1m",
            "malformed CSV row",
        ),
        (
            (
                HEADER
                + "2026-12-01T09:15:00+05:30,,1m,100,105,99,103,1200\n"
            ).encode(),
            "instrument and timeframe are required",
        ),
        (
            (
                HEADER
                + "bad-time,NIFTY,1m,100,105,99,103,1200\n"
            ).encode(),
            "invalid timestamp",
        ),
        (
            (
                HEADER
                + "2026-12-01T09:15:00+05:30,NIFTY,1m,0,105,99,103,1200\n"
            ).encode(),
            "prices must be positive",
        ),
    ],
)
def test_parser_rejects_additional_invalid_csv_inputs(tmp_path, payload, message):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    with pytest.raises(ValueError, match=message):
        store.import_csv(payload)



def test_parser_rejects_header_only_dataset(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    with pytest.raises(ValueError, match="no candle rows"):
        store.import_csv(HEADER.encode())


def test_read_methods_reject_unknown_dataset(tmp_path):
    store = HistoricalCandleStore(tmp_path / "market.sqlite")
    with pytest.raises(ValueError, match="unknown historical dataset"):
        store.read_source_bytes("0" * 64)
    with pytest.raises(ValueError, match="unknown historical dataset"):
        store.read_dataset("0" * 64)


def test_read_source_bytes_detects_tampering(tmp_path):
    path = tmp_path / "market.sqlite"
    store = HistoricalCandleStore(path)
    report = store.import_csv(csv_bytes())
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE historical_datasets SET source_bytes = ? WHERE dataset_sha256 = ?",
            (sqlite3.Binary(b"altered"), report.dataset_sha256),
        )
    with pytest.raises(ValueError, match="source fingerprint mismatch"):
        store.read_source_bytes(report.dataset_sha256)
