"""Build a trade before taking it: every kind of trade (CALL, PUT, future; bought or sold; hedged or not; Iron Condor), what it can win and lose at the present prices, and what each hedge does to the largest loss.
All prices are NSE's live bid and ask. A future is priced as a CALL and a PUT at one strike trade it. No unhedged trade is ever kept overnight."""
import datetime as dt, time
import panel as PN
import data as D, opt as OP, train as TR
from assess import assess, short
def parts(k):
    """(what: c, p, f or one of the two-sided ones; +1 bought, -1 sold; hedged). Direction +1: gains when the price rises."""
    if k in TR.BOTHWAY: return k, 1 if k[0] == "s" else 0, True, 0
    w, q, h = k[0], 1 if k[1] == "b" else -1, k[2] == "h"; return w, q, h, q * (-1 if w == "p" else 1)
class Deal:
    def __init__(self, E): self.E = E
    @staticmethod
    def px(C, q, cp, K): x = C.get((K, cp)); return x and (x["ask"] if q > 0 else x["bid"]) or None
    def calc(self, legs, C, S, lot, T, v, n=1):
        """Largest loss and gain at expiry for these legs [(q, cp, K)], n lots, charges included. None when a price is missing or the gap is too wide."""
        P = [self.px(C, *l) for l in legs]
        if None in P or any(l[1] and C[l[2], l[1]]["bid"] < .7 * C[l[2], l[1]]["ask"] for l in legs): return None
        prem = sum(p for p, l in zip(P, legs) if l[1]); fee = 47.2 * len(legs) + .0015 * lot * n * prem + sum(.0009 * p * lot * n for p, l in zip(P, legs) if not l[1]); a = assess(legs, P, S, lot * n, T, v, fee); return dict(a, legs=[list(l) for l in legs], P=P, net=sum(l[0] * p for l, p in zip(legs, P)), fee=fee, gap=sum((C[l[2], l[1]]["ask"] - C[l[2], l[1]]["bid"]) for l in legs) * lot * n)
    def make(self, s, k, n=1):
        """The trade of kind k in the name s: the best one whose largest loss is inside his limit, and the other hedges beside it."""
        E = self.E; w, q, h, di = parts(k); bse = s in ("SENSEX", "BANKEX"); lot = (E.arena.fo.get("L") or {}).get(s) or (dict(SENSEX=20, BANKEX=30).get(s) if E.dh.on() else None); cap = E.train.rule("both")["cap"]; n = max(1, min(int(n), 20))
        if bse and not E.dh.on() or not lot: raise ValueError("इस नाम का असली option भाव ऐप को नहीं मिलता")
        c = E.both.chain(s); C, S, e = c["C"], c["S"], c["e"]; lot = bse and E.dh.lot(s, e) or lot; T = OP.years(e); O = {cp: sorted(K for K, x in C if x == cp and K and abs(K / S - 1) < .12 and C[K, x]["bid"] > 0 and C[K, x]["ask"] > 0) for cp in (1, -1)}
        if min(map(len, O.values())) < 4: raise ValueError("इसके option में अभी ख़रीदार और बेचने वाले कम हैं")
        near = lambda x, cp: min(O[cp], key=lambda K: abs(K - x)); a0 = near(S, 1); m = C[a0, 1]; v = OP.iv((m["bid"] + m["ask"]) / 2, S, a0, T, 1) or .25; B = []
        def add(L, kd=""):
            r = self.calc(L, C, S, lot, T, v, n)
            if r and (r["uG"] or (r["mg"] or 0) > 0) and (not h or not r["uL"] and (r["ml"] or 0) > 100): B.append(r)
        if w == "ic":
            for x in (.02, .03, .04, .05):
                a, b = near(S * (1 + x), 1), near(S * (1 - x), -1)
                for j in (1, 2, 3):
                    A = [K for K in O[1] if K > a][:j]; Z = [K for K in O[-1] if K < b][-j:]
                    if len(A) == j and len(Z) == j: add([(-1, 1, a), (1, 1, A[-1]), (-1, -1, b), (1, -1, Z[0])])
        elif w == "ifl":          # both sold at one strike, a further CALL and PUT bought: the loss is fixed on both sides
            for j in range(1, 7):
                A = [K for K in O[1] if K > a0][:j]; Z = [K for K in O[-1] if K < a0][-j:]
                if len(A) == j and len(Z) == j and a0 in O[-1]: add([(-1, 1, a0), (-1, -1, a0), (1, 1, A[-1]), (1, -1, Z[0])])
        elif w in ("sdl", "sgl"):          # both bought: gains from a fast move either way, loses at most what was paid; sold wings make it cheaper
            for x in ((0,) if w == "sdl" else (.01, .02, .03)):
                a, b = (a0, a0) if w == "sdl" else (near(S * (1 + x), 1), near(S * (1 - x), -1))
                if a not in O[1] or b not in O[-1] or w == "sgl" and a <= b: continue
                add([(1, 1, a), (1, -1, b)])
                for j in range(1, 7):
                    A = [K for K in O[1] if K > a][:j]; Z = [K for K in O[-1] if K < b][-j:]
                    if len(A) == j and len(Z) == j: add([(1, 1, a), (1, -1, b), (-1, 1, A[-1]), (-1, -1, Z[0])])
        elif w == "f":
            if (0., 0) not in C: raise ValueError("फ्यूचर का भाव अभी नहीं बन पाया")
            if not h: add([(q, 0, 0.)])
            else:
                for K in O[-q]:
                    if abs(K / S - 1) < .05: add([(q, 0, 0.), (1, -q, K)])
        else:
            cp = 1 if w == "c" else -1; M = [near(S * (1 + cp * x), cp) for x in ((0, .01, -.01, .02) if q > 0 else (.03, .02, .04, .05))]
            for K in dict.fromkeys(M):
                if not h: add([(q, cp, K)]); break
                F = [x for x in O[cp] if (x - K) * cp > 0]; F = (F if cp > 0 else F[::-1])[:6]          # the hedge lies further out than the main leg
                for K2 in F: add([(q, cp, K), (-q, cp, K2)])
        if not B: raise ValueError("इस सौदे की ठीक जोड़ी अभी नहीं मिली")
        if not h:
            r = B[0]; prem = r["P"][0] * lot * n
            if w == "f": f = E.both.feats(s, D.now()); per = float(f["atr"][-1]); per = max(.35 * per, min(per, cap / (lot * n))); ml = per * lot * n + r["fee"]; tgt = 2 * ml
            elif q < 0: ml, tgt = prem + r["fee"], .85 * prem
            else: ml, tgt = prem + r["fee"], None
            r = dict(r, plan=round(ml), tgt=tgt and round(tgt), mgn=round(prem if q > 0 else .18 * S * lot * n)); ok = ml <= cap; alt = []
            try: x = self.make(s, k[:2] + "h", n); alt = [x["r"]] + x["alt"][:4]
            except ValueError: pass
        else:
            for r in B: r.update(plan=r["ml"], tgt=r["mg"] and round(.85 * r["mg"]), mgn=round((.06 if w == "f" else 0) * S * lot * n) or r["ml"])
            I = [r for r in B if r["ml"] and r["ml"] <= cap]; ok = bool(I); key = lambda r: (q <= 0 and w != "f" or (r["mg"] or 9e9) >= 2 * r["ml"], r["pop"] > 50, r["ev"], -r["ml"])          # the better average after charges, not the highest chance of winning a few rupees
            r = max(I, key=key) if I else min(B, key=lambda r: r["ml"] or 9e9); alt = sorted((x for x in B if x is not r), key=lambda x: (x["ml"], -(x["mg"] or 9e9)))[:8]
        nm = lambda l: ("ख़रीदें" if l[0] > 0 else "बेचें") + ": " + (f"{l[2]:g} का {'CALL' if l[1] > 0 else 'PUT'}" if l[1] else "Future")
        for x in [r] + alt: x["words"] = [f"{nm(l)}, ₹{p:,.2f}, {n} लॉट ({lot * n:,})" for l, p in zip(x["legs"], x["P"])]
        st = self.state(s, S, k)
        for x in [r] + alt: x["steps"] = self.steps(x, st, cap, TR.KN.get(k)); x["bad"] = E.shield.assess(x, TR.KN.get(k)) + [z["w"] for z in x["steps"][1:3] if not z["ok"] and not x["plan"] > cap and not x["uL"]]
        sell = q < 0 and w not in ("ic", "ifl", "sdl", "sgl", "f")
        for x in [r] + alt:
            x["oc"] = E.oc.small(E.oc.report(s, di, [tuple(l) for l in x["legs"]], C, S, e, x, sell)) if w != "f" else None
            if x["oc"] and not x["oc"]["ok"]: x["bad"].append("option की जाँच: " + x["oc"]["why"])
        return dict(s=s, n=E.voice.name(s), k=k, kn=TR.KINDS[k], di=di, S=round(S, 2), lot=lot, lots=n, e=e.isoformat(), iv=round(100 * v, 1), cap=cap, ok=ok, r=r, alt=alt, hedged=h, rec=TR.KN.get(k), open=D.nse_open(), on=E.train.rule("both")[k])
    def state(self, s, S, k):
        """Market and share right now, and whether this kind of trade fits that state."""
        E = self.E; f = E.both.feats(s, D.now()); m = E.train.regime() if s != "NIFTY" else TR.regime(f, S); g = TR.regime(f, S); b = TR.box(f); w, q, h, di = parts(k); W = {1: "ऊपर के ट्रेंड में", 0: "साइडवेज़", -1: "नीचे के ट्रेंड में"}
        fit = None if g is None else bool(b and b["on"]) if w in ("sdl", "sgl") else g == 0 and not (b and b["on"]) if w in ("ic", "ifl") else g == di if q > 0 or w == "f" else g != -di
        want = "यह सौदा कंप्रेशन के बाद तेज़ चाल पर कमाता है" if w in ("sdl", "sgl") else "यह सौदा भाव दायरे में रहने पर कमाता है" if w in ("ic", "ifl") else f"यह सौदा भाव {'चढ़ने' if di > 0 else 'गिरने'} पर कमाता है" if q > 0 or w == "f" else f"यह सौदा भाव {'गिरने' if di > 0 else 'चढ़ने'} पर हारता है"
        now = "" if not b else f"; {b['days']} दिन से ₹{b['lo']:,g} से ₹{b['hi']:,g} के बीच" + (f" (कंप्रेशन, {b['by']} से)" if b["on"] else ""); return dict(m=m, g=g, fit=fit, want=want, box=b, words=("बाज़ार का हाल नहीं मिला" if m is None else f"NIFTY {W[m]}") + "; " + ("शेयर का हाल नहीं मिला" if g is None else f"शेयर {W[g]}") + now)
    @staticmethod
    def steps(r, st, cap, rec):
        """His order of 25 Dec 2026 before any entry: market, structure, loss and gain, chance, and only then the decision. The chance from today's premiums and the tested record stay two separate numbers."""
        rs = lambda v: f"₹{v:,.0f}"; g2 = r["uG"] or (r["mg"] or 0) >= 2 * r["plan"]; ok3 = not r["uL"] and r["plan"] <= cap and g2; L = [dict(t="बाज़ार और दिशा", ok=st["m"] is not None and st["g"] is not None, w=st["words"])]
        L.append(dict(t="उस हाल के लिए सही ढाँचा", ok=bool(st["fit"]), w=st["want"] + (": अभी का हाल मेल खाता है" if st["fit"] else ": अभी का हाल मेल नहीं खाता")))
        L.append(dict(t="नुकसान और फ़ायदा पहले से", ok=ok3, w=f"नुकसान {'की पक्की सीमा नहीं, stop पर ' if r['uL'] else ''}{rs(r['plan'])} (सीमा {rs(cap)}), फ़ायदा {'असीमित' if r['uG'] else rs(r['mg'] or 0)}" + ("" if g2 else ", जो नुकसान के दुगुने से कम है")))
        L.append(dict(t="जीत की संभावना 50% से ऊपर", ok=r["pop"] > 50, w=f"आज के option भाव से अनुमान {r['pop']}%", w2=f"पुरानी जाँच में {rec['win']}% ({rec['n']:,} सौदे)" + ("" if rec["ok"] else ", पर प्रॉफिट नहीं टिका") if rec else "इस तरह के सौदे की पुरानी जाँच नहीं हुई"))
        n = sum(x["ok"] for x in L); L.append(dict(t="तब सौदा", ok=n == 4, w="चारों शर्तें पूरी" if n == 4 else f"4 में से {n} शर्तें पूरी; फ़ैसला आपका")); return L
    def take(self, s, k, n=1, legs=None, sure=False):
        """The owner's own order: open it now with fake money. Returns (done, words)."""
        E = self.E; A = E.arena; now = D.now(); w, q, h, di = parts(k); t = now.time()
        if E.killed(): return False, E.killed()
        if not D.nse_open(now) or t < dt.time(9, 20): return False, "बाज़ार बंद है। यह सौदा बाज़ार खुलने पर (9:20 के बाद) ले सकते हैं"
        if not h and t >= dt.time(14, 55): return False, "नेकेड सौदा 2:55 के बाद नहीं खुलता, क्योंकि 3 बजे उसे हेज या बंद करना होता है"
        if not E.train.rule("both")[k]: return False, f"{TR.KINDS[k]} का बटन बंद है। पहले उसे चालू करें"
        try: m = self.make(s, k, n)
        except Exception as e: return False, str(e) if isinstance(e, ValueError) else "option का भाव नहीं मिला"
        r = next((x for x in [m["r"]] + m["alt"] if legs and [[float(y) for y in l] for l in x["legs"]] == [[float(y) for y in l] for l in legs]), None if legs else m["r"])
        if not r: return False, "भाव बदल गया। सौदा दोबारा देखकर लें"
        if r["plan"] > m["cap"]: return False, f"इसमें नुकसान ₹{r['plan']:,} तक जा सकता है, आपकी सीमा ₹{m['cap']:,} है। नहीं लिया"
        bad = E.shield.assess(r, m["rec"]) + ([] if not r.get("oc") or r["oc"]["ok"] else ["option की जाँच: " + r["oc"]["why"]]); w = E.room.why(s, di or 0, None, "आप"); bad += [x for x in (E.outside(s), w) if x]
        if bad and not sure: return False, "जोखिम की चेतावनी, आपकी हाँ के बिना नहीं लिया: " + "; ".join(bad)          # his decision, 25 Dec 2026: the app warns, he decides
        if any(p["sym"] == s for p in E.shield.P): return False, "इस नाम में सौदा पहले से खुला है"
        no = E.train.may("both", "OPT", di, True) or E.shield.gate(s, di, r["plan"], r["mgn"], E.both.book())
        if no: return False, no
        why = f"आपका आदेश: {TR.KINDS[k]}; " + "; ".join(r["words"]); o = dict(oc=r.get("oc"), pre={x: r[x] for x in ("ml", "mg", "uL", "uG", "rr", "be", "pop", "ev", "dd", "run")}, agent="both", mkt="OPT", sym=s, label=f"{s} {TR.KINDS[k].split(',')[0]} {'/'.join(f'{l[2]:g}' for l in r['legs'] if l[1]) or 'FUT'}", legs=r["legs"], S0=m["S"], dir=di, exp=m["e"], e=r["net"], q=m["lot"] * n, stop=0, s0=0, best=r["net"], n=0, atr=0, px=r["net"], fee=r["fee"], gap0=r["gap"], ml=r["plan"], r0=r["plan"], mgn=r["mgn"], day=now.date().isoformat(), last=None, at=time.time(), ek=f"आपका|{k}", est=False, why=why, tl=PN.vote(E), unit="यूनिट", kind=k)
        if r["tgt"]: o["mg"] = round(r["tgt"] / .85)
        if not h: o["naked"] = True
        with A.lock: E.s.addpos(o, "ARENA", "OPEN")
        w2 = f"{o['label']} ले लिया। नुकसान की सीमा ₹{r['plan']:,}" + ("। 3 बजे इसमें हेज जुड़ेगा, नहीं तो बंद होगा" if not h else f"; {short(r)}"); A.note("trade", "आपका सौदा: " + w2); return True, w2
    def night(self, p, C, n):
        """Before the close every unhedged trade gets the hedge that brings its largest loss inside the limit; when none does, it is closed today. Returns the reason to close, or None."""
        cap = self.E.train.rule(p["agent"])["cap"]; q, cp, K = p["legs"][0]; S = self.px(C, 1, 0, 0.) or p["S0"]; best = None
        X = [(1, -q, x) for x, y in C if y == -q and x] if not cp else [(-q, cp, x) for x, y in C if y == cp and x and (x - K) * cp > 0]
        for l in X:
            z = C[l[2], l[1]]; a = self.px(C, *l)
            if not a or abs(l[2] / S - 1) > .12 or z["bid"] < .7 * z["ask"]: continue
            legs = [tuple(p["legs"][0]), l]; fee = p["fee"] + 47.2 + .0015 * p["q"] * a; net = p["e"] + l[0] * a; r = assess(legs, [p["e"] * q, a], S, p["q"], max(1, (dt.date.fromisoformat(p["exp"]) - n.date()).days) / 365, .25, fee)
            if r["uL"] or not r["ml"] or r["ml"] > cap or not (r["uG"] or (r["mg"] or 0) > 0): continue
            sc = (r["mg"] or 9e9, -r["ml"])
            if best is None or sc > best[0]: best = (sc, l, a, net, fee, r)
        if not best: return "नेकेड सौदा रात में नहीं रहता; सीमा के अंदर हेज नहीं मिला"
        _, l, a, net, fee, r = best; z = C[l[2], l[1]]; p.update(legs=[p["legs"][0], list(l)], e=net, fee=fee, ml=r["ml"], mg=r["mg"], naked=False, mgn=r["ml"], pre={x: r[x] for x in ("ml", "mg", "uL", "uG", "rr", "be", "pop", "ev", "dd", "run")}, px=p["px"] + (z["bid"] if l[0] > 0 else -z["ask"]), why=p["why"] + f"; 3 बजे हेज जोड़ा: {l[2]:g} का {'CALL' if l[1] > 0 else 'PUT'} {'ख़रीदा' if l[0] > 0 else 'बेचा'} ₹{a:,.2f}, अब अधिकतम नुकसान ₹{r['ml']:,}"); p["best"] = p["px"]
        if p["mg"] is None: p.pop("mg")
        self.E.s.put(p); self.E.arena.note("trade", f"{p['label']}: रात के लिए हेज जुड़ा, अधिकतम नुकसान ₹{r['ml']:,}"); return None
