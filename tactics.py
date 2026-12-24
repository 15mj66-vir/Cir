"""Share tactics from the owner's 1,457 screenshots of 24 Dec 2026: Martin Luk (first pullback, episodic pivot, leader clusters), Tito Adhikary (three-pillar VCP) and the V6/V13 filters (range volatility, breadth thrust, market state).
Every rule was written here before the test was run and not changed after it. A signal at bar t uses bars up to t; the entry is the next open. The test (`research/tactics_2026-12-24`) and the app call these same functions.
Result: eight rules at once and two more (`retest`, `third`) in a second round written before it ran, a third round of five needed t above 3 and none passed; in the first two the bar was t above 2.5, Profit Factor 1.2 or more, better than each of five random pickers and than plain momentum. One rule passed (`mstate`); its lead over plain momentum (+0.27R against +0.22R) is small and could be chance."""
import numpy as np, quant as Q
from guests import fresh, rmax
NAMES = dict(luk="पहला Pullback + AVWAP (Martin Luk)", luk21="पहला Pullback, 21 EMA पर बाहर", epivot="Episodic Pivot की वापसी", pillar="तीन खंभे वाला VCP (Tito)", leader="लीडर समूह स्कैन", yzvol="Volatility सिकुड़न (Yang-Zhang)", thrust="Breadth Thrust के साथ मोमेंटम", mstate="Market State के साथ मोमेंटम", retest="Breakout Retest", third="पहला Pullback, आधा 3R पर बेचना", router="Adaptive Strategy Selection (V19)", quiet="शांत बाज़ार में Compression Breakout", liqx="Liquidity Expansion Breakout", rangex="Range Expansion", closer="Closing Range की मज़बूती")
WHAT = dict(luk="9, 21 और 50 EMA ऊपर की ओर; तेज़ी के बाद पहली गिरावट EMA तक आकर भाव पिछले दिन का ऊँचा और Anchored VWAP वापस ले", luk21="वही एंट्री, पर 21 EMA के नीचे बंद होते ही बाहर", epivot="5% से बड़े gap और तीन गुना volume के बाद 4 सत्र के भीतर भाव उसी दिन के AVWAP तक लौटे, टिके और पिछले दिन का ऊँचा तोड़े", pillar="शेयर, उसका सेक्टर और पूरा बाज़ार तीनों मज़बूत हों तभी VCP breakout", leader="एक महीने के सबसे तेज़ 5% शेयर, जिनके सेक्टर से कम से कम 3 शेयर ऊपर के 10% में हों", yzvol="gap समेत नापी गई volatility अपने 6 महीने के स्तर की 60% रह जाए और 20 दिन का ऊँचा टूटे", thrust="मोमेंटम तभी जब McClellan Oscillator शून्य से ऊपर हो", mstate="मोमेंटम तभी जब बाज़ार की हालत तेज़ी वाली और टिकाऊ हो", retest="55 दिन का ऊँचा टूटने के 3 से 12 दिन बाद भाव उसी स्तर तक लौटे, टिके और पिछले दिन का ऊँचा तोड़े", third="Martin Luk वाली एंट्री; आधा माल 3R पर बेचें, बाकी trailing stop पर", router="बाज़ार की हालत देखकर रणनीति चुने: तेज़ी में मोमेंटम, दायरे में mean reversion, मंदी या तनाव में कोई सौदा नहीं", quiet="बाज़ार शांत दायरे में हो और सिकुड़ा हुआ शेयर 20 दिन का ऊँचा तोड़े", liqx="20 दिन का कारोबार अपने 120 दिन के औसत से डेढ़ गुना हो और 55 दिन का ऊँचा टूटे", rangex="दिन का दायरा सामान्य से दोगुना, बंद सबसे ऊपर के चौथाई में और 20 दिन का नया ऊँचा", closer="लगातार 3 दिन बंद भाव दिन के ऊपरी चौथाई में, ऊपर की ओर ट्रेंड में")
def yz(o, h, l, c, n):
    """Yang-Zhang volatility per day: overnight, open-to-close and Rogers-Satchell parts."""
    p = np.r_[o[0], c[:-1]]; a, b = np.log(o / p), np.log(c / o); u, d = np.log(h / o), np.log(l / o); rs = u * (u - b) + d * (d - b); k = .34 / (1.34 + (n + 1) / (n - 1)); return np.sqrt(np.maximum(Q.roll_std(a, n) ** 2 + k * Q.roll_std(b, n) ** 2 + (1 - k) * Q.sma(rs, n), 0))
def avwap(h, l, c, v, anchor):
    """Volume-weighted price from the anchor bar to each bar; anchor[i] is a bar index at or before i, or -1."""
    x = np.cumsum((h + l + c) / 3 * v); w = np.cumsum(v); i = np.arange(len(c)); a = np.maximum(anchor, 0); x0, w0 = np.where(a > 0, x[a - 1], 0.), np.where(a > 0, w[a - 1], 0.)
    with np.errstate(all="ignore"): return np.where((anchor >= 0) & (anchor <= i), (x - x0) / np.maximum(w - w0, 1e-9), np.nan)
def last_low(l, n):
    """Index of the lowest low among the last n bars."""
    y = np.full(len(l), -1)
    if len(l) >= n: y[n - 1:] = np.arange(len(l) - n + 1) + np.lib.stride_tricks.sliding_window_view(l, n).argmin(1)
    return y
def mcclellan(net):
    """Oscillator and summation of (advances - declines) / traded shares."""
    x = np.nan_to_num(net) * 1000; o = Q.ema(x, 19) - Q.ema(x, 39); return o, np.cumsum(o)
def states(c, vol):
    """Five market states per day from the index: 0 quiet range, 1 restless range, 2 up trend, 3 down trend, 4 stress. Uses past values only."""
    n = len(c); e50, e200 = Q.ema(c, 50), Q.ema(c, 200); m = np.full(n, np.nan); s = np.zeros(n, int); med = np.full(n, np.nan); hi = np.full(n, np.nan)
    if n > 20: m[20:] = c[20:] / c[:-20] - 1
    v = np.nan_to_num(vol, nan=np.nanmedian(vol))
    if n >= 250: w = np.lib.stride_tricks.sliding_window_view(v, 250); med[249:] = np.median(w, 1); hi[249:] = np.quantile(w, .95, axis=1)
    med = np.where(np.isfinite(med), med, np.median(v[:250])); hi = np.where(np.isfinite(hi), hi, np.quantile(v[:250], .95)); m = np.nan_to_num(m)
    s[v > med] = 1; s[(m > .01) & (c > e50) & (c > e200)] = 2; s[(m < -.01) & (c < e50)] = 3; s[(v >= hi) & (m < 0)] = 4; return s
def market(C, U, RS, sector, idx=None):
    """Whole-market facts per share and day that the rules need. sector: list of names, one per share. idx: NIFTY (o, h, l, c) on the same days, or None for the equal-weight market."""
    m, n = C.shape; r = np.zeros((m, n))
    with np.errstate(all="ignore"): r[:, 1:] = np.nan_to_num(C[:, 1:] / C[:, :-1] - 1, posinf=0, neginf=0); g = np.full((m, n), np.nan); g[:, 22:] = C[:, 22:] / C[:, :-22] - 1
    G = np.zeros((m, n), np.float32); K = np.zeros((m, n), np.int16); SR = np.full((m, n), .5, np.float32); sec = np.array([s or "" for s in sector]); ids = {s: np.where(sec == s)[0] for s in set(sec) if s}; net = np.zeros(n); mk = np.zeros(n)
    for t in range(1, n):
        u = np.where(U[:, t])[0]
        if len(u) < 50: continue
        net[t] = np.sign(r[u, t]).mean(); mk[t] = np.clip(r[u, t], -.2, .2).mean(); x = g[u, t]; ok = np.isfinite(x); q = np.zeros(len(u)); q[ok] = np.argsort(np.argsort(x[ok])) / max(1, ok.sum() - 1); G[u, t] = q
    for s, j in ids.items():
        K[j] = ((G[j] >= .9) & U[j]).sum(0); x = np.where(U[j] & np.isfinite(RS[j]), RS[j], np.nan); k = np.isfinite(x).sum(0); SR[j] = np.where(k >= 4, np.nansum(x, 0) / np.maximum(k, 1), .5)
    lv = np.cumprod(1 + mk); osc, tot = mcclellan(net); vol = Q.roll_std(mk, 20) if idx is None else yz(*idx, 20); st = states(lv if idx is None else idx[3], vol); return dict(G=G, K=K, SR=SR, osc=osc, summ=tot, net=net, mk=mk, st=st, vol=vol)
def signals(f, rs, g, k, sr, br, osc, st):
    """f: features of one share; the rest are its market facts on the same bars."""
    o, h, l, c, v = (f[x] for x in "ohlcv"); e9, e21, e50 = Q.ema(c, 9), Q.ema(c, 21), f["e50"]; up = lambda x, n=5: x > Q.shift(x, n); n = len(c); S = {}
    with np.errstate(invalid="ignore"):
        new = (c > f["hh20"]) & (Q.shift(c) <= Q.shift(f["hh20"])); lead = rmax((c > f["hh20"]) * 1., 12) > 0; touch = l <= e9 * 1.003; low3 = rmax(touch * 1., 3) > 0; early = Q.shift(rmax((l <= e21) * 1., 12), 3) > 0; av = avwap(h, l, c, v, last_low(l, 60))
        S["luk"] = fresh((e9 > e21) & (e21 > e50) & up(e9) & up(e21) & up(e50) & (rs >= .8) & lead & low3 & ~early & (c > e9) & (c > Q.shift(h)) & (f["cpos"] > .6) & (c > av)); S["luk21"] = S["luk"].copy(); S["third"] = S["luk"].copy()
        gap = (o > Q.shift(c) * 1.05) & (f["vr"] > 3) & (c > .98 * o); a = np.full(n, -1); last = -9; ep = np.zeros(n, bool)
        for i in range(n):
            if gap[i]: last = i
            elif 0 < i - last <= 4: a[i] = last
        w = avwap(h, l, c, v, a); back = l <= np.fmax(w, e9) * 1.01; ep = (a >= 0) & (rmax(back * 1., 3) > 0) & (c > w) & (c > Q.shift(h)) & (c > f["e200"]); S["epivot"] = fresh(ep)
        S["pillar"] = Q.signals(f)["vcp"] & (rs >= .7) & (sr >= .55) & (br > .5)
        S["leader"] = fresh((g >= .95) & (k >= 3) & (c > f["e200"]) & new & (f["cpos"] > .6))
        y = yz(o, h, l, c, 20); S["yzvol"] = fresh((Q.shift(y) < .6 * Q.shift(Q.sma(np.nan_to_num(y), 126))) & new & (c > f["e200"]) & (f["cpos"] > .6))
        hh = Q.shift(rmax(h, 55)); lv = np.full(n, np.nan); at = -99; z = np.nan
        for i in range(n):
            if c[i] > hh[i] and i - at > 12: at, z = i, hh[i]
            elif 3 <= i - at <= 12: lv[i] = z
        S["retest"] = fresh((rmax((l <= lv * 1.01) * 1., 3) > 0) & (c > lv) & (c > Q.shift(h)) & (f["cpos"] > .6) & (c > f["e200"]))
        mo = Q.signals(f)["momentum"]; S["thrust"] = mo & (osc > 0); S["mstate"] = mo & (st == 2)
        q = Q.signals(f); tr = np.maximum(h, Q.shift(c)) - np.minimum(l, Q.shift(c)); w = Q.roll_std(c, 20) / Q.sma(c, 20); tv = np.nan_to_num(c * v); up_ = (c > f["e50"]) & (f["e50"] > f["e200"])
        S["router"] = (mo & (st == 2)) | (q["meanrev"] & (st <= 1)); S["quiet"] = fresh((Q.shift(w) < .7 * Q.shift(Q.sma(np.nan_to_num(w), 120))) & new & (st == 0) & (c > f["e200"]))
        S["liqx"] = q["break55"] & (Q.sma(tv, 20) > 1.5 * Q.sma(tv, 120)); S["rangex"] = fresh((tr > 2 * Q.shift(f["atr"])) & (f["cpos"] > .75) & (c > f["hh20"]) & (c > f["e200"]))
        hi = (f["cpos"] > .75) * 1.; S["closer"] = fresh((Q.sma(hi, 3) > .99) & up_ & (rs >= .7))
    return S

# ---------- the test's result and the agent that joined ----------
JOIN = dict(mstate=dict(n=386, win=38, r=.27, pf=1.50, y="2018–26", rk=.15))
ALL = [["mstate", 386, .27, 1.50, 2.83, .15, 1], ["closer", 522, .21, 1.34, 2.15, -.12, 0], ["router", 644, .16, 1.24, 1.67, -.09, 0], ["rangex", 517, .08, 1.15, 1.18, -.13, 0], ["liqx", 502, .06, 1.11, .81, -.01, 0], ["quiet", 182, -.10, .87, -.57, -.32, 0], ["pillar", 60, .36, 1.60, 1.22, .23, 0], ["thrust", 463, .16, 1.27, 1.84, -.04, 0], ["retest", 546, .18, 1.30, 2.22, .15, 0], ["luk", 486, .14, 1.22, 1.51, -.02, 0], ["leader", 488, .10, 1.18, 1.34, .06, 0], ["yzvol", 233, .06, 1.09, .45, -.23, 0], ["third", 486, .10, 1.17, 1.31, -.08, 0], ["epivot", 280, .03, 1.05, .25, -.08, 0], ["luk21", 743, .02, 1.05, .43, -.07, 0]]
WHY = dict(closer="2024 से घाटे में और भरोसे का स्तर कम", router="हालत देखकर रणनीति बदलना सादे मोमेंटम से कमज़ोर निकला", rangex="random चुनाव से थोड़ा ही बेहतर, 2024 से घाटे में", liqx="random चुनाव जैसा", quiet="घाटे में", retest="नतीजा अच्छा और 2024 के बाद भी फ़ायदे में, पर भरोसे का स्तर शर्त (2.5) से कम", third="आधा 3R पर बेचने से नतीजा सुधरा नहीं", mstate="चारों शर्तें पूरी; पर सादे मोमेंटम (+0.22R) से बढ़त छोटी है", pillar="8 साल में सिर्फ़ 60 सौदे, भरोसे के लिए कम", thrust="2024 से घाटे में", luk="भरोसे का स्तर कम, 2024 से घाटे में", leader="PF और भरोसे का स्तर शर्त से कम", yzvol="random चुनाव जैसा, 2024 से घाटे में", epivot="random चुनाव जैसा", luk21="जल्दी निकलने से नतीजा और कमज़ोर")
def table(): return dict(a="जून 2018", b="दिसंबर 2026", rows=[dict(n=NAMES[k], trades=n, avg=r, pf=pf, t=t, recent=rk, **{'pass': bool(p)}, why=WHY[k], what=WHAT[k]) for k, n, r, pf, t, rk, p in ALL])
def rows(S, H, sector=None):
    """Signals of the rule that joined, in the ranker's row form; the score is far below zero so no ML rule takes them for its own."""
    N = {s: j for j, s in enumerate(H.names)}; M = S.get("mk") or market(S["C"], S["U"], S["RS"], [(sector or {}).get(s) for s in H.names]); S["mk"] = M; out = []
    for s, f in S["feats"].items():
        j, ix = N[s], f["ix"]; x = Q.signals(f)["momentum"] & (M["st"][ix] == 2)
        for i in np.where(x)[0]:
            if S["U"][j, ix[i]]: out.append(dict(s=s, k="mstate", t=int(ix[i]), i=int(i), score=float(np.nan_to_num(S["RS"][j, ix[i]], nan=.5)) - 100, c=float(f["c"][i]), a=float(f["atr"][i]), why="मोमेंटम + बाज़ार की हालत: तेज़ी वाली"))
    return out
