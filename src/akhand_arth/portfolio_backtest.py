"""Deterministic buy-and-hold portfolio backtest on validated price observations.

No data fetching, synthetic bars, forward fill, rebalancing, or order execution.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from .historical_reconciliation import ReconciliationReport
from .historical_store import HistoricalBarStore
from .portfolio_analytics import PriceObservation


@dataclass(frozen=True)
class PortfolioBacktestResult:
    timestamps: tuple[datetime, ...]
    equity_curve: tuple[float, ...]
    period_returns: tuple[float, ...]
    portfolio_return: float
    annualized_volatility: float
    max_drawdown: float
    sharpe_ratio: float | None
    benchmark_return: float | None
    reconciliation_lineage: Mapping[str, Mapping[str, object]] = field(default_factory=dict)


def _normalize(
    series: Mapping[str, Sequence[PriceObservation]], name: str
) -> dict[datetime, float]:
    if not series:
        raise ValueError(f"{name} price series are required")
    normalized: dict[datetime, float] = {}
    for item in series:
        stamp = item.timestamp
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError(f"{name} timestamps must be timezone-aware")
        price = float(item.close)
        if not math.isfinite(price) or price <= 0:
            raise ValueError(f"{name} prices must be finite and positive")
        key = stamp.astimezone(UTC)
        if key in normalized:
            raise ValueError(f"{name} contains duplicate timestamps")
        normalized[key] = price
    return normalized


def load_price_observations_from_store(
    store: HistoricalBarStore,
    instrument_id: str,
    interval: timedelta,
    *,
    source_name: str,
    start: datetime | None = None,
    end: datetime | None = None,
) -> tuple[PriceObservation, ...]:
    """Adapt signal-eligible stored closes into backtest observations.

    The selected source must have research- and signal-eligible provenance for
    every returned bar. This does not itself prove independent multi-source
    reconciliation; callers must separately require a passing reconciliation
    report when their policy mandates multiple independent sources.
    """
    rows = store.load_signal_eligible(
        instrument_id,
        interval,
        source_name=source_name,
        start=start,
        end=end,
    )
    return tuple(
        PriceObservation(
            datetime.fromisoformat(str(row["time"])),
            float(row["close"]),
            dataset_batch_ids=tuple(row["batch_ids"]),
        )
        for row in rows
    )


def backtest_reconciled_store_sources(
    store: HistoricalBarStore,
    instrument_ids: Mapping[str, str],
    interval: timedelta,
    *,
    primary_source: str,
    secondary_source: str,
    reconciliations: Mapping[str, ReconciliationReport],
    beginning_weights: Mapping[str, float],
    initial_capital: float,
    start: datetime | None = None,
    end: datetime | None = None,
    periods_per_year: int = 252,
    risk_free_period_return: float | None = None,
    benchmark_prices: Sequence[PriceObservation] | None = None,
) -> PortfolioBacktestResult:
    """Run only after passing independent-source reconciliation per asset.

    Both sources must be signal-eligible in the store, and their exact timestamp
    sets must match each asset's successful reconciliation report. No source is
    averaged or silently substituted for the other.
    """
    if not primary_source.strip() or not secondary_source.strip():
        raise ValueError("both source names are required")
    if primary_source == secondary_source:
        raise ValueError("independent source names must be distinct")
    if set(instrument_ids) != set(beginning_weights):
        raise ValueError("instrument identifiers and portfolio weights must cover the same assets")
    if set(reconciliations) != set(beginning_weights):
        raise ValueError("one reconciliation report is required for every portfolio asset")

    primary: dict[str, tuple[PriceObservation, ...]] = {}
    reconciliation_lineage: dict[str, Mapping[str, object]] = {}
    for asset, instrument_id in instrument_ids.items():
        if not instrument_id.strip():
            raise ValueError(f"{asset}: instrument identifier is required")
        reconciliation = reconciliations[asset]
        if not reconciliation.eligible_for_signal:
            raise ValueError(f"{asset}: historical source reconciliation is not signal-eligible")
        if (
            reconciliation.instrument_id != instrument_id
            or reconciliation.interval_seconds != int(interval.total_seconds())
        ):
            raise ValueError(f"{asset}: reconciliation instrument or interval does not match")
        if (
            reconciliation.primary_source != primary_source
            or reconciliation.secondary_source != secondary_source
        ):
            raise ValueError(f"{asset}: reconciliation source identities do not match request")
        if (
            reconciliation.primary_only_timestamps
            or reconciliation.secondary_only_timestamps
            or reconciliation.discrepancies
            or reconciliation.reasons
        ):
            raise ValueError(f"{asset}: reconciliation report contains unresolved differences")
        primary[asset] = load_price_observations_from_store(
            store, instrument_id, interval, source_name=primary_source, start=start, end=end
        )
        secondary = load_price_observations_from_store(
            store, instrument_id, interval, source_name=secondary_source, start=start, end=end
        )
        p_times = tuple(item.timestamp.astimezone(UTC) for item in primary[asset])
        s_times = tuple(item.timestamp.astimezone(UTC) for item in secondary)
        if p_times != s_times:
            raise ValueError(f"{asset}: stored source timestamps differ")
        if len(p_times) != reconciliation.matched_bars:
            raise ValueError(f"{asset}: stored bar count does not match reconciliation report")
        if tuple(item.isoformat() for item in p_times) != tuple(
            reconciliation.matched_timestamps
        ):
            raise ValueError(f"{asset}: stored timestamps do not match reconciliation report")
        timestamp_payload = "\\n".join(item.isoformat() for item in p_times)
        reconciliation_lineage[asset] = {
            "report_id": reconciliation.report_id,
            "instrument_id": instrument_id,
            "interval_seconds": int(interval.total_seconds()),
            "primary_source": primary_source,
            "secondary_source": secondary_source,
            "matched_bars": len(p_times),
            "matched_timestamps_sha256": hashlib.sha256(
                timestamp_payload.encode("utf-8")
            ).hexdigest(),
        }
    result = backtest_buy_and_hold(
        primary,
        beginning_weights,
        initial_capital=initial_capital,
        periods_per_year=periods_per_year,
        risk_free_period_return=risk_free_period_return,
        benchmark_prices=benchmark_prices,
    )
    return PortfolioBacktestResult(
        timestamps=result.timestamps,
        equity_curve=result.equity_curve,
        period_returns=result.period_returns,
        portfolio_return=result.portfolio_return,
        annualized_volatility=result.annualized_volatility,
        max_drawdown=result.max_drawdown,
        sharpe_ratio=result.sharpe_ratio,
        benchmark_return=result.benchmark_return,
        reconciliation_lineage=reconciliation_lineage,
    )

def backtest_buy_and_hold(
    prices: Mapping[str, Sequence[PriceObservation]],
    beginning_weights: Mapping[str, float],
    *,
    initial_capital: float,
    periods_per_year: int = 252,
    risk_free_period_return: float | None = None,
    benchmark_prices: Sequence[PriceObservation] | None = None,
) -> PortfolioBacktestResult:
    """Backtest fixed initial holdings; weights drift naturally as prices move.

    Every asset must have an exact common timestamp intersection. Benchmark
    metrics are emitted only when a separately supplied benchmark series aligns
    exactly to that intersection. Sharpe is omitted unless a per-period
    risk-free return is explicitly supplied. Returns are gross of costs.
    """
    if not math.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError("initial capital must be finite and positive")
    if periods_per_year <= 0:
        raise ValueError("periods per year must be positive")
    if not prices or set(prices) != set(beginning_weights):
        raise ValueError("prices and beginning weights must cover exactly the same assets")
    if any(not asset.strip() for asset in prices):
        raise ValueError("asset identifiers cannot be blank")
    weights = dict(beginning_weights)
    if any(not math.isfinite(w) or w < 0 for w in weights.values()):
        raise ValueError("beginning weights must be finite and non-negative")
    if not math.isclose(sum(weights.values()), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("beginning weights must sum to one")
    if risk_free_period_return is not None and (
        not math.isfinite(risk_free_period_return) or risk_free_period_return <= -1
    ):
        raise ValueError("risk-free period return must be finite and above -100%")

    normalized = {asset: _normalize(values, asset) for asset, values in prices.items()}
    common = sorted(set.intersection(*(set(values) for values in normalized.values())))
    if len(common) < 3:
        raise ValueError("at least three common timestamps are required")
    if benchmark_prices is not None:
        benchmark = _normalize(benchmark_prices, "benchmark")
        if set(benchmark) != set(common):
            raise ValueError("benchmark timestamps must exactly match portfolio timestamps")
    else:
        benchmark = None

    units = {
        asset: initial_capital * weights[asset] / normalized[asset][common[0]]
        for asset in sorted(normalized)
    }
    equity = [initial_capital]
    returns: list[float] = []
    benchmark_return = (
        benchmark[common[-1]] / benchmark[common[0]] - 1.0
        if benchmark is not None else None
    )
    for previous, current in zip(common[:-1], common[1:], strict=True):
        value_before = sum(
            units[asset] * normalized[asset][previous] for asset in units
        )
        value_after = sum(
            units[asset] * normalized[asset][current] for asset in units
        )
        period_return = value_after / value_before - 1.0
        if not math.isfinite(period_return) or period_return <= -1:
            raise ValueError("portfolio period return is invalid")
        returns.append(period_return)
        equity.append(value_after)

    mean_return = sum(returns) / len(returns)
    variance = sum((value - mean_return) ** 2 for value in returns) / (len(returns) - 1)
    volatility = math.sqrt(variance * periods_per_year)
    peak = equity[0]
    max_drawdown = 0.0
    for value in equity:
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, (peak - value) / peak)
    sharpe = None
    if risk_free_period_return is not None and variance > 0:
        excess = [value - risk_free_period_return for value in returns]
        sharpe = (sum(excess) / len(excess)) / math.sqrt(variance) * math.sqrt(periods_per_year)

    return PortfolioBacktestResult(
        timestamps=tuple(common),
        equity_curve=tuple(equity),
        period_returns=tuple(returns),
        portfolio_return=equity[-1] / initial_capital - 1.0,
        annualized_volatility=volatility,
        max_drawdown=max_drawdown,
        sharpe_ratio=sharpe,
        benchmark_return=benchmark_return,
    )
