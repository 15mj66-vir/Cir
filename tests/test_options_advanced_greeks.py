import math

import pytest

from akhand_arth.options_advanced_greeks import (
    advanced_greek_bump_sensitivity,
    advanced_greeks,
)
from akhand_arth.options_greeks import black_scholes_greeks


@pytest.mark.parametrize("kind", ["call", "put"])
def test_advanced_greeks_are_finite_for_call_and_put(kind):
    result = advanced_greeks(kind, 100, 100, 0.5, 0.04, 0.25)
    assert all(math.isfinite(value) for value in result.__dict__.values())


def test_vanna_matches_independent_spot_derivative_of_vega():
    spot, strike, time_years, rate, volatility = 100, 105, 0.75, 0.03, 0.22
    result = advanced_greeks("call", spot, strike, time_years, rate, volatility)
    bump = spot * 1e-4
    up = black_scholes_greeks(
        "call", spot + bump, strike, time_years, rate, volatility
    ).vega
    down = black_scholes_greeks(
        "call", spot - bump, strike, time_years, rate, volatility
    ).vega
    assert result.vanna == pytest.approx((up - down) / (2 * bump), rel=2e-5)


def test_dual_greeks_have_expected_sign_for_atm_call():
    result = advanced_greeks("call", 100, 100, 0.5, 0.03, 0.2)
    assert result.dual_delta < 0
    assert result.dual_gamma > 0


def test_invalid_bump_and_near_expiry_rejected():
    with pytest.raises(ValueError):
        advanced_greeks("call", 100, 100, 0.5, 0.03, 0.2, vol_bump=0)
    with pytest.raises(ValueError):
        advanced_greeks("call", 100, 100, 1e-6, 0.03, 0.2, time_bump=1e-4)


def test_bump_sensitivity_reports_all_higher_order_greeks():
    report = advanced_greek_bump_sensitivity("put", 100, 100, 0.5, 0.03, 0.2)
    assert "vanna" in report
    assert set(report["ultima"]) == {"standard_bump", "half_bump"}
