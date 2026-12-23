"""Higher-order Black-Scholes-Merton Greeks via finite differences.

All time derivatives are with respect to calendar time elapsed (not time-to-
expiry). Volatility is an annualized decimal. Higher-order finite differences
are numerical estimates and should be checked against bump-size convergence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

from akhand_arth.options_greeks import OptionKind, black_scholes_greeks


@dataclass(frozen=True)
class AdvancedGreeks:
    vanna: float
    volga: float
    charm: float
    veta: float
    color: float
    speed: float
    zomma: float
    ultima: float
    dual_delta: float
    dual_gamma: float


def _price(
    kind: OptionKind,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    volatility: float,
    dividend_yield: float,
) -> float:
    return black_scholes_greeks(
        kind, spot, strike, time_years, rate, volatility, dividend_yield
    ).price


def advanced_greeks(
    kind: OptionKind,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    volatility: float,
    dividend_yield: float = 0.0,
    spot_bump: float | None = None,
    vol_bump: float = 1e-3,
    time_bump: float | None = None,
    strike_bump: float | None = None,
) -> AdvancedGreeks:
    """Estimate higher-order and dual Greeks with central finite differences.

    Vanna = dDelta/dVol; Volga/Vomma = dVega/dVol; Charm = dDelta/d(elapsed
    time); Veta = dVega/d(elapsed time); Color = dGamma/d(elapsed time);
    Speed = dGamma/dSpot; Zomma = dGamma/dVol; Ultima = dVolga/dVol.
    Dual delta/gamma are derivatives of option value with respect to strike.
    """
    if not all(
        math.isfinite(x) for x in (spot, strike, time_years, rate, volatility, dividend_yield)
    ):
        raise ValueError("all inputs must be finite")
    if spot <= 0 or strike <= 0 or time_years <= 0 or volatility <= 0:
        raise ValueError("spot, strike, time and volatility must be positive")

    ds = spot_bump if spot_bump is not None else max(spot * 1e-4, 1e-4)
    dv = vol_bump
    dt = time_bump if time_bump is not None else min(1e-4, time_years / 4)
    dk = strike_bump if strike_bump is not None else max(strike * 1e-4, 1e-4)
    if min(ds, dv, dt, dk) <= 0:
        raise ValueError("finite-difference bumps must be positive")
    if volatility - 2 * dv <= 0 or time_years - dt <= 0:
        raise ValueError("volatility/time too small for central-difference bumps")
    if strike - dk <= 0 or spot - 2 * ds <= 0:
        raise ValueError("spot/strike too small for central-difference bumps")

    base = black_scholes_greeks(kind, spot, strike, time_years, rate, volatility, dividend_yield)
    s_up = black_scholes_greeks(
        kind, spot + ds, strike, time_years, rate, volatility, dividend_yield
    )
    s_dn = black_scholes_greeks(
        kind, spot - ds, strike, time_years, rate, volatility, dividend_yield
    )
    v_up = black_scholes_greeks(
        kind, spot, strike, time_years, rate, volatility + dv, dividend_yield
    )
    v_dn = black_scholes_greeks(
        kind, spot, strike, time_years, rate, volatility - dv, dividend_yield
    )
    v_up2 = black_scholes_greeks(
        kind, spot, strike, time_years, rate, volatility + 2 * dv, dividend_yield
    )
    v_dn2 = black_scholes_greeks(
        kind, spot, strike, time_years, rate, volatility - 2 * dv, dividend_yield
    )

    # Time advances as time-to-expiry decreases.
    t_less = black_scholes_greeks(
        kind, spot, strike, time_years - dt, rate, volatility, dividend_yield
    )
    t_more = black_scholes_greeks(
        kind, spot, strike, time_years + dt, rate, volatility, dividend_yield
    )

    vanna = (v_up.delta - v_dn.delta) / (2 * dv)
    volga = (v_up.vega - v_dn.vega) / (2 * dv)
    charm = (t_less.delta - t_more.delta) / (2 * dt)
    veta = (t_less.vega - t_more.vega) / (2 * dt)
    color = (t_less.gamma - t_more.gamma) / (2 * dt)
    speed = (s_up.gamma - s_dn.gamma) / (2 * ds)
    zomma = (v_up.gamma - v_dn.gamma) / (2 * dv)

    # Third derivative of option value with respect to volatility.
    ultima = (v_up2.price - 2 * v_up.price + 2 * v_dn.price - v_dn2.price) / (2 * dv**3)

    k_up = _price(kind, spot, strike + dk, time_years, rate, volatility, dividend_yield)
    k_dn = _price(kind, spot, strike - dk, time_years, rate, volatility, dividend_yield)
    dual_delta = (k_up - k_dn) / (2 * dk)
    dual_gamma = (k_up - 2 * base.price + k_dn) / (dk**2)

    result = AdvancedGreeks(
        vanna,
        volga,
        charm,
        veta,
        color,
        speed,
        zomma,
        ultima,
        dual_delta,
        dual_gamma,
    )
    if not all(math.isfinite(getattr(result, item.name)) for item in fields(result)):
        raise ArithmeticError("non-finite higher-order Greek; check inputs and bump sizes")
    return result


def advanced_greek_bump_sensitivity(
    kind: OptionKind,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    volatility: float,
    dividend_yield: float = 0.0,
) -> dict[str, dict[str, float]]:
    """Compare default and half-sized bumps as a numerical stability diagnostic."""
    standard = advanced_greeks(kind, spot, strike, time_years, rate, volatility, dividend_yield)
    tighter = advanced_greeks(
        kind,
        spot,
        strike,
        time_years,
        rate,
        volatility,
        dividend_yield,
        spot_bump=max(spot * 5e-5, 5e-5),
        vol_bump=5e-4,
        time_bump=min(5e-5, time_years / 5),
        strike_bump=max(strike * 5e-5, 5e-5),
    )
    return {
        item.name: {
            "standard_bump": getattr(standard, item.name),
            "half_bump": getattr(tighter, item.name),
        }
        for item in fields(standard)
    }
