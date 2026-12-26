"""Long-only, capped minimum-variance allocation using projected gradient descent."""
from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, sin, sqrt
from collections.abc import Sequence


def _project_capped_simplex(values: Sequence[float], upper: float) -> list[float]:
    n = len(values)
    if n == 0 or upper <= 0 or upper * n < 1 - 1e-12:
        raise ValueError("infeasible capped-simplex constraints")
    lo, hi = min(values) - upper, max(values)
    for _ in range(100):
        theta = (lo + hi) / 2
        projected = [min(upper, max(0.0, v - theta)) for v in values]
        if sum(projected) > 1:
            lo = theta
        else:
            hi = theta
    projected = [min(upper, max(0.0, v - hi)) for v in values]
    total = sum(projected)
    if total <= 0:
        raise ValueError("projection failed")
    # Numerical residual is distributed only to assets with remaining capacity.
    residual = 1.0 - total
    for i in range(n):
        add = min(residual, upper - projected[i])
        projected[i] += add
        residual -= add
        if residual <= 1e-12:
            break
    if abs(sum(projected) - 1.0) > 1e-8:
        raise ValueError("could not satisfy allocation constraints")
    return projected


def _validate_covariance(matrix: Sequence[Sequence[float]]) -> None:
    n = len(matrix)
    if n == 0 or any(len(row) != n for row in matrix):
        raise ValueError("covariance matrix must be non-empty and square")
    for i in range(n):
        for j in range(n):
            if abs(matrix[i][j] - matrix[j][i]) > 1e-8:
                raise ValueError("covariance matrix must be symmetric")
        if matrix[i][i] < -1e-12:
            raise ValueError("variance cannot be negative")
    # Jacobi eigenvalue iteration provides a dependency-free PSD check.
    work = [list(row) for row in matrix]
    for _ in range(max(1, 50 * n * n)):
        p, q, largest = 0, 0, 0.0
        for i in range(n):
            for j in range(i + 1, n):
                if abs(work[i][j]) > largest:
                    p, q, largest = i, j, abs(work[i][j])
        if largest < 1e-12:
            break
        angle = 0.5 * atan2(2 * work[p][q], work[q][q] - work[p][p])
        c, s = cos(angle), sin(angle)
        app, aqq, apq = work[p][p], work[q][q], work[p][q]
        work[p][p] = c*c*app - 2*s*c*apq + s*s*aqq
        work[q][q] = s*s*app + 2*s*c*apq + c*c*aqq
        work[p][q] = work[q][p] = 0.0
        for k in range(n):
            if k not in (p, q):
                akp, akq = work[k][p], work[k][q]
                work[k][p] = work[p][k] = c*akp - s*akq
                work[k][q] = work[q][k] = s*akp + c*akq
    if min(work[i][i] for i in range(n)) < -1e-10:
        raise ValueError("covariance matrix must be positive semidefinite")


def _quadratic(weights: Sequence[float], matrix: Sequence[Sequence[float]]) -> float:
    return sum(weights[i] * matrix[i][j] * weights[j]
               for i in range(len(weights)) for j in range(len(weights)))


@dataclass(frozen=True)
class MinimumVarianceResult:
    symbols: tuple[str, ...]
    weights: dict[str, float]
    daily_variance: float
    daily_volatility: float
    annualized_volatility: float
    iterations: int
    converged: bool


def minimum_variance_weights(
    symbols: Sequence[str],
    covariance_matrix: Sequence[Sequence[float]],
    *,
    max_weight: float = 1.0,
    annualization_days: int = 252,
    max_iterations: int = 20_000,
    tolerance: float = 1e-11,
    diagonal_shrinkage: float = 0.10,
) -> MinimumVarianceResult:
    """Optimize fully invested, long-only weights; shorting is intentionally disabled."""
    _validate_covariance(covariance_matrix)
    n = len(symbols)
    if n != len(covariance_matrix) or len(set(symbols)) != n:
        raise ValueError("symbols must be unique and match covariance dimensions")
    if annualization_days <= 0 or max_iterations <= 0 or tolerance <= 0:
        raise ValueError("invalid optimizer controls")
    if not 0 <= diagonal_shrinkage <= 1:
        raise ValueError("diagonal_shrinkage must be in [0,1]")
    matrix = [
        [((1 - diagonal_shrinkage) * covariance_matrix[i][j]
          + (diagonal_shrinkage * covariance_matrix[i][i] if i == j else 0.0))
         for j in range(n)]
        for i in range(n)
    ]
    _validate_covariance(matrix)
    lipschitz = max(sum(abs(v) for v in row) for row in matrix)
    if lipschitz <= 0:
        raise ValueError("covariance matrix has no positive variance")
    step = 1.0 / lipschitz
    weights = [1.0 / n] * n
    converged = False
    iteration = 0\n    while iteration < max_iterations:\n        iteration += 1
        gradient = [2 * sum(matrix[i][j] * weights[j] for j in range(n)) for i in range(n)]
        candidate = _project_capped_simplex(
            [weights[i] - step * gradient[i] for i in range(n)], max_weight
        )
        delta = max(abs(candidate[i] - weights[i]) for i in range(n))
        weights = candidate
        if delta < tolerance:
            converged = True
            break
    variance = max(0.0, _quadratic(weights, matrix))
    daily_vol = sqrt(variance)
    return MinimumVarianceResult(
        tuple(symbols), dict(zip(symbols, weights, strict=True)), variance, daily_vol,
        daily_vol * sqrt(annualization_days), iteration, converged,
    )
