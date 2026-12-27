"""Live footprint of one name inside the day (27 Dec 2026, on the owner's order, from the NIFTY master class he shared): price, volume, futures open interest, order book and structure of 5, 15 and 60 minutes read together.
What the app had already is read, not made again: order book (obook, micromath), chart structure (chartx), the evening's open interest, daily volume. New here: volume against the same minutes of earlier days (a morning candle is always larger than one at noon), what the volume did to the price, the future's price with its open interest while the market is open, and whether a break of the small structure has changed the larger one.
An index has no volume of its own, so its nearest future is read. Only closed candles count. `cases` is the same reading over five years of the owner's Dhan candles; `study` judges it. It informs. Nothing here can send an order."""
import datetime as dt, threading, time
import numpy as np
import chartx as X, data as D, micromath as MM, quant as Q, school as S
TOOLS = dict(rv=("Same-Time Volume एजेंट", "अभी की मात्रा, पिछले दिनों के इसी समय से मुकाबला"), ef=("Volume-Price एजेंट", "इतनी मात्रा ने भाव को कितना चलाया"), oi=("Live Futures OI एजेंट", "future का भाव और OI साथ पढ़ना, spot से फ़र्क"), io=("अंदर-बाहर ढाँचा एजेंट", "5 मिनट की टूटन ने 15 मिनट का ढाँचा बदला या नहीं"), bk=("Order Book एजेंट", "लगे order, हटे order, वापस आए order"))
HOT, BIG, PAST = 1.5, 2., 20          # volume against the same minutes; days it is measured over
VER = 1
sg = lambda x, a=0.: 1 if x > a else -1 if x < -a else 0
rs = lambda x: f"₹{x:,.2f}" if abs(x) < 1000 else f"₹{x:,.0f}"
def slot(t): return ((np.asarray(t, float) + 19800) % 86400 // 60 - 555) // 5
def dayno(t): return ((np.asarray(t, float) + 19800) // 86400).astype(int)
def same_time(t, v, past=PAST):
    """(this candle, the day so far) as multiples of the mean of the same minutes on up to `past` earlier days; nan with fewer than five of them. Row by row, causal."""
    d, b = dayno(t), slot(t).astype(int); U, j = np.unique(d, return_inverse=True); ok = (b >= 0) & (b < S.N); M = np.zeros((len(U), S.N)); np.add.at(M, (j[ok], b[ok]), np.asarray(v, float)[ok]); full = (M > 0).sum(1) >= 60; C = M.cumsum(1); A = np.full(len(t), np.nan); B = A.copy()
    for k in range(len(U)):
        p = [q for q in range(max(0, k - past - 5), k) if full[q]][-past:]
        if len(p) < 5: continue
        q = np.where((j == k) & ok)[0]; m, c = M[p].mean(0), C[p].mean(0); A[q] = M[k, b[q]] / np.maximum(m[b[q]], 1); B[q] = C[k, b[q]] / np.maximum(c[b[q]], 1)
    return A, B
def effort(o, h, l, c, a, rv):
    """What the last candle's volume did. (code, side): push a strong candle with much volume, soak much volume and a long tail or no way made (the other side took it), thin little volume and small candles, none."""
    r = max(h - l, 1e-9); b = c - o
    if not np.isfinite(rv): return "none", 0
    if rv >= HOT:
        lo, up = (min(o, c) - l) / r, (h - max(o, c)) / r
        if lo > .5 and r > .6 * a: return "soak", 1
        if up > .5 and r > .6 * a: return "soak", -1
        if abs(b) > .6 * r and r > a: return "push", sg(b)
        if r < .7 * a: return "stuck", 0
    if rv < .7 and r < .7 * a: return "thin", 0
    return "none", 0
def quad(p, oi, dead=.02):
    """Price and open interest, both in per cent: the four readings. A change below `dead` is none."""
    if abs(p) < dead or abs(oi) < .1: return "flat", 0
    return ("long", 1) if p > 0 and oi > 0 else ("short", -1) if p < 0 and oi > 0 else ("cover", 0) if p > 0 else ("exit", 0)
QW = dict(long="नई ख़रीद जुड़ रही है (long buildup)", short="नई बिक्री जुड़ रही है (short buildup)", cover="पुरानी बिक्री कट रही है (short covering), नई ख़रीद नहीं", exit="पुरानी ख़रीद कट रही है (long unwinding), नई बिक्री नहीं", flat="भाव या OI में ख़ास बदलाव नहीं")
def frame(t, o, h, l, c, k):
    """Structure of candles of 5 * k minutes: (trend at the close of each 5-minute candle, breaks with the 5-minute candle on which they were known). A larger candle counts only once it is closed."""
    g = dayno(t) * 1000 + slot(t).astype(int) // k if k > 1 else np.arange(len(t)); a = np.r_[0, np.where(np.diff(g) != 0)[0] + 1]; e = np.r_[a[1:], len(t)] - 1; H, L, K = np.maximum.reduceat(h, a), np.minimum.reduceat(l, a), c[e]; A = Q.wilder(Q.true_range(H, L, K), 14); W = X.swings(H, L, A); _, E, _ = X.structure(W, K); done = slot(t[e]).astype(int) % k == k - 1 if k > 1 else np.ones(len(e), bool); tr = np.zeros(len(t), int); R = []
    for z in E:
        i = int(e[z["i"]]) if done[z["i"]] or z["i"] + 1 < len(e) else None
        if i is None: continue          # the larger candle is still open
        R.append(dict(z, at=i)); tr[i:] = z["s"]
    return tr, R, W
def wick(W, h, l, c, k=6):
    """A turning point passed by the tail of one of the last k candles and not by any close: (side of the failed break, price) or None."""
    n = len(c)
    for i, p, s, q in reversed(W[-8:]):
        a = max(q + 1, n - k)
        if a >= n: continue
        if s > 0 and h[a:].max() > p >= c[a:].max(): return 1, float(p)
        if s < 0 and l[a:].min() < p <= c[a:].min(): return -1, float(p)
    return None
def profile(h, l, c, v, n=40):
    """Volume by price of these candles: (price with most volume, low and high of the 70% around it)."""
    lo, hi = float(l.min()), float(h.max())
    if hi <= lo or not v.sum() > 0: return None
    g = np.linspace(lo, hi, n + 1); w = np.zeros(n)
    for a, b, q in zip(l, h, v): i, j = np.clip(np.searchsorted(g, [a, b], "right") - 1, 0, n - 1); w[i:j + 1] += q / (j - i + 1)
    i = j = int(w.argmax()); t = w[i]
    while t < .7 * w.sum():
        a, b = w[i - 1] if i else -1, w[j + 1] if j < n - 1 else -1
        if a >= b: i -= 1; t += a
        else: j += 1; t += b
    k = int(w.argmax()); return float((g[k] + g[k + 1]) / 2), float(g[i]), float(g[j + 1])
def read(B, px=None, oi=None, spot=None, exp=None):
    """The whole reading. B: closed 5-minute candles (time, open, high, low, close, volume), oldest first. oi: open interest on the same candles. spot: the index itself, for the basis."""
    t, o, h, l, c, v = (np.asarray(q, float) for q in B); n = len(c)
    if n < 150: return None
    a = Q.wilder(Q.true_range(h, l, c), 14); A, C = same_time(t, v); d = dayno(t); q = np.where(d == d[-1])[0]; i0 = q[0]; day = dt.date.fromordinal(int(d[-1]) + 719163); vol = v[-300:].sum() > 0; R = dict(day=day.isoformat(), at=float(t[-1]) + 300, px=float(c[-1]), n=len(q)); V, W = {}, {}
    # volume against the same minutes
    if vol and np.isfinite(A[-1]):
        z = "बहुत ज़्यादा भीड़" if A[-1] >= BIG else "भीड़ ज़्यादा" if A[-1] >= HOT else "आम भीड़" if A[-1] >= .7 else "भीड़ कम"; m = float(np.nanmean(A[-3:])); s = sg(c[-1] - c[-4]) if m >= HOT else 0; R.update(rv=round(float(A[-1]), 2), rvd=round(float(C[-1]), 2), rows=[[int(slot(t[k])), round(float(A[k]), 2), sg(c[k] - o[k])] for k in q if np.isfinite(A[k])]); V["rv"] = s; W["rv"] = f"आख़िरी 5 मिनट में इसी समय के औसत की {A[-1]:.1f} गुना मात्रा ({z}); दिन भर की अब तक {C[-1]:.1f} गुना" + (f"; पिछले 15 मिनट भीड़ के साथ भाव {'चढ़ा' if s > 0 else 'गिरा'}" if s else "")
    else: W["rv"] = "इसमें मात्रा का डेटा नहीं आया"
    # what the volume did
    e, s = effort(o[-1], h[-1], l[-1], c[-1], a[-2], A[-1]); k = min(6, len(q)); p6 = 100 * (c[-1] / o[-k] - 1); v6 = float(np.nanmean(A[-k:])) if np.isfinite(A[-k:]).any() else np.nan; v0 = float(np.nanmean(A[-2 * k:-k])) if len(q) >= 2 * k and np.isfinite(A[-2 * k:-k]).any() else np.nan
    if vol and np.isfinite(A[-1]):
        w = dict(push=f"बड़ी मात्रा से {'मज़बूत चढ़ती' if s > 0 else 'मज़बूत गिरती'} candle", soak="बड़ी मात्रा की बिक्री सोखी गई, भाव नीचे से लौटा" if s > 0 else "बड़ी मात्रा की ख़रीद सोखी गई, भाव ऊपर से लौटा", stuck="मात्रा बड़ी पर भाव अटका: कोई सामने से सोख रहा है, दिशा अभी साफ़ नहीं", thin="मात्रा कम, candle छोटी: बाज़ार रुका है", none="आख़िरी candle में कुछ ख़ास नहीं")[e]; g = "" if not np.isfinite(v0) else f"; आधे घंटे में भाव {p6:+.2f}%, भीड़ {'बढ़ी' if v6 > 1.1 * v0 else 'घटी' if v6 < .9 * v0 else 'वैसी ही'}" + (": चढ़ाई में दम घट रहा है" if p6 > .1 and v6 < .9 * v0 else ": गिरावट का दबाव घट रहा है" if p6 < -.1 and v6 < .9 * v0 else ""); V["ef"] = s; W["ef"] = w + g; R["ef"] = e
    else: W["ef"] = "मात्रा के बिना यह नहीं पढ़ा जा सकता"
    # future and open interest
    if oi is not None and np.asarray(oi)[-1] > 0:
        y = np.asarray(oi, float); j = i0 - 1 if i0 and y[i0 - 1] > 0 else i0; P, O = 100 * (c[-1] / c[j] - 1), 100 * (y[-1] / y[j] - 1); k = min(6, len(q) - 1); P2, O2 = (100 * (c[-1] / c[-1 - k] - 1), 100 * (y[-1] / y[-1 - k] - 1)) if k else (0., 0.); z, s = quad(P, O, .1); z2, s2 = quad(P2, O2, .05); R["oi"] = dict(p=round(P, 2), o=round(O, 2), k=z, p2=round(P2, 2), o2=round(O2, 2), k2=z2); V["oi"] = s if s == s2 or not s2 else 0; W["oi"] = f"कल के बंद से भाव {P:+.2f}%, OI {O:+.1f}%: {QW[z]}. पिछले आधे घंटे में भाव {P2:+.2f}%, OI {O2:+.1f}%: {QW[z2]}"
        if spot: b = 100 * (c[-1] / spot - 1); R["basis"] = round(b, 3); W["oi"] += f". Future spot से {b:+.2f}% पर" + (f", expiry {exp:%d-%m}" if exp else "")
        W["oi"] += ". इससे यह पता नहीं चलता कि ख़रीदने वाला कौन है"
    else: W["oi"] = "चलते बाज़ार का OI सिर्फ़ index future का आता है, और उसके लिए Dhan जुड़ा होना चाहिए"
    # small structure inside the larger one
    t5, E5, W5 = frame(t, o, h, l, c, 1); t15, E15, _ = frame(t, o, h, l, c, 3); t60, _, _ = frame(t, o, h, l, c, 12); x = E5[-1] if E5 else None; ago = n - 1 - x["at"] if x else 99; big = int(t15[-1]); up = lambda q: "ऊपर" if q > 0 else "नीचे" if q < 0 else "साफ़ नहीं"; f = wick(W5, h, l, c); R["st"] = [int(t5[-1]), big, int(t60[-1])]
    w = f"5 मिनट {up(t5[-1])}, 15 मिनट {up(big)}, 1 घंटा {up(t60[-1])}"
    if x: w += f"; 5 मिनट में आख़िरी {x['n']} {up(x['s'])} {rs(x['p'])} पर, {ago} candle पहले" + (": बड़ा ढाँचा भी इसी तरफ़ है" if x["s"] == big else ": 15 मिनट का ढाँचा अभी नहीं बदला, इसलिए इसे सिर्फ़ छोटी चाल मानें" if big else "")
    if f: w += f"; {rs(f[1])} के {up(f[0])} सिर्फ़ बत्ती गई, candle बंद नहीं हुई: टूटन नहीं मानी"
    V["io"] = big if t5[-1] == big else 0; W["io"] = w
    # where the price stands today
    pr = profile(h[q], l[q], c[q], v[q]) if vol else None; tp = (h[q] + l[q] + c[q]) / 3; vw = float((tp * v[q]).sum() / v[q].sum()) if vol and v[q].sum() > 0 else None; R.update(vwap=vw, poc=pr and pr[0], va=pr and pr[1:])
    R["lv"] = [[n_, p_] for n_, p_ in (("VWAP", vw), ("सबसे ज़्यादा सौदों वाला भाव (POC)", pr and pr[0]), ("70% सौदों का निचला किनारा", pr and pr[1]), ("70% सौदों का ऊपरी किनारा", pr and pr[2])) if p_]
    R["V"], R["W"] = V, W; return R
def total(R):
    """One word: at least two of the agents on a side and none against it, otherwise none."""
    v = [x for x in R["V"].values() if x]; a, b = sum(x > 0 for x in v), sum(x < 0 for x in v); return (1 if a >= 2 and not b else -1 if b >= 2 and not a else 0), a, b
# ---------- five years of the owner's own candles ----------
COLS = ("day", "side", "bos", "with15", "with60", "rv", "rvday", "rv20", "soak", "push", "vwap", "gap", "nifty", "bar", "risk", "cost", "tail", "body", "move")
def cases(bars, nf):
    """Every break of the 5-minute structure between 9:45 and 14:30, entered at the next open, stop behind the last six candles, target twice the risk or a stop that follows, out by 15:10, costs taken. [day, side, ..., result 1:2, result following]. nf: {day: NIFTY's move at each candle}."""
    t, o, h, l, c, v = (np.asarray(q, float) for q in bars); k = np.argsort(t, kind="stable"); t, o, h, l, c, v = (q[k] for q in (t, o, h, l, c, v)); b = slot(t).astype(int); k = (b >= 0) & (b < S.N) & (c > 0) & (l > 0); t, o, h, l, c, v, b = (q[k] for q in (t, o, h, l, c, v, b)); n = len(c)
    if n < 2000: return np.zeros((0, len(COLS) + 2), np.float32)
    A, C = same_time(t, v); a = Q.wilder(Q.true_range(h, l, c), 14); v20 = v / np.maximum(np.convolve(np.r_[np.zeros(20), v], np.ones(20) / 20, "valid")[:n], 1); _, E, _ = frame(t, o, h, l, c, 1); t15, _, _ = frame(t, o, h, l, c, 3); t60, _, _ = frame(t, o, h, l, c, 12); d = dayno(t) + 719163; f = np.r_[0, np.where(np.diff(d) != 0)[0] + 1]; g = np.r_[f[1:], n]; F = {int(d[i]): (i, j) for i, j in zip(f, g)}; tv = np.cumsum((h + l + c) / 3 * v); cv = np.cumsum(v); R = []; bad = np.zeros(len(f), bool); jump = np.abs(o[f[1:]] / c[f[1:] - 1] - 1) > .15
    for z in np.where(jump)[0]: bad[z + 1:z + 22] = True          # a split or bonus spoils what is measured over earlier days
    B = {int(d[i]): x for i, x in zip(f, bad)}
    for e in E:
        i, s = e["at"], e["s"]; D_ = int(d[i]); x0, x1 = F[D_]; j = i - x0
        if B[D_] or x1 - x0 != S.N or not S.FIRST <= b[i] <= S.LASTIN or not np.isfinite(A[i]) or x0 == 0: continue
        nm = nf.get(D_)
        if nm is None: continue
        O, H, L, K = o[x0:x1], h[x0:x1], l[x0:x1], c[x0:x1]; lv = L[max(0, j - 5):j + 1].min() if s > 0 else H[max(0, j - 5):j + 1].max(); en = O[j + 1] * (1 + s * S.SLIP); p = S.plan(en, lv, s, a[i])
        if not p: continue
        x, y, _ = S.walk(O, H, L, K, j + 1, s, *p); m, q = effort(o[i], h[i], l[i], c[i], a[i - 1], A[i]); r = max(h[i] - l[i], 1e-9); w = tv[i] - (tv[x0 - 1] if x0 else 0); u = cv[i] - (cv[x0 - 1] if x0 else 0); vw = w / u if u > 0 else c[i]
        R.append([D_, s, e["n"] == "BOS", t15[i] * s, t60[i] * s, A[i], C[i], v20[i], (m == "soak") * q * s, (m == "push") * q * s, s * (c[i] - vw) / a[i], 100 * s * (O[0] / c[x0 - 1] - 1), 100 * s * nm[min(j, len(nm) - 1)], j / S.N, 100 * p[1], (S.COST + 2 * S.SLIP) / p[1], ((min(o[i], c[i]) - l[i]) if s > 0 else (h[i] - max(o[i], c[i]))) / r, s * (c[i] - o[i]) / a[i], 100 * s * (c[i] / O[0] - 1), x, y])
    return np.array(R, np.float32).reshape(-1, len(COLS) + 2)
def design(Z):
    """What the learner sees: the readings held within bounds, their squares, and volume and larger trend together."""
    k = lambda n: Z[:, COLS.index(n)].astype(float); lg = lambda x: np.clip(np.log(np.maximum(x, .1)), -1.5, 2) / 1.5; f = np.c_[k("bos"), k("with15"), k("with60"), lg(k("rv")), lg(k("rvday")), lg(k("rv20")), k("soak"), k("push"), np.clip(k("vwap"), -6, 6) / 4, np.clip(k("gap"), -2, 2), np.clip(k("nifty"), -2, 2), 2 * k("bar") - 1, k("risk") - 1, 5 * k("cost") - 1, k("tail"), np.clip(k("body"), -1, 3), np.clip(k("move"), -4, 4) / 2, k("side")]; return np.c_[np.ones(len(f)), f, f[:, 3:6] ** 2, f[:, 8:13] ** 2, f[:, [3]] * f[:, [1, 2, 8, 10, 11, 16]], f[:, [1]] * f[:, [0, 8, 10, 11]], f[:, [17]] * f[:, [1, 3, 9, 10, 16]]]
def march(Z, y, step=21, warm=250, ridge=2000., top=.02):
    """Learn the past, choose next month's cases, look, add, go on: [case numbers chosen, two a day at most]. The first year only teaches."""
    G = design(Z); D_ = np.unique(Z[:, 0]); Y = np.clip(Z[:, y].astype(float), -1.5, 3); P = G.shape[1]; A, b = np.zeros((P, P)), np.zeros(P); out = []
    if len(D_) <= warm + step: return np.zeros(0, int)
    q = Z[:, 0] < D_[warm]; A += G[q].T @ G[q]; b += G[q].T @ Y[q]
    for i in range(warm, len(D_), step):
        w = np.linalg.solve(A + ridge * np.eye(P), b); old = (Z[:, 0] >= D_[max(0, i - 120)]) & (Z[:, 0] < D_[i]); cut = max(0., float(np.quantile(G[old] @ w, 1 - top))); new = np.where((Z[:, 0] >= D_[i]) & (Z[:, 0] <= D_[min(i + step, len(D_)) - 1]))[0]; s = G[new] @ w; k = np.where(s > cut)[0]; c = {}
        for j in k[np.lexsort((-s[k], Z[new[k], COLS.index("bar")], Z[new[k], 0]))]:
            z = Z[new[j], 0]
            if c.get(z, 0) < 2: c[z] = c.get(z, 0) + 1; out.append(new[j])
        A += G[new].T @ G[new]; b += G[new].T @ Y[new]
    return np.array(sorted(out), int)
def judge(Z, cut):
    """The table of the study. cut: first day of the second stretch. Both stretches, both ways out."""
    st = lambda q, y=-2: {k: v for k, v in S.stats(Z[q, y]).items()}; e = Z[:, 0] >= cut; k = lambda n: Z[:, COLS.index(n)]; T = {}
    def add(n, q): T[n] = [st(q & ~e), st(q & e), st(q & ~e, -1), st(q & e, -1)]
    add("सब टूटन", np.ones(len(Z), bool)); rv = k("rv")
    for n, a, b in (("इसी समय की भीड़ 0.7 से कम", 0, .7), ("0.7 से 1.5", .7, 1.5), ("1.5 से 2", 1.5, 2), ("2 से 3", 2, 3), ("3 से ज़्यादा", 3, 1e9)): add(n, (rv >= a) & (rv < b))
    for n, q in (("15 मिनट का ढाँचा साथ", k("with15") > 0), ("15 मिनट का ढाँचा ख़िलाफ़", k("with15") < 0), ("15 और 60 मिनट दोनों साथ", (k("with15") > 0) & (k("with60") > 0)), ("BOS", k("bos") > 0), ("CHoCH", k("bos") == 0), ("बड़ी मात्रा, मज़बूत candle", k("push") > 0), ("बड़ी मात्रा सोखी गई, हमारी तरफ़", k("soak") > 0), ("भीड़ 1.5+, 15 और 60 साथ, VWAP की सही तरफ़", (rv >= 1.5) & (k("with15") > 0) & (k("with60") > 0) & (k("vwap") > 0))): add(n, q)
    R = {}
    for n, y in (("1:2", -2), ("trail", -1)):
        i = march(Z, y); v = Z[i, y]; r = S.stats(v); h = [S.stats(x) for x in np.array_split(v, 2)]; r["halves"] = [x["avg"] for x in h]; Y = {}
        for a, b in zip(Z[i, 0], v): Y.setdefault(dt.date.fromordinal(int(a)).year, []).append(float(b))
        r["years"] = {a: [len(b), round(float(np.mean(b)), 3)] for a, b in sorted(Y.items())}; r["ok"] = bool(r["n"] >= 100 and r["pf"] and r["pf"] >= 1.1 and r["t"] >= 2 and all(x["avg"] and x["avg"] > 0 for x in h)); R[n] = r
    return dict(ver=VER, n=len(Z), days=len(np.unique(Z[:, 0])), a=dt.date.fromordinal(int(Z[:, 0].min())).isoformat(), b=dt.date.fromordinal(int(Z[:, 0].max())).isoformat(), cut=dt.date.fromordinal(int(cut)).isoformat(), T=T, learn=R)
# ---------- the live desk ----------
class Foot:
    def __init__(self, E): self.E = E; self.c = {}; self.lock = threading.Lock(); self.err = None
    def bars(self, s):
        """(candles, open interest or None, expiry, what was read, source). For an index its nearest future from Dhan; without Dhan the index itself, which has no volume worth reading."""
        E = self.E; n = D.now().date(); f = f"FUT:{s}"
        if s in X.IDX and E.dn.on():
            try:
                z = E.dn.futbars(f, n - dt.timedelta(40), n)
                if z and len(z[0]) >= 150: return z[:6], z[6], (E.dn.fut.get(f) or (None,))[0], f"{s} future", "Dhan"
            except Exception as e: self.err = f"future: {type(e).__name__}: {e}"[:120]
        y = X.IDX.get(s) or s + ".NS"
        if E.dn.on():
            try:
                z = E.dn.candles(y, n - dt.timedelta(40), n)
                if z and len(z[0]) >= 150: return z[:6], None, None, "index, बिना मात्रा" if s in X.IDX else "शेयर", "Dhan"
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:120]
        j = D.chart(y, "60d", "5m"); q = j["indicators"]["quote"][0]; L = [z for z in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in z and z[4] > 0]; return [list(z) for z in zip(*L)], None, None, "index, बिना मात्रा" if s in X.IDX else "शेयर", "Yahoo"
    def get(self, s, quick=False):
        """The reading of one name; quick: only what is at hand, for the moment of a trade."""
        k = self.c.get(s); age = 60 if D.nse_open() else 900
        if k and time.time() - k[0] < (240 if quick else age): return k[1]
        if quick: return None
        with self.lock:
            B, oi, ex, of, src = self.bars(s); B = [np.asarray(q, float) for q in B]; b = slot(B[0]); ok = (b >= 0) & (b < S.N) & (B[0] + 300 <= time.time()); B = [q[ok] for q in B]; oi = None if oi is None else np.asarray(oi, float)[ok]
            if s in X.IDX and oi is None: B[5] = np.zeros(len(B[0]))
            q = self.E.Q.c.get(X.IDX.get(s) or s + ".NS"); sp = q["p"] if s in X.IDX and q and abs(q["at"] - B[0][-1]) < 900 else None; r = read(B, oi=oi, spot=sp, exp=ex)
            if r: r.update(s=s, of=of, src=src, tk=time.time())
            self.c[s] = (time.time(), r)
            if len(self.c) > 60: self.c.pop(min(self.c, key=lambda x: self.c[x][0]))
            return r
    def book(self, s, quick=False):
        """The order book's word, from obook.py, with what came, left and came back."""
        E = self.E; o = E.ob.report(s, 1, s in E.H.names) if not quick or self.E.ob.T.looks(self.E.ob.name(s)[0]) else None
        if not o: return 0, "order book अभी पास में नहीं"
        w = o["w"]; F = None
        try: F = MM.flow([z for z in E.ob.T.looks(E.ob.name(s)[0]) if z["bq"][0] > 0 and z["aq"][0] > 0], 3) if o["st"] == "ok" else None
        except Exception: F = None
        if F: a = MM.absorb(F); w += f". हटे order के मुकाबले वापस आए: ख़रीद {F['bid_back']:.1f} गुना, बिक्री {F['ask_back']:.1f} गुना; आकर बिना सौदे हटे {100 * F['flee']:.0f}%" + ("; बिक्री सोखी जा रही है" if a > .2 else "; ख़रीद सोखी जा रही है" if a < -.2 else "") + (". इतने order हट रहे हैं कि दिखती मात्रा पर भरोसा कम करें" if F["flee"] > .6 else "")
        return o["v"] if o["st"] == "ok" else 0, w
    def full(self, s, quick=False):
        r = self.get(s, quick)
        if not r: return None
        v, w = self.book(s, quick); r = dict(r, V=dict(r["V"], bk=v), W=dict(r["W"], bk=w)); a, f, g = total(r); return dict(r, all=[a, f, g], L=[dict(k=k, n=n, j=j, w=r["W"][k], v=r["V"].get(k, 0)) for k, (n, j) in TOOLS.items()], live=D.nse_open() and time.time() - r["at"] < 900)
    def row(self, s, d):
        """For the report under a trade: [name, words, its word for side d]. None when nothing is at hand."""
        try: r = self.full(s, True)
        except Exception as e: self.err = f"row: {type(e).__name__}"; return None
        if not r: return None
        a, f, g = r["all"]; return ["Live Footprint (मात्रा, OI, ढाँचा, order book)", f"{f} एजेंट ऊपर, {g} नीचे; " + r["W"]["rv"], a * (d or 0)]
    def view(self, s): return dict(s=s, r=self.full(s), ev=self.E.s.get("foot"), err=self.err, names=self.E.H.names)
    def health(self): g = self.E.s.get("foot") or {}; return dict(names=len(self.c), err=self.err, study=g.get("n"), ok={k: v["ok"] for k, v in (g.get("learn") or {}).items()})
