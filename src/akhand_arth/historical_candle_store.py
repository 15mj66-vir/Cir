"""Validated, provenance-aware historical OHLCV candle ingestion.

This module accepts caller-supplied CSV bytes only. It does not fetch market
prices, infer missing candles, adjust corporate actions, or claim exchange
certification. Imports are append-only per dataset fingerprint and transactional.
"""
from __future__ import annotations

import csv
import hashlib
import io
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


_REQUIRED_COLUMNS = (
    "timestamp",
    "instrument",
    "timeframe",
    "open",
    "high",
    "low",
    "close",
    "volume",
)


@dataclass(frozen=True)
class HistoricalCandle:
    timestamp_utc: str
    instrument: str
    timeframe: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True)
class HistoricalDatasetReport:
    dataset_sha256: str
    row_count: int
    instrument: str
    timeframe: str
    first_timestamp_utc: str
    last_timestamp_utc: str


@dataclass(frozen=True)
class HistoricalDataIssue:
    row_number: int
    code: str
    message: str


class HistoricalCandleStore:
    """SQLite store with strict validation and dataset-level idempotency."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS historical_datasets (
                    dataset_sha256 TEXT PRIMARY KEY,
                    instrument TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    row_count INTEGER NOT NULL CHECK(row_count > 0),
                    first_timestamp_utc TEXT NOT NULL,
                    last_timestamp_utc TEXT NOT NULL,
                    imported_at_utc TEXT NOT NULL,
                    source_bytes BLOB NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS historical_candles (
                    dataset_sha256 TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    instrument TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    open TEXT NOT NULL,
                    high TEXT NOT NULL,
                    low TEXT NOT NULL,
                    close TEXT NOT NULL,
                    volume TEXT NOT NULL,
                    PRIMARY KEY(dataset_sha256, timestamp_utc, instrument, timeframe),
                    FOREIGN KEY(dataset_sha256)
                        REFERENCES historical_datasets(dataset_sha256)
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @staticmethod
    def _decimal(value: str, field: str, row_number: int) -> Decimal:
        try:
            parsed = Decimal(value)
        except (InvalidOperation, TypeError) as exc:
            raise ValueError(f"row {row_number}: invalid {field}") from exc
        if not parsed.is_finite():
            raise ValueError(f"row {row_number}: {field} must be finite")
        return parsed

    @staticmethod
    def _timestamp(value: str, row_number: int) -> str:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"row {row_number}: invalid timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"row {row_number}: timestamp must include timezone")
        return parsed.astimezone(UTC).isoformat()

    @classmethod
    def parse_csv(cls, csv_bytes: bytes) -> tuple[HistoricalCandle, ...]:
        if not isinstance(csv_bytes, bytes) or not csv_bytes:
            raise ValueError("historical CSV must be non-empty bytes")
        try:
            content = csv_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("historical CSV must be UTF-8") from exc
        reader = csv.DictReader(io.StringIO(content))
        if reader.fieldnames is None:
            raise ValueError("historical CSV header is missing")
        if tuple(reader.fieldnames) != _REQUIRED_COLUMNS:
            raise ValueError(
                "historical CSV columns must exactly match: "
                + ", ".join(_REQUIRED_COLUMNS)
            )

        candles: list[HistoricalCandle] = []
        previous_key: tuple[str, str, str] | None = None
        for row_number, row in enumerate(reader, start=2):
            if None in row or any(row.get(column) is None for column in _REQUIRED_COLUMNS):
                raise ValueError(f"row {row_number}: malformed CSV row")
            instrument = row["instrument"].strip()
            timeframe = row["timeframe"].strip()
            if not instrument or not timeframe:
                raise ValueError(f"row {row_number}: instrument and timeframe are required")
            timestamp = cls._timestamp(row["timestamp"], row_number)
            opening = cls._decimal(row["open"], "open", row_number)
            high = cls._decimal(row["high"], "high", row_number)
            low = cls._decimal(row["low"], "low", row_number)
            close = cls._decimal(row["close"], "close", row_number)
            volume = cls._decimal(row["volume"], "volume", row_number)
            if min(opening, high, low, close) <= 0:
                raise ValueError(f"row {row_number}: OHLC prices must be positive")
            if volume < 0:
                raise ValueError(f"row {row_number}: volume cannot be negative")
            if high < max(opening, close, low) or low > min(opening, close, high):
                raise ValueError(f"row {row_number}: inconsistent OHLC range")
            key = (instrument, timeframe, timestamp)
            if previous_key is not None and key <= previous_key:
                raise ValueError(
                    f"row {row_number}: rows must be strictly ordered by "
                    "instrument, timeframe, timestamp with no duplicates"
                )
            previous_key = key
            candles.append(
                HistoricalCandle(
                    timestamp_utc=timestamp,
                    instrument=instrument,
                    timeframe=timeframe,
                    open=opening,
                    high=high,
                    low=low,
                    close=close,
                    volume=volume,
                )
            )
        if not candles:
            raise ValueError("historical CSV contains no candle rows")
        scopes = {(item.instrument, item.timeframe) for item in candles}
        if len(scopes) != 1:
            raise ValueError("one import must contain exactly one instrument/timeframe")
        return tuple(candles)

    def import_csv(
        self,
        csv_bytes: bytes,
        *,
        imported_at: datetime | None = None,
    ) -> HistoricalDatasetReport:
        candles = self.parse_csv(csv_bytes)
        dataset_hash = hashlib.sha256(csv_bytes).hexdigest()
        imported = imported_at or datetime.now(UTC)
        if imported.tzinfo is None or imported.utcoffset() is None:
            raise ValueError("import timestamp must be timezone-aware")
        imported_text = imported.astimezone(UTC).isoformat()
        first, last = candles[0].timestamp_utc, candles[-1].timestamp_utc
        instrument, timeframe = candles[0].instrument, candles[0].timeframe
        with self._connect() as db:
            existing = db.execute(
                "SELECT row_count FROM historical_datasets WHERE dataset_sha256 = ?",
                (dataset_hash,),
            ).fetchone()
            if existing is not None:
                raise ValueError("dataset fingerprint has already been imported")
            db.execute(
                """INSERT INTO historical_datasets
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    dataset_hash, instrument, timeframe, len(candles),
                    first, last, imported_text, sqlite3.Binary(csv_bytes),
                ),
            )
            db.executemany(
                """INSERT INTO historical_candles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        dataset_hash, item.timestamp_utc, item.instrument,
                        item.timeframe, str(item.open), str(item.high),
                        str(item.low), str(item.close), str(item.volume),
                    )
                    for item in candles
                ],
            )
        return HistoricalDatasetReport(
            dataset_sha256=dataset_hash,
            row_count=len(candles),
            instrument=instrument,
            timeframe=timeframe,
            first_timestamp_utc=first,
            last_timestamp_utc=last,
        )

    def read_source_bytes(self, dataset_sha256: str) -> bytes:
        """Return the exact imported source after verifying its SHA-256 identity."""
        with self._connect() as db:
            row = db.execute(
                """SELECT source_bytes FROM historical_datasets
                WHERE dataset_sha256 = ?""",
                (dataset_sha256,),
            ).fetchone()
        if row is None:
            raise ValueError("unknown historical dataset fingerprint")
        source_bytes = bytes(row["source_bytes"])
        if hashlib.sha256(source_bytes).hexdigest() != dataset_sha256:
            raise ValueError("historical dataset source fingerprint mismatch")
        return source_bytes

    def read_dataset(self, dataset_sha256: str) -> tuple[HistoricalCandle, ...]:
        """Return an imported dataset in timestamp order without modifying it."""
        with self._connect() as db:
            dataset = db.execute(
                """SELECT source_bytes FROM historical_datasets
                WHERE dataset_sha256 = ?""",
                (dataset_sha256,),
            ).fetchone()
            rows = db.execute(
                """SELECT timestamp_utc, instrument, timeframe, open, high, low,
                close, volume FROM historical_candles
                WHERE dataset_sha256 = ? ORDER BY timestamp_utc""",
                (dataset_sha256,),
            ).fetchall()
        if dataset is None or not rows:
            raise ValueError("unknown historical dataset fingerprint")
        source_bytes = bytes(dataset["source_bytes"])
        if hashlib.sha256(source_bytes).hexdigest() != dataset_sha256:
            raise ValueError("historical dataset source fingerprint mismatch")
        return tuple(
            HistoricalCandle(
                timestamp_utc=row["timestamp_utc"],
                instrument=row["instrument"],
                timeframe=row["timeframe"],
                open=Decimal(row["open"]),
                high=Decimal(row["high"]),
                low=Decimal(row["low"]),
                close=Decimal(row["close"]),
                volume=Decimal(row["volume"]),
            )
            for row in rows
        )
