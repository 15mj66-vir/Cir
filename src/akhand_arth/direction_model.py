"""AI/ML department: a small learning model that must prove itself on data it never saw.

Logistic regression on four price features, trained only on the past, then scored on later
bars. If it does not beat simply quoting the base rate, it abstains.
"""
from __future__ import annotations

from collections.abc import Sequence
from math import exp, log, sqrt
from statistics import fmean, pstdev

from .contracts import Contract
from .indicators import efficiency_ratio
from .probability import brier_score, edge_p_value

LOOKBACK = 20


class ModelReport(Contract):
    trained_on: int
    tested_on: int
    skill: float | None  # above 0: better than the base rate on unseen bars
    p_value: float | None
    useful: bool
    probability_up: float | None
    note: str


def _features(closes: Sequence[float], i: int) -> list[float]:
    """Uses closes up to and including i, nothing later."""
    window = closes[i - LOOKBACK : i + 1]
    rets = [log(b / a) for a, b in zip(window, window[1:], strict=False)]
    vol = pstdev(rets) or 1e-9
    return [
        rets[-1] / vol,
        sum(rets[-5:]) / (vol * sqrt(5)),
        sum(rets) / (vol * sqrt(LOOKBACK)),
        efficiency_ratio(window, LOOKBACK),
    ]


def _sigmoid(x: float) -> float:
    return 1 / (1 + exp(-max(-30.0, min(30.0, x))))


def _fit(rows: list[list[float]], up: list[bool], steps: int, rate: float, ridge: float):
    k, n = len(rows[0]), len(rows)
    means = [fmean(r[j] for r in rows) for j in range(k)]
    scales = [pstdev([r[j] for r in rows]) or 1.0 for j in range(k)]
    z = [[(r[j] - means[j]) / scales[j] for j in range(k)] for r in rows]
    w, b = [0.0] * k, 0.0
    for _ in range(steps):
        errors = [
            _sigmoid(b + sum(a * c for a, c in zip(w, r, strict=True))) - y
            for r, y in zip(z, up, strict=True)
        ]
        b -= rate * sum(errors) / n
        w = [
            w[j] - rate * (sum(e * r[j] for e, r in zip(errors, z, strict=True)) / n + ridge * w[j])
            for j in range(k)
        ]

    def predict(row: list[float]) -> float:
        return _sigmoid(
            b + sum(w[j] * (row[j] - means[j]) / scales[j] for j in range(k))
        )

    return predict


def assess_direction(
    closes: Sequence[float], train_share: float = 0.6, steps: int = 150
) -> ModelReport:
    if any(not 0 < c < float("inf") for c in closes):
        raise ValueError("closes must be positive and finite")
    known = range(LOOKBACK, len(closes) - 1)  # the last close has no outcome yet
    if len(known) < 200:
        return ModelReport(
            trained_on=0, tested_on=0, skill=None, p_value=None, useful=False,
            probability_up=None, note="at least 221 closes are needed",
        )
    rows = [_features(closes, i) for i in known]
    up = [closes[i + 1] > closes[i] for i in known]
    cut = int(len(rows) * train_share)
    predict = _fit(rows[:cut], up[:cut], steps, 0.3, 0.01)
    base = fmean(up[:cut])
    forecasts, outcomes = [predict(r) for r in rows[cut:]], up[cut:]
    # Per-bar improvement over quoting the training base rate; its average must be clearly > 0.
    gains = [(base - y) ** 2 - (p - y) ** 2 for p, y in zip(forecasts, outcomes, strict=True)]
    p_value = edge_p_value(gains)
    skill = brier_score(forecasts, outcomes)["skill"]
    useful = skill > 0 and p_value < 0.05
    return ModelReport(
        trained_on=cut, tested_on=len(outcomes), skill=skill, p_value=p_value, useful=useful,
        probability_up=predict(_features(closes, len(closes) - 1)) if useful else None,
        note="beat the base rate on unseen bars" if useful else
        "did not beat the base rate on unseen bars, so it gives no view",
    )
