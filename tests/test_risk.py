from random import Random

import pytest
from pydantic import ValidationError

from akhand_arth.contracts import RiskRequest, Side
from akhand_arth.risk import evaluate_risk


def test_risk_respects_half_percent_including_costs():
    result = evaluate_risk(
        RiskRequest(
            capital=2_000_000,
            entry_price=100,
            stop_price=95,
            quantity_multiplier=1,
            estimated_round_trip_cost=100,
        )
    )
    assert result.allowed is True
    assert result.max_planned_loss == 10_000
    assert result.estimated_loss <= 10_000
    assert result.quantity == 1980


def test_risk_denies_when_costs_exceed_budget():
    result = evaluate_risk(
        RiskRequest(
            capital=2_000_000, entry_price=100, stop_price=95, estimated_round_trip_cost=10_001
        )
    )
    assert result.allowed is False
    assert result.quantity == 0


def test_risk_denies_zero_stop_distance():
    result = evaluate_risk(RiskRequest(capital=2_000_000, entry_price=100, stop_price=100))
    assert result.allowed is False


def test_missing_cost_is_denied():
    result = evaluate_risk(RiskRequest(capital=2_000_000, entry_price=100, stop_price=95))
    assert not result.allowed and "missing" in result.reasons[0]


@pytest.mark.parametrize("field", ["capital", "entry_price", "stop_price"])
@pytest.mark.parametrize("value", [float("inf"), float("nan"), 0, -1])
def test_bad_numbers_are_rejected(field, value):
    with pytest.raises(ValidationError):
        RiskRequest(**{"capital": 1, "entry_price": 100, "stop_price": 95, field: value})


@pytest.mark.parametrize("fraction", [0.0051, 0.02, 0.05])
def test_two_and_five_percent_modes_are_impossible(fraction):
    with pytest.raises(ValidationError):
        RiskRequest(capital=1, risk_fraction=fraction, entry_price=100, stop_price=95)


@pytest.mark.parametrize("side,stop", [(Side.BUY, 105), (Side.SELL, 95)])
def test_stop_on_wrong_side_is_denied(side, stop):
    assert not evaluate_risk(
        RiskRequest(
            capital=2e6, entry_price=100, stop_price=stop, side=side, estimated_round_trip_cost=0
        )
    ).allowed


def test_ceiling_holds_for_random_inputs():
    rng, allowed = Random(7), 0
    for _ in range(5000):
        r = RiskRequest(
            capital=rng.uniform(1e4, 1e7),
            entry_price=rng.uniform(1, 5e4),
            stop_price=rng.uniform(1, 5e4),
            quantity_multiplier=rng.choice([1, 30, 65]),
            estimated_round_trip_cost=rng.uniform(0, 200),
            estimated_cost_per_unit=rng.uniform(0, 5),
        )
        d = evaluate_risk(r)
        allowed += d.allowed
        if d.allowed:
            per_unit = abs(r.entry_price - r.stop_price) + r.estimated_cost_per_unit
            actual = per_unit * d.units + r.estimated_round_trip_cost
            assert actual <= r.capital * 0.005 * (1 + 1e-12)
    assert allowed > 100


def test_risk_includes_variable_costs_and_contract_multiplier():
    request = RiskRequest(
        capital=2_000_000,
        entry_price=100,
        stop_price=95,
        quantity_multiplier=30,
        estimated_round_trip_cost=100,
        estimated_cost_per_unit=0.5,
    )
    decision = evaluate_risk(request)
    assert decision.allowed
    assert decision.units == decision.quantity * 30
    assert decision.estimated_loss == pytest.approx(decision.quantity * (5.5 * 30) + 100)
    assert decision.estimated_loss <= decision.max_planned_loss


def test_risk_denies_when_one_contract_exceeds_budget():
    decision = evaluate_risk(
        RiskRequest(
            capital=10_000,
            entry_price=100,
            stop_price=90,
            quantity_multiplier=100,
            estimated_round_trip_cost=1,
        )
    )
    assert not decision.allowed
    assert decision.quantity == 0
    assert any("minimum tradable quantity" in reason for reason in decision.reasons)


def test_risk_denies_when_fixed_costs_equal_entire_budget():
    decision = evaluate_risk(
        RiskRequest(
            capital=2_000_000,
            entry_price=100,
            stop_price=95,
            estimated_round_trip_cost=10_000,
        )
    )
    assert not decision.allowed
    assert decision.quantity == 0
    assert decision.estimated_loss == 10_000


def test_risk_allows_sell_with_stop_above_entry():
    decision = evaluate_risk(
        RiskRequest(
            capital=2_000_000,
            entry_price=100,
            stop_price=105,
            side=Side.SELL,
            estimated_round_trip_cost=100,
        )
    )
    assert decision.allowed
    assert decision.estimated_loss <= decision.max_planned_loss
