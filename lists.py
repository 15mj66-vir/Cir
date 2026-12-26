"""Share lists for the screen: NSE's Nifty 100, Midcap 150 and Smallcap 250, and the listed start-ups that were unicorns. For each share: today's move, distance from its all-time high and low, and how many times it has grown. The odds shown beside a list are counted from the past (odds.json), never a promise."""
import concurrent.futures as cf, json, os, threading, time
import numpy as np, data as D
HERE = os.path.dirname(os.path.abspath(__file__)); J = json.load(open(os.path.join(HERE, "caps.json"))); CAP, UNI = J["cap"], J["uni"]; ODDS = json.load(open(os.path.join(HERE, "odds.json"))); ALL = list(dict.fromkeys([*CAP, *UNI]))
def long(sym):
    """Whole life of a share in months, prices corrected for splits and bonus by Yahoo. A single absurd low or high in the feed is dropped."""
    j = D.chart(sym + ".NS", "max", "1mo"); q = j["indicators"]["quote"][0]; R = []
    for i, t in enumerate(j["timestamp"]):
        o, h, l, c = (q[k][i] for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0: continue
        R.append((time.strftime("%Y-%m", time.gmtime(t + 19800)), min(h, 1.6 * max(o, c)), max(l, .5 * min(o, c)), c))
    if not R: raise ValueError("इतिहास नहीं")
    i = max(range(len(R)), key=lambda k: R[k][1]); n = min(range(len(R)), key=lambda k: R[k][2]); b = R[max(0, len(R) - 37)]
    b24 = R[-25][3] if len(R) >= 25 else None
    return dict(b24=b24, hi=R[i][1], hid=R[i][0], lo=R[n][2], lod=R[n][0], b=b[3], bd=b[0], m=len(R), last=R[-1][3])
class Lists:
    def __init__(self, E): self.E = E; self.busy = False
    def kick(self):
        L = self.E.s.get("lists") or {}
        if self.busy or L.get("v") == 2 and time.time() - L.get("at", 0) < 72000: return
        self.busy = True; threading.Thread(target=self.pull, daemon=True).start()
    def pull(self):
        try:
            def one(s):
                for k in range(3):
                    try: return s, long(s)
                    except Exception: time.sleep(1.5 * (k + 1))
                return s, None
            W = ALL + [s for s in self.wide() if s not in ALL]
            with cf.ThreadPoolExecutor(5) as ex: got = {s: v for s, v in ex.map(one, W) if v}
            old = (self.E.s.get("lists") or {}).get("x") or {}
            if len(got) < .8 * len(ALL): self.E.err["शेयर सूची"] = f"{len(got)} / {len(ALL)} शेयरों का पुराना भाव आया"; self.E.s.set("lists", dict(v=2, at=time.time() - 72000 + 1800, x={**old, **got}))
            else: self.E.err.pop("शेयर सूची", None); self.E.s.set("lists", dict(v=2, at=time.time(), x={**old, **got}))
        finally: self.busy = False
    def rows(self):
        E = self.E; X = (E.s.get("lists") or {}).get("x") or {}; F = (E.S or {}).get("feats") or {}; now = time.time(); r12 = {s: f["c"][-1] / f["c"][-253] for s, f in F.items() if len(f["c"]) > 252}; v = np.sort(np.array(list(r12.values()) or [0.])); bar = float(np.quantile(v, .9)); out = []; live = 0
        for s in ALL:
            x, f, q = X.get(s), F.get(s), E.arena.q.get(s); on = q and q.get("prev") and now - q["at"] < 900 and .75 < q["p"] / q["prev"] < 1.25; live += bool(on)
            p = q["p"] if on else float(f["c"][-1]) if f else x["last"] if x else None
            if not p: continue
            c = p / q["prev"] - 1 if on else float(f["c"][-1] / f["c"][-2] - 1) if f and len(f["c"]) > 1 else None; k = CAP.get(s); r = dict(s=s, n=UNI.get(s) or k[1], k=k[0] if k else "", u=s in UNI, p=round(p, 2), c=None if c is None else round(100 * c, 2))
            if x and (not f or .7 < x["last"] / float(f["c"][-1]) < 1.4):          # a split between the two feeds would make the distances wrong: then none is shown
                H = max([x["hi"], p] + ([float(np.max(f["h"]))] if f else [])); L = min([x["lo"], p] + ([float(np.min(f["l"]))] if f else [])); g = p / x["b"]
                r.update(hi=round(H, 2), hid=x["hid"], dh=round(100 * (p / H - 1), 1), lo=round(L, 2), lod=x["lod"], dl=round(100 * (p / L - 1), 1), g=round(g, 1), gy=x["bd"], y=min(3, round(x["m"] / 12, 1)), mb=bool(g >= 3), race=bool(f and r12.get(s, 0) >= bar and p >= .85 * H and p > f["e200"][-1]))
            out.append(r)
        return out, live
    def wide(self):
        """Shares outside the three lists that also grew fast or score high, so the growth scan covers the whole market."""
        F = (self.E.S or {}).get("feats") or {}; V = {s: f["c"][-1] / f["c"][0] for s, f in F.items() if float(np.mean(f["c"][-60:] * f["v"][-60:])) > 5e7 and f["c"][-1] > 20}; return sorted(V, key=lambda s: -V[s])[:120] + [r[0] for r in self.score()[:60]]
    def score(self):
        """The tested rule: rising steadily for six and twelve months, above a rising 200-day average, near its high. [(share, points, 12-month, 6-month)]"""
        F = (self.E.S or {}).get("feats") or {}; X = getattr(self, "_sc", None)
        if X and X[0] is F: return X[1]
        A = []
        for s, f in F.items():
            c = f["c"]
            if len(c) < 260 or c[-1] <= 20 or float(np.mean(c[-60:] * f["v"][-60:])) < 5e7: continue
            m, m0 = np.mean(c[-200:]), np.mean(c[-220:-20]); r = np.diff(np.log(c[-253:])); A.append((s, c[-1] / c[-127] - 1, c[-22] / c[-253] - 1, np.sqrt(np.mean(r * r)), bool(c[-1] > m > m0 and c[-1] >= .85 * np.max(f["h"])), c[-1] / c[-253] - 1))
        if not A: return []
        rk = lambda v: np.argsort(np.argsort(v)) / max(1, len(v) - 1); a = np.array([[x[1], x[2], x[2] / x[3]] for x in A], float); p = rk(a[:, 0]) + rk(a[:, 1]) + rk(a[:, 2]); out = sorted(((x[0], round(float(q) / 3 * 100), x[5], x[1]) for x, q in zip(A, p) if x[4]), key=lambda z: -z[1]); self._sc = (F, out); return out
    def strong(self):
        """First sieve of the 20%-a-year list, as counted on ten years of prices (research/train10y_2026-12-26/mb2.py): rising 200-day average, within 15% of the high, in the best 30% by six- and twelve-month strength, and calmer than the middle share."""
        F = (self.E.S or {}).get("feats") or {}; c0 = getattr(self, "_st", None)
        if c0 and c0[0] is F: return c0[1]
        A = []
        for s, f in F.items():
            c = f["c"]
            if len(c) < 260 or c[-1] <= 20 or s.endswith(".BO"): continue
            v = float(np.diff(np.log(c[-254:])).std() * 252 ** .5); y = float(c[-1] / c[-253] - 1); A.append((s, float(c[-1] / c[-127] - 1), float(c[-22] / c[-253] - 1), y / max(v, .05), v, bool(c[-1] > f["e200"][-1] > f["e200"][-61]), float(c[-1] / np.max(f["h"]) - 1), y))
        if len(A) < 50: return []
        rk = lambda k: np.argsort(np.argsort([a[k] for a in A])) / (len(A) - 1); p = (rk(1) + rk(2) + rk(3)) / 3; m = float(np.median([a[4] for a in A])); out = sorted((dict(s=a[0], st=round(100 * float(q)), y=a[7]) for a, q in zip(A, p) if a[5] and a[6] > -.15 and q > .7 and a[4] < m), key=lambda x: -x["st"]); self._st = (F, out); return out
    def books(self, s):
        """Second sieve, from the company's own yearly and quarterly results. None: no answer from the source."""
        import requests
        T = ("annualNetIncome", "annualStockholdersEquity", "annualTotalDebt", "annualOperatingCashFlow", "quarterlyNetIncome", "quarterlyBasicAverageShares", "annualBasicAverageShares"); V = {}
        j = requests.get(f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{requests.utils.quote(s)}.NS", params=dict(symbol=s + ".NS", type=",".join(T), period1=1500000000, period2=int(time.time())), headers=D.H, timeout=15).json()["timeseries"]["result"]
        for x in j: k = x["meta"]["type"][0]; V[k] = [(z["asOfDate"], z["reportedValue"]["raw"]) for z in x.get(k) or [] if z]
        n, e, d, o, q = ([z[1] for z in V.get(k) or []] for k in T[:5]); sh = [z[1] for z in V.get(T[5]) or V.get(T[6]) or []]
        if not n or not e: return None
        return dict(np3=(n[-1] / n[-4]) ** (1 / 3) - 1 if len(n) >= 4 and n[-4] > 0 and n[-1] > 0 else None, roe=n[-1] / e[-1] if e[-1] > 0 else None, de=(d[-1] if d else 0) / e[-1] if e[-1] > 0 else None, ocf=o[-1] / n[-1] if o and n[-1] > 0 else None, qn=q[-1] / q[-5] - 1 if len(q) >= 5 and q[-5] > 0 else None, qd=(V.get(T[4]) or [[None]])[-1][0], loss=sum(x < 0 for x in n[-4:]), eps=sum(q[-4:]) / sh[-1] if len(q) >= 4 and sh and sh[-1] else None)
    @staticmethod
    def sound(b, fin):
        """Profit up 15% a year for three years and still rising, return on equity 15%, no loss year; debt under equity and cash behind the profit, which banks and lenders cannot be asked."""
        return bool(b and (b["np3"] or 0) >= .15 and (b["roe"] or 0) >= .15 and (fin or b["de"] is not None and b["de"] <= 1 and (b["ocf"] or 0) >= .5) and (b["qn"] or 0) > 0 and not b["loss"])
    def multi(self):
        """The names that pass both sieves today; results are asked for once a week, a few at a time."""
        from engine import SECT
        L = self.strong(); K = self.E.s.get("mbk") or {}; old = [x["s"] for x in L if time.time() - (K.get(x["s"]) or {}).get("at", 0) > 7 * 86400]
        if old and not getattr(self, "mbb", False):
            self.mbb = True
            def go():
                try:
                    for s in old:
                        try: K[s] = dict(at=time.time(), b=self.books(s))
                        except Exception: K[s] = dict(at=time.time() - 6.8 * 86400, b=(K.get(s) or {}).get("b"))
                        time.sleep(.3)
                    self.E.s.set("mbk", {x["s"]: K[x["s"]] for x in L if x["s"] in K})
                finally: self.mbb = False
            threading.Thread(target=go, daemon=True).start()
        F = self.E.S["feats"] if self.E.S else {}; R = []; fin = lambda s: "Financial" in str(SECT.get(s) or (CAP[s][2] if s in CAP else ""))
        for x in L:
            b = (K.get(x["s"]) or {}).get("b")
            if self.sound(b, fin(x["s"])): p = float(F[x["s"]]["c"][-1]); R.append(dict(s=x["s"], n=UNI.get(x["s"]) or (CAP[x["s"]][1] if x["s"] in CAP else self.E.voice.name(x["s"])), p=round(p, 2), st=x["st"], y=round(100 * x["y"]), np3=round(100 * b["np3"]), roe=round(100 * b["roe"]), de=None if fin(x["s"]) else round(b["de"], 2), qn=round(100 * b["qn"]), qd=b["qd"], pe=round(p / b["eps"]) if b["eps"] and b["eps"] > 0 else None))
        return dict(rows=R[:25], strong=len(L), left=len(old), n=len(F))
    def results(self, s):
        """Sales and profit of the last four quarters against the four before, as the company reported them."""
        import requests
        K = self.E.s.get("fin") or {}; o = K.get(s)
        if o and time.time() - o["at"] < 7 * 86400: return o
        try:
            t = "quarterlyOperatingRevenue,quarterlyNetIncome,annualOperatingRevenue,annualNetIncome"; j = requests.get(f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{requests.utils.quote(s)}.NS", params=dict(symbol=s + ".NS", type=t, period1=1600000000, period2=int(time.time())), headers=D.H, timeout=12).json()["timeseries"]["result"]; V = {}
            for x in j: k = x["meta"]["type"][0]; V[k] = {z["asOfDate"]: z["reportedValue"]["raw"] for z in x.get(k) or [] if z}
            def yoy(k):
                q = V.get("quarterly" + k) or {}
                for d in sorted(q, reverse=True)[:2]:
                    e = f"{int(d[:4]) - 1}{d[4:]}"
                    if q.get(e, 0) > 0: return round(100 * (q[d] / q[e] - 1)), d
                a = sorted((V.get("annual" + k) or {}).items())[-2:]; return (round(100 * (a[1][1] / a[0][1] - 1)), a[1][0]) if len(a) == 2 and a[0][1] > 0 else (None, None)
            (sg, d), (pg, _) = yoy("OperatingRevenue"), yoy("NetIncome"); o = dict(at=time.time(), sg=sg, pg=pg, d=d)
        except Exception: o = dict(at=time.time() - 6 * 86400, sg=None, pg=None, d=None)
        self.E.s.set("fin", {**(self.E.s.get("fin") or {}), s: o}); return o
    def growth(self):
        """(a) the shares that grew most in two years, (b) ten names the tested rule picks now."""
        E = self.E; X = (E.s.get("lists") or {}).get("x") or {}; F = (E.S or {}).get("feats") or {}; ev = json.load(open(os.path.join(HERE, "evid.json")))["growth"] if not hasattr(self, "_ev") else self._ev; self._ev = ev; nm = lambda s: UNI.get(s) or (CAP[s][1] if s in CAP else E.voice.name(s)); fin = E.s.get("fin") or {}
        def row(s, **k):
            f = F[s]; q = E.arena.q.get(s); on = q and time.time() - q["at"] < 900 and .75 < q["p"] / q["prev"] < 1.25; p = q["p"] if on else float(f["c"][-1]); c = p / q["prev"] - 1 if on else float(f["c"][-1] / f["c"][-2] - 1); x = X.get(s) or {}; z = fin.get(s) or {}
            return dict(s=s, n=nm(s), p=round(p, 2), c=round(100 * c, 2), k=CAP[s][0] if s in CAP else "", sec=CAP[s][2] if s in CAP else "", g1=round(100 * (p / f["c"][-253] - 1)) if len(f["c"]) > 253 else None, g2=round(100 * (p / x["b24"] - 1)) if x.get("b24") else None, sg=z.get("sg"), pg=z.get("pg"), qd=z.get("d"), stop=round(float(p - 3 * f["atr"][-1]), 1), **k)
        B = [s for s, x in X.items() if s in F and x.get("b24") and .7 < x["last"] / float(F[s]["c"][-1]) < 1.4 and float(np.mean(F[s]["c"][-60:] * F[s]["v"][-60:])) > 5e7]; B.sort(key=lambda s: -F[s]["c"][-1] / X[s]["b24"]); P = [z for z in self.score() if (X.get(z[0]) or {}).get("m", 0) >= 24][:10]
        if (P or B) and not getattr(self, "fb", False) and any(s not in fin for s in [z[0] for z in P] + B[:20]):
            self.fb = True
            def go():
                try: [self.results(s) for s in [z[0] for z in P] + B[:20]]
                finally: self.fb = False
            threading.Thread(target=go, daemon=True).start()
        return dict(mb=self.multi(), best=[row(s) for s in B[:20]] if X else [], next=[row(s, sc=a) for s, a, _, _ in P] if X else [], odds=ev, n=len(F))
    def view(self):
        R, live = self.rows(); d = self.E.H.days; return dict(rows=R, live=live > 100, day=d[-1].isoformat() if d else None, date=J["date"], odds=ODDS, growth=self.growth(), at=(self.E.s.get("lists") or {}).get("at"), busy=self.busy)
    def pick(self, u="", g="", o="up", n=10):
        """The same choice as the buttons on the screen. u: L, M, S, U or all. g: mb (has grown three times), race. o: up, dn, ath, atl."""
        R = [r for r in self.rows()[0] if (not u or r["k"] == u or u == "U" and r["u"]) and (not g or r.get(g))]; K = dict(up=lambda r: -r["c"], dn=lambda r: r["c"], ath=lambda r: -r["dh"], atl=lambda r: r["dl"], g=lambda r: -r["g"])[o]; need = dict(up="c", dn="c", ath="dh", atl="dl", g="g")[o]
        return sorted((r for r in R if r.get(need) is not None), key=K)[:n]
