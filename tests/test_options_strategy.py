from datetime import UTC, datetime

import pytest

from akhand_arth.options_payoff import OptionLeg
from akhand_arth.options_portfolio import OptionPosition
from akhand_arth.options_strategy import (
    ScenarioShock,
    analyze_option_strategy,
)

AS_OF = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def market_position(leg, instrument_id):
    return OptionPosition(
        instrument_id=instrument_id,
        kind=leg.option_type,
        spot=100,
        strike=leg.strike,
        time_years=0.25,
        rate=0.04,
        volatility=0.2,
        signed_quantity=leg.quantity if leg.side == "buy" else -leg.quantity,
        multiplier=leg.multiplier,
        market_data_source="test-feed",
        market_data_as_of=AS_OF,
    )


def test_integrated_strategy_analysis_combines_payoff_greeks_and_scenarios():
    legs = (
        OptionLeg("put", "buy", 95, 2.0, multiplier=10),
        OptionLeg("call", "buy", 105, 2.0, multiplier=10),
    )
    positions = (
        market_position(legs[0], "P95"),
        market_position(legs[1], "C105"),
    )
    report = analyze_option_strategy(
        "long-strangle",
        legs,
        positions,
        AS_OF,
        [80, 95, 100, 105, 120],
        [ScenarioShock("up-vol-up", 0.03, 0.04)],
        breakeven_lower=50,
        breakeven_upper=150,
    )
    assert report.strategy_name == "long-strangle"
    assert len(report.payoff) == 5
    assert len(report.breakevens) == 2
    assert "delta" in report.portfolio_greeks.net_exposure
    assert "up-vol-up" in report.scenario_pnl


def test_strategy_rejects_leg_market_data_mismatch():
    leg = OptionLeg("call", "buy", 100, 5, multiplier=10)
    wrong = OptionPosition(
        instrument_id="WRONG",
        kind="call",
        spot=100,
        strike=110,
        time_years=0.25,
        rate=0.04,
        volatility=0.2,
        signed_quantity=1,
        multiplier=10,
        market_data_source="test-feed",
        market_data_as_of=AS_OF,
    )
    with pytest.raises(ValueError, match="mismatch"):
        analyze_option_strategy("bad", [leg], [wrong], AS_OF, [90, 100, 110])


def test_strategy_requires_aligned_legs_and_market_positions():
    leg = OptionLeg("call", "buy", 100, 5)
    with pytest.raises(ValueError, match="one market-data position"):
        analyze_option_strategy("missing", [leg], [], AS_OF, [90, 100, 110])


def test_strategy_rejects_duplicate_scenario_names():
    leg = OptionLeg("call", "buy", 100, 5, multiplier=10)
    pos = market_position(leg, "C100")
    shock = ScenarioShock("same", 0.01, 0.01)
    with pytest.raises(ValueError, match="unique"):
        analyze_option_strategy(
            "duplicate",
            [leg],
            [pos],
            AS_OF,
            [90, 100, 110],
            [shock, shock],
        )


def test_strategy_sizing_applies_half_percent_cap_and_costs():
    from akhand_arth.options_strategy import size_option_strategy

    sized = size_option_strategy(
        capital=2_000_000,
        max_loss_per_strategy_unit=2_000,
        estimated_round_trip_cost_per_unit=100,
    )
    assert sized.contracts == 4
    assert sized.total_planned_risk == 8_400
    assert sized.total_planned_risk <= 10_000


def test_strategy_sizing_rejects_risk_above_half_percent():
    from akhand_arth.options_strategy import size_option_strategy

    with pytest.raises(ValueError, match="0.5%"):
        size_option_strategy(2_000_000, 1_000, 0, risk_fraction=0.01)
