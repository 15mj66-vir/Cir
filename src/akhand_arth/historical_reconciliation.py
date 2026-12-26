"""Independent historical OHLCV source reconciliation.

This module compares two separately ingested datasets. It never averages,
repairs, or silently chooses between disagreeing sources.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .historical_data import HistoricalDataResult


@dataclass(frozen=True)
class BarDiscrepancy:
    timestamp: str
    field: str
    primary_value: float | None
    secondary_value: float | None
    difference_bps: float | None


@dataclass
class ReconciliationReport:
    eligible_for_signal: bool
    primary_source: str
    secondary_source: str
    matched_bars: int
    instrument_id: str = ""
    interval_seconds: int = 0
    matched_timestamps: list[str] = field(default_factory=list)
    primary_only_timestamps: list[str] = field(default_factory=list)
    secondary_only_timestamps: list[str] = field(default_factory=list)
    discrepancies: list[BarDiscrepancy] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def report_id(self) -> str:
        """Stable content identity for this exact reconciliation evidence."""
        payload = {
            "eligible_for_signal": self.eligible_for_signal,
            "primary_source": self.primary_source,
            "secondary_source": self.secondary_source,
            "instrument_id": self.instrument_id,
            "interval_seconds": self.interval_seconds,
            "matched_bars": self.matched_bars,
            "matched_timestamps": self.matched_timestamps,
            "primary_only_timestamps": self.primary_only_timestamps,
            "secondary_only_timestamps": self.secondary_only_timestamps,
            "discrepancies": [
                {
                    "timestamp": item.timestamp,
                    "field": item.field,
                    "primary_value": item.primary_value,
                    "secondary_value": item.secondary_value,
                    "difference_bps": item.difference_bps,
                }
                for item in self.discrepancies
            ],
            "reasons": self.reasons,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _key(timestamp: datetime) -> str:
    return timestamp.astimezone(UTC).isoformat()


def _bps(left: float, right: float) -> float:
    denominator = max(abs(left), abs(right), 1e-12)
    return abs(left - right) / denominator * 10_000


def reconcile_historical_sources(
    primary: HistoricalDataResult,
    secondary: HistoricalDataResult,
    *,
    price_tolerance_bps: float = 1.0,
    volume_tolerance_bps: float = 5.0,
) -> ReconciliationReport:
    """Compare two source datasets; any gap or tolerance breach blocks signals."""
    if price_tolerance_bps < 0 or volume_tolerance_bps < 0:
        raise ValueError("reconciliation tolerances cannot be negative")
    p = primary.provenance
    s = secondary.provenance
    report = ReconciliationReport(
        eligible_for_signal=False,
        primary_source=p.source_name,
        secondary_source=s.source_name,
        matched_bars=0,
        instrument_id=p.instrument_id,
        interval_seconds=int(p.interval.total_seconds()),
    )
    if p.source_name == s.source_name:
        report.reasons.append("sources must have distinct source names")
    if p.instrument_id != s.instrument_id:
        report.reasons.append("instrument identifiers do not match")
    if p.interval != s.interval:
        report.reasons.append("bar intervals do not match")
    if p.timezone_name != s.timezone_name:
        report.reasons.append("declared source timezones do not match")
    if not primary.report.eligible_for_research or not secondary.report.eligible_for_research:
        report.reasons.append("one or both datasets are research-ineligible")
    if not primary.report.eligible_for_signal or not secondary.report.eligible_for_signal:
        report.reasons.append("one or both datasets are not signal-eligible")

    primary_map = {_key(bar.time): bar for bar in primary.bars}
    secondary_map = {_key(bar.time): bar for bar in secondary.bars}
    p_keys, s_keys = set(primary_map), set(secondary_map)
    report.primary_only_timestamps = sorted(p_keys - s_keys)
    report.secondary_only_timestamps = sorted(s_keys - p_keys)
    if report.primary_only_timestamps or report.secondary_only_timestamps:
        report.reasons.append("source timestamp coverage differs")

    fields = ("open", "high", "low", "close", "volume")
    for timestamp in sorted(p_keys & s_keys):
        report.matched_bars += 1
        report.matched_timestamps.append(timestamp)
        left, right = primary_map[timestamp], secondary_map[timestamp]
        for name in fields:
            a, b = float(getattr(left, name)), float(getattr(right, name))
            difference = _bps(a, b)
            tolerance = volume_tolerance_bps if name == "volume" else price_tolerance_bps
            if difference > tolerance:
                report.discrepancies.append(
                    BarDiscrepancy(timestamp, name, a, b, difference)
                )
    if report.discrepancies:
        report.reasons.append("source values exceed configured reconciliation tolerances")
    if report.matched_bars == 0:
        report.reasons.append("no overlapping bars to reconcile")
    report.eligible_for_signal = not report.reasons
    return report
