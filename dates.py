"""One rule for every comparison of two price series (26 Dec 2026, from the owner's screenshot of ChatGPT's calendar validator, SS-30670).
A move of one day must never be set against a move of two days. So returns are taken only between days on which every series has its own real price: nobody's old price is carried forward, and no two series are matched by position.
ChatGPT's validator refuses the whole table when two exchanges have different holidays; here the days they share are used, and both moves cover the same stretch of time.
Pure functions, the same file in the Intelligent AI Trading and Money Making branches."""
import datetime as dt
import numpy as np
NEED, OLD = 60, 6
def num(d): return d if isinstance(d, (int, np.integer)) else d.toordinal() if hasattr(d, "toordinal") else dt.date.fromisoformat(str(d)[:10]).toordinal()
def series(days, prices):
    """{day number: price}, wrong prices left out. A day given twice is an error, not a choice."""
    o = {}
    for d, p in zip(days, prices, strict=True):
        if p is None or not np.isfinite(p) or p <= 0: continue
        k = num(d)
        if k in o: raise ValueError(f"एक ही दिन का भाव दो बार: {dt.date.fromordinal(k)}")
        o[k] = float(p)
    return o
def common(P, need=NEED, last=None, old=OLD, keep=None):
    """P: {name: {day number: price}}. Returns (days, {name: prices on those days}, {name: reason it was left out}).
    A series that ends more than `old` days before `last` (default: the newest of all) is left out, and so is one that has fewer than need + 1 days. keep: only the newest keep + 1 shared days."""
    out = {}; P = dict(P)
    for n in [n for n, p in P.items() if not p]: out[n] = "भाव नहीं मिला"; P.pop(n)
    if not P: return [], {}, out
    end = max(max(p) for p in P.values()) if last is None else num(last)
    for n in [n for n, p in P.items() if end - max(p) > old]: out[n] = "भाव पुराना है"; P.pop(n)
    for n in [n for n, p in P.items() if len(p) < need + 1]: out[n] = "इतिहास छोटा है"; P.pop(n)
    if not P: return [], {}, out
    d = sorted(set.intersection(*(set(p) for p in P.values())))
    if len(d) < need + 1: return [], {}, {**out, **{n: "साझा दिन काफ़ी नहीं" for n in P}}
    if keep: d = d[-keep - 1:]
    return d, {n: np.array([p[k] for k in d]) for n, p in P.items()}, out
def returns(P, need=NEED, last=None, old=OLD, keep=None, log=True):
    """Moves between neighbouring shared days: (days the moves end on, {name: moves}, {name: reason left out})."""
    d, V, out = common(P, need, last, old, keep); f = (lambda v: np.diff(np.log(v))) if log else (lambda v: v[1:] / v[:-1] - 1); return d[1:], {n: f(v) for n, v in V.items()}, out
def gaps(p, calendar):
    """Days of its own exchange that a series lacks, between its first and last price. calendar: that exchange's own open days."""
    if not p: return []
    a, b = min(p), max(p); return [k for k in map(num, calendar) if a <= k <= b and k not in p]
def rows(C, need=NEED, keep=None):
    """The same rule for a table names x days: only the days on which every row has a price. Returns moves (names x days) or None."""
    C = np.atleast_2d(np.asarray(C, float)); k = np.where((np.isfinite(C) & (C > 0)).all(0))[0]
    if len(k) < need + 1: return None
    if keep: k = k[-keep - 1:]
    return np.diff(np.log(C[:, k]), axis=1)
