"""Portfolio risk mathematics shared by the owner's apps: where the risk comes from, added-up Greeks, the hedge, and the bad-day loss the Portfolio Guardian watches.
Pure functions on numpy arrays: no network, no orders."""
import math
import numpy as np
def fill(r, m, seed):
    """A name without price history is treated as riskier than the market, never as safe."""
    if r is not None and len(r) >= len(m) and np.isfinite(r[-len(m):]).all(): return np.asarray(r[-len(m):], float), False
    return 1.3 * m + np.random.default_rng(seed).normal(0, .02, len(m)), True
def book(items, m, cap, look=250):
    """items: dict(n name, r daily returns or None, d delta in rupees, g gamma in rupees for a 100% move squared, th, ve, lo largest possible loss or None). m: the index's daily returns. cap: money.
    Every past day's move is applied to today's positions; delta and gamma decide the result, and a hedged option can lose no more than its known limit."""
    m = np.asarray(m, float)[-look:]
    if len(m) < 60: raise ValueError("इतिहास 60 दिन से कम है")
    if not items: return None
    R, miss = [], []
    for i, p in enumerate(items):
        r, bad = fill(p.get("r"), m, i)
        if bad: miss.append(p["n"])
        R.append(r)
    R = np.array(R); d = np.array([p["d"] for p in items], float); g = np.array([p.get("g") or 0 for p in items], float); Y = d[:, None] * R + .5 * g[:, None] * R ** 2
    for i, p in enumerate(items):
        if p.get("lo") is not None: Y[i] = np.maximum(Y[i], -abs(p["lo"]))
    y = Y.sum(0); s2 = y.var(); sh = np.array([np.cov(a, y, bias=True)[0, 1] for a in Y]) / s2 if s2 > 0 else np.zeros(len(Y)); D = d[:, None] * R; b = float(np.cov(D.sum(0), m)[0, 1] / m.var(ddof=1)); n = len(items); c = None
    if n > 1:
        with np.errstate(all="ignore"): C = np.nan_to_num(np.corrcoef(R)); c = float(C[np.triu_indices(n, 1)].mean())
    q = float(-np.quantile(y, .05)); o = np.argsort(-sh); grp = {}
    for i in o: grp[items[i]["n"]] = grp.get(items[i]["n"], 0) + float(sh[i])
    own = float(np.sqrt(Y.var(1)).sum()); return dict(n=n, loss=max(q, 0.), worst=float(-y.min()), pct=100 * max(q, 0.) / cap, beta=b, corr=c, share=sorted(grp.items(), key=lambda z: -z[1]), split=100 * (1 - math.sqrt(s2) / own) if own > 0 else 0., delta=float(d.sum()), gamma=float(g.sum()) * .5 * 1e-4, theta=float(sum(p.get("th") or 0 for p in items)), vega=float(sum(p.get("ve") or 0 for p in items)), miss=miss, y=y, D=D.sum(0), m=m)
def hedge(B, unit):
    """Whole lots of the index that take away most of the market part. unit: rupees of index moved by one lot of the hedge. Half a lot or less is left alone: the hedge would be bigger than the thing it protects.
    How much it calms the book is measured on the later half of the days with the size worked out from the earlier half."""
    n = round(B["beta"] / unit); h = len(B["m"]) // 2; m, y = B["m"], B["D"]; b = np.cov(y[:h], m[:h])[0, 1] / m[:h].var(ddof=1); v = y[h:].var(); cut = lambda k: float(100 * (1 - (y[h:] - k * m[h:]).std() / math.sqrt(v))) if v > 0 else 0.
    return dict(lots=int(n), side=-1 if n > 0 else 1, left=B["beta"] - n * unit, ideal=cut(b), real=cut(n * unit) if n else 0.)
LIMIT = .015
def why(B, B0, limit=LIMIT):
    """The Portfolio Guardian's answer for the book after a new trade (B) against the book before it (B0). None: no objection. A trade that makes the bad day smaller is never refused."""
    if not B or B["pct"] <= 100 * limit or B0 and B["loss"] <= B0["loss"]: return None
    return f"पूरे portfolio का बुरे दिन का नुकसान ₹{B['loss']:,.0f} ({B['pct']:.1f}%) हो जाएगा, सीमा {100 * limit:g}%"
