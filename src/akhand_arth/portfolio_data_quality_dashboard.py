"""Compact portfolio-wide dashboard summary for historical data quality."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .portfolio_readiness import BacktestReadinessReport


@dataclass(frozen=True)
class AssetQualitySummary:
    asset: str
    instrument_id: str
    primary_bars: int
    secondary_bars: int
    matched_bars: int
    expected_bars: int | None
    primary_coverage_fraction: float | None
    secondary_coverage_fraction: float | None
    source_agreement: bool
    signal_eligible: bool
    ready: bool
    missing_primary_bars: int
    missing_secondary_bars: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PortfolioDataQualityDashboard:
    total_assets: int
    ready_assets: int
    blocked_assets: int
    signal_eligible_assets: int
    source_disagreement_assets: int
    assets_with_expected_schedule: int
    missing_primary_bars: int
    missing_secondary_bars: int
    ready: bool
    assets: tuple[AssetQualitySummary, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-compatible dashboard snapshot."""
        return asdict(self)


def _coverage(expected: int | None, missing: int) -> float | None:
    if expected is None:
        return None
    if expected <= 0:
        return 1.0 if missing == 0 else 0.0
    return max(0.0, (expected - missing) / expected)


def build_portfolio_data_quality_dashboard(
    report: BacktestReadinessReport,
) -> PortfolioDataQualityDashboard:
    """Summarize readiness without weakening any underlying asset-level gate."""
    assets = tuple(
        AssetQualitySummary(
            asset=item.asset,
            instrument_id=item.instrument_id,
            primary_bars=item.primary_bars,
            secondary_bars=item.secondary_bars,
            matched_bars=item.matched_bars,
            expected_bars=item.expected_bars,
            primary_coverage_fraction=_coverage(
                item.expected_bars, len(item.missing_primary_timestamps)
            ),
            secondary_coverage_fraction=_coverage(
                item.expected_bars, len(item.missing_secondary_timestamps)
            ),
            source_agreement=item.source_agreement,
            signal_eligible=item.signal_eligible,
            ready=item.ready,
            missing_primary_bars=len(item.missing_primary_timestamps),
            missing_secondary_bars=len(item.missing_secondary_timestamps),
            reasons=item.reasons,
        )
        for item in report.assets
    )
    return PortfolioDataQualityDashboard(
        total_assets=len(assets),
        ready_assets=sum(item.ready for item in assets),
        blocked_assets=sum(not item.ready for item in assets),
        signal_eligible_assets=sum(item.signal_eligible for item in assets),
        source_disagreement_assets=sum(not item.source_agreement for item in assets),
        assets_with_expected_schedule=sum(item.expected_bars is not None for item in assets),
        missing_primary_bars=sum(item.missing_primary_bars for item in assets),
        missing_secondary_bars=sum(item.missing_secondary_bars for item in assets),
        ready=report.ready and bool(assets) and all(item.ready for item in assets),
        assets=assets,
    )
