"""VaR, expected shortfall, block-bootstrap Monte Carlo and performance statistics."""
from __future__ import annotations

import numpy as np

YEAR = 252


def value_at_risk(returns: np.ndarray, level: float = 0.975) -> float:
    """Historical loss at ``level``, as a positive number."""
    return float(-np.quantile(np.asarray(returns, float), 1 - level))


def expected_shortfall(returns: np.ndarray, level: float = 0.975) -> float:
    r = np.sort(np.asarray(returns, float))
    k = max(1, int(np.ceil(len(r) * (1 - level) - 1e-9)))
    return float(-r[:k].mean())


def max_drawdown(returns: np.ndarray) -> float:
    curve = np.concatenate([[1.0], np.cumprod(1 + np.asarray(returns, float))])
    return float((1 - curve / np.maximum.accumulate(curve)).max())


def block_bootstrap(
    returns: np.ndarray, horizon: int = YEAR, paths: int = 5000, block: int = 10, seed: int = 7
) -> np.ndarray:
    """Terminal returns from resampled blocks of real days, which keeps volatility clusters."""
    r = np.asarray(returns, float)
    if len(r) < block:
        raise ValueError("history is shorter than one block")
    rng = np.random.default_rng(seed)
    count = -(-horizon // block)
    starts = rng.integers(0, len(r) - block + 1, size=(paths, count))
    index = (starts[:, :, None] + np.arange(block)).reshape(paths, -1)[:, :horizon]
    return np.prod(1 + r[index], axis=1) - 1


def summary(returns: np.ndarray) -> dict[str, float]:
    """Sharpe and Sortino here use a zero risk-free rate; compare portfolios, not to a bank FD."""
    r = np.asarray(returns, float)
    growth = float(np.prod(1 + r))
    annual = growth ** (YEAR / len(r)) - 1
    vol = float(r.std(ddof=1) * YEAR**0.5)
    down = float(np.sqrt(np.mean(np.minimum(r, 0) ** 2)) * YEAR**0.5)
    dd = max_drawdown(r)
    return {
        "annual_return": annual,
        "annual_volatility": vol,
        "sharpe": float(r.mean() * YEAR / vol) if vol else 0.0,
        "sortino": float(r.mean() * YEAR / down) if down else 0.0,
        "max_drawdown": dd,
        "calmar": annual / dd if dd else 0.0,
        "var_97_5": value_at_risk(r),
        "es_97_5": expected_shortfall(r),
    }
