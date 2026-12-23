"""Seeded synthetic data for tests and demos: labelled SYNTHETIC, never proof of profit."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from math import exp, sqrt
from random import Random
from zoneinfo import ZoneInfo

from .bars import Bar
from .market_data import DepthLevel, DepthSnapshot, EventMetadata, TradeEvent, Venue

START = datetime(2026, 1, 1, tzinfo=UTC)
IST = ZoneInfo("Asia/Kolkata")


def bars(n: int, seed: int = 1, drift: float = 0.0, vol: float = 0.01, price: float = 100.0):
    # reproducible test data
    rng, out = Random(seed), []  # nosec B311
    for i in range(n):
        open_ = price * (1 + rng.gauss(0, vol / 4))
        close = max(0.01, open_ * (1 + rng.gauss(drift, vol)))
        high = max(open_, close) * (1 + abs(rng.gauss(0, vol / 2)))
        low = min(open_, close) * (1 - min(0.5, abs(rng.gauss(0, vol / 2))))
        volume = 1000 * rng.lognormvariate(0, 0.5)
        out.append(
            Bar(
                time=START + timedelta(days=i),
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume,
            )
        )
        price = close
    return out


def order_flow(
    n: int = 50,
    seed: int = 1,
    pressure: float = 0.0,
    end: datetime = START,
    instrument: str = "TEST",
) -> tuple[list[DepthSnapshot], list[TradeEvent]]:
    """`pressure` in -1..+1 tilts depth, prints and price."""
    # reproducible test data
    rng, mid = Random(seed), 100.0  # nosec B311
    books, trades = [], []
    for i in range(n):
        at = end - timedelta(milliseconds=100 * (n - i))

        def meta(source: str, i: int = i, at: datetime = at) -> EventMetadata:
            return EventMetadata(
                instrument_id=instrument,
                venue=Venue.SIMULATED,
                source_id=source,
                sequence_id=i,
                event_time=at,
                received_at=at,
                entitled=True,
            )

        mid = round(mid + 0.05 * (rng.random() < abs(pressure)) * (1 if pressure > 0 else -1), 2)

        def ladder(step: int, tilt: float, mid: float = mid) -> list[DepthLevel]:
            return [
                DepthLevel(
                    price=round(mid + step * 0.05 * (k + 1), 2),
                    quantity=max(1.0, 100 * (1 + tilt) * rng.uniform(0.7, 1.3)),
                )
                for k in range(5)
            ]

        bids, asks = ladder(-1, pressure), ladder(1, -pressure)
        books.append(DepthSnapshot(metadata=meta("sim-book"), bids=bids, asks=asks))
        buy = rng.random() < (1 + pressure) / 2
        trades.append(
            TradeEvent(
                metadata=meta("sim-trade"),
                price=round(mid + (0.05 if buy else -0.05), 2),
                quantity=rng.randint(1, 50),
                aggressor_side="buy" if buy else "sell",
            )
        )
    return books, trades


def intraday_bars(
    days: int,
    seed: int = 1,
    price: float = 24_000.0,
    annual_vol: float = 0.14,
    minutes: int = 5,
    start: date = date(2026, 1, 5),
) -> list[Bar]:
    """SYNTHETIC weekday session bars, 09:15-15:30 IST, for demos and rule checks only."""
    if days <= 0 or minutes <= 0 or minutes > 375 or 375 % minutes:
        raise ValueError("days must be positive and minutes must divide the 375-minute session")
    rng, out = Random(seed), []  # nosec B311
    per_bar = annual_vol * sqrt(minutes / (375 * 252))
    day, made = start, 0
    while made < days:
        if day.weekday() < 5:
            price *= exp(rng.gauss(0, annual_vol / sqrt(252) / 3))  # overnight gap
            moment = datetime.combine(day, time(9, 15), IST)
            for _ in range(375 // minutes):
                open_ = price
                close = open_ * exp(rng.gauss(0, per_bar))
                high = max(open_, close) * (1 + abs(rng.gauss(0, per_bar / 2)))
                low = min(open_, close) * (1 - abs(rng.gauss(0, per_bar / 2)))
                out.append(
                    Bar(time=moment, open=open_, high=high, low=low, close=close, volume=1000.0)
                )
                price, moment = close, moment + timedelta(minutes=minutes)
            made += 1
        day += timedelta(days=1)
    return out
