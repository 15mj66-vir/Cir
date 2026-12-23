"""Portfolio-level aggregation and scenario repricing for option Greeks.

This is a model-based research component. Inputs must carry a source and
timezone-aware observation timestamp. It is not a broker margin calculator,
execution engine, or guarantee of realized portfolio risk.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from akhand_arth.options_advanced_greeks import AdvancedGreeks, advanced_greeks
from akhand_arth.options_greeks import Greeks, OptionKind, black_scholes_greeks


@dataclass(frozen=True)
class OptionPosition:
    instrument_id: str
    kind: OptionKind
    spot: float
    strike: float
    time_years: float
    rate: float
    volatility: float
    signed_quantity: int
    multiplier: float
    market_data_source: str
    market_data_as_of: datetime
    dividend_yield: float = 0.0

    def __post_init__(self) -> None:
        if not self.instrument_id.strip():
            raise ValueError("instrument_id is required")
        if self.kind not in ("call", "put"):
            raise ValueError("kind must be 'call' or 'put'")
        if self.signed_quantity == 0:
            raise ValueError("signed_quantity cannot be zero")
        if self.multiplier <= 0 or not math.isfinite(self.multiplier):
            raise ValueError("multiplier must be positive and finite")
        if not self.market_data_source.strip():
            raise ValueError("market_data_source is required")
        if self.market_data_as_of.tzinfo is None:
            raise ValueError("market_data_as_of must be timezone-aware")


@dataclass(frozen=True)
class PositionGreeks:
    instrument_id: str
    quantity: int
    multiplier: float
    base: Greeks
    advanced: AdvancedGreeks
    scaled_exposure: dict[str, float]


@dataclass(frozen=True)
class PortfolioGreekReport:
    as_of: datetime
    positions: tuple[PositionGreeks, ...]
    net_exposure: dict[str, float]
    gross_exposure: dict[str, float]
    market_data_sources: tuple[str, ...]


def aggregate_portfolio_greeks(
    positions: list[OptionPosition] | tuple[OptionPosition, ...],
    as_of: datetime,
    max_quote_age: timedelta = timedelta(seconds=30),
) -> PortfolioGreekReport:
    """Aggregate signed model Greeks, rejecting stale or untraceable inputs."""
    if not positions:
        raise ValueError("at least one position is required")
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    if max_quote_age.total_seconds() <= 0:
        raise ValueError("max_quote_age must be positive")

    net: dict[str, float] = {}
    gross: dict[str, float] = {}
    rows: list[PositionGreeks] = []
    sources: set[str] = set()
    fields = (
        "price",
        "delta",
        "gamma",
        "theta",
        "vega",
        "rho",
        "vanna",
        "volga",
        "charm",
        "veta",
        "color",
        "speed",
        "zomma",
        "ultima",
        "dual_delta",
        "dual_gamma",
    )

    for position in positions:
        age = as_of - position.market_data_as_of
        if age < timedelta(0):
            raise ValueError(f"future market-data timestamp for {position.instrument_id}")
        if age > max_quote_age:
            raise ValueError(f"stale market data for {position.instrument_id}")
        base = black_scholes_greeks(
            position.kind,
            position.spot,
            position.strike,
            position.time_years,
            position.rate,
            position.volatility,
            position.dividend_yield,
        )
        higher = advanced_greeks(
            position.kind,
            position.spot,
            position.strike,
            position.time_years,
            position.rate,
            position.volatility,
            position.dividend_yield,
        )
        scale = position.signed_quantity * position.multiplier
        values = {
            "price": base.price,
            "delta": base.delta,
            "gamma": base.gamma,
            "theta": base.theta,
            "vega": base.vega,
            "rho": base.rho,
            **{
                name: getattr(higher, name)
                for name in (
                    "vanna",
                    "volga",
                    "charm",
                    "veta",
                    "color",
                    "speed",
                    "zomma",
                    "ultima",
                    "dual_delta",
                    "dual_gamma",
                )
            },
        }
        scaled = {name: value * scale for name, value in values.items()}
        if not all(math.isfinite(value) for value in scaled.values()):
            raise ArithmeticError(f"non-finite portfolio exposure for {position.instrument_id}")
        for name in fields:
            net[name] = net.get(name, 0.0) + scaled[name]
            gross[name] = gross.get(name, 0.0) + abs(scaled[name])
        rows.append(
            PositionGreeks(
                position.instrument_id,
                position.signed_quantity,
                position.multiplier,
                base,
                higher,
                scaled,
            )
        )
        sources.add(position.market_data_source)

    return PortfolioGreekReport(
        as_of=as_of,
        positions=tuple(rows),
        net_exposure=net,
        gross_exposure=gross,
        market_data_sources=tuple(sorted(sources)),
    )


def portfolio_scenario_pnl(
    positions: list[OptionPosition] | tuple[OptionPosition, ...],
    spot_shock_fraction: float,
    volatility_shock: float,
    elapsed_days: float = 0.0,
) -> float:
    """Full-reprice scenario P&L against model marks, not a Greek approximation."""
    if not positions:
        raise ValueError("at least one position is required")
    if not all(math.isfinite(x) for x in (spot_shock_fraction, volatility_shock, elapsed_days)):
        raise ValueError("scenario shocks must be finite")
    total = 0.0
    for position in positions:
        shocked_spot = position.spot * (1.0 + spot_shock_fraction)
        shocked_vol = position.volatility + volatility_shock
        shocked_time = position.time_years - elapsed_days / 365.0
        if shocked_spot <= 0 or shocked_vol <= 0 or shocked_time <= 0:
            raise ValueError("scenario produces invalid spot, volatility, or expiry")
        base_price = black_scholes_greeks(
            position.kind,
            position.spot,
            position.strike,
            position.time_years,
            position.rate,
            position.volatility,
            position.dividend_yield,
        ).price
        shocked_price = black_scholes_greeks(
            position.kind,
            shocked_spot,
            position.strike,
            shocked_time,
            position.rate,
            shocked_vol,
            position.dividend_yield,
        ).price
        total += (shocked_price - base_price) * position.signed_quantity * position.multiplier
    return total
