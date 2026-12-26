"""Auditable historical-data readiness report for portfolio backtesting.

This report does not infer exchange sessions or fabricate expected bars. An
optional expected timestamp schedule must be supplied by a separately verified
calendar/session source when coverage completeness is required.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from .historical_reconciliation import ReconciliationReport
from .historical_store import HistoricalBarStore, HistoricalStoreError


@dataclass(frozen=True)
class AssetReadiness:
    asset: str
    instrument_id: str
    primary_source: str
    secondary_source: str
    primary_bars: int
    secondary_bars: int
    matched_bars: int
    expected_bars: int | None
    missing_primary_timestamps: tuple[str, ...]
    missing_secondary_timestamps: tuple[str, ...]
    source_agreement: bool
    signal_eligible: bool
    ready: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class BacktestReadinessReport:
    interval_seconds: int
    assets: tuple[AssetReadiness, ...]
    ready: bool
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-compatible report without hiding failure reasons."""
        return asdict(self)


def _utc_timestamps(values: Sequence[datetime]) -> tuple[str, ...]:
    normalized: list[str] = []
    for stamp in values:
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("expected timestamps must be timezone-aware")
        normalized.append(stamp.astimezone(UTC).isoformat())
    if len(set(normalized)) != len(normalized):
        raise ValueError("expected timestamps cannot contain duplicates")
    return tuple(sorted(normalized))


def build_backtest_readiness_report(
    store: HistoricalBarStore,
    instrument_ids: Mapping[str, str],
    interval: timedelta,
    *,
    primary_source: str,
    secondary_source: str,
    reconciliations: Mapping[str, ReconciliationReport],
    expected_timestamps: Mapping[str, Sequence[datetime]] | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> BacktestReadinessReport:
    """Assess each asset; ready requires two eligible aligned sources and reconciliation.

    Expected timestamps are optional because exchange closures and special
    sessions must come from an explicitly verified calendar, not inference.
    """
    seconds = int(interval.total_seconds())
    if seconds <= 0 or interval.total_seconds() != seconds:
        raise ValueError("interval must be a whole positive number of seconds")
    if not primary_source.strip() or not secondary_source.strip():
        raise ValueError("both source names are required")
    if primary_source == secondary_source:
        raise ValueError("source names must be distinct")
    if not instrument_ids:
        raise ValueError("at least one instrument is required")
    if set(reconciliations) != set(instrument_ids):
        raise ValueError("one reconciliation report is required for every asset")
    if expected_timestamps is not None and not set(expected_timestamps).issubset(instrument_ids):
        raise ValueError("expected timestamp schedules contain unknown assets")

    assets: list[AssetReadiness] = []
    for asset, instrument_id in instrument_ids.items():
        reasons: list[str] = []
        report = reconciliations[asset]
        if report.instrument_id != instrument_id or report.interval_seconds != seconds:
            reasons.append("reconciliation instrument or interval does not match")
        if report.primary_source != primary_source or report.secondary_source != secondary_source:
            reasons.append("reconciliation source identities do not match")
        if not report.eligible_for_signal:
            reasons.extend(report.reasons or ["source reconciliation is not signal-eligible"])
        if report.discrepancies:
            reasons.append("source value discrepancies remain")
        if report.primary_only_timestamps or report.secondary_only_timestamps:
            reasons.append("source timestamp coverage differs")

        try:
            p_rows = store.load_signal_eligible(
                instrument_id, interval, source_name=primary_source, start=start, end=end
            )
            s_rows = store.load_signal_eligible(
                instrument_id, interval, source_name=secondary_source, start=start, end=end
            )
            p_times = tuple(str(row["time"]) for row in p_rows)
            s_times = tuple(str(row["time"]) for row in s_rows)
        except (HistoricalStoreError, ValueError) as exc:
            p_rows = []
            s_rows = []
            p_times = ()
            s_times = ()
            reasons.append(str(exc))

        p_utc = tuple(
            datetime.fromisoformat(value).astimezone(UTC).isoformat()
            for value in p_times
        )
        s_utc = tuple(
            datetime.fromisoformat(value).astimezone(UTC).isoformat()
            for value in s_times
        )
        if p_utc != s_utc:
            reasons.append("stored source timestamps do not match")
        if len(p_utc) != report.matched_bars:
            reasons.append("stored bar count does not match reconciliation report")
        if p_utc != tuple(report.matched_timestamps):
            reasons.append("stored timestamps do not match reconciliation report")

        expected = None
        missing_p: tuple[str, ...] = ()
        missing_s: tuple[str, ...] = ()
        if expected_timestamps is not None and asset in expected_timestamps:
            expected = _utc_timestamps(expected_timestamps[asset])
            missing_p = tuple(sorted(set(expected) - set(p_utc)))
            missing_s = tuple(sorted(set(expected) - set(s_utc)))
            if missing_p or missing_s:
                reasons.append("expected timestamp coverage is incomplete")

        if len(p_utc) < 3:
            reasons.append("at least three common stored bars are required")
        agreement = (
            report.eligible_for_signal
            and not report.discrepancies
            and not report.primary_only_timestamps
            and not report.secondary_only_timestamps
            and p_utc == s_utc
            and p_utc == tuple(report.matched_timestamps)
        )
        eligible = bool(p_rows and s_rows) and agreement
        asset_ready = eligible and not reasons
        assets.append(
            AssetReadiness(
                asset=asset,
                instrument_id=instrument_id,
                primary_source=primary_source,
                secondary_source=secondary_source,
                primary_bars=len(p_rows),
                secondary_bars=len(s_rows),
                matched_bars=report.matched_bars,
                expected_bars=len(expected) if expected is not None else None,
                missing_primary_timestamps=missing_p,
                missing_secondary_timestamps=missing_s,
                source_agreement=agreement,
                signal_eligible=eligible,
                ready=asset_ready,
                reasons=tuple(dict.fromkeys(reasons)),
            )
        )

    overall_reasons = tuple(
        f"{item.asset}: {reason}" for item in assets for reason in item.reasons
    )
    return BacktestReadinessReport(
        interval_seconds=seconds,
        assets=tuple(assets),
        ready=bool(assets) and all(item.ready for item in assets),
        reasons=overall_reasons,
    )
