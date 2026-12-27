"""Chart analyzer (27 Dec 2026, on the owner's order): reads the whole structure of a chart from its candles alone, for NIFTY, the other indices and every share, on 1 minute to 12 months, and for the four indices on every tick and 1, 5, 15 and 30 seconds (secs.py).
Swings and their order (HH, HL, LH, LL), break of structure and change of character, support and resistance, demand and supply zones, trend lines and the shape they make, tops and bottoms, compression with its box and what followed each time, the phase, momentum. Everything is a description of what is on the chart; it opens no trade."""
import datetime as dt, threading, time
import numpy as np
import data as D, quant as Q, secs as SC
IDX = dict(NIFTY="^NSEI", BANKNIFTY="^NSEBANK", SENSEX="^BSESN", FINNIFTY="NIFTY_FIN_SERVICE.NS"); TF = {"T": ("हर टिक", 0), "1s": ("1 सेकंड", 0), "5s": ("5 सेकंड", 0), "15s": ("15 सेकंड", 0), "30s": ("30 सेकंड", 0), "1": ("1 मिनट", 5), "2": ("2 मिनट", 7), "5": ("5 मिनट", 25), "15": ("15 मिनट", 60), "30": ("30 मिनट", 80), "60": ("1 घंटा", 88), "240": ("4 घंटे", 88), "D": ("दिन", 0), "W": ("हफ़्ता", 0), "M": ("महीना", 0), "3M": ("3 महीने", 0), "6M": ("6 महीने", 0), "12M": ("12 महीने", 0)}
LONG = ("D", "W", "M", "3M", "6M", "12M"); SEC = ("T", "1s", "5s", "15s", "30s"); FEW = {"T": 20, "1s": 20, "5s": 20, "15s": 20, "30s": 20, "M": 24, "3M": 12, "6M": 8, "12M": 6}          # the fewest candles a chart is shown with; 60 for the others
PHASE = dict(comp="Compression: भाव सिकुड़ रहा है", exup="Exhaustion ऊपर: भाव औसत से बहुत दूर भागा", exdn="Exhaustion नीचे: बहुत तेज़ गिरावट", mom="Momentum ऊपर", dn="Markdown: गिरावट का ट्रेंड", acc="Accumulation: गिरावट के बाद दायरा, ख़रीद का volume ज़्यादा", dis="Distribution: ऊँचाई पर दायरा, बिक्री का volume ज़्यादा", rng="दायरा, कोई साफ़ फेज़ नहीं")
def swings(h, l, a, k=2.):
    """Turning points: a high or low counts once the price has gone k ATR the other way. [bar, price, 1 high / -1 low, bar at which it was confirmed]"""
    R = []; way, i, j = 0, 0, 0
    for t in range(1, len(h)):
        if way >= 0 and h[t] > h[i]: i = t
        if way <= 0 and l[t] < l[j]: j = t
        if way >= 0 and h[i] - l[t] > k * a[t] and i < t: R.append([i, float(h[i]), 1, t]); way = -1; j = t
        elif way <= 0 and h[t] - l[j] > k * a[t] and j < t: R.append([j, float(l[j]), -1, t]); way = 1; i = t
    return R
def structure(S, c):
    """Names of the swings and the breaks: BOS with the trend, CHoCH against it."""
    L, last = [], {1: None, -1: None}
    for i, p, s, t in S: q = last[s]; L.append(dict(i=i, p=p, s=s, n=("H" if s > 0 else "L") if q is None else ("HH" if p > q else "LH") if s > 0 else ("HL" if p > q else "LL"))); last[s] = p
    E = []; tr = 0; H = Lw = None; k = 0
    for t in range(len(c)):
        while k < len(S) and S[k][3] <= t:
            if S[k][2] > 0: H = [S[k][1], S[k][0]]
            else: Lw = [S[k][1], S[k][0]]
            k += 1
        if H and c[t] > H[0]: E.append(dict(i=t, f=H[1], p=H[0], s=1, n="BOS" if tr > 0 else "CHoCH")); tr = 1; H = None
        elif Lw and c[t] < Lw[0]: E.append(dict(i=t, f=Lw[1], p=Lw[0], s=-1, n="BOS" if tr < 0 else "CHoCH")); tr = -1; Lw = None
    return L, E, tr
def levels(S, a, px):
    """Prices at which the market turned more than once, nearest first: supports below, resistances above."""
    P = sorted((p, i) for i, p, s, t in S); R = []; g = []
    for p, i in P + [(np.inf, 0)]:
        if g and p - g[0][0] > .8 * a: 
            if len(g) > 1: R.append(dict(p=round(float(np.mean([x[0] for x in g])), 2), n=len(g), last=max(x[1] for x in g)))
            g = []
        g.append((p, i))
    return sorted((r for r in R if r["p"] <= px), key=lambda r: -r["p"])[:3], sorted((r for r in R if r["p"] > px), key=lambda r: r["p"])[:3]
def zones(o, h, l, c, a):
    """The last candle against the move before a run of two ATR in three candles; dropped once the price has closed through it."""
    R = []
    for t in range(20, len(c) - 3):
        m = c[t + 3] - c[t]
        if abs(m) < 2 * a[t]: continue
        s = 1 if m > 0 else -1
        if (c[t] - o[t]) * s > 0: continue
        lo, hi = float(l[t]), float(h[t])
        if hi - lo > 1.8 * a[t] or ((c[t + 4:] < lo).any() if s > 0 else (c[t + 4:] > hi).any()): continue
        if R and R[-1]["s"] == s and t - R[-1]["i"] < 4: R.pop()
        R.append(dict(i=t, lo=round(lo, 2), hi=round(hi, 2), s=s, hit=bool((l[t + 4:] <= hi).any() if s > 0 else (h[t + 4:] >= lo).any())))
    px = c[-1]; return sorted((z for z in R if z["s"] > 0 and z["lo"] < px), key=lambda z: px - z["hi"])[:2] + sorted((z for z in R if z["s"] < 0 and z["hi"] > px), key=lambda z: z["lo"] - px)[:2]
def lines(S, n, a):
    """A line through the last two highs and one through the last two lows, and the shape they make."""
    H, L = [x for x in S if x[2] > 0][-2:], [x for x in S if x[2] < 0][-2:]
    if len(H) < 2 or len(L) < 2: return [], None
    f = lambda q: (q[1][1] - q[0][1]) / max(q[1][0] - q[0][0], 1); u, d = f(H), f(L); at = lambda q, m, i: q[0][1] + m * (i - q[0][0]); st = max(H[0][0], L[0][0]); g0, g1 = at(H, u, st) - at(L, d, st), at(H, u, n - 1) - at(L, d, n - 1); fl = .04 * a; R = [dict(a=[q[0][0], q[0][1]], b=[n - 1, round(float(at(q, m, n - 1)), 2)], s=s) for q, m, s in ((H, u, 1), (L, d, -1))]
    if g1 <= 0: return R, None
    k = ("Ascending triangle: ऊपर एक स्तर, नीचे चढ़ते तले" if abs(u) < fl and d > fl else "Descending triangle: नीचे एक स्तर, ऊपर गिरते शिखर" if abs(d) < fl and u < -fl else "Symmetrical triangle: दोनों तरफ़ से सिकुड़ता" if u < -fl and d > fl else "Rising wedge: चढ़ता पर सिकुड़ता" if u > fl and d > fl else "Falling wedge: गिरता पर सिकुड़ता" if u < -fl and d < -fl else None) if g1 < .75 * g0 else ("Channel ऊपर" if u > fl and d > fl else "Channel नीचे" if u < -fl and d < -fl else "Range: आमने-सामने के स्तर" if abs(u) <= fl and abs(d) <= fl else "Broadening: फैलता दायरा" if g1 > 1.25 * g0 else None); return R, k
def shapes(S, c, a):
    """Double and triple turns and head and shoulders among the last swings, with the price that completes them."""
    R = []; H, L = [x for x in S if x[2] > 0], [x for x in S if x[2] < 0]; px = c[-1]
    for A, B, s, w in ((H, L, -1, "Double top"), (L, H, 1, "Double bottom")):
        if len(A) > 1 and abs(A[-1][1] - A[-2][1]) < .8 * a:
            m = [x[1] for x in B if A[-2][0] < x[0] < A[-1][0]]
            if m: n = max(m) if s > 0 else min(m); R.append(dict(n=w, s=s, p=round(n, 2), done=bool((px - n) * s > 0)))
        if len(A) > 2 and abs(A[-1][1] - A[-3][1]) < 1.5 * a and (A[-2][1] - max(A[-1][1], A[-3][1]) > a if s < 0 else min(A[-1][1], A[-3][1]) - A[-2][1] > a):
            m = [x[1] for x in B if A[-3][0] < x[0] < A[-1][0]]
            if m: n = float(np.mean(m)); R.append(dict(n="Head and shoulders" if s < 0 else "Inverse head and shoulders", s=s, p=round(n, 2), done=bool((px - n) * s > 0)))
    return R
def squeeze(o, h, l, c, a):
    """(squeezed, highly squeezed) at each bar: the spread of twenty closes against its own last 250, and ten bars against fifty."""
    n = len(c); sd = np.array([c[max(0, i - 19):i + 1].std() for i in range(n)]) / c; q = np.array([(sd[max(0, i - 249):i + 1] <= sd[i]).mean() if i >= 60 else 1. for i in range(n)]); g = lambda m: np.array([h[max(0, i - m + 1):i + 1].max() - l[max(0, i - m + 1):i + 1].min() for i in range(n)]); a10, a50 = g(10), g(50); return (q <= .2) & (a10 < .6 * a50), (q <= .1) & (a10 < .5 * a50)
def episodes(h, l, c, m, hi_, gap=3):
    """Each squeeze: first and last bar, its box, the way it broke and what came in 5, 10 and 20 bars in that direction."""
    R, i, n = [], 0, len(c)
    while i < n:
        if not m[i]: i += 1; continue
        j = i
        while j + 1 < n and m[j + 1:j + 1 + gap].any(): j += 1 + int(m[j + 1:j + 1 + gap].argmax())
        s = max(0, j - 9); hi, lo = float(h[s:j + 1].max()), float(l[s:j + 1].min()); r = dict(a=i, b=j, hi=round(hi, 2), lo=round(lo, 2), w=round(100 * (hi - lo) / c[j], 2), high=bool(hi_[i:j + 1].any()))
        for t in range(j + 1, min(n, j + 31)):
            if c[t] > hi or c[t] < lo: w = 1 if c[t] > hi else -1; r.update(t=t, s=w, **{f"d{k}": round(float(100 * (c[t + k] / c[t] - 1) * w), 2) for k in (5, 10, 20) if t + k < n}); break
        R.append(r); i = j + 1
    return R
def phase(f, m, v):
    c, a, e20, e50, e200 = f["c"], f["atr"], f["e20"], f["e50"], f["e200"]; n = len(c); r = Q.rsi(c, 14)[-1]; x = (c[-1] - e20[-1]) / a[-1]; k = min(60, n - 1); g = c[-1] / c[-1 - k] - 1; up = np.diff(c, prepend=c[0]) > 0; hi = f["h"][-min(n, 250):].max(); y = v[-50:]; ad = y[up[-50:]].sum() / max(y[~up[-50:]].sum(), 1) if v.max() > 0 else 1.
    return "exup" if x > 3.5 and r > 75 else "exdn" if x < -3.5 or r < 22 else "comp" if m[-1] else "mom" if c[-1] > e20[-1] > e50[-1] > e200[-1] else "dn" if c[-1] < e50[-1] < e200[-1] else "acc" if c[-1] < .85 * hi and ad > 1.1 else "dis" if c[-1] > .9 * hi and ad < .95 and abs(g) < .08 else "rng"
def read(T, o, h, l, c, v, tf, name):
    f = Q.features(o, h, l, c, np.maximum(v, 1)); a = f["atr"] = np.maximum(f["atr"], 1e-7 * c); at_ = lambda t: t if isinstance(t, str) else int(t) if t == int(t) else round(t, 3); n = len(c); px, at = float(c[-1]), float(a[-1]); S = swings(h, l, a); L, E, tr = structure(S, c); lo, hi = levels(S, at, px); Z = zones(o, h, l, c, a); G, sh = lines(S, n, at); m, mh = squeeze(o, h, l, c, a); X = episodes(h, l, c, m, mh); ph = phase(f, m, v); B = shapes(S, c, at); p2 = lambda x: f"₹{x:,.2f}" if px < 1000 else f"{x:,.0f}"; W = []
    s = [x["n"] for x in L[-4:]]; W.append(["ढाँचा", ("ऊपर: " if tr > 0 else "नीचे: " if tr < 0 else "साफ़ नहीं: ") + " → ".join(s), tr])
    if E: e = E[-1]; W.append(["आख़िरी टूटन", f"{e['n']} {'ऊपर' if e['s'] > 0 else 'नीचे'}, {p2(e['p'])} पर, {n - 1 - e['i']} candle पहले. " + ("ट्रेंड आगे बढ़ा" if e["n"] == "BOS" else "ट्रेंड बदलने का पहला इशारा"), e["s"]])
    W.append(["फेज़", PHASE[ph], 1 if ph == "mom" else -1 if ph == "dn" else 0])
    if m[-1]: e = X[-1]; W.append(["Compression का डिब्बा", f"{p2(e['lo'])} से {p2(e['hi'])}, {n - e['a']} candle से" + (". बहुत कसा हुआ" if mh[-1] else ""), 0])
    if sh: W.append(["आकृति", sh, 0])
    for b in B: W.append([b["n"], f"{p2(b['p'])} के {'ऊपर' if b['s'] > 0 else 'नीचे'} पक्का होता है; " + ("हो चुका" if b["done"] else "अभी नहीं"), b["s"] if b["done"] else 0])
    r = float(Q.rsi(c, 14)[-1]); W.append(["Momentum", f"RSI {r:.0f}; भाव {'20, 50 और 200 तीनों औसत से ऊपर' if px > max(f['e20'][-1], f['e50'][-1], f['e200'][-1]) else 'तीनों औसत से नीचे' if px < min(f['e20'][-1], f['e50'][-1], f['e200'][-1]) else 'औसतों के बीच'}", 1 if r > 55 else -1 if r < 45 else 0])
    if hi: W.append(["ऊपर की रुकावट", ", ".join(f"{p2(x['p'])} ({x['n']} बार)" for x in hi), 0])
    if lo: W.append(["नीचे का सहारा", ", ".join(f"{p2(x['p'])} ({x['n']} बार)" for x in lo), 0])
    up = next((x["p"] for x in hi), None) or (X[-1]["hi"] if X and m[-1] else None); dn = next((x["p"] for x in lo), None) or (X[-1]["lo"] if X and m[-1] else None)
    K = 700; z = max(0, n - K); keep = lambda q, k="i": [dict(x, **{k: x[k] - z}) for x in q if x[k] >= z]; Y = {}
    if tf == "D":
        for e in X: y = str(T[e["a"]])[:4]; q = Y.setdefault(y, [0, 0, 0, 0]); q[0] += 1; q[1] += e["high"]; q[2] += e.get("s") == 1; q[3] += e.get("s") == -1
    return dict(s=name, tf=tf, px=px, atr=round(at, 2), bars=[[at_(T[i]), *(round(float(q[i]), 2) for q in (o, h, l, c)), int(v[i])] for i in range(z, n)], e20=[round(float(q), 2) for q in f["e20"][z:]], e50=[round(float(q), 2) for q in f["e50"][z:]], e200=[round(float(q), 2) for q in f["e200"][z:]], sw=keep(L), ev=keep([e for e in E[-14:]]), lo=lo, hi=hi, zones=[dict(q, i=max(0, q["i"] - z)) for q in Z], lines=[dict(q, a=[q["a"][0] - z, q["a"][1]], b=[q["b"][0] - z, q["b"][1]]) for q in G if q["a"][0] >= z], comp=[dict(e, da=at_(T[e["a"]]), db=at_(T[e["b"]]), dt=at_(T[e["t"]]) if "t" in e else None, a=e["a"] - z, b=e["b"] - z) for e in X][-60:], years=Y, words=W, up=up, dn=dn, trend=tr, phase=ph, now=bool(m[-1]))
def grow(T, o, h, l, c, v, k):
    """Candles put together, k at a time within a day, by weeks (k = 'W'), months ('M'), quarters ('3M'), half years ('6M') or years ('12M')."""
    g = [dt.date.fromisoformat(x).isocalendar()[:2] for x in T] if k == "W" else [x[:7] for x in T] if k == "M" else [x[:4] + str((int(x[5:7]) - 1) // 3) for x in T] if k == "3M" else [x[:4] + str(int(x[5:7]) > 6) for x in T] if k == "6M" else [x[:4] for x in T] if k == "12M" else [(t + 19800) // 86400 * 1000 + (((t + 19800) % 86400) // 60 - 555) // k for t in T]; a = [0] + [i for i in range(1, len(g)) if g[i] != g[i - 1]]; b = a[1:] + [len(g)]; return [T[i] for i in a], *(np.array(q) for q in ([o[i] for i in a], [h[i:j].max() for i, j in zip(a, b)], [l[i:j].min() for i, j in zip(a, b)], [c[j - 1] for j in b], [v[i:j].sum() for i, j in zip(a, b)]))
class Chart:
    def __init__(self, E): self.E = E; self.c = {}; self.lock = threading.Lock()
    def name(self, s):
        s = str(s).strip().upper()
        if s in IDX or s in self.E.H.names: return s
        raise ValueError("यह नाम नहीं मिला")
    def get(self, s, tf):
        s = self.name(s); tf = tf if tf in TF else "D"; k = (s, tf); old = self.c.get(k)
        if old and time.time() - old[0] < (1 if tf in ("T", "1s") else 3 if tf in SEC else 20 if tf in ("1", "2") else 60 if tf not in LONG else 900) if D.nse_open() else (60 if tf in SEC else 900): return old[1]
        with self.lock:
            y = IDX.get(s) or s + ".NS"
            if tf in SEC:
                if y not in SC.NAMES: raise ValueError("टिक और सेकंड वाले चार्ट सिर्फ़ NIFTY, BANKNIFTY, SENSEX और FINNIFTY के बनते हैं")
                T, o, h, l, c, v = self.E.secs.ticks(y) if tf == "T" else self.E.secs.bars(y, int(tf[:-1])); src = "Dhan के live भाव से इसी ऐप में बना"
                if len(c) < FEW[tf]: raise ValueError("टिक और सेकंड वाले चार्ट live भाव से बनते हैं, पुराने कोई नहीं देता। बाज़ार खुलने के कुछ मिनट बाद देखें" if self.E.dn.on() else "टिक और सेकंड वाले चार्ट के लिए Dhan जुड़ा होना ज़रूरी है")
            elif tf in LONG: ds, o, h, l, c, v, _ = D.daily(y, "max" if tf in ("3M", "6M", "12M") else "10y"); T = [d.isoformat() for d in ds]; src = "Yahoo और NSE"; T, o, h, l, c, v = grow(T, o, h, l, c, v, tf) if tf != "D" else (T, o, h, l, c, v)
            else:
                n = D.now().date(); m = {2: 1, 30: 15}.get(int(tf), min(int(tf), 60)); src = "Dhan"; q = None
                try: q = self.E.dn.candles(y, n - dt.timedelta(TF[tf][1]), n, m) if self.E.dn.on() else None
                except Exception: q = None
                if not q:
                    j = D.chart(y, "7d" if m == 1 else "60d" if m < 60 else "3mo", f"{m}m"); w = j["indicators"]["quote"][0]; i = [i for i, x in enumerate(w["close"]) if x and w["open"][i]]; q = [[j["timestamp"][b] for b in i]] + [[float(w[a][b] or 0) for b in i] for a in ("open", "high", "low", "close", "volume")]; src = "Yahoo"
                T = [int(t) for t in q[0]]; o, h, l, c, v = (np.array(x, float) for x in q[1:]); T, o, h, l, c, v = grow(T, o, h, l, c, v, int(tf)) if int(tf) != m else (T, o, h, l, c, v)
            if len(c) < FEW.get(tf, 60): raise ValueError("इस चार्ट के लिए भाव कम हैं")
            r = read(T, o, h, l, c, v, tf, s)
            if len(c) < 60: r["words"].insert(0, ["ध्यान दें", f"इस चार्ट में सिर्फ़ {len(c)} candle हैं, इसलिए ढाँचे और औसत की पढ़ाई पर कम भरोसा करें", 0])
            r = dict(r, src=src, tfn=TF[tf][0], at=time.time()); self.c[k] = (time.time(), r)
            if len(self.c) > 60: self.c.pop(min(self.c, key=lambda x: self.c[x][0]))
            return r
