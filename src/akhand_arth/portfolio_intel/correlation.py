"""Correlation intelligence: four estimators, tail dependence and tested breakdown alerts."""
from __future__ import annotations

from dataclasses import dataclass
from math import atanh, erfc, sqrt

import numpy as np
from scipy.optimize import minimize
from scipy.stats import rankdata

WINDOWS = (5, 20, 60, 120, 250)


def pearson(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    if len(x) < 3 or (x.std(axis=0) == 0).any():
        raise ValueError("need three rows and non-constant columns")
    return np.corrcoef(x, rowvar=False)


def spearman(x: np.ndarray) -> np.ndarray:
    return pearson(rankdata(np.asarray(x, float), axis=0))


def ewma_covariance(x: np.ndarray, decay: float = 0.94) -> np.ndarray:
    """Zero-mean RiskMetrics estimator; the newest row has the largest weight."""
    if not 0 < decay < 1:
        raise ValueError("decay must be between 0 and 1")
    x = np.asarray(x, float)
    w = decay ** np.arange(len(x) - 1, -1, -1)
    return (x * (w / w.sum())[:, None]).T @ x


def to_correlation(cov: np.ndarray) -> np.ndarray:
    s = np.sqrt(np.diag(cov))
    return cov / np.outer(s, s)


def beta(asset: np.ndarray, benchmark: np.ndarray) -> float:
    """Regression slope: the asset's average move for a one-unit benchmark move."""
    c = np.cov(np.asarray(asset, float), np.asarray(benchmark, float))
    if c[1, 1] == 0:
        raise ValueError("benchmark does not move")
    return float(c[0, 1] / c[1, 1])


def rolling_pair(a: np.ndarray, b: np.ndarray, window: int) -> np.ndarray:
    """Pearson over the last ``window`` rows; NaN until the window is full."""
    out = np.full(len(a), np.nan)
    if window < 3 or len(a) < window:
        return out

    def total(v: np.ndarray) -> np.ndarray:
        c = np.concatenate([[0.0], np.cumsum(v)])
        return c[window:] - c[:-window]

    a, b = a - a.mean(), b - b.mean()
    sa, sb = total(a), total(b)
    cov = total(a * b) - sa * sb / window
    va, vb = total(a * a) - sa**2 / window, total(b * b) - sb**2 / window
    with np.errstate(invalid="ignore", divide="ignore"):
        out[window - 1 :] = np.clip(cov / np.sqrt(va * vb), -1, 1)
    return out


# --- DCC-GARCH(1,1), Gaussian two-step quasi maximum likelihood ------------------------
def garch_variance(r: np.ndarray, omega: float, alpha: float, beta: float) -> np.ndarray:
    h = np.empty(len(r))
    h[0] = r.var()
    for t in range(1, len(r)):
        h[t] = omega + alpha * r[t - 1] ** 2 + beta * h[t - 1]
    return h


def fit_garch(r: np.ndarray) -> tuple[float, float, float]:
    r = np.asarray(r, float) - np.mean(r)
    var = r.var()

    def loss(p: np.ndarray) -> float:
        a, b = p
        if a < 0 or b < 0 or a + b >= 0.9999:
            return 1e10
        h = garch_variance(r, var * (1 - a - b), a, b)  # variance targeting
        return float(0.5 * np.sum(np.log(h) + r * r / h))

    best = min(
        (minimize(loss, s, method="Nelder-Mead") for s in ([0.05, 0.9], [0.1, 0.8])),
        key=lambda m: m.fun,
    )
    a, b = best.x
    return float(var * (1 - a - b)), float(a), float(b)


@dataclass(frozen=True)
class DccFit:
    a: float
    b: float
    correlations: np.ndarray  # (T, N, N); row t uses information up to t-1
    next_correlation: np.ndarray  # forecast for the next session


def fit_dcc(x: np.ndarray) -> DccFit:
    x = np.asarray(x, float)
    x = x - x.mean(axis=0)
    z = np.column_stack([c / np.sqrt(garch_variance(c, *fit_garch(c))) for c in x.T])
    qbar = z.T @ z / len(z)

    def path(a: float, b: float) -> np.ndarray:
        q = np.empty((len(z) + 1, *qbar.shape))
        q[0] = qbar
        for t in range(len(z)):
            q[t + 1] = (1 - a - b) * qbar + a * np.outer(z[t], z[t]) + b * q[t]
        d = 1 / np.sqrt(np.einsum("tii->ti", q))
        return q * d[:, :, None] * d[:, None, :]

    def loss(p: np.ndarray) -> float:
        a, b = p
        if a < 0 or b < 0 or a + b >= 0.9999:
            return 1e10
        r = path(a, b)[:-1]
        solved = np.linalg.solve(r, z[:, :, None])[:, :, 0]
        return float(0.5 * np.sum(np.linalg.slogdet(r)[1] + np.sum(z * solved, axis=1)))

    best = min(
        (minimize(loss, s, method="Nelder-Mead") for s in ([0.02, 0.95], [0.05, 0.85])),
        key=lambda m: m.fun,
    )
    a, b = map(float, best.x)
    r = path(a, b)
    return DccFit(a, b, r[:-1], r[-1])


def lower_tail_dependence(a: np.ndarray, b: np.ndarray, q: float = 0.05) -> float:
    """P(b is in its worst q | a is in its worst q). Independence gives q; lock-step gives 1."""
    ua, ub = rankdata(a) / len(a), rankdata(b) / len(b)
    bad = ua <= q
    if not bad.any():
        raise ValueError("sample too small for this quantile")
    return float((ub[bad] <= q).mean())


@dataclass(frozen=True)
class BreakdownAlert:
    recent: float
    baseline: float
    p_value: float
    triggered: bool


def breakdown_alert(
    a: np.ndarray,
    b: np.ndarray,
    recent: int = 20,
    baseline: int = 120,
    min_change: float = 0.3,
    level: float = 0.01,
) -> BreakdownAlert:
    """Fisher z-test of the last ``recent`` rows against the ``baseline`` rows BEFORE them.

    Fires only when the change is both large and statistically unlikely. It asks for a hedge
    ratio review; it never closes a hedge by itself.
    """
    if len(a) < recent + baseline:
        raise ValueError("not enough history")
    r1 = float(np.corrcoef(a[-recent:], b[-recent:])[0, 1])
    old = slice(-recent - baseline, -recent)
    r0 = float(np.corrcoef(a[old], b[old])[0, 1])

    def z(r: float) -> float:
        return atanh(max(-0.999999, min(0.999999, r)))

    score = abs(z(r1) - z(r0)) / sqrt(1 / (recent - 3) + 1 / (baseline - 3))
    p = erfc(score / sqrt(2))
    return BreakdownAlert(r1, r0, p, abs(r1 - r0) >= min_change and p < level)
