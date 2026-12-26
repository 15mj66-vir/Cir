"""The risk desk of the agents' option account: the seventeen risk tools of the owner's Super Hub (akhandRisk, riskEngine, profitProtectionEngine, akhandSafety, profitMaximizationEngine), worked on this app's own open and finished trades.
Gates stop a new trade; the others only show a number. Nothing here can raise the owner's 0.5% a trade or 1.5% a day, and exits are never stopped."""
import datetime as dt, math
import numpy as np, data as D, dates as DT
CAP, TRADE, DAY = 2e6, .005, .015
rp = lambda x: f"₹{abs(x):,.0f}"
class Shield:
    def __init__(self, E): self.E = E
    @property
    def P(self): return [p for p in self.E.s.pos("ARENA", "OPEN") if p["agent"] == "both" and p["mkt"] == "OPT"]
    def closes(self, s):
        """{day: close} of one name, or None. The days travel with the prices, so that two names are never matched by position."""
        f = self.E.both.feats(s, D.now())
        if f is None: return None
        H = self.E.H; d = f.get("d") if f.get("d") is not None else [H.days[i].toordinal() for i in f["ix"]] if f.get("ix") is not None else None; return DT.series(d, f["c"]) if d is not None else None
    def same(self, L, n=250, need=60):
        """Moves of these names over the same days: {name: moves}. A name without enough history, or with an old last price, is missing from the answer; the callers count it as full risk."""
        P = {s: self.closes(s) for s in dict.fromkeys(L)}; P = {s: p for s, p in P.items() if p}; return DT.returns(P, need, keep=n)[1] if P else {}
    # ---------- gates before a new trade ----------
    def gate(self, s, di, ml, mgn, b):
        """None when the trade may go on, else the reason. ml: planned loss, mgn: money it holds, b: the account."""
        if not all(map(math.isfinite, (ml, mgn))) or ml <= 0: return "जोखिम का हिसाब नहीं बैठा"
        if self.E.halted(): return self.E.halted()
        if s in (self.E.s.get("kill_syms") or []): return "आपने इस नाम में सौदे रोके हैं"
        if ml > TRADE * b["eq"] + 1: return f"जोखिम {rp(ml)}, सीमा {rp(TRADE * b['eq'])}"
        if b["day"] - ml < -DAY * CAP: return f"यह सौदा हारे तो आज का नुकसान 1.5% ({rp(DAY * CAP)}) पार हो जाएगा"
        if b["used"] + mgn > b["eq"]: return "खाते में इतनी margin नहीं बची"
        if di:
            for p in self.P:
                X = self.same([s, p["sym"]], 120); a, r = X.get(s), X.get(p["sym"])
                if p["dir"] == di and a is not None and a.std() and r is not None and r.std() and np.corrcoef(a, r)[0, 1] > .8: return f"{p['sym']} का सौदा खुला है और दोनों लगभग साथ चलते हैं"
        j = self.together(s, di, ml)
        if j and j[1] > DAY * CAP and j[1] > j[0]: return f"खुले सौदे साथ चलते हैं; इसे जोड़ने पर मिला-जुला जोखिम {rp(j[1])}, दिन की सीमा {rp(DAY * CAP)}"
    def together(self, s=None, di=0, ml=0.):
        """Joint risk of the open trades, and with one more: planned losses added up through their correlation, not one by one. A trade without direction, or a name without history, counts in full. None without open trades."""
        import corrlab as CL
        P = self.P; L = [(p["sym"], p["dir"], p["ml"]) for p in P] + ([(s, di, ml)] if s else [])
        if not P: return None
        Z = self.same([a for a, *_ in L], 120); X = [Z.get(a) for a, *_ in L]; n = len(L); C = np.ones((n, n))
        for i in range(n):
            for k in range(i):
                a, b = X[i], X[k]; C[i, k] = C[k, i] = np.corrcoef(a, b)[0, 1] * L[i][1] * L[k][1] if L[i][1] and L[k][1] and a is not None and b is not None and a.std() and b.std() else 1.
        z = np.array([x[2] for x in L], float); m = len(P); return CL.joint(z[:m], C[:m, :m]), CL.joint(z, C)
    @staticmethod
    def assess(r, rec=None):
        """His rule of 25 Dec 2026: the risk is judged first, and a trade that is more likely to lose is not entered. r: the trade laid out at the present prices; rec: the tested record of its kind. Returns the reasons against it."""
        W = []
        if r.get("pop") is not None and r["pop"] <= 50: W.append(f"जीत की संभावना {r['pop']}%, यानी हारने की ज़्यादा या बराबर")
        if r.get("ev") is not None and r["ev"] <= 0: W.append("खर्च काटकर इस भाव पर औसत नतीजा घाटे का")
        if r.get("uL"): W.append("नुकसान की पक्की सीमा नहीं")
        if rec is not None and not rec.get("ok"): W.append("पुराने असली भाव की जाँच में प्रॉफिट नहीं टिका")
        return W
    # ---------- the open trades under a move ----------
    def move(self, p, r):
        """Gain or loss of one trade if its share moves by the ratio r tomorrow, never beyond the loss its hedge allows."""
        from assess import value
        f = self.E.both.feats(p["sym"], D.now())
        if f is None: return None
        S = float(f["c"][-1]); v = max(.12, float(f["atr"][-1]) / S * 16); T = max(1, (dt.date.fromisoformat(p["exp"]) - D.now().date()).days) / 365; g = (value(p["legs"], S * r, max(T - 1 / 365, 1 / 3650), v) - value(p["legs"], S, T, v)) * p["q"]; return g if p.get("naked") else max(g, -2 * p["ml"])
    def book(self, r): return sum(self.move(p, r) or 0 for p in self.P)
    def tools(self):
        import train as TR
        E = self.E; P = self.P; C = [p for p in E.s.pos("ARENA", "CLOSED") if p["agent"] == "both"]; b = E.both.book(); n0 = len(C); own = n0 >= 30; R = np.array([p["R"] for p in C] if own else [TR.leave(i, TR.BASE)[0] for i in np.where(TR.G == 2)[0]], float); src = f"ऐप के {n0} सौदों से" if own else f"{len(R)} पुराने असली सौदों से (ऐप के अभी {n0} ही सौदे पूरे हुए)"; w, l = R[R > 0], R[R <= 0]; O = []
        def add(i, n, v, t, gate=False): O.append(dict(id=i, n=n, v=v, t=t, gate=gate))
        risk = sum(p["ml"] for p in P); none = "अभी कोई खुला ऑप्शन सौदा नहीं"
        add("RiskEngine", "केंद्रीय रिस्क गेट", f"{rp(b['day'])} {'घाटा' if b['day'] < 0 else 'फ़ायदा'} आज", f"हर नए सौदे से पहले: एक सौदे में {rp(TRADE * CAP)}, दिन में {rp(DAY * CAP)}। नया सौदा हारे और दिन की सीमा टूटे, तो पहले ही रोक देता है।", True)
        add("T-296", "कितनी quantity", rp(TRADE * b["eq"]), "एक लॉट का जोखिम इससे ज़्यादा हो तो सौदा नहीं।", True)
        add("Safety", "Kill Switch और भाव की ताज़गी", "रुका है" if E.arena.off() else "चालू", "सब एजेंट, एक एजेंट या एक नाम रोका जा सकता है। पुराने या अनुमानित भाव पर सौदा नहीं।" + (f" रोके गए नाम: {', '.join(E.s.get('kill_syms'))}" if E.s.get("kill_syms") else ""), True)
        add("Night", "रात का हेज", f"{sum(bool(p.get('naked')) for p in P)} नेकेड खुले", "3:00 बजे हर नेकेड सौदे में हेज जुड़ता है। नुकसान सीमा में न बँधे तो उसी दिन बंद।", True)
        add("ProfitProtection", "फ़ायदे की रक्षा", "40%", "बड़े फ़ायदे का 40% लौटते ही सौदा बंद। लक्ष्य का 85% मिलते ही फ़ायदा ले लेता है।", True)
        add("T-093", "structure और ATR stop", "1 ATR", "setup के स्तर से 1 ATR पार बंद होने पर सौदा ख़त्म।", True)
        bn = E.s.get("bands") or {}; add("T-817", "Circuit Band और Index Halt", f"{sum(v <= 5 for v in bn.values()):,} शेयर" if bn else "सूची आ रही है", "इन शेयरों में रोज़ की सीमा 5% या कम है। भाव वहाँ अटके तो stop नहीं लगता, इसलिए इनमें सौदा नहीं। NIFTY 10% गिरे तो उस दिन नया सौदा नहीं।", True)
        k = len(P); hh = None
        if k > 1:
            Z = self.same([p["sym"] for p in P], 120); X = [Z.get(p["sym"]) for p in P]; ok = [i for i, x in enumerate(X) if x is not None and x.std()]
            if len(ok) > 1:
                sg = np.array([P[i]["dir"] or 1 for i in ok], float); M = np.array([X[i] for i in ok]) * sg[:, None]; q = np.array([P[i]["ml"] for i in ok], float); q /= q.sum(); cv = np.cov(M); hh = (q @ np.sqrt(np.diag(cv))) ** 2 / (q @ cv @ q); e = np.linalg.eigvalsh(np.corrcoef(M))[-1] / len(ok)
        add("T-100", "एक जैसे सौदों की भीड़", "—" if hh is None else f"{min(k, max(1, hh)):.1f} / {k}", none if not k else "एक ही सौदा है" if hh is None else f"{k} सौदे असल में इतने अलग सौदों जितना फैलाव देते हैं। 0.8 से ज़्यादा साथ चलने वाला नाम नहीं लेता।", True)
        jt = self.together(); add("T-834", "सब सौदों का मिला-जुला जोखिम", rp(jt[0]) if jt else "—", f"आपसी मेल जोड़कर। नया सौदा इसे {rp(DAY * CAP)} से ऊपर ले जाए तो नहीं लिया जाता। उल्टी दिशा के सौदे इसे घटाते हैं।" if jt else none, True)
        add("PMIE", "अच्छे सौदे पहले", "50% से ऊपर", "जाँचे हुए setup में से बेहतर औसत वाला पहले। 50% या कम जीत वाला कभी नहीं।", True)
        add("T-446", "सब एक साथ तो नहीं चल रहे", "—" if hh is None else f"{100 * e:.0f}%", "दो या ज़्यादा खुले सौदे चाहिए" if hh is None else "चाल एक ही कारण से। " + ("60% से ऊपर: फैलाव कमज़ोर" if e > .6 else "फैलाव ठीक है"))
        mv = [(x, self.book(1 + x)) for x in (-.1, -.05, .05, .1)] if k else []; add("T-098", "झटके की जाँच", rp(min(g for _, g in mv)) if mv else "—", "; ".join(f"सब शेयर {100 * x:+.0f}%: {'+' if g >= 0 else '−'}{rp(g)}" for x, g in mv) + "। अनुमान, option के मॉडल भाव से।" if mv else none)
        Z = self.same([p["sym"] for p in P] + ["NIFTY"]) if k else {}; H = [Z[p["sym"]] for p in P if p["sym"] in Z]
        if k and len(H) == k:
            G = np.array([sum(self.move(p, math.exp(h[j])) or 0 for p, h in zip(P, H)) for j in range(len(H[0]))]); q = np.quantile(G, .05); add("T-434", "VaR और Expected Shortfall", rp(q), f"पिछले 250 दिनों की चाल पर: 100 में 95 दिन नुकसान {rp(min(q, 0))} से कम; बाकी बुरे दिनों का औसत {rp(G[G <= q].mean())}"); add("T-517", "पुराने सबसे बुरे दिन", rp(G.min()), f"250 दिनों का सबसे बुरा दिन आज दोहराए तो {'नुकसान' if G.min() < 0 else 'फ़ायदा'} {rp(G.min())}")
        else: add("T-434", "VaR और Expected Shortfall", "—", none if not k else "किसी नाम का इतिहास पूरा नहीं"); add("T-517", "पुराने सबसे बुरे दिन", "—", none if not k else "किसी नाम का इतिहास पूरा नहीं")
        N = Z.get("NIFTY"); bt = "—"; t = none
        if k and N is not None and len(H) == k:
            be = [np.cov(h, N)[0, 1] / N.var(ddof=1) for h in H]; g = sum((self.move(p, 1 + .01 * z) or 0) for p, z in zip(P, be)); bt = ("+" if g >= 0 else "−") + rp(g); t = "NIFTY 1% चढ़े तो इतना असर। शून्य के पास हो तो बाज़ार की दिशा का जोखिम कम।"
        add("T-512", "Beta (NIFTY का असर)", bt, t)
        q = np.array([.25] * 4); add("T-414", "न्यूनतम जोखिम वाला बँटवारा", "—" if not k or hh is None else P[int(ok[int(np.argmin(np.diag(cv)))])]["sym"], "दो या ज़्यादा खुले सौदे चाहिए" if hh is None else "खुले सौदों में सबसे शांत नाम। हर सौदे का जोखिम बराबर सीमा में है।")
        eq = np.cumsum(np.r_[CAP, [p["pnl"] for p in sorted(C, key=lambda p: p.get("closed") or 0)]]) if C else np.array([CAP]); dd = float((1 - eq / np.maximum.accumulate(eq)).max()); add("T-094", "Drawdown", f"{100 * dd:.2f}%", "इस खाते की अब तक की सबसे बड़ी गिरावट (बंद सौदों पर)।")
        pw = len(w) / len(R); add("T-579", "Expectancy", f"{R.mean():+.2f}R", f"{src}: जीत {100 * pw:.0f}%, औसत {R.mean():+.2f} (1 = पूरा जोखिम)")
        kl = pw - (1 - pw) / (w.mean() / -l.mean()) if len(w) and len(l) else 0; add("T-092", "Kelly (सिर्फ़ जानकारी)", f"{100 * kl:.0f}%", "इससे सौदा बड़ा नहीं होता, आपका 0.5% ही रहता है।")
        z = np.random.default_rng(5).choice(R, (2000, 100)); m = np.prod(1 + TRADE * z, 1) - 1; a, c, d = np.quantile(m, (.05, .5, .95)); add("T-435", "अगले 100 सौदों का अनुमान", f"{100 * c:+.1f}%", f"बुरा {100 * a:+.1f}%, अच्छा {100 * d:+.1f}%, घाटे की संभावना {100 * (m < 0).mean():.0f}%। {src}; गारंटी नहीं।")
        return dict(L=O, risk=round(risk), open=k)
