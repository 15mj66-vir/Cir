"""Long-only, capped minimum-variance allocation using projected gradient descent."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import atan2, cos, sin, sqrt


def _project_capped_simplex(values: Sequence[float], upper: float) -> list[float]:
    count = len(values)
    if count == 0 or upper <= 0 or upper * count < 1 - 1e-12:
        raise ValueError("infeasible capped-simplex constraints")
    lower_bound, upper_bound = min(values) - upper, max(values)
    for _ in range(100):
        threshold = (lower_bound + upper_bound) / 2
        projected = [
            min(upper, max(0.0, value - threshold))
            for value in values
        ]
        if sum(projected) > 1:
            lower_bound = threshold
        else:
            upper_bound = threshold
    projected = [
        min(upper, max(0.0, value - upper_bound))
        for value in values
    ]
    residual = 1.0 - sum(projected)
    if residual < -1e-8:
        raise ValueError("simplex projection exceeded total allocation")
    for index in range(count):
        addition = min(residual, upper - projected[index])
        projected[index] += addition
        residual -= addition
        if residual <= 1e-12:
            break
    if abs(sum(projected) - 1.0) > 1e-8:
        raise ValueError("could not satisfy allocation constraints")
    return projected


def _validate_covariance(matrix: Sequence[Sequence[float]]) -> None:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise ValueError("covariance matrix must be non-empty and square")
    for row_index in range(size):
        for column_index in range(size):
            if abs(matrix[row_index][column_index] - matrix[column_index][row_index]) > 1e-8:
                raise ValueError("covariance matrix must be symmetric")
        if matrix[row_index][row_index] < -1e-12:
            raise ValueError("variance cannot be negative")

    # Jacobi eigenvalue iteration provides a dependency-free PSD check.
    work = [list(row) for row in matrix]
    for _ in range(max(1, 50 * size * size)):
        p, q, largest = 0, 0, 0.0
        for row_index in range(size):
            for column_index in range(row_index + 1, size):
                value = abs(work[row_index][column_index])
                if value > largest:
                    p, q, largest = row_index, column_index, value
        if largest < 1e-12:
            break
        angle = 0.5 * atan2(2 * work[p][q], work[q][q] - work[p][p])
        cosine, sine = cos(angle), sin(angle)
        app, aqq, apq = work[p][p], work[q][q], work[p][q]
        work[p][p] = cosine**2 * app - 2 * sine * cosine * apq + sine**2 * aqq
        work[q][q] = sine**2 * app + 2 * sine * cosine * apq + cosine**2 * aqq
        work[p][q] = work[q][p] = 0.0
        for index in range(size):
            if index not in (p, q):
                akp, akq = work[index][p], work[index][q]
                work[index][p] = work[p][index] = cosine * akp - sine * akq
                work[index][q] = work[q][index] = sine * akp + cosine * akq
    if min(work[index][index] for index in range(size)) < -1e-10:
        raise ValueError("covariance matrix must be positive semidefinite")


def _quadratic(
    weights: Sequence[float], matrix: Sequence[Sequence[float]]
) -> float:
    return sum(
        weights[row] * matrix[row][column] * weights[column]
        for row in range(len(weights))
        for column in range(len(weights))
    )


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
    count = len(symbols)
    if count != len(covariance_matrix) or len(set(symbols)) != count:
        raise ValueError("symbols must be unique and match covariance dimensions")
    if annualization_days <= 0 or max_iterations <= 0 or tolerance <= 0:
        raise ValueError("invalid optimizer controls")
    if not 0 <= diagonal_shrinkage <= 1:
        raise ValueError("diagonal_shrinkage must be in [0,1]")
    matrix = [
        [
            (1 - diagonal_shrinkage) * covariance_matrix[row][column]
            + (
                diagonal_shrinkage * covariance_matrix[row][row]
                if row == column
                else 0.0
            )
            for column in range(count)
        ]
        for row in range(count)
    ]
    _validate_covariance(matrix)
    lipschitz = max(sum(abs(value) for value in row) for row in matrix)
    if lipschitz <= 0:
        raise ValueError("covariance matrix has no positive variance")
    step_size = 1.0 / lipschitz
    weights = [1.0 / count] * count
    converged = False
    iterations = 0
    while iterations < max_iterations:
        iterations += 1
        gradient = [
            2 * sum(matrix[row][column] * weights[column] for column in range(count))
            for row in range(count)
        ]
        candidate = _project_capped_simplex(
            [weights[index] - step_size * gradient[index] for index in range(count)],
            max_weight,
        )
        change = max(
            abs(candidate[index] - weights[index])
            for index in range(count)
        )
        weights = candidate
        if change < tolerance:
            converged = True
            break
    variance = max(0.0, _quadratic(weights, matrix))
    daily_volatility = sqrt(variance)
    return MinimumVarianceResult(
        symbols=tuple(symbols),
        weights=dict(zip(symbols, weights, strict=True)),
        daily_variance=variance,
        daily_volatility=daily_volatility,
        annualized_volatility=daily_volatility * sqrt(annualization_days),
        iterations=iterations,
        converged=converged,
    )
