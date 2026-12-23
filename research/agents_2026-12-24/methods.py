"""Methods of outside agents, rewritten here from their published rules after reading their source. None of their code is copied, installed or run, and nothing here can reach a key, a broker or a paid AI service.
TradingAgents (Apache-2.0): bull and bear case weighed before a trade. Vibe-Trading (MIT): Ichimoku, smart-money structure, three-way vote, multi-factor ranking, low-volatility regime, test-then-pick. Qlib (MIT): Alpha158-style factors with a rolling ranker.
Every signal at bar t uses bars up to t; the entry is the next open. The test and the app call the same functions."""
import numpy as np, quant as Q
def rmax(x, n): y = np.full(len(x), np.nan); y[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).max(1) if len(x) >= n else y[n - 1:]; return y
def rmin(x, n): return -rmax(-x, n)
def fresh(x): x = np.asarray(x, bool); y = x.copy(); y[1:] &= ~x[:-1]; y[:252] = False; return y
def ichimoku(f):
    h, l, c = f["h"], f["l"], f["c"]; mid = lambda n: (rmax(h, n) + rmin(l, n)) / 2; t, k = mid(9), mid(26); a, b = Q.shift((t + k) / 2, 26), Q.shift(mid(52), 26)
    with np.errstate(invalid="ignore"): x = (t > k) & (Q.shift(t) <= Q.shift(k)) & (c > np.fmax(a, b)) & (a > b)
    x[:252] = False; return x
def structure(f, n=10):
    """The last confirmed swing high is broken on a close while an unfilled upward gap of the last ten bars supports it. A swing counts only after ten later bars, so nothing is seen early."""
    h, l, c = f["h"], f["l"], f["c"]; m = len(c); x = np.zeros(m, bool); top = np.nan; hi = rmax(h, 2 * n + 1); gap = -1; base = 0.
    for t in range(2, m):
        j = t - n
        if t >= 2 * n and h[j] == hi[t]: top = h[j]
        if l[t] > h[t - 2]: gap, base = t, h[t - 2]
        elif gap >= 0 and l[t] <= base: gap = -1
        if c[t] > top: x[t] = gap >= 0 and t - gap <= n; top = np.nan
    x[:252] = False; return x
def vote(f):
    h, l, c, v = f["h"], f["l"], f["c"], f["v"]; u, d = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0]); p, q = Q.wilder(np.where((u > d) & (u > 0), u, 0.), 14), Q.wilder(np.where((d > u) & (d > 0), d, 0.), 14); adx = Q.wilder(100 * np.abs(p - q) / np.maximum(p + q, 1e-9), 14); obv = np.cumsum(v * np.sign(np.diff(c, prepend=c[0])))
    with np.errstate(invalid="ignore"): return fresh((Q.ema(c, 12) > Q.ema(c, 26)) & (adx > 25) & (p > q) & (f["rsi"] < 70) & (obv > Q.sma(obv, 20)))
def calm(f):
    r = np.diff(np.log(f["c"]), prepend=np.log(f["c"][0])); s = np.nan_to_num(Q.roll_std(r, 20), nan=9.); y = np.ones(len(s))
    if len(s) >= 140: y[119:] = (np.lib.stride_tricks.sliding_window_view(s, 120) <= s[119:, None]).mean(1); y[:140] = 1
    return fresh(y < .2)
def debate(f, rs):
    """Bull and bear state their case from the same facts; the trade needs a clear win and at most one open objection. Returns the margin where the case is newly won, else 0."""
    o, c, v = f["o"], f["c"], f["v"]; up = Q.sma(np.where(c > o, v, 0.), 20); dn = Q.sma(np.where(c > o, 0., v), 20)
    with np.errstate(invalid="ignore"):
        bull = (f["e20"] > f["e50"]) * 1 + (f["e50"] > f["e200"]) + (rs >= .7) + ((f["vr"] >= 1.5) & (f["cpos"] > .6)) + (c > .9 * f["hh250"]) + (f["mom"] > .1) + (up > 1.2 * dn)
        bear = (f["rsi"] > 75) * 1 + (c > 1.2 * f["e50"]) + (c < f["e200"]) + (dn > up) + (f["atr"] / c > .05) + (c < f["ll20"])
    return np.where(fresh((bull - bear >= 5) & (bear <= 1)), bull - bear, 0), bull, bear
# ---------- whole market at once: arrays (shares, days) ----------
def _c(x): return np.cumsum(np.insert(np.nan_to_num(x), 0, 0., axis=1), 1)
def msum(x, n): k = _c(x); y = np.full(x.shape, np.nan); y[:, n - 1:] = k[:, n:] - k[:, :-n]; return y
def mstd(x, n): m = msum(x, n) / n; return np.sqrt(np.maximum(msum(x * x, n) / n - m * m, 0))
def mlag(x, n): y = np.full(x.shape, np.nan); y[:, n:] = x[:, :-n]; return y
def mmax(x, n):
    y = np.full(x.shape, np.nan); y[:, n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n, axis=1).max(2); return y
def ranks(x, U):
    """Rank of each share among that day's tradable shares, from -1 to 1; missing is 0."""
    y = np.zeros(x.shape, np.float32)
    for t in range(x.shape[1]):
        u = np.where(U[:, t] & np.isfinite(x[:, t]))[0]
        if len(u) > 20: y[u, t] = 2 * np.argsort(np.argsort(x[u, t])) / (len(u) - 1) - 1
    return y
def factors(X, C, U):
    o, h, l = (np.where(np.isfinite(x), x, C).astype(float) for x in X[:3]); v = np.nan_to_num(X[4]).astype(float); lv = np.log(v + 1); d = C - mlag(C, 1); F = [ranks(x, U) for x in ((C - o) / o, (h - l) / o, (2 * C - h - l) / o)]
    for n in (5, 20, 60):
        k = np.arange(C.shape[1], dtype=float)[None]; kb = k - (n - 1) / 2; s = (msum(C * k, n) - kb * msum(C, n)) / (n * (n * n - 1) / 12); sd, sv = mstd(C, n), mstd(lv, n); H, L = mmax(h, n), -mmax(-l, n)
        with np.errstate(all="ignore"): F += [ranks(x, U) for x in (mlag(C, n) / C, msum(C, n) / n / C, sd / C, s / C, (s * s) * (n * n - 1) / 12 / np.maximum(sd * sd, 1e-12), H / C, L / C, (C - L) / (H - L), msum((d > 0) * 1. - (d < 0) * 1., n) / n, msum(np.nan_to_num(d), n) / np.maximum(msum(np.abs(np.nan_to_num(d)), n), 1e-9), (msum(C * lv, n) / n - msum(C, n) * msum(lv, n) / n / n) / np.maximum(sd * sv, 1e-9), msum(v, n) / n / (v + 1), mstd(v, n) / (v + 1))]
    return F
def ranker(X, C, U, days, train=252, ahead=20, lam=300.):
    """Learns each time only from days whose result was already known. Returns {day: scores}."""
    keep = np.where(U.any(1))[0]; full = len(C); X, C, U = [x[keep] for x in X], C[keep], U[keep]; F = factors(X, C, U); o = np.where(np.isfinite(X[0]), X[0], C).astype(float); y = np.full(C.shape, np.nan); y[:, :-ahead - 1] = o[:, ahead + 1:] / o[:, 1:-ahead] - 1; y = ranks(y, U & np.isfinite(y)); n = C.shape[1]; A = {}; B = {}
    for t in range(60, n - ahead - 1): u = U[:, t]; x = np.array([a[u, t] for a in F], float); A[t], B[t] = x @ x.T, x @ y[u, t]
    out = {}; w = None; last = -99
    for t in days:
        if w is None or t - last >= 20:
            K = [k for k in range(max(60, t - ahead - 1 - train), t - ahead) if k in A]
            if len(K) < 120: continue
            w = np.linalg.solve(sum(A[k] for k in K) + lam * np.eye(len(F)), sum(B[k] for k in K)); last = t
        s = np.array([a[:, t] for a in F], float).T @ w; s[~U[:, t]] = -9; z = np.full(full, -9.); z[keep] = s; out[t] = z
    return out
def multifactor(X, C, U, days):
    r = C / mlag(C, 1) - 1; v = np.nan_to_num(X[4]).astype(float); out = {}
    with np.errstate(all="ignore"): G = [(C / mlag(C, 20) - 1, 1), (C / mlag(C, 5) - 1, -1), (mstd(np.nan_to_num(r), 20), -1), (v / (msum(v, 20) / 20), 1)]
    for t in days:
        u = np.where(U[:, t])[0]; s = np.full(len(C), -9.)
        if len(u) < 30: continue
        z = 0
        for g, k in G: a = np.clip(np.nan_to_num(g[u, t]), *np.nanquantile(g[u, t], [.01, .99])); z = z + k * (a - a.mean()) / (a.std() or 1)
        s[u] = z; out[t] = s
    return out
