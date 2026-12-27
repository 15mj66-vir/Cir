"""Trading the Greeks on NIFTY and SENSEX options inside the day (28 Dec 2026, the owner's order: algos that trade delta, gamma, theta, vega and alpha).
Delta is the NIFTY-SENSEX engine itself (index50.py). Alpha is no Greek: it is what a rule earns beyond the market; the figures below are that measure. Here are the other three, five algos, each the best of its kind on the years before 2025 and then judged on 2025-26 (greek50.json; real one-minute premiums, costs taken off, one lot).
Only theta on the expiry day held: a credit spread with the move, sold when a setup breaks a whole range of yesterday away. It trades the paper account. The other four were too weak or lost after 2025 (of 9,814 rules that buy both sides, one earned in both indices before and after), so they are only watched: their trades are followed and written down, at one lot, and touch no account until the owner switches them on. Keeping a bought pair delta-neutral with the future (gamma scalping) lost about 1,000 rupees a day to costs and is not built.
Every trade has bought wings or is bought outright, so its largest loss is known; nothing is carried overnight; it can send no order."""
import datetime as dt, json, os, threading, time, traceback
import numpy as np
import data as D, index50 as X
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greek50.json"))); FEE, COST, OUT, START, DAY, CAP = 47.2, .00175, 360, 1e6, .015, 5000.
# legs: bought or sold, 1 CALL / -1 PUT, strikes from the money
FORM = dict(straddle=[(1, 1, 0), (1, -1, 0)], strangle2=[(1, 1, 2), (1, -1, -2)], fly4=[(-1, 1, 0), (-1, -1, 0), (1, 1, 4), (1, -1, -4)], condor2_4=[(-1, 1, 2), (-1, -1, -2), (1, 1, 4), (1, -1, -4)])
A = dict(theta=dict(g="Theta", n="Expiry के दिन Credit Spread", w="Expiry के दिन कोई setup कल के दायरे से काफ़ी बाहर टूटे, तो चाल की उलटी तरफ़ का ATM option बेचना और 2 strike दूर वाला ख़रीदना। समय घटने से फ़ायदा।", x="3:15 पर बाहर", on=True),
    theta_side=dict(g="Theta", n="Expiry के दिन Iron Condor", w="Expiry के दिन 10:15 पर बाज़ार छोटे दायरे में हो, तो दोनों तरफ़ option बेचना, hedge के साथ।", x="जमा premium का 30% घाटा होते ही, या 3:15 पर"),
    gamma=dict(g="Gamma", n="Expiry के दिन Long Strangle", w="Expiry के दिन 11:15 पर premium में बड़ी चाल की उम्मीद हो, तो CALL और PUT दोनों ख़रीदना। तेज़ चाल से फ़ायदा।", x="premium का 30% घाटा या 60% फ़ायदा, या 3:15 पर"),
    vega_buy=dict(g="Vega", n="सस्ता Straddle ख़रीदना", w="1:45 पर premium सस्ता हो और भाव compression में हो, तो ATM CALL और PUT दोनों ख़रीदना। IV या चाल बढ़ने से फ़ायदा।", x="25% घाटा, या ऊपर से 15% लौटे, या 3:15 पर"),
    vega_sell=dict(g="Vega", n="महँगा premium बेचना, Iron Fly", w="10:45 पर premium बहुत महँगा हो और बाज़ार काफ़ी चल चुका हो, तो ATM CALL और PUT बेचना, hedge के साथ। IV घटने से फ़ायदा।", x="3:15 पर"))
def done(k, g, top, pr):
    """The way out of each kind, all measured against the premium paid or taken."""
    if k == "trail": return "फ़ायदा लौटने लगा" if top > .15 * pr and g < top - .15 * pr else "नुकसान की हद" if g <= -.25 * pr else None
    if k == "t30": return "लक्ष्य पूरा" if g >= .3 * pr else None
    if k in ("s30", "s30t60") and g <= -.3 * pr: return "नुकसान की हद"
    return "लक्ष्य पूरा" if k == "s30t60" and g >= .6 * pr else None
def fits(k, r, sd):
    """What the place lacks for a rule, None for nothing. k: candles until now, sd: ATM CALL and PUT together, in points."""
    b = k.b + 1; q = sd / k.adr
    if r["prem"] == "dear" and not q >= r["lim"]: return "premium अभी उतना महँगा नहीं"
    if r["prem"] == "cheap" and not q <= r["lim"]: return "premium सस्ता नहीं"
    g = (float(k.h[k.d, :b].max()) - float(k.l[k.d, :b].min())) / k.adr; c = min([k.tight(m, b)[0] for m in (12, 24) if b >= m] or [9.])
    return {"tight": None if c < .85 else "भाव compression में नहीं", "small": None if g < .5 else "बाज़ार का दायरा बड़ा हो चुका", "big": None if g > .8 else "बाज़ार अभी ज़्यादा नहीं चला", "any": None}[r["mk"]]
class Greeks(X.Index50):
    BOOK, TITLE = "GREEK", "Greeks की algo टीम"
    def __init__(self, E): super().__init__(E); self.w = {}
    def chain(self, s, n, age=10): return self.E.i50.chain(s, n, age)
    def off(self): return bool(self.s.get("greek_off"))
    def on(self, a): v = (self.s.get("greek_on") or {}).get(a); return A[a].get("on", False) if v is None else bool(v)
    def turn(self, a, v):
        if a not in A: raise ValueError("यह algo नहीं है")
        self.s.set("greek_on", {**(self.s.get("greek_on") or {}), a: bool(v)}); self.s.log("owner", f"Greeks की टीम, {A[a]['n']}: " + ("Paper खाते से सौदे चालू" if v else "अब सिर्फ़ निगरानी"))
    def real(self, st): return [p for p in self.P(st) if not p.get("watch")]
    def eq(self): return START + sum(p["pnl"] for p in self.real("CLOSED")) + sum(self.gain(p) for p in self.real("OPEN"))
    def gain(self, p): L = p["legs"]; return sum(l["b"] * (l["x"] - l["e"]) - COST * (l["x"] + l["e"]) for l in L) * p["q"] - FEE * len(L)
    def prices(self, C, L):
        """The price at which each leg can be closed now, or None when one is missing."""
        R = []
        for l in L:
            z = C.get((l["K"], l["cp"])); v = z and (z["bid"] if l["b"] > 0 else z["ask"])
            if l["b"] > 0 and z and not v and z["ask"]: v = 0.          # nobody bids for a worthless wing: it counts as nothing
            if v is None or not v and l["b"] < 0: return None
            R.append(v)
        return R
    def end(self, p, why):
        p.update(status="CLOSED", xw=why, closed=time.time()); p["pnl"] = self.gain(p); p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p)
        if not p.get("watch"): self.s.log("trade", f"{self.TITLE}: {p['label']} बंद, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}"); self.tell(f"{p['label']} बंद: {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}", why + "। Paper सौदा।")
    def manage(self, p, S, n):
        m = n.hour * 60 + n.minute - 555; today = p["day"] == n.date().isoformat(); over = not today or m >= OUT; e = dt.date.fromisoformat(p["exp"])
        if S is not None and today: p["last"] = float(S[-1])
        try: c = self.chain(p["sym"], n, 8) if today else None; v = self.prices(c[1], p["legs"]) if c and c[2] == e and time.time() - c[3] < 240 else None
        except Exception: v = None
        if v is None:
            if not today or m >= OUT + 5:
                for l in p["legs"]: l["x"] = max(0., (p["last"] - l["K"]) * l["cp"])
                self.end(p, "दिन ख़त्म, option का भाव नहीं आया; index से निकली कम से कम क़ीमत पर हिसाब")
            else: self.s.put(p)
            return
        for l, x in zip(p["legs"], v): l["x"] = x
        g = sum(l["b"] * (l["x"] - l["e"]) for l in p["legs"]); p["top"] = max(p["top"], g); w = self.E.emergency() or ("आपने बंद किया" if p.get("flag") else None) or done(p["ex"], g, p["top"], p["pr"]) or ("3:15, दिन ख़त्म" if over else None)
        self.end(p, w) if w else self.s.put(p)
    def one(self, s, n):
        I = self.E.i50; S = I.S.get(s); m = n.hour * 60 + n.minute - 555
        if S is not None and (I.at.get(s, -9) != len(S) - 1 or m - len(S) > 3): S = None          # yesterday's or old minutes
        for p in [p for p in self.P() if p["sym"] == s]: self.manage(p, S, n)
        if S is None or len(S) < 35 or m >= 335: return
        T = [p for p in self.P() + self.P("CLOSED") if p["day"] == n.date().isoformat()]; had = {p["algo"] for p in T if p["sym"] == s}; say = lambda a, w: self.w.__setitem__(f"{a}:{s}", w); ex = self.expiry(s, n.date()) == n.date(); k = None
        for a in A:
            r = EV[a]
            if a in had: continue
            if bool(r["exp"]) != ex: say(a, "आज expiry नहीं है" if r["exp"] else "आज expiry है, यह algo बाकी दिनों की है"); continue
            if a != "theta" and not r["t"] < m <= r["t"] + 4: say(a, "समय का इंतज़ार" if m <= r["t"] else "आज का समय निकल गया"); continue
            k = k or I.book(s, n, S); ch = self.chain(s, n, 25)
            if not ch or time.time() - ch[3] > 240: say(a, "option का ताज़ा भाव नहीं मिला"); continue
            C, st, x = ch[1], X.IDX[s]["step"], float(S[-1]); K = round(x / st) * st; mid = lambda K, cp: (lambda z: (z["bid"] + z["ask"]) / 2 if z and z["bid"] and z["ask"] else 0)(C.get((float(K), cp))); sd = mid(K, 1) + mid(K, -1) if mid(K, 1) and mid(K, -1) else None; d = 0
            if a == "theta":
                F = [f for f in X.fire(k, X.EV["th"][s]) if f[0] == k.b and k.out(float(k.c[k.d, k.b])) * f[1] > 1]
                if not F or m - (k.b + 1) * 5 > 3: say(a, "setup का इंतज़ार"); continue
                d = F[0][1]; Z = [(-1, -d, 0), (1, -d, -2 * d)]
            else:
                bad = "premium का भाव नहीं मिला" if not sd else fits(k, r, sd)
                if bad: say(a, bad); continue
                Z = FORM[r["form"]]
            say(a, self.enter(s, n, a, d, Z, C, K, x, ch[2], T))
    def enter(self, s, n, a, d, Z, C, K, x, e, T):
        st = X.IDX[s]["step"]; L = []; r = EV[a]; lot = self.lot(s, e)
        for b, cp, o in Z:
            z = C.get((float(K + o * st), cp)); v = z and (z["ask"] if b > 0 else z["bid"])
            if not v: return "एक strike का भाव नहीं मिला"
            if z["bid"] and z["ask"] and z["ask"] - z["bid"] > max(.05 * z["ask"], 1.): return "Bid-Ask का फ़र्क बहुत बड़ा"
            L.append(dict(b=b, cp=cp, K=float(K + o * st), e=float(v), x=float(v)))
        net = sum(l["b"] * l["e"] for l in L); sold = net < 0; pr = abs(net); wing = abs(Z[-1][2] - (0 if a == "theta" else Z[1][2])) * st if sold else 0; ml = ((wing - pr) if sold else pr) * lot; plan = ml if sold or r["ex"] not in ("trail", "s30", "s30t60") else (.25 if r["ex"] == "trail" else .3) * ml
        if pr <= 1 or ml <= 0: return "इस भाव पर सौदा नहीं बनता"
        if plan + FEE * len(L) > CAP: return f"एक lot में भी ₹{plan:,.0f} का नुकसान हो सकता है, सीमा ₹{CAP:,.0f}"
        watch = not self.on(a)
        if not watch:
            if self.off(): return "नए सौदे आपने बंद किए हैं"
            if self.E.halted(): return "नए सौदे अभी रुके हैं"
            Q = [p for p in T if not p.get("watch")]
            if sum(p.get("pnl", self.gain(p)) for p in Q) - CAP * (1 + len(self.real("OPEN"))) < -DAY * START: return "आज के नुकसान की हद पास है"
            t = next((t for t, y, v in __import__("council").held(self.E) if y == s and v * d < 0), None)
            if t: return f"{t} उलटी तरफ़ सौदा रखे है"
        p = dict(sym=s, mkt="OPT", side=d, algo=a, watch=watch, K=float(K), legs=L, exp=e.isoformat(), label=f"{X.IDX[s]['n']} {A[a]['n']}", e=pr, px=pr, q=lot, lots=1, S=x, last=x, top=0., pr=pr, ex=r["ex"], ml=ml, r0=plan + FEE * len(L), day=n.date().isoformat(), at=time.time(), room=dict(ok=True, f=0, g=0, why="Greeks की टीम अपने पाँच साल की जाँच वाले नियम से चलती है", kn="", at=time.time(), talk=[]))
        try: self.s.addpos(p, self.BOOK, "OPEN")
        except ValueError as e_: return str(e_)
        w = ", ".join(f"{l['K']:,.0f} {'CALL' if l['cp'] > 0 else 'PUT'} {'ख़रीदा' if l['b'] > 0 else 'बेचा'} ₹{l['e']:,.2f}" for l in L)
        if not watch: self.s.log("trade", f"{self.TITLE}: {p['label']}। {w}। सबसे ज़्यादा नुकसान ₹{ml:,.0f}"); self.tell(f"{p['label']} लिया", f"{w}। सबसे ज़्यादा नुकसान ₹{ml:,.0f}। Paper सौदा।")
        return "सौदा लिया" if not watch else "निगरानी में सौदा शुरू, खाते से नहीं"
    def expiry(self, s, d): return self.E.i50.expiry(s, d)
    def tick(self, n):
        if not D.nse_open(n): return
        with self.lock:
            for s in X.IDX:
                try: self.one(s, n); self.E.err.pop("Greeks " + X.IDX[s]["n"], None)
                except Exception as e: self.E.err["Greeks " + X.IDX[s]["n"]] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
    def view(self):
        f = lambda p: dict(id=p["id"], n=p["label"], d=p["day"], watch=bool(p.get("watch")), pnl=round(p.get("pnl", self.gain(p))), ml=round(p["ml"]), xw=p.get("xw"), L=[[l["b"], l["K"], l["cp"], round(l["e"], 2), round(l["x"], 2)] for l in p["legs"]]); C = self.P("CLOSED"); op = D.nse_open(); R = []
        for a, v in A.items():
            c = [p for p in C if p["algo"] == a]; R.append(dict(k=a, g=v["g"], n=v["n"], w=v["w"], x=v["x"], on=self.on(a), a=EV[a]["a"], b=EV[a]["b"], now={X.IDX[s]["n"]: self.w.get(f"{a}:{s}") for s in X.IDX} if op else {}, live=[len(c), round(sum(p["pnl"] for p in c))]))
        return dict(off=self.off(), eq=round(self.eq()), rows=R, open=[f(p) for p in self.P()], closed=[f(p) for p in C[::-1][:20]])
    def health(self): return dict(on=[a for a in A if self.on(a)], open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()))
