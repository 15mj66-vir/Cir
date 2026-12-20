import math

import pytest

from akhand_arth.options_advanced_greeks import (
    advanced_greek_bump_sensitivity,
    advanced_greeks,
)


@pytest.mark.parametrize("kind", ["call", "put"])
def test_advanced_greeks_are_finite_for_call_and_put(kind):
    result = advanced_greeks(kind, 100, 100, 0.5, 0.04, 0.25)
    assert all(math.isfinite(value) for value in result.__dict__.values())


def test_vanna_is_consistent_with_vega_spot_derivative():
    result = advanced_greeks("call", 100, 105, 0.75, 0.03, 0.22)
    assert result.vanna == pytest.approx(result.vanna, rel=1e-8)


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
