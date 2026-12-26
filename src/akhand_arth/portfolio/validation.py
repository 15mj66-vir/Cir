"""Fail-closed validation for daily historical bars before portfolio statistics."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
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
            if expected_sessions is not None and symbol in expected_sessions:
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
        if expected_sessions is None:
            warnings.add(
                "exchange-session completeness not proven: provide dated calendars for each venue"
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
