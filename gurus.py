"""Fourteen same-day methods of well-known traders and researchers, written down from their published rules and run on the owner's own data (Dhan, 5-minute candles, five years), each exactly as described and in both directions.
The rules were fixed before the test. 2022-24 chooses, 2025-26 judges; what does not gain in the second part after costs is not traded. Results are in risks (R): 1 is the money at stake."""
import math
import numpy as np
import school as SC
from school import N, OUT, SLIP, COST
G = dict(
  play=("Stocks in Play ORB", "Zarattini, Barbon, Aziz (2024)", "जिस शेयर में पहले 5 मिनट का volume सबसे असामान्य हो, उसमें पहली candle की दिशा में उसका सिरा टूटे तो सौदा; दिन के अंत तक"),
  orb30=("30 मिनट का Opening Range", "Toby Crabel", "पहले 30 मिनट का दायरा टूटे तो उसी तरफ़"),
  nr7=("NR7 के बाद Opening Range", "Toby Crabel", "7 दिन के सबसे छोटे दिन के बाद वाले दिन पहले 30 मिनट का दायरा टूटे"),
  larry=("Volatility Breakout", "Larry Williams", "खुलने के भाव से पिछले दिन की रेंज का आधा पार हो तो उसी तरफ़"),
  oops=("Oops: gap की उल्टी चाल", "Larry Williams", "पिछले दिन के low से नीचे खुले और वापस उस low के ऊपर आए तो ख़रीद; ऊपर उल्टा"),
  soup=("Turtle Soup", "Linda Raschke, Larry Connors", "20 दिन का सिरा टूटकर उसी दिन वापस अंदर आए तो उल्टी तरफ़"),
  noise=("Noise Area momentum", "Zarattini, Aziz, Barbon (2024)", "14 दिन की आम चाल के दायरे से बाहर निकले तो उसी तरफ़; stop दिन के औसत भाव पर चलता है"),
  last=("आख़िरी आधा घंटा", "Gao, Han, Li, Zhou (2018)", "पहले 30 मिनट की दिशा में आख़िरी 30 मिनट का सौदा"),
  ep=("Episodic Pivot", "Kristjan Kullamägi (Qullamaggie)", "4% से बड़ा gap और भारी volume, फिर पहले 15 मिनट का ऊँचा टूटे तो ख़रीद; नीचे उल्टा"),
  pdh=("पिछले दिन का सिरा", "Jesse Livermore का pivotal point", "पिछले दिन का high टूटे और 20 दिन का ट्रेंड ऊपर हो तो ख़रीद; नीचे उल्टा"),
  vwap=("VWAP pullback", "Brian Shannon, Andrew Aziz", "gap और ट्रेंड एक तरफ़, भाव VWAP को छूकर लौटे तो ट्रेंड की तरफ़"),
  acd=("ACD", "Mark Fisher", "पहले 15 मिनट के दायरे से ATR का 10% बाहर आधा समय टिके तो उसी तरफ़"),
  fade=("Gap भरना", "पुराना floor trader तरीका", "ATR के आधे से ज़्यादा gap बिना आगे बढ़े पलटे तो gap की उल्टी तरफ़"),
  lead=("सबसे मज़बूत के साथ", "Mark Minervini, William O'Neil की relative strength", "11 बजे NIFTY से सबसे आगे शेयर ख़रीद, सबसे पीछे बेच; दिन के अंत तक"))
K = list(G); EX = ("दिन के अंत तक", "1:2 लक्ष्य", "साथ चलता stop")
FUT = .0006; VER = 1          # round trip of an index future: tax, fees, brokerage and slippage
def ends(o, h, l, c, v, j, s, st, r, cost, vw=None):
    """One case from candle j's open under three exits: held to the end, 1:2, and a following stop (twelve candles after a gain of one risk, or the day's average price where vw is given). Net of costs."""
    e = o[j] * (1 + s * SLIP); R = e * r; k = cost / r; a, b, q = SC.walk(o, h, l, c, j, s, st, r); a += (COST + SLIP) / r - k; b += (COST + SLIP) / r - k; z = None
    for i in range(j, OUT + 1):
        if ((l[i] if s > 0 else h[i]) - st) * s <= 0: z = min(0., (o[i] - st) * s / R) - 1; break
    if vw is not None:
        tr = st; b = None
        for i in range(j, OUT + 1):
            if ((l[i] if s > 0 else h[i]) - tr) * s <= 0: b = ((o[i] if (o[i] - tr) * s < 0 else tr) - e) * s / R - k; break
            tr = max(tr * s, vw[i] * s) * s if (c[i] - vw[i]) * s > 0 else tr
        if b is None: b = (c[OUT] - e) * s / R - k
    return (z if z is not None else (c[OUT] - e) * s / R) - k, a, b
def day(x, o, h, l, c, v, nm, n=N):
    """[(method, side, closed candle, stop level, rank)] for the candles seen so far (n). rank: which of the day's names comes first."""
    A = x["atr"]; S = {}; m = min(n, N); rv = v[0] / max(x["v0"], 1); g = (o[0] - x["pc"]) / A; cv = np.cumsum(v[:m]); vol = lambda i: cv[i] / max(x["cv"][i], 1); tp = np.cumsum((h + l + c)[:m] / 3 * np.maximum(v[:m], 1)) / np.cumsum(np.maximum(v[:m], 1)); mx, mn = np.maximum.accumulate(h[:m]), np.minimum.accumulate(l[:m])
    def put(k, s, i, st, rk): S.setdefault((k, s), (i, st, float(rk))) if (k, -s) not in S else None          # the first side of the day stands
    for i in range(1, m):
        for s in (1, -1):
            up = s > 0; X = lambda a, b: c[i] > a >= c[i - 1] if up else c[i] < b <= c[i - 1]; atr = lambda f: c[i] - s * f * A
            if i < 36 and (c[0] - o[0]) * s > 0 and X(h[0], l[0]): put("play", s, i, atr(.1), rv)
            if 6 <= i < 48 and X(h[:6].max(), l[:6].min()):
                lv = l[:6].min() if up else h[:6].max(); lv = max(lv * s, atr(.35) * s) * s; put("orb30", s, i, lv, vol(i))
                if x["nr7"]: put("nr7", s, i, lv, vol(i))
            if i < 54 and X(o[0] + .5 * x["pr"], o[0] - .5 * x["pr"]): put("larry", s, i, atr(.35), vol(i))
            if i < 36 and (o[0] < x["pl"] and c[i] > x["pl"] >= c[i - 1] if up else o[0] > x["ph"] and c[i] < x["ph"] <= c[i - 1]): put("oops", s, i, mn[i] if up else mx[i], abs(g))
            if 3 <= i < 60 and (mn[i] < x["l20"] and c[i] > x["l20"] >= c[i - 1] if up else mx[i] > x["h20"] and c[i] < x["h20"] <= c[i - 1]): put("soup", s, i, mn[i] if up else mx[i], vol(i))
            if i >= 5 and i % 6 == 5 and i < 60:
                w = x["sig"][i]; b = max(o[0], x["pc"]) * (1 + w) if up else min(o[0], x["pc"]) * (1 - w)
                if (c[i] - b) * s > 0: put("noise", s, i, atr(.35), abs(c[i] / o[0] - 1) / max(w, 1e-6))
            if 3 <= i < 36 and g * s > 0 and abs(o[0] / x["pc"] - 1) > .04 and vol(i) > 2 and X(h[:3].max(), l[:3].min()): put("ep", s, i, max((l[:3].min() if up else -h[:3].max()), atr(.5) * s) * s, vol(i))
            if i < 54 and x["tr"] == s and X(x["ph"], x["pl"]): put("pdh", s, i, atr(.3), vol(i))
            if 6 <= i < 54 and x["tr"] == s and g * s > 0 and (c[i - 3] - tp[i - 3]) * s > 0 and (l[i] <= tp[i] < c[i] and c[i] > o[i] if up else h[i] >= tp[i] > c[i] and c[i] < o[i]): put("vwap", s, i, (l[i - 2:i + 1].min() if up else h[i - 2:i + 1].max()) - s * .05 * A, vol(i))
            if 5 <= i < 48 and all((c[z] - ((h[:3].max() if up else l[:3].min()) + s * .1 * A)) * s > 0 for z in (i - 2, i - 1, i)): put("acd", s, i, max((l[:3].min() if up else -h[:3].max()), atr(.4) * s) * s, vol(i))
            if 3 <= i < 18 and g * s < -.5 and (c[i] - (h[:3].max() if up else l[:3].min())) * s > 0: put("fade", s, i, mn[i] if up else mx[i], abs(g))
            if i == 20 and (c[i] / x["pc"] - 1 - nm[i]) * s > .005: put("lead", s, i, atr(.4), abs(c[i] / x["pc"] - 1 - nm[i]) * x["pc"] / A)
            if i == 66 and abs(c[5] / x["pc"] - 1) * x["pc"] > .3 * A and (c[5] - x["pc"]) * s > 0: put("last", s, i, atr(.25), abs(c[5] - x["pc"]) / A)
    return S, tp
def ctx(O, H, L, C, V, d):
    x = SC.ctx(O, H, L, C, V, d)
    if x is None or d < 21: return None
    hh, ll, cl = H[d - 20:d].max(1), L[d - 20:d].min(1), C[d - 20:d, -1]; rg = (hh - ll)[-7:]; x.update(h20=hh.max(), l20=ll.min(), nr7=bool(rg[-1] <= rg.min() + 1e-9), pr=hh[-1] - ll[-1], v0=float(V[d - 14:d, 0].mean()), sig=np.abs(C[d - 14:d] / O[d - 14:d, :1] - 1).mean(0), tr=1 if cl[-1] > cl.mean() and cl[-5:].mean() > cl.mean() else -1 if cl[-1] < cl.mean() and cl[-5:].mean() < cl.mean() else 0); return x
def learn(bars, nifty, cost=COST + SLIP):
    """All cases of one name: [day, method, side, end-of-day, 1:2, following stop, candle, risk, rank]."""
    D, O, H, L, C, V = SC.grid(*bars); R = []
    for d in range(21, len(D)):
        nm = nifty.get(int(D[d])); x = ctx(O, H, L, C, V, d)
        if nm is None or x is None or x["atr"] <= 0 or abs(O[d, 0] / x["pc"] - 1) > .2: continue
        o, h, l, c, v = O[d], H[d], L[d], C[d], V[d]; S, tp = day(x, o, h, l, c, v, nm)
        for (k, s), (i, st, rk) in S.items():
            e = o[i + 1] * (1 + s * SLIP); r = (e - st) * s / e
            if r <= 0 or r > .03: continue
            if r < .0025: r = .0025; st = e * (1 - s * r)
            R.append([D[d], K.index(k), s, *ends(o, h, l, c, v, i + 1, s, st, r, cost, tp if k == "noise" else None), i, 100 * r, rk])
    return np.array(R, np.float32).reshape(-1, 9)
SAME = ("play", "lead", "last", "fade")          # their rank is known for all names at one moment; for the others a better name may come later in the day, and that must not be used
def top(X, n=2):
    """The n cases a day a trader could really have taken from one method. Where ranks come at different times, a case must beat the rank that only a few a day reached in the past sixty days, and the first ones are taken."""
    if not len(X): return X
    keep = []; X = X[np.lexsort((-X[:, 8], X[:, 6], X[:, 0]))]; D, a = np.unique(X[:, 0], return_index=True); a = np.r_[a, len(X)]; same = K[int(X[0, 1])] in SAME
    for z in range(len(D)):
        R = np.arange(a[z], a[z + 1])
        if same: R = R[np.argsort(-X[R, 8], kind="stable")]
        else:
            if z < 20: continue
            b = max(0, z - 60); P = X[a[b]:a[z], 8]; want = 2 * n * (z - b)          # the bar lets about twice the wanted number through
            if len(P) > want: R = R[X[R, 8] >= np.partition(P, len(P) - want)[len(P) - want]]
        keep.append(R[:n])
    return X[np.concatenate(keep).astype(int)] if keep else X[:0]
def judge(X, cut=None, top_n=(2, 5)):
    """Every method, side, exit and number a day: chosen on the first part, judged on the second."""
    import datetime as dt
    cut = cut or dt.date(2025, 1, 1).toordinal(); out = []
    for i, k in enumerate(K):
        for s in (0, 1, -1):
            Y = X[(X[:, 1] == i) & ((X[:, 2] == s) if s else True)]
            for n in (0, *top_n):
                Z = top(Y, n) if n else Y
                if not len(Z): continue
                a = Z[:, 0] < cut
                for e in range(3): p, q = SC.stats(Z[a, 3 + e]), SC.stats(Z[~a, 3 + e]); out.append(dict(k=k, side=s, n=n, ex=e, a=p, b=q, pick=bool(p["n"] >= 100 and p["pf"] and p["pf"] >= 1.1 and p["t"] >= 2), ok=bool(p["n"] >= 100 and p["pf"] and p["pf"] >= 1.1 and p["t"] >= 2 and q["n"] >= 50 and q["pf"] and q["pf"] >= 1.1 and q["t"] >= 1)))
    return out
def table(R, J):
    """One row a method: the choice that was best in the first part, with what it did afterwards. Shares and the two indices apart."""
    out = []
    for L, ix in ((R, None), ([r for r in J if r["idx"] == "NIFTY"], "NIFTY"), ([r for r in J if r["idx"] == "BANKNIFTY"], "BANKNIFTY")):
        for k in K:
            Z = [r for r in L if r["k"] == k and r["a"]["n"] >= (100 if ix is None else 30)]
            if Z: r = max(Z, key=lambda r: r["a"]["t"] or -9); out.append(dict(k=k, idx=ix, side=r["side"], top=r["n"], ex=r["ex"], a=r["a"], b=r["b"], ok=r["ok"]))
    return out
