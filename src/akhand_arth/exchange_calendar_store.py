"""Import and query externally verified exchange session calendars.

This module does not fetch exchange calendars or declare a source authoritative.
A caller must provide the calendar file and its verification attestation.
"""
# ruff: noqa: I001
from __future__ import annotations

import csv
import dataclasses
import datetime
import hashlib
import io
import pathlib
import sqlite3

import akhand_arth.historical_session_validator as historical_session_validator


_CALENDAR_COLUMNS = (
    "exchange",
    "segment",
    "session_date",
    "status",
    "session_start",
    "session_end",
)


@dataclasses.dataclass(frozen=True)
class ExchangeCalendarProvenance:
    source_name: str
    source_reference: str
    verification_status: str
    verified_by: str | None = None
    verified_at: datetime.datetime | None = None

    def __post_init__(self) -> None:
        if not self.source_name.strip() or not self.source_reference.strip():
            raise ValueError("calendar source name and reference are required")
        if self.verification_status not in {"verified", "unverified"}:
            raise ValueError("verification_status must be verified or unverified")
        if self.verification_status == "verified":
            if not self.verified_by or not self.verified_by.strip():
                raise ValueError("verified calendar requires verified_by")
            if self.verified_at is None:
                raise ValueError("verified calendar requires verified_at")
            if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
                raise ValueError("verified_at must be timezone-aware")


@dataclasses.dataclass(frozen=True)
class ExchangeCalendarImport:
    dataset_sha256: str
    exchange: str
    segment: str
    row_count: int
    open_sessions: int
    closed_sessions: int
    verification_status: str


class ExchangeCalendarStore:
    """Append-only calendar imports with source fingerprint verification."""

    def __init__(self, database_path: str | pathlib.Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            pathlib.Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS exchange_calendar_datasets (
                    dataset_sha256 TEXT PRIMARY KEY,
                    exchange TEXT NOT NULL,
                    segment TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    source_reference TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    verified_by TEXT,
                    verified_at_utc TEXT,
                    source_bytes BLOB NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS exchange_calendar_days (
                    dataset_sha256 TEXT NOT NULL,
                    session_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    session_start TEXT,
                    session_end TEXT,
                    PRIMARY KEY(dataset_sha256, session_date),
                    FOREIGN KEY(dataset_sha256)
                        REFERENCES exchange_calendar_datasets(dataset_sha256)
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
    def _parse_timestamp(
        value: str, field: str, row_number: int
    ) -> datetime.datetime:
        try:
            parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"row {row_number}: invalid {field}") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"row {row_number}: {field} must include timezone")
        return parsed

    @classmethod
    def _parse_calendar(
        cls, csv_bytes: bytes
    ) -> tuple[str, str, list[tuple[str, str, str | None, str | None]]]:
        if not isinstance(csv_bytes, bytes) or not csv_bytes:
            raise ValueError("calendar CSV must be non-empty bytes")
        try:
            content = csv_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("calendar CSV must be UTF-8") from exc
        reader = csv.DictReader(io.StringIO(content))
        if tuple(reader.fieldnames or ()) != _CALENDAR_COLUMNS:
            raise ValueError(
                "calendar columns must exactly match: "
                + ", ".join(_CALENDAR_COLUMNS)
            )

        rows: list[tuple[str, str, str | None, str | None]] = []
        scope: tuple[str, str] | None = None
        previous_date: datetime.date | None = None
        for row_number, row in enumerate(reader, start=2):
            exchange = row["exchange"].strip().upper()
            segment = row["segment"].strip().upper()
            if exchange not in {"NSE", "BSE", "MCX"}:
                raise ValueError(f"row {row_number}: unsupported exchange")
            if not segment:
                raise ValueError(f"row {row_number}: segment is required")
            current_scope = (exchange, segment)
            if scope is None:
                scope = current_scope
            elif scope != current_scope:
                raise ValueError("one calendar import must contain one exchange/segment")
            try:
                day = datetime.date.fromisoformat(row["session_date"].strip())
            except ValueError as exc:
                raise ValueError(f"row {row_number}: invalid session_date") from exc
            if previous_date is not None and day != previous_date + datetime.timedelta(days=1):
                raise ValueError(
                    f"row {row_number}: calendar must explicitly cover every date "
                    "between its first and last date"
                )
            previous_date = day
            status = row["status"].strip().upper()
            start_value = row["session_start"].strip()
            end_value = row["session_end"].strip()
            if status == "CLOSED":
                if start_value or end_value:
                    raise ValueError(
                        f"row {row_number}: closed day must not have session times"
                    )
                rows.append((day.isoformat(), status, None, None))
            elif status == "OPEN":
                if not start_value or not end_value:
                    raise ValueError(
                        f"row {row_number}: open day requires session start and end"
                    )
                start = cls._parse_timestamp(start_value, "session_start", row_number)
                end = cls._parse_timestamp(end_value, "session_end", row_number)
                if start >= end:
                    raise ValueError(
                        f"row {row_number}: session end must be later than start"
                    )
                rows.append(
                    (day.isoformat(), status, start.isoformat(), end.isoformat())
                )
            else:
                raise ValueError(f"row {row_number}: status must be OPEN or CLOSED")
        if not rows or scope is None:
            raise ValueError("calendar contains no session dates")
        return scope[0], scope[1], rows

    def import_csv(
        self,
        csv_bytes: bytes,
        *,
        provenance: ExchangeCalendarProvenance,
    ) -> ExchangeCalendarImport:
        exchange, segment, rows = self._parse_calendar(csv_bytes)
        digest = hashlib.sha256(csv_bytes).hexdigest()
        verified_at = (
            provenance.verified_at.astimezone(datetime.UTC).isoformat()
            if provenance.verified_at is not None
            else None
        )
        with self._connect() as db:
            if db.execute(
                "SELECT 1 FROM exchange_calendar_datasets WHERE dataset_sha256 = ?",
                (digest,),
            ).fetchone():
                raise ValueError("calendar dataset fingerprint already imported")
            db.execute(
                """INSERT INTO exchange_calendar_datasets VALUES
                (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    digest,
                    exchange,
                    segment,
                    provenance.source_name,
                    provenance.source_reference,
                    provenance.verification_status,
                    provenance.verified_by,
                    verified_at,
                    sqlite3.Binary(csv_bytes),
                ),
            )
            db.executemany(
                """INSERT INTO exchange_calendar_days VALUES (?, ?, ?, ?, ?)""",
                [(digest, *row) for row in rows],
            )
        open_count = sum(row[1] == "OPEN" for row in rows)
        return ExchangeCalendarImport(
            dataset_sha256=digest,
            exchange=exchange,
            segment=segment,
            row_count=len(rows),
            open_sessions=open_count,
            closed_sessions=len(rows) - open_count,
            verification_status=provenance.verification_status,
        )

    def load_sessions(
        self,
        dataset_sha256: str,
        *,
        start_date: datetime.date,
        end_date: datetime.date,
        require_verified: bool = True,
    ) -> tuple[historical_session_validator.TradingSession, ...]:
        if start_date > end_date:
            raise ValueError("start_date must not be after end_date")
        with self._connect() as db:
            dataset = db.execute(
                """SELECT verification_status, source_bytes
                FROM exchange_calendar_datasets WHERE dataset_sha256 = ?""",
                (dataset_sha256,),
            ).fetchone()
            if dataset is None:
                raise ValueError("unknown calendar dataset fingerprint")
            source_bytes = bytes(dataset["source_bytes"])
            if hashlib.sha256(source_bytes).hexdigest() != dataset_sha256:
                raise ValueError("calendar source fingerprint mismatch")
            if require_verified and dataset["verification_status"] != "verified":
                raise ValueError("unverified calendar cannot authorize signal coverage")
            rows = db.execute(
                """SELECT session_start, session_end FROM exchange_calendar_days
                WHERE dataset_sha256 = ? AND status = 'OPEN'
                AND session_date >= ? AND session_date <= ?
                ORDER BY session_date""",
                (dataset_sha256, start_date.isoformat(), end_date.isoformat()),
            ).fetchall()
        return tuple(
            historical_session_validator.TradingSession(
                start=datetime.datetime.fromisoformat(row["session_start"]),
                end=datetime.datetime.fromisoformat(row["session_end"]),
            )
            for row in rows
        )

    def read_provenance(self, dataset_sha256: str) -> ExchangeCalendarProvenance:
        with self._connect() as db:
            row = db.execute(
                """SELECT source_name, source_reference, verification_status,
                verified_by, verified_at_utc, source_bytes
                FROM exchange_calendar_datasets WHERE dataset_sha256 = ?""",
                (dataset_sha256,),
            ).fetchone()
        if row is None:
            raise ValueError("unknown calendar dataset fingerprint")
        source_bytes = bytes(row["source_bytes"])
        if hashlib.sha256(source_bytes).hexdigest() != dataset_sha256:
            raise ValueError("calendar source fingerprint mismatch")
        verified_at = (
            datetime.datetime.fromisoformat(row["verified_at_utc"])
            if row["verified_at_utc"]
            else None
        )
        return ExchangeCalendarProvenance(
            source_name=row["source_name"],
            source_reference=row["source_reference"],
            verification_status=row["verification_status"],
            verified_by=row["verified_by"],
            verified_at=verified_at,
        )
