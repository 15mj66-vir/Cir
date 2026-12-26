"""Deterministic portfolio stress scenarios from explicit user-supplied shocks.

No market data is fetched and no shock is presented as a forecast or loss cap.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class StressScenario:
    name: str
    shocks: Mapping[str, float]
    liquidity_haircuts: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ScenarioStressResult:
    scenario: str
    pnl: float
    loss_amount: float
    loss_fraction_of_capital: float
    emergency_threshold_breached: bool
    asset_pnl: Mapping[str, float]
    liquidity_loss_amount: float = 0.0


def build_historical_stress_scenarios(
    analytics: object,
    *,
    confidence_levels: tuple[float, ...] = (0.95, 0.99),
    liquidity_haircuts: Mapping[str, float] | None = None,
) -> tuple[StressScenario, ...]:
    """Build adverse per-asset shock scenarios from validated analytics returns.

    Each asset's empirical lower-tail return is selected independently. This
    is a conservative marginal-tail stress, not a joint historical day or a
    forecast. Callers must provide validated analytics from aligned sources.
    """
    assets = tuple(getattr(analytics, "assets", ()))
    returns = getattr(analytics, "returns", None)
    if not getattr(analytics, "converged", False) or len(assets) < 2:
        raise ValueError("converged multi-asset analytics are required")
    if not isinstance(returns, Mapping) or set(returns) != set(assets):
        raise ValueError("historical returns must exactly cover analytics assets")
    lengths = {len(returns[asset]) for asset in assets}
    if len(lengths) != 1 or not lengths or next(iter(lengths)) < 20:
        raise ValueError("at least 20 aligned historical returns are required")
    if not confidence_levels or len(set(confidence_levels)) != len(confidence_levels):
        raise ValueError("confidence levels must be non-empty and unique")
    for confidence in confidence_levels:
        if not math.isfinite(confidence) or not 0.5 < confidence < 1:
            raise ValueError("confidence levels must be between 0.5 and 1")
    haircuts = dict(liquidity_haircuts or {})
    if set(haircuts) - set(assets):
        raise ValueError("liquidity haircuts contain unknown analytics assets")
    for haircut in haircuts.values():
        if not math.isfinite(haircut) or not 0 <= haircut <= 1:
            raise ValueError("liquidity haircuts must be finite fractions in [0, 1]")

    scenarios: list[StressScenario] = []
    for confidence in confidence_levels:
        shocks: dict[str, float] = {}
        for asset in assets:
            series = tuple(float(value) for value in returns[asset])
            if any(not math.isfinite(value) or value < -1 for value in series):
                raise ValueError("historical returns must be finite and cannot be below -100%")
            ordered = sorted(series)
            tail_index = max(0, min(len(ordered) - 1, math.floor(
                (1.0 - confidence) * len(ordered)
            )))
            shocks[asset] = min(0.0, ordered[tail_index])
        label = f"historical_{int(round(confidence * 100))}pct_marginal_tail"
        scenarios.append(
            StressScenario(label, shocks, haircuts)
        )
    return tuple(scenarios)


def evaluate_stress_scenarios(
    positions: Mapping[str, float],
    scenarios: tuple[StressScenario, ...],
    *,
    capital: float,
    emergency_drawdown_fraction: float = 0.015,
) -> tuple[ScenarioStressResult, ...]:
    """Apply explicit fractional price shocks to signed position market values.

    Positive market value is long exposure; negative market value is short
    exposure. Every scenario must provide exactly one finite shock per held
    asset. Shock values are simple returns (e.g. -0.05 means -5%).
    """
    if not math.isfinite(capital) or capital <= 0:
        raise ValueError("capital must be finite and positive")
    if (
        not math.isfinite(emergency_drawdown_fraction)
        or not 0 < emergency_drawdown_fraction <= 1
    ):
        raise ValueError("emergency threshold must be within (0, 1]")
    if not positions:
        raise ValueError("at least one position is required")
    for asset, value in positions.items():
        if not asset.strip():
            raise ValueError("asset identifiers cannot be blank")
        if not math.isfinite(value):
            raise ValueError("position market values must be finite")
    names: set[str] = set()
    results: list[ScenarioStressResult] = []
    for scenario in scenarios:
        if not scenario.name.strip() or scenario.name in names:
            raise ValueError("scenario names must be non-blank and unique")
        names.add(scenario.name)
        if set(scenario.shocks) != set(positions):
            raise ValueError(f"{scenario.name}: shocks must cover exactly all held assets")
        if scenario.liquidity_haircuts and set(scenario.liquidity_haircuts) != set(positions):
            raise ValueError(f"{scenario.name}: liquidity haircuts must cover exactly all held assets")
        asset_pnl: dict[str, float] = {}
        for asset, shock in scenario.shocks.items():
            if not math.isfinite(shock) or shock < -1:
                raise ValueError("shocks must be finite and cannot be below -100%")
            asset_pnl[asset] = positions[asset] * shock
        pnl = sum(asset_pnl.values())
        liquidity_loss = 0.0
        for asset, haircut in scenario.liquidity_haircuts.items():
            if not math.isfinite(haircut) or not 0 <= haircut <= 1:
                raise ValueError("liquidity haircuts must be finite fractions in [0, 1]")
            liquidity_loss += abs(positions[asset]) * haircut
        loss = max(0.0, -pnl) + liquidity_loss
        loss_fraction = loss / capital
        results.append(
            ScenarioStressResult(
                scenario=scenario.name,
                pnl=pnl,
                loss_amount=loss,
                loss_fraction_of_capital=loss_fraction,
                emergency_threshold_breached=(
                    loss_fraction >= emergency_drawdown_fraction
                ),
                asset_pnl=asset_pnl,
                liquidity_loss_amount=liquidity_loss,
            )
        )
    return tuple(results)


@dataclass(frozen=True)
class CovarianceStressReport:
    variance_contribution: Mapping[str, float]
    volatility_contribution: Mapping[str, float]
    parametric_var: float
    parametric_expected_shortfall: float
    monte_carlo_var: float
    monte_carlo_expected_shortfall: float
    simulation_count: int
    confidence: float
    seed: int
    capital: float
    portfolio_weights: Mapping[str, float]
    volatility_multiplier: float = 1.0
    correlation_stress_fraction: float = 0.0


@dataclass(frozen=True)
class PortfolioRiskAttribution:
    """Euler risk attribution for a validated covariance stress portfolio."""

    variance_contribution: Mapping[str, float]
    volatility_contribution: Mapping[str, float]
    marginal_volatility: Mapping[str, float]
    var_contribution: Mapping[str, float]
    expected_shortfall_contribution: Mapping[str, float]
    contribution_fraction: Mapping[str, float]
    standalone_variance: float
    correlation_effect_variance: float
    total_volatility: float
    total_var: float
    total_expected_shortfall: float


def build_portfolio_risk_attribution(
    analytics: object,
    stress: CovarianceStressReport,
) -> PortfolioRiskAttribution:
    """Attribute covariance VaR/ES to assets using Euler contributions.

    Contributions are signed: a negatively correlated asset can reduce total
    portfolio risk. Marginal volatility is the local derivative with respect
    to an asset's capital weight, not a guaranteed outcome of a trade.
    """
    from statistics import NormalDist

    assets = tuple(getattr(analytics, "assets", ()))
    if not getattr(analytics, "converged", False) or len(assets) < 2:
        raise ValueError("converged multi-asset analytics are required")
    if set(stress.portfolio_weights) != set(assets):
        raise ValueError("stress weights must exactly cover analytics assets")
    if not math.isfinite(stress.capital) or stress.capital <= 0:
        raise ValueError("stress capital must be finite and positive")
    covariance: list[list[float]] = []
    try:
        base = [
            [float(analytics.covariance[left][right]) for right in assets]
            for left in assets
        ]
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("covariance matrix must cover every analytics asset pair") from exc
    deviations = [math.sqrt(max(0.0, base[i][i])) for i in range(len(assets))]
    for i in range(len(assets)):
        row: list[float] = []
        for j in range(len(assets)):
            if not math.isfinite(base[i][j]) or not math.isclose(
                base[i][j], base[j][i], rel_tol=1e-7, abs_tol=1e-12
            ):
                raise ValueError("covariance matrix must be finite and symmetric")
            if i == j:
                corr = 1.0
            elif deviations[i] == 0 or deviations[j] == 0:
                corr = 0.0
            else:
                corr = base[i][j] / (deviations[i] * deviations[j])
                if not math.isfinite(corr) or not -1 <= corr <= 1:
                    raise ValueError("covariance implies invalid correlation")
                corr += stress.correlation_stress_fraction * (1.0 - corr)
            row.append(
                deviations[i] * deviations[j]
                * stress.volatility_multiplier**2 * corr
            )
        covariance.append(row)
    weights = [stress.portfolio_weights[asset] for asset in assets]
    if any(not math.isfinite(w) or w < 0 for w in weights) or sum(weights) > 1 + 1e-8:
        raise ValueError("stress weights must be finite, non-negative and at most one")
    product = [
        sum(covariance[i][j] * weights[j] for j in range(len(assets)))
        for i in range(len(assets))
    ]
    variance = sum(weights[i] * product[i] for i in range(len(assets)))
    if variance <= 0 or not math.isfinite(variance):
        raise ValueError("positive finite portfolio variance is required")
    volatility = math.sqrt(variance)
    variance_contrib = {
        asset: weights[i] * product[i] for i, asset in enumerate(assets)
    }
    volatility_contrib = {
        asset: variance_contrib[asset] / volatility for asset in assets
    }
    marginal = {
        asset: product[i] / volatility for i, asset in enumerate(assets)
    }
    z = NormalDist().inv_cdf(stress.confidence)
    density = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    var_factor = stress.capital * z
    es_factor = stress.capital * density / (1 - stress.confidence)
    var_contrib = {
        asset: var_factor * volatility_contrib[asset] for asset in assets
    }
    es_contrib = {
        asset: es_factor * volatility_contrib[asset] for asset in assets
    }
    total_var = var_factor * volatility
    total_es = es_factor * volatility
    fractions = {
        asset: var_contrib[asset] / total_var if total_var else 0.0
        for asset in assets
    }
    standalone = sum(
        weights[i] ** 2 * covariance[i][i] for i in range(len(assets))
    )
    return PortfolioRiskAttribution(
        variance_contribution=variance_contrib,
        volatility_contribution=volatility_contrib,
        marginal_volatility=marginal,
        var_contribution=var_contrib,
        expected_shortfall_contribution=es_contrib,
        contribution_fraction=fractions,
        standalone_variance=standalone,
        correlation_effect_variance=variance - standalone,
        total_volatility=volatility,
        total_var=total_var,
        total_expected_shortfall=total_es,
    )


def _cholesky(matrix: list[list[float]]) -> list[list[float]]:
    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            value = matrix[i][j] - sum(
                lower[i][k] * lower[j][k] for k in range(j)
            )
            if i == j:
                if value < -1e-12:
                    raise ValueError("covariance matrix is not positive semidefinite")
                lower[i][j] = math.sqrt(max(value, 0.0))
            elif lower[j][j] > 1e-15:
                lower[i][j] = value / lower[j][j]
            elif abs(value) > 1e-10:
                raise ValueError("covariance matrix is not positive semidefinite")
    return lower


def build_covariance_stress_report(
    analytics: object,
    *,
    weights: Mapping[str, float],
    capital: float,
    confidence: float = 0.95,
    simulation_count: int = 20_000,
    seed: int = 17,
    horizon_periods: int = 1,
    volatility_multiplier: float = 1.0,
    correlation_stress_fraction: float = 0.0,
) -> CovarianceStressReport:
    """Calculate covariance risk contributions and normal Monte Carlo VaR/ES.

    Uses sample per-period covariance from PortfolioAnalytics and assumes zero
    expected returns and multivariate-normal shocks. Weights are fractions of
    total portfolio capital; any residual is treated as zero-return cash, so
    invested weights may sum to less than one and are never silently normalized.
    This is a sensitivity model, not a forecast. Monte Carlo results are
    reproducible for a fixed seed. It does not replace explicit gap scenarios.
    """
    import random
    from statistics import NormalDist

    assets = tuple(analytics.assets)
    if not getattr(analytics, "converged", False) or len(assets) < 2:
        raise ValueError("converged multi-asset analytics are required")
    if set(weights) != set(assets):
        raise ValueError("portfolio weights must exactly match analytics assets")
    if not math.isfinite(capital) or capital <= 0:
        raise ValueError("capital must be finite and positive")
    if not 0.5 < confidence < 1:
        raise ValueError("confidence must be between 0.5 and 1")
    if (
        isinstance(simulation_count, bool)
        or not isinstance(simulation_count, int)
        or simulation_count < 100
    ):
        raise ValueError("simulation count must be an integer of at least 100")
    if (
        isinstance(horizon_periods, bool)
        or not isinstance(horizon_periods, int)
        or horizon_periods <= 0
    ):
        raise ValueError("horizon periods must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if not math.isfinite(volatility_multiplier) or volatility_multiplier < 1:
        raise ValueError("volatility multiplier must be finite and at least one")
    if not math.isfinite(correlation_stress_fraction) or not 0 <= correlation_stress_fraction <= 1:
        raise ValueError("correlation stress fraction must be within [0, 1]")
    if any(not math.isfinite(value) or value < 0 for value in weights.values()):
        raise ValueError("weights must be finite and non-negative")
    total_weight = sum(weights.values())
    if total_weight > 1.0 + 1e-8:
        raise ValueError("portfolio weights cannot exceed total capital")

    try:
        covariance = [
            [float(analytics.covariance[left][right]) for right in assets]
            for left in assets
        ]
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "covariance matrix must cover every analytics asset pair"
        ) from exc
    for i in range(len(assets)):
        for j in range(len(assets)):
            value = covariance[i][j]
            if not math.isfinite(value) or not math.isclose(
                value, covariance[j][i], rel_tol=1e-7, abs_tol=1e-12
            ):
                raise ValueError("covariance matrix must be finite and symmetric")
    standard_deviations = [
        math.sqrt(max(0.0, covariance[i][i])) for i in range(len(assets))
    ]
    stressed_covariance = [[0.0] * len(assets) for _ in assets]
    for i in range(len(assets)):
        for j in range(len(assets)):
            if i == j:
                correlation = 1.0
            elif standard_deviations[i] == 0 or standard_deviations[j] == 0:
                correlation = 0.0
            else:
                correlation = covariance[i][j] / (
                    standard_deviations[i] * standard_deviations[j]
                )
                if not math.isfinite(correlation) or not -1 <= correlation <= 1:
                    raise ValueError("covariance implies invalid correlation")
                correlation += correlation_stress_fraction * (1.0 - correlation)
            stressed_covariance[i][j] = (
                standard_deviations[i] * standard_deviations[j]
                * volatility_multiplier**2 * correlation
            )
    covariance = stressed_covariance
    vector = [weights[asset] for asset in assets]
    product = [
        sum(covariance[i][j] * vector[j] for j in range(len(assets)))
        for i in range(len(assets))
    ]
    variance = sum(vector[i] * product[i] for i in range(len(assets)))
    if variance < -1e-12:
        raise ValueError("portfolio variance cannot be negative")
    variance = max(variance, 0.0)
    variance_contrib = {
        asset: vector[i] * product[i] for i, asset in enumerate(assets)
    }
    volatility_contrib = {
        asset: variance_contrib[asset] / math.sqrt(variance)
        if variance > 0 else 0.0
        for asset in assets
    }

    scale = math.sqrt(horizon_periods)
    volatility = math.sqrt(variance) * scale
    z_score = NormalDist().inv_cdf(confidence)
    density = math.exp(-0.5 * z_score * z_score) / math.sqrt(2 * math.pi)
    parametric_var = capital * volatility * z_score
    parametric_es = capital * volatility * density / (1 - confidence)

    lower = _cholesky(covariance)
    rng = random.Random(seed)
    losses: list[float] = []
    for _ in range(simulation_count):
        independent = [rng.gauss(0.0, 1.0) for _ in assets]
        correlated = [
            scale * sum(lower[i][j] * independent[j] for j in range(i + 1))
            for i in range(len(assets))
        ]
        portfolio_return = sum(
            vector[i] * correlated[i] for i in range(len(assets))
        )
        losses.append(-capital * portfolio_return)
    ordered = sorted(losses)
    tail_index = min(
        len(ordered) - 1,
        max(0, math.ceil(confidence * len(ordered)) - 1),
    )
    tail = ordered[tail_index:]
    return CovarianceStressReport(
        variance_contribution=variance_contrib,
        volatility_contribution=volatility_contrib,
        parametric_var=parametric_var,
        parametric_expected_shortfall=parametric_es,
        monte_carlo_var=ordered[tail_index],
        monte_carlo_expected_shortfall=sum(tail) / len(tail),
        simulation_count=simulation_count,
        confidence=confidence,
        seed=seed,
        capital=capital,
        portfolio_weights=dict(weights),
        volatility_multiplier=volatility_multiplier,
        correlation_stress_fraction=correlation_stress_fraction,
    )
