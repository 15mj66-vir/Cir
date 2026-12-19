"""Seeded synthetic data for tests and demos: labelled SYNTHETIC, never proof of profit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from random import Random

from .contracts import Side
from .market_data import Bar, Book, Level, Origin, Trade

START = datetime(2026, 1, 1, tzinfo=UTC)


def bars(n: int, seed: int = 1, drift: float = 0.0, vol: float = 0.01, price: float = 100.0):
    rng, out = Random(seed), []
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
) -> tuple[list[Book], list[Trade]]:
    """`pressure` in -1..+1 tilts depth, prints and price."""
    rng, mid = Random(seed), 100.0
    books, trades = [], []
    for i in range(n):
        at = end - timedelta(milliseconds=100 * (n - i))
        base = {
            "venue": "SIM",
            "instrument": instrument,
            "origin": Origin.SYNTHETIC,
            "entitled": True,
            "sequence": i,
            "exchange_time": at,
            "receive_time": at,
        }
        mid = round(mid + 0.05 * (rng.random() < abs(pressure)) * (1 if pressure > 0 else -1), 2)

        def ladder(step: int, tilt: float, mid: float = mid) -> tuple[Level, ...]:
            return tuple(
                Level(
                    price=round(mid + step * 0.05 * (k + 1), 2),
                    size=max(1.0, 100 * (1 + tilt) * rng.uniform(0.7, 1.3)),
                )
                for k in range(5)
            )

        books.append(
            Book(source_id="sim-book", bids=ladder(-1, pressure), asks=ladder(1, -pressure), **base)
        )
        side = Side.BUY if rng.random() < (1 + pressure) / 2 else Side.SELL
        trades.append(
            Trade(
                source_id="sim-trade",
                price=round(mid + (0.05 if side is Side.BUY else -0.05), 2),
                size=rng.randint(1, 50),
                aggressor=side,
                **base,
            )
        )
    return books, trades
