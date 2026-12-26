"""Covariance shrinkage and four constrained allocation modes."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize


def ledoit_wolf(x: np.ndarray) -> tuple[np.ndarray, float]:
    """Shrink the sample covariance to a scaled identity. Returns (covariance, intensity)."""
    x = np.asarray(x, float)
    n, p = x.shape
    if n < 2:
        raise ValueError("need at least two rows")
    x = x - x.mean(axis=0)
    s = x.T @ x / n
    mu = np.trace(s) / p
    d2 = ((s - mu * np.eye(p)) ** 2).sum() / p
    b2 = ((x**2).T @ (x**2) / n - s**2).sum() / p / n
    k = 0.0 if d2 == 0 else float(min(b2, d2) / d2)
    return (1 - k) * s + k * mu * np.eye(p), k


def assert_psd(cov: np.ndarray, tolerance: float = 1e-10) -> None:
    if not np.isfinite(cov).all() or not np.allclose(cov, cov.T):
        raise ValueError("covariance must be finite and symmetric")
    if np.linalg.eigvalsh(cov).min() < -tolerance * max(1.0, float(np.trace(cov))):
        raise ValueError("covariance is not positive semi-definite")


@dataclass(frozen=True)
class Constraints:
    max_weight: float = 0.6
    min_weight: float = 0.0
    group_caps: Mapping[str, float] = field(default_factory=dict)
    groups: Mapping[str, str] = field(default_factory=dict)
    max_correlated: float | None = None  # cap on the joint weight of each highly correlated pair
    correlated_above: float = 0.8


def _linear_caps(names: Sequence[str], cov: np.ndarray, c: Constraints) -> list[tuple]:
    caps = []
    for group, cap in c.group_caps.items():
        mask = np.array([float(c.groups.get(n) == group) for n in names])
        if mask.any():
            caps.append((mask, cap))
    if c.max_correlated is not None:
        s = np.sqrt(np.diag(cov))
        rho = cov / np.outer(s, s)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if rho[i, j] > c.correlated_above:
                    mask = np.zeros(len(names))
                    mask[[i, j]] = 1
                    caps.append((mask, c.max_correlated))
    return caps


MODES = ("equal", "min_variance", "risk_parity", "max_diversification")


def allocate(
    mode: str, names: Sequence[str], cov: np.ndarray, limits: Constraints | None = None
) -> np.ndarray:
    """Fully invested long-only weights. Raises rather than return a constraint breach."""
    limits = limits or Constraints()
    assert_psd(cov)
    n = len(names)
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode}")
    start = np.full(n, 1 / n)
    if mode == "equal":
        return start
    unit = cov / np.mean(np.diag(cov))  # scale-free, so solver tolerances mean something
    vol = np.sqrt(np.diag(unit))

    def variance(w: np.ndarray) -> float:
        return float(w @ unit @ w)

    def parity(w: np.ndarray) -> float:
        share = w * (unit @ w) / variance(w)
        return float(((share - 1 / n) ** 2).sum())

    def negative_diversification(w: np.ndarray) -> float:
        return -float(w @ vol) / variance(w) ** 0.5

    objective = {
        "min_variance": variance,
        "risk_parity": parity,
        "max_diversification": negative_diversification,
    }[mode]
    caps = _linear_caps(names, cov, limits)
    rules = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    rules += [{"type": "ineq", "fun": lambda w, m=m, cap=cap: cap - m @ w} for m, cap in caps]
    found = minimize(
        objective, start, method="SLSQP", bounds=[(limits.min_weight, limits.max_weight)] * n,
        constraints=rules, options={"ftol": 1e-13, "maxiter": 500},
    )
    w = found.x
    broken = (
        abs(w.sum() - 1) > 1e-6
        or w.min() < limits.min_weight - 1e-6
        or w.max() > limits.max_weight + 1e-6
        or any(m @ w > cap + 1e-6 for m, cap in caps)
    )
    if broken or not np.isfinite(w).all():
        raise ValueError("no allocation satisfies the constraints")
    w = np.clip(w, limits.min_weight, limits.max_weight)
    return w / w.sum()


def risk_contributions(w: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """Share of portfolio variance from each asset; sums to one."""
    return w * (cov @ w) / float(w @ cov @ w)


def scale_to_risk_budget(
    w: np.ndarray, history: np.ndarray, max_daily_es: float, level: float = 0.975
) -> np.ndarray:
    """Risk-constrained mode: keep the mix, hold cash until 1-day ES fits the budget."""
    from .risk_measures import expected_shortfall

    es = expected_shortfall(history @ w, level)
    return w * min(1.0, max_daily_es / es) if es > 0 else w
