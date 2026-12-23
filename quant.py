"""Indicators, strategy signals and the exit rule. The backtest and the running app both call this file, so what was tested is what trades."""
import numpy as np
try:
    from numba import njit
except Exception:                       # the server runs without numba: same code, plain Python
    def njit(*a, **k):
        if a and callable(a[0]): return a[0]
        return lambda f: f

@njit(cache=True)
def ema(x, n):
    a = 2.0 / (n + 1); out = np.empty(len(x)); s = x[0]
    for i in range(len(x)): s = x[i] * a + s * (1 - a); out[i] = s
    return out
@njit(cache=True)
def wilder(x, n):
    out = np.empty(len(x)); s = x[0]
    for i in range(len(x)): s += (x[i] - s) / min(i + 1, n); out[i] = s
    return out
def sma(x, n):
    c = np.cumsum(np.insert(np.asarray(x, float), 0, 0.0)); out = np.full(len(x), np.nan)
    if len(x) >= n: out[n - 1:] = (c[n:] - c[:-n]) / n
    return out
def prior_max(x, n):                     # highest of the n bars BEFORE each bar
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    if len(x) > n: out[n:] = np.lib.stride_tricks.sliding_window_view(x, n)[:-1].max(1)
    return out
def prior_min(x, n): return -prior_max(-x, n)
def true_range(h, l, c):
    p = np.concatenate((c[:1], c[:-1])); return np.maximum(h - l, np.maximum(abs(h - p), abs(l - p)))
def rsi(c, n):
    d = np.diff(c, prepend=c[0]); u = wilder(np.maximum(d, 0), n); v = wilder(np.maximum(-d, 0), n)
    return 100 - 100 / (1 + u / np.maximum(v, 1e-9))
@njit(cache=True)
def supertrend(h, l, c, a, k):
    n = len(c); up = np.empty(n); d = np.ones(n); fu = h[0] + k * a[0]; fl = l[0] - k * a[0]
    for i in range(n):
        m = (h[i] + l[i]) / 2; bu = m + k * a[i]; bl = m - k * a[i]
        if i:
            fu = bu if (bu < fu or c[i - 1] > fu) else fu
            fl = bl if (bl > fl or c[i - 1] < fl) else fl
            d[i] = 1 if c[i] > fu else (-1 if c[i] < fl else d[i - 1])
        up[i] = fl if d[i] > 0 else fu
    return d, up
@njit(cache=True)
def vcp(h, l, c, v, a, v50):
    """Volatility contraction: three 15-bar blocks whose ranges shrink, lows rise, volume dries up; returns the pivot (0 = no pattern)."""
    n = len(c); out = np.zeros(n)
    for i in range(60, n):
        r = np.zeros(3); lo = np.zeros(3); hi = 0.0; vv = np.zeros(3)
        for b in range(3):
            H = 0.0; L = 1e18; s = 0.0
            for j in range(i - 45 + b * 15, i - 30 + b * 15):
                if h[j] > H: H = h[j]
                if l[j] < L: L = l[j]
                s += v[j]
            r[b] = (H - L) / H; lo[b] = L; vv[b] = s / 15
            if b == 2: hi = H
        if r[2] < .75 * r[1] and r[1] < r[0] and lo[2] > lo[0] and lo[2] >= .97 * lo[1] and vv[2] < .85 * v50[i] and r[2] < .10: out[i] = hi
    return out

def features(o, h, l, c, v):
    f = dict(o=o, h=h, l=l, c=c, v=v); f["atr"] = wilder(true_range(h, l, c), 14)
    for n in (10, 20, 50, 200): f[f"e{n}"] = ema(c, n)
    for n in (50, 150, 200): f[f"s{n}"] = sma(c, n)
    f["v50"] = np.nan_to_num(sma(v, 50), nan=np.inf); f["vr"] = v / np.maximum(f["v50"], 1e-9)
    f["rsi"], f["rsi2"] = rsi(c, 14), rsi(c, 2)
    for n in (20, 55, 100, 250): f[f"hh{n}"] = prior_max(h, n)
    for n in (10, 20, 55): f[f"ll{n}"] = prior_min(l, n)
    f["st"], f["stl"] = supertrend(h, l, c, f["atr"], 3.0); f["pivot"] = vcp(h, l, c, v, f["atr"], f["v50"])
    f["rng"] = h - l; f["cpos"] = (c - l) / np.maximum(h - l, 1e-9)
    f["sq"] = 4 * roll_std(c, 20) / np.maximum(sma(c, 20), 1e-9)          # Bollinger width
    f["mom"] = np.full(len(c), np.nan)
    if len(c) > 126: f["mom"][126:] = c[126:] / c[:-126] - 1
    return f
def roll_std(x, n):
    m, q = sma(x, n), sma(x * x, n); return np.sqrt(np.maximum(q - m * m, 0))
def shift(x, k=1):
    y = np.empty(len(x)); y[:k] = np.nan; y[k:] = x[:-k]; return y

def trend_ok(f):                          # Minervini trend template, without the relative-strength part
    c = f["c"]; return (c > f["s50"]) & (f["s50"] > f["s150"]) & (f["s150"] > f["s200"]) & (f["s200"] > shift(f["s200"], 20)) & (c > .75 * f["hh250"])

NAMES = dict(vcp="VCP ब्रेकआउट", high52="52-हफ़्ते का नया ऊँचा", break55="55-दिन ब्रेकआउट", momentum="मोमेंटम लीडर", pullback="ट्रेंड में पुलबैक", squeeze="सिकुड़न से विस्फोट",
             nr7="NR7 ब्रेकआउट", supertrend="Supertrend पलट", emacross="EMA 20/50 क्रॉस", choch="CHoCH पलटाव", gapgo="ख़बर/नतीजे का gap", meanrev="RSI-2 मीन रिवर्ज़न")
FAMILY = dict(vcp="Breakout", high52="Breakout", break55="Breakout", momentum="Momentum", pullback="Trend", squeeze="Volatility", nr7="Breakout", supertrend="Trend", emacross="Trend", choch="Structure", gapgo="Event", meanrev="Mean reversion")
def signals(f):
    """{strategy: bool per bar}. A True at bar t uses bars up to and including t; the entry is the next open."""
    o, h, l, c, vr = f["o"], f["h"], f["l"], f["c"], f["vr"]; up = trend_ok(f); a = f["atr"]; prev = shift(c)
    strong = (f["cpos"] > .6) & (c > o)
    big = c > f["s200"]
    sqmin = -prior_max(-np.nan_to_num(f["sq"], nan=9.), 120)
    r7 = -prior_max(-f["rng"], 6)
    with np.errstate(invalid="ignore"):
        S = dict(
            vcp=up & (shift(f["pivot"]) > 0) & (c > shift(f["pivot"])) & (prev <= shift(f["pivot"])) & (vr > 1.3) & strong,
            high52=up & (c > f["hh250"]) & (prev <= shift(f["hh250"])) & (vr > 1.5) & strong,
            break55=big & (c > f["hh55"]) & (prev <= shift(f["hh55"])) & (vr > 1.5) & strong,
            momentum=up & (f["mom"] > .30) & (c > f["hh20"]) & (prev <= shift(f["hh20"])) & strong,
            pullback=up & (shift(l) <= shift(f["e20"])) & (c > f["e20"]) & (c > shift(h)) & (f["rsi"] < 65),
            squeeze=big & (shift(f["sq"]) <= 1.1 * sqmin) & (c > f["hh20"]) & (vr > 1.3) & strong,
            nr7=up & (shift(f["rng"]) <= shift(r7)) & (c > shift(h)) & (vr > 1.2) & strong,
            supertrend=big & (f["st"] > 0) & (shift(f["st"]) < 0),
            emacross=big & (f["e20"] > f["e50"]) & (shift(f["e20"]) <= shift(f["e50"])),
            choch=(c < f["hh55"]) & (c > f["hh20"]) & (prev <= shift(f["hh20"])) & (shift(f["ll55"], 5) > shift(f["ll20"], 1) * .999) & (vr > 1.5) & strong,
            gapgo=(o > prev * 1.03) & (c >= o) & (vr > 3) & (f["cpos"] > .6) & big,
            meanrev=up & (f["rsi2"] < 8))
    for k in S:
        x = np.asarray(S[k], bool); x[:252] = False; S[k] = x
    return S

# exit settings: initial stop limits in ATR, trail in ATR, swing look-back, breakeven at R, bars given to reach +0.5R, longest hold
EXIT = dict(EQ=dict(trail=7., be=2., slow=25, hold=200), COM=dict(trail=5., be=2., slow=25, hold=200))

def first_stop(f, i, entry, side=1, lo=1.2, hi=3.0):
    """Structure stop: beyond the last 10-bar swing (demand zone for longs, supply zone for shorts), kept between lo and hi ATR."""
    a = f["atr"][i]
    if side > 0:
        s = min(f["l"][max(0, i - 9):i + 1]) - .15 * a; return min(max(s, entry - hi * a), entry - lo * a)
    s = max(f["h"][max(0, i - 9):i + 1]) + .15 * a; return max(min(s, entry + hi * a), entry + lo * a)

@njit(cache=True)
def step(side, entry, stop0, stop, best, n, h, l, c, atr, e20, swing, trail, be, slow, hold):
    """After a closed bar: (new stop, new best, exit?). The stop only moves in the trade's favour. exit: 0 stay, 1 trend break, 2 no progress, 3 time."""
    r0 = abs(entry - stop0); best = max(best, h) if side > 0 else min(best, l); gain = (best - entry) * side / r0; now = (c - entry) * side / r0
    new = best - side * trail * atr
    if gain >= be: new = max(new, entry) if side > 0 else min(new, entry)
    if gain >= 2: # structure trail: under the last higher low / over the last lower high
        new = max(new, swing - .15 * atr) if side > 0 else min(new, swing + .15 * atr)
    stop = max(stop, new) if side > 0 else min(stop, new)
    x = 0
    if (c - stop) * side <= 0: x = 1
    elif n >= slow and gain < .5 : x = 2
    elif n >= hold: x = 3
    return stop, best, x

@njit(cache=True)
def walk(side, o, h, l, c, atr, e20, sw, i, entry, stop0, slip, trail, be, slow, hold):
    """One trade from the open of bar i. Returns exit bar, exit price, reason (0 hard stop), worst excursion in R."""
    stop = stop0; best = entry; n = 0; r0 = abs(entry - stop0); mae = 0.0
    for j in range(i, len(c)):
        if (l[j] - stop) * side <= 0 if side > 0 else (h[j] - stop) * side <= 0:
            px = min(o[j], stop) if side > 0 else max(o[j], stop)
            return j, px * (1 - side * slip), 0, mae
        mae = min(mae, ((l[j] if side > 0 else h[j]) - entry) * side / r0); n += 1
        stop, best, x = step(side, entry, stop0, stop, best, n, h[j], l[j], c[j], atr[j], e20[j], sw[j], trail, be, slow, hold)
        if x and j + 1 < len(c): return j + 1, o[j + 1] * (1 - side * slip), x, mae
    return len(c) - 1, c[-1], 9, mae
