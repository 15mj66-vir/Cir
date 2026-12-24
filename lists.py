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
        return dict(best=[row(s) for s in B[:20]] if X else [], next=[row(s, sc=a) for s, a, _, _ in P] if X else [], odds=ev, n=len(F))
    def view(self):
        R, live = self.rows(); d = self.E.H.days; return dict(rows=R, live=live > 100, day=d[-1].isoformat() if d else None, date=J["date"], odds=ODDS, growth=self.growth(), at=(self.E.s.get("lists") or {}).get("at"), busy=self.busy)
    def pick(self, u="", g="", o="up", n=10):
        """The same choice as the buttons on the screen. u: L, M, S, U or all. g: mb (has grown three times), race. o: up, dn, ath, atl."""
        R = [r for r in self.rows()[0] if (not u or r["k"] == u or u == "U" and r["u"]) and (not g or r.get(g))]; K = dict(up=lambda r: -r["c"], dn=lambda r: r["c"], ath=lambda r: -r["dh"], atl=lambda r: r["dl"], g=lambda r: -r["g"])[o]; need = dict(up="c", dn="c", ath="dh", atl="dl", g="g")[o]
        return sorted((r for r in R if r.get(need) is not None), key=K)[:n]
