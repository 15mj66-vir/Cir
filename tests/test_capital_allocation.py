import pytest

from akhand_arth.capital_allocation import (
    AllocationCandidate,
    CapitalAllocationConstraints,
    build_capital_allocation,
)
from akhand_arth.portfolio_risk import PortfolioPosition


def constraints():
    return CapitalAllocationConstraints(capital=2_000_000)


def candidates():
    return (
        AllocationCandidate("NIFTY", 0.6, 0.01, 1_000_000),
        AllocationCandidate("BANK", 0.4, 0.01, 1_000_000),
    )


def build(items=None, *, existing=(), current=2_000_000, peak=2_000_000):
    return build_capital_allocation(
        candidates() if items is None else items,
        constraints(),
        existing_positions=existing,
        current_equity=current,
        peak_equity=peak,
    )


def test_allocation_reserves_cash_and_respects_asset_caps():
    report = build()
    assert report.allowed
    assert report.reserved_cash == pytest.approx(200_000)
    assert report.allocations["NIFTY"].allocation_amount == pytest.approx(700_000)
    assert report.allocations["BANK"].allocation_amount == pytest.approx(700_000)
    assert report.proposed_exposure == pytest.approx(1_400_000)
    assert report.remaining_cash == pytest.approx(600_000)


def test_liquidity_capacity_limits_one_asset_and_redistributes():
    items = (
        AllocationCandidate("NIFTY", 0.6, 0.001, 200_000),
        AllocationCandidate("BANK", 0.4, 0.001, 1_000_000),
    )
    report = build(items)
    assert report.allowed
    assert report.allocations["NIFTY"].allocation_amount == pytest.approx(200_000)
    assert report.allocations["BANK"].allocation_amount == pytest.approx(700_000)


def test_existing_position_consumes_concentration_and_gross_budget():
    existing = (PortfolioPosition("NIFTY", 500_000, 2_000),)
    report = build(existing=existing)
    assert report.allowed
    assert report.allocations["NIFTY"].allocation_amount == pytest.approx(200_000)
    assert report.existing_exposure == pytest.approx(500_000)


def test_existing_risk_breach_fails_closed():
    existing = (PortfolioPosition("NIFTY", 100_000, 20_000),)
    report = build(existing=existing)
    assert not report.allowed
    assert not report.allocations
    assert any("existing portfolio" in item for item in report.violations)


def test_aggregate_risk_budget_scales_proposed_allocations():
    items = (
        AllocationCandidate("A", 0.5, 0.02, 1_000_000),
        AllocationCandidate("B", 0.5, 0.02, 1_000_000),
    )
    report = build(items)
    assert report.allowed
    assert report.total_planned_risk <= 20_000 + 1e-7
    assert report.proposed_exposure == pytest.approx(1_000_000)


def test_emergency_drawdown_blocks_new_allocation():
    report = build(current=1_968_000)
    assert not report.allowed
    assert not report.allocations
    assert (
        "existing portfolio: emergency drawdown threshold reached; block new risk"
        in report.violations
    )


def test_duplicate_assets_and_invalid_inputs_are_rejected():
    duplicate = (
        AllocationCandidate("A", 0.5, 0.01, 100_000),
        AllocationCandidate("A", 0.5, 0.01, 100_000),
    )
    with pytest.raises(ValueError, match="unique"):
        build(duplicate)
    with pytest.raises(ValueError, match="positive"):
        build((AllocationCandidate("A", 0, 0.01, 100_000),))
