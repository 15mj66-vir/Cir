import pytest

from akhand_arth.portfolio_risk import (
    PortfolioPosition,
    PortfolioRiskLimits,
    evaluate_portfolio_risk,
)


def limits():
    return PortfolioRiskLimits(capital=2_000_000)


def test_empty_portfolio_is_allowed():
    report = evaluate_portfolio_risk(
        (), limits(), current_equity=2_000_000, peak_equity=2_000_000
    )
    assert report.allowed
    assert report.gross_exposure == 0
    assert report.violations == ()


def test_asset_concentration_blocks_new_risk():
    positions = (
        PortfolioPosition("NIFTY", 800_000, 2_000),
    )
    report = evaluate_portfolio_risk(
        positions, limits(), current_equity=2_000_000, peak_equity=2_000_000
    )
    assert not report.allowed
    assert "NIFTY: asset concentration limit exceeded" in report.violations


def test_total_open_risk_limit_blocks_new_risk():
    positions = (
        PortfolioPosition("NIFTY", 100_000, 12_000),
        PortfolioPosition("BANKNIFTY", 100_000, 10_000),
    )
    report = evaluate_portfolio_risk(
        positions, limits(), current_equity=2_000_000, peak_equity=2_000_000
    )
    assert not report.allowed
    assert "total open planned risk limit exceeded" in report.violations


def test_emergency_drawdown_threshold_blocks_new_risk():
    report = evaluate_portfolio_risk(
        (PortfolioPosition("NIFTY", 100_000, 1_000),),
        limits(),
        current_equity=1_970_000,
        peak_equity=2_000_000,
    )
    assert not report.allowed
    assert report.current_drawdown_fraction == pytest.approx(0.015)
    assert "emergency drawdown threshold reached; block new risk" in report.violations


def test_multiple_positions_same_asset_aggregate_concentration():
    positions = (
        PortfolioPosition("NIFTY", 400_000, 1_000),
        PortfolioPosition("NIFTY", 400_000, 1_000),
    )
    report = evaluate_portfolio_risk(
        positions, limits(), current_equity=2_000_000, peak_equity=2_000_000
    )
    assert not report.allowed
    assert report.asset_weights["NIFTY"] == pytest.approx(0.4)


def test_invalid_negative_market_value_is_rejected():
    with pytest.raises(ValueError, match="market value"):
        evaluate_portfolio_risk(
            (PortfolioPosition("NIFTY", -1, 0),),
            limits(),
            current_equity=2_000_000,
            peak_equity=2_000_000,
        )


def test_drawdown_is_zero_when_equity_exceeds_peak():
    report = evaluate_portfolio_risk(
        (), limits(), current_equity=2_100_000, peak_equity=2_000_000
    )
    assert report.current_drawdown_fraction == 0



def test_gross_exposure_limit_blocks_leveraged_portfolio():
    positions = (
        PortfolioPosition("NIFTY", 1_100_000, 2_000),
    )
    gross_only_limits = PortfolioRiskLimits(
        capital=2_000_000, max_asset_weight=1.0
    )
    report = evaluate_portfolio_risk(
        positions, gross_only_limits,
        current_equity=2_000_000, peak_equity=2_000_000
    )
    assert not report.allowed
    assert "gross exposure limit exceeded" in report.violations
