"""Deterministic return, covariance, correlation and long-only min-variance analytics.

Inputs must already be validated, aligned by timestamp, and sourced from
eligible historical datasets. This module does not fetch or repair prices.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from .historical_reconciliation import ReconciliationReport
from .historical_store import HistoricalBarStore


@dataclass(frozen=True)
class PriceObservation:
    timestamp: datetime
    close: float
    dataset_batch_id: str | None = None
    dataset_batch_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PortfolioAnalytics:
    assets: tuple[str, ...]
    observations: int
    returns: Mapping[str, tuple[float, ...]]
    covariance: Mapping[str, Mapping[str, float]]
    correlation: Mapping[str, Mapping[str, float]]
    minimum_variance_weights: Mapping[str, float]
    daily_variance: float
    annualized_volatility: float
    iterations: int
    converged: bool
    dataset_lineage: Mapping[str, tuple[str, ...]]
    reconciliation_lineage: Mapping[str, Mapping[str, object]] = field(default_factory=dict)


def _normalize_series(
    prices: Mapping[str, Sequence[PriceObservation]],
) -> tuple[tuple[str, ...], dict[str, dict[datetime, float]]]:
    if len(prices) < 2:
        raise ValueError("at least two assets are required")
    assets = tuple(sorted(prices))
    normalized: dict[str, dict[datetime, float]] = {}
    for asset in assets:
        if not asset.strip():
            raise ValueError("asset identifiers cannot be blank")
        series: dict[datetime, float] = {}
        for item in prices[asset]:
            stamp = item.timestamp
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError(f"{asset}: timestamps must be timezone-aware")
            value = float(item.close)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{asset}: prices must be finite and positive")
            key = stamp.astimezone(UTC)
            if key in series:
                raise ValueError(f"{asset}: duplicate price timestamp")
            series[key] = value
        if len(series) < 3:
            raise ValueError(f"{asset}: at least three price observations are required")
        normalized[asset] = series
    return assets, normalized


def _project_simplex(values: list[float]) -> list[float]:
    ordered = sorted(values, reverse=True)
    cumulative = 0.0
    rho = 0
    theta = 0.0
    for index, value in enumerate(ordered, start=1):
        cumulative += value
        candidate = (cumulative - 1.0) / index
        if value - candidate > 0:
            rho = index
            theta = candidate
    if rho == 0:
        return [1.0 / len(values)] * len(values)
    return [max(value - theta, 0.0) for value in values]


def _minimum_variance(
    covariance: list[list[float]],
    *,
    max_iterations: int,
    tolerance: float,
) -> tuple[list[float], float, int, bool]:
    count = len(covariance)
    lipschitz = max(sum(abs(value) for value in row) for row in covariance)
    if lipschitz <= 1e-18:
        weights = [1.0 / count] * count
        return weights, 0.0, 0, True
    step = 1.0 / lipschitz
    weights = [1.0 / count] * count
    converged = False
    iterations = 0
    while iterations < max_iterations:
        iterations += 1
        gradient = [
            2.0 * sum(covariance[i][j] * weights[j] for j in range(count))
            for i in range(count)
        ]
        updated = _project_simplex(
            [weights[i] - step * gradient[i] for i in range(count)]
        )
        delta = max(abs(updated[i] - weights[i]) for i in range(count))
        weights = updated
        if delta <= tolerance:
            converged = True
            break
    variance = sum(
        weights[i] * covariance[i][j] * weights[j]
        for i in range(count)
        for j in range(count)
    )
    return weights, max(variance, 0.0), iterations, converged


def analyze_portfolio(
    prices: Mapping[str, Sequence[PriceObservation]],
    *,
    periods_per_year: int = 252,
    max_iterations: int = 20_000,
    tolerance: float = 1e-12,
) -> PortfolioAnalytics:
    """Analyze aligned simple returns and solve long-only minimum variance.

    Timestamp intersection is exact after UTC normalization. No forward fill,
    interpolation, missing-bar repair, short positions, leverage or costs.
    """
    if periods_per_year <= 0 or max_iterations <= 0 or tolerance <= 0:
        raise ValueError("annualization, iteration limit and tolerance must be positive")
    assets, series = _normalize_series(prices)
    common = sorted(set.intersection(*(set(series[a]) for a in assets)))
    if len(common) < 3:
        raise ValueError("at least three common timestamps are required")
    returns: dict[str, tuple[float, ...]] = {}
    for asset in assets:
        values = [series[asset][stamp] for stamp in common]
        asset_returns = tuple(
            values[index] / values[index - 1] - 1.0
            for index in range(1, len(values))
        )
        if any(not math.isfinite(value) for value in asset_returns):
            raise ValueError(f"{asset}: return series contains non-finite values")
        returns[asset] = asset_returns

    count = len(assets)
    sample_count = len(common) - 1
    means = {
        asset: sum(returns[asset]) / sample_count
        for asset in assets
    }
    covariance_matrix = [[0.0] * count for _ in range(count)]
    for i, left in enumerate(assets):
        for j, right in enumerate(assets):
            covariance_matrix[i][j] = sum(
                (a - means[left]) * (b - means[right])
                for a, b in zip(returns[left], returns[right], strict=True)
            ) / (sample_count - 1)

    variances = [covariance_matrix[i][i] for i in range(count)]
    if any(value <= 0 or not math.isfinite(value) for value in variances):
        raise ValueError("each asset must have positive finite sample variance")
    correlation_matrix = [
        [
            covariance_matrix[i][j] / math.sqrt(variances[i] * variances[j])
            for j in range(count)
        ]
        for i in range(count)
    ]
    weights, portfolio_variance, iterations, converged = _minimum_variance(
        covariance_matrix,
        max_iterations=max_iterations,
        tolerance=tolerance,
    )
    if not converged:
        raise RuntimeError("minimum-variance optimizer did not converge")
    return PortfolioAnalytics(
        assets=assets,
        observations=sample_count,
        returns=returns,
        dataset_lineage={
            asset: tuple(sorted({
                batch_id
                for item in prices[asset]
                for batch_id in item.dataset_batch_ids
                + ((item.dataset_batch_id,) if item.dataset_batch_id is not None else ())
            }))
            for asset in assets
        },
        covariance={
            left: {right: covariance_matrix[i][j] for j, right in enumerate(assets)}
            for i, left in enumerate(assets)
        },
        correlation={
            left: {right: correlation_matrix[i][j] for j, right in enumerate(assets)}
            for i, left in enumerate(assets)
        },
        minimum_variance_weights={
            asset: weights[index] for index, asset in enumerate(assets)
        },
        daily_variance=portfolio_variance,
        annualized_volatility=math.sqrt(portfolio_variance * periods_per_year),
        iterations=iterations,
        converged=converged,
    )



def analyze_reconciled_store_sources(
    store: HistoricalBarStore,
    instrument_ids: Mapping[str, str],
    interval: timedelta,
    *,
    primary_source: str,
    secondary_source: str,
    reconciliations: Mapping[str, ReconciliationReport],
    periods_per_year: int = 252,
    max_iterations: int = 20_000,
    tolerance: float = 1e-12,
    start: datetime | None = None,
    end: datetime | None = None,
) -> PortfolioAnalytics:
    """Run covariance/min-variance analytics with exact two-source audit evidence.

    Each asset requires a passing report whose source names, instrument,
    interval and complete ordered UTC timestamp list exactly match both
    signal-eligible stored source series. Analytics use the primary series;
    no averaging or silent source substitution occurs.
    """
    if (
        interval.total_seconds() <= 0
        or interval.total_seconds() != int(interval.total_seconds())
    ):
        raise ValueError("interval must be a whole positive number of seconds")
    if start is not None and (start.tzinfo is None or start.utcoffset() is None):
        raise ValueError("start must be timezone-aware")
    if end is not None and (end.tzinfo is None or end.utcoffset() is None):
        raise ValueError("end must be timezone-aware")
    if start is not None and end is not None and start > end:
        raise ValueError("start must not be after end")
    if not primary_source.strip() or not secondary_source.strip():
        raise ValueError("both source names are required")
    if primary_source == secondary_source:
        raise ValueError("independent source names must be distinct")
    if not instrument_ids or set(instrument_ids) != set(reconciliations):
        raise ValueError("one reconciliation report is required for every asset")
    prices: dict[str, tuple[PriceObservation, ...]] = {}
    lineage: dict[str, Mapping[str, object]] = {}
    for asset, instrument_id in instrument_ids.items():
        if not asset.strip() or not instrument_id.strip():
            raise ValueError("asset and instrument identifiers cannot be blank")
        report = reconciliations[asset]
        if not report.eligible_for_signal or report.reasons or report.discrepancies:
            raise ValueError(f"{asset}: reconciliation is not signal-eligible")
        if report.primary_only_timestamps or report.secondary_only_timestamps:
            raise ValueError(f"{asset}: reconciliation contains unmatched timestamps")
        if (
            report.instrument_id != instrument_id
            or report.interval_seconds != int(interval.total_seconds())
        ):
            raise ValueError(f"{asset}: reconciliation instrument or interval does not match")
        if (
            report.primary_source != primary_source
            or report.secondary_source != secondary_source
        ):
            raise ValueError(f"{asset}: reconciliation source identities do not match")

        def read_source(
            source_name: str, selected_instrument_id: str = instrument_id
        ) -> tuple[dict[str, object], ...]:
            rows = store.load_signal_eligible(
                selected_instrument_id,
                interval,
                source_name=source_name,
                start=start,
                end=end
            )
            return tuple(rows)
        primary_rows = read_source(primary_source)
        secondary_rows = read_source(secondary_source)
        p_times = tuple(
            datetime.fromisoformat(str(row["time"])).astimezone(UTC).isoformat()
            for row in primary_rows
        )
        s_times = tuple(
            datetime.fromisoformat(str(row["time"])).astimezone(UTC).isoformat()
            for row in secondary_rows
        )
        expected_times = tuple(report.matched_timestamps)
        if p_times != s_times:
            raise ValueError(f"{asset}: stored source timestamps differ")
        if len(p_times) < 3 or len(p_times) != report.matched_bars:
            raise ValueError(f"{asset}: stored bar count does not match reconciliation report")
        if p_times != expected_times:
            raise ValueError(f"{asset}: stored timestamps do not match reconciliation report")
        prices[asset] = tuple(
            PriceObservation(
                datetime.fromisoformat(str(row["time"])),
                float(row["close"]),
                dataset_batch_ids=tuple(row["batch_ids"]),
            )
            for row in primary_rows
        )
        timestamp_payload = "\\n".join(p_times)
        lineage[asset] = {
            "report_id": report.report_id,
            "instrument_id": instrument_id,
            "interval_seconds": int(interval.total_seconds()),
            "primary_source": primary_source,
            "secondary_source": secondary_source,
            "matched_bars": len(p_times),
            "matched_timestamps_sha256": hashlib.sha256(
                timestamp_payload.encode("utf-8")
            ).hexdigest(),
        }
    result = analyze_portfolio(
        prices,
        periods_per_year=periods_per_year,
        max_iterations=max_iterations,
        tolerance=tolerance,
    )
    return PortfolioAnalytics(
        assets=result.assets,
        observations=result.observations,
        returns=result.returns,
        covariance=result.covariance,
        correlation=result.correlation,
        minimum_variance_weights=result.minimum_variance_weights,
        daily_variance=result.daily_variance,
        annualized_volatility=result.annualized_volatility,
        iterations=result.iterations,
        converged=result.converged,
        dataset_lineage=result.dataset_lineage,
        reconciliation_lineage=lineage,
    )
