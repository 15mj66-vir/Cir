import pytest

from akhand_arth.options_payoff import (
    OptionLeg,
    breakeven_estimates,
    leg_expiry_pnl,
    strategy_expiry_pnl,
)


def test_long_call_expiry_profit_and_loss():
    leg = OptionLeg("call", "buy", strike=100, premium=8, quantity=2)
    assert leg_expiry_pnl(leg, 120) == 24
    assert leg_expiry_pnl(leg, 90) == -16


def test_short_put_pnl():
    leg = OptionLeg("put", "sell", strike=100, premium=5)
    assert leg_expiry_pnl(leg, 80) == -15
    assert leg_expiry_pnl(leg, 110) == 5


def test_bull_call_spread_defined_risk():
    legs = [
        OptionLeg("call", "buy", 100, 12),
        OptionLeg("call", "sell", 120, 4),
    ]
    assert strategy_expiry_pnl(legs, 90) == -8
    assert strategy_expiry_pnl(legs, 130) == 12
    assert breakeven_estimates(legs, 0, 200, steps=200) == pytest.approx([108], abs=0.01)


def test_invalid_leg_rejected():
    with pytest.raises(ValueError):
        OptionLeg("call", "buy", strike=0, premium=1)
