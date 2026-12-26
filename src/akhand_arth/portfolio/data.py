"""Provider-neutral daily market data contracts, CSV ingestion and SQLite storage.

Prices must already be adjusted/normalized and converted to INR before optimization.
The importer deliberately does not fetch exchange data or bypass exchange licensing.
"""
from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from math import isfinite, log
from pathlib import Path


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
    AssetSpec(
        "SPX", "global_equity_index", "CBOE", quote_currency="USD",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "NASDAQ100", "global_equity_index", "NASDAQ", quote_currency="USD",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "DJI", "global_equity_index", "NYSE", quote_currency="USD",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "DAX", "global_equity_index", "XETRA", quote_currency="EUR",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "FTSE100", "global_equity_index", "LSE", quote_currency="GBP",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "NIKKEI225", "global_equity_index", "TSE", quote_currency="JPY",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "HANGSENG", "global_equity_index", "HKEX", quote_currency="HKD",
        requires_fx_to_inr=True,
    ),
    AssetSpec(
        "VIX", "volatility_index", "CBOE", quote_currency="USD",
        requires_fx_to_inr=True, instrument_kind="risk_indicator",
    ),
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
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: float | None = None
    open_interest: float | None = None
    source_timestamp: int | None = None

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.currency.strip() or not self.source.strip():
            raise ValueError("symbol, currency and source are required")
        if not isfinite(self.close) or not isfinite(self.fx_to_inr):
            raise ValueError("close and fx_to_inr must be finite")
        if self.close <= 0 or self.fx_to_inr <= 0:
            raise ValueError("close and fx_to_inr must be positive")
        ohlcv = (self.open, self.high, self.low, self.volume)
        if any(value is not None for value in ohlcv):
            if any(value is None for value in ohlcv):
                raise ValueError("OHLCV fields must be supplied together")
            open_price, high_price, low_price, volume = ohlcv
            assert open_price is not None and high_price is not None
            assert low_price is not None and volume is not None
            if any(not isfinite(value) for value in (open_price, high_price, low_price, volume)):
                raise ValueError("OHLCV values must be finite")
            if min(open_price, high_price, low_price, self.close) <= 0 or volume < 0:
                raise ValueError("OHLC prices must be positive and volume non-negative")
            if high_price < max(open_price, self.close, low_price):
                raise ValueError("high must be at least open, close and low")
            if low_price > min(open_price, self.close, high_price):
                raise ValueError("low must be at most open, close and high")
        if self.open_interest is not None and (
            not isfinite(self.open_interest) or self.open_interest < 0
        ):
            raise ValueError("open interest must be finite and non-negative")
        if self.source_timestamp is not None and self.source_timestamp <= 0:
            raise ValueError("source_timestamp must be positive")

    @property
    def close_inr(self) -> float:
        value = self.close * self.fx_to_inr
        if not isfinite(value):
            raise ValueError("INR-normalized close is not finite")
        return value


def load_daily_csv(path: str | Path) -> list[DailyBar]:
    """Read daily bars; optional OHLCV/OI/timestamp columns preserve provider candles."""
    bars: list[DailyBar] = []
    seen: set[tuple[date, str]] = set()
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {
            "date", "symbol", "close", "currency", "fx_to_inr", "source",
            "entitlement_verified",
        }
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV requires columns: {', '.join(sorted(required))}")
        for row in reader:
            day = date.fromisoformat(row["date"])
            symbol = row["symbol"].strip().upper()
            key = (day, symbol)
            if key in seen:
                raise ValueError(f"duplicate daily bar: {day} {symbol}")
            seen.add(key)
            bars.append(
                DailyBar(
                    session_date=day,
                    symbol=symbol,
                    close=float(row["close"]),
                    currency=row["currency"].upper(),
                    fx_to_inr=float(row["fx_to_inr"]),
                    source=row["source"].strip(),
                    entitlement_verified=(
                        row["entitlement_verified"].strip().lower()
                        in {"1", "true", "yes"}
                    ),
                    adjusted=row.get("adjusted", "true").strip().lower()
                    in {"1", "true", "yes"},
                    open=float(row["open"]) if row.get("open") else None,
                    high=float(row["high"]) if row.get("high") else None,
                    low=float(row["low"]) if row.get("low") else None,
                    volume=float(row["volume"]) if row.get("volume") else None,
                    open_interest=(
                        float(row["open_interest"]) if row.get("open_interest") else None
                    ),
                    source_timestamp=(
                        int(row["source_timestamp"]) if row.get("source_timestamp") else None
                    ),
                )
            )
    return sorted(bars, key=lambda bar: (bar.session_date, bar.symbol))


class DailyMarketStore:
    """SQLite research store; no broker credentials or order execution are handled here."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path)
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        """Return the store's persistent connection (required for SQLite :memory:)."""
        return self._connection

    def close(self) -> None:
        """Close the persistent research database connection."""
        self._connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_bars (
                    session_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    close REAL NOT NULL CHECK(close > 0),
                    currency TEXT NOT NULL,
                    fx_to_inr REAL NOT NULL CHECK(fx_to_inr > 0),
                    source TEXT NOT NULL,
                    entitlement_verified INTEGER NOT NULL,
                    adjusted INTEGER NOT NULL,
                    open REAL,
                    high REAL,
                    low REAL,
                    volume REAL,
                    open_interest REAL,
                    source_timestamp INTEGER,
                    PRIMARY KEY(session_date, symbol)
                )
                """
            )
            existing = {
                row[1] for row in db.execute("PRAGMA table_info(daily_bars)").fetchall()
            }
            migrations = {
                "open": "REAL",
                "high": "REAL",
                "low": "REAL",
                "volume": "REAL",
                "open_interest": "REAL",
                "source_timestamp": "INTEGER",
            }
            for column, sql_type in migrations.items():
                if column not in existing:
                    db.execute(f"ALTER TABLE daily_bars ADD COLUMN {column} {sql_type}")

    def upsert(self, bars: Iterable[DailyBar]) -> int:
        rows = list(bars)
        with self._connect() as db:
            db.executemany(
                """
                INSERT INTO daily_bars (
                    session_date, symbol, close, currency, fx_to_inr, source,
                    entitlement_verified, adjusted, open, high, low, volume,
                    open_interest, source_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_date, symbol) DO UPDATE SET
                    close=excluded.close, currency=excluded.currency,
                    fx_to_inr=excluded.fx_to_inr, source=excluded.source,
                    entitlement_verified=excluded.entitlement_verified,
                    adjusted=excluded.adjusted, open=excluded.open, high=excluded.high,
                    low=excluded.low, volume=excluded.volume,
                    open_interest=excluded.open_interest,
                    source_timestamp=excluded.source_timestamp
                """,
                [
                    (
                        bar.session_date.isoformat(), bar.symbol, bar.close,
                        bar.currency, bar.fx_to_inr, bar.source,
                        int(bar.entitlement_verified), int(bar.adjusted),
                        bar.open, bar.high, bar.low, bar.volume,
                        bar.open_interest, bar.source_timestamp,
                    )
                    for bar in rows
                ],
            )
        return len(rows)

    def read(
        self, *, entitled_only: bool = True, adjusted_only: bool = True
    ) -> list[DailyBar]:
        clauses = []
        if entitled_only:
            clauses.append("entitlement_verified=1")
        if adjusted_only:
            clauses.append("adjusted=1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as db:
            rows = db.execute(
                "SELECT session_date,symbol,close,currency,fx_to_inr,source,"
                "entitlement_verified,adjusted,open,high,low,volume,open_interest,"
                f"source_timestamp FROM daily_bars {where} "
                "ORDER BY session_date,symbol"
            ).fetchall()
        return [
            DailyBar(
                date.fromisoformat(row[0]), row[1], row[2], row[3], row[4],
                row[5], bool(row[6]), bool(row[7]),
                row[8], row[9], row[10], row[11], row[12], row[13],
            )
            for row in rows
        ]


def returns_panel(
    bars: Iterable[DailyBar],
    *,
    entitled_only: bool = True,
    require_adjusted: bool = True,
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
        ordered = sorted(series, key=lambda bar: bar.session_date)
        if len({bar.session_date for bar in ordered}) != len(ordered):
            raise ValueError(f"duplicate session dates for {symbol}")
        values: dict[date, float] = {}
        for previous, current in zip(ordered, ordered[1:], strict=False):
            previous_price = previous.close_inr
            current_price = current.close_inr
            values[current.session_date] = (
                log(current_price / previous_price)
                if log_returns
                else current_price / previous_price - 1.0
            )
        output[symbol] = values
    return output


def complete_case_panel(
    panel: Mapping[str, Mapping[date, float]],
) -> tuple[list[date], list[str], list[list[float]]]:
    if not panel:
        raise ValueError("returns panel is empty")
    symbols = sorted(panel)
    common = set.intersection(*(set(panel[symbol]) for symbol in symbols))
    dates = sorted(common)
    if len(dates) < 2:
        raise ValueError("at least two common return dates are required")
    matrix = [[panel[symbol][day] for symbol in symbols] for day in dates]
    return dates, symbols, matrix
