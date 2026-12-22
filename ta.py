"""Complete technical analysis of one price series: about thirty classic tools, levels, and what each tool was really worth.
Each tool returns +1 (up), -1 (down) or 0 for every bar, so the same code that runs live was also tested (ta_test.json)."""
import json, math, os
import numpy as np
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ta_test.json"); TEST = json.load(open(P)) if os.path.exists(P) else {}
def ema(x, n):
    a = 2 / (n + 1); r = np.empty(len(x)); p = x[0]
    for i, v in enumerate(x): p = a * v + (1 - a) * p; r[i] = p
    return r
def rma(x, n):
    r = np.empty(len(x)); p = x[0]
    for i, v in enumerate(x): p += (v - p) / n; r[i] = p
    return r
def roll(x, n, f):
    r = np.full(len(x), np.nan)
    if len(x) >= n: r[n-1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return r
sma = lambda x, n: roll(x, n, np.mean); hi = lambda x, n: roll(x, n, np.max); lo = lambda x, n: roll(x, n, np.min)
def lag(x, n): return np.r_[np.full(n, np.nan), x[:-n]] if len(x) > n else np.full(len(x), np.nan)
def sg(a, b=0): return np.where(a > b, 1, np.where(a < b, -1, 0))
def band(x, up, dn): return np.where(x > up, 1, np.where(x < dn, -1, 0))

def supertrend(h, l, c, a, m=3.):
    n = len(c); mid = (h + l) / 2; u, d = mid + m * a, mid - m * a; t = np.ones(n, int)
    for i in range(1, n):
        if c[i-1] <= u[i-1]: u[i] = min(u[i], u[i-1])
        if c[i-1] >= d[i-1]: d[i] = max(d[i], d[i-1])
        t[i] = 1 if c[i] > u[i-1] else -1 if c[i] < d[i-1] else t[i-1]
    return t, np.where(t > 0, d, u)
def psar(h, l):
    n = len(h); t = np.ones(n, int); s = np.empty(n); s[0] = l[0]; ep, af = h[0], .02
    for i in range(1, n):
        x = s[i-1] + af * (ep - s[i-1]); k = t[i-1]
        x = min(x, l[i-1], l[max(0, i-2)]) if k > 0 else max(x, h[i-1], h[max(0, i-2)])
        if k > 0 and l[i] < x: k, x, ep, af = -1, ep, l[i], .02
        elif k < 0 and h[i] > x: k, x, ep, af = 1, ep, h[i], .02
        elif k > 0 and h[i] > ep: ep = h[i]; af = min(.2, af + .02)
        elif k < 0 and l[i] < ep: ep = l[i]; af = min(.2, af + .02)
        t[i], s[i] = k, x
    return t, s

def tools(o, h, l, c, v):
    """{key: (group, name, signal array, value array or None)}"""
    with np.errstate(all="ignore"):
        pc = np.r_[c[0], c[:-1]]; tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))); a = rma(tr, 14); T = {}; tp = (h + l + c) / 3; d = c - pc; vol = v.sum() > 0
        g1, g2, g3, g4 = "Trend", "Momentum", "Volatility", "Volume"
        for n in (20, 50, 200): m = sma(c, n); T[f"sma{n}"] = (g1, f"{n} का औसत (SMA)", sg(c, m), m)
        T["cross"] = (g1, "Golden / Death Cross (50-200)", sg(sma(c, 50), sma(c, 200)), None); e9, e21 = ema(c, 9), ema(c, 21); T["ema921"] = (g1, "EMA 9-21", sg(e9, e21), e21)
        e50 = ema(c, 50); T["stack"] = (g1, "EMA 9-21-50 का क्रम (Luk)", np.where((e9 > e21) & (e21 > e50), 1, np.where((e9 < e21) & (e21 < e50), -1, 0)), None)
        mac = ema(c, 12) - ema(c, 26); T["macd"] = (g2, "MACD", sg(mac, ema(mac, 9)), mac)
        up, dn = np.r_[0, np.diff(h)], np.r_[0, -np.diff(l)]; pdm, ndm = np.where((up > dn) & (up > 0), up, 0), np.where((dn > up) & (dn > 0), dn, 0); pdi, ndi = 100 * rma(pdm, 14) / a, 100 * rma(ndm, 14) / a; adx = rma(np.nan_to_num(100 * abs(pdi - ndi) / (pdi + ndi)), 14); T["adx"] = (g1, "ADX और DI", np.where(adx > 20, sg(pdi, ndi), 0), adx)
        s, sv = supertrend(h, l, c, rma(tr, 10)); T["super"] = (g1, "Supertrend (10,3)", s, sv); s, sv = psar(h, l); T["psar"] = (g1, "Parabolic SAR", s, sv)
        ten, kij = (hi(h, 9) + lo(l, 9)) / 2, (hi(h, 26) + lo(l, 26)) / 2; A, B = lag((ten + kij) / 2, 26), lag((hi(h, 52) + lo(l, 52)) / 2, 26); T["ichi"] = (g1, "Ichimoku Cloud", band(c, np.fmax(A, B), np.fmin(A, B)), None)
        ar = lambda x, f: roll(x, 26, lambda w, axis: 100 * f(w, axis=1) / 25); T["aroon"] = (g1, "Aroon (25)", sg(ar(h, np.argmax), ar(l, np.argmin)), None); T["donch"] = (g1, "Donchian (20 का breakout)", np.where(c > lag(hi(h, 20), 1), 1, np.where(c < lag(lo(l, 20), 1), -1, 0)), None)
        hc = (o + h + l + c) / 4; ho = np.empty(len(c)); ho[0] = o[0]
        for i in range(1, len(c)): ho[i] = (ho[i-1] + hc[i-1]) / 2
        T["heikin"] = (g1, "Heikin Ashi", sg(hc, ho), None)
        rsi = 100 * rma(np.maximum(d, 0), 14) / (rma(np.maximum(d, 0), 14) + rma(np.maximum(-d, 0), 14)); T["rsi"] = (g2, "RSI (14)", band(rsi, 55, 45), rsi); T["rsi_ex"] = (g2, "RSI: बहुत बिका / बहुत खरीदा", np.where(rsi < 30, 1, np.where(rsi > 70, -1, 0)), rsi)
        H14, L14 = hi(h, 14), lo(l, 14); k = 100 * (c - L14) / (H14 - L14); k3 = sma(np.nan_to_num(k, nan=50), 3); T["stoch"] = (g2, "Stochastic (14,3)", sg(k3, sma(k3, 3)), k3); T["will"] = (g2, "Williams %R", band(k - 100, -20, -80), k - 100)
        ma = sma(tp, 20); md = roll(tp, 20, lambda w, axis: np.mean(abs(w - w.mean(1, keepdims=True)), axis=1)); cci = (tp - ma) / (.015 * md); T["cci"] = (g2, "CCI (20)", band(cci, 100, -100), cci); roc = 100 * (c / lag(c, 12) - 1); T["roc"] = (g2, "ROC (12)", sg(roc), roc)
        e3 = ema(ema(ema(c, 15), 15), 15); T["trix"] = (g2, "TRIX (15)", sg(e3, lag(e3, 1)), None); T["mom12"] = (g2, "12 महीने का Momentum", sg(lag(c, 21), lag(c, 250)), 100 * (lag(c, 21) / lag(c, 250) - 1))
        m20 = sma(c, 20); sd = roll(c, 20, np.std); T["boll"] = (g3, "Bollinger Band", band(c, m20 + 2 * sd, m20 - 2 * sd), 100 * 4 * sd / m20); e20 = ema(c, 20); T["kelt"] = (g3, "Keltner Channel", band(c, e20 + 2 * a, e20 - 2 * a), None)
        T["atr"] = (g3, "ATR (14)", np.zeros(len(c), int), a); sq = (2 * sd < 1.5 * a); T["squeeze"] = (g3, "TTM Squeeze", np.where(lag(sq.astype(float), 1) == 1, np.where(sq, 0, sg(c, m20)), 0), None); T["w52"] = (g1, "52 हफ़्ते की ऊँचाई/निचाई के पास", np.where(c >= .97 * hi(h, 250), 1, np.where(c <= 1.03 * lo(l, 250), -1, 0)), None)
        if vol:
            ob = np.cumsum(np.sign(d) * v); T["obv"] = (g4, "OBV", sg(ob, ema(ob, 20)), None); mf = np.nan_to_num(((c - l) - (h - c)) / (h - l)) * v; cm = roll(mf, 20, np.sum) / roll(v, 20, np.sum); T["cmf"] = (g4, "Chaikin Money Flow", band(cm, .05, -.05), cm)
            q = np.r_[0, np.diff(tp)]; pf, nf = roll(np.where(q > 0, tp * v, 0), 14, np.sum), roll(np.where(q < 0, tp * v, 0), 14, np.sum); mfi = 100 * pf / (pf + nf); T["mfi"] = (g4, "Money Flow Index", band(mfi, 55, 45), mfi); vw = roll(tp * v, 20, np.sum) / roll(v, 20, np.sum); T["vwap"] = (g4, "VWAP (20)", sg(c, vw), vw); cp, cq = np.r_[0, np.cumsum(tp * v)], np.r_[0, np.cumsum(v)]
            for nm, src, f, w in (("avh", h, np.argmax, 250), ("avl", -l, np.argmax, 60)):   # Anchored VWAP: from the bar of the highest high / lowest low
                k = roll(src, w, f); i = np.arange(len(c)); a0 = np.where(np.isfinite(k), i - w + 1 + np.nan_to_num(k), 0).astype(int); av = np.where(np.isfinite(k), (cp[i+1] - cp[a0]) / (cq[i+1] - cq[a0]), np.nan); T[nm] = (g4, "Anchored VWAP, " + ("250 candle के high से" if nm == "avh" else "60 candle के low से"), sg(c, av), av)
            rv = v / sma(v, 50); T["vol"] = (g4, "Volume (50 के औसत से)", np.where(rv > 1.5, sg(c, o), 0), rv)
    return T
GROUPS = ("Trend", "Momentum", "Volatility", "Volume")
def levels(o, h, l, c, intra=False):
    H, L, C = h[-1], l[-1], c[-1]; p = (H + L + C) / 3; w = min(120, len(c)); a, b = h[-w:].max(), l[-w:].min(); up = int(np.argmax(h[-w:])) > int(np.argmin(l[-w:])); f = lambda k: a - k * (a - b) if up else b + k * (a - b)
    R, S = [], []
    for j in range(len(c) - 4, max(3, len(c) - 250), -1):
        if h[j] == h[j-3:j+4].max() and h[j] > C and all(abs(h[j] / x - 1) > .01 for x in R): R.append(h[j])
        if l[j] == l[j-3:j+4].min() and l[j] < C and all(abs(l[j] / x - 1) > .01 for x in S): S.append(l[j])
    r = lambda x: round(float(x), 2)
    return dict(pivot=None if intra else [r(p + 2 * (H - L)), r(p + H - L), r(2 * p - L), r(p), r(2 * p - H), r(p - H + L), r(p - 2 * (H - L))], fib=[(k, r(f(k))) for k in (.236, .382, .5, .618, .786)], fib_up=up, res=[r(x) for x in sorted(R)[:3]], sup=[r(x) for x in sorted(S, reverse=True)[:3]], hi52=r(h[-250:].max()), lo52=r(l[-250:].min()))
def read(o, h, l, c, v, intra=False):
    """The whole picture at the last bar."""
    o, h, l, c, v = (np.asarray(x, float) for x in (o, h, l, c, v)); T = tools(o, h, l, c, v); out = []; 
    for k, (g, n, s, x) in T.items():
        val = None if x is None or not np.isfinite(x[-1]) else round(float(x[-1]), 2); out.append(dict(key=k, group=g, name=n, s=int(s[-1]) if np.isfinite(s[-1]) else 0, val=val, test=TEST.get("tools", {}).get(k)))
    A = [x for x in out if x["key"] not in ("atr", "rsi_ex", "cross")]; up, dn = sum(x["s"] > 0 for x in A), sum(x["s"] < 0 for x in A); n = up + dn; sc = (up - dn) / max(len(A), 1); word = "मज़बूत ऊपर" if sc > .5 else "ऊपर" if sc > .15 else "मज़बूत नीचे" if sc < -.5 else "नीचे" if sc < -.15 else "बीच में, दिशा साफ़ नहीं"
    b = None
    for lo_, hi_, p, m in TEST.get("score", []):
        if lo_ <= sc < hi_: b = dict(up=p, n=m)
    return dict(tools=out, up=up, down=dn, flat=len(A) - n, score=round(sc, 2), word=word, odds=b, base=TEST.get("base"), levels=levels(o, h, l, c, intra), px=round(float(c[-1]), 2), n=len(c))
