"""What the market is doing now, and the option strategy that suits it (27 Dec 2026, the owner: research what to look at before and during a trade, in a rising, a falling and a sideways market, mean reversion too, and trade by it).
`mood` names the state from closed minutes alone. `factors` measures what NIFTY did in the half hour after each factor. `plays` puts every strategy into every state on real option prices. Before 2025 chooses, 2025-26 judges. The team trades the chosen one of each state, on paper, 10 lakh of its own; the owner's 1:2 rule is kept, so a strategy that can win less than twice its loss is measured but never taken."""
import datetime as dt, math, threading, time
import numpy as np
import data as D, omom as O
MOOD = dict(up="ऊपर की चाल (Uptrend)", down="नीचे की चाल (Downtrend)", side="रुका हुआ बाज़ार (Sideways)", high="ऊपर ज़्यादा खिंचा हुआ (Mean reversion)", low="नीचे ज़्यादा खिंचा हुआ (Mean reversion)", mix="साफ़ नहीं")
PLAY = dict(buy="CALL या PUT ख़रीदना", debit="Debit Spread: ख़रीदना और दूर वाला बेचना", credit="Credit Spread: बेचना और दूर वाला ख़रीदना", condor="Iron Condor", fly="Iron Butterfly")
LEGS = dict(buy=[(1, 1, 0)], debit=[(1, 1, 100), (-1, 1, 250)], credit=[(-1, -1, -50), (1, -1, -150)], condor=[(-1, 1, 100), (1, 1, 200), (-1, -1, -100), (1, -1, -200)], fly=[(-1, 1, 0), (-1, -1, 0), (1, 1, 150), (1, -1, -150)])          # quantity, own side or the other, points from the money on the side's way
SIDE = dict(up=(1,), down=(-1,), high=(-1,), low=(1,), side=(0,), mix=(0,)); EX = dict(end="3:15 तक", turn="बाज़ार का हाल बदलते ही बाहर"); CUT = O.CUT; STOP = .5; RR = 2.
FACT = dict(first="पहले आधे घंटे की दिशा", gap="Gap की दिशा", prev="कल की दिशा", vwap="VWAP के ऊपर या नीचे", ema="EMA 9 और 21", rsi="RSI 55 से ऊपर या 45 से नीचे", oi="OI: PUT में ज़्यादा बना या CALL में", brk="दिन का नया सिरा टूटा", mom="पिछले आधे घंटे की चाल", back="Mean reversion: VWAP से 2 गुना दूर, वापसी की तरफ़")
def state(S, g):
    """Efficiency of the last hour, and distance from VWAP in its own usual sizes, by minute."""
    n = len(S); r = np.zeros(n); r[5:] = np.abs(S[5:] - S[:-5]); q = np.cumsum(r); eff = np.full(n, np.nan); s5 = np.zeros(n)
    for j in range(min(12, (n + 4) // 5)): s5[5 * j:] += r[:n - 5 * j]
    eff[60:] = np.abs(S[60:] - S[:-60]) / np.maximum(s5[60:], 1e-9); d = S - g["vwap"]; k = np.arange(1, n + 1); sd = np.sqrt(np.cumsum(d * d) / k); return eff, d / np.maximum(sd, .0003 * S)
def moods(S, g):
    """The state of the market by minute: only what was known then."""
    n = len(S); eff, z = state(S, g); m = np.full(n, "mix", dtype="<U4"); h = np.zeros(n); h[60:] = S[60:] - S[:-60]; v, e = S - g["vwap"], g["ema"]; calm = eff < .3
    m[calm & (np.abs(z) < 1)] = "side"; m[calm & (z > 2)] = "high"; m[calm & (z < -2)] = "low"; m[(eff >= .4) & (h > 0) & (v > 0) & (e > 0)] = "up"; m[(eff >= .4) & (h < 0) & (v < 0) & (e < 0)] = "down"; m[:60] = "mix"; return m
def facts(S, g, prev, before):
    """Each factor as +1, -1 or 0, by minute."""
    n = len(S); z = lambda x: np.nan_to_num(x); hi, lo = np.maximum.accumulate(S), np.minimum.accumulate(S); a = np.zeros(n); a[30:] = np.sign(S[30:] - S[:-30]); one = np.ones(n); f = one * np.sign(S[29] - S[0]) if n > 30 else np.zeros(n); f[:30] = 0; _, d = state(S, g); r = np.where(np.isfinite(g["rsi"]), g["rsi"], 50)
    return dict(first=f, gap=one * (np.sign(S[0] - prev) if prev else 0), prev=one * (np.sign(prev - before) if prev and before else 0), vwap=np.sign(S - g["vwap"]), ema=np.sign(g["ema"]), rsi=np.where(r >= 55, 1, np.where(r <= 45, -1, 0)), oi=np.where(np.abs(z(g["oi"])) > .005, np.sign(z(g["oi"])), 0), brk=np.where(S >= hi, 1, np.where(S <= lo, -1, 0)), mom=a, back=np.where(d > 2, -1, np.where(d < -2, 1, 0)))
def cost(P, X): return sum(O.FIX / O.LOT + O.TAX * (p + x) / 2 + max(O.TICK, O.SLIP * p) + max(O.TICK, O.SLIP * x) for p, x in zip(P, X))
def legs(k, s, at): return [(q, c * (s or 1), at + z * (s or 1)) for q, c, z in LEGS[k]]
def room(L, ent):
    """(most that can be lost, most that can be won) in points, from the payoff at expiry; None for no limit."""
    ks = sorted({K for _, _, K in L}); P = [sum(q * max(0., (x - K) * cp) for q, cp, K in L) - ent for x in [ks[0] - 5000] + ks + [ks[-1] + 5000]]; w = max(P); return -min(P), None if w > 3000 else w
def trade(K, cp, C, S, i, k, s, ex, M):
    """(minute in, minute out, net points, points risked, most that could be won) of one strategy taken a minute after i, or None."""
    a = i + 1; at = round(S[i] / 50) * 50; L = legs(k, s, at); Q = []
    for q, c, x in L:
        j = np.where((cp == c) & (np.abs(K - x) < 1))[0]
        if not len(j) or not np.isfinite(C[j[0], a]) or C[j[0], a] < .5: return None
        Q.append(j[0])
    w = np.array([q for q, _, _ in L]); P = C[Q, a]; ent = float(w @ P); lose, win = room(L, ent)
    if lose < 5: return None
    risk = O.STOP * ent if k == "buy" else lose; X = C[Q, a:O.LAST + 1]; v = w @ X - ent; hit = v <= -(risk if k == "buy" else STOP * risk); hit[0] = False
    if ex == "turn":
        m = M[a:O.LAST + 1]; hit |= (m == ("down" if s > 0 else "up")) | (m == "side") if M[i] in ("up", "down") else (m == "up") | (m == "down")
        if M[i] in ("high", "low"): vw = S[a:O.LAST + 1]; hit |= (np.sign(vw - TR.vw[a:O.LAST + 1]) == s)          # back at the average: the reversion is done
        hit[0] = False
    j = int(hit.argmax()) if hit.any() else X.shape[1] - 1; return a, a + j, float(v[j]) - cost(P, X[:, j]), risk, win
class TR: vw = None
def collect(day, R, F, T, mem):
    """One day into R (strategies), F (factors) and T (minutes in each state). mem: closes of the two days before."""
    d, K, cp, C, S, V, g = day; M = moods(S, g); TR.vw = g["vwap"]; f = facts(S, g, *mem); late = d >= CUT
    for x in M[60:O.LAST]: T[x] = T.get(x, 0) + 1
    for k, x in f.items():
        z = [x[i] * (S[i + 30] - S[i]) for i in range(60, 345, 15) if x[i]]
        if z: F.setdefault((k, late), []).append((float(np.sum(z)), len(z), sum(q > 0 for q in z)))
    for t0, name in ((60, "सुबह 10:15 से"), (165, "दोपहर 12 से")):
        for m, sd in SIDE.items():
            w = np.where(M[t0:O.LAST - 45] == m)[0]
            if not len(w): continue
            i = int(w[0]) + t0
            for k in PLAY:
                for s in ((1, -1) if sd == (0,) and k not in ("condor", "fly") else (0,) if k in ("condor", "fly") else sd):
                    for ex in EX:
                        r = trade(K, cp, C, S, i, k, s, ex, M)
                        if r: R.setdefault((m, k, s, t0, ex), []).append((d, r[2] / r[3], r[2], r[3], r[4], r[0], r[1]))
    return S[-1], mem[0]
def st(v):
    r = np.array([x[1] for x in v], float); n = len(r)
    if n < 2: return dict(n=n)
    w, l = r[r > 0].sum(), -r[r < 0].sum(); return dict(n=n, win=round(100 * float((r > 0).mean())), avg=round(float(r.mean()), 3), pf=round(float(w / l), 2) if l else None, t=round(float(r.mean() / max(r.std(), 1e-9) * n ** .5), 1), rs=round(float(np.mean([x[2] for x in v])) * O.LOT))
def rr(v): w = [x[4] / x[3] if x[4] is not None else 99. for x in v]; return round(float(np.median(w)), 1)
def report(R, F, T):
    rows = []
    for (m, k, s, t0, ex), v in R.items(): a, b = st([x for x in v if x[0] < CUT]), st([x for x in v if x[0] >= CUT]); q = rr(v); rows.append(dict(m=m, k=k, s=s, t0=t0, ex=ex, a=a, b=b, rr=q, fit=q >= RR, ok=bool(a["n"] >= 60 and b["n"] >= 30 and (a.get("pf") or 0) >= 1.1 and a["t"] >= 2 and (b.get("pf") or 0) >= 1.1 and b["t"] >= 1)))
    pick = {}; top = {}
    for m in MOOD:
        c = sorted((r for r in rows if r["m"] == m and r["a"]["n"] >= 60), key=lambda r: -r["a"]["t"]); f = [r for r in c if r["fit"]]; seen = {}; [seen.setdefault(r["k"], r) for r in c]; top[m] = list(seen.values())
        if f and m != "mix" and f[0]["a"]["avg"] > 0: pick[m] = f[0]
    fa = {}
    for k in FACT:
        fa[k] = []
        for late in (False, True):
            v = np.array(F.get((k, late), []), float)
            if len(v) < 5: fa[k].append(None); continue
            y = v[:, 0]; fa[k].append(dict(n=int(v[:, 1].sum()), pts=round(float(y.sum() / v[:, 1].sum()), 2), win=round(100 * float(v[:, 2].sum() / v[:, 1].sum())), t=round(float(y.mean() / max(y.std(), 1e-9) * len(y) ** .5), 1)))
    n = sum(T.values()); return dict(tried=len(rows), nok=sum(r["ok"] for r in rows), pick=pick, top=top, fact=fa, time={k: round(100 * x / n) for k, x in T.items()}, good=[k for k, (a, b) in fa.items() if a and b and a["t"] >= 2 and b["t"] >= 1 and b["pts"] > 0])
# ---------- what the research says, and what the team looks at ----------
SRC = [["SEBI, अगस्त 2026: ऑप्शन ख़रीदने वालों और बेचने वालों का नतीजा", "https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787233601328.pdf"], ["Gao, Han, Li, Zhou: Market Intraday Momentum", "https://profiles.wustl.edu/en/publications/market-intraday-momentum/"], ["Zarattini, Aziz, Barbon: Intraday Momentum on SPY", "https://ideas.repec.org/p/chf/rpseri/rp2497.html"], ["Zerodha Varsity: Option Strategies", "https://zerodha.com/varsity/module/option-strategies"], ["NiftyTrader: OI और भाव का मेल", "https://www.niftytrader.in/markets/open-interest-oi-long-short-build-up-guide/"]]
FOUND = ["SEBI के अनुसार ऑप्शन ख़रीदने वालों में 90% घाटे में रहे, ज़्यादातर बेचने वालों में 44%। यानी सिर्फ़ CALL या PUT ख़रीदते रहना सबसे कठिन रास्ता है।", "अमेरिकी बाज़ार पर छपे शोध में पहले आधे घंटे की दिशा का असर दिन के आख़िरी आधे घंटे में दिखा।", "भाव बढ़े और OI भी बढ़े तो नई ख़रीद। भाव बढ़े पर OI घटे तो सिर्फ़ पुराने बिकवाल निकल रहे हैं, यह चाल कम टिकती है।"]
CHECK = dict(before=["बाज़ार किस हाल में है: ऊपर, नीचे, रुका हुआ या ज़्यादा खिंचा हुआ", "भाव VWAP के किस तरफ़ है, EMA 9 और 21 किस तरफ़", "RSI: ताकत या थकान", "पिछले 30 मिनट में OI PUT में बना या CALL में", "IV बढ़ रहा है या घट रहा है", "Bid-Ask का फ़र्क छोटा है या नहीं", "फ़ायदे की गुंजाइश नुकसान से कम से कम 2 गुना", "सबसे ज़्यादा नुकसान ₹5,000 के अंदर", "एजेंटों की बैठक की हाँ"],
    during=["कैंडल की साइज़, रफ़्तार और volume, हर मिनट", "Delta, Gamma, Theta, Vega और IV में बदलाव", "बाज़ार का हाल बदला या नहीं", "तय नुकसान लगा या नहीं", "3:15 बजे हर हाल में बाहर"],
    mood=dict(up=["पिछले एक घंटे की चाल सीधी ऊपर हो", "भाव VWAP के ऊपर, EMA 9 ऊपर"], down=["पिछले एक घंटे की चाल सीधी नीचे हो", "भाव VWAP के नीचे, EMA 9 नीचे"], side=["पिछले एक घंटे में भाव आगे-पीछे होकर वहीं हो", "भाव VWAP के पास हो"], high=["बाज़ार में सीधी चाल न हो", "भाव VWAP से आम दूरी के 2 गुना ऊपर हो", "भाव VWAP तक लौटे तो बाहर"], low=["बाज़ार में सीधी चाल न हो", "भाव VWAP से आम दूरी के 2 गुना नीचे हो", "भाव VWAP तक लौटे तो बाहर"]))
FIRST = dict(up=dict(k="debit", s=1), down=dict(k="debit", s=-1), side=dict(k="fly", s=0), high=dict(k="debit", s=-1), low=dict(k="debit", s=1))
START, RISK, MOST = 1e6, 5000., 4
class Plays:
    BOOK, TITLE = "PLAY", "रणनीति टीम"
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.look = None; self.m = None
    def off(self): return bool(self.s.get("play_off"))
    def P(self, st="OPEN"): return self.s.pos(self.BOOK, st)
    def lab(self): return (self.s.get("omom") or {}).get("plays") or {}
    def rule(self, m): r = self.lab().get("pick", {}).get(m) or ({} if self.lab() else FIRST.get(m)); return r and dict(k=r["k"], s=r["s"], ex=r.get("ex", "turn"), ok=bool(r.get("ok")), t0=r.get("t0", 60))
    def eq(self): return START + sum(p["pnl"] for p in self.P("CLOSED")) + sum(self.gain(p) for p in self.P())
    def gain(self, p): n = p["q"]; return (sum(l["q"] * (l["px"] - l["e"]) for l in p["legs"]) - sum(O.FIX / O.LOT + O.TAX * (l["e"] + l["px"]) / 2 for l in p["legs"])) * n
    def sell(self, p, why): p.update(status="CLOSED", xw=why, closed=time.time()); p["pnl"] = self.gain(p); p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p); self.s.log("trade", f"{self.TITLE}: {p['label']} बंद, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}")
    def manage(self, p, m, S, g, n):
        C = self.E.O.chain(dt.date.fromisoformat(p["exp"]), 8)["C"]; Z = [C.get((l["K"], l["cp"])) for l in p["legs"]]
        if any(not z or not (z["bid"] if l["q"] > 0 else z["ask"]) for z, l in zip(Z, p["legs"])): return
        for z, l in zip(Z, p["legs"]): l["px"] = z["bid"] if l["q"] > 0 else z["ask"]
        v = self.gain(p); p["low"] = min(p.get("low", 0), v); s = p["side"]; a = p["mood"]; turn = m and (m in (("down" if s > 0 else "up"), "side") if a in ("up", "down") else m in ("up", "down"))
        if self.E.emergency(): self.sell(p, self.E.emergency())
        elif v <= -p["cut"]: self.sell(p, "तय नुकसान लगा")
        elif p["rule"]["ex"] == "turn" and turn: self.sell(p, f"बाज़ार का हाल बदला: अब {MOOD[m]}")
        elif p["rule"]["ex"] == "turn" and a in ("high", "low") and S is not None and np.sign(S[-1] - g["vwap"][-1]) == s: self.sell(p, "भाव औसत तक लौट आया")
        elif n.time() >= dt.time(15, 15) or p["day"] != n.date().isoformat(): self.sell(p, "दिन ख़त्म")
        else: self.s.put(p)
    def tick(self, n, S, V):
        """Called by the momentum team after its own look, with the same minutes and volume."""
        if not D.nse_open(n): return
        with self.lock:
            g = m = None
            if S is not None and len(S) > 61: g, x = self.E.omom.gauge(S, V); m = str(moods(S, g)[-1]); self.m = dict(m=m, n=MOOD[m], at=n.timestamp(), g=x)
            for p in self.P(): self.manage(p, m, S, g, n)
            today = n.date().isoformat(); T = [p for p in self.P() + self.P("CLOSED") if p["day"] == today]
            if m is None or self.P() or self.off() or self.E.halted() or not dt.time(10, 15) <= n.time() < dt.time(14, 30): return
            if len(T) >= MOST or sum(p.get("pnl", 0) for p in T) <= -.015 * START + RISK: self.look = "आज की हद पूरी, अब कल"; return
            r = self.rule(m)
            if not r or any(p["mood"] == m for p in T) or len(S) - 1 < r["t0"]: self.look = f"बाज़ार: {MOOD[m]}। " + ("इस हाल का सौदा आज हो चुका" if r and any(p["mood"] == m for p in T) else "अभी इस हाल में सौदा नहीं"); return
            if self.s.get("play_last") == f"{today}:{n:%H%M}": return
            self.s.set("play_last", f"{today}:{n:%H%M}"); self.look = self.enter(n, m, r)
    def enter(self, n, m, r):
        e = self.E.omom.expiry(n); ch = self.E.O.chain(e, 5) if e else None
        if not ch or time.time() - ch["at"] > 240: return "ऑप्शन का ताज़ा भाव नहीं मिला"
        L = legs(r["k"], r["s"], float(round(ch["S"] / 50) * 50)); Z = [ch["C"].get((x, c)) for _, c, x in L]
        if any(not z or not z["bid"] or not z["ask"] for z in Z): return "कुछ strike का भाव नहीं मिला"
        P = [z["ask"] if q > 0 else z["bid"] for (q, _, _), z in zip(L, Z)]; ent = sum(q * p for (q, _, _), p in zip(L, P)); fee = sum(O.FIX / O.LOT + O.TAX * p for p in P); lose, win = room(L, ent)
        if sum(z["ask"] - z["bid"] for z in Z) > max(.04 * sum(P), 1.): return "Bid-Ask का फ़र्क बड़ा है"
        full = (O.STOP * ent if r["k"] == "buy" else lose) + fee
        if lose < 5 or win is not None and (win - fee) / full < RR: return f"{PLAY[r['k']]}: फ़ायदे की गुंजाइश नुकसान की 2 गुना नहीं, छोड़ा"
        k = math.floor(RISK / (full * O.LOT))
        if k < 1: return f"{PLAY[r['k']]}: एक lot में भी नुकसान ₹5,000 से ऊपर जा सकता है, छोड़ा"
        bad = self.E.room.why("NIFTY", r["s"], "day", self.TITLE)
        if bad: return bad
        q = k * O.LOT; p = dict(sym="NIFTY", mkt="OPT", side=r["s"], mood=m, k=r["k"], label=f"NIFTY {PLAY[r['k']].split(':')[0]}" + ({1: " (ऊपर)", -1: " (नीचे)"}.get(r["s"], "")), legs=[dict(q=a, cp=c, K=x, e=y, px=z["bid"] if a > 0 else z["ask"]) for (a, c, x), y, z in zip(L, P, Z)], exp=e.isoformat(), q=q, r0=full * q, cut=(full if r["k"] == "buy" else STOP * full) * q, win=None if win is None else round((win - fee) * q), day=n.date().isoformat(), rule=r, at=time.time()); self.s.addpos(p, self.BOOK, "OPEN"); self.s.log("trade", f"{self.TITLE}: {MOOD[m]}, {p['label']} लिया, सबसे ज़्यादा नुकसान ₹{p['r0']:,.0f}"); return p["label"] + " लिया"
    def view(self):
        O_, C = self.P(), self.P("CLOSED"); g = self.lab(); f = lambda p: dict(n=p["label"], m=MOOD[p["mood"]], legs=[f"{l['K']:.0f} {'CALL' if l['cp'] > 0 else 'PUT'} {'ख़रीदा' if l['q'] > 0 else 'बेचा'} ₹{l['e']:.1f}" for l in p["legs"]], q=p["q"], d=p["day"], w=p.get("xw"), ml=round(p["r0"]), mw=p.get("win"), pnl=round(p.get("pnl", self.gain(p))))
        return dict(off=self.off(), eq=round(self.eq()), open=[f(p) for p in O_], closed=[f(p) for p in C[::-1][:20]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, now=self.m, look=self.look, moods=MOOD, plays=PLAY, facts=FACT, exits=EX, check=CHECK, found=FOUND, src=SRC, rules={m: self.rule(m) for m in FIRST}, lab=g or None)
    def health(self): return dict(off=self.off(), now=self.m and self.m["m"], look=self.look, open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()), rules={m: (self.rule(m) or {}).get("k") for m in FIRST})
