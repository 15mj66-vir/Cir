from datetime import UTC, datetime

import pytest

from akhand_arth.portfolio_data_quality_dashboard import (
    _coverage,
    build_portfolio_data_quality_dashboard,
)
from akhand_arth.portfolio_readiness import AssetReadiness, BacktestReadinessReport


def asset(
    *,
    expected_bars=None,
    missing_primary=(),
    missing_secondary=(),
    source_agreement=True,
    signal_eligible=True,
    ready=True,
):
    return AssetReadiness(
        asset="NIFTY",
        instrument_id="NIFTY-TEST",
        primary_source="vendor-A",
        secondary_source="vendor-B",
        primary_bars=3,
        secondary_bars=3,
        matched_bars=3,
        expected_bars=expected_bars,
        missing_primary_timestamps=missing_primary,
        missing_secondary_timestamps=missing_secondary,
        source_agreement=source_agreement,
        signal_eligible=signal_eligible,
        ready=ready,
        reasons=(),
    )


def test_dashboard_aggregates_asset_counts_and_missing_bars():
    report = BacktestReadinessReport(
        interval_seconds=60,
        assets=(
            asset(expected_bars=4, missing_primary=("t4",), missing_secondary=()),
            AssetReadiness(
                **{
                    **asset(
                        expected_bars=None,
                        source_agreement=False,
                        signal_eligible=False,
                        ready=False,
                    ).__dict__,
                    "asset": "BANKNIFTY",
                    "instrument_id": "BANK-TEST",
                    "missing_secondary_timestamps": ("t5", "t6"),
                    "reasons": ("sources disagree",),
                }
            ),
        ),
        ready=False,
        reasons=("BANKNIFTY: sources disagree",),
    )
    dashboard = build_portfolio_data_quality_dashboard(report)
    assert dashboard.total_assets == 2
    assert dashboard.ready_assets == 1
    assert dashboard.blocked_assets == 1
    assert dashboard.signal_eligible_assets == 1
    assert dashboard.source_disagreement_assets == 1
    assert dashboard.assets_with_expected_schedule == 1
    assert dashboard.missing_primary_bars == 1
    assert dashboard.missing_secondary_bars == 2
    assert dashboard.assets[0].primary_coverage_fraction == pytest.approx(0.75)
    assert dashboard.assets[0].secondary_coverage_fraction == pytest.approx(1.0)
    assert dashboard.assets[1].primary_coverage_fraction is None
    assert not dashboard.ready
    assert dashboard.to_dict()["assets"][1]["reasons"] == ("sources disagree",)


def test_dashboard_empty_report_is_not_ready():
    dashboard = build_portfolio_data_quality_dashboard(
        BacktestReadinessReport(60, (), False, ())
    )
    assert dashboard.total_assets == 0
    assert dashboard.blocked_assets == 0
    assert not dashboard.ready


def test_coverage_handles_empty_schedule_and_missing_values():
    assert _coverage(None, 0) is None
    assert _coverage(0, 0) == 1.0
    assert _coverage(0, 1) == 0.0
    assert _coverage(4, 7) == 0.0


def test_readiness_timestamp_normalizer_rejects_naive_and_duplicate_values():
    from akhand_arth.portfolio_readiness import _utc_timestamps

    with pytest.raises(ValueError, match="timezone-aware"):
        _utc_timestamps([datetime(2026, 1, 1)])
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="duplicates"):
        _utc_timestamps([stamp, stamp])
