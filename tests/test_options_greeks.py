import pytest

from akhand_arth.options_greeks import black_scholes_greeks, implied_volatility


def test_atm_call_and_put_prices_and_greeks_are_finite():
    call = black_scholes_greeks("call", 100, 100, 1, 0.05, 0.2)
    put = black_scholes_greeks("put", 100, 100, 1, 0.05, 0.2)
    assert call.price > 0 and put.price > 0
    assert 0 < call.delta < 1
    assert -1 < put.delta < 0
    assert call.gamma == pytest.approx(put.gamma)
    assert call.vega == pytest.approx(put.vega)


def test_put_call_parity_without_dividends():
    call = black_scholes_greeks("call", 100, 105, 0.5, 0.04, 0.25)
    put = black_scholes_greeks("put", 100, 105, 0.5, 0.04, 0.25)
    parity = 100 - 105 * __import__("math").exp(-0.04 * 0.5)
    assert call.price - put.price == pytest.approx(parity, abs=1e-10)


def test_implied_volatility_round_trip():
    expected_vol = 0.32
    price = black_scholes_greeks(
        "call", 22500, 22500, 14 / 365, 0.06, expected_vol
    ).price
    actual = implied_volatility(
        "call", price, 22500, 22500, 14 / 365, 0.06
    )
    assert actual == pytest.approx(expected_vol, abs=1e-6)


def test_invalid_expiry_and_kind_rejected():
    with pytest.raises(ValueError):
        black_scholes_greeks("call", 100, 100, 0, 0.05, 0.2)
    with pytest.raises(ValueError):
        black_scholes_greeks("straddle", 100, 100, 1, 0.05, 0.2)


def test_implied_volatility_rejects_unreachable_price():
    with pytest.raises(ValueError):
        implied_volatility("call", 1000, 100, 100, 1, 0.05)
