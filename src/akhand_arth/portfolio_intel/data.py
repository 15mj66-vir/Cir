"""Point-in-time return panel: quality checks first, then session alignment, then returns."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

import numpy as np


@dataclass
class SeriesReport:
    name: str
    rows: int
    missing: int = 0
    duplicates: int = 0
    out_of_order: int = 0
    non_positive: int = 0
    stale_run: int = 0
    outliers: list[date] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        """Outliers are reported, not rejected: real crashes look like outliers."""
        return not (self.duplicates or self.out_of_order or self.non_positive)


def check_series(
    name: str, dates: Sequence[date], prices: Sequence[float], outlier_sigmas: float = 10.0
) -> SeriesReport:
    p = np.asarray(prices, float)
    good = np.isfinite(p)
    report = SeriesReport(name, len(p), missing=int((~good).sum()))
    report.duplicates = len(dates) - len(set(dates))
    report.out_of_order = sum(b < a for a, b in zip(dates, dates[1:], strict=False))
    report.non_positive = int((p[good] <= 0).sum())
    if report.non_positive or good.sum() < 3:
        return report
    r = np.diff(np.log(p[good]))
    run = best = 0
    for x in r:
        run = run + 1 if x == 0 else 0
        best = max(best, run)
    report.stale_run = best
    spread = 1.4826 * float(np.median(np.abs(r - np.median(r)))) or float(r.std())
    if spread > 0:
        when = [d for d, ok in zip(dates, good, strict=True) if ok][1:]
        hits = np.abs(r - np.median(r)) > outlier_sigmas * spread
        report.outliers = [d for d, h in zip(when, hits, strict=True) if h]
    return report


@dataclass(frozen=True)
class Panel:
    dates: tuple[date, ...]
    names: tuple[str, ...]
    returns: np.ndarray  # simple returns; row t is the move INTO dates[t]

    def column(self, name: str) -> np.ndarray:
        return self.returns[:, self.names.index(name)]

    @property
    def log_returns(self) -> np.ndarray:
        return np.log1p(self.returns)


def build_panel(
    calendar: Sequence[date],
    prices: Mapping[str, Mapping[date, float]],
    closes_after_calendar: frozenset[str] = frozenset(),
    max_age_days: int = 5,
) -> Panel:
    """Align every asset to one trading calendar without using tomorrow's information.

    A market in ``closes_after_calendar`` (New York, seen from Mumbai) is read as of the day
    BEFORE each calendar date: that is the last close known when the calendar market shuts.
    A row is kept only when every market has a price of its own that no earlier kept row used.
    A holiday therefore joins two days into one move for ALL markets; a one-day move is never
    set against a two-day move, and an old price is never carried forward.
    """
    names = tuple(prices)
    ordered = {n: sorted(d for d, v in prices[n].items() if np.isfinite(v)) for n in names}
    where = dict.fromkeys(names, -1)
    used = dict.fromkeys(names, -1)
    dates: list[date] = []
    levels: list[list[float]] = []
    for day in calendar:
        row: list[float] = []
        for n in names:
            keys, i = ordered[n], where[n]
            late = n in closes_after_calendar
            while i + 1 < len(keys) and (keys[i + 1] < day if late else keys[i + 1] <= day):
                i += 1
            where[n] = i
            if i < 0 or (day - keys[i]).days > max_age_days:
                break
            if i == used[n] if late else keys[i] != day:
                break
            row.append(prices[n][keys[i]])
        if len(row) == len(names):
            dates.append(day)
            levels.append(row)
            used = dict(where)
    if len(levels) < 3:
        raise ValueError("not enough overlapping history")
    px = np.asarray(levels, float)
    if (px <= 0).any():
        raise ValueError("prices must be positive")
    return Panel(tuple(dates[1:]), names, px[1:] / px[:-1] - 1)
