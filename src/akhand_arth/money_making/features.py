"""Daily OHLCV series with every indicator precomputed once, so rules are O(1) per bar.

Indicator value at index i uses bars 0..i only (no look-ahead). Rolling extremes such as
`hh55` exclude bar i itself, so "close above the 55-day high" means a fresh breakout.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

NaN = float("nan")


@dataclass
class Series:
    symbol: str
    dates: list[date]
    open: list[float]
    high: list[float]
    low: list[float]
    close: list[float]
    volume: list[float]
    delivery: list[float | None] = field(default_factory=list)
    ind: dict[str, list[float]] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.dates)

    def index_on_or_before(self, day: date) -> int | None:
        lo, hi = 0, len(self.dates) - 1
        if hi < 0 or self.dates[0] > day:
            return None
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.dates[mid] <= day:
                lo = mid
            else:
                hi = mid - 1
        return lo


def _ema(values: list[float], n: int) -> list[float]:
    out, k, cur = [], 2 / (n + 1), None
    for i, v in enumerate(values):
        cur = v if cur is None else cur + k * (v - cur)
        out.append(cur if i >= n - 1 else NaN)
    return out


def _sma(values: list[float], n: int) -> list[float]:
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total / n if i >= n - 1 else NaN)
    return out


def _wilder(values: list[float], n: int) -> list[float]:
    out, cur = [], None
    for i, v in enumerate(values):
        if i < n - 1:
            out.append(NaN)
            continue
        if cur is None:
            cur = sum(values[:n]) / n
        else:
            cur = (cur * (n - 1) + v) / n
        out.append(cur)
    return out


def _rolling(values: list[float], n: int, fn, include_today: bool = False) -> list[float]:
    """fn over the n values before i (or ending at i when include_today)."""
    out = []
    for i in range(len(values)):
        a, b = (i - n + 1, i + 1) if include_today else (i - n, i)
        out.append(fn(values[a:b]) if a >= 0 else NaN)
    return out


def _std(window: list[float]) -> float:
    m = sum(window) / len(window)
    return (sum((x - m) ** 2 for x in window) / len(window)) ** 0.5


def _rsi(close: list[float], n: int) -> list[float]:
    gains = [0.0] + [max(close[i] - close[i - 1], 0) for i in range(1, len(close))]
    losses = [0.0] + [max(close[i - 1] - close[i], 0) for i in range(1, len(close))]
    ag, al = _wilder(gains[1:], n), _wilder(losses[1:], n)
    out = [NaN]
    for g, lo in zip(ag, al, strict=True):
        out.append(NaN if g != g else (100.0 if lo == 0 else 100 - 100 / (1 + g / lo)))
    return out


def _adx(high: list[float], low: list[float], close: list[float], n: int = 14) -> list[float]:
    tr, pdm, ndm = [], [], []
    for i in range(1, len(close)):
        up, dn = high[i] - high[i - 1], low[i - 1] - low[i]
        pdm.append(up if up > dn and up > 0 else 0.0)
        ndm.append(dn if dn > up and dn > 0 else 0.0)
        tr.append(max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1])))
    atr_, p, m = _wilder(tr, n), _wilder(pdm, n), _wilder(ndm, n)
    dx = []
    for a, pp, mm in zip(atr_, p, m, strict=True):
        if a != a or a == 0:
            dx.append(NaN)
            continue
        pdi, ndi = 100 * pp / a, 100 * mm / a
        dx.append(0.0 if pdi + ndi == 0 else 100 * abs(pdi - ndi) / (pdi + ndi))
    first = next((i for i, v in enumerate(dx) if v == v), None)
    adx = [NaN] * len(dx)
    if first is not None and first + n <= len(dx):
        cur = sum(dx[first : first + n]) / n
        adx[first + n - 1] = cur
        for i in range(first + n, len(dx)):
            cur = (cur * (n - 1) + dx[i]) / n
            adx[i] = cur
    return [NaN] + adx


def compute(s: Series) -> Series:
    o, h, lo, c, v = s.open, s.high, s.low, s.close, s.volume
    n = len(c)
    tr = [h[0] - lo[0]] + [
        max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])) for i in range(1, n)
    ]
    ind = s.ind
    ind["ema20"], ind["ema50"], ind["ema200"] = _ema(c, 20), _ema(c, 50), _ema(c, 200)
    ind["sma5"], ind["sma20"] = _sma(c, 5), _sma(c, 20)
    ind["atr"] = _wilder(tr, 14)
    ind["rsi14"], ind["rsi2"] = _rsi(c, 14), _rsi(c, 2)
    ind["adx"] = _adx(h, lo, c)
    sd = _rolling(c, 20, _std, include_today=True)
    ind["bb_up"] = [m + 2 * d for m, d in zip(ind["sma20"], sd, strict=True)]
    ind["bb_lo"] = [m - 2 * d for m, d in zip(ind["sma20"], sd, strict=True)]
    ind["bb_width"] = [
        (u - d) / m if m == m and m else NaN
        for u, d, m in zip(ind["bb_up"], ind["bb_lo"], ind["sma20"], strict=True)
    ]
    ind["bbw_min120"] = _rolling(ind["bb_width"], 120, lambda w: min(w))
    ind["hh20"], ind["ll20"] = _rolling(h, 20, max), _rolling(lo, 20, min)
    ind["hh55"], ind["ll55"] = _rolling(h, 55, max), _rolling(lo, 55, min)
    ind["hh100"] = _rolling(h, 100, max)
    ind["vol20"] = _rolling(v, 20, lambda w: sum(w) / len(w))
    rng = [h[i] - lo[i] for i in range(n)]
    ind["nr7"] = [1.0 if i >= 6 and rng[i] == min(rng[i - 6 : i + 1]) else 0.0 for i in range(n)]
    ind["roc120"] = [c[i] / c[i - 120] - 1 if i >= 120 else NaN for i in range(n)]
    dpct = [
        (d / vol) if d is not None and vol else NaN
        for d, vol in zip(s.delivery or [None] * n, v, strict=True)
    ]
    ind["dlv_pct"] = dpct
    ind["dlv_pct20"] = _rolling(dpct, 20, lambda w: NaN if any(x != x for x in w) else sum(w) / 20)
    ind["atr_pct"] = [a / cc if a == a else NaN for a, cc in zip(ind["atr"], c, strict=True)]
    ind["atr_pct_rank"] = _rolling(
        ind["atr_pct"],
        250,
        lambda w: NaN if w[-1] != w[-1] else sum(x <= w[-1] for x in w if x == x) / len(w),
        include_today=True,
    )
    _ = o
    return s


def load_eod2(path: str | Path, symbol: str | None = None, start: date | None = None) -> Series:
    """eod2_data daily CSV: Date,Open,High,Low,Close,Volume,...,DLV_QTY (split/bonus adjusted)."""
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    s = Series(symbol or Path(path).stem.upper(), [], [], [], [], [], [], [])
    for r in rows:
        d = date.fromisoformat(r["Date"])
        if start and d < start:
            continue
        o, h, lo, c = (float(r[k]) for k in ("Open", "High", "Low", "Close"))
        if min(o, h, lo, c) <= 0:
            continue
        s.dates.append(d)
        s.open.append(o)
        s.high.append(max(o, h, c))
        s.low.append(min(o, lo, c))
        s.close.append(c)
        s.volume.append(float(r["Volume"] or 0))
        dq = r.get("DLV_QTY") or ""
        s.delivery.append(float(dq) if dq else None)
    return s


def split_on_jumps(s: Series, limit: float = 0.35) -> list[Series]:
    """Unadjusted corporate actions (demergers, old splits) show as one-day jumps > limit.

    Trading across such a jump would book a fake profit or loss, so the series is cut there and
    each piece is treated as its own instrument.
    """
    cuts = (
        [0]
        + [i for i in range(1, len(s)) if abs(s.close[i] / s.close[i - 1] - 1) > limit]
        + [len(s)]
    )
    parts = []
    for k, (a, b) in enumerate(zip(cuts, cuts[1:], strict=False)):
        name = s.symbol if len(cuts) == 2 else f"{s.symbol}#{k + 1}"
        parts.append(
            Series(
                name,
                s.dates[a:b],
                s.open[a:b],
                s.high[a:b],
                s.low[a:b],
                s.close[a:b],
                s.volume[a:b],
                s.delivery[a:b] if s.delivery else [],
            )
        )
    return parts


def build_series(path: str | Path, symbol: str | None = None, start: date | None = None):
    """Load, cut at corporate-action jumps, keep pieces with at least 300 bars, compute."""
    return [compute(p) for p in split_on_jumps(load_eod2(path, symbol, start)) if len(p) >= 300]
