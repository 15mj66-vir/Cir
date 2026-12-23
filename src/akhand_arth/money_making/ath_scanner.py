"""Record-high scanner: which sectors and stocks may make a new high within the next week?

The answer is a frequency, not a forecast: "of all past days that looked like today, this share
made a new high within `HORIZON` trading days". Everything at bar i uses bars 0..i only.

Sector indices are read on closing prices only (early index files have no open/high/low), so a
sector "high" is a closing high. Index files start in 2012: a peak before that is not in the
data (Nifty Realty's 2008 peak is the important case), hence "record high in the data".
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .features import NaN, Series, compute

HORIZON = 5  # trading days: one week
WARMUP = 250  # bars needed before a "record high" means anything
FRESH_BARS = 20  # no new high for this long = approaching; otherwise already running
DISTANCE_EDGES = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 10.0)  # in ATRs below the high


def load_index(path: str | Path, symbol: str | None = None) -> Series:
    """Index CSV on closes only; rows without a usable close are dropped."""
    s = Series(symbol or Path(path).stem.upper(), [], [], [], [], [], [], [])
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                c = float(r["Close"])
            except ValueError:
                continue
            if not c > 0:
                continue
            s.dates.append(date.fromisoformat(r["Date"]))
            for col in (s.open, s.high, s.low, s.close):
                col.append(c)
            s.volume.append(0.0)
            s.delivery.append(None)
    return s


def add_high_features(s: Series) -> Series:
    """Add record high so far, bars since it, distance to it in ATRs, and 20-day return."""
    if "atr" not in s.ind:
        compute(s)
    high, since, dist, top, at = [], [], [], 0.0, 0
    for i, h in enumerate(s.high):
        if h > top:
            top, at = h, i
        a = s.ind["atr"][i]
        ok = i >= WARMUP and a == a and a > 0
        high.append(top)
        since.append(float(i - at))
        dist.append((top - s.close[i]) / a if ok else NaN)
    s.ind["rec_high"], s.ind["since_high"], s.ind["dist_atr"] = high, since, dist
    s.ind["roc20"] = [s.close[i] / s.close[i - 20] - 1 if i >= 20 else NaN for i in range(len(s))]
    return s


def reached(s: Series, i: int, horizon: int = HORIZON) -> bool | None:
    """Did a new record high come within `horizon` bars after i? None if not yet known."""
    if i + horizon >= len(s):
        return None
    return max(s.high[i + 1 : i + 1 + horizon]) > s.ind["rec_high"][i]


def is_fresh(s: Series, i: int) -> bool:
    return s.ind["since_high"][i] >= FRESH_BARS


Cell = tuple[int, bool, bool]


def cell(s: Series, i: int, market: Series) -> Cell | None:
    """(distance bucket, approaching rather than running, stronger than market over 20 days)."""
    d, r = s.ind["dist_atr"][i], s.ind["roc20"][i]
    j = market.index_on_or_before(s.dates[i])
    if j is None or d != d or r != r or market.ind["roc20"][j] != market.ind["roc20"][j]:
        return None
    return sum(d > e for e in DISTANCE_EDGES), is_fresh(s, i), r > market.ind["roc20"][j]


@dataclass
class HitModel:
    """Past frequency of a new high per cell, falling back to distance alone when data is thin."""

    min_count: int = 100
    cells: dict[Cell, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0]))
    by_distance: dict[int, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0]))

    def fit(self, series: Iterable[Series], market: Series, start: date, before: date) -> HitModel:
        """Learn only from days whose full outcome was known before `before`."""
        for s in series:
            for i in range(WARMUP, len(s) - HORIZON):
                if s.dates[i] < start or s.dates[i + HORIZON] >= before:
                    continue
                c, y = cell(s, i, market), reached(s, i)
                if c is None:
                    continue
                for box in (self.cells[c], self.by_distance[c[0]]):
                    box[0] += 1
                    box[1] += bool(y)
        return self

    def probability(self, c: Cell | None, distance_only: bool = False) -> float | None:
        if c is None:
            return None
        n, hits = self.cells.get(c, (0, 0))
        if distance_only or n < self.min_count:
            n, hits = self.by_distance.get(c[0], (0, 0))
        return hits / n if n >= self.min_count else None

    def count(self, c: Cell) -> int:
        n = self.cells.get(c, (0, 0))[0]
        return n if n >= self.min_count else self.by_distance.get(c[0], (0, 0))[0]


@dataclass(frozen=True)
class Candidate:
    name: str
    kind: str  # "sector" or "stock"
    sector: str
    as_of: str
    close: float
    record_high: float
    distance_pct: float
    distance_atr: float
    days_since_high: int
    return_20d: float
    beats_market: bool
    state: str  # "approaching" or "running"
    probability: float
    similar_days: int


def assess(s: Series, model: HitModel, market: Series, kind: str, sector: str) -> Candidate | None:
    i = len(s) - 1
    c = cell(s, i, market)
    p = model.probability(c)
    if c is None or p is None:
        return None
    top = s.ind["rec_high"][i]
    return Candidate(
        name=s.symbol.split("#")[0],
        kind=kind,
        sector=sector,
        as_of=str(s.dates[i]),
        close=round(s.close[i], 2),
        record_high=round(top, 2),
        distance_pct=round((1 - s.close[i] / top) * 100, 2),
        distance_atr=round(s.ind["dist_atr"][i], 2),
        days_since_high=int(s.ind["since_high"][i]),
        return_20d=round(s.ind["roc20"][i] * 100, 2),
        beats_market=c[2],
        state="approaching" if c[1] else "running",
        probability=round(p, 3),
        similar_days=model.count(c),
    )


def load_sector_map(path: str | Path) -> dict[str, list[str]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


# ---- entry rules for the validation run --------------------------------------------------------

SectorOf = Callable[[str], Series | None]


def near_high_rule(model: HitModel, market: Series, threshold: float = 0.5):
    """Approaching its record high, above EMA50, and past odds at or over the threshold."""

    def rule(s: Series, i: int) -> bool:
        if not is_fresh(s, i) or not s.close[i] > s.ind["ema50"][i]:
            return False
        p = model.probability(cell(s, i, market))
        return p is not None and p >= threshold

    return rule


def first_high_rule(s: Series, i: int) -> bool:
    """First close above the old record high after at least FRESH_BARS without a new one."""
    return (
        i > WARMUP
        and s.ind["since_high"][i - 1] >= FRESH_BARS
        and s.close[i] > s.ind["rec_high"][i - 1]
    )


def with_sector(rule, sector_of: SectorOf, model: HitModel, market: Series, threshold: float = 0.5):
    """Also require the stock's own sector index to be running or likely to make a new high."""

    def both(s: Series, i: int) -> bool:
        if not rule(s, i):
            return False
        sec = sector_of(s.symbol)
        j = sec.index_on_or_before(s.dates[i]) if sec is not None else None
        if j is None:
            return False
        p = model.probability(cell(sec, j, market))
        return p is not None and p >= threshold

    return both


def scan(
    sectors: Sequence[Series],
    stocks: Sequence[Series],
    sector_of: Callable[[str], str],
    sector_model: HitModel,
    stock_model: HitModel,
    market: Series,
    threshold: float = 0.5,
) -> dict:
    """Latest-bar report. Instruments whose data stops before the market's last bar are left out."""
    last = market.dates[-1]
    stale = [s.symbol for s in [*sectors, *stocks] if s.dates[-1] != last]
    secs = [assess(s, sector_model, market, "sector", s.symbol) for s in sectors
            if s.dates[-1] == last]
    stks = [assess(s, stock_model, market, "stock", sector_of(s.symbol)) for s in stocks
            if s.dates[-1] == last]
    secs = sorted((c for c in secs if c), key=lambda c: -c.probability)
    strong = {c.name for c in secs if c.probability >= threshold}
    hits = sorted(
        (c for c in stks if c and c.probability >= threshold),
        key=lambda c: (c.sector not in strong, -c.probability, c.distance_atr),
    )
    return {
        "as_of": str(last),
        "horizon_trading_days": HORIZON,
        "threshold": threshold,
        "sectors": secs,
        "strong_sectors": sorted(strong),
        "stocks": hits,
        "stale": sorted(stale),
        "note": "Past frequencies, not forecasts. Reaching a high is not the same as a profit.",
    }
