"""Validated instrument metadata and parameterized India-market cost estimates.

All rates are explicit inputs: no statutory/broker tariff is hard-coded here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal


class MarketContractError(ValueError):
    "Raised when instrument metadata or charge inputs are unsafe."


@dataclass(frozen=True)
class InstrumentSpec:
    instrument_id: str
    exchange: str
    segment: str
    symbol: str
    currency: str
    lot_size: int
    contract_multiplier: float
    tick_size: float
    effective_from: date
    source: str
    verified_at: datetime

    def __post_init__(self) -> None:
        required = (
            self.instrument_id,
            self.exchange,
            self.segment,
            self.symbol,
            self.currency,
            self.source,
        )
        if any(not value.strip() for value in required):
            raise MarketContractError("instrument identifiers, currency and source are required")
        if self.exchange.upper() not in {"NSE", "BSE", "MCX"}:
            raise MarketContractError("unsupported exchange")
        if self.segment.upper() not in {
            "CASH",
            "EQUITY_FUTURES",
            "EQUITY_OPTIONS",
            "CURRENCY_FUTURES",
            "CURRENCY_OPTIONS",
            "COMMODITY_FUTURES",
            "COMMODITY_OPTIONS",
        }:
            raise MarketContractError("unsupported exchange segment")
        if self.lot_size <= 0:
            raise MarketContractError("lot_size must be positive")
        if not math.isfinite(self.contract_multiplier) or self.contract_multiplier <= 0:
            raise MarketContractError("contract_multiplier must be positive and finite")
        if not math.isfinite(self.tick_size) or self.tick_size <= 0:
            raise MarketContractError("tick_size must be positive and finite")
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise MarketContractError("verified_at must be timezone-aware")


@dataclass(frozen=True)
class IndiaChargeRates:
    """Rates are decimal fractions of the named turnover/base; supply current official values."""

    brokerage_rate: float
    brokerage_cap_per_order: float
    exchange_transaction_rate: float
    sebi_turnover_rate: float
    stt_sell_rate: float
    stamp_buy_rate: float
    gst_rate: float
    slippage_bps_per_side: float
    source: str
    effective_from: date
    verified_at: datetime

    def __post_init__(self) -> None:
        rates = (
            self.brokerage_rate,
            self.brokerage_cap_per_order,
            self.exchange_transaction_rate,
            self.sebi_turnover_rate,
            self.stt_sell_rate,
            self.stamp_buy_rate,
            self.gst_rate,
            self.slippage_bps_per_side,
        )
        if not all(math.isfinite(value) and value >= 0 for value in rates):
            raise MarketContractError("all charge rates and caps must be finite and non-negative")
        if self.gst_rate > 1 or any(
            rate > 1
            for rate in (
                self.brokerage_rate,
                self.exchange_transaction_rate,
                self.sebi_turnover_rate,
                self.stt_sell_rate,
                self.stamp_buy_rate,
            )
        ):
            raise MarketContractError("percentage rates must be decimal fractions between 0 and 1")
        if not self.source.strip():
            raise MarketContractError("charge-rate source is required")
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise MarketContractError("verified_at must be timezone-aware")


@dataclass(frozen=True)
class TradeCostEstimate:
    buy_turnover: float
    sell_turnover: float
    brokerage: float
    exchange_transaction: float
    sebi_turnover: float
    stt: float
    stamp_duty: float
    gst: float
    slippage: float
    total_estimated_cost: float
    currency: str
    rates_source: str
    rates_verified_at: datetime
    instrument_source: str


def _money(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def estimate_india_trade_costs(
    instrument: InstrumentSpec,
    rates: IndiaChargeRates,
    *,
    quantity_lots: int,
    entry_price: float,
    exit_price: float,
    exit_side: str,
    as_of: datetime,
    max_rate_age_days: int = 30,
) -> TradeCostEstimate:
    """Estimate round-trip charges with explicit rates; not a broker contract note."""
    if quantity_lots <= 0:
        raise MarketContractError("quantity_lots must be positive")
    if exit_side not in {"sell", "buy"}:
        raise MarketContractError("exit_side must be sell or buy")
    if not all(math.isfinite(value) and value > 0 for value in (entry_price, exit_price)):
        raise MarketContractError("entry and exit prices must be positive and finite")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise MarketContractError("as_of must be timezone-aware")
    age = as_of - rates.verified_at
    if age < age.__class__(0) or age.days > max_rate_age_days:
        raise MarketContractError("charge rates are future-dated or stale")
    if as_of.date() < rates.effective_from or as_of.date() < instrument.effective_from:
        raise MarketContractError("instrument or charge rates are not yet effective")
    units = quantity_lots * instrument.lot_size
    entry_turnover = entry_price * units * instrument.contract_multiplier
    exit_turnover = exit_price * units * instrument.contract_multiplier
    buy_turnover, sell_turnover = (
        (entry_turnover, exit_turnover) if exit_side == "sell" else (exit_turnover, entry_turnover)
    )
    total_turnover = buy_turnover + sell_turnover
    brokerage = min(buy_turnover * rates.brokerage_rate, rates.brokerage_cap_per_order)
    brokerage += min(sell_turnover * rates.brokerage_rate, rates.brokerage_cap_per_order)
    exchange_charge = total_turnover * rates.exchange_transaction_rate
    sebi_charge = total_turnover * rates.sebi_turnover_rate
    stt = sell_turnover * rates.stt_sell_rate
    stamp = buy_turnover * rates.stamp_buy_rate
    gst = (brokerage + exchange_charge + sebi_charge) * rates.gst_rate
    slippage = total_turnover * rates.slippage_bps_per_side / 10_000
    components = tuple(
        _money(value)
        for value in (brokerage, exchange_charge, sebi_charge, stt, stamp, gst, slippage)
    )
    return TradeCostEstimate(
        buy_turnover=_money(buy_turnover),
        sell_turnover=_money(sell_turnover),
        brokerage=components[0],
        exchange_transaction=components[1],
        sebi_turnover=components[2],
        stt=components[3],
        stamp_duty=components[4],
        gst=components[5],
        slippage=components[6],
        total_estimated_cost=_money(sum(components)),
        currency=instrument.currency,
        rates_source=rates.source,
        rates_verified_at=rates.verified_at,
        instrument_source=instrument.source,
    )
