"""Market environment, Department 01 (27 Dec 2026, on the owner's order, from the ten-parameter master class he shared): before any trade, is the market itself for this trade, against it, or is it better to wait?
Ten parameters, one agent each: overall direction, regime, risk-on or risk-off, global mood, GIFT Nifty, Asia, America, India VIX, breadth, sector rotation. Tools the app already had are read, not built again: chartx (swings, levels), regime (ADX, volatility), premarket (GIFT, news themes, futures), rank (breadth).
Then the part the lesson asks for at its end: parameters that repeat each other share one weight (`REDUN`, measured on ten years), signals that contradict each other are named, agreement is measured, and the past record of each environment is shown (`envir.json`, research/envir_2026-12-27).
A score is -1 (falling) to +1 (rising). Every value uses finished sessions only; of the world only sessions that began before the Indian day being judged. Nothing here can send an order."""
import datetime as dt, json, math, os, threading, time, traceback
import numpy as np
import chartx as X, data as D, dates as DT, desk as DK, quant as Q, regime as G
HERE = os.path.dirname(os.path.abspath(__file__))
P = dict(di=("बाज़ार की दिशा एजेंट", "NIFTY और BANK NIFTY किस तरफ़ हैं", "Overall Market Direction"), rg=("बाज़ार की चाल एजेंट", "ट्रेंड, दायरा या उलझी चाल", "Market Regime"), ro=("जोखिम की भूख एजेंट", "पैसा जोखिम ले रहा है या बच रहा है", "Risk-On / Risk-Off"), gl=("दुनिया का मूड एजेंट", "यूरोप, ब्याज, तेल और बड़ी घटनाएँ", "Global Market Sentiment"), gf=("GIFT Nifty एजेंट", "भारत के खुलने का इशारा", "GIFT NIFTY Direction"),
  az=("एशिया एजेंट", "जापान, हांगकांग, चीन, कोरिया, ताइवान", "Asian Market Performance"), us=("अमेरिका एजेंट", "S&P 500, Nasdaq, Dow, Russell और उनके sector", "US Market Performance"), vx=("India VIX एजेंट", "बाज़ार को कितनी हलचल का डर है", "India VIX"), bw=("Market Breadth एजेंट", "तेज़ी या गिरावट में कितने शेयर साथ हैं", "Market Breadth"), se=("Sector Rotation एजेंट", "पैसा किन sector में जा रहा है", "Sectoral Rotation"))
US = ("^GSPC", "^IXIC", "^DJI", "^RUT"); USEC = {"XLK": "Technology", "XLF": "Banking और Finance", "XLE": "Energy", "XLV": "Healthcare", "XLI": "Industrial"}; ASIA = {"^N225": "Nikkei", "^HSI": "Hang Seng", "000001.SS": "Shanghai", "^KS11": "KOSPI", "^TWII": "Taiwan"}; EU = {"^GDAXI": "DAX", "^FTSE": "FTSE", "^FCHI": "CAC"}
OTHER = ("^VIX", "^TNX", "HYG", "LQD", "JPY=X", "CNY=X", "DX-Y.NYB", "GC=F", "BZ=F", "HG=F"); WORLD = (*US, *USEC, *ASIA, *EU, *OTHER)
CYC = {"बैंक और वित्त", "Auto", "Capital Goods", "Metal", "Realty", "Construction", "Power", "Consumer Durables", "Cement"}; DEF = {"FMCG", "Pharma और Healthcare"}
ENV = dict(SB="मज़बूत तेज़ी", WB="कमज़ोर तेज़ी", SR="मज़बूत मंदी", SW="दायरा (Sideways)", HV="तेज़ हलचल या अनिश्चित"); DO = dict(SB="ख़रीद वाले setup खोजें", WB="ख़रीद सावधानी से: कम शेयर साथ हैं", SR="गिरावट वाले setup खोजें", SW="दायरे वाली रणनीति; टूटने का इंतज़ार", HV="जोखिम घटाएँ या रुकें")
EV = json.load(open(os.path.join(HERE, "envir.json"))) if os.path.exists(os.path.join(HERE, "envir.json")) else None
REDUN = (EV or {}).get("w") or {k: 1. for k in P}
th = lambda x, s: float(np.tanh(x / s)); clip = lambda x: float(np.clip(x, -1, 1)); pc = lambda x: f"{x:+.1f}%"; n0 = lambda x: f"{x:,.0f}"
# ---------- the inside of the market, one number a day ----------
def inner(C, U, T, sec):
    """From all liquid shares: advances, declines, year highs and lows, shares above their 20, 50 and 200-day averages, the middle share, large and small, and an index of equal weights for each sector with its turnover. Only past values enter a day."""
    m, n = C.shape; r = np.zeros((m, n)); T = np.nan_to_num(T); O = {k: np.zeros(n) for k in ("ad", "de", "hi", "lo", "a20", "a50", "a200", "mid", "ew", "big", "sml")}; sec = np.array([s or "" for s in sec]); ids = {s: np.where(sec == s)[0] for s in sorted(set(sec)) if s and (sec == s).sum() >= 8}; SI = {s: np.zeros(n) for s in ids}; ST = {s: np.zeros(n) for s in ids}
    with np.errstate(all="ignore"): r[:, 1:] = np.nan_to_num(C[:, 1:] / C[:, :-1] - 1, posinf=0, neginf=0)
    r = np.clip(r, -.2, .2); Z = np.nan_to_num(C); cs = np.cumsum(np.insert(Z, 0, 0, axis=1), 1); ma = {}
    for w in (20, 50, 200): q = np.full((m, n), np.nan); q[:, w - 1:] = (cs[:, w:] - cs[:, :-w]) / w; q[:, w - 1:][np.isnan(C[:, :n - w + 1])] = np.nan; ma[w] = q
    for t in range(1, n):
        u = np.where(U[:, t])[0]
        if len(u) < 50: continue
        x = r[u, t]; O["ad"][t], O["de"][t] = (x > 0).sum(), (x < 0).sum(); O["mid"][t] = np.median(x); O["ew"][t] = x.mean(); w = C[u, max(0, t - 249):t + 1]
        if t >= 120: O["hi"][t], O["lo"][t] = (w[:, -1] >= np.nanmax(w, 1)).sum(), (w[:, -1] <= np.nanmin(w, 1)).sum()
        for k in (20, 50, 200): y = ma[k][u, t]; q = np.isfinite(y); O[f"a{k}"][t] = 100 * (C[u, t][q] > y[q]).mean() if q.any() else 50
        g = np.argsort(-T[u, max(0, t - 60):t].mean(1)); O["big"][t], O["sml"][t] = x[g[:100]].mean(), x[g[len(g) // 2:]].mean()
        for s, j in ids.items():
            y = j[U[j, t]]
            if len(y) >= 4: SI[s][t] = r[y, t].mean(); ST[s][t] = T[y, t].sum()
    O.update(sec=SI, st=ST, n=O["ad"] + O["de"]); return O
# ---------- reading ----------
def upto(w, y, day):
    """Closes of a world market from sessions that began before the Indian day `day`."""
    z = w.get(y)
    if z is None: return None
    i = int(np.searchsorted(z[0], day)); return z[1][:i] if i > 30 and day - z[0][i - 1] <= 7 else None
def mv(c, k): return None if c is None or len(c) <= k else 100 * float(c[-1] / c[-1 - k] - 1)
def zs(c, k):
    """A move of k sessions in units of its own usual size (60 sessions before it)."""
    if c is None or len(c) < 62 + k: return None
    r = np.diff(np.log(c[-62 - k:])); s = r[:-k].std() * k ** .5; return float(r[-k:].sum() / s) if s > 1e-9 else 0.
def mean(L): L = [x for x in L if x is not None]; return float(np.mean(L)) if L else None
def trend1(b):
    """One index: structure, the four averages with their slope, where it closed in the day, the tested levels around it."""
    o, h, l, c = (np.asarray(x, float)[-430:] for x in b); a = Q.wilder(Q.true_range(h, l, c), 14); S = X.swings(h, l, a); L, E, tr = X.structure(S, c); e = {k: Q.ema(c, k) for k in (20, 50, 100, 200)}; px, at = float(c[-1]), float(a[-1]); lo, hi = X.levels(S, at, px)
    ab = {k: bool(px > e[k][-1]) for k in e}; sl = {k: float((e[k][-1] - e[k][-11]) / at) for k in e}; ma = np.mean([(1 if ab[k] else -1) * (1 if (sl[k] > 0) == ab[k] else .5) for k in e]); pos = np.mean([(2 * c[-i] - h[-i] - l[-i]) / max(h[-i] - l[-i], 1e-9) for i in range(1, 6)]); sc = clip(.45 * tr + .4 * ma + .15 * pos)
    i = E[-1] if E else None; near = lambda z, s: None if not z else (z[0]["p"] - px) * s / at; up, dn = near(hi, 1), near(lo, -1); fail = bool(hi and (h[-5:] > hi[0]["p"] - .15 * at).any() and px < hi[0]["p"] - .3 * at)
    rt = None          # a broken support or resistance that price has come back to and held
    if i and len(c) - 1 - i["i"] <= 15: q = i["p"]; k = i["i"] + 1; rt = "retest होकर टिका" if k < len(c) and (l[k:] <= q + .3 * at).any() and i["s"] > 0 and px > q else "नीचे से retest होकर फिर गिरा" if k < len(c) and (h[k:] >= q - .3 * at).any() and i["s"] < 0 and px < q else "retest अभी नहीं"
    return dict(sc=sc, tr=tr, sw=[x["n"] for x in L[-4:]], ab=ab, sl=sl, e={k: float(e[k][-1]) for k in e}, px=px, atr=at, cp=float((c[-1] - l[-1]) / max(h[-1] - l[-1], 1e-9)), up=up, dn=dn, R=hi[0]["p"] if hi else None, S=lo[0]["p"] if lo else None, fail=fail, brk=i and [i["n"], i["s"], len(c) - 1 - i["i"]], rt=rt)
def p_di(F):
    a = trend1(F["nf"]); b = trend1(F["bn"]) if F.get("bn") else None; sc = a["sc"] if not b else .6 * a["sc"] + .4 * b["sc"]; same = b and a["sc"] * b["sc"] > 0; sc = sc if same or not b else sc * .7; q = [k for k in a["ab"] if a["ab"][k]]
    w = [f"NIFTY {n0(a['px'])}: मोड़ {' → '.join(a['sw']) or 'साफ़ नहीं'}; " + ("20, 50, 100, 200 चारों औसत के ऊपर" if len(q) == 4 else "चारों औसत के नीचे" if not q else f"{', '.join(map(str, q))} के औसत के ऊपर, बाकी के नीचे"), "BANK NIFTY " + ("भी इसी तरफ़ है" if same else "उल्टी तरफ़ है, इसलिए दिशा की पुष्टि कमज़ोर") if b else "BANK NIFTY के भाव नहीं आए", f"बंद दिन के दायरे के {100 * a['cp']:.0f}% पर"]
    w += [("ऊपर रुकावट " + n0(a["R"]) + f" ({a['up']:.1f} ATR दूर)" if a["R"] else "ऊपर जाँची हुई रुकावट नहीं") + "; " + ("नीचे सहारा " + n0(a["S"]) + f" ({a['dn']:.1f} ATR दूर)" if a["S"] else "नीचे जाँचा हुआ सहारा नहीं")] + (["रुकावट छूकर बार-बार लौटा"] if a["fail"] else []) + ([f"आख़िरी टूटन {a['brk'][0]} {'ऊपर' if a['brk'][1] > 0 else 'नीचे'}, {a['brk'][2]} दिन पहले" + (f", {a['rt']}" if a["rt"] else "")] if a["brk"] else [])
    return sc, w, dict(nf=round(a["sc"], 2), bn=b and round(b["sc"], 2))
def chop(h, l, c, n=14):
    """Choppiness Index: 100 is a market that goes nowhere, below 38 a straight one."""
    t = Q.true_range(h, l, c)[-n:].sum(); g = h[-n:].max() - l[-n:].min(); return float(100 * math.log10(max(t, 1e-9) / max(g, 1e-9)) / math.log10(n))
def p_rg(F):
    """Not a direction: how the market moves. state: T trend, R range, C choppy, Q squeezed."""
    o, h, l, c = (np.asarray(x, float)[-430:] for x in F["nf"]); s = G.series(h, l, c); ts, db, ax = (float(s[k][-1]) for k in ("ts", "db", "adx")); ch = chop(h, l, c); sd = np.array([c[i - 20:i].std() / c[i - 1] for i in range(max(20, len(c) - 249), len(c) + 1)]); bw = float((sd < sd[-1]).mean()); hh, ll = h[-21:-1].max(), l[-21:-1].min(); don = 1 if c[-1] > hh else -1 if c[-1] < ll else 0; e = Q.ema(c, 20); sl = float((e[-1] - e[-6]) / (s["atp"][-1] * c[-1] / 100))
    x = np.sign(c[-20:] - e[-20:]); cross = int((x[1:] != x[:-1]).sum()); st = "T" if ts >= G.STRONG and ch < 58 else "Q" if bw < .15 else "C" if ch > 58 and cross >= 4 else "R"
    nm = dict(T="ट्रेंड " + ("ऊपर" if db > 0 else "नीचे"), R="दायरा", C="उलझी चाल (choppy)", Q="सिकुड़न (compression)")[st]; use = dict(T="ट्रेंड के साथ breakout, pullback और momentum; stop को पीछे-पीछे चलाएँ", R="दायरे के दोनों सिरे, औसत पर लौटने वाले सौदे, हेज के साथ option बेचना", C="सौदे कम करें या रुकें: नकली breakout और बार-बार stop", Q="टूटने का इंतज़ार, उसी तरफ़ सौदा")[st]
    return None, [f"चाल: {nm}", f"ADX {ax:.0f}, Choppiness {ch:.0f}, ट्रेंड की ताक़त 100 में {ts:.0f}", f"Bollinger चौड़ाई साल के {100 * bw:.0f}% दिनों से ज़्यादा; 20 दिन के औसत की ढाल {sl:+.1f} ATR", f"20 दिन का दायरा {n0(ll)} से {n0(hh)}: " + ("ऊपर टूटा" if don > 0 else "नीचे टूटा" if don < 0 else "अंदर है"), f"इस चाल में काम की रणनीति: {use}"], dict(st=st, nm=nm, use=use, ts=round(ts), ch=round(ch), adx=round(ax), bw=round(100 * bw), don=don, dir=1 if db > 0 else -1)
def ser(I, k): return np.cumprod(1 + I[k])
def p_ro(F):
    """Risk appetite: does money take the riskier side of each pair? Direction of the index itself is left to the first agent."""
    I, w, d = F["in"], F["w"], F["day"]; z = lambda y, k=10: zs(upto(w, y, d), k); sb = 100 * float(ser(I, "sml")[-1] / ser(I, "sml")[-11] - ser(I, "big")[-1] / ser(I, "big")[-11]); cy = [np.cumprod(1 + v) for k, v in I["sec"].items() if k in CYC]; df = [np.cumprod(1 + v) for k, v in I["sec"].items() if k in DEF]; cd = 100 * float(np.mean([x[-1] / x[-11] for x in cy]) - np.mean([x[-1] / x[-11] for x in df])) if cy and df else None
    hy, lq = upto(w, "HYG", d), upto(w, "LQD", d); n = min(len(hy), len(lq)) if hy is not None and lq is not None else 0; cr = zs(hy[-n:] / lq[-n:], 10) if n > 80 else None; vx = F.get("vix"); vz = None if vx is None or len(vx) < 12 else 100 * float(vx[-1] / vx[-11] - 1)
    L = [("छोटे शेयर बनाम बड़े, 10 दिन", th(sb, 2.5), f"{sb:+.1f}%"), ("चक्रीय sector बनाम बचाव वाले", None if cd is None else th(cd, 2.5), None if cd is None else f"{cd:+.1f}%"), ("India VIX, 10 दिन", None if vz is None else -th(vz, 20), None if vz is None else pc(vz)), ("डॉलर index", None if z("DX-Y.NYB") is None else -th(z("DX-Y.NYB"), 1.5), pc(mv(upto(w, "DX-Y.NYB", d), 10) or 0)), ("सोना", None if z("GC=F") is None else -.5 * th(z("GC=F"), 1.5), pc(mv(upto(w, "GC=F", d), 10) or 0)), ("Credit: HYG बनाम LQD", None if cr is None else th(cr, 1.5), f"{cr:+.1f} गुना आम चाल" if cr is not None else None), ("ताँबा", None if z("HG=F") is None else .5 * th(z("HG=F"), 1.5), pc(mv(upto(w, "HG=F", d), 10) or 0))]
    A = [x for x in L if x[1] is not None]; sc = clip(1.3 * float(np.mean([x[1] for x in A]))); nm = "Risk-On" if sc > .2 else "Risk-Off" if sc < -.2 else "बीच में"; f, g = [x[0] for x in A if x[1] > .15], [x[0] for x in A if x[1] < -.15]
    ty = mv(upto(w, "^TNX", d), 10); return sc, [f"माहौल: {nm}", "जोखिम लेने की तरफ़: " + (", ".join(f) or "कोई नहीं"), "बचने की तरफ़: " + (", ".join(g) or "कोई नहीं"), "; ".join(f"{a} {t}" for a, _, t in A)] + ([f"अमेरिकी 10 साल का ब्याज 10 दिन में {pc(ty)}; यह वजह देखकर ही अच्छा या बुरा होता है, इसलिए गिना नहीं"] if ty is not None else []), dict(nm=nm, cov=len(A) / len(L))
def p_us(F):
    w, d = F["w"], F["day"]; g = lambda y: upto(w, y, d); one = mean([zs(g(y), 1) for y in US]); five = mean([zs(g(y), 5) for y in US]); v = g("^VIX")
    if one is None: return None
    vz = 100 * float(v[-1] / v[-2] - 1) if v is not None else 0; sc = clip(.55 * th(one, 1.5) + .3 * th(five or 0, 1.5) - .15 * th(vz, 10)); nm = dict(zip(US, ("S&P 500", "Nasdaq", "Dow", "Russell 2000"))); q = sorted(((mv(g(y), 1), n) for y, n in USEC.items() if g(y) is not None), reverse=True); x = mv(g("^IXIC"), 1); hl = F.get("uspos")
    return sc, ["; ".join(f"{nm[y]} {pc(mv(g(y), 1))}" for y in US if g(y) is not None), f"5 दिन की चाल आम से {five:+.1f} गुना" if five is not None else ""] + ([f"सत्र के {100 * hl:.0f}% पर बंद: " + ("आख़िर तक ख़रीद रही" if hl > .7 else "आख़िर में बिकवाली आई" if hl < .3 else "बीच में बंद")] if hl is not None else []) + ([f"Sector: सबसे ऊपर {q[0][1]} {pc(q[0][0])}, सबसे नीचे {q[-1][1]} {pc(q[-1][0])}"] if q else []) + ([f"अमेरिकी VIX {v[-1]:.1f} ({pc(vz)})"] if v is not None else []) + ([f"Nasdaq {pc(x)}: भारत के IT शेयरों पर असर आ सकता है"] if x is not None and abs(x) > 1.2 else []), dict(cov=1.)
def p_az(F):
    w, d = F["w"], F["day"]; g = lambda y: upto(w, y, d); L = {y: zs(g(y), 1) for y in ASIA}; one, five = mean(L.values()), mean([zs(g(y), 5) for y in ASIA])
    if one is None: return None
    now = F.get("asia") or {}; run = mean([now[y] for y in ASIA if y in now]); sc = clip(.6 * th(one, 1.5) + .4 * th(five or 0, 1.5)); sc = sc if run is None else clip(.5 * sc + .5 * th(run, 1.)); hg = mv(g("HG=F"), 5); jp, cn = mv(g("JPY=X"), 5), mv(g("CNY=X"), 5)
    return sc, ["; ".join(f"{n} {pc(mv(g(y), 1))}" for y, n in ASIA.items() if g(y) is not None)] + (["आज सुबह चालू: " + "; ".join(f"{ASIA[y]} {pc(now[y])}" for y in ASIA if y in now)] if run is not None else []) + ([f"5 दिन में डॉलर के सामने येन {pc(-jp)}, युआन {pc(-cn)}"] if jp is not None and cn is not None else []) + ([f"ताँबा 5 दिन में {pc(hg)}: Metal शेयरों के लिए {'सहारा' if hg > 0 else 'दबाव'}"] if hg is not None and abs(hg) > 2 else []), dict(cov=sum(v is not None for v in L.values()) / 5)
def p_gl(F):
    """What America and Asia do not tell: Europe, fear in the world, oil, interest, and the themes of the news with the market's own answer to them."""
    w, d = F["w"], F["day"]; g = lambda y: upto(w, y, d); eu = mean([zs(g(y), 1) for y in EU]); e5 = mean([zs(g(y), 5) for y in EU]); oil, ty, v = zs(g("BZ=F"), 5), zs(g("^TNX"), 5), g("^VIX")
    if eu is None: return None
    lv = float((v[-250:] < v[-1]).mean()) if v is not None else .5; sc = clip(.35 * th(eu, 1.5) + .3 * th(e5 or 0, 1.5) - .15 * th(oil or 0, 1.5) - .2 * (2 * lv - 1)); T = F.get("themes") or []; hot = [t for t in T if t["st"] < 0]
    sc = clip(sc - .12 * min(2, len(hot))) if T else sc; return sc, ["; ".join(f"{n} {pc(mv(g(y), 1))}" for y, n in EU.items() if g(y) is not None), f"दुनिया का डर (अमेरिकी VIX) साल के {100 * lv:.0f}% दिनों से ज़्यादा", f"Brent तेल 5 दिन में {pc(mv(g('BZ=F'), 5) or 0)}; अमेरिकी ब्याज {pc(mv(g('^TNX'), 5) or 0)}"] + (["ख़बरें: " + "; ".join(f"{t['n']} ({t['c']}), " + ("भाव में दबाव दिखा" if t["st"] < 0 else "भाव में राहत दिखी" if t["st"] > 0 else "भाव पर असर नहीं") for t in T[:5])] if T else ["ख़बरों के विषय अभी नहीं आए"]), dict(hot=[t["n"] for t in hot], cov=1. if T else .8)
def p_gf(F):
    g = F.get("gift")
    if not g or g.get("lead") is None: return None
    x = g["lead"]; sc = th(x, .6); us, az = F.get("_us"), F.get("_az"); c = [n for n, v in (("अमेरिका", us), ("एशिया", az)) if v is not None and abs(v) > .15 and v * x > 0]; q = [n for n, v in (("अमेरिका", us), ("एशिया", az)) if v is not None and abs(v) > .15 and v * x < 0]
    return sc, [f"{g.get('by', 'GIFT Nifty')} के हिसाब से NIFTY {x:+.2f}% पर खुल सकता है" + (f", करीब {g['open']:,}" if g.get("open") else ""), ("बड़ा gap" if abs(x) > .8 else "छोटा gap" if abs(x) > .2 else "लगभग पिछले बंद के पास"), ("साथ: " + ", ".join(c) if c else "कोई पुष्टि नहीं") + ("; ख़िलाफ़: " + ", ".join(q) if q else ""), "यह सिर्फ़ खुलने का इशारा है। पुष्टि भारत के अपने भाव से होगी"], dict(lead=x, cov=1. if g.get("by") == "GIFT Nifty" else .6)
def p_vx(F):
    """Fear. Not a direction: its word is how much risk the day deserves (risk 0 to 1)."""
    v = np.asarray(F["vix"], float); c = np.asarray(F["nf"][3], float); x = float(v[-1]); y = v[-250:]; lv = float((y < x).mean()); d1, d5 = 100 * float(v[-1] / v[-2] - 1), 100 * float(v[-1] / v[-6] - 1); r = np.diff(np.log(c[-21:])); rv = 100 * float(r.std() * 252 ** .5); sp = d1 > 12 or d5 > 25; k = "sp" if sp else "up" if d5 > 8 else "dn" if d5 < -8 else "st"; up5 = 100 * float(c[-1] / c[-6] - 1)
    w = [f"India VIX {x:.1f}, एक दिन में {pc(d1)}, 5 दिन में {pc(d5)}", f"साल के {100 * lv:.0f}% दिनों से ऊपर; NIFTY की असली हलचल {rv:.0f}%, यानी option " + ("महँगे" if x > rv * 1.3 else "सस्ते" if x < rv * .9 else "ठीक भाव पर"), dict(sp="अचानक उछाल: नया सौदा रोककर हालत दोबारा पढ़ें", up="बढ़ रहा है: जोखिम घटाएँ, हेज पर ध्यान", dn="घट रहा है: कम हलचल वाले setup देखें; ख़रीदे option घटते हैं", st="ठहरा हुआ है: बाकी एजेंटों से फ़ैसला")[k]]
    if up5 > 1 and d5 > 8: w.append("NIFTY और VIX दोनों चढ़ रहे हैं: यह शांत तेज़ी नहीं, बड़ी चाल का डर साथ है")
    t = F.get("term")
    if t: w.append(f"पास की expiry का IV {t[0]:.1f}%, दूर वाली का {t[1]:.1f}%: " + ("पास का डर ज़्यादा है" if t[0] > t[1] * 1.03 else "आम हालत"))
    if F.get("evs"): w.append("पास की घटनाएँ: " + F["evs"])
    return None, w, dict(k=k, lv=round(100 * lv), x=round(x, 1), d1=round(d1, 1), d5=round(d5, 1), rv=round(rv, 1), risk=round(min(1., .5 * lv + .5 * sp + .2 * (k == "up")), 2))
def p_bw(F):
    I = F["in"]; c = np.asarray(F.get("nfd", F["nf"])[3], float); ad, de = I["ad"][-1], I["de"][-1]; net = (I["ad"] - I["de"]) / np.maximum(I["n"], 1); al = np.cumsum(net); s5 = float(net[-5:].mean()); nh = float((I["hi"][-5:] - I["lo"][-5:]).sum() / max(I["n"][-5:].sum(), 1)); lv = [float(I[k][-1]) for k in ("a20", "a50", "a200")]; k = min(21, len(al) - 1); up, ua = c[-1] / c[-k] - 1, al[-1] - al[-k]; div = -1 if up > .01 and ua < 0 else 1 if up < -.01 and ua > 0 else 0; gap = 100 * float(ser(I, "ew")[-1] / ser(I, "ew")[-k] - 1 - up)
    sc = clip(.25 * th(s5, .2) + .2 * th(nh, .04) + .4 * (np.mean(lv[:2]) - 50) / 35 + .15 * (lv[2] - 50) / 30 + .2 * div); f = F.get("fo"); w = [f"आख़िरी दिन {ad:.0f} शेयर चढ़े, {de:.0f} गिरे (अनुपात {ad / max(de, 1):.2f}); 5 दिन का औसत {s5:+.2f}", f"साल के नए ऊँचे {I['hi'][-1]:.0f}, नए निचले {I['lo'][-1]:.0f}", f"औसत से ऊपर शेयर: 20 दिन {lv[0]:.0f}%, 50 दिन {lv[1]:.0f}%, 200 दिन {lv[2]:.0f}%", "एक महीने में " + ("NIFTY चढ़ा पर ज़्यादातर शेयर नहीं: तेज़ी कुछ बड़ी कंपनियों की है, breakout झूठा निकल सकता है" if div < 0 else "NIFTY गिरा पर ज़्यादातर शेयर टिके हैं" if div > 0 else "NIFTY और ज़्यादातर शेयर एक तरफ़ हैं") + f" (आम शेयर NIFTY से {gap:+.1f}%)"]
    if f and sum(f.values()): q = (f["LB"] + f["SC"] - f["SB"] - f["LU"]) / sum(f.values()); sc = clip(.85 * sc + .15 * (f["LB"] - f["SB"]) / max(f["LB"] + f["SB"], 1)); w.append(f"F&O: नई ख़रीद {f['LB']}, नई बिक्री {f['SB']}, बिक्री कटी {f['SC']}, ख़रीद कटी {f['LU']}")
    return sc, w, dict(div=div, ad=int(ad), de=int(de), a50=round(lv[1]), cov=1. if f else .9)
def p_se(F):
    """Relative strength of each sector against NIFTY over 5, 20 and 60 days, and whether its turnover comes with it."""
    I = F["in"]; c = np.asarray(F.get("nfd", F["nf"])[3], float); R = []
    for s, r in I["sec"].items():
        x = np.cumprod(1 + r); q = x / c * c[0]; t = I["st"][s]; b = t[-65:-5].mean(); R.append(dict(n=s, r5=100 * float(x[-1] / x[-6] - 1), r20=100 * float(x[-1] / x[-21] - 1), s5=100 * float(q[-1] / q[-6] - 1), s20=100 * float(q[-1] / q[-21] - 1), s60=100 * float(q[-1] / q[-61] - 1), v=float(t[-5:].mean() / b) if b > 0 else 1., cy=1 if s in CYC else -1 if s in DEF else 0))
    if len(R) < 6: return None
    for r in R: r["sc"] = r["s20"] + .5 * r["s5"] + .3 * r["s60"]; r["ph"] = "आगे और तेज़" if r["s20"] > 0 and r["s5"] > 0 else "आगे पर थक रहा" if r["s20"] > 0 else "पीछे पर सुधर रहा" if r["s5"] > 0 else "पीछे और कमज़ोर"
    R.sort(key=lambda r: -r["sc"]); top, low = R[:3], R[-3:]; up = float(np.mean([r["r20"] > 0 for r in R])); lead = float(np.mean([r["cy"] for r in top]) - np.mean([r["cy"] for r in low])) / 2; sc = clip(.7 * (2 * up - 1) + .3 * lead); f = lambda r: f"{r['n']} {r['s20']:+.1f}%" + (", पैसा बढ़ रहा" if r["v"] > 1.15 else "")
    return sc, ["NIFTY से 20 दिन में आगे: " + "; ".join(map(f, top)), "पीछे: " + "; ".join(map(f, low[::-1])), f"{len(R)} में से {round(up * len(R))} sector 20 दिन में ऊपर", "अगुवाई " + ("विकास वाले sector की है" if lead > .3 else "बचाव वाले sector की है: सावधानी का इशारा" if lead < -.3 else "मिली-जुली है"), "एक-दो हफ़्ते की बढ़त से पक्का नहीं कहा जा सकता कि बड़ा पैसा आ गया"], dict(rows=[{k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()} for r in R], top=[r["n"] for r in top], low=[r["n"] for r in low], cov=1.)
FN = dict(di=p_di, rg=p_rg, ro=p_ro, us=p_us, az=p_az, gl=p_gl, gf=p_gf, vx=p_vx, bw=p_bw, se=p_se)
def read(F):
    """All ten on one day. F: nf, bn (o, h, l, c), vix, in (inner), w (world), day (ordinal of the Indian session being judged) and, live only: gift, asia, themes, fo, term, evs, uspos. A parameter that cannot be read is None, never zero."""
    R = {}
    for k in ("di", "rg", "ro", "us", "az", "gl", "gf", "vx", "bw", "se"):
        try: r = FN[k](F)
        except Exception as e: r = None; F.setdefault("_err", {})[k] = f"{type(e).__name__}: {e}"[:80]
        R[k] = dict(sc=None if r[0] is None else round(r[0], 3), w=[x for x in r[1] if x], x=r[2]) if r else None
        if k in ("us", "az"): F["_" + k] = R[k] and R[k]["sc"]
    return R
# ---------- putting them together ----------
DIRS = ("di", "ro", "gl", "gf", "az", "us", "bw", "se")
def weights(rho):
    """Each parameter's share after what it repeats of the others is taken off: 1 over the sum of its correlations."""
    r = np.clip(np.nan_to_num(np.asarray(rho, float)), 0, 1); w = 1 / r.sum(1); return w / w.sum()
def judge(R, W=None):
    """Score, agreement, contradictions, repeated signals and the name of the environment."""
    W = W or REDUN; L = [k for k in DIRS if R.get(k) and R[k]["sc"] is not None]; w = {k: W[k] * (R[k]["x"].get("cov", 1.) or .5) for k in L}; t = sum(w.values()) or 1; s = sum(w[k] * R[k]["sc"] for k in L) / t; ab = sum(w[k] * abs(R[k]["sc"]) for k in L) / t; cov = t / sum(W[k] for k in DIRS); agree = abs(s) / ab if ab > 1e-9 else 0; conf = round(100 * agree * min(1, cov) * min(1, ab / .35)); up, dn = [k for k in L if R[k]["sc"] > .25], [k for k in L if R[k]["sc"] < -.25]
    RHO = (EV or {}).get("rho") or {}; dup = [[a, b, RHO[a][b]] for i, a in enumerate(L) for b in L[i + 1:] if RHO.get(a, {}).get(b, 0) >= .5 and R[a]["sc"] * R[b]["sc"] > .06]; g = lambda k, d=0.: d if not R.get(k) or R[k]["sc"] is None else R[k]["sc"]; di, bw = g("di"), g("bw"); vx, rg = (R[k]["x"] if R.get(k) else {} for k in ("vx", "rg")); st = rg.get("st")
    wild = vx.get("k") == "sp" or vx.get("lv", 0) >= 92 and vx.get("x", 0) > 15; e = "HV" if wild or not R.get("di") or not R.get("bw") else "SB" if di > .3 and bw > .15 else "WB" if di > .3 else "SR" if di < -.3 and bw < -.15 else "HV" if st == "C" and up and dn else "SW"
    con = []
    if di > .3 and bw < -.1: con.append("NIFTY ऊपर, पर ज़्यादातर शेयर कमज़ोर")
    if di < -.3 and bw > .1: con.append("NIFTY नीचे, पर ज़्यादातर शेयर मज़बूत")
    if abs(di) > .3 and g("us") * di < -.08: con.append("अमेरिका भारत की दिशा से उल्टा")
    if abs(g("gf")) > .3 and g("gf") * di < 0: con.append("GIFT Nifty का इशारा भारत के ट्रेंड से उल्टा")
    if di > .3 and g("ro") < -.25: con.append("NIFTY ऊपर, पर पैसा जोखिम से बच रहा है")
    if di > .3 and vx.get("k") in ("up", "sp"): con.append("तेज़ी के साथ VIX भी बढ़ रहा है")
    if st == "C": con.append("चाल उलझी है: इसमें breakout के पीछे भागना नुक़सान देता है")
    return dict(s=round(s, 2), conf=conf, env=e, n=ENV[e], do=DO[e], up=up, dn=dn, dup=dup, con=con, cov=round(100 * min(1, cov)), risk=vx.get("risk"), w={k: round(100 * w[k] / t) for k in L}, st=st)
def side(J, d, buy=False):
    """The environment's word for a trade on side d: 1 with it, -1 against it, 0 neither. buy: a purchase of a share, for which ten years also speak against a weak rise."""
    return 0 if not d else -1 if buy and J["env"] in ("WB", "HV", "SR") else 1 if J["env"] in ("SB", "WB") and d > 0 or J["env"] == "SR" and d < 0 else -1 if J["env"] == "SR" and d > 0 or J["env"] == "SB" and d < 0 or J["env"] == "HV" else 0
def record(e):
    """What followed this environment on ten years of days: {years: numbers}."""
    return (EV or {}).get("env", {}).get(e)
def lots(rows, S, up):
    """ATM volatility of NIFTY options at the nearest expiry at least three days away and at the one about a month later."""
    Z = {}
    for x in rows:
        if x["FinInstrmTp"] == "IDO" and x["TckrSymb"] == "NIFTY": Z.setdefault(x["XpryDt"], {})[float(x["StrkPric"]), 1 if x["OptnTp"] == "CE" else -1] = float(x["ClsPric"] or 0)
    R = []
    for e in sorted(Z):
        q = (dt.date.fromisoformat(e) - up).days
        if q < 3: continue
        K = [k for k, s in Z[e] if s > 0 and (k, -1) in Z[e] and Z[e][k, 1] > 0 and Z[e][k, -1] > 0]
        if not K: continue
        k = min(K, key=lambda k: abs(k - S)); V = [v for v in (DK.iv(Z[e][k, s], S, k, q / 365, s) for s in (1, -1)) if v]
        if len(V) == 2 and abs(k / S - 1) < .01: R.append((q, 50 * sum(V)))
    if len(R) < 2: return None
    b = min(R[1:], key=lambda z: abs(z[0] - R[0][0] - 28)); return [round(R[0][1], 1), round(b[1], 1)]
class Dept:
    """Keeps the reading of the coming (or running) session. The world and GIFT are read again as the pre-market page is; the inside of the market once a day after the closing files."""
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.day = None; self.I = None; self.b = {}; self.w = {}; self.wat = 0; self.term = None; self.uspos = None; self.r = self.s.get("envir"); self.err = {}
    def take(self, k, f, old=None):
        try: r = f(); self.err.pop(k, None); return r
        except Exception as e: self.err[k] = f"{type(e).__name__}: {e}"[:90]; return old
    def daily(self):
        """Once per closing file."""
        E = self.E; H, S = E.H, E.S
        if not H.days or not S or "C" not in S or E.nf is None: raise ValueError("NSE का इतिहास अभी आ रहा है")
        up = H.days[-1]
        if self.day == up and self.I is not None: return
        I = inner(S["C"], S["U"], np.nan_to_num(H.X[5]).astype(float), [E.ctx["sector"].get(s) if E.ctx else None for s in H.names]); b = {"nf": [np.asarray(E.nf[k], float) for k in "ohlc"], "d": list(E.nf["d"])}; b["bn"] = self.take("BANK NIFTY", lambda: [np.asarray(x, float) for x in D.index("^NSEBANK", "NIFTY BANK", up)[1:]]); b["vix"] = self.take("India VIX", lambda: np.asarray(D.index("^INDIAVIX", "INDIA VIX", up)[4], float))
        self.term = self.take("VIX की अलग-अलग expiry", lambda: lots(D.bhav(up, "FO") or [], float(b["nf"][3][-1]), up)); n = len(H.days); have = {d: i for i, d in enumerate(map(DT.num, b["d"]))}; ix = [have.get(d.toordinal()) for d in H.days]
        for i in range(1, n): ix[i] = ix[i - 1] if ix[i] is None else ix[i]
        k0 = next((i for i, x in enumerate(ix) if x is not None), 0); cut = lambda v: v[k0:]; self.I = {k: ({a: cut(q) for a, q in v.items()} if isinstance(v, dict) else cut(v)) for k, v in I.items()}; self.nfin = [x[[i for i in ix[k0:]]] for x in b["nf"]]; self.b, self.day = b, up
    def world(self):
        import concurrent.futures as cf
        def one(y):
            try: z = D.daily(y, "2y"); return y, (np.array([d.toordinal() for d in z[0]]), z[4]), (z[2][-1], z[3][-1], z[4][-1], z[0][-1].toordinal())
            except Exception: return None
        with cf.ThreadPoolExecutor(6) as ex: R = [r for r in ex.map(one, WORLD) if r]
        if len(R) < 12: raise ValueError("दुनिया के भाव नहीं आए")
        self.w.update({y: z for y, z, _ in R}); self.last = {y: q for y, _, q in R}; self.wat = time.time()
    def target(self): n = D.now(); d = n.date(); return d if D.tday(d) and n.time() < dt.time(15, 30) else D.next_day(d)
    def build(self):
        with self.lock:
            self.daily(); day = self.target(); o = day.toordinal()
            if time.time() - self.wat > 850: self.take("दुनिया के बाज़ार", self.world)
            if not self.w: raise ValueError("दुनिया के भाव नहीं आए")
            pm = self.s.get("pm") or {}; pm = pm if pm.get("day") == day.isoformat() else {}; sm = pm.get("sum") or {}; q = getattr(self, "last", {}).get("^GSPC"); live = {}
            for y in ASIA:
                z = self.w.get(y); i = int(np.searchsorted(z[0], o)) if z else 0
                if z and i and i < len(z[0]) and z[0][i] == o: live[y] = 100 * float(z[1][i] / z[1][i - 1] - 1)
            ev = pm.get("events") or {}; F = dict(nf=self.b["nf"], bn=self.b.get("bn"), vix=self.b.get("vix"), w=self.w, day=o, asia=live, themes=pm.get("themes"), term=self.term, uspos=float((q[2] - q[1]) / max(q[0] - q[1], 1e-9)) if q and q[3] < o else None, fo=((pm.get("futures") or {}).get("n")), evs="F&O में नतीजे: " + ", ".join(ev["res"][:6]) if ev.get("res") else None, gift=dict(lead=sm["lead"], by=sm["by"], open=sm.get("open")) if sm.get("lead") is not None else None); F["in"] = self.I
            F["nfd"] = self.nfin; R = read(F)          # nfd: NIFTY on the very days of the share table, for what compares the two
            for k in P: self.err.pop(k, None)
            self.err.update(F.get("_err") or {}); J = judge(R); old = self.r or {}; r = dict(day=day.isoformat(), upto=self.day.isoformat(), at=time.time(), R=R, J=J, rec=record(J["env"])); self.r = r; self.s.set("envir", r)
            if old.get("J") and old["J"]["env"] != J["env"]:
                self.s.log("envir", f"बाज़ार का वातावरण बदला: {old['J']['n']} से {J['n']}")
            L = [x for x in self.s.get("envir_log") or [] if x["d"] != r["day"]]; self.s.set("envir_log", ([dict(d=r["day"], e=J["env"], s=J["s"], c=J["conf"], v={k: R[k] and R[k]["sc"] for k in P})] + L)[:250]); return r
    def now(self):
        """The running session beside the reading: does today agree?"""
        ix = getattr(self.E.arena, "ix", None) or {}
        if not D.nse_open() or not ix.get("rows") or time.time() - ix.get("at", 0) > 900 or not self.r: return None
        z = {x["n"]: x for x in ix["rows"]}; a = z.get("NIFTY 50"); b = z.get("NIFTY 500") or a
        if not a or not b or not b.get("up", 0) + b.get("dn", 0): return None
        sh = b["up"] / (b["up"] + b["dn"]); e = self.r["J"]["env"]; bad = e in ("SB", "WB") and a["ch"] < -.5 and sh < .35 or e == "SR" and a["ch"] > .5 and sh > .65
        return dict(ch=a["ch"], bn=(z.get("NIFTY BANK") or {}).get("ch"), sh=round(100 * sh), bad=bad, w=f"अभी NIFTY {a['ch']:+.1f}%, चढ़ने वाले शेयर {100 * sh:.0f}%" + (". आज का सत्र वातावरण से उल्टा चल रहा है" if bad else ""))
    def report(self, s, d, kind="x"):
        """The word for one trade: with the environment or against it, and the sector of the share. None when nothing has been read for this session."""
        r = self.r
        if not r or time.time() - r["at"] > 5 * 3600 or r["day"] != self.target().isoformat(): return None
        J = r["J"]; buy = kind in ("move", "dip") and d > 0; v = side(J, d, buy); n = self.now(); v = 0 if n and n["bad"] and v > 0 else v; se = (r["R"].get("se") or {}).get("x") or {}; c = self.E.ctx["sector"].get(s) if self.E.ctx else None; z = next((x for x in se.get("rows", []) if x["n"] == c), None)
        return dict(v=v, env=J["env"], n=J["n"], conf=J["conf"], s=J["s"], ok=not (buy and J["env"] in ("WB", "HV") and self.gate()), why=f"बाज़ार का वातावरण: {J['n']}; ऐसे दिनों में शेयर की ख़रीद जाँच में कमज़ोर निकली, और यह रोक आपने चालू की है", w=f"{J['n']}; एजेंटों की सहमति 100 में {J['conf']}. {J['do']}" + (". उलझन: " + "; ".join(J["con"][:2]) if J["con"] else "") + (f". इसका sector {c}: NIFTY से 20 दिन में {z['s20']:+.1f}%, {z['ph']}" if z else "") + (". " + n["w"] if n else ""))
    def run(self):
        time.sleep(150)
        while True:
            try: self.build(); self.E.err.pop("बाज़ार का वातावरण", None); w = 900
            except Exception as e:
                self.E.err["बाज़ार का वातावरण"] = f"{type(e).__name__}: {e}"[:120]; w = 90
                if not isinstance(e, ValueError): traceback.print_exc()
            time.sleep(w)
    def gate(self):
        """The owner's switch: no new purchase of shares by the paper teams in a weak rise or a wild market. Off until he turns it on; the ten agents only advise."""
        return bool(self.s.get("envir_gate"))
    def brief(self): r = self.r; return dict(day=r["day"], n=r["J"]["n"], do=r["J"]["do"], conf=r["J"]["conf"], e=r["J"]["env"]) if r and time.time() - r["at"] < 5 * 3600 else None
    def health(self): r = self.r or {}; return dict(day=r.get("day"), age=round(time.time() - r["at"]) if r.get("at") else None, env=(r.get("J") or {}).get("env"), read=sum(v is not None for v in (r.get("R") or {}).values()), of=len(P), err=self.err)
    def view(self): return dict(r=self.r, gate=self.gate(), now=self.now(), names={k: v for k, v in P.items()}, env=ENV, do=DO, ev={k: EV[k] for k in ("years", "env", "all", "gate") if k in EV} if EV else None, w={k: round(100 * v) for k, v in REDUN.items()}, log=(self.s.get("envir_log") or [])[:20], err=self.err)
