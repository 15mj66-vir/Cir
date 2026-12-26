"""Pre-assessment: before any trade, what can be won and lost. For one name it lays out the strategies side by side: largest loss, largest gain (or 'no limit'), break-even, chance of profit, expected swing against the trade, a likely losing run, and the money it needs. All numbers come from the present premiums; the chance comes from the volatility in those premiums, so it is an estimate and not a forecast."""
import datetime as dt, math
import numpy as np, data as D, opt as OP
from arena import ONE, RISK, START
BUD = min(RISK * START, ONE)
def value(legs, S, T, v): return sum(q * ((S if not cp else OP.price(S, K, T, v, cp)) if T > 0 else (S if not cp else max(0., (S - K) * cp))) for q, cp, K in legs)
def assess(legs, px, S, lot, T, v, fee, win=None):
    """legs [(quantity, 1 call / -1 put / 0 the future itself, strike)], px the price of each leg now."""
    ent = sum(q * p for (q, _, _), p in zip(legs, px)); ks = sorted({K for _, cp, K in legs if cp}); sd = v * max(T, 1e-6) ** .5; f = lambda s: (value(legs, s, 0, v) - ent) * lot - fee; up = sum(q for q, cp, _ in legs if cp >= 0); pts = [0.01] + ks + [S * 4]; P = [f(s) for s in pts]
    z = np.linspace(-4, 4, 801); s = S * np.exp((.06 - v * v / 2) * T + sd * z); w = np.exp(-z * z / 2); w /= w.sum(); val = np.array([f(x) for x in s]); be = []; g = np.linspace(S * .4, S * 1.8, 2801); y = np.array([f(x) for x in g])
    for i in np.where((y[:-1] > 0) != (y[1:] > 0))[0]: be.append(round(float(g[i] - y[i] * (g[i + 1] - g[i]) / (y[i + 1] - y[i])), 1))
    d3 = 3 / 365; m = v * d3 ** .5; now = [(value(legs, S * math.exp(k * m), max(T - d3, 1 / 3650), v) - ent) * lot - fee for k in (-1, 1)]; uL, uG = up < 0, up > 0; ml, mg = (None if uL else -min(P)), (None if uG else max(P)); down = any(not cp for _, cp, _ in legs) and up > 0; pop = float(w[val > 0].sum()); p = (win or pop * 100) / 100; run = max(1, round(math.log(20 * max(p, .02)) / -math.log(min(.98, max(.02, 1 - p))))) if p < .98 else 1
    lo, hi = S * math.exp(-3 * sd), S * math.exp(3 * sd); lo, hi = min([lo] + [k * .99 for k in ks]), max([hi] + [k * 1.01 for k in ks]); return dict(ml=None if ml is None else round(ml), mg=None if mg is None else round(mg), uL=uL, uG=uG, big=down, rr=round(mg / ml, 1) if ml and mg and ml > 0 else None, be=be[:3], pop=round(100 * pop), ev=round(float((val * w).sum())), dd=round(-min(now)), run=min(run, 20), curve=[[round(float(x), 2), round(f(float(x)))] for x in np.linspace(lo, hi, 61)], cash=round(max(0, ent) * lot), fee=round(fee))
def name(q, cp, K): return f"{'ख़रीदें' if q > 0 else 'बेचें'}: " + (f"{K:g} का {'कॉल' if cp > 0 else 'पुट'}" if cp else "Future")
class Pre:
    def __init__(self, E): self.E = E
    def view(self, s, d):
        B = self.E.both; r = next((x for x in B.X if x["s"] == s), None); d = 1 if d >= 0 else -1
        if r and not r.get("no"): return self.mcx(r, d) if r["kind"] == "M" else self.fo(r, d)
        return self.share(s)
    # ---------- options ----------
    def fo(self, r, d):
        B, s = self.E.both, r["s"]; c = B.chain(s); C, S, e = c["C"], c["S"], c["e"]; lot = r["lot"]; T = OP.years(e); K0 = min((K for K, cp in C if cp == d), key=lambda K: abs(K - S)); mid = lambda K, cp: (C[K, cp]["bid"] + C[K, cp]["ask"]) / 2 if C.get((K, cp)) and C[K, cp]["bid"] and C[K, cp]["ask"] else None
        iv = [x for x in (OP.iv(mid(K0, cp), S, K0, T, cp) for cp in (1, -1) if mid(K0, cp)) if x]; v = sum(iv) / len(iv) if iv else (self.E.vix or 14) / 100; W = max(1, round(S * v * T ** .5)); near = lambda x, cp: min((K for K, k in C if k == cp), key=lambda K: abs(K - x)); out = []; nm = "CALL" if d > 0 else "PUT"; ev = next((x for x in r["C"] if x["d"] == d), None); win = ev.get("win") if ev else None
        def add(k, n, legs, view, take=False, why="", w=None):
            px = []
            for q, cp, K in legs:
                if not cp: px.append(S * (1 + .0005 * q)); continue
                x = C.get((K, cp)) or {}; p = x.get("ask") if q > 0 else x.get("bid")
                if not p: return
                px.append(p)
            prem = sum(p for (_, cp, _), p in zip(legs, px) if cp); fee = 47.2 * len(legs) + .0015 * lot * prem + (.0003 * S * lot if any(not cp for _, cp, _ in legs) else 0); a = assess(legs, px, S, lot, T, v, fee, w); out.append(dict(k=k, n=n, view=view, legs=[name(q, cp, K) + f", ₹{p:,.2f}" for (q, cp, K), p in zip(legs, px)], take=take, why=why, **a))
        p, bad = B.plan(s, d, BUD)
        if p: add("hedge", f"हेज वाला {nm} spread", [(1, d, p["K"]), (-1, d, p["K2"])], "ऐप यही लेता है", True, "नुकसान बँधा हुआ, 1:2 से ऊपर, और जोखिम सीमा के अंदर", win)
        W1 = near(S + d * W, d); W2 = near(S + d * 2 * W, d); o = near(S - d * W, -d); o2 = near(S - d * .5 * W, -d)
        add("naked", f"सिर्फ़ {nm} ख़रीदना", [(1, d, K0)], "बड़ी और तेज़ चाल", why="हेज नहीं है, और समय बीतने पर premium घटता है")
        if o != o2: add("credit", f"हेज वाला {'PUT' if d > 0 else 'CALL'} बेचना", [(-1, -d, o2), (1, -d, o)], "धीमी चाल या ठहराव", why="फ़ायदा नुकसान से छोटा है, आपकी 1:2 शर्त पूरी नहीं")
        a, b = near(S + W, 1), near(S + 2 * W, 1); x, y = near(S - W, -1), near(S - 2 * W, -1)
        if a != b and x != y: add("condor", "Iron Condor (दोनों तरफ़ हेज)", [(-1, 1, a), (1, 1, b), (-1, -1, x), (1, -1, y)], "दायरे में रहना", why="फ़ायदा नुकसान से छोटा है, आपकी 1:2 शर्त पूरी नहीं")
        add("fut", f"Future {'ख़रीदना' if d > 0 else 'बेचना'}", [(d, 0, S)], "सीधी चाल", why="बिना हेज के नुकसान बहुत बड़ा हो सकता है")
        add("futh", f"Future {'ख़रीदना' if d > 0 else 'बेचना'} + हेज का {'पुट' if d > 0 else 'कॉल'}", [(d, 0, S), (1, -d, near(S - d * .5 * W, -d))], "लंबी चाल, बँधा नुकसान", why="एक लॉट का नुकसान आपकी 0.5% सीमा से बड़ा हो सकता है")
        add("short", f"{'PUT' if d > 0 else 'CALL'} बेचना (बिना हेज)", [(-1, -d, o)], "ठहराव", why="नुकसान की कोई सीमा नहीं, ऐप यह कभी नहीं लेता")
        return dict(s=s, n=r["n"], kind="O", d=d, S=S, lot=lot, e=e.isoformat(), iv=round(100 * v, 1), est=bool(c.get("est")), rows=out, bad=bad, bud=BUD, setup=dict(st=ev["st"], w=ev["w"], g=ev["g"]) if ev else None, lv=self.E.live_price(s))
    # ---------- MCX and shares: stop, not a hedge ----------
    def line(self, n, S, d, per, qn, cost, unit, legs, v, T=30 / 365, **k):
        """A trade guarded by a stop: the planned loss, and what lies beyond it."""
        fee = cost; f = lambda x: (x - S) * d * qn - fee; sd = v * T ** .5; ml = per * qn + fee; z = math.erf(per / (S * v * (10 / 252) ** .5) / 2 ** .5) if v else .5; return dict(k="plan", n=n, legs=legs, view="stop के साथ", ml=round(ml), mg=None, uL=d < 0, uG=d > 0, gap=True, rr=None, t2=round(S + 2 * d * per, 2), be=[round(S + d * fee / qn, 2)], pop=round(100 / 3), ev=None, dd=round(ml), run=6, cash=None, fee=round(fee), stop=round(S - d * per, 2), curve=[[round(float(x), 2), round(f(float(x)))] for x in np.linspace(S * (1 - 3 * sd), S * (1 + 3 * sd), 41)], **k)
    def mcx(self, r, d):
        s = r["s"]; nm, _, unit, lot, cost, mar, ct = D.COM[s]; S = r["p"]; per = 2 * r["a"]; k = max(1, int(BUD / ((per + S * cost) * lot))); q = k * lot; ok = (per + S * cost) * lot <= BUD and s != "NG=F"; v = r["a"] / S * 16
        return dict(s=s, n=nm, kind="M", d=d, S=S, lot=lot, iv=None, est=False, bud=BUD, bad=None if ok else "एक लॉट का जोखिम सीमा से ज़्यादा है" if s != "NG=F" else "Natural Gas की रणनीति टेस्ट में फ़ेल है", rows=[self.line(f"{ct} {'ख़रीद' if d > 0 else 'बिक्री'}, {k} लॉट", S, d, per, q, S * cost * q, unit, [f"{'ख़रीदें' if d > 0 else 'बेचें'}: {k} लॉट, ₹{S:,.1f}"], v, take=ok, why="MCX option का चालू भाव नहीं मिलता, इसलिए हेज की जगह stop है")], setup=next((dict(st=x["st"], w=x["w"], g=x["g"]) for x in r["C"] if x["d"] == d), None), lv=self.E.live_price(s))
    def share(self, s):
        import risk as RK, quant as Q
        f = ((self.E.S or {}).get("feats") or {}).get(s)
        if f is None: raise ValueError("इस शेयर का पूरा इतिहास नहीं है")
        q, bad = self.E.Q.get("EQ", s); a = self.E.arena.q.get(s); S = a["p"] if a else q["p"] if q else float(f["c"][-1]); st = RK.cap_stop(S, float(Q.first_stop(f, len(f["c"]) - 1, S))); per = S - st; n = int(max(0, min((RK.TRADE - 16) / (per + S * .0036), RK.PERPOS / S))); v = float(f["atr"][-1]) / S * 16
        return dict(s=s, n=self.E.voice.name(s), kind="E", d=1, S=S, lot=n, iv=None, est=False, bud=RK.TRADE, bad=None if n else "एक शेयर भी जोखिम सीमा में नहीं आता", rows=[self.line(f"शेयर ख़रीदना, {n} शेयर", S, 1, per, max(n, 1), S * .0036 * max(n, 1) + 16, "शेयर", [f"ख़रीदें: {n} शेयर, ₹{S:,.1f}"], v, take=n > 0, why="stop के साथ; मुख्य खाते की ₹1,000 सीमा में")], setup=None, lv=bool(a))
def short(a):
    """One line for the pop-up and the voice."""
    m = lambda x: f"{abs(x):,.0f} रुपये"; b = " और ".join(f"{x:,.0f}" for x in a["be"]); return f"ज़्यादा से ज़्यादा नुकसान {'असीमित' if a['uL'] else m(a['ml'])}, फ़ायदा {'असीमित' if a['uG'] else m(a['mg'])}" + (f", यानी 1 पर {a['rr']}" if a["rr"] else "") + (f"। Break-even {b}" if b else "") + f", जीत की संभावना लगभग {a['pop']}%"
