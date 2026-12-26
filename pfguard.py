"""Portfolio Guardian (26 Dec 2026, from the owner's screenshots of ChatGPT's six-engine plan). The parts that look at one market or one trade already lived elsewhere (corrlab: correlation, minimum variance, hedge ratio; shield: joint loss of option trades; opt: Greeks of one trade).
New here: every open trade of an account seen as one book: added-up Greeks, the loss of a one-in-twenty day, how many index lots would take the market part away, and a veto on a new purchase that would lift that loss above 1.5% of the account.
It can refuse a trade. It cannot place, enlarge or close one."""
import datetime as dt
import numpy as np
import data as D, dates as DT, pfmath as PF
rs = lambda x: ("−" if x < 0 else "") + f"₹{abs(x):,.0f}"
TEST = dict(period="मार्च 2014 से दिसंबर 2026", bare=(8.4, 20.5), hedged=(-4.7, 9.3), miss=5.5)      # 30 most traded NSE shares, equal money, monthly; (yearly %, swing %); how often the next day was worse than the one-in-twenty estimate
class Guard:
    def __init__(self, E): self.E = E
    def moves(self, L):
        """Daily moves of these names and of NIFTY over the same days (dates.py). A name that is missing here counts as riskier than the market."""
        P = {}
        for s in dict.fromkeys(["NIFTY", *L]):
            c = self.E.shield.closes(s)
            if c and len(c) >= 200: P[s] = c
        return DT.returns(P, last=max(P["NIFTY"]), keep=250, log=False)[1] if "NIFTY" in P else {}
    def item(self, p, R=None):
        """One open trade as rupees of delta and gamma."""
        import opt as O
        s = p["sym"]; r = (self.moves([s]) if R is None else R).get(s)
        if p.get("legs"):
            q = p.get("q") or O.LOT; c = self.E.shield.closes(s); k = [x[2] for x in p["legs"] if x[1]]
            S = float((c[max(c)] if c else 0) or p.get("S") or p.get("S0") or (sum(k) / len(k) if k else 0))          # old trades carry no price of their own
            if S <= 0: raise ValueError(f"{s}: भाव नहीं")
            T = O.years(dt.date.fromisoformat(p["exp"])); iv = p.get("iv"); v0 = max(self.E.vix or 13, 8) / 100 if s == "NIFTY" else max(float(np.std(r)) * 252 ** .5, .12) if r is not None else .3; G = dict(delta=0., gamma=0., theta=0., vega=0.)
            for i, (g, cp, K) in enumerate(p["legs"]):
                if not cp: G["delta"] += g; continue
                for a, b in O.greeks(S, K, T, (iv[i] if isinstance(iv, (list, tuple)) and i < len(iv) and iv[i] else v0), cp).items():
                    if a in G: G[a] += g * b
            lo = None if p.get("naked") else p.get("ml") or p.get("full"); return dict(n=s, r=r, d=G["delta"] * S * q, g=G["gamma"] * S * S * q, th=G["theta"] * q, ve=G["vega"] * q, lo=lo)
        q = float(p.get("q") or p.get("have") or (p.get("qty") if p.get("status") == "OPENING" else 0) or 0); x = float(p.get("px") or p.get("mark") or p.get("ref") or p.get("e") or p.get("entry") or 0); return dict(n=s, r=r, d=q * x * p.get("side", 1))
    def book(self, P, cap, extra=()):
        """extra: trades not yet open, as (name, rupees of delta)."""
        R = self.moves([p["sym"] for p in P] + [n for n, _ in extra]); m = R.get("NIFTY")
        if m is None: return None
        return PF.book([z for z in [self.item(p, R) for p in P] + [dict(n=n, r=R.get(n), d=d) for n, d in extra] if z["d"] or z.get("g")], m, cap)
    def main(self): return self.E.open() + self.E.s.pos("OPT", "OPEN")
    def why(self, t, qty, cap):
        """Asked before every new purchase of the main account. None: no objection."""
        P = self.main(); a = self.book(P, cap); b = self.book(P, cap, [(t["sym"], qty * t["entry"] * t.get("mult", 1) * t.get("side", 1))]); w = PF.why(b, a); return w and "Portfolio Guardian: " + w
def lines(B, cap, lot):
    H = PF.hedge(B, lot); R = [["बुरे दिन का नुकसान (20 में 1 दिन)", f"{rs(B['loss'])}, खाते का {B['pct']:.2f}%"], ["पिछले साल का सबसे बुरा दिन आज आए तो", rs(-B["worst"])], ["जोखिम कहाँ से आ रहा है", ", ".join(f"{n} {100 * x:.0f}%" for n, x in B["share"][:4])]]
    if B["corr"] is not None: R.append(["सौदे आपस में कितने साथ चलते हैं", f"औसत मेल {B['corr']:+.2f}; बाँटने से जोखिम {B['split']:.0f}% घटा"])
    R += [["Delta: बाज़ार 1% चढ़े तो", rs(B["delta"] / 100)], ["Gamma: 1% चाल पर अलग से", rs(B["gamma"])], ["Theta: एक दिन बीतने पर", rs(B["theta"])], ["Vega: IV 1 अंक बढ़े तो", rs(B["vega"])], ["NIFTY के बराबर वज़न", rs(B["beta"])]]
    R.append(["पूरे portfolio का हेज", f"NIFTY future के {abs(H['lots'])} लॉट {'बेचकर' if H['lots'] > 0 else 'ख़रीदकर'}; पिछले छह महीने में उतार-चढ़ाव {H['real']:.0f}% कम होता" if H["lots"] else f"ज़रूरत नहीं: बाज़ार वाला हिस्सा आधे लॉट ({rs(lot / 2)}) से कम है"]); return R
def t_pfg(F):
    import opt as O
    G = F.E.pfg; A = F.E.account(); S = float(F.c[-1]); lot = O.LOT * S; B = G.book(G.main(), A["eq"]); lim = PF.LIMIT * A["eq"]; AR = F.E.s.pos("ARENA", "OPEN"); n = len({p.get("agent") for p in AR}); Z = G.book(AR, 2e6 * n) if n else None; R = []
    if B: R += [["मुख्य खाता", f"{B['n']} खुले सौदे"]] + lines(B, A["eq"], lot)
    if Z: R += [["एजेंटों के सब खाते मिलाकर", f"{Z['n']} सौदे, {n} एजेंट"]] + lines(Z, 2e6 * n, lot)
    M = (B or {}).get("miss", []) + (Z or {}).get("miss", [])
    if M: R.append(["जिनका इतिहास नहीं, उन्हें ज़्यादा जोखिम वाला माना", ", ".join(sorted(set(M))[:6])])
    R += [["Portfolio Guardian", f"नया सौदा बुरे दिन का नुकसान {rs(lim)} (1.5%) से ऊपर ले जाए तो मना"], ["यह अनुमान कितना सही रहा", f"{TEST['period']}: अगला दिन इससे बुरा {TEST['miss']}% बार निकला, उम्मीद 5% की थी"], ["हेज अपने आप क्यों नहीं लगता", f"उसी दौर में हमेशा हेज रखने से उतार-चढ़ाव {TEST['bare'][1]}% से {TEST['hedged'][1]}% हुआ, पर सालाना कमाई {TEST['bare'][0]:+.1f}% से {TEST['hedged'][0]:+.1f}% हो गई (future का ब्याज जोड़े बिना)"]]
    say = f"बुरे दिन का नुकसान {rs(B['loss'])}, सीमा {rs(lim)}" if B else f"मुख्य खाते में सौदा नहीं; सब एजेंट मिलाकर बुरे दिन {rs(Z['loss'])}" if Z else "अभी कोई खुला सौदा नहीं; नया सौदा आते ही जाँच होगी"; return None, say, R, None
TOOLS = [("pfg", "पूरे Portfolio का पहरेदार", "सारे खुले सौदे एक साथ: जोखिम कहाँ से, जुड़े हुए Greeks, हेज और रोक", t_pfg)]
FORM = dict(pfg="नुकसान = Δ·r + ½Γ·r², हर बीते दिन पर; बुरा दिन = सबसे बुरे 5% की शुरुआत; हेज लॉट = β ÷ (लॉट × NIFTY)")
