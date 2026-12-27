"""The chart room (27 Dec 2026, on the owner's order): before any trade the whole market is read (NIFTY, breadth, new highs and lows, VIX, the share's group and strength), then the chart and the price action of that very share. Seventeen agents, the seven regime tools of regime.py and the four of seven.py, each say what they see, they weigh it together, and only then is the answer yes or no. A purchase needs both: more market agents for it than against it, and a chart on which such purchases paid. The market agents carry no learned weight: weights fitted to 2018-22 looked good on the pooled later years only because of 2023, and in 2024 they chose worse than their own refusals.
`facts` takes every value from finished candles only. Each agent turns its own values into one of three words (for, silent, against). What a word is worth (the setups among them; a chart without one was never in the lessons, so a purchase also needs more agents for it than against it) was learned from every signal of the app's share agents on NSE, 2018-22, dead shares too, and judged on 2023-26 (`room.json`, research/room_2026-12-27). A falling side was never proved there, so for it the plain count of votes decides.
Paper teams must follow the answer. The owner's own trades are shown the same report and he decides. Nothing here can send an order."""
import datetime as dt, json, os, threading, time
import numpy as np
import chartx as X, data as D, quant as Q, regime as G, seven as V7
AG = dict(st=("ढाँचा एजेंट", "ऊँचे-नीचे मोड़, BOS और CHoCH"), tr=("ट्रेंड एजेंट", "20, 50, 200 के औसत और Supertrend"), mo=("मोमेंटम एजेंट", "RSI, MACD, ADX और 21 दिन की चाल"), vo=("Volume एजेंट", "मात्रा और ख़रीद-बिक्री का ज़ोर"), lv=("स्तर एजेंट", "ऊपर की रुकावट और नीचे का सहारा"), zn=("Demand-Supply एजेंट", "बड़े ख़रीदार और बेचने वाले कहाँ हैं"), cp=("Compression एजेंट", "सिकुड़न और उसका टूटना"), ph=("फेज़ एजेंट", "बाज़ार की चाल का चरण"), wk=("हफ़्ते वाला एजेंट", "बड़े समय का चार्ट"), cd=("Price Action एजेंट", "आख़िरी candle, उसका बंद और आकृति"))
MG = dict(nf=("NIFTY एजेंट", "पूरे बाज़ार का ट्रेंड"), br=("चौड़ाई एजेंट", "कितने शेयर मज़बूत हैं"), bd=("बदलाव एजेंट", "मज़बूती 10 दिन में बढ़ी या घटी"), hl=("नए ऊँचे-निचले एजेंट", "साल के नए ऊँचे और नए निचले शेयर"), vx=("VIX एजेंट", "बाज़ार का डर"), se=("Sector एजेंट", "इस शेयर का समूह"), rs=("ताक़त एजेंट", "बाकी शेयरों से मुकाबला"))
IDX = X.IDX; sgn = lambda x, a, b: 1 if x > a else -1 if x < b else 0
def adx(h, l, c, n=14):
    u, d = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0]); p, m = np.where((u > d) & (u > 0), u, 0.), np.where((d > u) & (d > 0), d, 0.); a = np.maximum(Q.wilder(Q.true_range(h, l, c), n), 1e-9); x, y = 100 * Q.wilder(p, n) / a, 100 * Q.wilder(m, n) / a; return Q.wilder(100 * abs(x - y) / np.maximum(x + y, 1e-9), n)[-1], x[-1], y[-1]
def facts(o, h, l, c, v):
    """Every value the agents speak about, on the last finished candle. At least 60 candles."""
    n = len(c); f = Q.features(o, h, l, c, np.maximum(v, 1)); a = f["atr"]; at = float(a[-1]); px = float(c[-1]); S = X.swings(h, l, a); L, E, tr = X.structure(S, c); lo, hi = X.levels(S, at, px); Z = X.zones(o[-260:], h[-260:], l[-260:], c[-260:], a[-260:]); B = X.shapes(S, c, at); k = min(250, n)
    sd = np.array([c[max(0, j - 19):j + 1].std() for j in range(n - k, n)]) / c[-k:]; rg = lambda m, e=n: h[max(0, e - m):e].max() - l[max(0, e - m):e].min(); sq = bool((sd <= sd[-1]).mean() <= .2 and rg(10) < .6 * rg(50)); was = bool((sd[:-1] <= sd[-2]).mean() <= .2 and rg(10, n - 1) < .6 * rg(50, n - 1)); m = np.zeros(n, bool); m[-1] = sq; ph = X.phase(f, m, v); mc = Q.ema(c, 12) - Q.ema(c, 26); hs = mc - Q.ema(mc, 9); ax, dp, dm = adx(h, l, c); d = np.diff(c, prepend=c[0]) > 0; y = v[-20:]; q = 21 if n > 82 else 5; u = (c[1:] / c[:-1] - 1)[-60 - q:-q].std() * q ** .5
    w = max(1, n // 5); g = [c[max(0, n - 5 * (w - i)):n - 5 * (w - i - 1)] for i in range(w)]; wc = np.array([z[-1] for z in g if len(z)]); e1, e2 = Q.ema(wc, 10)[-1], Q.ema(wc, 30)[-1]; rt = (px - float(l[-1])) / max(float(h[-1] - l[-1]), 1e-9)
    return dict(rg=G.look(h, l, c), sv=V7.look(o, h, l, c, v), hl=[float(h[-1]), float(l[-1])], px=px, ch=100 * (px / c[-2] - 1), atr=at, tr=tr, sw=[x["n"] for x in L[-4:]], ev=dict(n=E[-1]["n"], s=E[-1]["s"], p=E[-1]["p"], ago=n - 1 - E[-1]["i"]) if E else None, e20=float(f["e20"][-1]), e50=float(f["e50"][-1]), e200=float(f["e200"][-1]), sup=int(f["st"][-1]), supl=float(f["stl"][-1]), rsi=float(f["rsi"][-1]), macd=float(hs[-1]), macu=bool(hs[-1] > hs[-2]), adx=float(ax), dip=float(dp), dim=float(dm), run=float((c[-1] / c[-1 - q] - 1) / max(u, 1e-9)), rund=q, vr=float(v[-1] / max(np.mean(v[-51:-1]), 1)), ud=float(y[d[-20:]].sum() / max(y[~d[-20:]].sum(), 1)), vol=bool(v.max() > 0), hi=[x["p"] for x in hi], lo=[x["p"] for x in lo], up=(hi[0]["p"] - px) / at if hi else None, dn=(px - lo[0]["p"]) / at if lo else None, dz=next(([z["lo"], z["hi"]] for z in Z if z["s"] > 0), None), sz=next(([z["lo"], z["hi"]] for z in Z if z["s"] < 0), None), sq=sq, brk=(1 if px > h[-11:-1].max() else -1 if px < l[-11:-1].min() else 0) if was else 0, ph=ph, wk=[float(wc[-1]), float(e1), float(e2)], pos=float(rt), body=float((px - o[-1]) / at), pat=[(b["n"], b["s"]) for b in B if b["done"]], yh=float(h[-k:].max()), yl=float(l[-k:].min()), n=n)
def votes(x):
    """What each agent sees, as it is: +1 rising, 0 silent, -1 falling."""
    r = x["ph"]; z = lambda b: b is not None and b[0] - .5 * x["atr"] <= x["px"] <= b[1] + .5 * x["atr"]
    return dict(st=x["tr"] if not x["ev"] or x["ev"]["s"] == x["tr"] else 0, tr=1 if x["px"] > x["e20"] > x["e50"] > x["e200"] and x["sup"] > 0 else -1 if x["px"] < x["e20"] < x["e50"] and x["sup"] < 0 else 0, mo=sgn((x["rsi"] > 55) + (x["macd"] > 0) + (x["run"] > 1) + (x["adx"] > 20 and x["dip"] > x["dim"]) - (x["rsi"] < 45) - (x["macd"] < 0) - (x["run"] < -1) - (x["adx"] > 20 and x["dim"] > x["dip"]), 2, -2), vo=0 if not x["vol"] else sgn(x["ud"], 1.3, .77), lv=1 if (x["up"] is None or x["up"] > 3) and not (x["dn"] is None) else -1 if x["dn"] is None and x["up"] is not None else 1 if x["up"] is None else 0, zn=1 if z(x["dz"]) and not z(x["sz"]) else -1 if z(x["sz"]) and not z(x["dz"]) else 0, cp=x["brk"], ph=1 if r in ("mom", "exup") else -1 if r in ("dn", "dis") else 0, wk=1 if x["wk"][0] > x["wk"][1] > x["wk"][2] else -1 if x["wk"][0] < x["wk"][1] < x["wk"][2] else 0, cd=sgn(x["pos"] + (x["body"] > .3) - (x["body"] < -.3) + sum(s for _, s in x["pat"]), 1.2, -.2))
def market(E, s, vix=None):
    """The whole market on the last finished day, and this share's place in it. None before the day's files have been read."""
    S, f = getattr(E, "S", None), getattr(E, "nf", None)
    if not S or f is None or "C" not in S: return None
    C, U, RS = S["C"], S["U"], S["RS"]; t = C.shape[1] - 1; u = np.where(U[:, t])[0]
    if len(u) < 50: return None
    w = C[u][:, max(0, t - 249):t + 1]; B = S["breadth"]; hi, lo = int((w[:, -1] >= np.nanmax(w, 1)).sum()), int((w[:, -1] <= np.nanmin(w, 1)).sum()); j = E.H.names.index(s) if s in E.H.names else None; sec = SEC.get(s); k = [i for i, n in enumerate(E.H.names) if SEC.get(n) == sec and U[i, t] and np.isfinite(RS[i, t])] if sec else []
    return dict(nf=[float(f[q][-1]) for q in ("c", "e20", "e50", "e200")], br=float(B[t]), br0=float(B[max(0, t - 10)]), hi=hi, lo=lo, n=len(u), vix=vix, sec=sec, sr=float(np.mean(RS[k, t])) if len(k) >= 4 else .5, sn=len(k), rs=float(RS[j, t]) if j is not None and np.isfinite(RS[j, t]) else None)
def mvotes(m):
    c, a, b, d = m["nf"]; return dict(nf=1 if c > b > d and (c > a > b or a > b) else -1 if c < b else 0, br=sgn(m["br"], .55, .40), bd=sgn(m["br"] - m["br0"], .05, -.05), hl=sgn((m["hi"] - m["lo"]) / m["n"], .01, -.005), vx=sgn(-m["vix"][0] / m["vix"][1], -.95, -1.15) if m["vix"] else 0, se=sgn(m["sr"], .55, .45), rs=sgn(.5 if m["rs"] is None else m["rs"], .8, .5))
def mwords(m):
    c, a, b, d = m["nf"]; return dict(nf=f"NIFTY {c:,.0f}; औसत 20: {a:,.0f}, 50: {b:,.0f}, 200: {d:,.0f}", br=f"{100 * m['br']:.0f}% शेयर अपने 50 दिन के औसत से ऊपर", bd=f"10 दिन पहले {100 * m['br0']:.0f}% थे, अब {100 * m['br']:.0f}%", hl=f"{m['n']} शेयरों में {m['hi']} साल के नए ऊँचे पर, {m['lo']} नए निचले पर", vx=f"India VIX {m['vix'][0]:.1f}, साल का बीच का स्तर {m['vix'][1]:.1f}" if m["vix"] else "VIX का इतिहास अभी नहीं आया", se=f"{m['sec']}: इसके {m['sn']} शेयरों की औसत ताक़त 100 में {100 * m['sr']:.0f}" if m["sn"] >= 4 else "समूह का भरोसेमंद डेटा नहीं", rs="यह index या कमोडिटी है, शेयरों से मुकाबला नहीं" if m["rs"] is None else f"6 महीने की चाल में {100 * m['rs']:.0f}% शेयरों से आगे")
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "room.json"))); W, BASE = EV["w"], EV["base"]; SEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sector.json")))
DIPS = {"meanrev", "pullback", "luk", "luk21", "third", "epivot", "DIP", "RSI"}; LONG = dict(move="ऊपर टूटने या तेज़ी की ख़रीद", dip="मज़बूत शेयर की गिरावट पर ख़रीद", day="दिन के अंदर का सौदा", fall="गिरावट का सौदा", flat="दोनों तरफ़ या दायरे का सौदा")
MCX = {"GOLD": "GC=F", "SILVER": "SI=F", "CRUDEOIL": "CL=F", "NATURALGAS": "NG=F", "NATGAS": "NG=F", "COPPER": "HG=F"}
def rs(x): return f"₹{x:,.2f}" if x < 1000 else f"₹{x:,.0f}"
def words(x):
    """Each agent's values in one sentence."""
    e = x["ev"]; up = lambda b, y, z: y if b else z; q = lambda z: f"{rs(z[0])} से {rs(z[1])}"
    return dict(st=(" → ".join(x["sw"]) or "मोड़ अभी नहीं बने") + (f"; आख़िरी टूटन {e['n']} {up(e['s'] > 0, 'ऊपर', 'नीचे')}, {rs(e['p'])} पर, {e['ago']} candle पहले" if e else ""), tr=f"भाव {rs(x['px'])}; औसत 20: {rs(x['e20'])}, 50: {rs(x['e50'])}, 200: {rs(x['e200'])}; Supertrend {up(x['sup'] > 0, 'ऊपर', 'नीचे')} ({rs(x['supl'])})",
        mo=f"RSI {x['rsi']:.0f}; MACD {up(x['macd'] > 0, 'ऊपर', 'नीचे')}, ताक़त {up(x['macu'], 'बढ़ती', 'घटती')}; ADX {x['adx']:.0f} ({up(x['dip'] > x['dim'], 'ख़रीदार', 'बेचने वाले')} आगे); {x['rund']} candle की चाल आम चाल की {x['run']:+.1f} गुना", vo=f"आख़िरी candle में {x['vr']:.1f} गुना मात्रा; 20 candle में चढ़ती candle की मात्रा गिरती candle की {x['ud']:.1f} गुना" if x["vol"] else "इसमें मात्रा का डेटा नहीं आता",
        lv=(f"ऊपर रुकावट {rs(x['hi'][0])}, {x['up']:.1f} ATR दूर" if x["hi"] else "ऊपर कोई जाँची हुई रुकावट नहीं, रास्ता खुला") + "; " + (f"नीचे सहारा {rs(x['lo'][0])}, {x['dn']:.1f} ATR दूर" if x["lo"] else "नीचे जाँचा हुआ सहारा नहीं"), zn="; ".join([f"{t} {q(b)}" for t, b in (("demand", x["dz"]), ("supply", x["sz"])) if b]) or "पास में कोई ताज़ा demand या supply नहीं", cp="अभी सिकुड़न चल रही है, टूटने का इंतज़ार" if x["sq"] and not x["brk"] else f"सिकुड़न {up(x['brk'] > 0, 'ऊपर', 'नीचे')} टूटी" if x["brk"] else "सिकुड़न नहीं है",
        ph=X.PHASE[x["ph"]], wk=(f"दिन के चार्ट पर भाव {rs(x['wk'][0])}; 20 दिन का औसत {rs(x['wk'][1])}, 50 का {rs(x['wk'][2])}" if x.get("big") else f"हफ़्ते का बंद {rs(x['wk'][0])}; 10 हफ़्ते का औसत {rs(x['wk'][1])}, 30 का {rs(x['wk'][2])}"), cd=f"बंद भाव candle के {100 * x['pos']:.0f}% पर, शरीर {x['body']:+.1f} ATR" + ("; पक्की आकृति: " + ", ".join(n for n, _ in x["pat"]) if x["pat"] else ""))
def judge(x, d, k, m=None):
    """The meeting itself. d: side of the trade, k: move, dip, day, fall or flat, m: the market (None for a commodity, which NIFTY does not lead). (yes?, reason, [agent, its word for this trade, what it sees, weight])."""
    v = votes(x); u = mvotes(m) if m else {}; p = None; s = d or 1; A = [[a, y * s if d else 0, y, None] for a, y in (*u.items(), *v.items())]; f, g = [a for a, y, *_ in A if y > 0], [a for a, y, *_ in A if y < 0]
    if k == "flat": return True, "यह सौदा दिशा पर नहीं है, इसलिए एजेंटों ने सिर्फ़ रिपोर्ट दी", A, p
    if k == "dip": ok = v["wk"] > 0; return ok, ("हफ़्ते का ट्रेंड ऊपर है; गिरावट पर ख़रीद में यही एक बात जाँच में काम की निकली" if ok else "हफ़्ते का ट्रेंड ऊपर नहीं है; ऐसी गिरावट पर ख़रीद जाँच में फ़ायदे की नहीं निकली"), A, p
    if k == "move":
        p = BASE + sum(W[a][1 - v[a]] for a in AG); a, b = sum(y > 0 for y in u.values()), sum(y < 0 for y in u.values()); A = [[k_, y, z, round(W[k_][1 - z], 3) if k_ in W else None] for k_, y, z, _ in A]; n = len(f) > len(g); ok = p > 0 and n and (not m or a > b)
        return ok, "; ".join(([f"बाज़ार {'साथ है' if a > b else 'साथ नहीं'} ({a} एजेंट साथ, {b} ख़िलाफ़)"] if m else ["कमोडिटी में NIFTY वाले एजेंट लागू नहीं"]) + [f"चार्ट {'साथ है' if p > 0 else 'साथ नहीं'} (पुराने ऐसे चार्टों पर औसत नतीजा जोखिम का {p:+.2f} गुना)", f"कुल {len(f)} साथ, {len(g)} ख़िलाफ़" + ("" if n else ", साथ वाले ज़्यादा होने चाहिए")]), A, round(p, 3)
    ok = len(f) > len(g); return ok, f"{len(f)} एजेंट साथ, {len(g)} ख़िलाफ़; " + ("साथ वाले ज़्यादा हैं" if ok else "साथ वाले ज़्यादा होने चाहिए"), A, p
class Room:
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.c = {}; self.m = {}; self.told = {}
    # ---------- the chart ----------
    def bars(self, s, tf="D"):
        """Finished candles of a share, an index or a commodity."""
        E = self.E
        if tf != "D":
            r = E.chartx.get(s, tf); b = r["bars"]; b = b[:-1] if D.nse_open() and len(b) > 61 else b; return [np.array([z[i] for z in b], float) for i in range(1, 6)], r["src"]
        if s in E.H.names: return list(E.H.bars(s)[1:]), "NSE"
        y = MCX.get(s.rstrip("M") if s not in MCX else s) or MCX.get(s.replace("MINI", "").replace("PETAL", "").replace("GUINEA", "").replace("MIC", "")) or s
        if y in getattr(E, "comf", {}): f = E.comf[y][1]; return [np.asarray(f[q], float) for q in "ohlcv"], "विश्व बाज़ार"
        z = D.daily(X.IDX.get(y) or (y if y.endswith((".BO", "=F")) or y.startswith("^") else y + ".NS"), "2y"); u = D.last_done(); i = [j for j, q in enumerate(z[0]) if q <= u]; return [np.asarray(q, float)[i] for q in z[1:6]], "Yahoo"
    def read(self, s, tf="D"):
        """The full report of one chart, or None when it cannot be read. Kept while no new candle can have come."""
        key = (s, tf); day = str(self.E.H.days[-1]) if len(self.E.H.days) else ""; k = self.c.get(key); t = time.time()
        if k and k[1] == day and t - k[0] < ((3600 if tf == "D" else 240) if k[2] else 180): return k[2]
        try:
            b, src = self.bars(s, tf); n = min(len(b[3]), 430); r = dict(facts(*(np.asarray(q[-n:], float) for q in b)), src=src, tf=tf, day=day) if n >= 60 else None
        except Exception: r = None
        with self.lock:
            if len(self.c) > 400: self.c = dict(list(self.c.items())[-200:])
            self.c[key] = (t, day, r)
        return r
    def fear(self):
        """India VIX now and its middle value of the past year; read once a day."""
        d = str(D.last_done()); k = self.c.get("vix")
        if k and k[1] == d and (k[2] or time.time() - k[0] < 900): return k[2]
        try: c = D.daily("^INDIAVIX", "2y")[4]; r = [float(c[-1]), float(np.median(c[-250:]))] if len(c) > 200 else None
        except Exception: r = None
        self.c["vix"] = (time.time(), d, r); return r
    def extra(self, s, kind):
        """What has no long past record, so it is told and not counted: open interest, a near event, the world before the opening."""
        E = self.E; R = []
        try:
            z = next((z for z in (getattr(E.arena, "fo", None) or {}).get("F") or [] if z["s"] == s), None)
            if z: R.append(["OI एजेंट", f"फ्यूचर का भाव {z['p']:+.1f}%, OI {z['oi']:+.1f}%: " + (("नई ख़रीद" if z["oi"] > 0 else "पुरानी बिक्री कटी") if z["p"] > 0 else ("नई बिक्री" if z["oi"] > 0 else "पुरानी ख़रीद कटी")) + ". सिर्फ़ सूचना, वोट में नहीं"])
        except Exception: pass
        try:
            w = E.event(s) if s in E.H.names else None; R.append(["घटना एजेंट", (str(w) if w else "नतीजे या बड़ी घटना की कोई पास की तारीख़ नहीं मिली") + ". सिर्फ़ सूचना, वोट में नहीं"])
        except Exception: pass
        try:
            v = E.pm.health(); R += [["दुनिया एजेंट", f"दुनिया के बाज़ारों से NIFTY के {v['lead']:+.2f}% पर खुलने का अनुमान. सिर्फ़ सूचना, वोट में नहीं"]] if v.get("lead") is not None else []
        except Exception: pass
        return R
    # ---------- the meeting ----------
    def inner(self, s, x):
        """The larger chart of a trade inside the day is the daily one."""
        y = self.read(s); return dict(x, big=1, wk=[y["px"], y["e20"], y["e50"]] if y else [x["px"]] * 3, sv=V7.day_levels(x["sv"], *y["hl"], x["atr"]) if y else x["sv"])
    def big(self, s, d, kind, x):
        """The larger timeframes of htf.py for this trade; None when their prices cannot be had, which stops nothing: the day's chart was read already."""
        import htf
        try: h = self.E.htf.read(s) if getattr(self.E, "htf", None) else None; return htf.report(h, d, kind, ((x.get("sv") or {}).get("rr") or {}).get("1" if d >= 0 else "-1")) if h else None
        except Exception: return None
    def seven(self, p):
        """The index engines (decision candle, NIFTY-SENSEX) decide by their own five-year test and write their own report, so the meeting has no veto over them. His order of 27 Dec 2026, 14:59: the seven checks come before every entry, so here they are made for these too and go with the trade; a chart that cannot be read means no trade."""
        s, d = p["sym"], p.get("side") or p.get("dir") or 0; x = self.read(s, "15")
        if not x or not x.get("sv"): raise ValueError(f"{s}: एंट्री से पहले की 7 जाँच पूरी नहीं हुई, इसलिए सौदा नहीं बना")
        x = self.inner(s, x); r = V7.report(x["sv"], votes(x), x, words(x), d, "x"); return dict(p, seven=dict(a=r["a"], b=r["b"], L=[[q["n"], q["w"], q["v"]] for q in r["L"]] + ([["Order Book (live)", o["w"], o["v"]]] if (o := self.E.ob.report(s, d, False) if getattr(self.E, "ob", None) else None) else []) + ([["बाज़ार का वातावरण (10 पैरामीटर)", n["w"], n["v"]]] if (n := self.E.env.report(s, d) if getattr(self.E, "env", None) else None) else []) + ([ft] if (ft := self.E.foot.row(s, d) if getattr(self.E, "foot", None) else None) else []), ob=o and o["sc"], en=n and [n["env"], n["v"], n["conf"]]), htf=(h := self.big(s, d, "x", x)) and dict(n=h["D"]["n"], b=h["D"]["b"], v=h["D"]["b"] * d, a=h["a"], g=h["b"], w=h["D"]["why"]))
    def meet(self, s, d=1, k=None, who=""):
        """Read, hear every agent, decide. None when the chart cannot be read."""
        kind = "day" if k == "day" else "flat" if not d else "fall" if d < 0 else "dip" if k in DIPS or k == "dip" else "move"; x = self.read(s, "15") if kind == "day" else None; x = x or (None if kind == "day" else self.read(s))
        if not x: return None
        if kind == "day": x = self.inner(s, x)
        com = s not in self.E.H.names and s not in X.IDX and not s.endswith(".BO"); m = None if com else market(self.E, s, self.fear())
        if not x or not com and not m: return None
        ok, why, A, p = judge(x, d, kind, m); rg = G.report(x["rg"], d, kind if s in self.E.H.names else "x") if x.get("rg") else None
        if rg: ok, why = ok and rg["ok"], why + "; " + rg["why"]          # his list of 27 Dec 2026: the regime is read before any trade
        w = {**(mwords(m) if m else {}), **words(x)}; sv = V7.report(x["sv"], votes(x), x, w, d, kind if s in self.E.H.names else "x"); ok, why = ok and sv["ok"], why + "; " + sv["why"]          # his seven checks of 27 Dec 2026
        ht = self.big(s, d, kind if s in self.E.H.names else "x", x)          # his order of 27 Dec, 17:24: the larger timeframes too, by the fourteen agents of htf.py
        if ht and not ht["ok"]: ok, why = False, why + "; " + ht["why"]
        ob = self.E.ob.report(s, d, s in self.E.H.names) if getattr(self.E, "ob", None) else None
        if ob and not ob["ok"]: ok, why = False, why + "; " + ob["why"]          # his order of 27 Dec, 16:44: the order book too, where there is one
        en = self.E.env.report(s, d, kind if s in self.E.H.names else "x") if getattr(self.E, "env", None) and not com else None          # his ten parameters of 27 Dec, 17:17: the environment of the market
        if en and not en["ok"]: ok, why = False, why + "; " + en["why"]
        NM = {**MG, **AG}; f, g = [NM[a[0]][0] for a in A if a[1] > 0], [NM[a[0]][0] for a in A if a[1] < 0]; side = "ख़रीद" if d > 0 else "गिरावट" if d < 0 else "बिना दिशा"
        T = [[who or "खोजी", f"{s} में {side} का सौदा सोच रहे हैं। पहले पूरा बाज़ार पढ़ें, फिर इसका चार्ट और price action।"]] + [[NM[a[0]][0], w[a[0]] + (". मेरी राय: " + ("हाँ" if a[1] > 0 else "ना" if a[1] < 0 else "इस पर चुप") if d else "")] for a in A] + ([[z["n"], z["w"] + (". मेरी राय: " + ("हाँ" if z["v"] > 0 else "ना" if z["v"] < 0 else "इस पर चुप") if d else "")] for z in rg["L"]] if rg else []) + [[n, q + (". मेरी राय: " + ("हाँ" if y > 0 else "ना" if y < 0 else "इस पर चुप") if d else "")] for n, q, y in sv["new"]] + ([[n, q + (". मेरी राय: " + ("हाँ" if y > 0 else "ना" if y < 0 else "इस पर चुप") if d else "")] for n, q, y in ht["new"]] if ht else [["HTF मुख्य एजेंट", "महीने-हफ़्ते के लंबे भाव अभी नहीं मिले; इस बार बड़े timeframe की राय नहीं"]]) + ([[ob["n"], ob["w"] + (". मेरी राय: " + ("हाँ" if ob["v"] > 0 else "ना" if ob["v"] < 0 else "इस पर चुप") if d else "")]] if ob else []) + ([["बाज़ार का वातावरण (10 पैरामीटर)", en["w"] + (". मेरी राय: " + ("हाँ" if en["v"] > 0 else "ना" if en["v"] < 0 else "इस पर चुप") if d else "")]] if en else []) + self.extra(s, kind) + ([["आपसी बात", (f"{', '.join(f)} साथ हैं" if f else "कोई साथ नहीं") + "; " + (f"{', '.join(g)} ख़िलाफ़ हैं" if g else "कोई ख़िलाफ़ नहीं")]] if d else []) + [["मुख्य एजेंट", ("हाँ, सौदा ले सकते हैं। " if ok else "ना, यह सौदा नहीं लेंगे। ") + why]]
        return dict(s=s, d=d, k=kind, kn=LONG[kind], ok=bool(ok), why=why, f=len(f), g=len(g), p=p, A=[dict(k=a[0], n=NM[a[0]][0], j=NM[a[0]][1], v=a[1], see=a[2], w=w[a[0]], wt=a[3], mk=a[0] in MG) for a in A], talk=T, x=x, M=m, rg=rg, sv=sv, ob=ob, en=en, ht=ht and dict(D=ht["D"], a=ht["a"], b=ht["b"], ok=ht["ok"], why=ht["why"]), who=who, at=time.time())
    def why(self, s, d, k=None, who=""):
        """The door every paper team passes before a trade: None is yes, otherwise the reason. The report is kept, so the trade carries it."""
        m = self.meet(s, d, k, who); self.m[s] = m; self.keep(s, d, m, who)
        return "बाज़ार या इसका चार्ट पढ़ा नहीं जा सका; पूरी रिपोर्ट के बिना सौदा नहीं" if m is None else None if m["ok"] else "बैठक ने ना कहा: " + m["why"]
    def keep(self, s, d, m, who):
        t = D.now().date().isoformat(); i = f"{t}:{s}:{d}:{m and m['k']}:{m and m['ok']}"
        with self.lock:
            L = self.s.get("room_log") or []
            if any(r["i"] == i for r in L): return
            self.s.set("room_log", ([dict(i=i, s=s, d=d, who=who, at=time.time(), ok=bool(m and m["ok"]), why=m["why"] if m else "चार्ट नहीं पढ़ा जा सका", f=m["f"] if m else 0, g=m["g"] if m else 0, kn=m["kn"] if m else "")] + L)[:60])
    def stamp(self, p, book):
        """The last door, in the store itself: a new trade without a chart report is not written down, whoever asks."""
        if p.get("room"): return self.two(self.seven(p))
        s = p["sym"]; d = p.get("side") or p.get("dir") or (0 if p.get("legs") else 1); m = self.m.get(s)
        if not m or m["d"] != d or time.time() - m["at"] > 900: m = self.meet(s, d, "day" if book in ("DAY", "REAL", "OPT", "OMOM", "PLAY") and d else None)
        if not m: raise ValueError(f"{s} का चार्ट पढ़ा नहीं जा सका, इसलिए सौदा नहीं बना")
        p = dict(p, room=dict(rg=(m.get("rg") or {}).get("g"), sv=[m["sv"]["a"], m["sv"]["b"]] if m.get("sv") else None, ob=[m["ob"]["v"], m["ob"]["sc"], m["ob"]["st"]] if m.get("ob") else None, ht=[m["ht"]["D"]["b"], m["ht"]["D"]["ag"], m["ht"]["a"], m["ht"]["b"]] if m.get("ht") else None, en=[m["en"]["env"], m["en"]["v"], m["en"]["conf"]] if m.get("en") else None, ok=m["ok"], f=m["f"], g=m["g"], why=m["why"], kn=m["kn"], at=m["at"], talk=m["talk"][1:])); self.tell(p, book, m); return self.two(p, m)
    def two(self, p, m=None):
        """The short word of the twenty departments (dept.py) goes with every trade. It informs and never stops one."""
        g = getattr(self.E, "g200", None); return g.stamp(p, m) if g else p
    def tell(self, p, book, m):
        """A word to the owner for a new paper trade: once a name a day, fifteen a day at most."""
        t = D.now().date().isoformat(); q = self.told.setdefault(t, set())
        if book in ("REAL", "MAIN", "LAB") or p["sym"] in q or len(q) >= 15: return
        self.told = {t: q}; q.add(p["sym"]); w = f"बाज़ार और चार्ट पढ़कर एजेंटों ने हाँ कहा: {m['f']} साथ, {m['g']} ख़िलाफ़।" if m["ok"] else "आपका आदेश; चार्ट की बैठक ख़िलाफ़ थी।"
        try: self.E.note(f"Paper सौदा: {p.get('label') or p['sym']}", w + " " + m["why"])
        except Exception: pass
    def view(self, s=None, d=1, k=None):
        return dict(m=self.meet(s, d, k, "आपका सवाल") if s else None, log=(self.s.get("room_log") or [])[:25], ev={**{k: EV[k] for k in ("move", "dip", "years")}, "rg": {"years": G.EV["years"], **{k: {a: G.EV[k][a] for a in ("grade", "before", "after")} for k in ("move", "dip")}}, "sv": {"years": V7.EV["years"], "rr": V7.EV["move"]["rr"]}, "ob": self.E.ob.record() if getattr(self.E, "ob", None) else None, "by": dict(n=len(EV["by"]), bad=sum(v[0]["avg"] < 0 for v in EV["by"].values()))})
