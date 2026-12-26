"""Append-only, provenance-aware SQLite storage for validated historical OHLCV bars.

The store never fabricates missing bars. Re-ingesting an identical source is
idempotent; conflicting values for an existing source/instrument/time fail closed.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .historical_data import HistoricalDataResult


class HistoricalStoreError(ValueError):
    """A historical dataset cannot be safely persisted or reconciled."""


class HistoricalBarStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS historical_batches (
                batch_id TEXT PRIMARY KEY,
                source_name TEXT NOT NULL,
                source_kind TEXT NOT NULL,
                entitled INTEGER NOT NULL CHECK (entitled IN (0, 1)),
                timezone_name TEXT NOT NULL,
                instrument_id TEXT NOT NULL,
                interval_seconds INTEGER NOT NULL CHECK (interval_seconds > 0),
                sha256 TEXT NOT NULL,
                rows_read INTEGER NOT NULL,
                bars_accepted INTEGER NOT NULL,
                eligible_for_research INTEGER NOT NULL CHECK (eligible_for_research IN (0, 1)),
                eligible_for_signal INTEGER NOT NULL CHECK (eligible_for_signal IN (0, 1)),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historical_bars (
                source_name TEXT NOT NULL,
                instrument_id TEXT NOT NULL,
                interval_seconds INTEGER NOT NULL CHECK (interval_seconds > 0),
                bar_time TEXT NOT NULL,
                open REAL NOT NULL CHECK (open > 0),
                high REAL NOT NULL CHECK (high > 0),
                low REAL NOT NULL CHECK (low > 0),
                close REAL NOT NULL CHECK (close > 0),
                volume REAL NOT NULL CHECK (volume >= 0),
                batch_id TEXT NOT NULL REFERENCES historical_batches(batch_id),
                PRIMARY KEY (source_name, instrument_id, interval_seconds, bar_time)
            );
            CREATE TABLE IF NOT EXISTS historical_batch_bars (
                batch_id TEXT NOT NULL REFERENCES historical_batches(batch_id),
                source_name TEXT NOT NULL,
                instrument_id TEXT NOT NULL,
                interval_seconds INTEGER NOT NULL,
                bar_time TEXT NOT NULL,
                PRIMARY KEY (batch_id, source_name, instrument_id, interval_seconds, bar_time)
            );
            CREATE INDEX IF NOT EXISTS idx_historical_batch_bars_key
            ON historical_batch_bars(source_name, instrument_id, interval_seconds, bar_time);
            INSERT OR IGNORE INTO historical_batch_bars
                (batch_id, source_name, instrument_id, interval_seconds, bar_time)
            SELECT batch_id, source_name, instrument_id, interval_seconds, bar_time
            FROM historical_bars;
            CREATE INDEX IF NOT EXISTS idx_historical_bars_range
            ON historical_bars(instrument_id, interval_seconds, bar_time);
            """
        )
        self._db.commit()

    def ingest(self, result: HistoricalDataResult) -> dict[str, int | str | bool]:
        report = result.report
        provenance = result.provenance
        if not report.eligible_for_research or not result.bars:
            raise HistoricalStoreError("research-ineligible history cannot be stored")
        if len(report.sha256) != 64:
            raise HistoricalStoreError("source file SHA-256 is missing or malformed")
        interval = int(provenance.interval.total_seconds())
        if interval <= 0 or provenance.interval.total_seconds() != interval:
            raise HistoricalStoreError("bar interval must be a whole positive number of seconds")
        batch_id = hashlib.sha256(
            f"{provenance.source_name}|{provenance.source_kind}|{provenance.entitled}|"
            f"{provenance.timezone_name}|{provenance.instrument_id}|{interval}|{report.sha256}".encode()
        ).hexdigest()
        created_at = datetime.now().astimezone().isoformat()
        inserted = 0
        unchanged = 0
        try:
            with self._db:
                self._db.execute(
                    """
                    INSERT OR IGNORE INTO historical_batches VALUES
                    (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id, provenance.source_name, provenance.source_kind,
                        int(provenance.entitled), provenance.timezone_name,
                        provenance.instrument_id, interval, report.sha256,
                        report.rows_read, report.bars_accepted,
                        int(report.eligible_for_research), int(report.eligible_for_signal),
                        created_at,
                    ),
                )
                for bar in result.bars:
                    timestamp = bar.time.astimezone(UTC).isoformat()
                    values = (
                        bar.open, bar.high, bar.low, bar.close, bar.volume
                    )
                    existing = self._db.execute(
                        """
                        SELECT open, high, low, close, volume FROM historical_bars
                        WHERE source_name=? AND instrument_id=? AND interval_seconds=?
                        AND bar_time=?
                        """,
                        (provenance.source_name, provenance.instrument_id, interval, timestamp),
                    ).fetchone()
                    if existing is not None:
                        if tuple(existing) != values:
                            raise HistoricalStoreError(
                                f"conflicting historical bar for {provenance.instrument_id} "
                                f"at {timestamp}"
                            )
                        unchanged += 1
                    else:
                        self._db.execute(
                            """
                            INSERT INTO historical_bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                provenance.source_name, provenance.instrument_id, interval,
                                timestamp, *values, batch_id,
                            ),
                        )
                        inserted += 1
                    self._db.execute(
                        """
                        INSERT OR IGNORE INTO historical_batch_bars
                        (batch_id, source_name, instrument_id, interval_seconds, bar_time)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            batch_id,
                            provenance.source_name,
                            provenance.instrument_id,
                            interval,
                            timestamp,
                        ),
                    )
        except sqlite3.Error as exc:
            raise HistoricalStoreError(
                "historical transaction failed; no partial batch committed"
            ) from exc
        return {
            "batch_id": batch_id,
            "inserted": inserted,
            "unchanged": unchanged,
            "eligible_for_signal": report.eligible_for_signal,
        }

    def load(
        self,
        instrument_id: str,
        interval: timedelta,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        source_name: str | None = None,
    ) -> list[dict[str, float | str]]:
        seconds = int(interval.total_seconds())
        if seconds <= 0 or interval.total_seconds() != seconds:
            raise ValueError("interval must be a whole positive number of seconds")
        clauses = ["instrument_id=?", "interval_seconds=?"]
        args: list[object] = [instrument_id, seconds]
        if start is not None:
            if start.tzinfo is None or start.utcoffset() is None:
                raise ValueError("start must be timezone-aware")
            clauses.append("bar_time>=?")
            args.append(start.astimezone(UTC).isoformat())
        if end is not None:
            if end.tzinfo is None or end.utcoffset() is None:
                raise ValueError("end must be timezone-aware")
            clauses.append("bar_time<=?")
            args.append(end.astimezone(UTC).isoformat())
        if source_name is not None:
            clauses.append("source_name=?")
            args.append(source_name)
        rows = self._db.execute(
            f"SELECT bar_time, open, high, low, close, volume FROM historical_bars "
            f"WHERE {' AND '.join(clauses)} ORDER BY bar_time",
            args,
        ).fetchall()
        return [
            {
                "time": row[0], "open": row[1], "high": row[2],
                "low": row[3], "close": row[4], "volume": row[5],
            }
            for row in rows
        ]

    def load_signal_eligible(
        self,
        instrument_id: str,
        interval: timedelta,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        source_name: str,
    ) -> list[dict[str, object]]:
        """Load one source only when every returned bar has signal-eligible provenance."""
        if not source_name.strip():
            raise ValueError("source_name is required for signal-eligible history")
        seconds = int(interval.total_seconds())
        if seconds <= 0 or interval.total_seconds() != seconds:
            raise ValueError("interval must be a whole positive number of seconds")
        clauses = [
            "b.instrument_id=?", "b.interval_seconds=?", "b.source_name=?"
        ]
        args: list[object] = [instrument_id, seconds, source_name]
        if start is not None:
            if start.tzinfo is None or start.utcoffset() is None:
                raise ValueError("start must be timezone-aware")
            clauses.append("b.bar_time>=?")
            args.append(start.astimezone(UTC).isoformat())
        if end is not None:
            if end.tzinfo is None or end.utcoffset() is None:
                raise ValueError("end must be timezone-aware")
            clauses.append("b.bar_time<=?")
            args.append(end.astimezone(UTC).isoformat())
        rows = self._db.execute(
            "SELECT b.bar_time, b.open, b.high, b.low, b.close, b.volume, "
            "EXISTS (SELECT 1 FROM historical_batch_bars bb "
            "JOIN historical_batches h ON h.batch_id=bb.batch_id "
            "WHERE bb.source_name=b.source_name AND bb.instrument_id=b.instrument_id "
            "AND bb.interval_seconds=b.interval_seconds AND bb.bar_time=b.bar_time "
            "AND (h.eligible_for_research=0 OR h.eligible_for_signal=0)), "
            "(SELECT group_concat(bb.batch_id, ',') FROM historical_batch_bars bb "
            "WHERE bb.source_name=b.source_name AND bb.instrument_id=b.instrument_id "
            "AND bb.interval_seconds=b.interval_seconds AND bb.bar_time=b.bar_time) "
            "FROM historical_bars b "
            f"WHERE {' AND '.join(clauses)} ORDER BY b.bar_time",
            args,
        ).fetchall()
        if not rows:
            raise HistoricalStoreError("no stored bars match the requested source and range")
        if any(row[6] for row in rows):
            raise HistoricalStoreError(
                "stored history is not fully eligible for signal: "
                "ineligible dataset version for one or more bars"
            )
        return [
            {
                "time": row[0], "open": row[1], "high": row[2],
                "low": row[3], "close": row[4], "volume": row[5],
                "batch_ids": tuple(sorted((row[7] or "").split(","))) if row[7] else (),
            }
            for row in rows
        ]

    def plan_backfill(
        self,
        instrument_id: str,
        interval: timedelta,
        *,
        start: datetime,
        end: datetime,
        source_name: str | None = None,
        max_gap_windows: int = 10_000,
    ) -> list[tuple[datetime, datetime]]:
        """Return candidate missing windows; callers must filter exchange closures."""
        seconds = int(interval.total_seconds())
        if seconds <= 0 or interval.total_seconds() != seconds:
            raise ValueError("interval must be a whole positive number of seconds")
        if start.tzinfo is None or start.utcoffset() is None:
            raise ValueError("start must be timezone-aware")
        if end.tzinfo is None or end.utcoffset() is None or start >= end:
            raise ValueError("end must be timezone-aware and later than start")
        if max_gap_windows <= 0:
            raise ValueError("max_gap_windows must be positive")
        rows = self.load(
            instrument_id, interval, start=start, end=end, source_name=source_name
        )
        present = {datetime.fromisoformat(row["time"]) for row in rows}
        missing: list[datetime] = []
        cursor = start
        while cursor <= end:
            if cursor not in present:
                missing.append(cursor)
                if len(missing) > max_gap_windows:
                    raise HistoricalStoreError("backfill plan exceeds configured window limit")
            cursor += interval
        if not missing:
            return []
        windows: list[tuple[datetime, datetime]] = []
        first = previous = missing[0]
        for stamp in missing[1:]:
            if stamp - previous != interval:
                windows.append((first, previous))
                first = stamp
            previous = stamp
        windows.append((first, previous))
        return windows

    def close(self) -> None:
        self._db.close()
