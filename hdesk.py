"""Hedging department (26 Dec 2026, from the owner's 228-page master class and his orders of that day). One chain of work for NIFTY and BANK NIFTY:
1 read the market (hmarket.py: regime, stage, phase, price action, volume and flow, volatility), 2 price every strategy on the live NSE chain with all Greeks (hedge.py), 3 put each through stress tests A to G, limits and its record in the same market state since 2018 (hedge_ev.json), 4 choose the best or say wait, 5 trade it in a Paper account of its own and watch it.
Paper only: nothing here can reach a broker. No limit is ever raised here: 0.5% a trade or the app's own smaller cap, 1.5% a day."""
import datetime as dt, json, math, os, threading, time, traceback
import numpy as np
import dates as DT, hedge as H, hmarket as M
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hedge_ev.json"))); SYM = dict(NIFTY=(65, 50), BANKNIFTY=(30, 100)); START = 2e6; NM = dict(NIFTY="NIFTY", BANKNIFTY="BANK NIFTY")
VAR = [(.5, .004), (1., .004), (1., .008), (.5, .015)]
def clean(x):
    """Plain numbers only, so that the store and the screen can hold it."""
    if isinstance(x, dict): return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [clean(v) for v in x]
    if isinstance(x, np.generic): x = x.item()
    return None if isinstance(x, float) and not math.isfinite(x) else x
def r0(x): return None if x is None else round(float(x))
class Desk:
    """A: what the app gives. nse(path, **query), bars(symbol) -> o h l c v, days(symbol) -> the days of those bars, now(), is_open(), get(key), put(key, value), log(text), cap() rupees a trade, others() -> [dict(n, L, lot)] open index positions elsewhere in the app, halted() -> reason or None."""
    def __init__(self, A): self.A = A; self.lock = threading.RLock(); self.c, self.V, self.err, self.at = {}, {}, {}, 0; self.last = {}
    # ---------- data ----------
    def expiries(self, s):
        k = ("x", s); c = self.c.get(k)
        if not c or time.time() - c[0] > 3600: j = self.A.nse("option-chain-contract-info", symbol=s); X = sorted(dt.datetime.strptime(x, "%d-%b-%Y").date() for x in j["expiryDates"]); c = self.c[k] = (time.time(), X)
        X = c[1]; m = {}
        for x in X: m[x.year, x.month] = x                                              # the last one of a month is the monthly contract
        return X, sorted(m.values())
    def chain(self, s, e):
        k = (s, e); c = self.c.get(k); age = 50 if self.A.is_open() else 1500
        if c and time.time() - c["got"] < age: return c
        j = self.A.nse("option-chain-v3", type="Indices", symbol=s, expiry=f"{e:%d-%b-%Y}")["records"]; C = {}; f = lambda y, n: float(y.get(n) or 0)
        for r in j["data"]:
            for t, cp in (("CE", 1), ("PE", -1)):
                y = r.get(t)
                if y and y.get("strikePrice"): C[cp, float(y["strikePrice"])] = dict(p=f(y, "lastPrice"), bid=f(y, "buyPrice1"), ask=f(y, "sellPrice1"), oi=f(y, "openInterest"), ch=f(y, "changeinOpenInterest"), v=f(y, "totalTradedVolume"))
        S = float(j["underlyingValue"]); t = dt.datetime.strptime(j["timestamp"], "%d-%b-%Y %H:%M:%S")
        if len(C) < 20 or S <= 0: raise ValueError("option chain ख़ाली")
        n = self.A.now(); ref = n if self.A.is_open() else n.replace(year=t.year, month=t.month, day=t.day, hour=t.hour, minute=t.minute, second=0); T = max((dt.datetime.combine(e, dt.time(15, 30)) - ref.replace(tzinfo=None)).total_seconds() / 86400 / 365, 1e-4)
        K = sorted(k for cp, k in C if cp > 0 and (-1, k) in C); mid = lambda x: (x["bid"] + x["ask"]) / 2 if x["bid"] > 0 and x["ask"] > 0 and x["ask"] < 1.5 * x["bid"] + 3 else x["p"] if x["v"] > 0 else 0
        near = [k for k in K if abs(k / S - 1) < .03 and mid(C[1, k]) and mid(C[-1, k])]
        if len(near) < 3: raise ValueError("पास की strikes में भाव नहीं")
        F = float(np.median([k + (mid(C[1, k]) - mid(C[-1, k])) * math.exp(H.R * T) for k in near])); q = H.carry(S, F, T); V = {}
        for (cp, k), x in C.items():
            m = mid(x); x["m"] = m
            if m and (k - F) * cp >= 0 and abs(k / S - 1) < .2:
                v = H.iv(m, S, k, T, cp, q=q)
                if v: V[k] = v
        ks = sorted(V)
        if len(ks) < 6: raise ValueError("Volatility नहीं निकली")
        z = dict(C=C, S=S, F=F, q=q, T=T, V=V, ks=ks, vs=[V[k] for k in ks], e=e, t=j["timestamp"], got=time.time(), K=K); z["atm"] = self.vol(z, S); self.c = {a: b for a, b in self.c.items() if a[0] == "x" or a[1] >= n.date()}; self.c[s, e] = z; return z
    @staticmethod
    def vol(z, k): return float(np.interp(k, z["ks"], z["vs"]))
    def fill(self, z, cp, k, q):
        """What this leg costs now: the ask when buying, the bid when selling; a future is a CALL and a PUT at one strike. None when nobody quotes it."""
        if not cp:
            k = min(z["K"], key=lambda x: abs(x - z["S"])); a, b = self.fill(z, 1, k, q), self.fill(z, -1, k, -q); return None if a is None or b is None else k + a - b
        x = z["C"].get((cp, k))
        if not x: return None
        p = x["ask"] if q > 0 else x["bid"]
        if p > 0 and x["bid"] > 0 and x["ask"] < 1.35 * x["bid"] + 2: return p
        return x["p"] if not self.A.is_open() and x["v"] > 0 and x["p"] > 0 else None
    # ---------- 1. market ----------
    def read(self, s):
        o, h, l, c, v = self.A.bars(s); h_ = {**EV["iv"].get(s, {}), **((self.A.get("hedge_iv") or {}).get(s, {}))}; h_ = dict(sorted(h_.items())[-300:]); X, Mo = self.expiries(s); n = self.A.now().date(); e = next(x for x in Mo if (x - n).days >= 8); z = self.chain(s, e); m = M.study(o, h, l, c, v, z["atm"], list(h_.values()) or None); d = {-1: {}, 1: {}}; C = z["C"]; near = [k for k in z["K"] if abs(k / z["S"] - 1) < .06]
        oi = lambda cp, f: sum(C[cp, k][f] for k in near); ce, pe, cc, pc = oi(1, "oi"), oi(-1, "oi"), oi(1, "ch"), oi(-1, "ch"); t = abs(cc) + abs(pc); fl = (pc - cc) / t if t > 0 else 0; pain = min(near, key=lambda x: sum(C[1, k]["oi"] * max(0, x - k) + C[-1, k]["oi"] * max(0, k - x) for k in near)); gx = sum((1 if cp > 0 else -1) * C[cp, k]["oi"] * H.greeks(z["S"], k, z["T"], self.vol(z, k), cp, q=z["q"])["gamma"] for k in near for cp in (1, -1)); m.update(s=s, n=NM[s], S=z["S"], F=round(z["F"], 1), t=z["t"], pcr=round(pe / ce, 2) if ce else None, oif=round(fl, 2), pain=pain, cw=max((k for k in near if k >= z["S"]), key=lambda k: C[1, k]["oi"], default=None), pw=max((k for k in near if k <= z["S"]), key=lambda k: C[-1, k]["oi"], default=None), gx="दबाने वाला" if gx > 0 else "तेज़ करने वाला", em=round(z["S"] * z["atm"] * math.sqrt(z["T"])), key=f"{m['dir']}|{m['hot']}", dte=(e - n).days); sd = z["atm"] * math.sqrt(z["T"]); m["skew"] = round(100 * H.skew(self.vol(z, z["S"] * (1 - sd)), self.vol(z, z["S"] * (1 + sd))), 1); L = []
        A = lambda n_, w, d_=0: L.append(dict(n=n_, w=w, d=d_)); vo, fo = m["vol"], m["fol"]
        A("Market Regime", m["dirn"], m["dir"]); A("Market Stage", m["stagen"], {2: 1, 4: -1}.get(m["stage"], 0)); A("Market Phase", m["phasen"], {"brk": 1, "brkd": -1}.get(m["phase"], 0)); A("Price Action", ", ".join(m["pa"]) or "आख़िरी दिन में ख़ास आकृति नहीं"); A("कंप्रेशन", f"{'हाँ' if m['comp'] else 'नहीं'}: रेंज साल के {m['bp']}% दिनों से चौड़ी" + (f", {m['box']} दिन से एक दायरे में" if m["box"] else ""))
        A("ब्रेकआउट और Follow-through", "पिछले 6 दिन में कोई नहीं" if not fo else f"{'ऊपर' if fo['dir'] > 0 else 'नीचे'} {fo['level']:,.0f} पर, {fo['age']} दिन पहले: " + ("टिका और आगे बढ़ा" if fo["ok"] else "टिका है, आगे बढ़ना बाकी" if fo["held"] else "टिका नहीं (नकली)") + (", retest हुआ" if fo["retest"] else ""), fo["dir"] if fo and fo["held"] else 0)
        A("Volume", f"आम दिन का {vo['rel']} गुना; चढ़ने और गिरने वाले दिनों का अनुपात {vo['ud']}" if vo["has"] else "सूचकांक का volume नहीं मिला", vo.get("flow", 0)); A("Order Flow (Option OI)", f"PUT − CALL का नया OI {100 * fl:+.0f}%; PCR {m['pcr']}", 1 if fl > .3 else -1 if fl < -.3 else 0); A("Volatility", f"IV {100 * z['atm']:.1f}%, असली चाल {100 * m['rv']:.1f}%" + (f", IV Percentile {m['ivp']}" if m["ivp"] is not None else f", IV Percentile के लिए अभी {len(h_)} दिन जमा") + f": {('कम', 'सामान्य', 'ज़्यादा')[m['hot']]}")
        A("Expected Move", f"±{m['em']:,} पॉइंट, {m['dte']} दिन में"); A("OI की दीवारें", f"नीचे {m['pw'] or 0:,.0f}, ऊपर {m['cw'] or 0:,.0f}; Max Pain {pain:,.0f}"); A("Gamma का असर", m["gx"] + " (माना कि dealers ने CALL ख़रीदे)"); A("Put Skew", f"{m['skew']:+.1f} अंक"); m["say"] = L; return m, z
    # ---------- 2 and 3. every strategy, priced and tested ----------
    def one(self, s, code, z, zf, sw, ww, m, cap, moves):
        lot, step = SYM[s]; S = z["S"]; at = round(S / step) * step; w = max(step, round(S * ww / step) * step); sh = max(step, round(S * z["atm"] * math.sqrt(z["T"]) * sw / step) * step); L = []; sp = []
        for q, cp, off, far in H.places(code, sh, w):
            y = zf if far else z
            if not y: return None
            k = float(at + off) if cp else 0.; p = self.fill(y, cp, k, q)
            if p is None: return None
            L.append(dict(H.leg(q, cp, k, p, y["T"], self.vol(y, k) if cp else .15), e=y["e"].isoformat()))
            if cp: x = y["C"][cp, k]; sp.append(H.wide(x["bid"], x["ask"]) if x["bid"] > 0 else .1)
        fee = H.charges(L, lot); r = H.profile(L, S, lot, fee, moves=moves, q=z["q"]); G = H.book(L, S, lot, q=z["q"]); st = H.stress([dict(n=s, L=L, S=S, lot=lot, q=z["q"])], START, cap, .02); mg = H.margin(L, S, lot, q=z["q"]); mg = mg["total"]
        return dict(code=code, n=H.STRAT[code][0], view=H.STRAT[code][1], page=H.STRAT[code][2], sw=sw, ww=ww, L=L, lot=lot, fee=round(fee), g={k: round(v, 5) for k, v in G.items()}, rs={k: round(v) for k, v in H.rupees(G, S).items()}, stress=st, mgn=mg, spread=round(max(sp or [0]), 3), rr=round(r["mg"] / r["ml"], 2) if r["mg"] and r["ml"] and r["ml"] > 0 else None, **{k: r[k] for k in ("net", "ml", "mg", "uL", "uG", "be", "pop", "ev", "bad", "curve")})
    def judge(self, x, m, cap):
        """The gates, in the order the owner asked for: fits the market, loss known and inside the limit, record, chance, stress, liquidity."""
        R = EV["st"].get(m["key"], {}).get(x["code"]); O = EV["all"].get(x["code"]); L = self.lesson(m["key"], x["code"]); a = m["dir"]; v = x["view"]; fit = v == "up" and a > 0 or v == "down" and a < 0 or v == "range" and a == 0 and m["phase"] not in ("brk", "brkd") or v == "big" and (m["comp"] or m["hot"] == 0); against = v == "up" and a < 0 or v == "down" and a > 0; same = R and R["sw"] == x["sw"] and R["ww"] == x["ww"]; ck = []; A = lambda n, ok, w: ck.append(dict(n=n, ok=bool(ok), w=w))
        A("बाज़ार की दिशा", not against, "बाज़ार की दिशा के साथ" if fit else "ट्रेंड के उलटा, आपका नियम मना करता है" if against else "दिशा के ख़िलाफ़ नहीं"); A("नुकसान की सीमा", x["ml"] is not None and x["ml"] <= cap, f"अधिकतम ₹{x['ml']:,.0f}, सीमा ₹{cap:,.0f}" if x["ml"] is not None else "नुकसान असीमित हो सकता है")
        A("इस हाल का पुराना रिकॉर्ड", same and R["ok"], "जाँच में 30 से कम सौदे" if not R else f"{R['win']}% जीत, औसत ₹{R['avg']:+,}, {R['n']} मौके" + ("" if R["ok"] else "; साबित नहीं") + ("" if same else "; रिकॉर्ड दूसरी चौड़ाई का है")); A("Paper का सबक", not (L["n"] >= 8 and L["sum"] < 0), f"{L['n']} सौदे, ₹{L['sum']:+,}" if L["n"] else "अभी कोई सौदा नहीं")
        A("फ़ायदे की संभावना", x["pop"] > 50, f"इसी हाल की पुरानी चालों से {x['pop']:.0f}%"); A("औसत नतीजा", x["ev"] > 0, f"₹{x['ev']:+,.0f}, सारे ख़र्च काटकर"); A("Stress Test A से G", x["stress"]["worst"] >= -1.3 * cap, f"सबसे बुरा: {x['stress']['name']}, ₹{x['stress']['worst']:,}"); A("ख़रीदार-बेचने वाले", x["spread"] <= .06, f"bid-ask का फ़र्क {100 * x['spread']:.1f}%")
        sc = (R["R"] * 100 if same and R["ok"] else -5) + (6 if fit else -20 if against else 0) + max(-10, min(10, 10 * x["ev"] / max(x["ml"] or 5 * cap, 1))) - (30 if x["ml"] is None or x["ml"] > cap else 0) + (L["sum"] / 1000 if L["n"] >= 5 else 0); x.update(ck=ck, ok=all(c["ok"] for c in ck), fit=bool(fit), score=round(sc, 1), rec=R and dict(R, same=bool(same)), all=O, ex=R["ex"] if same else "hold", can=bool(x["ml"] is not None and x["ml"] <= cap and x["spread"] <= .15)); return x
    def build(self, s):
        cap = min(self.A.cap(), .005 * START); m, z = self.read(s); _, Mo = self.expiries(s); n = self.A.now().date(); e = next(x for x in Mo if (x - n).days >= 12); far = next((x for x in Mo if x > e), None); z = self.chain(s, e)
        try: zf = self.chain(s, far) if far else None
        except Exception: zf = None
        N = max(2, round((e - n).days * 5 / 7)); mv = EV["mv"][s].get(m["key"]) or EV["mv"][s]["0|1"]; b = min((5, 10, 20), key=lambda k: abs(k - N)); mvs = np.array(mv[str(b)]) * math.sqrt(N / b); X = []
        for code in H.STRAT:
            R = EV["st"].get(m["key"], {}).get(code); T = ([(R["sw"], R["ww"])] if R else []) + [v for v in VAR if not R or v != (R["sw"], R["ww"])]; B = []
            for i, (a, b_) in enumerate(T[:3]):
                try: x = self.one(s, code, z, zf, a, b_, m, cap, mvs)
                except Exception as er: self.err["one"] = f"{code}: {type(er).__name__}"; x = None
                if x: B.append(self.judge(x, m, cap))
                if x and x["ok"]: break
            if B: X.append(max(B, key=lambda x: (x["ok"], x["score"])))
        X.sort(key=lambda x: (-x["ok"], -x["score"])); best = X[0] if X else None; dte = (e - n).days; st = H.stage(dte); go = bool(best and best["ok"])
        d = dict(go=go, code=best and best["code"], n=best and best["n"], w=f"{best['n']} लें" if go else "अभी रुकें", why=[c["n"] + ": " + c["w"] for c in best["ck"]] if go else ([f"सबसे पास {best['n']} है, पर " + "; ".join(c["n"] + ": " + c["w"] for c in best["ck"] if not c["ok"])] if best else ["option के भाव अभी अधूरे हैं"]))
        return dict(s=s, n=NM[s], m=m, e=e.isoformat(), far=far and far.isoformat(), dte=dte, stage=st, cap=cap, X=X, d=d, iv=round(100 * z["atm"], 2), ivf=zf and round(100 * zf["atm"], 2), q=round(100 * z["q"], 2), at=time.time(), greeks=self.grid(z), surf=dict(put=round(100 * self.vol(z, z["S"] * .95), 1), atm=round(100 * z["atm"], 1), call=round(100 * self.vol(z, z["S"] * 1.05), 1), event=self.event(z, zf)))
    @staticmethod
    def event(z, zf):
        """One-day jump that the near month holds above the far month (page 67, event hedging)."""
        if not zf or zf["atm"] >= z["atm"]: return 0
        x = z["atm"] ** 2 * z["T"] - zf["atm"] ** 2 * z["T"]; return round(100 * math.sqrt(max(x, 0)), 2)
    def grid(self, z):
        step = z["K"]; a = min(step, key=lambda k: abs(k - z["S"])); i = z["K"].index(a); out = []
        for k in z["K"][max(0, i - 5):i + 6]:
            for cp in (1, -1):
                x = z["C"][cp, k]
                if not x["m"]: continue
                v = self.vol(z, k); g = H.greeks(z["S"], k, z["T"], v, cp, q=z["q"]); it = H.split(x["m"], z["S"], k, cp); out.append(dict(k=k, t="CE" if cp > 0 else "PE", p=round(x["m"], 2), iv=round(100 * v, 1), i=round(it[0], 1), tv=round(it[1], 1), **{a_: float(f"{b:.4g}") for a_, b in g.items()}))
        return out
    # ---------- the whole book: pages 29-54, 85-94 ----------
    def books(self, cand=None):
        """Open trades of this department and index options elsewhere in the app; with none open, the best candidate stands in, and the screen says so."""
        P = [dict(n=p["sym"], L=p["now"], S=p["S"], lot=p["lot"], q=p.get("qy", 0.)) for p in self.pos() if p.get("now")]
        try: P += self.A.others(self) or []
        except Exception as e: self.err["others"] = type(e).__name__
        return (P, False) if P else ([dict(n=s, L=x["L"], S=self.V[s]["m"]["S"], lot=x["lot"], q=self.V[s]["q"] / 100) for s, x in cand], True) if cand else ([], True)
    def whole(self):
        r = DT.returns({s: DT.series(self.A.days(s), self.A.bars(s)[3]) for s in SYM}, keep=260)[1]          # both moves cover the same days
        if len(r) < 2: raise ValueError("NIFTY और BANKNIFTY के साझा दिन काफ़ी नहीं")
        a, b = r["NIFTY"], r["BANKNIFTY"]; cw = H.corr_watch(a, b); be = H.beta(cw[60], b[-60:].std(), a[-60:].std()); cap = min(self.A.cap(), .005 * START); cand = [(s, next((x for x in v["X"] if x["can"]), v["X"][0])) for s, v in self.V.items() if v.get("X")]; B, demo = self.books(cand); mvh = H.min_var(b, a)
        out = dict(demo=demo, corr={str(k): round(v, 2) if k != "broken" else v for k, v in cw.items()}, beta=round(be, 3), sd=[round(100 * float(x[-60:].std()), 2) for x in (a, b)], mv=round(mvh["h"], 3), he=round(100 * mvh["he"]), lots=H.lots(-mvh["h"] * self.V["BANKNIFTY"]["m"]["S"] * 30 / self.V["NIFTY"]["m"]["S"], 65) if len(self.V) > 1 else None)
        if not B: return out
        for x in B: x["beta"] = be if x["n"] != "NIFTY" else 1.
        G = [(x["n"], H.book(x["L"], x["S"], x["lot"], q=x["q"]), x) for x in B]; R = {}
        for nm, g, x in G:
            for k, v in H.rupees(g, x["S"]).items(): R[k] = R.get(k, 0) + v * (x["beta"] if k == "d1" else x["beta"] ** 2 if k == "g1" else 1)
        by = {}
        for nm, g, x in G:
            y = by.setdefault(nm, dict(n=NM.get(nm, nm), S=x["S"], delta=0., gamma=0., theta=0., vega=0.)); [y.__setitem__(k, y[k] + g[k]) for k in ("delta", "gamma", "theta", "vega")]
        for nm, y in by.items(): y["hedge"] = H.delta_hedge(y["delta"], SYM.get(nm, (1, 1))[0]); y.update({k: round(y[k], 4) for k in ("delta", "gamma", "theta", "vega")})
        st = H.stress(B, START, cap * max(1, len(B))); sdn, sdb = float(a[-60:].std()), float(b[-60:].std()); mb = []
        for nm in SYM:
            L = [x for x in B if x["n"] == nm]
            for i, x in enumerate(L): mb.append(dict(L=x["L"], S=x["S"], lot=x["lot"], q=x["q"], sd=sdn if nm == "NIFTY" else sdb, nm=nm))
        A_ = {nm: [l | dict(q=l["q"] * x["lot"]) for x in mb if x["nm"] == nm for l in x["L"]] for nm in SYM}; J = [dict(L=A_[nm], S=next(x["S"] for x in mb if x["nm"] == nm), lot=1, q=0., sd=sdn if nm == "NIFTY" else sdb) for nm in SYM if A_[nm]]; mc = H.monte(J, 10000, 5, max(-.95, min(.95, cw[60]))); hp = sum(np.array([H.pnl(x["L"], x["S"] * (1 + z), x["lot"], dt=1 / 365, q=x["q"]) - H.pnl(x["L"], x["S"], x["lot"], q=x["q"]) for z in (a if x["n"] == "NIFTY" else b)]) for x in B); pv = H.var_es(float(hp.std())); hv = H.hist_var(hp); sf = [H.surface(x["L"], x["S"], x["lot"], q=x["q"]) for x in B]; A = self.account(); mg = sum(H.margin(x["L"], x["S"], x["lot"], q=x["q"])["total"] for x in B); em = H.emergency(A["day"], START)
        W = H.optimise(np.cov(a, b), cap=1.); sells = R["day"] > 0; tr = H.triggers(dict(d1=R["d1"], band=.3 * cap, g1=R["g1"], v1=R["v1"], day=R["day"], sells=sells, cap=cap, broken=cw["broken"], mgn=mg / START, spread=None, used=em["used"])); out.update(rs={k: round(v) for k, v in R.items()}, by=by, stress=st, mc={k: round(v, 1) for k, v in mc.items()}, var=[round(x) for x in pv], hvar=[round(x) for x in hv], surf={k: round(sum(z[k] for z in sf)) for k in ("par", "skew", "term")}, mgn=mg, em=em, trig=tr, opt=[round(100 * float(x)) for x in W])
        S = self.V["NIFTY"]["m"]["S"]; z = next((v for k, v in self.c.items() if k[0] == "NIFTY" and k[1].isoformat() == self.V["NIFTY"]["e"]), None)
        if z:
            k = min(z["K"], key=lambda x: abs(x - .95 * S)); p = self.fill(z, -1, k, 1); v0 = z["atm"] ** 2; rv = self.V["NIFTY"]["m"]["rv"]; g = H.greeks(S, S, z["T"], z["atm"], 1, q=z["q"]); al = H.greeks(S, S * 1.02, z["T"], self.vol(z, S * 1.02), 1, q=z["q"]); g2 = H.greeks(S, S, z["T"] + 28 / 365, z["atm"], 1, q=z["q"]); tot = by.get("NIFTY"); ne = H.neutral(tot["delta"], tot["gamma"], tot["vega"], g, g2) if tot else None
            out["l4"] = dict(tail=p and dict(H.tail(S, k, p, 65, START), k=k, p=p), heston=[dict(k=float(round(S * (1 + x) / 50) * 50), bs=round(H.price(S, round(S * (1 + x) / 50) * 50, z["T"], self.vol(z, S * (1 + x)), -1 if x < 0 else 1, q=z["q"]), 1), h=round(H.heston(S, round(S * (1 + x) / 50) * 50, z["T"], -1 if x < 0 else 1, v0, 3., rv * rv * .5 + v0 * .5, .5, -.7, q=z["q"]), 1)) for x in (-.04, -.02, 0, .02, .04)], edge=H.vol_edge(z["atm"], rv, 65 * g["vega"]), band=round(H.band(S, 65 * abs(g["gamma"])), 1), scalp=round(H.scalp(65 * 2 * g["gamma"], S, rv, z["atm"])), even=r0(H.day_even(2 * g["theta"], 2 * g["gamma"])), neutral=ne and {k_: round(v_, 1) for k_, v_ in ne.items()}, disp=self.A.get("hedge_disp"))
        return out
    def dispersion(self):
        """Topic 6, twice a day: volatility of the index against ten large shares, equal weights (NSE no longer publishes the weights freely)."""
        N = "HDFCBANK ICICIBANK RELIANCE INFY BHARTIARTL LT ITC TCS AXISBANK SBIN".split(); V, c = [], []; z = self.chain("NIFTY", dt.date.fromisoformat(self.V["NIFTY"]["e"]))
        for s in N:
            try:
                e = z["e"]; j = self.A.nse("option-chain-v3", type="Equity", symbol=s, expiry=f"{e:%d-%b-%Y}")["records"]; S = float(j["underlyingValue"]); r = min((r for r in j["data"] if r.get("CE") and r.get("PE")), key=lambda r: abs(r["CE"]["strikePrice"] - S)); k = float(r["CE"]["strikePrice"]); p = [float(r[t]["lastPrice"] or 0) for t in ("CE", "PE")]; F = k + p[0] - p[1]; v = [H.iv(x, S, k, z["T"], cp, q=H.carry(S, F, z["T"])) for x, cp in zip(p, (1, -1))]; v = [x for x in v if x]
                if v: V.append(sum(v) / len(v))
            except Exception: pass
            time.sleep(1)
        if len(V) >= 7: r = H.implied_corr(z["atm"], [1 / len(V)] * len(V), V); self.A.put("hedge_disp", dict(r=round(r, 2), ix=round(100 * z["atm"], 1), avg=round(100 * sum(V) / len(V), 1), n=len(V), at=time.time()))
    def veto(self, s, side):
        """For the app's other agents: a reason when this index trade goes against what the department reads now, else None."""
        v = self.V.get(s)
        if not v or time.time() - self.at > 7200: return None
        m = v["m"]; f = m["fol"]
        if side and m["dir"] == -side: return f"हेजिंग विभाग: {NM[s]} में {m['dirn']}, यह सौदा उलटी तरफ़ है"
        if side and f and not f["held"] and f["dir"] == side: return f"हेजिंग विभाग: {NM[s]} का ब्रेक टिका नहीं (नकली)"
    # ---------- 5. Paper account ----------
    def pos(self, st="OPEN"): return [p for p in (self.A.get("hedge_pos") or []) if (p["st"] == "OPEN") == (st == "OPEN")]
    def save(self, P): self.A.put("hedge_pos", clean([p for p in P if p["st"] != "OPEN"][-400:] + [p for p in P if p["st"] == "OPEN"]))
    def account(self):
        P = self.A.get("hedge_pos") or []; O = [p for p in P if p["st"] == "OPEN"]; C = [p for p in P if p["st"] != "OPEN"]; d = self.A.now().date().isoformat(); w = [p for p in C if p["pnl"] > 0]; real = sum(p["pnl"] for p in C); op = sum(p.get("pnl", 0) for p in O); return dict(eq=round(START + real + op), real=round(real), open=round(op), n=len(C), win=round(100 * len(w) / len(C)) if C else None, day=round(sum(p["pnl"] for p in C if p.get("xd") == d) + sum(p.get("pnl", 0) - p.get("p0", 0) for p in O)), gain=round(sum(p["pnl"] for p in w)), lost=round(sum(p["pnl"] for p in C if p["pnl"] <= 0)))
    def lesson(self, key, code): C = [p for p in self.pos("CLOSED") if p["key"] == key and p["code"] == code]; return dict(n=len(C), sum=round(sum(p["pnl"] for p in C)))
    def take(self, s, code, auto=False):
        """Open the strategy at the present ask and bid. The numbers are made afresh, never taken from the screen."""
        with self.lock:
            n = self.A.now()
            if not self.A.is_open() or n.time() < dt.time(9, 25) or n.time() > dt.time(15, 10): return False, "सौदा बाज़ार के समय 9:25 से 3:10 के बीच ही बनेगा"
            no = self.A.halted()
            if no: return False, no
            A = self.account()
            if A["day"] <= -.015 * START: return False, "दिन की 1.5% सीमा लग चुकी है"
            if any(p["sym"] == s for p in self.pos()): return False, f"{NM[s]} में हेज सौदा पहले से खुला है"
            self.c.pop((s, dt.date.fromisoformat(self.V[s]["e"])), None) if s in self.V else None; v = self.V[s] = clean(self.build(s)); x = next((x for x in v["X"] if x["code"] == code), None)
            if not x: return False, "इस strategy के सारे हिस्सों का भाव अभी नहीं है"
            if auto and not x["ok"]: return False, "शर्तें पूरी नहीं"
            if not x["can"]: return False, f"नुकसान सीमा से बाहर या भाव का फ़र्क बड़ा: अधिकतम {'असीमित' if x['ml'] is None else '₹' + format(round(x['ml']), ',')}, सीमा ₹{v['cap']:,.0f}। नहीं लिया"
            p = dict(id=int(time.time() * 1000), st="OPEN", sym=s, code=code, n=x["n"], view=x["view"], key=v["m"]["key"], state=[v["m"]["dirn"], v["m"]["stagen"], v["m"]["phasen"]], L=x["L"], now=x["L"], lot=x["lot"], S0=v["m"]["S"], S=v["m"]["S"], qy=v["q"] / 100, ml=x["ml"], mg=x["mg"], be=x["be"], pop=x["pop"], net=x["net"], fee=x["fee"], mgn=x["mgn"], ex=x["ex"], atr=v["m"]["atr"], e=v["e"], d=n.date().isoformat(), at=time.time(), pnl=-x["fee"], p0=0, best=0., top=v["m"]["S"], g=x["g"], auto=auto, why=[c["n"] + ": " + c["w"] for c in x["ck"]], order=H.order_of(x["L"]), log=[]); self.save((self.A.get("hedge_pos") or []) + [p]); w = f"हेजिंग विभाग (Paper): {NM[s]} {x['n']}, अधिकतम नुकसान ₹{x['ml']:,.0f}, फ़ायदा {'असीमित' if x['uG'] else '₹' + format(round(x['mg']), ',')}"; self.A.log(w); return True, w
    def value(self, p):
        """Close it now: sold legs bought back at the ask, bought legs sold at the bid."""
        V, L = 0., []
        for l in p["L"]:
            e = dt.date.fromisoformat(l["e"]); 
            if l["cp"] and e < self.A.now().date(): V += l["q"] * H.intrinsic(p["S"], l["K"], l["cp"]); continue
            z = self.chain(p["sym"], e); p["S"] = z["S"]; p["qy"] = z["q"]; a = self.fill(z, l["cp"], l["K"], -l["q"])
            if a is None: x = z["C"].get((l["cp"], l["K"])) or {}; a = H.price(z["S"], l["K"], z["T"], self.vol(z, l["K"]), l["cp"], q=z["q"]) if l["cp"] else z["F"]; a = max(.05, a * (1 - .02 * l["q"])) if l["cp"] else a
            V += l["q"] * a; L.append(dict(l, p=a, T=z["T"], v=self.vol(z, l["K"]) if l["cp"] else .15))
        return V, L
    def manage(self, p):
        n = self.A.now(); day = n.date().isoformat(); V, L = self.value(p); 
        if p.get("pd") != day: p["p0"], p["pd"] = (p["pnl"] if p["d"] != day else 0), day
        p["now"] = L or p["now"]; p["pnl"] = round((V - sum(l["q"] * l["p"] for l in p["L"])) * p["lot"] - p["fee"]); p["best"] = max(p["best"], p["pnl"]); p["g"] = {k: round(v, 5) for k, v in H.book(p["now"], p["S"], p["lot"], q=p["qy"]).items()}; s = dict(up=1, down=-1).get(p["view"], 0); p["top"] = max(p["top"] * (s or 1), p["S"] * (s or 1)) * (s or 1); dte = (dt.date.fromisoformat(p["e"]) - n.date()).days; w = None; a = p["atr"]
        if p.get("flag"): w = "आपने बंद किया"
        elif self.A.get("hedge_kill"): w = "Kill Switch"
        elif p["ml"] and p["pnl"] <= -.6 * p["ml"] and p["ex"] in ("stop",): w = "आधा नुकसान पहुँचा, नियम से बाहर"
        elif p["mg"] and p["pnl"] >= .6 * p["mg"] and p["ex"] == "stop": w = "60% फ़ायदा मिला"
        elif p["ex"] == "trail" and s and (p["S"] - p["S0"]) * s < -1.5 * a: w = "ट्रेंड टूटा"
        elif p["best"] >= .5 * (p["mg"] or 9e9) and p["pnl"] <= .5 * p["best"]: w = "बना हुआ आधा फ़ायदा वापस जा रहा था"
        elif dte <= (0 if p["ex"] == "exp" else 4) and n.time() >= dt.time(14, 45): w = "तय दिन पूरा (expiry के पास)"
        if w: p.update(st="CLOSED", xw=w, xd=day, xt=time.time()); self.A.log(f"हेजिंग विभाग (Paper): {NM[p['sym']]} {p['n']} बंद, ₹{p['pnl']:+,}। {w}")
    def close(self, i):
        with self.lock:
            P = self.A.get("hedge_pos") or []; p = next((p for p in P if p["id"] == i and p["st"] == "OPEN"), None)
            if not p: return False, "यह सौदा खुला नहीं है"
            if not self.A.is_open(): return False, "बाज़ार खुलने पर बंद होगा"
            p["flag"] = True; self.manage(p); self.save(P); return True, f"{p['n']} बंद, ₹{p['pnl']:+,}"
    # ---------- the round ----------
    def tick(self):
        op = self.A.is_open(); n = self.A.now()
        if op:
            with self.lock:
                P = self.A.get("hedge_pos") or []; [self.manage(p) for p in P if p["st"] == "OPEN"]; self.save(P)
        if time.time() - self.at < (300 if op else 3600) and self.V: return
        for s in SYM:
            try: self.V[s] = clean(self.build(s)); self.err.pop(s, None)
            except Exception as e: self.err[s] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
        self.at = time.time()
        if n.time() >= dt.time(15, 20):
            h = self.A.get("hedge_iv") or {}
            for s, v in self.V.items(): d = dt.datetime.strptime(v["m"]["t"], "%d-%b-%Y %H:%M:%S").date().isoformat(); h.setdefault(s, {})[d] = round(v["iv"] / 100, 4); h[s] = dict(sorted(h[s].items())[-300:])
            self.A.put("hedge_iv", h)
        if self.V:
            try: self.W = clean(self.whole()); self.err.pop("whole", None)
            except Exception as e: self.err["whole"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
        if op and not self.A.get("hedge_off"):
            for s, v in list(self.V.items()):
                if v["d"]["go"] and not any(p["sym"] == s and (p["st"] == "OPEN" or p["d"] == n.date().isoformat()) for p in self.A.get("hedge_pos") or []): self.take(s, v["d"]["code"], True)
        d = self.A.get("hedge_disp") or {}
        if self.V.get("NIFTY") and time.time() - d.get("at", 0) > 43200 and time.time() - self.last.get("disp", 0) > 7200: self.last["disp"] = time.time(); self.dispersion()
    def run(self, wait=40):
        time.sleep(wait)
        while True:
            try: self.tick(); self.err.pop("tick", None)
            except Exception as e: self.err["tick"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(60)
    def view(self): return dict(at=self.at, sym=list(self.V.values()), whole=getattr(self, "W", None), acc=self.account(), open=self.pos()[::-1], closed=[{k: p.get(k) for k in ("sym", "n", "d", "xd", "pnl", "xw", "state", "ml")} for p in self.pos("CLOSED")[::-1][:30]], off=bool(self.A.get("hedge_off")), kill=bool(self.A.get("hedge_kill")), is_open=self.A.is_open(), cap=min(self.A.cap(), .005 * START), ev=dict(wf=EV["wf"], n=EV["n"], a=EV["a"], b=EV["b"], all={k: dict(v or {}, n_=H.STRAT[k][0]) for k, v in EV["all"].items()}, rule=EV["rule"]), err=self.err)
    def health(self): return dict(age=int(time.time() - self.at) if self.at else None, n=len(self.V), open=len(self.pos()), err=list(self.err))
