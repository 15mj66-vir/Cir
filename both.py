"""Both sides: every F&O share, every index with options, SENSEX, BANKEX and MCX, ready for a rise (CALL) and for a fall (PUT).
The market condition of each name picks the strategy by what that strategy earned on NSE's real closing premiums (evid.json) and by its own finished trades since. Every option trade is hedged: one leg bought, one sold, so the largest loss is known before entry, and the largest gain must be at least twice that."""
import datetime as dt, json, os, threading, time
import numpy as np, council as CO, panel as PN, broker, bsefo as BF, data as D, opt as OP, quant as Q, risk as RK, train as TR
from broker import charges
HERE = os.path.dirname(os.path.abspath(__file__)); EV = json.load(open(os.path.join(HERE, "evid.json"))); UPS, DNS = ("ऊपर टूटा", "ऊपर के ट्रेंड में वापसी", "ऊपर टूटा, ट्रेंड बिना"), ("नीचे टूटा", "नीचे के ट्रेंड में वापसी", "नीचे टूटा, ट्रेंड बिना")
IDX = dict(NIFTY=("NIFTY 50", "^NSEI"), BANKNIFTY=("BANK NIFTY", "^NSEBANK"), FINNIFTY=("FIN NIFTY", "NIFTY_FIN_SERVICE.NS"), MIDCPNIFTY=("MIDCAP NIFTY", "NIFTY_MID_SELECT.NS"), NIFTYNXT50=("NIFTY NEXT 50", "^NSMIDCP"), SENSEX=("SENSEX", "^BSESN"), BANKEX=("BANKEX", "BSE-BANK.BO"))
BSE = dict(SENSEX=(100., 20), BANKEX=(100., 30)); MCX = ("GC=F", "SI=F", "CL=F", "NG=F"); RR, OPENMAX, FRESH = 2., 12, 1200
def state(f, c, h, l, j=-1):
    """Conditions with price c now, the last finished bar at j. The same words as in the test."""
    e20, e50, e200, a = f["e20"][j], f["e50"][j], f["e200"][j], f["atr"][j]; k = len(f["c"]) + j + 1; hh, ll = float(np.max(f["h"][max(0, k - 20):k])), float(np.min(f["l"][max(0, k - 20):k])); u = e20 > e50 and c > e200; w = e20 < e50 and c < e200; S = []
    if c > hh: S.append(UPS[0] if u else UPS[2])
    if c < ll: S.append(DNS[0] if w else DNS[2])
    if u and f["l"][j] <= e20 and c > f["h"][j]: S.append(UPS[1])
    if w and f["h"][j] >= e20 and c < f["l"][j]: S.append(DNS[1])
    if not S and abs(e20 - e50) < .5 * a and hh - ll < 5 * a: S.append("दायरा")
    return S, dict(hh=hh, ll=ll, t=1 if u else -1 if w else 0, a=float(a))
class Both:
    def __init__(self, E): self.E = E; self.X = []; self.at = 0; self.strong = False; self.mc = None; self.lock = threading.RLock(); self.net = dict(ok=0, bad=0, why=None); self.t0 = time.time()
    @property
    def A(self): return self.E.arena
    # ---------- evidence ----------
    def own(self):
        o = {}
        for p in self.E.s.pos("ARENA", "CLOSED"):
            if p["agent"] == "both" and p.get("ek"): o.setdefault(p["ek"], []).append(p["R"])
        return o
    def judge(self, st, side, strong, own=None):
        """What this side earned in this condition: test results first, then moved by the app's own finished trades (50 test trades weigh as much as 50 of its own)."""
        k = f"{st}|{side}|{'S' if strong else 'W'}"; v = EV["opt"].get(k); L = (self.own() if own is None else own).get(k, [])
        if not v: return dict(k=k, avg=0, n=0, own=len(L), g="t", w="इस हालत की जाँच नहीं हुई")
        a = (v["avg"] * 50 + sum(L)) / (50 + len(L)); g = "b" if a < -.1 else TR.grade(st, side, strong)
        return dict(k=k, avg=round(a, 3), n=v["n"], win=v["win"], pf=v["pf"], own=len(L), g=g, w=f"{v['n']:,} पुराने सौदे: {v['win']}% जीते, औसत {v['avg']:+.2f} (1 = पूरा जोखिम)" + (f"; ऐप के अपने {len(L)} सौदे" if L else ""))
    # ---------- the names ----------
    def feats(self, s, n):
        E = self.E
        if s in IDX:
            if s == "NIFTY": return E.nf
            if s == "MIDCPNIFTY": return self.midcap(n)
            if s == "BANKEX": f, a, b = self.A.idx("^NSEBANK", n), E.Q.c.get("BSE-BANK.BO"), E.Q.c.get("^NSEBANK"); return {k: v * (a["prev"] / b["prev"]) if k in ("o", "h", "l", "c", "e20", "e50", "e200", "atr") else v for k, v in f.items()} if f and a and b else None
            return self.A.idx(IDX[s][1], n)
        if s in MCX: x = E.comf.get(s); return x[1] if x else None
        return ((E.S or {}).get("feats") or {}).get(s)
    def midcap(self, n):
        """NIFTY MIDCAP SELECT has no long feed, so its days are read from NSE's own closing files once and kept."""
        d = n.date()
        if self.mc and self.mc[0] == d: return self.mc[1]
        B = self.E.s.get("midcp") or {}; want = [x for x in self.E.H.days[-300:] if x.isoformat() not in B and x < d]
        if want:
            import concurrent.futures as cf
            def one(x):
                try: return x.isoformat(), D.index_day(x)["NIFTY MIDCAP SELECT"]
                except Exception: return x.isoformat(), None
            with cf.ThreadPoolExecutor(5) as ex: B.update({k: v for k, v in ex.map(one, want) if v})
            self.E.s.set("midcp", dict(sorted(B.items())[-320:]))
        if len(B) < 210: return None
        a = np.array([v for _, v in sorted(B.items())], float).T; self.mc = (d, dict(Q.features(*a, np.ones(a.shape[1])), d=[dt.date.fromisoformat(k).toordinal() for k in sorted(B)])); return self.mc[1]
    def quote(self, s):
        if s in MCX: q, bad = self.E.Q.get("COM", s, 1500); return None if bad else q
        if s in IDX: q = self.E.Q.c.get(IDX[s][1]); return q if q and time.time() - q["at"] < 1200 else None
        q = self.A.q.get(s); return q if q and time.time() - q["at"] < 900 and .78 < q["p"] / q["prev"] < 1.25 else None
    def scan(self, n):
        """Every name, both sides: the condition now, the level above which a CALL and below which a PUT comes, and what past trades say."""
        eq, mc = D.nse_open(n), D.mcx_open(n); L = self.A.fo.get("L") or {}
        if eq or not self.X: self.E.Q.pull([v[1] for v in IDX.values()])
        if mc or not self.X: self.E.Q.pull(["INR=X", *MCX])
        pl = self.E.s.get("plan") or {}; strong = (pl.get("breadth") or 0) > .5; own = self.own(); nm = self.E.voice.name; out = []; X = [(q["p"], f["e50"][-1]) for s in L if s not in IDX for q, f in [(self.quote(s), self.feats(s, n))] if q and f is not None]; broad = sum(a > b for a, b in X) > .5 * len(X) if len(X) > 100 else strong
        for s in [*IDX, *sorted(k for k in L if k not in IDX and "NIFTY" not in k), *MCX]:
            f = self.feats(s, n); q = self.quote(s); kind = "I" if s in IDX else "M" if s in MCX else "F"
            if f is None or len(f["c"]) < 210: out.append(dict(s=s, n=nm(s), kind=kind, no="इतिहास पूरा नहीं")); continue
            live = bool(q); c = q["p"] if q else float(f["c"][-1]); prev = q["prev"] if q else float(f["c"][-2]); S, m = state(f, c, c, c); old, _ = state(f, float(f["c"][-1]), 0, 0, -2); ev = self.E.event(s) if kind == "F" else None; r = dict(s=s, n=nm(s), kind=kind, p=round(c, 2), c=round(100 * (c / prev - 1), 2), live=live, up=round(m["hh"], 2), dn=round(m["ll"], 2), t=m["t"], a=m["a"], ev=ev, st=S, new=[x for x in S if x not in old], lot=L.get(s) or (BSE[s][1] if s in BSE else None), est=s in BSE and not self.E.dh.on())
            C = []
            for x in S:
                for side in (("CE",) if x in UPS[:2] else ("PE",) if x in DNS[:2] else ("CE", "PE")):
                    if kind == "M":
                        v = EV["com"].get("d20_long" if side == "CE" else "d20_short") or {}; a = (v.get("all") or {}); g = "t" if s != "NG=F" and x != "दायरा" else "b"; C.append(dict(st=x, d=1 if side == "CE" else -1, side="ख़रीद" if side == "CE" else "बिक्री", k=f"{x}|{side}|M", avg=a.get("r", 0), g=g, w=f"{a.get('n', 0)} पुराने सौदे: {a.get('win', 0)}% जीते, औसत {a.get('r', 0):+.2f}")); continue
                    C.append(dict(st=x, d=1 if side == "CE" else -1, side="CALL" if side == "CE" else "PUT", **self.judge(x, side, strong, own)))
            r["C"] = sorted(C, key=lambda x: -x["avg"])
            if kind == "F" and eq and live and q.get("o") and n.time() >= dt.time(14, 30): r["C"] = self.late(f, q, n, broad, own) + r["C"]
            out.append(r)
        with self.lock: self.X = out; self.at = time.time(); self.strong = strong
        return out
    def late(self, f, q, n, broad, own):
        """The setups that passed the retest, read near the close on the day's own bar, in the order of choice."""
        import arena as AR
        k = 330; z = lambda x, y: np.r_[f[x][-k:], y]; o, h, l, c, v = z("o", q["o"]), z("h", max(q["hi"], q["p"])), z("l", min(q["lo"], q["p"])), z("c", q["p"]), z("v", q["vol"] / AR.frac(n)); g = Q.features(o, h, l, c, v); S = dict(TR.setups(o, h, l, c, g)); out = []
        if q["p"] > float(g["e20"][-1]) and q["p"] > float(g["e50"][-1]): S = {}          # the share itself is still rising: never against its own price
        reg = self.E.train.regime()
        for st, form, strong, regs in TR.PLAN:
            if st not in S or strong and not broad or reg not in regs: continue
            p = TR.PROOF[st, form]; key = f"{st}|{form}"; L = own.get(key, []); avg = (p["avg"] * 50 + sum(L)) / (50 + len(L)); out.append(dict(st=st, d=-1, side=TR.WORD[form], form=form, sell=form == "sell", k=key, avg=round(avg, 3), n=p["n"], win=p["win"], own=len(L), lvl=S[st], a=float(g["atr"][-1]), g="g" if avg > 0 else "b", reg=TR.REGN[reg], w=f"NIFTY {TR.REGN[reg]}; {p['n']:,} पुराने असली सौदे: {p['win']}% जीते, औसत {p['avg']:+.2f} (1 = पूरा जोखिम)" + (f"; ऐप के अपने {len(L)} सौदे" if L else "")))
        return out
    # ---------- one hedged trade ----------
    def chain(self, s):
        """Live NSE chain. BSE gives no free live chain, so SENSEX and BANKEX premiums are the volatility of BSE's own last closes, strike by strike, carried by the live index and India VIX; such trades are marked."""
        if s not in BSE or self.E.dh.on() and D.nse_open():
            for k in range(2):
                try: c = self.A.chain(s, lo=8); self.net["ok"] += 1; return c          # as tested: at least eight days to expiry
                except Exception as e:
                    self.net["bad"] += 1; self.net["why"] = type(e).__name__
                    if k: raise
                    time.sleep(1.5)
        n = D.now(); q = self.quote(s); step, lot = BSE[s]
        if not q: raise ValueError("भाव नहीं")
        z = self.bse(s); L = [dt.date.fromisoformat(x) for x, q_ in sorted(z["exp"].items()) if len(q_["smile"]) > 4] if z else []; L = [x for x in L if (x - n.date()).days >= 8]
        if L: return dict(C=self.model(s, L[0], q["p"]), S=q["p"], e=L[0], got=time.time(), est=True, lot=z["exp"][L[0].isoformat()]["lot"])
        e = self.expiry(s, n.date() + dt.timedelta(8))
        return dict(C=self.model(s, e, q["p"]), S=q["p"], e=e, got=time.time(), est=True)
    @staticmethod
    def expiry(s, a):
        """The first BSE expiry on or after a: every Thursday for SENSEX, only the last Thursday of the month for BANKEX; the trading day before on a holiday."""
        e = a
        while True:
            if e.weekday() == 3 and (s != "BANKEX" or (e + dt.timedelta(7)).month != e.month):
                z = e
                while not D.tday(z): z -= dt.timedelta(1)
                if z >= a: return z
            e += dt.timedelta(1)
    def bse(self, s): x = BF.day(D.last_done(D.now())); return x and x[1].get(s)
    def model(self, s, e, S):
        T = OP.years(e); v = (self.E.vix or 14) / 100 * (1.15 if s == "BANKEX" else 1.); step = BSE[s][0]; at = round(S / step) * step; C = {}; z = self.bse(s); q = z and z["exp"].get(e.isoformat()); vx = self.E.vix or 0; old = self.vix0() if q else 0; k = min(1.5, max(.67, vx / old)) if vx and old else 1.
        for i in range(-70, 71):
            w = (q and BF.vol(q, at + i * step, S, T) or 0) * k or v
            for cp in (1, -1): p = OP.price(S, at + i * step, T, w, cp); C[at + i * step, cp] = dict(bid=round(max(p * .985 - .5, 0), 2), ask=round(p * 1.015 + .5, 2))
        return C
    def vix0(self):
        """India VIX at the close that the file belongs to: between then and now only this has moved the volatility."""
        x = self.E.Q.c.get("^INDIAVIX") or {}; return x.get("prev") if D.nse_open() else self.E.vix
    def plan(self, s, di, budget):
        """The hedged pair nearest to the price whose gain is at least twice its loss, within the money allowed. (plan, reason)"""
        L = self.A.fo.get("L") or {}; lot = BSE[s][1] if s in BSE else L.get(s)
        if not lot: return None, "लॉट की जानकारी नहीं"
        c = self.chain(s); lot = c.get("lot") or s in BSE and self.E.dh.lot(s, c["e"]) or lot; C, S = c["C"], c["S"]; Z = []; Ks = sorted(K for K, cp in C if cp == di and abs(K / S - 1) < .08); big = 0
        for K in Ks:
            for K2 in Ks:
                w = (K2 - K) * di; x, y = C[K, di], C[K2, di]
                if not .003 * S <= w <= .06 * S or not x["ask"] or not y["bid"] or x["bid"] < .8 * x["ask"] or y["bid"] < .8 * y["ask"]: continue
                net = x["ask"] - y["bid"]; fee = 94.4 + .0015 * lot * (x["ask"] + y["bid"]); ml = net * lot + fee; mg = (w - net) * lot - fee
                if net > 0 and mg >= RR * ml:
                    if ml <= budget: Z.append((round(abs(K - S) / S, 3), -mg / ml, K, K2, net, fee, ml, mg))
                    else: big += 1
        if not Z: return None, f"1:2 वाली जोड़ी है, पर एक लॉट का जोखिम ₹{budget:,.0f} से ज़्यादा है" if big else "1:2 रिस्क-रिवॉर्ड वाली हेज जोड़ी नहीं मिली"
        _, _, K, K2, net, fee, ml, mg = min(Z); t = "CE" if di > 0 else "PE"
        return dict(s=s, di=di, lot=lot, K=K, K2=K2, t=t, e=c["e"].isoformat(), net=net, fee=fee, ml=ml, mg=mg, rr=round(mg / ml, 1), est=bool(c.get("est")), label=f"{s} {K:g}/{K2:g} {t} {c['e']:%d-%m}", words=f"{K:g} का {'कॉल' if di > 0 else 'पुट'} ख़रीदा, हेज के लिए {K2:g} का {'कॉल' if di > 0 else 'पुट'} बेचा"), None
    def plan_itm(self, s, di, budget):
        """A bought pair of about 1:1 with the bought leg 1 to 4% inside the money, so that it wins more often than it loses. (plan, reason)"""
        lot = (self.A.fo.get("L") or {}).get(s)
        if s in BSE or not lot: return None, "इसका असली option भाव नहीं आता" if s in BSE else "लॉट की जानकारी नहीं"
        c = self.chain(s); C, S = c["C"], c["S"]; Z = []; Ks = sorted(K for K, x in C if x == di and abs(K / S - 1) < .08)
        for K in Ks:
            for K2 in Ks:
                w = (K2 - K) * di; x, y = C[K, di], C[K2, di]
                if not .015 * S <= w <= .05 * S or not .01 <= (S - K) * di / S <= .04 or not x["ask"] or not y["bid"]: continue
                net = x["ask"] - y["bid"]; fee = 94.4 + .0015 * lot * (x["ask"] + y["bid"]); ml = net * lot + fee; mg = (w - net) * lot - fee
                if net > 0 and mg > 0 and .7 <= mg / ml <= 1.3 and ml <= budget and self.cheap((x, y), lot, fee, ml): Z.append((abs(mg / ml - 1), w, K, K2, net, fee, ml, mg))
        if not Z: return None, "1:1 वाली सस्ती हेज जोड़ी नहीं मिली"
        _, _, K, K2, net, fee, ml, mg = min(Z); t = "CE" if di > 0 else "PE"; nm = "कॉल" if di > 0 else "पुट"
        return dict(s=s, di=di, lot=lot, K=K, K2=K2, t=t, e=c["e"].isoformat(), net=net, fee=fee, ml=ml, mg=mg, rr=round(mg / ml, 2), est=False, label=f"{s} {K:g}/{K2:g} {t} {c['e']:%d-%m}", words=f"{K:g} का {nm} ख़रीदा, हेज के लिए {K2:g} का {nm} बेचा"), None
    @staticmethod
    def cheap(legs, lot, fee, ml):
        """The bid-ask gap of both legs and the charges may take at most a fifth of the risk; the retest paid about an eighth."""
        return sum(x["ask"] - x["bid"] for x in legs) * lot + fee <= .2 * ml
    def plan_sell(self, s, di, budget):
        """Hedged selling: for a fall a CALL about 3% above the price is sold and a higher CALL bought, so the largest loss is known. (plan, reason)"""
        lot = (self.A.fo.get("L") or {}).get(s)
        if s in BSE or not lot: return None, "इसका असली option भाव नहीं आता" if s in BSE else "लॉट की जानकारी नहीं"
        c = self.chain(s); C, S = c["C"], c["S"]; cp = -di; Z = []; Ks = sorted(K for K, x in C if x == cp and abs(K / S - 1) < .14)
        for K in Ks:
            o = (S - K) * di / S
            if o < -.004: continue
            for K2 in Ks:
                w = (K - K2) * di; x, y = C[K, cp], C[K2, cp]
                if not .008 * S <= w <= .05 * S or not x["bid"] or not y["ask"] or x["bid"] < .8 * x["ask"] or y["bid"] < .8 * y["ask"]: continue
                cr = x["bid"] - y["ask"]; fee = 94.4 + .0015 * lot * (x["bid"] + y["ask"]); mg = cr * lot - fee; ml = (w - cr) * lot + fee
                if cr > 0 and mg > 0 and mg >= .2 * ml and ml <= budget and self.cheap((x, y), lot, fee, ml): Z.append((round(abs(o - .03), 3), abs(w / S - .02), K, K2, cr, fee, ml, mg))
        if not Z: return None, "हेज के साथ बेचने लायक जोड़ी नहीं मिली"
        _, _, K, K2, cr, fee, ml, mg = min(Z); t = "CE" if cp > 0 else "PE"; nm = "कॉल" if cp > 0 else "पुट"
        return dict(s=s, di=di, lot=lot, K=K, K2=K2, t=t, e=c["e"].isoformat(), net=-cr, fee=fee, ml=ml, mg=mg, rr=round(mg / ml, 2), est=False, sell=True, label=f"{s} {K:g}/{K2:g} {t} बिक्री {c['e']:%d-%m}", words=f"{K:g} का {nm} बेचा, हेज के लिए {K2:g} का {nm} ख़रीदा", legs=[[-1, cp, K], [1, cp, K2]]), None
    def book(self): b = self.A.books()["both"]; return b
    def enter(self, r, c, by=""):
        """Take the trade now. Returns (position id, words) or (None, reason)."""
        A, s, di = self.A, r["s"], c["d"]; n = D.now(); b = self.book(); bud = min(self.E.train.rule("both")["cap"], RK_() * b["eq"] * self.E.train.scale("both")); why = c["st"] + ("; " + by if by else ""); O = [p for p in A.P() if p["agent"] == "both"]
        if b["day"] <= -.015 * 2e6: return None, "आज की 1.5% नुकसान सीमा पूरी"
        if any(p["sym"] == s for p in O): return None, "इसमें सौदा पहले से खुला है"
        if len(O) >= OPENMAX: return None, f"{OPENMAX} सौदे खुले हैं, जगह नहीं"
        if not self.E.cfg()["est_ok"] and (r["kind"] == "M" and not self.E.Q.real(s) or s in BSE and not self.E.dh.on()): return None, "इसका असली भाव ऐप को नहीं मिलता, और अनुमान पर सौदा बंद है"
        no = self.E.killed() or self.E.train.may("both", "COM" if r["kind"] == "M" else "OPT", di) or CO.why(self.E, s, di, None, "दोनों तरफ़ एजेंट")
        if no: return None, no
        if r["kind"] == "M": return self.future(r, c, bud, b, why)
        try: p, bad = dict(sell=self.plan_sell, itm=self.plan_itm).get(c.get("form"), self.plan)(s, di, bud)
        except Exception as e: return None, f"option का भाव नहीं मिला ({type(e).__name__})"
        if not bad: bad = self.E.shield.gate(s, di, p["ml"], p["ml"], b) or self.E.hedge.veto(s, di)
        if bad: return None, bad
        legs = p.get("legs") or [[1, di, p["K"]], [-1, di, p["K2"]]]; ch = self.chain(s); c0, S = ch["C"], ch["S"]; T = OP.years(dt.date.fromisoformat(p["e"])); K0 = p["K"]; cp = legs[0][1]; x0 = c0[K0, cp]; v = OP.iv((x0["bid"] + x0["ask"]) / 2, S, K0, T, cp) or .2; import assess as AS
        a = AS.assess([tuple(l) for l in legs], [c0[k, x]["ask" if g > 0 else "bid"] for g, x, k in legs], S, p["lot"], T, v, p["fee"], c.get("win"))
        no, oc = self.E.oc.why(s, di, [tuple(l) for l in legs], c0, S, p["e"], a, bool(c.get("sell")))          # the owner, 27 Dec 2026: every fact of the option first, then the trade
        if no: return None, no
        with A.lock: pid = self.E.s.addpos(dict(oc=self.E.oc.small(oc), pre={k: a[k] for k in ("ml", "mg", "uL", "uG", "rr", "be", "pop", "ev", "dd", "run")}, agent="both", mkt="OPT", sym=s, label=p["label"], legs=legs, lvl=c.get("lvl"), a0=c.get("a"), S0=round(S, 2), sell=bool(c.get("sell")), dir=di, exp=p["e"], e=p["net"], q=p["lot"], stop=0, s0=0, best=p["net"], n=0, atr=0, px=p["net"], fee=p["fee"], gap0=sum((c0[k, x]["ask"] - c0[k, x]["bid"]) for _, x, k in legs) * p["lot"], ml=p["ml"], mg=p["mg"], r0=p["ml"], day=n.date().isoformat(), last=None, at=time.time(), ek=c["k"], est=p["est"], tl=(tl := PN.vote(self.E)), why=f"{why}{PN.words(tl, di, False)}; {p['words']}; ज़्यादा से ज़्यादा नुकसान ₹{p['ml']:,.0f}, फ़ायदा ₹{p['mg']:,.0f}", unit="यूनिट"), "ARENA", "OPEN")
        return pid, f"{r['n']}: {c['st']}। {p['words']}। " + (f"शेयर ₹{S:,.1f} पर एंट्री, structure का stop ₹{c['lvl'] - di * c['a']:,.1f}। " if c.get("lvl") and c.get("a") else "") + f"{AS.short(a)}।" + (" यह भाव अनुमान से है।" if p["est"] else "")
    def future(self, r, c, bud, b, why):
        s, di = r["s"], c["d"]
        if s == "NG=F": return None, "Natural Gas की रणनीति टेस्ट में फ़ेल है"
        nm, _, unit, lot, cost, mar, ct = D.COM[s]; q = self.quote(s)
        if not q: return None, "भाव पुराना है"
        e = q["p"] * (1 + di * .0005); a = r["a"]; per = 2 * a; k = int(bud / ((per + e * cost) * lot))
        if k < 1: return None, "एक लॉट भी 0.5% जोखिम में नहीं आता"
        k = min(k, int(max(0, b["eq"] - b["used"]) * .3 / (e * lot * mar)))
        if k < 1: return None, "मार्जिन के लिए जगह नहीं"
        qn = round(k * lot, 6); st = e - di * per; fee = charges("COM", di, qn * e)
        with self.A.lock: pid = self.E.s.addpos(dict(agent="both", mkt="COM", sym=s, label=f"{nm} {'ख़रीद' if di > 0 else 'बिक्री'}", side=di, e=e, q=qn, stop=st, s0=st, best=e, n=0, atr=a, px=e, fee=fee, day=D.now().date().isoformat(), last=None, at=time.time(), ek=c["k"], why=f"{why}; stop {st:,.0f}, लक्ष्य कम से कम {e + 2 * di * per:,.0f}", mar=mar, tl=PN.vote(self.E), unit=unit.split("/")[1], src=None, r0=per * qn), "ARENA", "OPEN")
        return pid, f"{nm}: {c['st']}। {e:,.0f} पर {'ख़रीदा' if di > 0 else 'बेचा'}, stop {st:,.0f}, पहला लक्ष्य {e + 2 * di * per:,.0f}। stop पर नुकसान लगभग {per * qn:,.0f} रुपये। MCX में हेज option का भाव नहीं आता, इसलिए बचाव stop से है।"
    # ---------- the loop ----------
    def tick(self, n):
        eq, mc = D.nse_open(n), D.mcx_open(n)
        early = time.time() - self.t0 < 2400 and (len(self.X) <= len(IDX) + len(MCX) or any(r.get("no") for r in self.X if r["kind"] != "F"))          # after a restart the names and their history arrive a few minutes later
        if not (eq or mc) and self.X and not early and time.time() - self.at < 1800: return
        self.scan(n); self.tidy()
        if self.A.off() or self.E.killed() or not (eq and dt.time(9, 30) <= n.time() < dt.time(15, 10) or mc and dt.time(9, 15) <= n.time() < dt.time(22, 30)): return
        d = n.date().isoformat(); done = self.E.s.get("both_done") or {}; done = done if done.get("d") == d else dict(d=d, x=[], g=0, t={}, seen={}, last=0); W = []; rule = self.E.train.rule("both"); now = time.time(); known = done.setdefault("seen", {}); gap = now - done.get("last", 0) > 300 and n.time() > dt.time(9, 35); done["last"] = now
        for r in self.X:
            if r.get("no") or not r["live"] or r["ev"] or r["kind"] == "M" or r["s"] in BSE or self.E.outside(r["s"]): continue
            for c in self.wants(r, rule):
                if not c.get("form") and n.time() >= dt.time(14, 45): continue
                i = f"{r['s']}:{c['d']}:{c['k']}"; known.setdefault(i, 0 if gap else now)          # a setup already there when the app starts looking is late: its move is behind it
                if (c.get("form") or now - known[i] <= FRESH) and f"{r['s']}:{c['d']}" not in done["x"]: W.append((c["g"] != "g", -c["avg"], r["kind"] == "F", -abs(r["c"]), r, c))
        self.E.s.set("both_done", done); W.sort(key=lambda x: x[:4]); tries = 0
        for *_, r, c in W:
            if tries >= 3 or done["g"] + sum(done["t"].values()) >= rule["max"]: break
            if f"{r['s']}:{c['d']}" in done["x"] or c["g"] == "t" and done["t"].get(str(c["d"]), 0) >= 1: continue
            tries += 1; done["x"].append(f"{r['s']}:{c['d']}"); self.E.s.set("both_done", done); tag = "जाँच में पास setup" if c["g"] == "g" else "परीक्षण: इस हालत का पुराना नतीजा कमज़ोर या बराबरी का"
            if self.E.cfg().get("ask_first"):
                def go(r=r, c=c): return self.take(r, c, tag, True)
                self.E.propose(f"{r['n']} में {c['side']} का setup बन रहा है: {c['st']}। {tag}। लूँ?", go); ok = True
            else: ok = self.take(r, c, tag)[0]
            if ok:
                if c["g"] == "g": done["g"] += 1
                else: done["t"][str(c["d"])] = 1
                self.E.s.set("both_done", done)
    def wants(self, r, rule):
        """The trades this name offers now that passed the retest (or trials, if the owner allows them): bought pairs and hedged sold pairs."""
        for c in r["C"]:
            if c.get("form") and c["g"] == "g" and rule[TR.kind(c["form"], c["d"])] and c["win"] >= rule["win"] and c["win"] > 50: out = [c]; break          # the first in the order of choice
        else: out = [c for c in r["C"][:1] if not c.get("form") and c["st"] in r["new"] and c["g"] == "t" and rule["trial"] and rule["cbh" if c["d"] > 0 else "pbh"] and c.get("win", 0) > 50]
        q, f = self.quote("NIFTY"), self.E.nf; up = None if not q or f is None else q["p"] > float(f["e20"][-1])
        if rule["mkt"]: out = [c for c in out if up is not None and up == (c["d"] > 0)]
        return [c for c in out if not rule["side"] or c["d"] == rule["side"]]
    def tidy(self):
        """Once, 25 Dec 2026: by the owner's order every option trade taken under the old rules, and every trade on an estimated price, is closed at the next price."""
        if self.E.s.get("both_tidy"): return
        for p in self.E.s.pos("ARENA", "OPEN"):
            w = "अनुमानित भाव वाला सौदा, अब ऐसे सौदे बंद हैं" if p.get("est") or p["mkt"] == "COM" else "मालिक का आदेश: पुराने नियम वाले सारे सौदे बंद" if p["agent"] in ("both", "fno", "opt") else None
            if w and not p.get("flag"): p["flag"] = w; self.E.s.put(p)
        self.E.s.set("both_tidy", 1)
    def night(self, p, C, n): return self.E.deal.night(p, C, n)
    def flip(self, p):
        """After a broken structure the opposite side is looked at at once, and taken only when it is itself a setup that passed the retest."""
        s, di = p["sym"], -p["dir"]; nm = "ऊपर" if di > 0 else "नीचे"; F = self.E.s.get("both_flip") or []; i = f"{D.now().date()}:{s}"
        if i in F: return False          # one turn a day for a name, never to and fro
        self.E.s.set("both_flip", ([i] + F)[:60]); r = next((x for x in self.X if x["s"] == s and not x.get("no") and x["live"]), None); c = r and next((c for c in r["C"] if c["d"] == di and c["g"] == "g" and c.get("form")), None)
        if not c: self.A.note("skip", f"{p['label']} का structure टूटा। उल्टी तरफ़ ({nm}) देखी, पर वहाँ जाँच में पास कोई setup नहीं है, इसलिए नहीं लिया"); return False
        tag = f"{p['label']} का structure टूटने पर उल्टी तरफ़"
        if self.E.cfg().get("ask_first"): self.E.propose(f"{r['n']} में structure टूटा। उल्टी तरफ़ {c['side']} लूँ?", lambda: self.take(r, c, tag, True)); return True
        return self.take(r, c, tag)[0]
    def take(self, r, c, tag, quiet=False):
        pid, w = self.enter(r, c, tag)
        if not pid: self.A.note("skip", f"दोनों तरफ़: {r['n']} {c['side']} नहीं लिया, {w}"); return False, w
        self.A.note("trade", f"दोनों तरफ़: {w}"); self.A.say("enter", w + ("" if quiet else " ठीक है? नहीं कहेंगे तो बंद कर दूँगा।"), s=r["n"], pid=pid, yn=0 if quiet else 1); self.E.note(f"{c['side']}: {r['n']}", w + " (नकली पैसा)"); return True, w
    def order(self, s, di):
        """The owner's own word: this name, CALL or PUT, now."""
        r = next((x for x in self.X if x["s"] == s), None)
        if not r: return False, "यह F&O या MCX की सूची में नहीं है"
        if r.get("no") or not r["live"]: return False, "अभी इसका चालू भाव नहीं है, बाज़ार खुला हो तब बोलें"
        c = next((c for c in r["C"] if c["d"] == di), None) or dict(st="आपका आदेश", d=di, side="CALL" if di > 0 else "PUT", k=f"आपका आदेश|{'CE' if di > 0 else 'PE'}|-", g="t"); return self.take(r, c, "आपका आदेश", True)
    def health(self): return dict(names=len(self.X), live=sum(bool(r.get("live")) for r in self.X), age=int(time.time() - self.at) if self.at else None, chain=self.net, open=sum(p["agent"] == "both" for p in self.E.s.pos("ARENA", "OPEN")))
    def cause(self, p):
        """Where an option trade's result comes from: the charges and the bid-ask gap paid at the start, and the move since."""
        g = p["pnl"] if "pnl" in p else self.A.pnl(p); m = p.get("gap0"); return dict(fee=round(-p["fee"]), gap=None if m is None else round(-m), move=round(g + p["fee"] + (m or 0)), cut=round(-p["ml"] * self.E.train.rule(p["agent"])["cut"] / 100))
    def view(self):
        P = [p for p in self.E.s.pos("ARENA", "OPEN") if p["agent"] == "both"]; C = [p for p in self.E.s.pos("ARENA", "CLOSED") if p["agent"] == "both"][::-1]; f = lambda p: dict(id=p["id"], n=p["label"], d=p.get("side") or p.get("dir"), pnl=round(p["pnl"] if "pnl" in p else self.A.pnl(p)), why=p["why"], day=p["day"], xw=p.get("xw"), R=p.get("R"), ml=p.get("ml") or p["r0"], est=p.get("est"), cause=self.cause(p) if p.get("mkt") == "OPT" else None, pre=p.get("pre"), S0=p.get("S0"), stop=round(p["lvl"] - p["dir"] * p["a0"], 1) if p.get("lvl") and p.get("a0") else None, tgt=round(.85 * p["mg"]) if p.get("mg") else None, flag=bool(p.get("flag")), fw=p.get("flag")); b = self.book()
        return dict(at=self.at, rows=self.X, strong=getattr(self, "strong", None), open=[f(p) for p in P], done=[f(p) for p in C[:20]], eq=b["eq"], ask=bool(self.E.cfg().get("ask_first")), pend=self.E.pending(), ev=[dict(k=k, **{x: v[x] for x in ("n", "win", "avg", "pf", "parts")}) for k, v in EV["opt"].items()], span=EV["span"], off=self.A.off(), dh=self.E.dh.on())
def RK_():
    from arena import RISK
    return RISK
