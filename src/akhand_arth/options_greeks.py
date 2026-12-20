"""Black-Scholes-Merton European option pricing and Greeks.

Rates, dividend yields and volatility are annualized decimals. Theta and
vega are returned per year and per 1.00 volatility change respectively.
This is a model, not a quote source or a guarantee of executable prices.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

OptionKind = Literal["call", "put"]


@dataclass(frozen=True)
class Greeks:
    price: float
    delta: float
    gamma: float
    theta: float
    vega: float
    rho: float


def _validate(
    spot: float, strike: float, time_years: float, rate: float,
    volatility: float, dividend_yield: float,
) -> None:
    if spot <= 0 or strike <= 0:
        raise ValueError("spot and strike must be positive")
    if time_years <= 0:
        raise ValueError("time_years must be positive before expiry")
    if volatility <= 0:
        raise ValueError("volatility must be positive")
    if not all(math.isfinite(x) for x in (
        spot, strike, time_years, rate, volatility, dividend_yield
    )):
        raise ValueError("all inputs must be finite")


def _normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _normal_pdf(value: float) -> float:
    return math.exp(-0.5 * value * value) / math.sqrt(2.0 * math.pi)


def black_scholes_greeks(
    kind: OptionKind,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    volatility: float,
    dividend_yield: float = 0.0,
) -> Greeks:
    """Return European BSM price and first/second-order Greeks."""
    if kind not in ("call", "put"):
        raise ValueError("kind must be 'call' or 'put'")
    _validate(spot, strike, time_years, rate, volatility, dividend_yield)

    root_t = math.sqrt(time_years)
    d1 = (
        math.log(spot / strike)
        + (rate - dividend_yield + 0.5 * volatility**2) * time_years
    ) / (volatility * root_t)
    d2 = d1 - volatility * root_t
    discount_q = math.exp(-dividend_yield * time_years)
    discount_r = math.exp(-rate * time_years)
    pdf = _normal_pdf(d1)
    gamma = discount_q * pdf / (spot * volatility * root_t)
    vega = spot * discount_q * pdf * root_t

    if kind == "call":
        price = (
            spot * discount_q * _normal_cdf(d1)
            - strike * discount_r * _normal_cdf(d2)
        )
        delta = discount_q * _normal_cdf(d1)
        theta = (
            -spot * discount_q * pdf * volatility / (2 * root_t)
            - rate * strike * discount_r * _normal_cdf(d2)
            + dividend_yield * spot * discount_q * _normal_cdf(d1)
        )
        rho = strike * time_years * discount_r * _normal_cdf(d2)
    else:
        price = (
            strike * discount_r * _normal_cdf(-d2)
            - spot * discount_q * _normal_cdf(-d1)
        )
        delta = discount_q * (_normal_cdf(d1) - 1.0)
        theta = (
            -spot * discount_q * pdf * volatility / (2 * root_t)
            + rate * strike * discount_r * _normal_cdf(-d2)
            - dividend_yield * spot * discount_q * _normal_cdf(-d1)
        )
        rho = -strike * time_years * discount_r * _normal_cdf(-d2)

    return Greeks(price, delta, gamma, theta, vega, rho)


def implied_volatility(
    kind: OptionKind,
    market_price: float,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    dividend_yield: float = 0.0,
    lower_vol: float = 1e-4,
    upper_vol: float = 5.0,
    tolerance: float = 1e-8,
    max_iterations: int = 200,
) -> float:
    """Solve implied volatility by bisection after checking price bounds."""
    if market_price <= 0 or not math.isfinite(market_price):
        raise ValueError("market_price must be positive and finite")
    if lower_vol <= 0 or upper_vol <= lower_vol or tolerance <= 0:
        raise ValueError("invalid volatility search bounds or tolerance")
    if max_iterations < 1:
        raise ValueError("max_iterations must be positive")

    low_price = black_scholes_greeks(
        kind, spot, strike, time_years, rate, lower_vol, dividend_yield
    ).price
    high_price = black_scholes_greeks(
        kind, spot, strike, time_years, rate, upper_vol, dividend_yield
    ).price
    if not low_price <= market_price <= high_price:
        raise ValueError("market_price is outside the model search price bounds")

    low, high = lower_vol, upper_vol
    for _ in range(max_iterations):
        mid = (low + high) / 2.0
        model_price = black_scholes_greeks(
            kind, spot, strike, time_years, rate, mid, dividend_yield
        ).price
        if abs(model_price - market_price) <= tolerance:
            return mid
        if model_price < market_price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0
