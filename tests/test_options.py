from math import exp
from random import Random

import pytest

from akhand_arth.contracts import Side
from akhand_arth.options import (
    Leg,
    analyse_payoff,
    black_scholes,
    implied_volatility,
    model_probability_of_profit,
    pnl_at_expiry,
)

A = (100, 105, 0.5, 0.06, 0.2, 0.01)


def test_textbook_value():  # Hull: S=42 K=40 r=10% vol=20% T=0.5
    assert black_scholes("call", 42, 40, 0.5, 0.1, 0.2).price == pytest.approx(4.76, abs=0.005)
    assert black_scholes("put", 42, 40, 0.5, 0.1, 0.2).price == pytest.approx(0.81, abs=0.005)


def test_put_call_parity():
    c, p = black_scholes("call", *A).price, black_scholes("put", *A).price
    assert c - p == pytest.approx(100 * exp(-0.005) - 105 * exp(-0.03))


@pytest.mark.parametrize("kind", ["call", "put"])
def test_greeks_match_finite_differences(kind):
    g = black_scholes(kind, *A)

    def price(i, h):
        x = list(A)
        x[i] += h
        return black_scholes(kind, *x).price

    def slope(i, h=1e-4):
        return (price(i, h) - price(i, -h)) / (2 * h)

    assert g.delta == pytest.approx(slope(0), rel=1e-5)
    second = (price(0, 0.01) - 2 * g.price + price(0, -0.01)) / 1e-4
    assert g.gamma == pytest.approx(second, rel=1e-4)
    assert g.theta == pytest.approx(-slope(2) / 365, rel=1e-5)
    assert g.vega == pytest.approx(slope(4) / 100, rel=1e-5)
    assert g.rho == pytest.approx(slope(3) / 100, rel=1e-5)


@pytest.mark.parametrize("vol", [0.05, 0.2, 1.5])
def test_implied_volatility_round_trip(vol):
    price = black_scholes("put", 100, 105, 0.5, 0.06, vol).price
    assert implied_volatility("put", price, 100, 105, 0.5, 0.06) == pytest.approx(vol, abs=1e-6)
    with pytest.raises(ValueError):
        implied_volatility("call", 101, 100, 105, 0.5, 0.06)


def leg(kind, side, price, strike=0, units=1):
    return Leg(kind=kind, side=side, price=price, strike=strike, units=units)


B, S = Side.BUY, Side.SELL


@pytest.mark.parametrize(
    "legs,profit,loss,breakevens",
    [
        ([leg("call", B, 5, 100)], None, -5, (105,)),
        ([leg("call", S, 5, 100)], 5, None, (105,)),
        ([leg("put", B, 5, 100)], 95, -5, (95,)),
        ([leg("call", B, 5, 100), leg("call", S, 2, 110)], 7, -3, (103,)),
        ([leg("call", S, 5, 100), leg("put", S, 5, 100)], 10, None, (90, 110)),
        (
            [
                leg("put", B, 1, 90),
                leg("put", S, 3, 95),
                leg("call", S, 3, 105),
                leg("call", B, 1, 110),
            ],
            4,
            -1,
            (91, 109),
        ),
        ([leg("future", B, 100)], None, -100, (100,)),
    ],
)
def test_payoffs(legs, profit, loss, breakevens):
    p = analyse_payoff(legs)
    assert (p.max_profit, p.max_loss) == (profit, loss)
    assert p.breakevens == pytest.approx(breakevens)


def test_probability_matches_simulation():
    legs = [leg("call", S, 3, 105), leg("put", S, 3, 95)]
    model = model_probability_of_profit(legs, 100, 0.25, 0.06, 0.2)
    rng, n = Random(3), 100_000
    wins = sum(pnl_at_expiry(legs, 100 * exp(0.01 + 0.1 * rng.gauss(0, 1))) > 0 for _ in range(n))
    assert model == pytest.approx(wins / n, abs=0.006)
