"""Provider-neutral daily market data contracts, CSV ingestion and SQLite storage.

Prices must already be adjusted/normalized and converted to INR before optimization.
The importer deliberately does not fetch exchange data or bypass exchange licensing.
"""
from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from datetime import date
from math import log
from pathlib import Path
from collections.abc import Iterable, Mapping


@dataclass(frozen=True)
class AssetSpec:
    symbol: str
    asset_class: str
    venue: str
    quote_currency: str = "INR"
    requires_fx_to_inr: bool = False
    instrument_kind: str = "index_reference"


ASSET_UNIVERSE: tuple[AssetSpec, ...] = (
    AssetSpec("NIFTY", "india_equity_index", "NSE"),
    AssetSpec("BANKNIFTY", "india_banking_index", "NSE"),
    AssetSpec("FINNIFTY", "india_financial_index", "NSE"),
    AssetSpec("SENSEX", "india_equity_index", "BSE"),
    AssetSpec("GOLD", "precious_metal_future", "MCX", instrument_kind="dated_future"),
    AssetSpec("SILVER", "precious_metal_future", "MCX", instrument_kind="dated_future"),
    AssetSpec("CRUDEOIL", "energy_future", "MCX", instrument_kind="dated_future"),
    AssetSpec("USDINR", "currency_pair", "NSE", quote_currency="INR"),
    AssetSpec("SPX", "global_equity_index", "CBOE", quote_currency="USD", requires_fx_to_inr=True),
    AssetSpec(\n        "NASDAQ100", "global_equity_index", "NASDAQ", quote_currency="USD",\n        requires_fx_to_inr=True,\n    ),
    AssetSpec("DJI", "global_equity_index", "NYSE", quote_currency="USD", requires_fx_to_inr=True),
    AssetSpec("DAX", "global_equity_index", "XETRA", quote_currency="EUR", requires_fx_to_inr=True),
    AssetSpec(\n        "FTSE100", "global_equity_index", "LSE", quote_currency="GBP",\n        requires_fx_to_inr=True,\n    ),
    AssetSpec(\n        "NIKKEI225", "global_equity_index", "TSE", quote_currency="JPY",\n        requires_fx_to_inr=True,\n    ),
    AssetSpec(\n        "HANGSENG", "global_equity_index", "HKEX", quote_currency="HKD",\n        requires_fx_to_inr=True,\n    ),
    AssetSpec(\n        "VIX", "volatility_index", "CBOE", quote_currency="USD",\n        requires_fx_to_inr=True, instrument_kind="risk_indicator",\n    ),
)


@dataclass(frozen=True)
class DailyBar:
    session_date: date
    symbol: str
    close: float
    currency: str
    fx_to_inr: float
    source: str
    entitlement_verified: bool
    adjusted: bool = True

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.currency.strip() or not self.source.strip():
            raise ValueError("symbol, currency and source are required")
        if self.close <= 0 or self.fx_to_inr <= 0:
            raise ValueError("close and fx_to_inr must be positive")

    @property
    def close_inr(self) -> float:
        return self.close * self.fx_to_inr


def load_daily_csv(path: str | Path) -> list[DailyBar]:
    """Read date,symbol,close,currency,fx_to_inr,source,entitlement_verified,adjusted."""
    bars: list[DailyBar] = []
    seen: set[tuple[date, str]] = set()
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {\n            "date", "symbol", "close", "currency", "fx_to_inr", "source",\n            "entitlement_verified",\n        }
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV requires columns: {', '.join(sorted(required))}")
        for row in reader:
            day = date.fromisoformat(row["date"])
            symbol = row["symbol"].strip().upper()
            key = (day, symbol)
            if key in seen:
                raise ValueError(f"duplicate daily bar: {day} {symbol}")
            seen.add(key)
            bars.append(DailyBar(
                session_date=day,
                symbol=symbol,
                close=float(row["close"]),
                currency=row["currency"].upper(),
                fx_to_inr=float(row["fx_to_inr"]),
                source=row["source"].strip(),
                entitlement_verified=(\n                    row["entitlement_verified"].strip().lower() in {"1", "true", "yes"}\n                ),
                adjusted=row.get("adjusted", "true").strip().lower() in {"1", "true", "yes"},
            ))
    return sorted(bars, key=lambda b: (b.session_date, b.symbol))


class DailyMarketStore:
    """SQLite research store; no broker credentials or order execution are handled here."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS daily_bars (
                    session_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    close REAL NOT NULL CHECK(close > 0),
                    currency TEXT NOT NULL,
                    fx_to_inr REAL NOT NULL CHECK(fx_to_inr > 0),
                    source TEXT NOT NULL,
                    entitlement_verified INTEGER NOT NULL,
                    adjusted INTEGER NOT NULL,
                    PRIMARY KEY(session_date, symbol)
                )
            """)

    def upsert(self, bars: Iterable[DailyBar]) -> int:
        rows = list(bars)
        with self._connect() as db:
            db.executemany("""
                INSERT INTO daily_bars VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_date, symbol) DO UPDATE SET
                    close=excluded.close, currency=excluded.currency,
                    fx_to_inr=excluded.fx_to_inr, source=excluded.source,
                    entitlement_verified=excluded.entitlement_verified,
                    adjusted=excluded.adjusted
            """, [(
                b.session_date.isoformat(), b.symbol, b.close, b.currency, b.fx_to_inr,
                b.source, int(b.entitlement_verified), int(b.adjusted),
            ) for b in rows])
        return len(rows)

    def read(self, *, entitled_only: bool = True, adjusted_only: bool = True) -> list[DailyBar]:
        clauses = []
        if entitled_only:
            clauses.append("entitlement_verified=1")
        if adjusted_only:
            clauses.append("adjusted=1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as db:
            rows = db.execute(
                "SELECT session_date,symbol,close,currency,fx_to_inr,source,"\n                "entitlement_verified,adjusted "
                f"FROM daily_bars {where} ORDER BY session_date,symbol"
            ).fetchall()
        return [\n            DailyBar(date.fromisoformat(r[0]), r[1], r[2], r[3], r[4], r[5], bool(r[6]), bool(r[7]))\n            for r in rows\n        ]


def returns_panel(
    bars: Iterable[DailyBar], *, entitled_only: bool = True, require_adjusted: bool = True,
    log_returns: bool = True,
) -> dict[str, dict[date, float]]:
    """Calculate daily returns by asset; FX conversion occurs before return calculation.

    The caller controls calendar alignment. Pairwise correlation uses common dates;
    minimum-variance optimization uses a complete-case panel across selected assets.
    """
    grouped: dict[str, list[DailyBar]] = {}
    for bar in bars:
        if entitled_only and not bar.entitlement_verified:
            continue
        if require_adjusted and not bar.adjusted:
            continue
        grouped.setdefault(bar.symbol, []).append(bar)
    output: dict[str, dict[date, float]] = {}
    for symbol, series in grouped.items():
        ordered = sorted(series, key=lambda b: b.session_date)
        if len({b.session_date for b in ordered}) != len(ordered):
            raise ValueError(f"duplicate session dates for {symbol}")
        values: dict[date, float] = {}
        for previous, current in zip(ordered, ordered[1:], strict=False):
            p0, p1 = previous.close_inr, current.close_inr
            values[current.session_date] = log(p1 / p0) if log_returns else (p1 / p0) - 1.0
        output[symbol] = values
    return output


def complete_case_panel(\n    panel: Mapping[str, Mapping[date, float]],\n) -> tuple[list[date], list[str], list[list[float]]]:
    if not panel:
        raise ValueError("returns panel is empty")
    symbols = sorted(panel)
    common = set.intersection(*(set(panel[s]) for s in symbols))
    dates = sorted(common)
    if len(dates) < 2:
        raise ValueError("at least two common return dates are required")
    return dates, symbols, [[panel[s][d] for s in symbols] for d in dates]
