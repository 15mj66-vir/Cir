"""Option department (NIFTY): live chain with every Greek, hedged strategies with payoff and probability, the 50-point gate, and the one hedged algo that passed on real 1-minute prices.
Real NSE bid and ask are used for every paper fill. A position is always two-sided: the hedge is bought or sold in the same moment, so the largest loss is known before entry."""
import datetime as dt, json, math, time, os
import numpy as np
import broker, data as D, intraday as I, risk as RK
LOT, WING, STOP, NEED, MIN, WIDE = 65, 200, 780.0, 50.0, 40.0, 2.0      # units a lot, hedge distance, loss at which the pair is sold (rupees, charges included), expected points, least points, widest bid-ask of both legs together
cdf = lambda x: .5 * (1 + math.erf(x / 2 ** .5)); pdf = lambda x: math.exp(-x * x / 2) / 2.506628
def years(e, n=None):
    n = n or D.now(); return max((dt.datetime.combine(e, dt.time(15, 30), D.IST) - n).total_seconds() / 86400 / 365, 20 / 525600)
def price(S, K, T, v, cp, r=.06):
    d = (math.log(S / K) + (r + v * v / 2) * T) / (v * T ** .5); return cp * (S * cdf(cp * d) - K * math.exp(-r * T) * cdf(cp * (d - v * T ** .5)))
def iv(p, S, K, T, cp):
    if not p or p <= max(0, (S - K) * cp) + .01: return None
    a, b = .01, 3.
    for _ in range(50):
        m = (a + b) / 2
        if price(S, K, T, m, cp) > p: b = m
        else: a = m
    return m if .012 < m < 2.9 else None
def greeks(S, K, T, v, cp, r=.06):
    q = T ** .5; d = (math.log(S / K) + (r + v * v / 2) * T) / (v * q); e = d - v * q; n = pdf(d); D_ = math.exp(-r * T)
    return dict(delta=cdf(d) - (cp < 0), gamma=n / (S * v * q), theta=(-S * n * v / (2 * q) - cp * r * K * D_ * cdf(cp * e)) / 365, vega=S * n * q / 100, rho=cp * K * T * D_ * cdf(cp * e) / 100,
                vanna=-n * e / v / 100, vomma=S * n * q * d * e / v / 10000, charm=-n * (2 * r * T - e * v * q) / (2 * T * v * q) / 365)
M_ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")))["opt"]
STRATS = dict(bull_call=("Bull Call Spread", "ऊपर", [(1, 1, 0), (-1, 1, 1)]), bear_put=("Bear Put Spread", "नीचे", [(1, -1, 0), (-1, -1, -1)]), put_credit=("Bull Put (Credit)", "ऊपर या स्थिर", [(-1, -1, -.5), (1, -1, -1.5)]), call_credit=("Bear Call (Credit)", "नीचे या स्थिर", [(-1, 1, .5), (1, 1, 1.5)]),
              condor=("Iron Condor", "दायरे में", [(-1, 1, 1), (1, 1, 2), (-1, -1, -1), (1, -1, -2)]), fly=("Iron Butterfly", "एक जगह स्थिर", [(-1, 1, 0), (-1, -1, 0), (1, 1, 1.5), (1, -1, -1.5)]), jade=("Hedged Strangle", "बड़ी चाल, दिशा नहीं पता", [(1, 1, .5), (1, -1, -.5), (-1, 1, 1.5), (-1, -1, -1.5)]))
TEST = dict(bull_call="bull_call", bear_put="bear_put", put_credit="put_credit", condor="condor_side", fly="exp_fly")
def payoff(legs, ent, s): return sum(q * max(0., (s - K) * cp) for q, cp, K in legs) - ent
def analyse(legs, px, S, T, v):
    """legs [(quantity, +1 call / -1 put, strike)], px the fill prices: loss, gain, break-evens and the chance of profit at expiry."""
    ent = sum(q * p for (q, _, _), p in zip(legs, px)); ks = sorted({K for _, _, K in legs}); pts = [0.] + ks + [ks[-1] * 3]; P = [payoff(legs, ent, s) for s in pts]; sd = v * T ** .5; g = np.linspace(-4, 4, 801); s = S * np.exp((.06 - v * v / 2) * T + sd * g); w = np.exp(-g * g / 2); w /= w.sum()
    val = np.array([payoff(legs, ent, x) for x in s]); fee = len(legs) * 47.2 / LOT; be = []
    for a, b in zip(s, s[1:]):
        x, y = payoff(legs, ent, a), payoff(legs, ent, b)
        if x * y < 0: be.append(round(float(a - x * (b - a) / (y - x))))
    return dict(ent=ent, loss=(-min(P) + fee) * LOT, gain=(max(P) - fee) * LOT, be=be, pop=round(float(w[val > fee].sum()) * 100), ev=round(float((val * w).sum() - fee) * LOT), curve=[[round(float(x)), round(payoff(legs, ent, float(x)) * LOT)] for x in np.linspace(S * (1 - max(.02, 3 * sd)), S * (1 + max(.02, 3 * sd)), 61)])

class Desk:
    def __init__(self, E): self.E, self.b, self.v, self.err = E, [], None, None
    # ---------- market ----------
    def candles(self): self.b = D.candles(); return self.b
    def today(self):
        """(context from earlier days, today's closed candles, average remaining move after now)"""
        S = I.sessions(self.b); d = D.now().date()
        if not S: return None, [], None
        cur = S[-1][1] if S[-1][0] == d else None; past = [x for x in S if x[0] < d and len(x[1]) >= 66]; cx = I.context(past); k = max(cur) + 1 if cur else 0
        b = I.filled(cur)[:k] if cur else []; R = []
        for _, m in past[-10:]:
            f = I.filled(m)[k:72]
            if f: R.append(max(x[1] for x in f) - min(x[2] for x in f))
        return cx, b, sum(R) / len(R) if R else None
    def gate(self, side, cx, b, rem):
        """Is there room for 50 points? Usual move left today, and distance to yesterday's high or low in the way."""
        c = b[-1][3]; w = [(x - c) * side for x in (cx["ph"], cx["pl"]) if (x - c) * side > 5]; room = min(w) if w else 999.; exp = min(rem or 0, room); return dict(exp=round(exp), usual=round(rem or 0), room=None if room > 900 else round(room), ok=exp >= NEED, least=exp >= MIN)
    def view(self):
        """The option screen: chain near the money with all Greeks, open-interest walls, expected move, strategies and the decision."""
        n = D.now(); X = self.E.O.expiries(True); e = next(x for x in X if x > n.date() or n.time() < dt.time(15, 30)); ch = self.E.O.chain(e, 45); C, S = ch["C"], ch["S"]; ref = dt.datetime.fromtimestamp(ch["at"], D.IST); T = years(e, ref); ks = sorted({k for k, _ in C}); step = 50.; at = min(ks, key=lambda k: abs(k - S)); near = [k for k in ks if abs(k - at) <= 6 * step + 1 and k % step == 0]; rows = []; tot = {1: 0, -1: 0}; ivs = {}
        for (k, cp), x in C.items(): tot[cp] += x["oi"]
        for k in near:
            r = dict(k=k)
            for cp, nm in ((1, "ce"), (-1, "pe")):
                x = C.get((k, cp))
                if not x: continue
                p = (x["bid"] + x["ask"]) / 2 if x["bid"] and x["ask"] else x["p"]; v = iv(p, S, k, T, cp) or (x["iv"] / 100 or None); g = greeks(S, k, T, v, cp) if v else None; ivs[(k, cp)] = v; r[nm] = dict(p=x["p"], bid=x["bid"], ask=x["ask"], oi=round(x["oi"]), ch=round(x["ch"]), v=round(x["v"]), iv=round(v * 100, 1) if v else None, g={a: round(b, 5 if a in ("gamma", "vanna", "charm") else 3) for a, b in g.items()} if g else None)
            rows.append(r)
        a = [ivs.get((at, 1)), ivs.get((at, -1))]; a = [x for x in a if x]; av = sum(a) / len(a) if a else .12; sd = C[(at, 1)]["p"] + C[(at, -1)]["p"] if (at, 1) in C and (at, -1) in C else 0
        pain = min(ks, key=lambda z: sum(x["oi"] * max(0, (z - k) * cp) for (k, cp), x in C.items())); wall = lambda cp: max((k for k, c in C if c == cp and (k - S) * cp >= 0), key=lambda k: C[(k, cp)]["oi"], default=None)
        W = max(100., round(S * av * T ** .5 / 50) * 50.); out = []
        for k, (nm, vw, L) in STRATS.items():
            legs = [(q, cp, at + round(z * W / 50) * 50.) for q, cp, z in L]; Z = [C.get((K, cp)) for _, cp, K in legs]
            if any(not z or not (z["bid"] and z["ask"]) for z in Z): continue
            px = [z["ask"] if q > 0 else z["bid"] for (q, _, _), z in zip(legs, Z)]; r = analyse(legs, px, S, T, av); G = {}
            for q, cp, K in legs:
                v = ivs.get((K, cp)) or iv((C[(K, cp)]["bid"] + C[(K, cp)]["ask"]) / 2, S, K, T, cp) or av
                for a_, b_ in greeks(S, K, T, v, cp).items(): G[a_] = G.get(a_, 0) + q * b_ * LOT
            out.append(dict(k=k, n=nm, view=vw, legs=[dict(q=q, t="CE" if cp > 0 else "PE", k=K, p=p) for (q, cp, K), p in zip(legs, px)], g={a_: round(b_, 3) for a_, b_ in G.items()}, test=TEST.get(k), **{a_: r[a_] for a_ in ("loss", "gain", "be", "pop", "ev", "curve")}))
        self.v = dict(e=e.isoformat(), at=ch["at"], S=S, atm=at, iv=round(av * 100, 1), straddle=round(sd, 1), lo=round(S - sd), hi=round(S + sd), pcr=round(tot[-1] / tot[1], 2) if tot[1] else None, pain=pain, res=wall(1), sup=wall(-1), rows=rows, strats=out, X=[x.isoformat() for x in X[:5]]); return self.v
    def decision(self):
        """Why the algo trades or does not trade now, in words."""
        n = D.now(); X = getattr(self.E.O, "known", []); ex = n.date() in X; nx = next((x for x in X if x > n.date() or x == n.date() and n.time() < dt.time(15, 30)), None); C = []; A = lambda a, b, c: C.append(dict(n=a, ok=b, w=c)); cx, b, rem = self.today() if self.b else (None, [], None); g = None
        A("Expiry का दिन", ex, "आज है" if ex else f"अगली expiry {nx:%d-%m-%Y}" if nx else "तारीख़ नहीं मिली")
        if ex and cx and b and D.nse_open(n):
            s = 1 if b[-1][3] > b[0][0] else -1; g = self.gate(s, cx, b, rem); sig = I.signals(cx, b, True).get("expiry_pullback"); A("Setup: औसत भाव से वापसी", bool(sig), f"{(555 + (sig[0][0] + 1) * 5) // 60}:{(555 + (sig[0][0] + 1) * 5) % 60:02d} पर बना" if sig else "अभी नहीं बना (10:20 से 11:45 के बीच बनता है)"); A(f"{NEED:.0f} पॉइंट की गुंजाइश", g["ok"], f"आम तौर पर बची चाल {g['usual']} पॉइंट" + (f", अगली रुकावट {g['room']} पॉइंट दूर" if g["room"] else ", सामने कोई रुकावट नहीं"))
        else: A("Setup और 50 पॉइंट", False, "Expiry के दिन बाज़ार खुलने पर जाँचा जाता है")
        return dict(checks=C, go=all(c["ok"] for c in C), gate=g, next=nx.isoformat() if nx else None)
    # ---------- the algo ----------
    def tick(self, n):
        P = self.E.s.pos("OPT", "OPEN"); X = getattr(self.E.O, "known", None)
        if X is None or self.E.every("optx", 7200): self.E.O.expiries(True); X = self.E.O.known
        ex = n.date() in X
        if not P and not (ex and dt.time(10, 15) <= n.time() < dt.time(12, 0)): return
        if self.E.every("optc", 45): self.candles()
        for p in P: self.manage(p, n)
        if P or not ex: return
        d = n.date().isoformat(); cx, b, rem = self.today()
        if not cx or len(b) < 13 or self.E.s.get("opt:" + d): return
        S = I.signals(cx, b, True).get("expiry_pullback")
        if not S or not 0 <= len(b) - 1 - S[0][0] <= 1: return
        s = S[0][1]; g = self.gate(s, cx, b, rem); key = "o" + d; lb = "NIFTY " + ("CALL" if s > 0 else "PUT") + " Spread"
        if not g["ok"]: self.E.decide(key, "NIFTY", "छोड़ा", f"सिर्फ़ {g['exp']} पॉइंट की गुंजाइश; कम से कम {NEED:.0f} चाहिए", label=lb); return
        w = (M_["exp_pullback"].get("all") or {}).get("win", 0)
        if self.E.cfg()["pop"] and w <= self.E.cfg()["pop"]: self.E.decide(key, "NIFTY", "छोड़ा", f"यह strategy पुराने रिकॉर्ड में सिर्फ़ {w}% बार जीती; 50% से ज़्यादा ज़रूरी", label=lb); return
        self.enter(n, n.date(), s, g, key, lb)
    def enter(self, n, e, s, g, key, lb):
        ch = self.E.O.chain(e, 10); C = ch["C"]; K = round(ch["S"] / 50) * 50.; legs = [(1, s, K), (-1, s, K + s * WING)]; Z = [C.get((k, cp)) for _, cp, k in legs]; A = self.E.account(); L = RK.limits(); ck = []; ok = lambda a, b, c: ck.append(dict(n=a, ok=bool(b), w=c)); H = RK.halts(A)
        q_ = all(z and z["bid"] > 0 and z["ask"] > 0 for z in Z); px = [Z[0]["ask"], Z[1]["bid"]] if q_ else [0, 0]; ent = px[0] - px[1]; fee = 94.4 + .0024 * LOT * sum(px); full = ent * LOT + fee; wide = sum(z["ask"] - z["bid"] for z in Z) if q_ else 99
        ok("Kill Switch और रोक", not H, H[0] if H else "कोई रोक नहीं"); ok("डेटा ताज़ा", q_ and time.time() - ch["at"] < 240, dt.datetime.fromtimestamp(ch["at"], D.IST).strftime("NSE का भाव %H:%M:%S")); ok("Bid-Ask का फ़र्क", wide <= WIDE, f"दोनों हिस्सों में {wide:.2f} पॉइंट"); ok("हेज", q_ and 2 < ent < WING * .75, f"{K + s * WING:.0f} बेचकर बचाव; सबसे ज़्यादा नुकसान ₹{full:,.0f}")
        rw = self.E.room.why("NIFTY", s, "day", "NIFTY ऑप्शन डेस्क"); ok("चार्ट की बैठक", not rw, rw or "एजेंटों ने चार्ट पढ़कर हाँ कहा"); ok("तय नुकसान", STOP <= L["trade"], f"₹{STOP:,.0f} पर दोनों हिस्से बंद"); ok("खुला जोखिम", RK.open_risk(self.E.open()) + STOP <= L["open"], f"₹{RK.open_risk(self.E.open()):,.0f} पहले से"); ok("दिन और हफ़्ते की सीमा", full <= L["day"] + min(0, A["day"]) and full <= L["week"] + min(0, A["week"]), f"पूरा हेज नुकसान भी ₹{L['day']:,.0f} के अंदर"); ok("नकद", A["cash"] > full, "काफ़ी है"); ok("India VIX", A["vix"] < 30, f"{A['vix']:.1f}"); ok(f"{NEED:.0f} पॉइंट", g["ok"], f"अनुमान {g['exp']} पॉइंट")
        ag = [dict(n="Setup Agent", d="Options", v=1, w="भाव दिन के औसत तक लौटा और उसी दिशा में मुड़ा"), dict(n="50-Point Agent", d="Options", v=min(1, g["exp"] / 150), w=f"आम बची चाल {g['usual']} पॉइंट")]
        if not all(c["ok"] for c in ck): self.E.decide(key, "NIFTY", "VETO", "Risk Guardian: " + "; ".join(f"{c['n']}: {c['w']}" for c in ck if not c["ok"]), ag=ag, checks=ck, label=lb); return
        if (broker.needs_yes() or self.E.cfg()["ask_first"]) and not getattr(self, "yes", False):
            self.E.decide(key, "NIFTY", "मंज़ूरी चाहिए", "सौदे से पहले आपकी हाँ ज़रूरी है", ag=ag, checks=ck, label=lb); self.E.s.set("opt:" + e.isoformat(), -1)
            def go():
                with self.E.lock:
                    self.yes = True
                    try: self.enter(D.now(), e, s, g, key, lb)
                    finally: self.yes = False
                p = self.E.s.pos("OPT", "OPEN"); return bool(p), p[-1]["label"] if p else "जाँच पास नहीं हुई"
            self.E.propose(f"{lb} का सौदा बन रहा है, अधिकतम नुकसान लगभग {STOP:,.0f} रुपये। लूँ?", go); return
        T = years(e, n); vs = [iv((z["bid"] + z["ask"]) / 2, ch["S"], k, T, cp) or .15 for (_, cp, k), z in zip(legs, Z)]
        p = dict(mkt="OPT", sym="NIFTY", label=lb, strat="exp_pullback", sname="Expiry Pullback (हेज)", side=s, legs=legs, px=px, exp=e.isoformat(), ent=ent, val=ent, fees=fee, pnl=-fee, full=full, S0=ch["S"], S=ch["S"], iv=vs, greeks={}, n0=len(self.today()[1]), opened=time.time(), risk=STOP, ag=ag, checks=ck, gate=g, best=0., log=[[time.time(), "एंट्री", round(ent, 2)]], est=False); pid = self.E.s.addpos(p, "OPT", "OPEN"); self.E.s.set("opt:" + e.isoformat(), pid)
        for i, ((q, cp, k), x) in enumerate(zip(legs, px)): self.fill(f"O{pid}E{i}", pid, q, k, cp, x, "हेज" if i else p["sname"])
        self.E.decide(key, "NIFTY", "ENTRY", f"{K:.0f} {'CE' if s > 0 else 'PE'} ख़रीदा, {K + s * WING:.0f} बेचकर हेज; ₹{STOP:,.0f} पर बाहर, पूरा हेज नुकसान ₹{full:,.0f}", ag=ag, checks=ck, label=lb); self.E.s.log("trade", f"{lb}: 1 लॉट @ {ent:.1f}"); self.E.note(f"ऑप्शन ट्रेड: {lb}", f"1 लॉट, ₹{STOP:,.0f} पर बाहर")
    def fill(self, key, pid, q, k, cp, x, why): self.E.s.x("INSERT OR IGNORE INTO orders(key,pid,mkt,sym,side,qty,why,status,filled,value,fees,at,note) VALUES(?,?,'OPT',?,?,?,?,'FILLED',?,?,0,?,'')", key, pid, f"NIFTY {k:.0f} {'CE' if cp > 0 else 'PE'}", q, LOT, why, LOT, LOT * x, time.time())
    def manage(self, p, n):
        e = dt.date.fromisoformat(p["exp"]); px = None; em = self.E.cfg()["emergency"]
        if n.date() > e: self.shut(p, [max(0., (p["S"] - k) * cp) for _, cp, k in p["legs"]], "expiry निकल गई"); return
        if not D.nse_open(n): return
        try:
            ch = self.E.O.chain(e, 12); Z = [ch["C"].get((k, cp)) for _, cp, k in p["legs"]]
            if all(Z) and time.time() - ch["at"] < 300 and Z[0]["bid"] > 0: px = [Z[0]["bid"], Z[1]["ask"] or .05]; p["S"] = ch["S"]; T = years(e, n); p["iv"] = [iv((z["bid"] + (z["ask"] or z["bid"])) / 2, ch["S"], k, T, cp) or v for (_, cp, k), z, v in zip(p["legs"], Z, p["iv"])]; p["est"] = False
        except Exception as x: self.err = type(x).__name__
        if px is None:                                            # chain down: price the pair from the index and the last volatility, so the stop still works
            q = self.E.Q.c.get("^NSEI")
            if not q or time.time() - q["at"] > 600: return
            p["S"] = q["p"]; p["est"] = True; T = years(e, n); m = [price(q["p"], k, T, v, cp) for (_, cp, k), v in zip(p["legs"], p["iv"])]; px = [max(0, m[0] - max(.35, .01 * m[0])), m[1] + max(.35, .01 * m[1])]
        T = years(e, n); p["val"] = px[0] - px[1]; p["pnl"] = (p["val"] - p["ent"]) * LOT - p["fees"]; p["best"] = max(p["best"], p["pnl"]); g = {}
        for (q, cp, k), v in zip(p["legs"], p["iv"]):
            for a, b in greeks(p["S"], k, T, v, cp).items(): g[a] = g.get(a, 0) + q * b * LOT
        p["greeks"] = {a: round(b, 3) for a, b in g.items()}; w = None; _, b, _ = self.today() if self.b else (None, [], None); m0 = p["n0"] * 5
        if em: w = "आपातकालीन बंदी"
        elif p.get("flag"): w = "आपने बंद किया"
        elif p["pnl"] <= -STOP: w = "तय नुकसान पर बाहर"
        elif n.time() >= dt.time(15, 14): w = "दिन पूरा"
        elif b and len(b) > p["n0"]:
            z = I.zone(b, m0, 18, p["side"] > 0)
            if z is not None:
                if z != p.get("zone"): p["zone"] = z; p["log"].append([time.time(), "NIFTY का stop स्तर", round(z, 1)])
                if (b[-1][3] - z) * p["side"] < 0: w = "NIFTY ने " + ("demand" if p["side"] > 0 else "supply") + " zone तोड़ा"
        if w: self.shut(p, px, w)
        else: self.E.s.put(p)
    def shut(self, p, px, w):
        p["val"] = px[0] - px[1]; p["pnl"] = (p["val"] - p["ent"]) * LOT - p["fees"]; p["status"] = "CLOSED"; p["xw"] = w; p["closed"] = time.time(); p["R"] = round(p["pnl"] / STOP, 2); p["moved"] = round((p["S"] - p["S0"]) * p["side"]); p["lesson"] = f"NIFTY {p['moved']:+d} पॉइंट चला"; self.E.s.put(p)
        for i, ((q, cp, k), x) in enumerate(zip(p["legs"], px)): self.fill(f"O{p['id']}X{i}", p["id"], -q, k, cp, x, w)
        self.E.s.log("trade", f"{p['label']} बंद: ₹{p['pnl']:+,.0f}, वजह: {w}"); self.E.note(f"ऑप्शन बंद: ₹{p['pnl']:+,.0f}", w)
