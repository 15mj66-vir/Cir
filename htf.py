"""Higher timeframe department (27 Dec 2026, on the owner's order, from the master class he shared): reads one name on the quarter, month, week, day, 4 hours and 1 hour before a trade.
Fourteen agents, one engine that puts them together and settles their conflicts, and the 25-point checklist filled in by itself. The app already had swings, breaks, zones, levels, liquidity, regime, relative and sector strength, world markets; those are called or left where they are, not made a second time.
Rules taken from the lesson: every timeframe keeps its own candles; only finished candles confirm anything, the running one is shown apart as provisional; a swing counts from the candle that confirmed it; conflicts between timeframes are told, not hidden; no single indicator decides; the record of past prices and the agreement seen today are two different numbers.
What may stop a trade is decided by the record in `htf.json` (research/htf_2026-12-27), never by the lesson: two weak kinds of purchase and nothing else. Nothing here can send an order."""
import datetime as dt, json, os, threading, time
import numpy as np
import chartx as X, data as D, quant as Q
TF = dict(M="महीना", W="हफ़्ता", D="दिन", H4="4 घंटे", H1="1 घंटा"); IN = dict(TF, M="महीने", W="हफ़्ते", H1="1 घंटे")
TOOLS = dict(mo=("Monthly एजेंट", "सबसे बड़ी दिशा, तिमाही और कई साल का ढाँचा"), wk=("Weekly ढाँचा एजेंट", "प्रमुख ट्रेंड, टूटन और हफ़्ते की candle"), dy=("Daily दिशा एजेंट", "अभी की दिशा, breakout की गुणवत्ता"), h4=("4 घंटे वाला एजेंट", "सौदे का setup बन रहा है या नहीं"), h1=("1 घंटे वाला एजेंट", "एंट्री की तैयारी, पहले घंटे का दायरा"),
    al=("तालमेल एजेंट", "सब timeframe साथ हैं या टकराव में"), sh=("HTF Swing High एजेंट", "ऊपर के बड़े मोड़, protected high, बराबर शिखर"), sl=("HTF Swing Low एजेंट", "नीचे के बड़े मोड़, protected low, बराबर तले"), pd=("Premium-Discount एजेंट", "बड़े दायरे में भाव महँगा है या सस्ता, Fibonacci और OTE"), zs=("Zone Score एजेंट", "बड़े demand-supply zone को 100 में अंक"),
    vp=("HTF Volume Profile एजेंट", "POC, value area और anchored VWAP"), au=("Acceptance एजेंट", "पिछले दिन, हफ़्ते, महीने के स्तर पर टिका या लौटा"), gp=("Gap एजेंट", "बड़े gap और उनकी किस्म"), ex=("थकान एजेंट", "divergence और औसत से दूरी"))
FRESH = dict(M=3, W=5, D=5, H4=6, H1=8)          # candles in which a change of character still means "changing"
SAY = {1: "Bullish", -1: "Bearish", 0: "Sideways"}
sg = lambda x, a=0.: 1 if x > a else -1 if x < -a else 0
ag = lambda n: "आख़िरी दिन" if n == 0 else f"{n} दिन पहले"
def money(v): return f"₹{v:,.2f}" if v < 1000 else f"₹{v:,.0f}"

# ---------- candles ----------
def key(d, k):
    return d.isocalendar()[:2] if k == "W" else (d.year, d.month) if k == "M" else (d.year, (d.month - 1) // 3)
def pack(G, B):
    """Candles put together where the group key stays the same. B: open, high, low, close, volume. (first index of each group, bars)"""
    a = np.array([0] + [i for i in range(1, len(G)) if G[i] != G[i - 1]]); o, h, l, c, v = B; e = np.r_[a[1:], len(G)] - 1
    return a, [o[a], np.maximum.reduceat(h, a), np.minimum.reduceat(l, a), c[e], np.add.reduceat(v, a)]
def split(days, B, k, nxt):
    """(finished candles, the running one or None). nxt: the first trading day after the last one; a week or month is finished when that day belongs to another."""
    G = [key(d, k) for d in days]; _, P = pack(G, B)
    return (P, None) if key(nxt, k) != G[-1] else ([q[:-1] for q in P], [float(q[-1]) for q in P])
def hours(T, B, now=None):
    """1 hour and 4 hour candles from hourly ones (unix seconds), finished ones only. An NSE day holds two 4 hour candles: 9:15 to 13:15 and 13:15 to the close."""
    now = now or time.time(); day = lambda t: int(t + 19800) // 86400; m = lambda t: int(t + 19800) % 86400 // 60; end = lambda t, w: min(t + w * 60, (day(t) * 86400 - 19800) + 930 * 60) if 555 <= m(t) < 930 else t + w * 60
    if np.mean([555 <= m(t) < 930 for t in T]) > .8: i = [j for j, t in enumerate(T) if 555 <= m(t) < 930]; T = [T[j] for j in i]; B = [q[i] for q in B]          # the closing print after 15:30 is no candle
    a, P = pack([(day(t), (m(t) - 555) // 240) for t in T], B); k1 = 1 if end(T[-1], 60) > now else 0; k4 = 1 if end(T[a[-1]], 240) > now else 0
    cut = lambda q, k: q[:len(q) - k]; return [cut(q, k1) for q in B], [cut(q, k4) for q in P], [day(t) for t in cut(T, k1)]

# ---------- one timeframe ----------
def divergence(S, r):
    """Price made a further turn, RSI did not: -1 at highs, 1 at lows. S: swings, r: RSI."""
    H, L = [x for x in S if x[2] > 0][-2:], [x for x in S if x[2] < 0][-2:]; z = S[-1][2] if S else 0
    if z > 0 and len(H) == 2 and H[1][1] > H[0][1] and r[H[1][0]] < r[H[0][0]] - 3: return -1
    if z < 0 and len(L) == 2 and L[1][1] < L[0][1] and r[L[1][0]] > r[L[0][0]] + 3: return 1
    return 0
def turns(S, h, l, c, a, s):
    """The larger turning points of side s not yet closed through, nearest first: [price, how many equal ones, touches after it that were thrown back, candles since]."""
    px = c[-1]; R = []
    for i, p, q, t in S:
        if q != s or (p - px) * s <= 0 or ((c[t:] - p) * s > 0).any(): continue
        w = h if s > 0 else l; R.append([p, 1, int((((w[t:] - p) * s > 0) & ((c[t:] - p) * s < 0)).sum()), len(c) - 1 - i])
    R.sort(key=lambda x: x[0] * s); G = []
    for x in R:
        if G and abs(x[0] - G[-1][0]) <= .3 * a: G[-1][1] += 1; G[-1][2] += x[2]; G[-1][3] = min(G[-1][3], x[3])
        else: G.append(x)
    return [[float(x[0]), *x[1:]] for x in G[:4]]
def score(z, o, h, l, c, v, a, E, big, vol):
    """Points of one zone, as the lesson's research table gives them: departure 20, break of structure 20, freshness 15, volume 15, gap 10, liquidity 10, a zone of a larger timeframe at the same price 10."""
    i, s = z["i"], z["s"]; n = len(c); j = min(i + 3, n - 1); dep = abs(c[j] - c[i]) / a[i]; hit = 0; inside = False
    for t in range(i + 4, n):
        x = l[t] <= z["hi"] if s > 0 else h[t] >= z["lo"]; hit += bool(x and not inside); inside = bool(x)
    base = v[max(0, i - 20):i].mean() if i else 0; vr = v[i + 1:j + 1].mean() / base if base > 0 and vol else 0
    gap = any((l[t + 1] > h[t - 1]) if s > 0 else (h[t + 1] < l[t - 1]) for t in range(i + 1, min(i + 4, n - 1))); k = max(0, i - 20); raid = i > k and (l[i:j + 1].min() < l[k:i].min() if s > 0 else h[i:j + 1].max() > h[k:i].max())
    P = dict(dep=int(round(20 * min(1, dep / 4))), bos=20 if any(e["s"] == s and i < e["i"] <= i + 10 for e in E) else 0, fresh=15 if not hit else 8 if hit == 1 else 0, vol=15 if vr >= 1.5 else 8 if vr >= 1.1 else 0, fvg=10 if gap else 0, liq=10 if raid else 0, mtf=10 if any(b["s"] == s and b["lo"] <= z["hi"] and b["hi"] >= z["lo"] for b in big) else 0)
    rise = c[i] - c[max(0, i - 5)] > 0; return dict(lo=z["lo"], hi=z["hi"], s=s, sc=sum(P.values()), P=P, hit=hit, pat=("Rally-Base-Rally" if rise else "Drop-Base-Rally") if s > 0 else ("Rally-Base-Drop" if rise else "Drop-Base-Drop"))
def unit(k, B, big=()):
    """Everything one timeframe says on its last finished candle, or None with fewer than 24 candles."""
    o, h, l, c, v = B; n = len(c)
    if n < 24: return None
    a = np.maximum(Q.wilder(Q.true_range(h, l, c), 14), 1e-9); at, px = float(a[-1]), float(c[-1]); S = X.swings(h, l, a); L, E, tr = X.structure(S, c); r = Q.rsi(c, 14); vol = bool(v[-20:].max() > 0)
    em = {m: Q.ema(c, m) for m in (20, 50, 100, 200) if n >= m}; e20 = em.get(20); up = e20[-1] > e20[-4]; al = [float(em[m][-1]) for m in em]; line = 1 if all(x > y for x, y in zip([px] + al, al)) else -1 if all(x < y for x, y in zip([px] + al, al)) else 0
    ev = dict(n=E[-1]["n"], s=E[-1]["s"], p=float(E[-1]["p"]), ago=n - 1 - E[-1]["i"]) if E else None; mc = Q.ema(c, 12) - Q.ema(c, 26); hs = mc - Q.ema(mc, 9); mom = sg(sg(r[-1] - 50, 5) + sg(hs[-1]) + sg(c[-1] - c[-min(n, 7)], at), 1)
    pts = tr + (1 if px > e20[-1] and up else -1 if px < e20[-1] and not up else 0) + (sg(em[20][-1] - em[50][-1]) if 50 in em else 0); st = 1 if pts >= 2 else -1 if pts <= -2 else 0; turn = bool(ev and ev["n"] == "CHoCH" and ev["ago"] <= FRESH[k])
    # the range in play: the last two turns and whatever came after them
    rg = None
    if len(S) >= 2: b = min(S[-1][0], S[-2][0]); hi, lo = float(h[b:].max()), float(l[b:].min()); rg = dict(hi=hi, lo=lo, eq=(hi + lo) / 2, pos=round((px - lo) / max(hi - lo, 1e-9), 3), up=bool(b + int(np.argmin(l[b:])) < b + int(np.argmax(h[b:]))))
    # protected turn: the last low before the last upward break, or the last high before the last downward one
    pr = None
    if E: q = [x for x in S if x[2] == -E[-1]["s"] and x[0] < E[-1]["i"]]; pr = float(q[-1][1]) if q and (px - q[-1][1]) * E[-1]["s"] > 0 else None
    w = max(h[-1] - l[-1], 1e-9); body = abs(c[-1] - o[-1]) / w; pos = float((c[-1] - l[-1]) / w); inside = bool(h[-1] <= h[-2] and l[-1] >= l[-2]); eng = sg(c[-1] - o[-1]) if body > .5 and abs(c[-1] - o[-1]) > abs(c[-2] - o[-2]) and (c[-1] - o[-1]) * (c[-2] - o[-2]) < 0 else 0
    cd = "Inside bar" if inside else ("ऊपर की Engulfing" if eng > 0 else "नीचे की Engulfing") if eng else "मज़बूत चढ़ती" if body > .6 and c[-1] > o[-1] else "मज़बूत गिरती" if body > .6 else "ऊपर से लौटाई हुई" if pos < .35 and h[-1] - max(o[-1], c[-1]) > .45 * w else "नीचे से उठाई हुई" if pos > .65 and min(o[-1], c[-1]) - l[-1] > .45 * w else "बीच की"
    m = min(n, 260); cut = n - m; Z = X.zones(o[cut:], h[cut:], l[cut:], c[cut:], a[cut:]) if n > 24 else []; EE = [dict(e, i=e["i"] - cut) for e in E]
    # quality of a break in the last few candles: body, close, volume, follow-through, retest
    bq = None
    if ev and 0 <= ev["ago"] <= FRESH[k]:
        t = E[-1]["i"]; s = ev["s"]; y = max(h[t] - l[t], 1e-9); vb = v[max(0, t - 20):t].mean() if vol and t else 0; W = dict(body=bool(abs(c[t] - o[t]) / y > .5), close=bool(((c[t] - l[t]) / y if s > 0 else (h[t] - c[t]) / y) > .7), vol=bool(vb > 0 and v[t] > 1.3 * vb), follow=bool(t + 1 < n and (c[t + 1] - c[t]) * s > 0), hold=bool(((c[t:] - ev["p"]) * s > 0).all())); bq = dict(W=W, n=sum(W.values()), s=s)
    return dict(k=k, n=n, px=px, atr=at, st=st, turn=turn, tr=tr, sw=[x["n"] for x in L[-4:]], ev=ev, ema=al, line=line, up=bool(up), rsi=round(float(r[-1]), 1), mac=sg(hs[-1]), mom=mom, vr=round(float(v[-3:].mean() / max(v[-23:-3].mean(), 1)), 2) if vol and n > 24 else None, ax=round(float(a[-1] / max(np.median(a[-50:]), 1e-9)), 2), far=round(float((px - e20[-1]) / at), 1), dv=divergence(S, r), rg=rg, pr=pr, hi=turns(S, h, l, c, at, 1), lo=turns(S, h, l, c, at, -1), zn=[score(z, *(q[cut:] for q in (o, h, l, c, v)), a[cut:], EE, big, vol) for z in Z], cd=cd, pos=round(pos, 2), last=[float(h[-1]), float(l[-1])], bq=bq)

# ---------- volume at price, levels, gaps ----------
def profile(h, l, v, bins=60):
    """Volume spread evenly over each candle's range: the busiest price, and the band around it that holds 70 in 100."""
    a, b = float(l.min()), float(h.max())
    if not b > a or not v.sum() > 0: return None
    w = (b - a) / bins; g = a + w * np.arange(bins); part = np.clip(np.minimum(h[:, None], g + w) - np.maximum(l[:, None], g), 0, None); p = (part / np.maximum(h - l, 1e-9)[:, None] * v[:, None]).sum(0); i = j = int(p.argmax()); q = p[i]; T = .7 * p.sum()
    while q < T and (i > 0 or j < bins - 1):
        x, y = p[i - 1] if i > 0 else -1, p[j + 1] if j < bins - 1 else -1
        if x >= y: i -= 1; q += x
        else: j += 1; q += y
    return dict(poc=float(g[p.argmax()] + w / 2), val=float(g[i]), vah=float(g[j] + w))
def avwap(h, l, c, v, i):
    w = v[i:]; return float(((h[i:] + l[i:] + c[i:]) / 3 * w).sum() / w.sum()) if w.sum() > 0 else None
def auction(P, h, l, c, a, k=5):
    """What came of each known level in the last k days, judged only from the day it became known. P: [name, price, 1 a high / -1 a low, first day it may be judged]. Beyond a level for two closes in a row is acceptance; beyond it and back on the same day is rejection. The latest first."""
    R = []; n = len(c)
    for name, p, s, i in P:
        for t in range(n - 1, max(1, i - 1, n - 1 - k), -1):
            w = h[t] if s > 0 else l[t]
            if t > i and (c[t] - p) * s > 0 and (c[t - 1] - p) * s > 0 and (c[t - 2] - p) * s <= 0: R.append(dict(ago=n - 1 - t, n=name, p=float(p), s=s, k="a")); break
            if (w - p) * s > .05 * a and (c[t] - p) * s < 0: R.append(dict(ago=n - 1 - t, n=name, p=float(p), s=-s, k="r")); break
    return sorted(R, key=lambda z: z["ago"])
def gaps(o, h, l, c, v, a, k=60):
    """Open spaces of half a usual day or more in the last k days that no later candle has filled."""
    R = []; n = len(c); r = Q.rsi(c, 14)
    for t in range(max(21, n - k), n):
        s = 1 if l[t] > h[t - 1] else -1 if h[t] < l[t - 1] else 0
        if not s: continue
        x, y = (h[t - 1], l[t]) if s > 0 else (h[t], l[t - 1])
        if y - x < .5 * a[t - 1] or ((l[t + 1:] <= x).any() if s > 0 else (h[t + 1:] >= y).any()): continue
        out = c[t] > h[t - 20:t].max() if s > 0 else c[t] < l[t - 20:t].min(); big = v[t] > 1.5 * max(v[t - 20:t].mean(), 1); late = r[t - 1] > 75 if s > 0 else r[t - 1] < 25; flat = h[t - 20:t].max() - l[t - 20:t].min() < 7 * a[t - 1]
        R.append(dict(ago=n - 1 - t, lo=float(x), hi=float(y), s=s, k="थकान वाला (Exhaustion)" if late else "दायरा तोड़ने वाला (Breakaway)" if out and flat and big else "बीच का (Continuation)" if out else "आम"))
    return R[::-1][:3]

# ---------- the whole reading ----------
def read(days, B, nxt, H=None, now=None):
    """days: dates of finished daily candles, B: [open, high, low, close, volume] of them, H: (unix seconds, the same five) of hourly candles or None."""
    B = [np.asarray(q, float) for q in B]; o, h, l, c, v = B; U = {}; run = {}
    for k in ("M", "W"): P, run[k] = split(days, B, k, nxt); U[k] = unit(k, P, U["M"]["zn"] if k == "W" and U["M"] else ())
    qb, _ = split(days, B, "Q", nxt); U["D"] = unit("D", B, ((U["W"] or {}).get("zn") or []) + ((U["M"] or {}).get("zn") or [])); d = U["D"]
    if not d or not U["W"]: return None
    first = None
    if H is not None and len(H[0]) >= 60:
        h1, h4, dd = hours(H[0], [np.asarray(q, float) for q in H[1]], now); U["H4"] = unit("H4", h4, d["zn"]); U["H1"] = unit("H1", h1, d["zn"])
        if dd: i = next(j for j in range(len(dd)) if dd[j] == dd[-1]); first = dict(hi=float(h1[1][i]), lo=float(h1[2][i]), px=float(h1[3][-1]), done=len(dd) - i > 1); tp = profile(h1[1][-35:], h1[2][-35:], np.ones(min(35, len(h1[1])))); first["tpoc"] = tp and tp["poc"]
    G = [key(x, "W") for x in days]; wi = next(i for i in range(len(G)) if G[i] == G[-1]); mk = [key(x, "M") for x in days]; mi = next(i for i in range(len(mk)) if mk[i] == mk[-1]); e = len(c) - 1; P = [["पिछले दिन का ऊँचा", h[-2], 1, e], ["पिछले दिन का निचला", l[-2], -1, e]]
    for nm, i, W in (("हफ़्ते", wi, G), ("महीने", mi, mk)):
        if i: j = next(q for q in range(i) if W[q] == W[i - 1]); P += [[f"पिछले {nm} का ऊँचा", h[j:i].max(), 1, i], [f"पिछले {nm} का निचला", l[j:i].min(), -1, i]]
    P = [[q, float(p), s, i] for q, p, s, i in P]; m = min(len(c), 250); a = np.maximum(Q.wilder(Q.true_range(h, l, c), 14), 1e-9); vol = v[-m:].max() > 0; lo_i, hi_i = len(c) - m + int(np.argmin(l[-m:])), len(c) - m + int(np.argmax(h[-m:]))
    vp = dict(profile(h[-m:], l[-m:], v[-m:]) or {}, lv=avwap(h, l, c, v, len(c) - m), al=avwap(h, l, c, v, lo_i), ah=avwap(h, l, c, v, hi_i), last=(profile(h[min(lo_i, hi_i):], l[min(lo_i, hi_i):], v[min(lo_i, hi_i):]) or {}).get("poc")) if vol else None
    yr = [float(c[-1] / c[-1 - q] - 1) * 100 if len(c) > q else None for q in (63, 125, 250, 750)]; qn = len(qb[3]); qs = None
    if qn >= 9: qa = np.maximum(Q.wilder(Q.true_range(*qb[1:4]), 8), 1e-9); q_ = X.structure(X.swings(qb[1], qb[2], qa, 1.5), qb[3]); qs = dict(tr=q_[2], sw=[x["n"] for x in q_[0][-3:]])
    big = dict(q=qs, chg=[None if x is None else round(x, 1) for x in yr], hi=float(h.max()), lo=float(l.min()), years=round((days[-1] - days[0]).days / 365.25, 1))
    x = dict(day=days[-1].isoformat(), px=float(c[-1]), atr=float(a[-1]), U=U, run=run, P=P, vp=vp, au=auction(P + [["हफ़्ते का बड़ा मोड़", z[0], q, max(0, len(c) - 5 * z[3])] for q, y in ((1, "hi"), (-1, "lo")) for z in U["W"][y][:1]], h, l, c, float(a[-1])), gp=gaps(o, h, l, c, v, a), wg=round(float((o[wi] - c[wi - 1]) / a[wi - 1]), 2) if wi else 0., first=first, big=big)
    x["cf"] = confluence(x); return x
def confluence(x):
    """Prices where two or more timeframes have a level within four tenths of a usual day of each other."""
    L = []
    for k in ("M", "W", "D", "H4"):
        u = x["U"].get(k)
        if u: L += [(p[0], k) for p in u["hi"][:3] + u["lo"][:3]] + [(z["hi"] if z["s"] > 0 else z["lo"], k) for z in u["zn"]] + ([(u["ema"][1], k)] if len(u["ema"]) > 1 else [])
    L += [(p, "W" if "हफ़्ते" in n else "M" if "महीने" in n else "D") for n, p, *_ in x["P"]]; L.sort(); G = []; R = []
    for p, k in L:
        if G and p - G[0][0] <= .4 * x["atr"]: G.append((p, k))
        else: R.append(G); G = [(p, k)]
    R.append(G); Z = [dict(lo=float(g[0][0]), hi=float(g[-1][0]), n=len({k for _, k in g}), tf=[k for k in TF if k in {q for _, q in g}]) for g in R if g and len({k for _, k in g}) >= 2]
    return sorted((z for z in Z if z["hi"] < x["px"]), key=lambda z: -z["hi"])[:3] + sorted((z for z in Z if z["lo"] > x["px"]), key=lambda z: z["lo"])[:3]
def near(x, s):
    """The best scored zone of side s of the week or day the price is in or within half a usual day of; None when there is none."""
    Z = [dict(z, k=k) for k in ("M", "W", "D") if x["U"].get(k) for z in x["U"][k]["zn"] if z["s"] == s and z["lo"] - .5 * x["atr"] <= x["px"] <= z["hi"] + .5 * x["atr"]]; return max(Z, key=lambda z: z["sc"]) if Z else None
def votes(x):
    """Each agent's word on the name itself: 1 rising, -1 falling, 0 silent."""
    U, px, a = x["U"], x["px"], x["atr"]; T = [U[k]["st"] if U.get(k) else None for k in TF]; b = [t for t in T[:3] if t is not None]; w = U["W"]; edge = lambda s: next((z for k in ("M", "W") if U.get(k) for z in U[k]["hi" if s > 0 else "lo"] if abs(z[0] - px) <= 1.5 * a), None)
    def side(s):          # +1 when a weekly or monthly turn of side s was broken lately, -1 when price stands at one that threw it back
        e = next((U[k]["ev"] for k in ("M", "W") if U.get(k) and U[k]["ev"] and U[k]["ev"]["s"] == s and U[k]["ev"]["ago"] <= 3), None); z = edge(s); return s if e and (px - e["p"]) * s > 0 else -s if z and z[2] else 0
    dz, sz = near(x, 1), near(x, -1); good = lambda z: z and z["sc"] >= 60; p = x["vp"]; r = w["rg"]; au = x["au"][0] if x["au"] else None; g = next((g for g in x["gp"] if g["k"].startswith(("दायरा", "थकान"))), None); ex = lambda u: u["dv"] if u and u["dv"] else -1 if u and u["far"] > 3.5 else 1 if u and u["far"] < -3.5 else 0; E = ex(U["D"]) + ex(w)
    return dict(mo=T[0] or 0, wk=T[1] or 0, dy=T[2] or 0, h4=T[3] or 0, h1=T[4] or 0, al=1 if sum(b) >= 2 and min(b) >= 0 else -1 if sum(b) <= -2 and max(b) <= 0 else 0, sh=side(1), sl=side(-1), pd=0 if not r else 1 if r["pos"] < .5 else -1 if r["pos"] > .5 else 0, zs=1 if good(dz) and not good(sz) else -1 if good(sz) and not good(dz) else 0,
        vp=0 if not p or "vah" not in p else 1 if px > p["vah"] and (p["al"] or 0) < px else -1 if px < p["val"] and (p["ah"] or 1e18) > px else 0, au=au["s"] if au else 0, gp=(-g["s"] if g["k"].startswith("थकान") else g["s"]) if g else 0, ex=sg(E))
def conflict(x):
    """How the timeframes stand to each other, in one sentence, with what to look for next."""
    U = x["U"]; s = lambda k: U[k]["st"] if U.get(k) else 0; big = sg(s("M") + s("W")); d, h4, h1 = s("D"), s("H4"), s("H1"); w = {1: "ऊपर", -1: "नीचे"}
    if s("M") * s("W") < 0: return f"महीना {w[s('M')]} और हफ़्ता {w[s('W')]}: सबसे बड़े दो timeframe ही टकराव में हैं, इसलिए बड़ी दिशा साफ़ नहीं", 0
    if not big: return "महीने और हफ़्ते में साफ़ दिशा नहीं; बड़ा संदर्भ किसी तरफ़ नहीं झुका", 0
    low = [k for k in ("D", "H4", "H1") if U.get(k) and s(k) == -big]
    if not low: return f"बड़ी दिशा {w[big]} और कोई छोटा timeframe ख़िलाफ़ नहीं" + ("; सब साथ" if all(s(k) == big for k in ("D", "H4", "H1") if U.get(k)) else "; कुछ अभी चुप"), big
    if "D" in low:
        e = U["D"]["ev"]; pr = U["W"]["pr"]; real = pr is None or (x["px"] - pr) * big < 0; t = f"बड़ी दिशा {w[big]}, पर दिन का चार्ट {w[-big]}: " + ("हफ़्ते का protected मोड़ टूट चुका, इसलिए असली पलटाव हो सकता है" if real else f"हफ़्ते का protected मोड़ {money(pr)} अभी सुरक्षित है, इसलिए यह बड़े ट्रेंड का pullback भी हो सकता है")
        if h1 == big: z = U["H1"]["ev"]; t += "; 1 घंटा वापस " + w[big] + (" और उसका ढाँचा भी बदला (CHoCH/BOS)" if z and z["s"] == big and z["ago"] <= 14 else ", पर ढाँचा नहीं बदला: सिर्फ़ उछाल हो सकता है")
        return t, 0 if real else big
    return f"बड़ी दिशा {w[big]}, दिन भी ख़िलाफ़ नहीं; {' और '.join(IN[k] for k in low)} में उलटी चाल, यानी correction. " + (f"1 घंटा वापस {w[big]} मुड़ चुका" if h1 == big else f"एंट्री के लिए 1 घंटे के वापस {w[big]} मुड़ने का इंतज़ार"), big
def decide(x):
    """Bullish, Bearish or Neutral from the larger frames and the location; how much of the evidence agrees; the price that proves it wrong. The agreement is a count of today's agents, not a chance of winning."""
    v = votes(x); why, big = conflict(x); W = dict(mo=2, wk=3, dy=3, h4=1, h1=1, al=2, sh=1, sl=1, zs=1, vp=1, au=1, gp=1, ex=1); t = sum(W[k] * v[k] for k in W); on = sum(W[k] for k in W if v[k]); b = sg(t, 3) if big == sg(t) else 0; ag = round(100 * sum(W[k] for k in W if v[k] == b) / max(on, 1)) if b else round(100 * (1 - abs(t) / max(on, 1)))
    U = x["U"]; px = x["px"]; bad = None
    if b: L = [U[k]["pr"] for k in ("D", "W") if U.get(k) and U[k]["pr"] and (px - U[k]["pr"]) * b > 0 and U[k]["ev"]["s"] == b] + [z[0] for z in U["W"]["lo" if b > 0 else "hi"][:1]]; bad = (max(L) if b > 0 else min(L)) if L else None
    up = [z[0] for k in ("W", "D") if U.get(k) for z in U[k]["hi"][:2]]; dn = [z[0] for k in ("W", "D") if U.get(k) for z in U[k]["lo"][:2]]; return dict(b=b, n={1: "Bullish", -1: "Bearish", 0: "Neutral"}[b], ag=int(ag), t=int(t), why=why, bad=bad, up=min(up) if up else None, dn=max(dn) if dn else None, f=sum(q > 0 for q in v.values()), g=sum(q < 0 for q in v.values()))

# ---------- in words ----------
def frame(u, run=None):
    if not u: return "इसके लिए candle कम हैं"
    e = u["ev"]; names = ("20", "50", "100", "200")[:len(u["ema"])]; t = f"{SAY[u['st']]}" + (", बदलाव के दौर में" if u["turn"] else "") + f": ढाँचा {' → '.join(u['sw']) or 'अभी नहीं'}" + (f"; आख़िरी टूटन {e['n']} {'ऊपर' if e['s'] > 0 else 'नीचे'}, {money(e['p'])}, {e['ago']} candle पहले" if e else "")
    t += f"; EMA {', '.join(names)} " + ("सब ऊपर की क़तार में" if u["line"] > 0 else "सब नीचे की क़तार में" if u["line"] < 0 else "उलझे हुए") + f"; RSI {u['rsi']:.0f}; candle {u['cd']}, बंद दायरे के {100 * u['pos']:.0f}% पर; चाल आम से {u['ax']:.1f} गुना" + (f"; मात्रा {u['vr']:.1f} गुना" if u["vr"] else "")
    if u["bq"]: t += f"; टूटन की गुणवत्ता 5 में {u['bq']['n']}"
    return t + (f". चल रही candle (अस्थायी): {money(run[0])} से {money(run[3])}" if run else "")
def words(x):
    U, px, a = x["U"], x["px"], x["atr"]; b = x["big"]; r = U["W"]["rg"]; p = x["vp"]; dz, sz = near(x, 1), near(x, -1); d = lambda q: f"{abs(q - px) / a:.1f} दिन की आम चाल दूर"
    def turn(s):
        k = "hi" if s > 0 else "lo"; L = [f"{TF[t]} {money(z[0])}" + (f" ({z[1]} बराबर)" if z[1] > 1 else "") + (f", {z[2]} बार लौटाया" if z[2] else "") for t in ("M", "W", "D") if U.get(t) for z in U[t][k][:1]]; q = [f"{TF[t]} {money(U[t]['pr'])}" for t in ("W", "D") if U.get(t) and U[t]["pr"] and U[t]["ev"]["s"] == -s]
        return ("; ".join(L) or ("ऊपर कोई बिना टूटा बड़ा मोड़ नहीं, रास्ता खुला" if s > 0 else "नीचे कोई बिना टूटा बड़ा मोड़ नहीं")) + (f"; protected {'high' if s > 0 else 'low'}: " + ", ".join(q) if q else "")
    zt = lambda z: f"{IN[z['k']]} का {'demand' if z['s'] > 0 else 'supply'} {money(z['lo'])} से {money(z['hi'])}, {z['pat']}, 100 में {z['sc']} अंक ({'ताज़ा' if not z['hit'] else str(z['hit']) + ' बार छुआ'})"; al = conflict(x)[0]; f = x["first"]; w = {1: "ऊपर", -1: "नीचे"}
    if r: lv = lambda q: r["hi"] - q * (r["hi"] - r["lo"]) if r["up"] else r["lo"] + q * (r["hi"] - r["lo"]); lo, hi = sorted((lv(.618), lv(.786))); pd = f"हफ़्ते का दायरा {money(r['lo'])} से {money(r['hi'])}, बीच {money(r['eq'])}; भाव दायरे के {100 * r['pos']:.0f}% पर, यानी {'Discount (सस्ता आधा)' if r['pos'] < .5 else 'Premium (महँगा आधा)'}; OTE {money(lo)} से {money(hi)}" + (", भाव अभी OTE में" if lo <= px <= hi else "") + ". जगह है, संकेत नहीं"
    else: pd = "हफ़्ते पर अभी साफ़ दायरा नहीं"
    ch = b["chg"]; ex = [f"{TF[k]}: RSI ने {'ऊँचे शिखर' if U[k]['dv'] < 0 else 'निचले तले'} का साथ नहीं दिया" for k in ("M", "W", "D") if U.get(k) and U[k]["dv"]] + [f"{TF[k]}: भाव 20 के औसत से {U[k]['far']:+.1f} ATR दूर" for k in ("M", "W", "D") if U.get(k) and abs(U[k]["far"]) > 3.5]
    return dict(mo=frame(U.get("M"), x["run"].get("M")) + (f". तिमाही ढाँचा {w.get(b['q']['tr'], 'साफ़ नहीं')}" if b["q"] else "") + "; बदलाव " + ", ".join(f"{n} {v:+.0f}%" for n, v in zip(("3 महीने", "6 महीने", "1 साल", "3 साल"), ch) if v is not None), wk=frame(U["W"], x["run"].get("W")) + (f"; हफ़्ता {x['wg']:+.1f} ATR के gap से खुला" if abs(x["wg"]) > .3 else ""), dy=frame(U["D"]), h4=frame(U.get("H4")) if U.get("H4") else "घंटे वाले भाव अभी नहीं मिले",
        h1=(frame(U.get("H1")) if U.get("H1") else "घंटे वाले भाव अभी नहीं मिले") + (f"; पहले घंटे का दायरा {money(f['lo'])} से {money(f['hi'])}, भाव {'उससे ऊपर' if f['px'] > f['hi'] else 'उससे नीचे' if f['px'] < f['lo'] else 'उसके अंदर'}" if f and f["done"] else ""), al=al, sh=turn(1), sl=turn(-1), pd=pd, zs="; ".join(zt(z) for z in (dz, sz) if z) or "भाव किसी बड़े zone के पास नहीं",
        vp="इसमें मात्रा का डेटा नहीं आता" if not p or "poc" not in p else f"साल भर में सबसे ज़्यादा काम {money(p['poc'])} पर (POC); value area {money(p['val'])} से {money(p['vah'])}, भाव {'उससे ऊपर' if px > p['vah'] else 'उससे नीचे' if px < p['val'] else 'उसके अंदर'}; साल का VWAP {money(p['lv'])}, साल के तले से VWAP {money(p['al'])}, शिखर से {money(p['ah'])}" + (f"; पिछले 5 दिन में सबसे ज़्यादा समय {money(f['tpoc'])} पर" if f and f.get("tpoc") else ""),
        au="; ".join(f"{z['n']} {money(z['p'])}: {('ऊपर टिका' if z['s'] > 0 else 'नीचे टिका') if z['k'] == 'a' else ('नीचे जाकर लौटा' if z['s'] > 0 else 'ऊपर जाकर लौटा')}, {ag(z['ago'])}" for z in x["au"][:2]) or "5 दिन में किसी बड़े स्तर पर कुछ नहीं हुआ", gp="; ".join(f"{ag(z['ago'])} {w[z['s']]} का gap {money(z['lo'])} से {money(z['hi'])}, {z['k']}, अब तक भरा नहीं" for z in x["gp"][:2]) or "60 दिन में कोई बड़ा बिना भरा gap नहीं", ex="; ".join(ex) or "थकान का कोई निशान नहीं")
def checklist(x, plan=None):
    """The lesson's 25 points, each filled in by the agents: (group, point, done, what was found). Done means it was looked at with real candles, not that it favours a trade."""
    U = x["U"]; M, W, Dd, H4, H1 = (U.get(k) for k in TF); D_ = decide(x); v = lambda u, f: (True, f(u)) if u else (False, "इसके भाव नहीं मिले"); lv = lambda u, k: ", ".join(money(z[0]) for z in u[k][:2]) or "कोई बिना टूटा नहीं"; zn = lambda u: ", ".join(f"{'demand' if z['s'] > 0 else 'supply'} {money(z['lo'])}–{money(z['hi'])} ({z['sc']})" for z in u["zn"][:3]) or "पास में नहीं"; ev = lambda u: f"{u['ev']['n']} {'ऊपर' if u['ev']['s'] > 0 else 'नीचे'}, {u['ev']['ago']} candle पहले" if u["ev"] else "कोई टूटन नहीं"
    sup = lambda u: f"ऊपर {lv(u, 'hi')}; नीचे {lv(u, 'lo')}"; r = W["rg"]; vol = x["vp"] is not None; P = plan or {}
    L = [("महीना", "Monthly ट्रेंड", *v(M, lambda u: SAY[u["st"]])), ("महीना", "Monthly HH/HL या LH/LL", *v(M, lambda u: " → ".join(u["sw"]) or "मोड़ कम हैं")), ("महीना", "Monthly बड़े Swing High और Low", *v(M, sup)), ("महीना", "Monthly सहारा और रुकावट", *v(M, lambda u: f"दायरा {money(u['rg']['lo'])} से {money(u['rg']['hi'])}" if u["rg"] else "दायरा नहीं बना")), ("महीना", "Monthly demand और supply", *v(M, zn)),
        ("हफ़्ता", "Weekly ट्रेंड", *v(W, lambda u: SAY[u["st"]])), ("हफ़्ता", "Weekly BOS या CHoCH", *v(W, ev)), ("हफ़्ता", "Weekly Swing High और Low", *v(W, sup)), ("हफ़्ता", "Weekly मात्रा और momentum", *v(W, lambda u: f"मात्रा {u['vr'] or '—'} गुना, RSI {u['rsi']:.0f}")), ("हफ़्ता", "Weekly बड़े zone", *v(W, zn)),
        ("दिन", "Daily ट्रेंड", *v(Dd, lambda u: SAY[u["st"]])), ("दिन", "Daily ढाँचा और breakout", *v(Dd, lambda u: ev(u) + (f", गुणवत्ता 5 में {u['bq']['n']}" if u["bq"] else ""))), ("दिन", "Daily EMA और VWAP", True, ("EMA सब ऊपर की क़तार में" if Dd["line"] > 0 else "EMA सब नीचे की क़तार में" if Dd["line"] < 0 else "EMA उलझे हुए") + (f"; साल का VWAP {money(x['vp']['lv'])}" if vol and x["vp"].get("lv") else "; मात्रा नहीं, इसलिए VWAP नहीं")), ("दिन", "Daily ATR और मात्रा", True, f"ATR {money(x['atr'])}" + (f", मात्रा {Dd['vr']} गुना" if Dd["vr"] else "")), ("दिन", "पिछले दिन का ऊँचा-निचला और स्तर", True, f"{money(x['P'][0][1])}, {money(x['P'][1][1])}"),
        ("4H और 1H", "4H ट्रेंड और ढाँचा", *v(H4, lambda u: f"{SAY[u['st']]}, {ev(u)}")), ("4H और 1H", "4H FVG, order block, liquidity", *v(H4, lambda u: f"{sum(z['P']['fvg'] > 0 for z in u['zn'])} zone में FVG, {sum(z['P']['liq'] > 0 for z in u['zn'])} में liquidity ली गई")), ("4H और 1H", "4H demand और supply", *v(H4, zn)), ("4H और 1H", "1H एंट्री की पुष्टि", *v(H1, lambda u: f"{SAY[u['st']]}, {ev(u)}")), ("4H और 1H", "छोटे timeframe का इशारा", *v(H1, lambda u: "1H बड़ी दिशा के साथ मुड़ा" if D_["b"] and u["st"] == D_["b"] else "अभी इंतज़ार")),
        ("आख़िरी फ़ैसला", "MTF तालमेल", True, D_["why"]), ("आख़िरी फ़ैसला", "HTF Premium या Discount", bool(r), f"दायरे के {100 * r['pos']:.0f}% पर" if r else "दायरा नहीं बना"), ("आख़िरी फ़ैसला", "Target और reward", bool(P), (f"पहली रुकावट {money(P['to'])}, जोखिम का {P['r']} गुना" if P.get("to") else "सामने रुकावट नहीं") if P else "सौदे की दिशा चुनें"), ("आख़िरी फ़ैसला", "Stop loss और मात्रा", bool(P.get("st")), f"stop {money(P['st'])}; मात्रा ऐप की जोखिम सीमा से" if P.get("st") else "सौदे की दिशा चुनें"), ("आख़िरी फ़ैसला", "खर्च और जोखिम", True, "हर सौदे में खर्च काटकर नतीजा; ज़्यादा से ज़्यादा नुकसान की सीमा अलग से लगती है")]
    return [dict(g=g, n=n, ok=bool(k), w=w) for g, n, k, w in L]
_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "htf.json"); EV = json.load(open(_F)) if os.path.exists(_F) else None
def report(x, d, kind="x", plan=None):
    """What the meeting takes: the engine's answer, the fourteen agents' words for side d, the checklist."""
    v, w, q = votes(x), words(x), decide(x); U = x["U"]; ok, no = gate(x, v, q, d, kind); L = [dict(k=k, n=n, j=j, v=v[k] * d if d else v[k], w=w[k]) for k, (n, j) in TOOLS.items()]
    return dict(ok=ok, why=no or f"बड़े timeframe: {q['n']}, {'साथ' if q['b'] * d > 0 else 'ख़िलाफ़' if q['b'] * d < 0 else 'किसी तरफ़ नहीं'}", D=q, L=L, a=sum(z["v"] > 0 for z in L), b=sum(z["v"] < 0 for z in L), T=[dict(k=k, n=n, st=U[k]["st"] if U.get(k) else None, turn=bool(U.get(k) and U[k]["turn"]), mom=U[k]["mom"] if U.get(k) else 0) for k, n in TF.items()], px=x["px"], cf=sorted(x["cf"], key=lambda z: -z["lo"]), C=checklist(x, plan), day=x["day"], src=x.get("src"), new=[[z["n"], z["w"], z["v"] if d else 0] for z in L] + [["HTF मुख्य एजेंट", f"{q['n']}, {q['ag']}% सबूत एक तरफ़. {q['why']}" + (f". {money(q['bad'])} के {'नीचे' if q['b'] > 0 else 'ऊपर'} यह राय गलत" if q["bad"] else ""), q["b"] * d if d else 0]])
def gate(x, v, q, d, kind):
    """May say no in two cases only, both purchases of shares, both losing in each stretch of the test (htf.json; small groups, so a caution, not an edge): a break or a rise while the engine is not Bullish, and a dip while the day's own chart is Bearish."""
    if d > 0 and kind == "move" and q["b"] < 1: return False, f"बड़े timeframe {q['n']} हैं, साथ नहीं; ऐसी ख़रीद जाँच के दोनों दौर में घाटे में रही"
    if d > 0 and kind == "dip" and v["dy"] < 0: return False, "दिन का चार्ट ही Bearish है; ऐसी गिरावट पर ख़रीद जाँच के दोनों दौर में घाटे में रही"
    return True, None

class Desk:
    """Prices for the department: ten years of days from Yahoo joined with NSE, hours from the owner's broker or Yahoo. A reading is kept until a new candle can have come."""
    def __init__(self, E): self.E = E; self.c = {}; self.lock = threading.RLock()
    def ticker(self, s):
        import room
        if s in X.IDX: return X.IDX[s]
        if s in self.E.H.names: return s + ".NS"
        return room.MCX.get(s) or room.MCX.get(s.rstrip("M")) or (s if s.endswith((".BO", "=F")) or s.startswith("^") else s + ".NS")
    def days(self, s):
        """Finished days: ten years from Yahoo, the last ones put right by the app's own NSE file."""
        y = self.ticker(s); z = D.daily(y, "10y"); u = D.last_done(); n = sum(d <= u for d in z[0]); T, B = z[0][:n], [np.asarray(q[:n], float) for q in z[1:6]]
        if y in D.COM and T: k = self.rupee(y); r = np.array([k(d) for d in T]); B = [q * r for q in B[:4]] + [B[4]]
        H = self.E.H
        if s in H.names and T:
            k, *b = H.bars(s); dd = [H.days[i] for i in k]; dd = [d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d)) for d in dd]; j = [i for i, d in enumerate(dd) if d > T[-1]]
            if j and j[0] and dd[j[0] - 1] == T[-1] and abs(b[3][j[0] - 1] / B[3][-1] - 1) < .03: T = T + [dd[i] for i in j]; B = [np.r_[p, np.asarray(q, float)[j]] for p, q in zip(B, b)]
        return T, B
    def rupee(self, y):
        """What turns the world price of a commodity into its MCX unit in rupees on a given day; the owner reads commodities in rupees only."""
        f = D.daily("INR=X", "10y"); O, C = [d.toordinal() for d in f[0]], f[4]; g = D.COM[y][1] * self.E.Q.fac.get(y, 1.); return lambda d: float(C[max(0, int(np.searchsorted(O, d.toordinal(), "right")) - 1)]) * g
    def hour(self, s):
        try: r = self.E.chartx.get(s, "60"); b = r["bars"]; return ([z[0] for z in b], [[z[i] for z in b] for i in range(1, 6)]), r["src"]
        except Exception:
            try: y = self.ticker(s); j = D.chart(y, "3mo", "60m"); g = self.rupee(y)(D.now().date()) if y in D.COM else 1.; w = j["indicators"]["quote"][0]; i = [i for i, q in enumerate(w["close"]) if q and w["open"][i]]; return ([j["timestamp"][k] for k in i], [[float(w[a][k] or 0) * (g if a != "volume" else 1) for k in i] for a in ("open", "high", "low", "close", "volume")]), "Yahoo"
            except Exception: return None, None
    def read(self, s):
        t = time.time(); u = str(D.last_done()); k = self.c.get(s)
        if k and k[1] == u and t - k[0] < (600 if D.nse_open() or not k[2] else 3600): return k[2]
        try: T, B = self.days(s); H, src = self.hour(s); x = read(T, B, D.next_day(T[-1]), H) if len(T) >= 250 else None; x = dict(x, src="Yahoo और NSE" + (f"; घंटे वाले भाव {src}" if src else "")) if x else None
        except Exception: x = None
        with self.lock:
            if len(self.c) > 300: self.c = dict(list(self.c.items())[-150:])
            self.c[s] = (t, u, x)
        return x
    def view(self, s, d=1):
        x = self.read(s)
        if not x: return dict(r=None, ev=EV)
        try: q = self.E.room.read(s); p = (q or {}).get("sv", {}).get("rr", {}).get("1" if d > 0 else "-1")
        except Exception: p = None
        return dict(r=report(x, d, "x", p), ev=EV)
