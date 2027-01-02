"""The algo department (28 Dec 2026, the owner's order), in two parts.
Greeks: the 135 rows of his list (algor.py), the 15 calculation engines, the 7 department engines and the Master Selector on top. Markets: 26 price setups (algom.py) on indices, F&O shares and commodities, each with its future and its hedged option.
How it runs by itself: every evening the closing files are measured; next day at 15:05 each rule whose condition stands takes its trade at the live bid and ask; every five minutes each open trade is priced, and it is left at once when its limit is reached or the state it stands on turns over (algor.against).
Whose money: every rule trades in a practice book of one lot, counted apart. The paper account is used only for a rule that passed its test or that the owner switched on, and then inside his limits (5,000 rupees a trade, 1.5% a day, his list of markets). Of the 135 rows none passed (algo_ev.json), and the screen says so. Paper only: this file can send no order."""
import datetime as dt, json, math, os, threading, time, traceback
import numpy as np
import data as D, bsefo as BF, algog as G, algor as AR, algom as M, council as CO
HERE = os.path.dirname(os.path.abspath(__file__)); EV = json.load(open(os.path.join(HERE, "algo_ev.json"))); IXN = dict(NIFTY="NIFTY 50", SENSEX="SENSEX", BANKNIFTY="BANK NIFTY", FINNIFTY="FIN NIFTY", MIDCPNIFTY="MIDCAP NIFTY"); LOT = dict(NIFTY=65, BANKNIFTY=30, FINNIFTY=60, MIDCPNIFTY=120, SENSEX=20)
STK = "RELIANCE HDFCBANK ICICIBANK INFY TCS SBIN AXISBANK KOTAKBANK LT ITC BHARTIARTL BAJFINANCE HINDUNILVR MARUTI SUNPHARMA TATASTEEL HCLTECH M&M NTPC TITAN ASIANPAINT ULTRACEMCO WIPRO ADANIENT JSWSTEEL HINDALCO POWERGRID ONGC COALINDIA TECHM".split()          # the names of the test
RUN = ("NIFTY", "SENSEX"); START, CAP, DAY = 1e6, 5000., .015; YS = dict(NIFTY="^NSEI", SENSEX="^BSESN", BANKNIFTY="^NSEBANK"); MCX = dict(zip(("GC=F", "SI=F", "CL=F", "NG=F"), ("Gold", "Silver", "Crude Oil", "Natural Gas")))
rs = lambda x: f"₹{abs(x):,.0f}"; sgn = lambda x: 1 if x > 0 else -1 if x < 0 else 0
def clean(x):
    if isinstance(x, dict): return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [clean(v) for v in x]
    if isinstance(x, np.generic): x = x.item()
    return None if isinstance(x, float) and not math.isfinite(x) else x
def cost(L, px, S, lot, ix=True): return sum(23.6 / lot + (.0011 * p if l["cp"] else .0003 * p + .0001 * S) * abs(l["q"]) for l, p in zip(L, px))          # brokerage and taxes of one side; the spread is in the bid and ask themselves
def words(L): return ", ".join((f"{l['K']:,.0f} {'CALL' if l['cp'] > 0 else 'PUT'}" if l["cp"] else "Future") + f" {'ख़रीदें' if l['q'] > 0 else 'बेचें'}" + (f" ×{abs(l['q']):.1f}" if abs(abs(l["q"]) - 1) > .01 else "") + (" (अगला महीना)" if l["f"] else "") for l in L)
class Algo:
    BOOK, BK2 = "ALGO", "ALGO2"
    def __init__(self, E, folder):
        self.E, self.s, self.f = E, E.s, os.path.join(folder, "algo_hist.npz"); self.lock = threading.RLock(); self.H = {}; self.C = {}; self.raw = {}; self.lots = {}; self.day = {}; self.err = {}; self.lv = {}; self.w = {}; self.st_ = {}; self.vc = {}; self.mk = None; self.at = 0; self.done = {}
        for p in (os.path.join(HERE, "algo_hist.npz"), self.f):
            try:
                z = np.load(p)
                for k in z:
                    if k[:2] == "d_" and (k[2:] not in self.H or z[k][-1] > self.H[k[2:]][0][-1]): self.H[k[2:]] = (z[k], z["x_" + k[2:]])
            except (OSError, ValueError, KeyError): pass
    # ---------- every evening: the closing files ----------
    def read(self, d):
        """The day's contracts of every F&O name: {name: {expiry: (strikes, sides, prices, open interest, contracts)}}, future prices, price of the name, lots."""
        Z, F, S, L = {}, {}, {}, {}; f = lambda x: float(x or 0)
        R = D.bhav(d, "FO")
        if not R: return None
        for r in R:
            s, e, t = r["TckrSymb"].strip(), dt.date.fromisoformat(r["XpryDt"]), (r["OptnTp"] or "").strip(); c = f(r["ClsPric"]); S[s] = f(r["UndrlygPric"]) or S.get(s, 0)
            if t not in ("CE", "PE"): F.setdefault(s, {})[e] = c if f(r["TtlTradgVol"]) > 0 else 0; L[s] = L.get(s) or int(f(r["NewBrdLotQty"])); continue
            if c > 0 and (f(r["TtlTradgVol"]) > 0 or f(r["OpnIntrst"]) > 0): Z.setdefault(s, {}).setdefault(e, []).append((f(r["StrkPric"]), 1 if t == "CE" else -1, c, f(r["OpnIntrst"]), f(r["TtlTradgVol"])))
        try:
            x = BF.day(d, 1)
            if x and x[0] == d and "SENSEX" in x[1]:
                z = x[1]["SENSEX"]; S["SENSEX"] = z["S"]; F["SENSEX"] = {dt.date.fromisoformat(e): v[0] if v[2] else 0 for e, v in z["F"].items()}; Z["SENSEX"] = {dt.date.fromisoformat(e): [(k, cp, v[0], v[1], v[3]) for (k, cp), v in q["C"].items() if v[0] > 0 and (v[1] or v[3])] for e, q in z["exp"].items()}; L["SENSEX"] = next((q["lot"] for q in z["exp"].values() if q["lot"]), 20)
        except Exception as e: self.err["BSE"] = type(e).__name__
        return Z, F, S, L
    def chains(self, s, d, Z, F, S):
        o = {}
        for e, r in sorted(Z.get(s, {}).items()):
            if e <= d or len(r) < 10 or len(o) > 6: continue
            a = np.array(r, float); c = G.Chain(S[s], (e - d).days / 365, *a.T, F=F.get(s, {}).get(e) or None)
            if c.ok: c.e = e; c.mon = e in F.get(s, {}); o[e] = c
        return o
    @staticmethod
    def exps(C, d):
        """near (3 days or more), the month's contract (12 or more), the month after it, and the week's (4 to 9): as in the test."""
        al = sorted(e for e in C if e > d); mo = [e for e in al if C[e].mon]; m = next((e for e in mo if (e - d).days >= 12), mo[-1] if mo else None); return next((e for e in al if (e - d).days >= 3), None), m, next((e for e in mo if m and e > m), None), next((e for e in al if 4 <= (e - d).days <= 9), None)
    def evening(self):
        """Days that are missing are measured one by one; the last file stays in memory for the screen and tomorrow's decisions."""
        end = D.last_done(); new = "NIFTY" not in self.H          # the stored history is missing: it is built again from the exchanges' own files instead of the department standing still
        if new:
            for s in [*IXN, *STK]: self.H.setdefault(s, (np.zeros(0, np.int32), np.zeros((len(G.KEYS), 0), np.float32)))
        last = end - dt.timedelta(450) if new else dt.date.fromordinal(int(self.H["NIFTY"][0][-1])); W = [last + dt.timedelta(i) for i in range(1, (end - last).days + 1)]; W = [d for d in W if D.tday(d)][-320 if new else -25:] or ([end] if not self.C else [])
        for d in W:
            x = self.read(d)
            if not x: continue
            Z, F, S, L = x; C = {s: self.chains(s, d, Z, F, S) for s in self.H if s in Z}
            for s, c in C.items():
                if not c: continue
                n, m, f, _ = self.exps(c, d); a = c.get(m) or c.get(n)
                if not a: continue
                self.day[s] = d; dd, X = self.H[s]; o = d.toordinal()
                if not len(dd) or o > dd[-1]: self.H[s] = (np.r_[dd, o][-320:], np.c_[X, np.array(G.measure(c.get(n), a, c.get(f)), np.float32)][:, -320:])
            self.C, self.raw, self.lots = C, (Z, F, S, d), L; self.st_ = {}; self.vc = {}
        self.H = {s: v for s, v in self.H.items() if len(v[0])}
        if W and self.f and self.H: t = self.f + ".tmp.npz"; np.savez_compressed(t, **{k: v for s, (a, b) in self.H.items() for k, v in (("d_" + s, a), ("x_" + s, b))}); os.replace(t, self.f)
        self.markets(); self.at = time.time()
    def chain0(self, s):
        """Yesterday's chains of any F&O name, also one without a measured history."""
        if s in self.C: return self.C[s]
        if self.raw and s in self.raw[0]: self.C[s] = self.chains(s, self.raw[3], *self.raw[:3])
        return self.C.get(s) or {}
    def state(self, s, S=None):
        """(state of the last finished day, or with the price of now as one more day; the arrays)."""
        dd, X = self.H[s]; Q = X.astype(float)
        if S: Q = np.c_[Q, np.r_[S, Q[1:, -1]]]; dd = np.r_[dd, dd[-1] + 1]
        H = dict(zip(G.KEYS, Q)); p = H["S"]; f = np.ones(len(p))
        for i in range(1, len(p)):
            if not .82 < p[i] / p[i - 1] < 1.22: f[:i] *= p[i] / p[i - 1]
        H["S"], H["flip"] = p * f, H["flip"] * f; T = G.states(H); w = EV["w"]["ix" if s in IXN else "st"]; w = w[max(w)]; return G.Z(T, -1, rate=self.rate(), **G.learned(w, G.feats(T)[-1])), T
    def rate(self):
        r = self.s.get("repo_dir"); return r if r is not None else G.rate(D.now().date())
    def zed(self, s):
        if s not in self.st_: self.st_[s] = self.state(s)
        return self.st_[s]
    @staticmethod
    def reg(z): return f"{int(z.tr)},{int(z.ivr > .5)},{int(z.comp > 0)}"
    @staticmethod
    def regn(z): return dict([(1, "ऊपर का ट्रेंड"), (-1, "नीचे का ट्रेंड"), (0, "साफ़ ट्रेंड नहीं")])[int(z.tr)] + (", IV साल के ऊपरी आधे में" if z.ivr > .5 else ", IV साल के निचले आधे में") + (", दायरा सिकुड़ा हुआ" if z.comp > 0 else "")
    # ---------- live prices ----------
    def live(self, s, e, age=45):
        k = self.lv.get((s, e))
        if k and time.time() - k.got < age: return k
        if self.E.dh.on(): S, C = self.E.dh.fullchain(s, e)
        else:
            if s == "SENSEX": raise ValueError("SENSEX का live option भाव Dhan जुड़ने पर ही मिलता है")
            j = D.fresh_chain(D.nse("option-chain-v3", type="Indices" if s in IXN else "Equity", symbol=s, expiry=f"{e:%d-%b-%Y}")["records"]); S = float(j["underlyingValue"]); C = {(float(y["strikePrice"]), cp): dict(p=float(y["lastPrice"] or 0), bid=float(y.get("buyPrice1") or 0), ask=float(y.get("sellPrice1") or 0), oi=float(y["openInterest"] or 0), v=float(y["totalTradedVolume"] or 0)) for r in j["data"] for t, cp in (("CE", 1), ("PE", -1)) for y in [r.get(t)] if y and y.get("strikePrice")}
        n = D.now().replace(tzinfo=None); T = max((dt.datetime.combine(e, dt.time(15, 30)) - n).total_seconds() / 86400 / 365, 1e-4); K = sorted(C); mid = lambda x: (x["bid"] + x["ask"]) / 2 if x["bid"] > 0 and x["ask"] > 0 and x["ask"] < 1.4 * x["bid"] + 3 else 0
        c = G.Chain(S, T, [k[0] for k in K], [k[1] for k in K], [mid(C[k]) or C[k]["p"] for k in K], [C[k].get("oi", 0) for k in K], [max(C[k].get("v", 0), 1 if mid(C[k]) else 0) for k in K])
        if not c.ok: raise ValueError("option के भाव अधूरे हैं")
        c.e, c.got, c.Q = e, time.time(), C; self.lv = {a: b for a, b in self.lv.items() if time.time() - b.got < 900}; self.lv[s, e] = c; return c
    def quote(self, c, l, q):
        """What this leg costs now for quantity q: the ask when buying, the bid when selling. None when nobody quotes it at a fair spread."""
        if not l["cp"]: return c.F
        x = c.Q.get((l["K"], l["cp"]))
        if not x or not x["ask"] or not x["bid"] and q < 0: return None
        if x["bid"] and x["ask"] - x["bid"] > max(.12 * x["ask"], .0002 * c.S): return None
        return x["ask"] if q > 0 else x["bid"]
    # ---------- the rules ----------
    def fire(self, s, r, z, C, d):
        """(side, structure in usual moves, expiry, far expiry) of a rule that wants to trade, or why not."""
        n, m, f, w = self.exps(C, d); e = w if r["ten"] == "w" else m
        if not e or e not in C: return "इस नाम में साप्ताहिक expiry नहीं है" if r["ten"] == "w" else "इस expiry के भाव नहीं"
        try: g = r["gate"](z, C[e])
        except (ValueError, ZeroDivisionError): g = None
        if g is None: return "शर्त अभी पूरी नहीं"
        L = r["st"](z, g, C[e]); return (g, L, e, f) if L else "फ़ायदे वाला कोई ढाँचा नहीं मिला"
    def build(self, r, x, C, live=False, cap=None):
        """Contracts, prices, limits and Greeks of a wish. C: {expiry: chain}."""
        g, L, e, f = x; c, fr = C.get(e), C.get(f) if f else None; L = G.place(L, c, fr) if c else None
        if not L: return None
        if all(l["f"] for l in L if l["cp"]) and any(l["f"] for l in L): c, e, fr = fr, f, None; L = [dict(l, f=0) for l in L]
        if cap: L = G.narrow(L, c, fr, cap)
        if not L: return None
        if live:
            for l in L:
                p = self.quote(fr if l["f"] else c, l, l["q"])
                if p is None: return None
                l["p"] = p
        far = fr if any(l["f"] for l in L) else None; ml, mg, be, gx, y = G.limits(L, c, far); m = np.abs(np.log(gx / c.F)) < 2.5 * c.atm * c.T ** .5; rk = ml if ml is not None else -float(y[m].min()); sd = c.atm * c.T ** .5; t = np.linspace(-3, 3, 121); q = G.n_(t); q = q / q.sum(); Y = np.interp(c.F * np.exp(t * sd - sd * sd / 2), gx, y)
        return dict(L=L, e=e, ef=f if far else None, c=c, fr=far, ml=rk, lim=ml is not None, mg=mg, be=[round(b, 1) for b in be], pop=round(100 * float(q @ (Y > 0))), g=G.book(L, c, far), prem=max(sum(l["q"] * l["p"] for l in L if l["cp"]), .3 * rk), rr=round(mg / rk, 1) if mg and rk > 0 else None, cur=[[round(float(a)), round(float(b), 1)] for a, b in zip(gx[m][::6], y[m][::6])]) if rk > 0 else None
    def on(self, no): v = (self.s.get("algo_on") or {}).get(str(no)); return bool(v)
    def turn(self, no, v):
        no = int(no)
        if no not in AR.A or AR.A[no]["kind"] != "algo": raise ValueError("इस algo का अपना सौदा नहीं होता")
        self.s.set("algo_on", {**(self.s.get("algo_on") or {}), str(no): bool(v)}); self.vc = {}; self.s.log("owner", f"Algo {no}, {AR.A[no]['n']}: " + ("Paper खाते से चालू" if v else "अब सिर्फ़ अभ्यास में"))
    def off(self): return bool(self.s.get("algo_off"))
    def P(self, st="OPEN", b=None): return self.s.pos(b or self.BOOK, st)
    def real(self, st): return [p for p in self.P(st) if not p.get("watch")]
    def eq(self): return START + sum(p["pnl"] for p in self.real("CLOSED")) + sum(p.get("pnl", 0) for p in self.real("OPEN"))
    def passed(self, no, s): r = EV["cap"].get(str(no)); return bool(r and r["ok"])
    def guard(self, no, s, d, ml, lot, spread=True):
        """The Risk Guardian of this department: [(rule, kept, words)]. One broken rule and the paper account takes nothing."""
        day = D.now().date().isoformat(); T = [p for p in self.real("OPEN") + self.real("CLOSED") if p.get("day") == day or p.get("xd") == day]; lost = sum(p.get("pnl", 0) for p in T if p["status"] == "CLOSED"); opp = next((t for t, y, v in CO.held(self.E) if y == s and v * d < 0), None); o = self.E.outside(s); h = self.E.halted(); R = ml * lot
        return [("Kill Switch और बाज़ार", not h, h or "चालू"), ("आपकी बाज़ार सूची", not o, o or f"{IXN.get(s, s)} की इजाज़त है"), ("एक सौदे का नुकसान", R <= CAP, f"{rs(R)}, सीमा {rs(CAP)}"), ("दिन का नुकसान", lost - R > -DAY * START, f"आज अब तक {'+' if lost >= 0 else '−'}{rs(lost)}; इस सौदे समेत सीमा {rs(DAY * START)}"), ("उलटा सौदा", not opp, f"{opp} उलटी तरफ़ है" if opp else "किसी टीम का उलटा सौदा नहीं"), ("Bid-Ask", spread, "ठीक" if spread else "भाव नहीं या फ़र्क बड़ा"), ("जाँच या आपका बटन", self.on(no) or self.passed(no, s), "आपने चालू किया" if self.on(no) else "जाँच में पास" if self.passed(no, s) else "जाँच में पास नहीं, आपने चालू नहीं किया")]
    # ---------- trades ----------
    def enter(self, s, no, x, C, n, watch):
        r = AR.A[no]; lot = self.E.dh.lot(s, x[2]) or self.lots.get(s) or LOT.get(s, 1); b = self.build(r, x, C, True, None if watch else (CAP - 47.2 * 4) / lot)
        if not b: return "एक strike का भाव नहीं या फ़र्क बड़ा" if watch else f"{rs(CAP)} की सीमा में नहीं बनता"
        z = self.zed(s)[0]; d = 0 if r.get("neutral") else x[0]
        if not watch:
            bad = next((f"{a}: {w}" for a, ok, w in self.guard(no, s, d, b["ml"], lot) if not ok), None)
            if bad: return bad
            if self.off(): return "नए सौदे आपने बंद किए हैं"
        c = b["c"]; u = max(z.rv20, .05) / 252 ** .5 * c.S * (r["ex"].get("gstop") or 1); g = b["g"]; h = -g["delta"] if watch and (r["hedge"] == "d" or r["hedge"] and r["hedge"] != "w" and abs(g["delta"]) > r["hedge"]) else 0.
        p = dict(sym=s, mkt="OPT", side=d, algo=no, watch=watch, label=f"{IXN.get(s, s)} {no}. {r['n']}", legs=[dict(q=l["q"], cp=l["cp"], K=l["K"], f=l["f"], e=l["p"], x=l["p"]) for l in b["L"]], exp=b["e"].isoformat(), expf=b["ef"] and b["ef"].isoformat(), q=lot, S0=c.S, S=c.S, last=c.S, mv=c.atm * c.T ** .5, vs=sgn(g["vega"]), ml=b["ml"], lim=b["lim"], mg=b["mg"], prem=b["prem"], be=b["be"], pop=b["pop"], g0=max(abs(g["gamma"]), 1e-9), gs=abs(g["delta"]) * u + .5 * abs(g["gamma"]) * u * u, h=h, hp=c.F, hg=0., hc=abs(h) * .0004 * c.S, c=cost(b["L"], [l["p"] for l in b["L"]], c.S, lot), day=n.date().isoformat(), days=[n.date().isoformat()], at=time.time(), e=abs(sum(l["q"] * l["p"] for l in b["L"])), px=0., reg=self.reg(z), pnl=0., low=0., room=dict(ok=True, f=0, g=0, why="Algo विभाग अपने लिखे नियम से चलता है", kn="", at=time.time(), talk=[]))
        try: self.s.addpos(clean(p), self.BOOK, "OPEN")
        except ValueError as e: return str(e)
        if not watch: self.s.log("trade", f"Algo विभाग: {p['label']}। {words(b['L'])}। सबसे ज़्यादा नुकसान {rs(b['ml'] * lot)}")
        return "खाते से सौदा लिया" if not watch else "अभ्यास में सौदा लिया"
    def value(self, p, C):
        """Points gained if everything is closed now, prices of the legs, or None."""
        X = []; today = D.now().date()
        for l in p["legs"]:
            c = C.get(p["expf"] if l["f"] else p["exp"])
            if not c: return None
            q = self.quote(c, l, -l["q"])
            if q is None and l["q"] > 0 and (c.Q.get((l["K"], l["cp"])) or {}).get("ask"): q = 0. if c.model(l["K"], l["cp"]) < .001 * c.S else c.model(l["K"], l["cp"]) * .95
            if q is None: q = c.model(l["K"], l["cp"]) * (1.05 if l["q"] < 0 else .95)
            X.append(q)
        return sum(l["q"] * (x - l["e"]) for l, x in zip(p["legs"], X)), X
    def end(self, p, w):
        p.update(status="CLOSED", xw=w, xd=D.now().date().isoformat(), closed=time.time()); p["R"] = round(p["pnl"] / max(p["ml"] * p["q"], 1), 2); self.s.put(clean(p))
        if not p.get("watch"): self.s.log("trade", f"Algo विभाग: {p['label']} बंद, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} {rs(p['pnl'])}। {w}")
    def manage(self, p, n, C, z):
        """Priced again; out at once when a limit is reached or the state turned over. The planned day of leaving is kept for the last half hour, as in the test."""
        r = AR.A[p["algo"]]; ex = r["ex"]; e = dt.date.fromisoformat(p["exp"]); day = n.date().isoformat(); late = n.time() >= dt.time(15, 5); dte = (e - n.date()).days; c = C.get(p["exp"])
        if day not in p["days"]: p["days"].append(day)
        v = self.value(p, C) if c else None
        if dte < 0 or v is None and dte == 0 and n.time() >= dt.time(15, 25):          # never found again: settled at the last price of the index
            y = [max(0., (p["S"] - l["K"]) * l["cp"]) if l["cp"] else p["S"] for l in p["legs"]]; p["pnl"] = (sum(l["q"] * (x - l["e"]) for l, x in zip(p["legs"], y)) + p["hg"] - p["c"] - p["hc"]) * p["q"]; self.end(p, "expiry हो गई, भाव नहीं आया; index से निकली क़ीमत पर"); return
        if v is None: return
        for l, x in zip(p["legs"], v[1]): l["x"] = x
        p["hg"] += p["h"] * (c.F - p["hp"]); p["hp"] = c.F; p["S"] = c.S; L = [dict(q=l["q"], cp=l["cp"], K=l["K"], f=l["f"], p=l["x"]) for l in p["legs"]]; t = v[0] + p["hg"]; p["pnl"] = (t - p["c"] - cost(L, v[1], c.S, p["q"]) - p["hc"]) * p["q"]; p["low"] = min(p["low"], p["pnl"]); g = p["g"] = G.book(L, c, C.get(p["expf"])); w = None; k = len(p["days"]) - 1
        if self.E.emergency() or p.get("flag"): w = self.E.emergency() or "आपने बंद किया"
        elif not p["watch"] and p["pnl"] <= -.75 * p["ml"] * p["q"]: w = "घाटा जल्दी काटा"          # the paper account only; the practice books keep the rules they were tested with
        elif ex["tp"] and t >= ex["tp"] * (p["mg"] or p["prem"]): w = "तय फ़ायदा मिला"
        elif ex["sl"] and t <= -ex["sl"] * p["ml"]: w = "तय नुकसान लगा"
        elif ex.get("gstop") and t < -p["gs"]: w = "Greeks वाला stop लगा"
        elif ex.get("gam") and abs(g["gamma"]) > ex["gam"] * p["g0"]: w = "Gamma सीमा से बाहर"
        elif ex.get("band") and not ex["band"][0] <= g["delta"] * p["side"] <= ex["band"][1]: w = "Delta दायरे से बाहर"
        elif ex["flip"] and p["side"] and z.tr != p["side"]: w = "ट्रेंड साफ़ नहीं रहा"
        elif AR.against(p["side"], p["vs"], math.log(c.S / p["S0"]) / p["mv"], z) and (k or z.tr == -p["side"]): w = "हालत उलटी: " + AR.against(p["side"], p["vs"], math.log(c.S / p["S0"]) / p["mv"], z)
        elif late and dte <= ex["dte"]: w = "expiry के पास, तय दिन"
        elif late and k >= ex["t"]: w = f"{ex['t']} दिन पूरे"
        if w: self.end(p, w); return
        if p["watch"] and late and r["hedge"] and p.get("hd") != day:
            bd = 0. if r["hedge"] == "d" else (1.5 * 1.5e-4 * c.S * g["gamma"] ** 2 / (1e-2 / c.S)) ** (1 / 3) if r["hedge"] == "w" else r["hedge"]; p["hd"] = day
            if abs(g["delta"] + p["h"]) > max(bd, .02): p["hc"] += abs(g["delta"] + p["h"]) * .0004 * c.S; p["h"] = -g["delta"]
        self.s.put(clean(p))
    def close(self, i, b=None):
        with self.lock:
            p = next((p for p in self.P("OPEN", b) if p["id"] == int(i or 0)), None)
            if not p: return "यह सौदा खुला नहीं है"
            p["flag"] = True; self.s.put(p); return "अगली जाँच में बंद होगा, 5 मिनट के अंदर; बाज़ार बंद हो तो खुलने पर"
    def tick(self, n):
        """Every five minutes in the session."""
        for s in RUN:
            O = [p for p in self.P() if p["sym"] == s]; late = dt.time(15, 5) <= n.time() < dt.time(15, 25) and self.done.get(s) != n.date(); C0 = self.C.get(s)
            if not O and not late: continue
            try:
                want = {x for p in O for x in (p["exp"], p["expf"]) if x and x >= n.date().isoformat()}; C = {}
                for x in sorted(want):
                    try: C[x] = self.live(s, dt.date.fromisoformat(x))
                    except Exception as e: self.err[f"भाव {s}"] = f"{type(e).__name__}: {e}"[:100]
                S = next((c.S for c in C.values()), None); z = self.state(s, S)[0] if S else self.zed(s)[0]
                for p in O: self.manage(p, n, C, z)
                if late and C0:
                    z0, d0 = self.zed(s)[0], self.day.get(s); W = {no: self.fire(s, r, z0, C0, d0) for no, r in AR.A.items() if r["kind"] == "algo"}; need = {x for w in W.values() if not isinstance(w, str) for x in (w[2], w[3]) if x and x > n.date()}; Q = {}
                    for e in need: Q[e] = self.live(s, e, 240); Q[e].mon = C0[e].mon if e in C0 else True
                    have = {(p["algo"], bool(p.get("watch"))) for p in self.P() if p["sym"] == s}; pick = {b["no"] for b in self.best(s, W)[:1] if b["ok"]} if not self.s.get("algo_auto_off") else set()
                    for no, w in W.items():
                        if isinstance(w, str): self.w[no, s] = w; continue
                        if (no, True) not in have: self.w[no, s] = self.enter(s, no, w, Q, n, True)
                        if (self.on(no) or no in pick) and (no, False) not in have: self.w[no, s] = self.enter(s, no, w, Q, n, False)
                    self.done[s] = n.date()
                self.err.pop(f"algo {s}", None)
            except Exception as e:
                self.err[f"algo {s}"] = f"{type(e).__name__}: {e}"[:120]
                if not isinstance(e, ValueError): traceback.print_exc()          # a price that is missing or old is said on the screen; only a real fault goes to the log
        self.vc = {}
    # ---------- the Master Selector: which algo now ----------
    def best(self, s, W=None):
        """The rules that want to trade today, by what they earned in this same state of the market in both stretches of the test; a rule that lost in one of them comes after."""
        z = self.zed(s)[0]; C, d = self.C.get(s) or {}, self.day.get(s); W = W or {no: self.fire(s, r, z, C, d) for no, r in AR.A.items() if r["kind"] == "algo"}; T = EV["rg"].get(self.reg(z), {}); O = []
        for no, w in W.items():
            v = T.get(str(no))
            if isinstance(w, str) or not v: continue
            n, win, a, b, r, t = v; both = a is not None and b is not None; lo = min(a, b) if both else -1.; O.append(dict(no=no, n=AR.A[no]["n"], side=0 if AR.A[no].get("neutral") else w[0], cnt=n, win=win, a=a, b=b, rs=r, t=t, good=bool(both and lo > 0), ok=self.passed(no, s) and lo > 0, sc=lo * min(1, n / 60)))
        return sorted(O, key=lambda x: (-x["ok"], -x["good"], -x["sc"]))
    # ---------- second part: every market ----------
    def bars(self, k):
        if k in MCX: x = self.E.comf.get(k); return x and (*(np.asarray(x[1][a], float) for a in "ohlc"), None)
        if k in YS:
            ds, o, h, l, c, v, _ = D.daily(YS[k]); e = D.last_done(); m = [i for i, x in enumerate(ds) if x <= e]; return tuple(np.asarray(a, float)[m] for a in (o, h, l, c, v))
        if k not in self.E.H.names: return None
        ix, o, h, l, c, v = self.E.H.bars(k); return tuple(np.asarray(a, float) for a in (o, h, l, c, v))
    def markets(self):
        """All 26 setups on every index, F&O share and commodity, as of the last finished day."""
        R, nm = [], []; U = [(k, "IX") for k in YS] + [(k, "MC") for k in MCX] + [(k, "EQ") for k in sorted(self.raw[0] if self.raw else []) if k not in IXN and "NIFTY" not in k and k not in ("SENSEX", "BANKEX")]
        for k, g in U:
            try: b = self.bars(k)
            except Exception as e: self.err["भाव " + k] = type(e).__name__; continue
            if not b or len(b[3]) < 215: continue
            X, a, _ = M.signals(*b); nm.append(k); c, at = float(b[3][-1]), float(a[-1])
            for q, y in X.items():
                if y[-1]:
                    d = int(y[-1]); v = EV["mk"][g][q + ("+" if d > 0 else "-")]; bs = EV["base"][g]["+" if d > 0 else "-"]; R.append(dict(s=k, n=IXN.get(k) or MCX.get(k) or k, g=g, k=q, w=M.SET[q][0], fam=M.SET[q][2], d=d, c=c, atr=at, stop=c - 2 * at * d, way=M.SET[q][3], a=v["a"], b=v["b"], ok=v["ok"], ex=[round(v[h].get("avg", 0) - bs[i], 2) for i, h in enumerate("ab")]))
        self.mk = dict(rows=sorted(R, key=lambda r: (-r["ok"], -min(r["ex"]), r["s"])), n=dict(IX=sum(k in YS for k in nm), MC=sum(k in MCX for k in nm), EQ=sum(k not in YS and k not in MCX for k in nm)), day=D.last_done().isoformat())
    def spread(self, s, d):
        """The option form of a price setup: the nearest strike bought, the next usual move sold, on the month's contract at yesterday's close."""
        C = self.chain0(s); x = self.exps(C, self.raw[3])[1] if C else None
        if not x: return None
        b = self.build(None, (d, G.debit(d), x, None), C); lot = self.lots.get(s) or LOT.get(s, 1); return b and dict(L=[[l["q"], l["cp"], l["K"], round(l["p"], 2)] for l in b["L"]], e=x.isoformat(), lot=lot, ml=round(b["ml"] * lot), mg=round(b["mg"] * lot), be=b["be"], pop=b["pop"])
    def mcxopt(self, y, d):
        """The same on an MCX option, live from Dhan only."""
        dn = self.E.dn
        if not dn.on(): return None
        e = next(x for x in dn.expiries(y) if (x - D.now().date()).days >= 5); S, C = dn.chain(y, e); K = sorted(C); T = (e - D.now().date()).days / 365; m = lambda x: (x["bid"] + x["ask"]) / 2 if x["bid"] and x["ask"] else x["p"]; c = G.Chain(S, T, [k[0] for k in K], [k[1] for k in K], [m(C[k]) for k in K], [C[k]["oi"] for k in K], [max(C[k]["v"], 1 if C[k]["bid"] else 0) for k in K])
        if not c.ok: return None
        b = self.build(None, (d, G.debit(d), e, None), {e: c}); return b and dict(L=[[l["q"], l["cp"], l["K"], round(l["p"], 2)] for l in b["L"]], e=e.isoformat(), lot=None, ml=round(b["ml"], 1), mg=round(b["mg"], 1), be=b["be"], pop=b["pop"])
    def tick2(self, n):
        """Practice trades of the setups that passed, one unit of risk each, from the first quote after the opening; stops watched all day, trailed on finished days. In the paper account only names the owner allows."""
        if not self.mk: return
        O = self.P("OPEN", self.BK2); have = {(p["sym"], p["k"], p["side"]) for p in O}; day = n.date().isoformat(); q = lambda s: self.E.both.quote(s); op = lambda s: D.mcx_open(n) if s in MCX else D.nse_open(n)
        for p in O:
            x = q(p["sym"]) if op(p["sym"]) else None
            if not x: continue
            s = p["side"]; p["px"] = x["p"]; w = "Kill Switch" if self.E.emergency() else "आपने बंद किया" if p.get("flag") else "stop लगा" if (x["p"] - p["stop"]) * s <= 0 else None
            if p["seen"] != self.mk["day"] and self.mk["day"] >= p["day"]:
                b = self.bars(p["sym"]); p["seen"] = self.mk["day"]; p["n"] += 1
                if b:
                    a, c, m = M.atr(*b[1:4])[-1], b[3][-1], float(np.mean(b[3][-10:]))
                    if p["way"] == "trail": p["best"] = max(p["best"] * s, c * s) * s; p["stop"] = max(p["stop"] * s, (p["best"] - 3 * a * s) * s) * s; w = w or ("60 दिन पूरे" if p["n"] >= 60 else None)
                    else: w = w or ("औसत पर लौटा" if (c - m) * s > 0 else "7 दिन पूरे" if p["n"] >= 7 else None)
                    X = M.signals(*b)[0]; w = w or ("हालत उलटी: Supertrend पलटा" if p["way"] == "trail" and X["st"][-1] == -s else None)
            p["R"] = round(((x["p"] - p["e"]) * s - p["co"] * p["e"]) / p["r"], 2); p["pnl"] = round(p["R"] * p["r"] * p["q"])
            if w: p.update(status="CLOSED", xw=w, xd=day, closed=time.time()); 
            self.s.put(clean(p))
        if self.s.get("algo2_day") == self.mk["day"]: return
        L = [r for r in self.mk["rows"] if r["ok"]]; miss = False
        for r in L:
            if (r["s"], r["k"], r["d"]) in have or f"{r['s']}{r['k']}" in self.w: continue
            if not op(r["s"]): miss = True; continue
            x = q(r["s"])
            if not x: miss = True; continue
            if abs(x["p"] - r["c"]) > 1.5 * r["atr"]: self.w[f"{r['s']}{r['k']}"] = "gap बड़ा, छोड़ा"; continue
            lot = D.COM[r["s"]][3] if r["s"] in MCX else self.lots.get(r["s"]) or LOT.get(r["s"], 1); self.s.addpos(clean(dict(sym=r["s"], mkt="FUT", side=r["d"], k=r["k"], watch=True, label=f"{r['n']} {r['w']}", e=x["p"], px=x["p"], r=2 * r["atr"], stop=x["p"] - 2 * r["atr"] * r["d"], best=x["p"], way=r["way"], q=lot, co=dict(IX=.0004, MC=.0012, EQ=.0008)[r["g"]], n=0, seen=self.mk["day"], day=day, at=time.time(), pnl=0, R=0., ml=2 * r["atr"], r0=2 * r["atr"] * lot)), self.BK2, "OPEN"); have.add((r["s"], r["k"], r["d"]))
        if not miss: self.s.set("algo2_day", self.mk["day"])
    # ---------- the loop ----------
    def run(self):
        time.sleep(70)
        while True:
            try:
                n = D.now()
                if (not self.at or self.day.get("NIFTY") and self.day["NIFTY"] < D.last_done() or self.mk and self.mk["day"] < D.last_done().isoformat()) and time.time() - self.done.get("ev", 0) > 900: self.done["ev"] = time.time(); self.evening()
                elif self.mk and not self.mk["n"]["MC"] and self.E.comf: self.markets()          # after a restart the commodity prices arrive later than the closing files
                with self.lock:
                    if self.at and D.nse_open(n): self.tick(n)
                    if self.at and (D.nse_open(n) or D.mcx_open(n)): self.tick2(n)
                self.err.pop("loop", None)
            except Exception as e: self.err["loop"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            n = D.now(); time.sleep(60 if dt.time(15, 3) <= n.time() < dt.time(15, 26) and D.nse_open(n) else 290 if D.nse_open(n) or D.mcx_open(n) else 600)
    # ---------- the tools and engines ----------
    def tools(self, s, z, C, d, B):
        """{row or engine: [[what, number]]}, on the last closes (or on the open trades)."""
        n_, m, f, w = self.exps(C, d); c, fr = C[m or n_], C.get(f); near = C[n_] if n_ else c; lot = self.lots.get(s) or LOT.get(s, 1); K0 = c.at(0); f1 = lambda x, k=1: f"{x:,.{k}f}"; pc = lambda x: f"{100 * x:.1f}%"; R = {}
        O = [p for p in self.P() if p["sym"] == s and p.get("g")]; ex = O or None; bk = {k: sum(p["g"][k] * p["q"] for p in O) for k in ("delta", "gamma", "theta", "vega", "rho")} if O else None; tag = "अभ्यास और खाते के खुले सौदे" if O else None; b = B
        if not bk and b: bk = {k: v * lot for k, v in b["g"].items()}; tag = "उदाहरण: ऊपर चुनी algo का 1 लॉट"
        bk = bk or dict(delta=0., gamma=0., theta=0., vega=0., rho=0.); tag = tag or "कोई सौदा नहीं"; gk = lambda g, l=1: [["Delta", f1(g["delta"] * l, 2)], ["Gamma", f"{g['gamma'] * l:.4f}"], ["Theta, रोज़ का", "₹" + f1(g["theta"] * l, 0)], ["Vega, IV 1 अंक पर", "₹" + f1(g["vega"] * l, 0)], ["Rho, ब्याज 1 अंक पर", "₹" + f1(g["rho"] * l, 0)]]
        R["calc"] = [[f"{K0:,.0f} CALL", ""], *gk(c.g(K0, 1), lot), [f"{K0:,.0f} PUT", ""], *gk(c.g(K0, -1), lot)]; R["agg"] = [["किसका", tag], *gk(bk)]
        def later(m_, v_, t_):
            if not b: return None
            o = dict(delta=0., gamma=0., theta=0., vega=0., rho=0.)
            for l in b["L"]:
                k = b["fr"] if l["f"] else b["c"]
                if l["cp"]: g = G.greeks(k.F * (1 + m_), l["K"], max(k.T - t_ / 365, .001), max(k.vol(l["K"]) + v_, .03), l["cp"]); o = {q: o[q] + l["q"] * g[q] * lot for q in o}
                else: o["delta"] += l["q"] * lot
            return o
        F = [(n, later(*a)) for n, a in (("भाव +1%", (.01, 0, 0)), ("भाव −1%", (-.01, 0, 0)), ("भाव +2%", (.02, 0, 0)), ("भाव −2%", (-.02, 0, 0)), ("IV +2 अंक", (0, .02, 0)), ("IV −2 अंक", (0, -.02, 0)), ("1 दिन बाद", (0, 0, 1)), ("5 दिन बाद", (0, 0, 5)))]; R["fore"] = R[74] = [[n, f"Delta {g['delta']:.1f}, Gamma {g['gamma']:.3f}, Theta ₹{g['theta']:,.0f}, Vega ₹{g['vega']:,.0f}"] for n, g in F if g] or [["सौदा", "अभी कोई ढाँचा नहीं"]]
        R["surf"] = [[f"{e:%d-%m}", ", ".join(f"{100 * (x - 1):+.0f}%: {100 * C[e].vol(C[e].F * x):.1f}" for x in (.95, .98, 1., 1.02, 1.05))] for e in sorted(C)[:5]]; R["vol"] = [["IV, 30 दिन", pc(z.iv)], ["असली हलचल 5 दिन", pc(z.rv5)], ["20 दिन", pc(z.rv20)], ["60 दिन", pc(z.rv60)], ["आगे का अनुमान", pc(z.har)], ["IV ÷ अनुमान", f1(z.vrp, 2)], ["IV Rank", f1(100 * z.ivr, 0)], ["IV Percentile", f1(100 * z.ivp, 0)]]
        nl = int(math.copysign(math.floor(abs(bk["delta"]) / lot + .5), -bk["delta"])); R["hedge"] = R[95] = [["किसका", tag], ["कुल Delta", f1(bk["delta"])], ["Future के पूरे लॉट", f"{abs(nl)} {'ख़रीदें' if nl > 0 else 'बेचें'}" if nl else "ज़रूरत नहीं, एक लॉट भी ज़्यादा है"], ["उसके बाद Delta", f1(bk["delta"] + nl * lot)]]
        q = G.best(z, c); q2 = G.best(z, C[w]) if w else None; R["strike"] = [["महीने की expiry", f"{m:%d-%m}: " + (words(G.place(q[1], c, None)) if q else "फ़ायदे वाला ढाँचा नहीं")]] + ([["साप्ताहिक", f"{w:%d-%m}: " + (words(G.place(q2[1], C[w], None)) if q2 else "फ़ायदे वाला ढाँचा नहीं")]] if w else []); ml = b["ml"] * lot if b else None
        R["size"] = [["एक सौदे की सीमा", rs(CAP)], ["ऊपर चुनी algo, 1 लॉट का नुकसान", rs(ml) if ml else "—"], ["कितने लॉट", str(int(CAP // ml)) + ("" if ml <= CAP else ": सीमा से बाहर, सिर्फ़ अभ्यास") if ml else "—"]]; cc = b and cost(b["L"], [l["p"] for l in b["L"]], c.S, lot) * lot * 2; sp = b and sum(max(.00001 * c.S, .005 * l["p"]) * abs(l["q"]) for l in b["L"]) * lot * 2; R["cost"] = [["Brokerage और tax", rs(cc)], ["Bid-Ask का अनुमान", rs(sp)], ["कुल, आना-जाना", rs(cc + sp)], ["जोखिम का हिस्सा", pc((cc + sp) / ml)]] if b else [["सौदा", "अभी कोई ढाँचा नहीं"]]
        def pl(m_, v_, t_): return sum(l["q"] * ((k.F * (1 + m_) if not l["cp"] else float(G.price(k.F * (1 + m_), l["K"], max(k.T - t_ / 365, 0), max(k.vol(l["K"]) + v_, .03), l["cp"]))) - l["p"]) for l in b["L"] for k in [b["fr"] if l["f"] else b["c"]]) * lot
        R["sim"] = [[n, ("+" if v >= 0 else "−") + rs(v)] for n, a in (("Gap ऊपर 2%", (.02, .0, 1)), ("Gap नीचे 2%", (-.02, .03, 1)), ("Gap नीचे 5%, IV +8", (-.05, .08, 1)), ("तेज़ उछाल 1%, उसी दिन", (.01, 0, 0)), ("IV crush, 4 अंक", (0, -.04, 1)), ("कुछ न हो, 5 दिन", (0, 0, 5)), ("expiry पर यही भाव", (0, 0, b["c"].T * 365))) for v in [pl(*a)]] if b else [["सौदा", "अभी कोई ढाँचा नहीं"]]
        no = b["no"] if b else 26; Gd = self.guard(no, s, b["side"] if b else 0, b["ml"] if b else 0, lot); R["guard"] = R[130] = [[a, ("✓ " if ok else "✕ ") + w_] for a, ok, w_ in Gd]; e = EV["E"].get(str(no), {}).get("I", {}); say = lambda r: f"{r['n']} सौदे, {r['win']}% जीत, औसत {r['avg']:+.2f} जोखिम" if r.get("win") is not None else "सौदे कम"
        R["back"] = [["भाव", f"NSE और BSE के असली closing, {EV['a']} से {EV['b']}"], ["सौदे", f"{EV['n']:,}, 5 index और {EV['names'][1]} शेयर"], ["पास", f"135 में से {sum(1 for x in EV['E'].values() if any(v.get('ok') for v in x.values() if isinstance(v, dict)))}"]]; R["wf"] = [["2018 से 2022", say(e["a"]) if e else "—"], ["2023 से 2026", say(e["b"]) if e else "—"], ["किसका", AR.A[no]["n"]]]
        cl = self.P("CLOSED"); pr = [p for p in cl if p.get("watch")]; R["paper"] = [["अभ्यास: खुले", str(sum(bool(p.get("watch")) for p in self.P()))], ["अभ्यास: बंद", str(len(pr))], ["अभ्यास का नतीजा", ("+" if sum(p["pnl"] for p in pr) >= 0 else "−") + rs(sum(p["pnl"] for p in pr))], ["Paper खाता", rs(self.eq())]]; R["ask"] = [["Paper", "आपके बटन के बाद अपने आप"], ["असली पैसा", "यहाँ से कोई order नहीं जाता; हर असली सौदे पर आपकी हाँ ज़रूरी"]]
        R[55] = [["किसका", tag], ["कुल Rho", "₹" + f1(bk["rho"], 0)], ["काटने का तरीक़ा", "दूर के महीने का उल्टा option; छोटी expiry में असर नाम भर का"]]; R[56] = [["दर 0.25% बदले तो", ("+" if bk["rho"] >= 0 else "−") + rs(bk["rho"] * .25)], ["सीमा", rs(START * .001)], ["हालत", "सीमा में" if abs(bk["rho"] * .25) < START * .001 else "सीमा से बाहर"], ["RBI की पिछली दिशा", {1: "बढ़ाई", -1: "घटाई", 0: "120 दिन में बदलाव दर्ज नहीं"}[self.rate()]]]
        k = near; mm = np.abs(k.K / k.F - 1) < .06; vv = np.interp(k.K, k.k, k.iv); gm = G.n_((np.log(k.F / k.K) + vv ** 2 * k.T / 2) / (vv * k.T ** .5)) / (k.F * vv * k.T ** .5) * k.oi * mm * k.S * .01; T = {}
        for a, cp, x in zip(k.K, k.cp, gm): T.setdefault(a, [0., 0.])[int(cp < 0)] += x
        top = sorted(T.items(), key=lambda t: -sum(t[1]))[:6]; tot = sum(sum(v) for v in T.values()) or 1; R[96] = [[f"{a:,.0f}", f"CALL {100 * v[0] / tot:.0f}%, PUT {100 * v[1] / tot:.0f}%"] for a, v in sorted(top)]; R[97] = [["Net Gamma", ("Positive: चाल दबती है" if z.gex > 0 else "Negative: चाल बढ़ती है") + f" ({100 * z.gex:+.0f}%)"], ["माना गया", "Dealers ने CALL ख़रीदे, PUT बेचे; यह अनुमान है"]]; R[98] = [["Flip स्तर", f1(z.flip, 0)], ["भाव", f1(c.S, 0) + (", flip के ऊपर" if c.S > z.flip else ", flip के नीचे")], ["सबसे ज़्यादा Gamma", f1(z.pin, 0)]]
        ar = []; P = {(a, cp): k.P[i] for (a, cp), i in k.ix.items() if k.v[i] > 0}
        for cp in (1, -1):
            ks = sorted(a for a, q_ in P if q_ == cp and abs(a / k.F - 1) < .05)
            for a, m_, z_ in zip(ks, ks[1:], ks[2:]):
                if abs((z_ - m_) - (m_ - a)) < 1e-6:
                    v = P[a, cp] - 2 * P[m_, cp] + P[z_, cp]
                    if v < -(.004 * k.S * .02 + 190 / lot): ar.append([f"{a:,.0f}-{m_:,.0f}-{z_:,.0f} {'CALL' if cp > 0 else 'PUT'}", f"{-v:.1f} अंक"])
        R[99] = ar[:5] or [["Butterfly शर्त", "खर्च के बाद कोई ग़लती नहीं बची"]]; R[99] += [["ध्यान", "closing भाव एक समय के नहीं होते; live bid-ask पर जाँचे बिना सौदा नहीं"]] if ar else []
        lim = [("Delta", abs(bk["delta"]) * c.S * .01, .01 * START), ("Gamma, 1% चाल", .5 * abs(bk["gamma"]) * (c.S * .01) ** 2, .005 * START), ("Vega, 5 अंक", 5 * abs(bk["vega"]), .015 * START)]; R[110] = [["किसका", tag]] + [[a, f"{rs(x)}, सीमा {rs(y)}: " + ("ठीक" if x <= y else f"{100 * (1 - y / x):.0f}% घटाएँ")] for a, x, y in lim]; R[112] = [[f"{a:,.0f}", f"मात्रा {sum(k.v[k.ix[a, q_]] for q_ in (1, -1) if (a, q_) in k.ix):,.0f}, Gamma का {100 * sum(v) / tot:.0f}%"] for a, v in top[:5]]
        cn = {}
        for p in O: cn[p["exp"]] = cn.get(p["exp"], 0) + abs(p["g"]["vega"] * p["q"])
        R[113] = [[f"Expiry {a[8:]}-{a[5:7]}", f"Vega का {100 * v / max(sum(cn.values()), 1e-9):.0f}%"] for a, v in sorted(cn.items(), key=lambda t: -t[1])[:4]] or [["सौदे", "अभी कोई खुला सौदा नहीं"]]; R[131] = [["क्रम", " → ".join(words([l]) for l in sorted(b["L"], key=lambda l: -l["q"]))], ["भाव", "हर हिस्सा limit पर, bid-ask के बीच से शुरू"], ["रुकावट", "bid-ask 12% से बड़ा हो तो सौदा नहीं; ख़रीद न भरे तो बिक्री नहीं"]] if b else [["सौदा", "अभी कोई ढाँचा नहीं"]]
        return R
    # ---------- screens ----------
    def view(self, s="NIFTY"):
        if s in self.vc and time.time() - self.vc[s][0] < 240: return self.vc[s][1]
        names = [x for x in IXN if x in self.C] + sorted(x for x in self.H if x not in IXN)
        if s not in self.H or not self.C.get(s): return dict(wait=True, names=names, err=self.err)
        z = self.zed(s)[0]; C, d = self.C[s], self.day[s]; lot = self.lots.get(s) or LOT.get(s, 1); W = {no: self.fire(s, r, z, C, d) for no, r in AR.A.items() if r["kind"] == "algo"}; B = self.best(s, W); O, Cl = self.P(), self.P("CLOSED"); g = "I" if s in IXN else "E"; rows = []; bb = None
        for no, r in AR.A.items():
            e = EV["E"].get(str(no), {}); v = e.get({"NIFTY": "N", "SENSEX": "S"}.get(s, g)) or e.get(g) or {}; q = dict(no=no, sec=r["sec"], n=r["n"], w=r["w"], when=r["when"], kind=r["kind"], ev=v and dict(a=v["a"], b=v["b"], ok=v["ok"]), all=e.get(g) and dict(a=e[g]["a"], b=e[g]["b"], ok=e[g]["ok"]), now=e.get("now"))
            if r["kind"] == "algo":
                x = W[no]; q["fire"] = not isinstance(x, str); q["why"] = x if isinstance(x, str) else ""; q["on"] = self.on(no); q["say"] = self.w.get((no, s)); p = [t for t in Cl if t["algo"] == no and t["sym"] == s]; q["live"] = [len(p), round(sum(t["pnl"] for t in p)), sum(t["pnl"] > 0 for t in p)]; X_ = r["ex"]; q["exit"] = "; ".join(t for t in (f"फ़ायदे का {100 * X_['tp']:.0f}% मिलते ही" if X_["tp"] else "", f"जोखिम का {100 * X_['sl']:.0f}% जाते ही" if X_["sl"] else "", "Greeks वाला stop" if X_.get("gstop") else "", f"{X_['t']} दिन बाद", "ट्रेंड या हालत पलटते ही") if t); q["hedge"] = {0: "", "d": "रोज़ Delta zero", "w": "हलचल के अनुसार"}.get(r["hedge"], f"Delta {r['hedge']} से बाहर जाने पर") if r["hedge"] else ""
                if q["fire"]:
                    b = self.build(r, x, C)
                    if b:
                        q["t"] = dict(L=[[l["q"], l["cp"], l["K"], round(l["p"], 2), l["f"]] for l in b["L"]], e=b["e"].isoformat(), ef=b["ef"] and b["ef"].isoformat(), ml=round(b["ml"] * lot), lim=b["lim"], mg=round(b["mg"] * lot) if b["mg"] else None, be=b["be"], pop=b["pop"], rr=b["rr"], g={k: round(v_ * lot, 4) for k, v_ in b["g"].items()}, cur=b["cur"]); q["side"] = 0 if r.get("neutral") else x[0]
                        if B and B[0]["no"] == no: bb = dict(b, no=no, side=q["side"])
                    else: q["fire"], q["why"] = False, "एक strike का भाव नहीं मिला"
            rows.append(q)
        try: T = self.tools(s, z, C, d, bb)
        except Exception as e: T = {}; self.err["tools"] = f"{type(e).__name__}: {e}"[:100]; traceback.print_exc()
        for q in rows:
            if q["no"] in T: q["out"] = T[q["no"]]
        f = lambda p: dict(id=p["id"], n=p["label"], no=p["algo"], d=p["day"], watch=bool(p.get("watch")), pnl=round(p["pnl"]), ml=round(p["ml"] * p["q"]), xw=p.get("xw"), xd=p.get("xd"), L=[[l["q"], l["cp"], l["K"], round(l["e"], 2), round(l["x"], 2)] for l in p["legs"]], g=p.get("g") and {k: round(v_ * p["q"], 2) for k, v_ in p["g"].items()}); pr = [p for p in Cl if p.get("watch")]
        o = clean(dict(s=s, names=names, day=d.isoformat(), S=C[next(iter(C))].S, reg=self.regn(z), z={k: getattr(z, k) for k in ("iv", "ivr", "ivp", "rv20", "har", "vrp", "gex", "flip", "pin", "tr", "comp")}, best=B[:5], nf=sum(bool(q.get("fire")) for q in rows), rows=rows, sec=AR.SEC, eng=[dict(n=a, w=b, k=k, out=T.get(k)) for a, b, k in AR.ENG], dep=[dict(n=n, c=sum(q["sec"] in S for q in rows), f=sum(bool(q.get("fire")) and q["sec"] in S for q in rows)) for n, S in AR.DEP], open=[f(p) for p in O if p["sym"] == s][::-1], closed=[f(p) for p in Cl if p["sym"] == s][::-1][:25], prac=dict(n=len(pr), win=sum(p["pnl"] > 0 for p in pr), sum=round(sum(p["pnl"] for p in pr)), open=sum(bool(p.get("watch")) for p in O)), eq=round(self.eq()), off=self.off(), auto=not self.s.get("algo_auto_off"), run=s in RUN, isopen=D.nse_open(), ev=dict(a=EV["a"], b=EV["b"], n=EV["n"], nm=EV["names"]), err=self.err)); self.vc[s] = (time.time(), o); return o
    def view2(self, g=None):
        if not self.mk: return dict(wait=True, err=self.err)
        R = []
        for i, r in enumerate(self.mk["rows"]):
            if g and r["g"] != g: continue
            q = dict(r); q["fut"] = dict(lot=D.COM[r["s"]][3] if r["s"] in MCX else self.lots.get(r["s"]) or LOT.get(r["s"], 1), u=D.COM[r["s"]][2] if r["s"] in MCX else ""); q["fut"]["risk"] = round(2 * r["atr"] * q["fut"]["lot"]); q["say"] = self.w.get(f"{r['s']}{r['k']}"); q["out"] = self.E.outside(r["s"])
            if i < 60:
                try: q["opt"] = self.mcxopt(r["s"], r["d"]) if r["s"] in MCX else self.spread(r["s"], r["d"])
                except Exception as e: q["opt"] = None; self.err["option " + r["n"]] = type(e).__name__
            R.append(q)
        f = lambda p: dict(id=p["id"], n=p["label"], d=p["day"], side=p["side"], e=p["e"], px=p["px"], stop=p["stop"], R=p["R"], pnl=p["pnl"], xw=p.get("xw"), xd=p.get("xd")); C = self.P("CLOSED", self.BK2)
        return clean(dict(rows=R[:150], tot=len(R), n=self.mk["n"], day=self.mk["day"], set=[dict(k=k, n=v[0], w=v[1], f=v[2], x=v[3], ev={m: {d: EV["mk"][m][k + d] for d in "+-"} for m in ("IX", "EQ", "MC")}) for k, v in M.SET.items()], base=EV["base"], open=[f(p) for p in self.P("OPEN", self.BK2)][::-1], closed=[f(p) for p in C][::-1][:30], cs=dict(n=len(C), win=sum(p["R"] > 0 for p in C), R=round(sum(p["R"] for p in C), 1)), err=self.err))
    def health(self): return dict(day=str(self.day.get("NIFTY")), names=len(self.C), open=len(self.P()), open2=len(self.P("OPEN", self.BK2)), closed=len(self.P("CLOSED")), sig=len(self.mk["rows"]) if self.mk else None, mk=self.mk and self.mk["n"], err=self.err)
