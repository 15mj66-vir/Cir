"""Explicit, versioned exchange-session calendar validation.

No weekday or session hours are inferred. A date must be present in the supplied
calendar coverage, including explicit CLOSED rows, before a timestamp is accepted.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from .contracts import Contract
from .market_data import Venue


class SessionStatus:
    OPEN = "open"
    CLOSED = "closed"


class SessionRecord(Contract):
    session_date: date
    venue: Venue
    status: str
    timezone_name: str = Field(min_length=1)
    open_time: time | None = None
    close_time: time | None = None
    session_type: str = "regular"

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in {SessionStatus.OPEN, SessionStatus.CLOSED}:
            raise ValueError("status must be open or closed")
        return value

    @model_validator(mode="after")
    def valid_hours(self) -> SessionRecord:
        try:
            ZoneInfo(self.timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("unknown IANA timezone") from exc
        if self.status == SessionStatus.OPEN:
            if self.open_time is None or self.close_time is None:
                raise ValueError("open sessions require open_time and close_time")
            if self.open_time >= self.close_time:
                raise ValueError("session open_time must precede close_time")
        elif self.open_time is not None or self.close_time is not None:
            raise ValueError("closed sessions must not define trading hours")
        return self


class CalendarReport(Contract):
    eligible: bool
    reasons: list[str] = Field(default_factory=list)
    source: str
    as_of: date
    checked_at: datetime
    session_type: str | None = None


class MarketCalendar:
    """Calendar with explicit coverage, provenance, and per-venue session rows."""

    def __init__(
        self,
        records: list[SessionRecord],
        *,
        source: str,
        as_of: date,
        covered_from: date,
        covered_to: date,
        entitled: bool,
    ) -> None:
        if not source.strip():
            raise ValueError("calendar source is required")
        if covered_from > covered_to:
            raise ValueError("calendar coverage range is invalid")
        if not records:
            raise ValueError("calendar must contain explicit open/closed rows")
        self.source = source
        self.as_of = as_of
        self.covered_from = covered_from
        self.covered_to = covered_to
        self.entitled = entitled
        self._records: dict[tuple[Venue, date], SessionRecord] = {}
        for record in records:
            key = (record.venue, record.session_date)
            if key in self._records:
                raise ValueError("duplicate venue/session date in calendar")
            if not covered_from <= record.session_date <= covered_to:
                raise ValueError("calendar row lies outside declared coverage")
            self._records[key] = record

    @classmethod
    def from_csv(
        cls,
        path: str | Path,
        *,
        source: str,
        as_of: date,
        covered_from: date,
        covered_to: date,
        entitled: bool,
    ) -> MarketCalendar:
        """Import explicit session rows from a CSV file."""
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = []
            for raw in csv.DictReader(handle):
                row = {str(k).strip(): (v.strip() if isinstance(v, str) else v)
                       for k, v in raw.items() if k is not None}
                rows.append(SessionRecord.model_validate({
                    "session_date": row.get("session_date"),
                    "venue": row.get("venue"),
                    "status": row.get("status"),
                    "timezone_name": row.get("timezone_name"),
                    "open_time": row.get("open_time") or None,
                    "close_time": row.get("close_time") or None,
                    "session_type": row.get("session_type") or "regular",
                }))
        return cls(
            rows, source=source, as_of=as_of, covered_from=covered_from,
            covered_to=covered_to, entitled=entitled,
        )

    def check(self, venue: Venue, timestamp: datetime) -> CalendarReport:
        reasons: list[str] = []
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            reasons.append("timestamp must be timezone-aware")
            return CalendarReport(
                eligible=False, reasons=reasons, source=self.source, as_of=self.as_of,
                checked_at=datetime.now().astimezone(),
            )
        candidates = [
            item for (item_venue, _), item in self._records.items()
            if item_venue is venue
            and timestamp.astimezone(ZoneInfo(item.timezone_name)).date() == item.session_date
        ]
        if len(candidates) > 1:
            reasons.append("ambiguous calendar rows for timestamp")
            record = None
            local = timestamp
        elif candidates:
            record = candidates[0]
            local = timestamp.astimezone(ZoneInfo(record.timezone_name))
        else:
            record = None
            local = timestamp
        local_date = local.date()
        if not self.covered_from <= local_date <= self.covered_to:
            reasons.append("timestamp is outside declared calendar coverage")
        elif record is None:
            reasons.append("calendar row missing for venue and date")
        elif not self.entitled:
            reasons.append("calendar entitlement is not verified")
        elif record.status == SessionStatus.CLOSED:
            reasons.append("venue is explicitly closed")
        else:
            zone = ZoneInfo(record.timezone_name)
            start = datetime.combine(local_date, record.open_time, tzinfo=zone)
            end = datetime.combine(local_date, record.close_time, tzinfo=zone)
            if not start <= local < end:
                reasons.append("timestamp is outside the declared trading session")
        return CalendarReport(
            eligible=not reasons,
            reasons=reasons,
            source=self.source,
            as_of=self.as_of,
            checked_at=datetime.now().astimezone(),
            session_type=(
                record.session_type
                if record and record.status == SessionStatus.OPEN
                else None
            ),
        )
