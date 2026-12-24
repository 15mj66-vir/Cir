"""Both sides: every F&O share, every index with options, SENSEX, BANKEX and MCX, ready for a rise (CALL) and for a fall (PUT).
The market condition of each name picks the strategy by what that strategy earned on NSE's real closing premiums (evid.json) and by its own finished trades since. Every option trade is hedged: one leg bought, one sold, so the largest loss is known before entry, and the largest gain must be at least twice that."""
import datetime as dt, json, os, threading, time
import numpy as np, broker, bsefo as BF, data as D, opt as OP, quant as Q, risk as RK
from broker import charges
HERE = os.path.dirname(os.path.abspath(__file__)); EV = json.load(open(os.path.join(HERE, "evid.json"))); UPS, DNS = ("ऊपर टूटा", "ऊपर के ट्रेंड में वापसी", "ऊपर टूटा, ट्रेंड बिना"), ("नीचे टूटा", "नीचे के ट्रेंड में वापसी", "नीचे टूटा, ट्रेंड बिना")
IDX = dict(NIFTY=("NIFTY 50", "^NSEI"), BANKNIFTY=("BANK NIFTY", "^NSEBANK"), FINNIFTY=("FIN NIFTY", "NIFTY_FIN_SERVICE.NS"), MIDCPNIFTY=("MIDCAP NIFTY", "NIFTY_MID_SELECT.NS"), NIFTYNXT50=("NIFTY NEXT 50", "^NSMIDCP"), SENSEX=("SENSEX", "^BSESN"), BANKEX=("BANKEX", "BSE-BANK.BO"))
BSE = dict(SENSEX=(100., 20), BANKEX=(100., 30)); MCX = ("GC=F", "SI=F", "CL=F", "NG=F"); RR, GOOD, OPENMAX = 2., 4, 12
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
    def __init__(self, E): self.E = E; self.X = []; self.at = 0; self.mc = None; self.lock = threading.RLock(); self.net = dict(ok=0, bad=0, why=None)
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
        a = (v["avg"] * 50 + sum(L)) / (50 + len(L)); ok = a > .02 and sum((x or 0) > 0 for x in v["parts"]) >= 2; g = "g" if ok else "b" if a < -.1 else "t"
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
        a = np.array([v for _, v in sorted(B.items())], float).T; self.mc = (d, Q.features(*a, np.ones(a.shape[1]))); return self.mc[1]
    def quote(self, s):
        if s in MCX: q, bad = self.E.Q.get("COM", s, 1500); return None if bad else q
        if s in IDX: q = self.E.Q.c.get(IDX[s][1]); return q if q and time.time() - q["at"] < 1200 else None
        q = self.A.q.get(s); return q if q and time.time() - q["at"] < 900 and .78 < q["p"] / q["prev"] < 1.25 else None
    def scan(self, n):
        """Every name, both sides: the condition now, the level above which a CALL and below which a PUT comes, and what past trades say."""
        eq, mc = D.nse_open(n), D.mcx_open(n); L = self.A.fo.get("L") or {}
        if eq or not self.X: self.E.Q.pull([v[1] for v in IDX.values()])
        if mc or not self.X: self.E.Q.pull(["INR=X", *MCX])
        pl = self.E.s.get("plan") or {}; strong = (pl.get("breadth") or 0) > .5; own = self.own(); nm = self.E.voice.name; out = []
        for s in [*IDX, *sorted(k for k in L if k not in IDX and "NIFTY" not in k), *MCX]:
            f = self.feats(s, n); q = self.quote(s); kind = "I" if s in IDX else "M" if s in MCX else "F"
            if f is None or len(f["c"]) < 210: out.append(dict(s=s, n=nm(s), kind=kind, no="इतिहास पूरा नहीं")); continue
            live = bool(q); c = q["p"] if q else float(f["c"][-1]); prev = q["prev"] if q else float(f["c"][-2]); S, m = state(f, c, c, c); old, _ = state(f, float(f["c"][-1]), 0, 0, -2); ev = self.E.event(s) if kind == "F" else None; r = dict(s=s, n=nm(s), kind=kind, p=round(c, 2), c=round(100 * (c / prev - 1), 2), live=live, up=round(m["hh"], 2), dn=round(m["ll"], 2), t=m["t"], a=m["a"], ev=ev, st=S, new=[x for x in S if x not in old], lot=L.get(s) or (BSE[s][1] if s in BSE else None), est=s in BSE)
            C = []
            for x in S:
                for side in (("CE",) if x in UPS[:2] else ("PE",) if x in DNS[:2] else ("CE", "PE")):
                    if kind == "M":
                        v = EV["com"].get("d20_long" if side == "CE" else "d20_short") or {}; a = (v.get("all") or {}); g = "t" if s != "NG=F" and x != "दायरा" else "b"; C.append(dict(st=x, d=1 if side == "CE" else -1, side="ख़रीद" if side == "CE" else "बिक्री", k=f"{x}|{side}|M", avg=a.get("r", 0), g=g, w=f"{a.get('n', 0)} पुराने सौदे: {a.get('win', 0)}% जीते, औसत {a.get('r', 0):+.2f}")); continue
                    C.append(dict(st=x, d=1 if side == "CE" else -1, side="CALL" if side == "CE" else "PUT", **self.judge(x, side, strong, own)))
            r["C"] = sorted(C, key=lambda x: -x["avg"]); out.append(r)
        with self.lock: self.X = out; self.at = time.time(); self.strong = strong
        return out
    # ---------- one hedged trade ----------
    def chain(self, s):
        """Live NSE chain. BSE gives no free live chain, so SENSEX and BANKEX premiums are the volatility of BSE's own last closes, strike by strike, carried by the live index and India VIX; such trades are marked."""
        if s not in BSE:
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
        e = n.date() + dt.timedelta(8)
        while e.weekday() != 3: e += dt.timedelta(1)
        while not D.tday(e): e -= dt.timedelta(1)
        return dict(C=self.model(s, e, q["p"]), S=q["p"], e=e, got=time.time(), est=True)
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
        c = self.chain(s); lot = c.get("lot") or lot; C, S = c["C"], c["S"]; Z = []; Ks = sorted(K for K, cp in C if cp == di and abs(K / S - 1) < .08); big = 0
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
    def book(self): b = self.A.books()["both"]; return b
    def enter(self, r, c, by=""):
        """Take the trade now. Returns (position id, words) or (None, reason)."""
        A, s, di = self.A, r["s"], c["d"]; n = D.now(); b = self.book(); bud = RK_() * b["eq"]; why = c["st"] + ("; " + by if by else ""); O = [p for p in A.P() if p["agent"] == "both"]
        if b["day"] <= -.015 * 2e6: return None, "आज की 1.5% नुकसान सीमा पूरी"
        if any(p["sym"] == s for p in O): return None, "इसमें सौदा पहले से खुला है"
        if len(O) >= OPENMAX: return None, f"{OPENMAX} सौदे खुले हैं, जगह नहीं"
        if r["kind"] == "M": return self.future(r, c, bud, b, why)
        try: p, bad = self.plan(s, di, bud)
        except Exception as e: return None, f"option का भाव नहीं मिला ({type(e).__name__})"
        if bad: return None, bad
        c0 = self.chain(s)["C"]; T = OP.years(dt.date.fromisoformat(p["e"])); S = self.chain(s)["S"]; K0 = p["K"]; x0 = c0[K0, di]; v = OP.iv((x0["bid"] + x0["ask"]) / 2, S, K0, T, di) or .2; import assess as AS
        a = AS.assess([(1, di, K0), (-1, di, p["K2"])], [x0["ask"], c0[p["K2"], di]["bid"]], S, p["lot"], T, v, p["fee"], c.get("win"))
        with A.lock: pid = self.E.s.addpos(dict(pre={k: a[k] for k in ("ml", "mg", "uL", "uG", "rr", "be", "pop", "ev", "dd", "run")}, agent="both", mkt="OPT", sym=s, label=p["label"], legs=[[1, di, p["K"]], [-1, di, p["K2"]]], dir=di, exp=p["e"], e=p["net"], q=p["lot"], stop=0, s0=0, best=p["net"], n=0, atr=0, px=p["net"], fee=p["fee"], ml=p["ml"], mg=p["mg"], r0=p["ml"], day=n.date().isoformat(), last=None, at=time.time(), ek=c["k"], est=p["est"], why=f"{why}; {p['words']}; ज़्यादा से ज़्यादा नुकसान ₹{p['ml']:,.0f}, फ़ायदा ₹{p['mg']:,.0f}", unit="यूनिट"), "ARENA", "OPEN")
        return pid, f"{r['n']}: {c['st']}। {p['words']}। {AS.short(a)}।" + (" यह भाव अनुमान से है।" if p["est"] else "")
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
        with self.A.lock: pid = self.E.s.addpos(dict(agent="both", mkt="COM", sym=s, label=f"{nm} {'ख़रीद' if di > 0 else 'बिक्री'}", side=di, e=e, q=qn, stop=st, s0=st, best=e, n=0, atr=a, px=e, fee=fee, day=D.now().date().isoformat(), last=None, at=time.time(), ek=c["k"], why=f"{why}; stop {st:,.0f}, लक्ष्य कम से कम {e + 2 * di * per:,.0f}", mar=mar, unit=unit.split("/")[1], src=None, r0=per * qn), "ARENA", "OPEN")
        return pid, f"{nm}: {c['st']}। {e:,.0f} पर {'ख़रीदा' if di > 0 else 'बेचा'}, stop {st:,.0f}, पहला लक्ष्य {e + 2 * di * per:,.0f}। stop पर नुकसान लगभग {per * qn:,.0f} रुपये। MCX में हेज option का भाव नहीं आता, इसलिए बचाव stop से है।"
    # ---------- the loop ----------
    def tick(self, n):
        eq, mc = D.nse_open(n), D.mcx_open(n)
        if not (eq or mc) and self.X and time.time() - self.at < 1800: return
        self.scan(n)
        if self.A.off() or not (eq and dt.time(9, 30) <= n.time() < dt.time(14, 45) or mc and dt.time(9, 15) <= n.time() < dt.time(22, 30)): return
        d = n.date().isoformat(); done = self.E.s.get("both_done") or {}; done = done if done.get("d") == d else dict(d=d, x=[], g=0, t={}); W = []
        for r in self.X:
            if r.get("no") or not r["live"] or r["ev"] or r["kind"] != "M" and not (eq and dt.time(9, 30) <= n.time() < dt.time(14, 45)): continue
            for c in r["C"][:1]:
                if c["st"] in r["new"] and c["g"] != "b" and f"{r['s']}:{c['d']}" not in done["x"]: W.append((c["g"] != "g", r["kind"] == "F", -c["avg"], -abs(r["c"]), r, c))
        W.sort(key=lambda x: x[:4]); tries = 0
        for *_, r, c in W:
            if tries >= 3: break
            if c["g"] == "g" and done["g"] >= GOOD or c["g"] == "t" and done["t"].get(str(c["d"]) + r["kind"], 0) >= 1: continue
            tries += 1; done["x"].append(f"{r['s']}:{c['d']}"); self.E.s.set("both_done", done); tag = "जाँच में ठीक रही strategy" if c["g"] == "g" else "परीक्षण: इस हालत का पुराना नतीजा कमज़ोर या बराबरी का"
            if self.E.cfg().get("ask_first"):
                def go(r=r, c=c): return self.take(r, c, tag, True)
                try: pl_ = next((x for x in self.E.pre.view(r["s"], c["d"])["rows"] if x["take"]), None)
                except Exception: pl_ = None
                import assess as AS
                pw = "" if not pl_ else " stop पर नुकसान लगभग " + f"{pl_['ml']:,} रुपये।" if pl_.get("gap") else " " + AS.short(pl_) + "।"
                self.E.propose(f"{r['n']} में {c['side']} का setup बन रहा है: {c['st']}। {tag}।{pw} लूँ?", go); ok = True
            else: ok = self.take(r, c, tag)[0]
            if ok:
                if c["g"] == "g": done["g"] += 1
                else: k = str(c["d"]) + r["kind"]; done["t"][k] = done["t"].get(k, 0) + 1
                self.E.s.set("both_done", done)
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
    def view(self):
        P = [p for p in self.E.s.pos("ARENA", "OPEN") if p["agent"] == "both"]; C = [p for p in self.E.s.pos("ARENA", "CLOSED") if p["agent"] == "both"][::-1]; f = lambda p: dict(id=p["id"], n=p["label"], d=p.get("side") or p.get("dir"), pnl=round(p["pnl"] if "pnl" in p else self.A.pnl(p)), why=p["why"], day=p["day"], xw=p.get("xw"), R=p.get("R"), ml=p.get("ml") or p["r0"], est=p.get("est"), pre=p.get("pre"), flag=bool(p.get("flag"))); b = self.book()
        return dict(at=self.at, rows=self.X, strong=getattr(self, "strong", None), open=[f(p) for p in P], done=[f(p) for p in C[:20]], eq=b["eq"], ask=bool(self.E.cfg().get("ask_first")), pend=self.E.pending(), ev=[dict(k=k, **{x: v[x] for x in ("n", "win", "avg", "pf", "parts")}) for k, v in EV["opt"].items()], span=EV["span"], off=self.A.off())
def RK_():
    from arena import RISK
    return RISK
