from akhand_arth.contracts import RiskRequest
from akhand_arth.risk import evaluate_risk


def test_risk_respects_half_percent_including_costs():
    result = evaluate_risk(RiskRequest(capital=2_000_000, entry_price=100, stop_price=95,
                                       quantity_multiplier=1, estimated_round_trip_cost=100))
    assert result.allowed is True
    assert result.max_planned_loss == 10_000
    assert result.estimated_loss <= 10_000
    assert result.quantity == 1980


def test_risk_denies_when_costs_exceed_budget():
    result = evaluate_risk(RiskRequest(capital=2_000_000, entry_price=100, stop_price=95,
                                       estimated_round_trip_cost=10_001))
    assert result.allowed is False
    assert result.quantity == 0


def test_risk_denies_zero_stop_distance():
    result = evaluate_risk(RiskRequest(capital=2_000_000, entry_price=100, stop_price=100))
    assert result.allowed is False
