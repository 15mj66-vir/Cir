"""Price algos for every market (28 Dec 2026, the owner: a second part of the algo department for shares, indices and commodities, in futures and in options). Twenty-six setups, each for a rise and a fall, on finished daily candles. The same functions serve the test (research/algo_2026-12-28/mk.py) and the live screen. No network, no orders.
Entry at the next opening after a signal; first stop 2 ATR away; then out by the setup's own way: trail (3 ATR behind the best close), or mean (back at the 10-day average, or 7 days)."""
import numpy as np
def ema(x, n):
    a = 2 / (n + 1); y = np.empty(len(x)); y[0] = x[0]
    for i in range(1, len(x)): y[i] = y[i - 1] + a * (x[i] - y[i - 1])
    return y
def wil(x, n):
    y = np.empty(len(x)); y[0] = x[0]
    for i in range(1, len(x)): y[i] = y[i - 1] + (x[i] - y[i - 1]) / n
    return y
def back(x, k=1): return np.r_[np.full(k, np.nan), x[:-k]]
def win(x, n, f):
    o = np.full(len(x), np.nan)
    if len(x) >= n: o[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=-1)
    return o
hi = lambda x, n: back(win(x, n, np.max)); lo = lambda x, n: back(win(x, n, np.min))          # of the n days before today
def atr(h, l, c, n=14): p = back(c); p[0] = c[0]; return wil(np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))), n)
def rsi(c, n): d = np.diff(c, prepend=c[0]); u, w = wil(np.maximum(d, 0), n), wil(np.maximum(-d, 0), n); return 100 * u / np.maximum(u + w, 1e-12)
def supertrend(h, l, c, n=10, k=3.):
    a = atr(h, l, c, n); m = (h + l) / 2; U, L = m + k * a, m - k * a; s = np.ones(len(c)); u, w = U[0], L[0]
    for i in range(1, len(c)): u = U[i] if U[i] < u or c[i - 1] > u else u; w = L[i] if L[i] > w or c[i - 1] < w else w; s[i] = 1 if c[i] > u else -1 if c[i] < w else s[i - 1]
    return s
def adx(h, l, c, n=14): u, w = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0]); a = np.maximum(atr(h, l, c, n), 1e-12); p, m = 100 * wil(np.where((u > w) & (u > 0), u, 0), n) / a, 100 * wil(np.where((w > u) & (w > 0), w, 0), n) / a; return wil(100 * abs(p - m) / np.maximum(p + m, 1e-12), n), p, m
def swings(h, l, k=3):
    """The last confirmed swing high and low, and the ones before them, known k days after they were made."""
    n = len(h); H1, H0, L1, L0 = (np.full(n, np.nan) for _ in range(4)); a = b = c = d = np.nan
    for i in range(2 * k, n):
        j = i - k
        if h[j] == h[j - k:j + k + 1].max(): b, a = a, h[j]
        if l[j] == l[j - k:j + k + 1].min(): d, c = c, l[j]
        H1[i], H0[i], L1[i], L0[i] = a, b, c, d
    return H1, H0, L1, L0
SET = {  # name, what it waits for, family, way out
    "ema": ("EMA 20/50 cross", "EMA 20, EMA 50 को पार करे, भाव 200 दिन के औसत की उसी तरफ़", "ट्रेंड", "trail"), "st": ("Supertrend", "Supertrend (10, 3) पलटे", "ट्रेंड", "trail"), "macd": ("MACD cross", "MACD अपनी signal line पार करे, ट्रेंड की तरफ़", "ट्रेंड", "trail"), "adx": ("ADX ट्रेंड", "ADX 25 के ऊपर जाए, DI की दिशा में", "ट्रेंड", "trail"), "wk": ("Weekly ट्रेंड", "50 और 100 दिन का औसत एक तरफ़, और 10 दिन का नया high या low", "ट्रेंड", "trail"),
    "d20": ("20 दिन का breakout", "20 दिन के दायरे के बाहर close", "Breakout", "trail"), "d55": ("55 दिन का breakout", "55 दिन के दायरे के बाहर close", "Breakout", "trail"), "y52": ("साल का नया high या low", "250 दिन के दायरे के बाहर close", "Breakout", "trail"), "comp": ("Compression breakout", "20 दिन का दायरा साल के सबसे छोटे 20% में, फिर उसके बाहर close", "Compression", "trail"), "vcp": ("VCP", "ट्रेंड में तीन बार सिकुड़ती चाल (40, 20, 10 दिन), फिर 10 दिन का breakout", "Compression", "trail"), "nr7": ("NR7 breakout", "7 दिन की सबसे छोटी candle, अगले दिन उसके बाहर close", "Compression", "trail"), "ib": ("Inside bar breakout", "Inside bar के बाहर close, ट्रेंड की तरफ़", "Compression", "trail"), "bbs": ("Bollinger squeeze", "Band की चौड़ाई साल के निचले 20% में, फिर band के बाहर close", "Compression", "trail"),
    "rt": ("Breakout के बाद retest", "10 दिन के अंदर टूटा 20 दिन वाला स्तर छूकर भाव वापस मुड़े", "Retest", "trail"), "pb": ("ट्रेंड में EMA 20 तक वापसी", "ट्रेंड में EMA 20 छूकर पिछले दिन के high या low के पार close", "Pullback", "trail"), "bos": ("Break of Structure", "ट्रेंड की तरफ़ पिछला swing टूटे", "Market Structure", "trail"), "cho": ("CHoCH", "ढाँचा पलटे: गिरते ढाँचे में swing high टूटे, या उल्टा", "Market Structure", "trail"), "zone": ("Demand या Supply zone", "पिछले swing के पास से भाव मुड़े, ट्रेंड की तरफ़", "Market Structure", "trail"), "mom": ("Momentum", "20 दिन की चाल आम से 2 गुना", "Momentum", "trail"), "thr": ("तेज़ candle (Displacement)", "एक दिन में 2 ATR की चाल, close छोर पर", "Momentum", "trail"), "vol": ("Volume breakout", "20 दिन का breakout, मात्रा औसत से 1.8 गुना", "Momentum", "trail"), "gap": ("Gap and Go", "आधे ATR से बड़ा gap, और दिन उसी तरफ़ बंद", "Gap", "trail"),
    "rsi2": ("RSI(2) वापसी", "200 दिन के ट्रेंड में RSI(2) 10 से नीचे या 90 से ऊपर", "Mean reversion", "mean"), "bbr": ("Bollinger वापसी", "Band के बाहर जाकर अंदर close, ट्रेंड न हो", "Mean reversion", "mean"), "gapf": ("Gap भरना", "आधे ATR से बड़ा gap जो दिन में भरने लगे", "Gap", "mean"), "eng": ("Engulfing reversal", "5 दिन की चाल के बाद उलटी engulfing candle", "Reversal", "mean")}
def signals(o, h, l, c, v=None):
    """{setup: array of 1, -1, 0} from finished candles; and ATR and the 10-day average for the exits."""
    n = len(c); e20, e50, m200, m50, m100 = ema(c, 20), ema(c, 50), win(c, 200, np.mean), win(c, 50, np.mean), win(c, 100, np.mean); a = atr(h, l, c); p, ph, pl_ = back(c), back(h), back(l); X = {}; S = lambda up, dn: np.where(up, 1, np.where(dn, -1, 0)).astype(int); up, dn = (e20 > e50) & (c > m200), (e20 < e50) & (c < m200); ea = back(e20 - e50)
    with np.errstate(invalid="ignore", divide="ignore"):
        X["ema"] = S((e20 > e50) & (ea <= 0) & (c > m200), (e20 < e50) & (ea >= 0) & (c < m200)); s = supertrend(h, l, c); X["st"] = S((s > 0) & (back(s) < 0), (s < 0) & (back(s) > 0)); m = ema(c, 12) - ema(c, 26); g = m - ema(m, 9); X["macd"] = S((g > 0) & (back(g) <= 0) & up, (g < 0) & (back(g) >= 0) & dn); A, P, M = adx(h, l, c); X["adx"] = S((A > 25) & (back(A) <= 25) & (P > M), (A > 25) & (back(A) <= 25) & (P < M))
        H = {k: hi(h, k) for k in (10, 20, 55, 250)}; L = {k: lo(l, k) for k in (10, 20, 55, 250)}; first = lambda x: x & ~np.nan_to_num(back(x.astype(float))).astype(bool); X["wk"] = S(first((m50 > m100) & (c > H[10])), first((m50 < m100) & (c < L[10])))
        for k, j in ((20, "d20"), (55, "d55"), (250, "y52")): X[j] = S(first(c > H[k]), first(c < L[k]))
        w = (H[20] - L[20]) / c; q = back(win(np.nan_to_num(w, nan=9), 250, lambda x, axis: np.quantile(x, .2, axis=axis))); X["comp"] = S((w < q) & (c > H[20]), (w < q) & (c < L[20])); r = lambda k: (win(h, k, np.max) - win(l, k, np.min)) / c; r10, r20, r40 = back(r(10)), back(r(20)), back(r(40)); sq = (r10 < .6 * r20) & (r20 < .75 * r40); X["vcp"] = S(sq & up & (c > H[10]), sq & dn & (c < L[10]))
        R = h - l; n7 = R <= win(R, 7, np.min) + 1e-12; b7 = np.nan_to_num(back(n7.astype(float))) > 0; X["nr7"] = S(b7 & (c > ph) & (e20 > e50), b7 & (c < pl_) & (e20 < e50)); ib = np.nan_to_num(back(((h < ph) & (l > pl_)).astype(float))) > 0; X["ib"] = S(ib & (c > ph) & up, ib & (c < pl_) & dn); m20, sd = win(c, 20, np.mean), win(c, 20, np.std); bw = sd / m20; bq = back(win(np.nan_to_num(bw, nan=9), 250, lambda x, axis: np.quantile(x, .2, axis=axis))); X["bbs"] = S((back(bw) < bq) & (c > m20 + 2 * sd), (back(bw) < bq) & (c < m20 - 2 * sd))
        rt = np.zeros(n, int); lv, sd_, t = np.nan, 0, -99
        for i in range(21, n):
            if X["d20"][i]: lv, sd_, t = (H[20][i] if X["d20"][i] > 0 else L[20][i]), X["d20"][i], i; continue
            if sd_ and i - t <= 10:
                if sd_ > 0 and l[i] <= lv + .25 * a[i] and c[i] > lv and c[i] > o[i] or sd_ < 0 and h[i] >= lv - .25 * a[i] and c[i] < lv and c[i] < o[i]: rt[i] = sd_; sd_ = 0
                elif (c[i] - lv) * sd_ < -a[i]: sd_ = 0
        X["rt"] = rt; X["pb"] = S(up & (l <= e20) & (c > ph), dn & (h >= e20) & (c < pl_)); H1, H0, L1, L0 = swings(h, l); X["bos"] = S(first(c > H1) & (L1 > L0), first(c < L1) & (H1 < H0)); X["cho"] = S(first(c > H1) & (H1 < H0) & (L1 < L0), first(c < L1) & (H1 > H0) & (L1 > L0)); X["zone"] = S(up & (l <= L1 + .5 * a) & (c > o) & (c > L1), dn & (h >= H1 - .5 * a) & (c < o) & (c < H1))
        rv = win(np.r_[0., np.diff(np.log(c))], 60, np.std); z = (c / back(c, 20) - 1) / (rv * 20 ** .5); X["mom"] = S(first(z > 2), first(z < -2)); d = c - p; X["thr"] = S((d > 2 * back(a)) & (c > h - .25 * R), (d < -2 * back(a)) & (c < l + .25 * R)); V = np.asarray(v, float) if v is not None and np.nansum(v) > 0 else np.zeros(n); vr = V / np.maximum(back(win(V, 20, np.mean)), 1); X["vol"] = np.where(vr > 1.8, X["d20"], 0); gp = o - p; X["gap"] = S((gp > .5 * back(a)) & (c > o), (gp < -.5 * back(a)) & (c < o))
        r2 = rsi(c, 2); X["rsi2"] = S((c > m200) & (r2 < 10), (c < m200) & (r2 > 90)); flat = abs(e20 - e50) < a; X["bbr"] = S(flat & (p < back(m20 - 2 * sd)) & (c > m20 - 2 * sd), flat & (p > back(m20 + 2 * sd)) & (c < m20 + 2 * sd)); X["gapf"] = S((gp < -.5 * back(a)) & (c > o), (gp > .5 * back(a)) & (c < o)); m5 = p - back(c, 6); X["eng"] = S((m5 < -back(a)) & (c > back(o)) & (o < p) & (c > o), (m5 > back(a)) & (c < back(o)) & (o > p) & (c < o))
    for k in X: X[k][:210] = 0
    return X, a, win(c, 10, np.mean)
def step(p, i, o, h, l, c, a, m10):
    """One more day of an open trade p (side, stop, best, way, n). The price it left at, and why, or None."""
    s = p["side"]; p["n"] += 1
    if (o[i] - p["stop"]) * s <= 0: return o[i], "stop, gap के साथ"
    if ((l[i] if s > 0 else h[i]) - p["stop"]) * s <= 0: return p["stop"], "stop"
    if p["way"] == "mean":
        if (c[i] - m10[i]) * s > 0: return c[i], "औसत पर लौटा"
        if p["n"] >= 7: return c[i], "7 दिन पूरे"
        return None
    p["best"] = max(p["best"] * s, c[i] * s) * s; t = p["best"] - 3 * a[i] * s; p["stop"] = max(p["stop"] * s, t * s) * s; return (c[i], "60 दिन पूरे") if p["n"] >= 60 else None
def run(o, h, l, c, v, cost, dirs=(1, -1)):
    """Every setup over the whole history: {(setup, side): [(day in, day out, R)]}."""
    X, a, m10 = signals(o, h, l, c, v); T = {}
    for k in SET:
        for s in dirs:
            p = None; O = []
            for i in range(211, len(c)):
                if p:
                    x = step(p, i, o, h, l, c, a, m10)
                    if x: O.append((p["i"], i, ((x[0] - p["e"]) * s - cost * p["e"]) / p["r"])); p = None
                elif X[k][i - 1] == s and a[i - 1] > 0:
                    r = 2 * a[i - 1]; p = dict(side=s, e=o[i], r=r, stop=o[i] - s * r, best=o[i], way=SET[k][3], n=-1, i=i); x = step(p, i, o, h, l, c, a, m10) if (c[i] - p["stop"]) * s <= 0 or (l[i] if s > 0 else h[i]) * s <= p["stop"] * s else None; p["n"] = 0
                    if x: O.append((i, i, ((x[0] - p["e"]) * s - cost * p["e"]) / r)); p = None
            T[k, s] = O
    return T
