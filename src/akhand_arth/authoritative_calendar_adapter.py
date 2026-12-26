"""Validate and normalize caller-supplied, versioned exchange calendars.

This module validates calendar structure and provenance metadata. It does not
fetch, authenticate, or certify an exchange calendar as authoritative.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def validate_versioned_exchange_calendar(
    calendar: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a versioned calendar and return sessions for session-integrity checks.

    Required top-level fields: calendar_id, schema_version, provider,
    publication_id, exchange, segment, timezone, retrieved_at,
    effective_from, effective_to, sessions, holidays.
    Each session requires session_id, session_date, open, close and optional
    breaks; session timestamps must be timezone-aware ISO-8601.
    """
    if not isinstance(calendar, Mapping):
        raise ValueError("calendar must be a mapping")
    required = (
        "calendar_id", "schema_version", "provider", "publication_id",
        "exchange", "segment", "timezone", "retrieved_at",
        "effective_from", "effective_to", "sessions", "holidays",
    )
    missing = [field for field in required if field not in calendar]
    if missing:
        raise ValueError("calendar missing required fields: " + ", ".join(missing))

    for field in (
        "calendar_id", "schema_version", "provider", "publication_id",
        "exchange", "segment", "timezone",
    ):
        value = calendar[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")
    try:
        zone = ZoneInfo(calendar["timezone"])
    except (ZoneInfoNotFoundError, TypeError) as exc:
        raise ValueError("timezone must be a valid IANA timezone") from exc

    def aware(value: Any, label: str) -> datetime:
        if not isinstance(value, str):
            raise ValueError(f"{label} must be an ISO-8601 string")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{label} must be valid ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{label} must include a timezone")
        return parsed

    retrieved = aware(calendar["retrieved_at"], "retrieved_at")
    try:
        effective_from = date.fromisoformat(calendar["effective_from"])
        effective_to = date.fromisoformat(calendar["effective_to"])
    except (TypeError, ValueError) as exc:
        raise ValueError("effective dates must be ISO calendar dates") from exc
    if effective_to < effective_from:
        raise ValueError("effective_to must not precede effective_from")

    raw_sessions = calendar["sessions"]
    raw_holidays = calendar["holidays"]
    if isinstance(raw_sessions, (str, bytes)) or not isinstance(raw_sessions, Sequence):
        raise ValueError("sessions must be a sequence")
    if isinstance(raw_holidays, (str, bytes)) or not isinstance(raw_holidays, Sequence):
        raise ValueError("holidays must be a sequence")

    holidays: set[date] = set()
    for item in raw_holidays:
        if not isinstance(item, str):
            raise ValueError("holiday entries must be ISO dates")
        try:
            holidays.add(date.fromisoformat(item))
        except ValueError as exc:
            raise ValueError(f"invalid holiday date: {item}") from exc
        if not effective_from <= date.fromisoformat(item) <= effective_to:
            raise ValueError("holiday date falls outside calendar effective range")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_dates: set[date] = set()
    for index, raw in enumerate(raw_sessions):
        if not isinstance(raw, Mapping):
            raise ValueError(f"session {index} must be a mapping")
        session_id = raw.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError(f"session {index} requires session_id")
        if session_id in seen_ids:
            raise ValueError(f"duplicate session_id: {session_id}")
        seen_ids.add(session_id)
        try:
            session_date = date.fromisoformat(raw["session_date"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"session {session_id} has invalid session_date") from exc
        if not effective_from <= session_date <= effective_to:
            raise ValueError(f"session {session_id} falls outside effective range")
        if session_date in holidays:
            raise ValueError(f"session {session_id} conflicts with declared holiday")
        if session_date in seen_dates:
            raise ValueError(f"multiple sessions on {session_date} require unique date policy")
        seen_dates.add(session_date)

        opened = aware(raw.get("open"), f"session {session_id} open")
        closed = aware(raw.get("close"), f"session {session_id} close")
        if opened.astimezone(zone).date() != session_date:
            raise ValueError(f"session {session_id} open does not match session_date")
        if closed.astimezone(zone).date() != session_date:
            raise ValueError(f"session {session_id} close does not match session_date")
        if closed <= opened:
            raise ValueError(f"session {session_id} close must follow open")

        breaks = raw.get("breaks", [])
        if not isinstance(breaks, list):
            raise ValueError(f"session {session_id} breaks must be a list")
        normalized_breaks: list[dict[str, str]] = []
        for break_index, item in enumerate(breaks):
            if not isinstance(item, Mapping):
                raise ValueError(f"session {session_id} break {break_index} must be a mapping")
            start = aware(item.get("start"), f"session {session_id} break start")
            end = aware(item.get("end"), f"session {session_id} break end")
            if start < opened or end > closed or end <= start:
                raise ValueError(f"session {session_id} break is outside session bounds")
            normalized_breaks.append({"start": start.isoformat(), "end": end.isoformat()})
        ordered_breaks = sorted(normalized_breaks, key=lambda item: item["start"])
        for previous, current in zip(ordered_breaks, ordered_breaks[1:], strict=False):
            if current["start"] < previous["end"]:
                raise ValueError(f"session {session_id} breaks overlap")
        normalized.append({
            "session_id": session_id,
            "exchange": calendar["exchange"],
            "segment": calendar["segment"],
            "open": opened.isoformat(),
            "close": closed.isoformat(),
            "breaks": ordered_breaks,
            "session_date": session_date.isoformat(),
            "session_type": raw.get("session_type", "regular"),
        })

    canonical = {
        "calendar_id": calendar["calendar_id"],
        "schema_version": calendar["schema_version"],
        "provider": calendar["provider"],
        "publication_id": calendar["publication_id"],
        "exchange": calendar["exchange"],
        "segment": calendar["segment"],
        "timezone": calendar["timezone"],
        "retrieved_at": retrieved.isoformat(),
        "effective_from": effective_from.isoformat(),
        "effective_to": effective_to.isoformat(),
        "holidays": sorted(item.isoformat() for item in holidays),
        "sessions": normalized,
    }
    digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "status": "validated",
        "calendar_id": calendar["calendar_id"],
        "schema_version": calendar["schema_version"],
        "exchange": calendar["exchange"],
        "segment": calendar["segment"],
        "timezone": calendar["timezone"],
        "effective_from": effective_from.isoformat(),
        "effective_to": effective_to.isoformat(),
        "holiday_count": len(holidays),
        "session_count": len(normalized),
        "sessions": normalized,
        "calendar_sha256": digest,
        "authority_authenticated": False,
        "calendar_basis": "caller_supplied_versioned_calendar",
        "research_only": True,
        "live_trading_enabled": False,
    }
