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
    return dict(hi=R[i][1], hid=R[i][0], lo=R[n][2], lod=R[n][0], b=b[3], bd=b[0], m=len(R), last=R[-1][3])
class Lists:
    def __init__(self, E): self.E = E; self.busy = False
    def kick(self):
        L = self.E.s.get("lists") or {}
        if self.busy or time.time() - L.get("at", 0) < 72000: return
        self.busy = True; threading.Thread(target=self.pull, daemon=True).start()
    def pull(self):
        try:
            def one(s):
                for k in range(3):
                    try: return s, long(s)
                    except Exception: time.sleep(1.5 * (k + 1))
                return s, None
            with cf.ThreadPoolExecutor(5) as ex: got = {s: v for s, v in ex.map(one, ALL) if v}
            old = (self.E.s.get("lists") or {}).get("x") or {}
            if len(got) < .8 * len(ALL): self.E.err["शेयर सूची"] = f"{len(got)} / {len(ALL)} शेयरों का पुराना भाव आया"; self.E.s.set("lists", dict(at=time.time() - 72000 + 1800, x={**old, **got}))
            else: self.E.err.pop("शेयर सूची", None); self.E.s.set("lists", dict(at=time.time(), x={**old, **got}))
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
    def view(self):
        R, live = self.rows(); d = self.E.H.days; return dict(rows=R, live=live > 100, day=d[-1].isoformat() if d else None, date=J["date"], odds=ODDS, at=(self.E.s.get("lists") or {}).get("at"), busy=self.busy)
    def pick(self, u="", g="", o="up", n=10):
        """The same choice as the buttons on the screen. u: L, M, S, U or all. g: mb (has grown three times), race. o: up, dn, ath, atl."""
        R = [r for r in self.rows()[0] if (not u or r["k"] == u or u == "U" and r["u"]) and (not g or r.get(g))]; K = dict(up=lambda r: -r["c"], dn=lambda r: r["c"], ath=lambda r: -r["dh"], atl=lambda r: r["dl"], g=lambda r: -r["g"])[o]; need = dict(up="c", dn="c", ath="dh", atl="dl", g="g")[o]
        return sorted((r for r in R if r.get(need) is not None), key=K)[:n]
