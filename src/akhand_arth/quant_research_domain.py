"""Deterministic return and portfolio statistics from aligned price histories.

This is a research calculator, not a strategy selector or trade signal.
"""
from __future__ import annotations

from math import isfinite, sqrt
from statistics import fmean, stdev

from pydantic import Field, model_validator

from .contracts import Contract


class QuantResearchRequest(Contract):
    instrument_id: str = Field(min_length=1, max_length=100)
    prices: list[float] = Field(min_length=3, max_length=5000)
    benchmark_prices: list[float] | None = Field(default=None, min_length=3, max_length=5000)
    periods_per_year: int = Field(default=252, ge=1, le=100000)
    annual_risk_free_rate: float = Field(default=0.0, ge=-0.5, le=1.0)

    @model_validator(mode="after")
    def aligned_positive_prices(self) -> QuantResearchRequest:
        if any(not isfinite(value) or value <= 0 for value in self.prices):
            raise ValueError("prices must be finite and strictly positive")
        if self.benchmark_prices is not None:
            if len(self.benchmark_prices) != len(self.prices):
                raise ValueError("benchmark and asset price histories must have equal length")
            if any(
                not isfinite(value) or value <= 0
                for value in self.benchmark_prices
            ):
                raise ValueError("benchmark prices must be finite and strictly positive")
        return self


class QuantResearchAssessment(Contract):
    instrument_id: str
    observations: int
    return_observations: int
    cumulative_return_pct: float
    annualized_return_pct: float
    annualized_volatility_pct: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    maximum_drawdown_pct: float
    average_period_return_pct: float
    benchmark_correlation: float | None
    benchmark_beta: float | None
    annualized_alpha_pct: float | None
    warnings: list[str] = Field(default_factory=list)
    methodology: list[str]
    advisory_only: bool = True


def _returns(prices: list[float]) -> list[float]:
    return [current / previous - 1.0 for previous, current in zip(prices, prices[1:], strict=False)]


def _correlation(left: list[float], right: list[float]) -> float | None:
    left_mean, right_mean = fmean(left), fmean(right)
    left_dev = [value - left_mean for value in left]
    right_dev = [value - right_mean for value in right]
    left_ss = sum(value * value for value in left_dev)
    right_ss = sum(value * value for value in right_dev)
    denominator = sqrt(left_ss * right_ss)
    if denominator == 0:
        return None
    return sum(a * b for a, b in zip(left_dev, right_dev, strict=True)) / denominator


def assess_quant_research(request: QuantResearchRequest) -> QuantResearchAssessment:
    """Compute total return, annualized risk, drawdown and optional benchmark regression."""
    returns = _returns(request.prices)
    count = len(returns)
    cumulative = request.prices[-1] / request.prices[0] - 1.0
    annualized = (1.0 + cumulative) ** (request.periods_per_year / count) - 1.0
    average = fmean(returns)
    volatility = stdev(returns) if count > 1 else 0.0
    annualized_volatility = volatility * sqrt(request.periods_per_year)
    per_period_rf = (1.0 + request.annual_risk_free_rate) ** (1.0 / request.periods_per_year) - 1.0
    excess = [value - per_period_rf for value in returns]
    sharpe = (
        fmean(excess) / volatility * sqrt(request.periods_per_year)
        if volatility > 0
        else None
    )
    downside = [min(value - per_period_rf, 0.0) for value in returns]
    downside_deviation = sqrt(fmean(value * value for value in downside))
    sortino = (
        fmean(excess) / downside_deviation * sqrt(request.periods_per_year)
        if downside_deviation > 0
        else None
    )

    wealth = 1.0
    peak = 1.0
    max_drawdown = 0.0
    for value in returns:
        wealth *= 1.0 + value
        peak = max(peak, wealth)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - wealth) / peak)

    warnings: list[str] = []
    if sharpe is None:
        warnings.append("Sharpe ratio unavailable because return volatility is zero")
    if sortino is None:
        warnings.append("Sortino ratio unavailable because downside deviation is zero")

    correlation = beta = alpha = None
    if request.benchmark_prices is not None:
        benchmark_returns = _returns(request.benchmark_prices)
        correlation = _correlation(returns, benchmark_returns)
        benchmark_mean = fmean(benchmark_returns)
        benchmark_variance = stdev(benchmark_returns) ** 2 if count > 1 else 0.0
        if benchmark_variance > 0:
            covariance = sum(
                (asset - average) * (benchmark - benchmark_mean)
                for asset, benchmark in zip(returns, benchmark_returns, strict=True)
            ) / (count - 1)
            beta = covariance / benchmark_variance
            alpha = (
                average - per_period_rf - beta * (benchmark_mean - per_period_rf)
            ) * request.periods_per_year * 100
        else:
            warnings.append(
                "benchmark beta and alpha unavailable because benchmark variance is zero"
            )
        if correlation is None:
            warnings.append(
                "benchmark correlation unavailable because one return series is constant"
            )

    return QuantResearchAssessment(
        instrument_id=request.instrument_id,
        observations=len(request.prices),
        return_observations=count,
        cumulative_return_pct=cumulative * 100,
        annualized_return_pct=annualized * 100,
        annualized_volatility_pct=annualized_volatility * 100,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        maximum_drawdown_pct=max_drawdown * 100,
        average_period_return_pct=average * 100,
        benchmark_correlation=correlation,
        benchmark_beta=beta,
        annualized_alpha_pct=alpha,
        warnings=warnings,
        methodology=[
            "Simple close-to-close returns; no dividends, taxes, slippage or financing.",
            "Sample standard deviation and covariance; annualization uses caller-supplied "
            "periods_per_year.",
            "Maximum drawdown uses the supplied price path without external cash flows.",
            "Benchmark regression uses aligned observations and a zero-intercept beta "
            "covariance estimator.",
        ],
    )
