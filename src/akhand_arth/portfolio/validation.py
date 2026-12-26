"""Fail-closed validation for daily historical bars before portfolio statistics."""
from __future__ import annotations

from collections import csv
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from math import isfinite

from .data import DailyBar


@dataclass(frozen=True)
class DailyDataValidationReport:
    eligible: bool
    accepted_bars: tuple[DailyBar, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    observations_by_symbol: dict[str, int]
    common_return_observations: int
    rejected_bar_count: int


def load_exchange_sessions_csv(
    path: str | Path,
    *,
    symbols_to_venues: Mapping[str, str],
    as_of: date,
    max_calendar_age_days: int = 365,
) -> dict[str, tuple[date, ...]]:
    """Load a dated exchange session calendar and map sessions to portfolio symbols.

    CSV columns: venue,session_date,source,source_as_of,entitlement_verified.
    The calendar source must be explicitly identified; no holidays are inferred.
    """
    if max_calendar_age_days < 0:
        raise ValueError("max_calendar_age_days cannot be negative")
    if not symbols_to_venues:
        raise ValueError("symbols_to_venues cannot be empty")
    required = {
        "venue", "session_date", "source", "source_as_of", "entitlement_verified"
    }
    venue_sessions: dict[str, set[date]] = defaultdict(set)
    source_dates: set[date] = set()
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("exchange calendar CSV is missing required columns")
        for row in reader:
            venue = row["venue"].strip().upper()
            source = row["source"].strip()
            if not venue or not source:
                raise ValueError("calendar venue and source are required")
            if row["entitlement_verified"].strip().lower() not in {"1", "true", "yes"}:
                raise ValueError("exchange calendar source is not verified")
            session = date.fromisoformat(row["session_date"])
            source_as_of = date.fromisoformat(row["source_as_of"])
            if session > as_of:
                raise ValueError("calendar contains a future session beyond requested as_of")
            source_dates.add(source_as_of)
            if session in venue_sessions[venue]:
                raise ValueError(f"duplicate calendar session: {venue} {session}")
            venue_sessions[venue].add(session)
    if len(source_dates) != 1:
        raise ValueError("calendar rows must share one source_as_of date")
    source_date = source_dates.pop()
    calendar_age = (as_of - source_date).days
    if calendar_age < 0 or calendar_age > max_calendar_age_days:
        raise ValueError("exchange session calendar is stale for requested as_of")
    output: dict[str, tuple[date, ...]] = {}
    for symbol, venue in symbols_to_venues.items():
        sessions = venue_sessions.get(venue.strip().upper())
        if not sessions:
            raise ValueError(f"calendar has no sessions for venue {venue}")
        output[symbol.strip().upper()] = tuple(sorted(sessions))
    return output


class DailyDataValidator:
    """Validate provenance, entitlement, adjustments, chronology and calendar coverage.

    Expected sessions must come from a dated exchange calendar supplied by the caller.
    The validator never invents holidays, forward-fills, or treats weekends as sessions.
    """

    def validate(
        self,
        bars: Iterable[DailyBar],
        *,
        symbols: Sequence[str],
        minimum_return_observations: int = 60,
        require_entitlement: bool = True,
        require_adjusted: bool = True,
        reject_synthetic_sources: bool = True,
        expected_sessions: Mapping[str, Sequence[date]] | None = None,
    ) -> DailyDataValidationReport:
        if minimum_return_observations < 2:
            raise ValueError("minimum_return_observations must be at least 2")
        selected = tuple(dict.fromkeys(symbol.strip().upper() for symbol in symbols))
        if len(selected) < 2 or any(not symbol for symbol in selected):
            raise ValueError("at least two non-empty unique symbols are required")
        incoming = list(bars)
        errors: set[str] = set()
        warnings: set[str] = set()
        grouped: dict[str, list[DailyBar]] = defaultdict(list)
        rejected = 0
        for bar in incoming:
            if bar.symbol not in selected:
                continue
            if not isfinite(bar.close) or not isfinite(bar.fx_to_inr):
                errors.add(f"{bar.symbol}: non-finite price or FX")
                rejected += 1
                continue
            if bar.close <= 0 or bar.fx_to_inr <= 0:
                errors.add(f"{bar.symbol}: non-positive close or FX")
                rejected += 1
                continue
            if require_entitlement and not bar.entitlement_verified:
                errors.add(f"{bar.symbol}: data entitlement is not verified")
                rejected += 1
                continue
            if require_adjusted and not bar.adjusted:
                errors.add(f"{bar.symbol}: corporate-action adjustment is not verified")
                rejected += 1
                continue
            source = bar.source.lower()
            if reject_synthetic_sources and any(
                marker in source for marker in ("synthetic", "fixture", "test")
            ):
                errors.add(f"{bar.symbol}: synthetic/test source is not production eligible")
                rejected += 1
                continue
            grouped[bar.symbol].append(bar)

        observations: dict[str, int] = {}
        accepted: list[DailyBar] = []
        price_dates: dict[str, set[date]] = {}
        for symbol in selected:
            series = grouped.get(symbol, [])
            input_dates = [bar.session_date for bar in series]
            if input_dates != sorted(input_dates):
                errors.add(f"{symbol}: out-of-order daily sessions")
            by_date: dict[date, DailyBar] = {}
            for bar in series:
                if bar.session_date in by_date:
                    errors.add(f"{symbol}: duplicate session {bar.session_date}")
                    rejected += 1
                    continue
                by_date[bar.session_date] = bar
            ordered = [by_date[day] for day in sorted(by_date)]
            observations[symbol] = len(ordered)
            if len(ordered) < minimum_return_observations + 1:
                errors.add(
                    f"{symbol}: requires at least {minimum_return_observations + 1} "
                    f"eligible daily bars; got {len(ordered)}"
                )
            if expected_sessions is None or symbol not in expected_sessions:
                errors.add(f"{symbol}: dated exchange session calendar is required")
            else:
                expected = set(expected_sessions[symbol])
                actual = set(by_date)
                missing = sorted(expected - actual)
                unexpected = sorted(actual - expected)
                if missing:
                    errors.add(
                        f"{symbol}: missing {len(missing)} expected exchange sessions"
                    )
                if unexpected:
                    errors.add(
                        f"{symbol}: {len(unexpected)} bars fall outside supplied session calendar"
                    )
            price_dates[symbol] = set(by_date)
            accepted.extend(ordered)

        common_price_dates = (
            set.intersection(*(price_dates.get(symbol, set()) for symbol in selected))
            if all(symbol in price_dates for symbol in selected)
            else set()
        )
        if any(price_dates.get(symbol, set()) != common_price_dates for symbol in selected):
            errors.add(
                "session calendars are not aligned across selected instruments; "
                "daily returns would cover different intervals"
            )
        common_count = max(0, len(common_price_dates) - 1)
        if common_count < minimum_return_observations:
            errors.add(
                f"common calendar alignment: requires {minimum_return_observations} "
                f"common return sessions; got {common_count}"
            )
        if len({bar.currency for bar in accepted}) > 1:
            warnings.add(
                "multi-currency portfolio: validate point-in-time FX and common valuation cut-off"
            )
        return DailyDataValidationReport(
            eligible=not errors,
            accepted_bars=tuple(sorted(
                accepted, key=lambda bar: (bar.session_date, bar.symbol)
            )),
            errors=tuple(sorted(errors)),
            warnings=tuple(sorted(warnings)),
            observations_by_symbol=observations,
            common_return_observations=common_count,
            rejected_bar_count=rejected,
        )
