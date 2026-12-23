"""What two verified champions look for, on NSE shares. Martin Luk: strong shares (EMA 9 > 21 > 50) that dip to a rising average or an anchored VWAP and come back the same day.
Tito Adhikary: right share, right sector, right market, then a call or a call spread. This part never places a real order; its own trades are paper money in the test book.
Measured on all NSE shares, 2013-2026, after costs (champion_test.json): the pullback won 24% of the time like Luk's own record, and earned nothing in the last two years. So: paper only, half risk."""
import datetime as dt, json, math, os, time
import numpy as np
import market as mk, scanner as sc
from scanner import ewm, span
HERE = os.path.dirname(os.path.abspath(__file__)); SEC = json.load(open(os.path.join(HERE, "sector.json"))); TEST = json.load(open(os.path.join(HERE, "champion_test.json")))
ADR, RUN, TOV = .03, .20, 1e8   # daily range, rise in 1 or 3 months, daily turnover in rupees
r2 = lambda x: None if x is None or not math.isfinite(x) else round(float(x), 2)
def avwap(h, l, c, v, a):
    """Average price paid since bar a."""
    w = v[a:].sum(); return float((((h + l + c) / 3 * v)[a:]).sum() / w) if w > 0 else None
def read(sym, X):
    """One share after the close. None when it is too young, too thin or has an unadjusted split."""
    if len(X) < 260: return None
    d, o, h, l, c, v = X.T; q = c[-1]; tov = float((c * v)[-20:].mean()); j = c[-80:] / c[-81:-1]
    if q < 5 or tov < TOV or (j < .7).any() or (j > 1.42).any(): return None
    s = sym.split(".")[0]; e9, e21, e50, e200 = (float(span(c, n)[-1]) for n in (9, 21, 50, 200)); adr = float((h / l - 1)[-20:].mean()); m1, m3 = q / c[-22] - 1, q / c[-64] - 1; pc = np.r_[c[0], c[:-1]]; A = float(ewm(np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))), 1 / 14)[-1])
    k = "lead" if e9 > e21 > e50 else "lag" if e9 < e21 < e50 else "mid"; n = len(c); hi, lo = n - 250 + int(np.argmax(h[-250:])), n - 60 + int(np.argmin(l[-60:])); rng = lambda a, b: h[a:b].max() - l[a:b].min(); R = rng(n - 60, n - 30), rng(n - 30, n - 10), rng(n - 10, n); L = float(h[-20:].max()); pos = (q - l[-1]) / max(h[-1] - l[-1], 1e-9); l20 = float(l[-21:-1].min())
    vcp = bool(q > e50 > e200 and R[0] > 1.5 * R[1] and R[1] > 1.4 * R[2] and v[-10:].mean() < v[-50:].mean() and L - q <= .75 * A and q >= .8 * h[-250:].max()); st = max(float(l[-10:].min()) - .1 * A, L * 1.0005 - 2.5 * A)
    return dict(s=sym, t=s, px=r2(q), chg=r2(100 * (q / c[-2] - 1)), k=k, sec=SEC.get(s), adr=round(100 * adr, 1), m1=round(100 * m1, 1), m3=round(100 * m3, 1), e9=r2(e9), e21=r2(e21), e50=r2(e50), vh=r2(avwap(h, l, c, v, hi)), vl=r2(avwap(h, l, c, v, lo)), atr=r2(A), tov=round(tov / 1e7), fno=s in sc.UNI,
        ready=bool(k == "lead" and adr >= ADR and max(m1, m3) >= RUN), vcp=vcp, lv=r2(L) if vcp else None, st=r2(st) if vcp else None, ur=bool(q > e200 and l[-1] < l20 < q and pos >= .6), weak=bool(s in sc.UNI and k == "lag" and adr >= .025 and m3 < -.1 and h[-1] >= e21 > q and pos <= .4), hot=bool(q / c[-2] - 1 >= .04), day=dt.date.fromordinal(int(d[-1])).isoformat())
def pullback(r, o, h, l, px):
    """Luk's rule on one day: dipped to yesterday's EMA 9, came back above it, sits in the upper part of the day, and the day's low is closer than half the usual range."""
    adr, p = r["adr"] / 100, r["e9"]; w = (px - l * .999) / px; ok = dict(dip=p * (1 - adr) <= l <= p, back=px > p, top=(px - l) / max(h - l, 1e-9) >= .6, stop=.008 <= w <= .55 * adr); return dict(ok, all=all(ok.values()), stop_px=round(l * .999, 2), w=round(100 * w, 2))

class Champions:
    def __init__(self, hub): self.H, self.E, self.R, self.new, self.day, self.at, self.L, self.live_at = hub, hub.E, {}, {}, None, None, {}, None; self.load()
    def load(self):
        x = self.E.s.get("champ")
        if x: self.R, self.day, self.at, self.sum = {r["s"]: r for r in x["r"]}, x["d"], x["at"], x["sum"]
    # ---------- evening: fed by the reader of all shares ----------
    def add(self, sym, X):
        if sym.endswith(".NS"):
            r = read(sym, X)
            if r: self.new[sym] = r
    def finish(self, day):
        A, self.new = [r for r in self.new.values() if r["day"] == day], {}
        if len(A) < 50: return
        top = sorted(A, key=lambda r: -r["m3"])[:100]; lead = sum(r["k"] == "lead" for r in A) / len(A); G = {}
        for r in A:
            if r["sec"]: G.setdefault(r["sec"], []).append(r)
        sec = sorted((dict(n=k, lead=round(100 * sum(r["k"] == "lead" for r in z) / len(z)), of=len(z), hot=sum(r["hot"] for r in z)) for k, z in G.items() if len(z) >= 5), key=lambda x: (-x["lead"], -x["hot"])); S = dict(n=len(A), lead=round(100 * lead), lag=round(100 * sum(r["k"] == "lag" for r in A) / len(A)), top=sum(r["px"] > r["e21"] for r in top), sec=sec)
        strong = {x["n"] for x in sec if x["lead"] >= S["lead"] + 5}
        for r in A:
            r["secok"] = r["sec"] in strong; z = self.H.vcp.L.get(r["s"]) if self.H.vcp.day == day else None   # one strict VCP definition for the whole app
            r["vcp"], r["lv"], r["st"] = bool(z), z and z["lv"], z and r2(max(z["low"] - .1 * z["atr"], z["lv"] - 2 * z["atr"]))
        K = [r for r in A if r["ready"] or r["vcp"] or r["ur"] or r["weak"] or r["hot"] and r["k"] == "lead"]; self.R, self.day, self.at, self.sum, self.L = {r["s"]: r for r in K}, day, time.time(), S, {}; self.E.s.set("champ", dict(r=K, d=day, at=self.at, sum=S)); self.E.s.log(f"Champion सूची: {sum(r['ready'] for r in K)} मज़बूत शेयर, {sum(r['vcp'] for r in K)} VCP")
    def market(self):
        """NIFTY above its 9 and 21 day averages. The pullback earned +0.16 with it and +0.06 without it."""
        b = self.E.sc.B.get("^NSEI")
        if not b: return None
        c = b["c"]; q = (self.E.sc.live.get("^NSEI") or {}).get("px") or c[-1]; return bool(q > span(c, 9)[-1] and q > span(c, 21)[-1])
    # ---------- market hours ----------
    def live(self, n=None):
        import world as wd
        n = n or mk.now(); self.book(n)
        if not mk.is_open(n) or self.day != mk.last_done(n).isoformat(): return
        C = sorted((r for r in self.R.values() if r["ready"]), key=lambda r: -max(r["m1"], r["m3"]))[:60]; Q = wd.spark([r["s"] for r in C]) if C else {}; near = [r for r in C if Q.get(r["s"]) and Q[r["s"]]["lo"] <= r["e9"] * 1.004 and Q[r["s"]]["px"] >= r["e9"] * (1 - r["adr"] / 100)][:12]; out = {}
        for r in near:
            try: j = mk._chart(r["s"], "1d", "5m")
            except Exception: continue
            q = j["indicators"]["quote"][0]; B = [(t, *(q[k][i] for k in ("open", "high", "low", "close")), q["volume"][i] or 0) for i, t in enumerate(j.get("timestamp") or []) if None not in [q[k][i] for k in ("open", "high", "low", "close")]]
            if not B or dt.datetime.fromtimestamp(B[-1][0], mk.IST).date() != n.date() or n.timestamp() - B[-1][0] > 1500: continue
            h, l, px = max(b[2] for b in B), min(b[3] for b in B), B[-1][4]; V = sum(b[5] for b in B); vw = sum((b[2] + b[3] + b[4]) / 3 * b[5] for b in B) / V if V else None; orh = max(b[2] for b in B[:3]); p = pullback(r, B[0][1], h, l, px)
            out[r["s"]] = dict(p, px=r2(px), hi=r2(h), lo=r2(l), vwap=r2(vw), over=bool(vw and px > vw), orh=r2(orh), orb=bool(len(B) > 3 and px > orh), at=B[-1][0])
        self.L, self.live_at = out, time.time()
        if dt.time(15, 0) <= n.time() and mk.entry_ok(n): self.enter(n)
    def enter(self, n):
        """Last minutes of the session, as tested: the day's low is then known. Paper money only."""
        S = self.E.s; B = S.get("lab") or dict(open=[], done=[]); day = n.date().isoformat(); mine = [p for p in B["open"] if p["kind"] == "Champion"]; D = [p for p in B["done"] if p["kind"] == "Champion"]; cap = self.E.capital(); held = {p["s"] for p in B["open"]}
        if not self.market() or S.get("kill") or sum(p["pnl"] for p in B["done"] if p["xd"] == day) <= -.015 * cap: return
        cold = len(D) >= 5 and all(p["r"] <= 0 for p in D[-5:]); left = min(4 - len(mine), 2 - sum(p["d"] == day for p in mine + D))
        for s, x in sorted(self.L.items(), key=lambda z: (not self.R[z[0]].get("secok"), -max(self.R[z[0]]["m1"], self.R[z[0]]["m3"]))):
            r = self.R[s]
            if left <= 0: break
            if not x["all"] or s in held or self.H.vcp.strict() and not self.H.vcp.has(s) or self.H.world.bad(r["t"]): continue
            e, st = x["px"], x["stop_px"]; R = e - st; risk = min(cap * (.0015 if cold else .0025), .2 * cap * R / e); left -= 1; held.add(s)
            B["open"].append(dict(s=s, n=r["t"], kind="Champion", d=day, e=e, stop=st, s0=st, R=R, t2=round(e + 2 * R, 2), risk=round(risk), c=.004, px=e, td=day, why="9 EMA तक लौटकर वापस ऊपर (Luk)")); S.log(f"परीक्षण खाता (नकली पैसा): {r['t']} खरीदा {e:,.2f}, stop {st:,.2f}, Champion pullback")
        S.set("lab", B)
    def book(self, n):
        """After each close: raise the stop under the newest demand swing, and leave after the first close below the 9-day average."""
        S = self.E.s; B = S.get("lab") or dict(open=[], done=[]); k = mk.last_done(n).isoformat(); hit = False
        for p in list(B["open"]):
            if p["kind"] != "Champion" or p.get("cd") == k or k <= p["d"]: continue
            try: X = [b for b in bars(p["s"]) if b[0] <= k]
            except Exception: continue
            if X[-1][0] != k: continue
            h, l, c = (np.array([b[i] for b in X], float) for i in (2, 3, 4)); pc = np.r_[c[0], c[:-1]]; A = ewm(np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))), 1 / 14); i = next(j for j, b in enumerate(X) if b[0] >= p["d"]); p["cd"], hit = k, True; p["out"] = bool(c[-1] < span(c, 9)[-1])
            for t in range(i + 3, len(X)):
                if l[t-2] <= min(l[t-3], l[t-4], l[t], l[t-1]) and c[t] - (l[t-2] - .25 * A[t]) >= A[t]: p["stop"] = max(p["stop"], round(float(l[t-2] - .25 * A[t]), 2))
        if hit: S.set("lab", B)
    # ---------- Tito's option choice ----------
    def option(self, s):
        """Call or call spread for a strong share, its size within the 0.5% rule, and his steps for taking profit. Information only."""
        s = s.upper().split(".")[0]; r = self.R.get(s + ".NS"); D = self.H.desk; c = D.chain(s, None); X = [e for e in c["X"] if (dt.date.fromisoformat(e) - mk.now().date()).days >= 10]
        if X and X[0] != c["e"]: c = D.chain(s, X[0])
        C = D.raw(s, c["e"])["C"]; K = sorted(k for k in C if C[k].get("ce", {}).get("p", 0) > 0 and C[k]["ce"].get("oi", 0) > 0 and k >= c["atm"]); S = c["S"]; sd = (c["hi"] - S) if c["hi"] else .06 * S
        if len(K) < 3: raise ValueError("इस शेयर के CALL में काफ़ी सौदे नहीं हैं")
        at = lambda z: min(K, key=lambda k: abs(k - z)); a = at(S + .25 * sd); b = at(S + 1.2 * sd); dear = bool(c["iv"] and c["hv"] and c["iv"] > 1.2 * c["hv"] or (c["rank"] or 0) > 70); spread = dear and b > a; pay = C[a]["ce"]["p"] - (C[b]["ce"]["p"] if spread else 0); lot = c["lot"]; fee = 60 * (2 if spread else 1); one = pay * lot + fee; q = int(.005 * self.E.capital() // one) if one > 0 else 0
        ev = self.H.world.event(s); up = [dict(n="शेयर मज़बूत (EMA 9 > 21 > 50 या VCP)", ok=bool(r and (r["k"] == "lead" or r["vcp"]))), dict(n="Sector मज़बूत" + (f" ({r['sec']})" if r and r.get("sec") else ""), ok=bool(r and r.get("secok"))), dict(n="बाज़ार मज़बूत (NIFTY 9 और 21 दिन के औसत से ऊपर)", ok=bool(self.market())), dict(n="Result या USFDA का ख़तरा नहीं", ok=not ev)]
        return dict(s=s, e=c["e"], S=S, iv=c["iv"], hv=c["hv"], rank=c["rank"], dear=dear, kind="Bull Call Spread" if spread else "CALL खरीद", legs=[f"खरीद {a:g} CE ₹{C[a]['ce']['p']:g}"] + ([f"बेच {b:g} CE ₹{C[b]['ce']['p']:g}"] if spread else []), pay=r2(pay), lot=lot, one=round(one), lots=q, loss=round(q * one), rr=round(((b - a) - pay) / pay, 1) if spread and pay > 0 else None, be=r2(a + pay), t50=r2(1.5 * pay), t100=r2(2 * pay), checks=up, ok=all(x["ok"] for x in up) and q > 0, src=c["src"], ev=ev)
    def view(self):
        P = sorted(self.R.values(), key=lambda r: (not r.get("secok"), -max(r["m1"], r["m3"]))); B = self.E.s.get("lab") or dict(open=[], done=[]); D = [p for p in B["done"] if p["kind"] == "Champion"]
        return dict(day=self.day, at=self.at, live_at=self.live_at, sum=getattr(self, "sum", None), market=self.market(), live=self.L, test=TEST, lists=dict(ready=[r for r in P if r["ready"]][:60], vcp=[r for r in P if r["vcp"]][:40], ur=[r for r in P if r["ur"]][:30], hot=sorted((r for r in P if r["hot"] and r["k"] == "lead"), key=lambda r: -r["chg"])[:30], weak=[r for r in P if r["weak"]][:30]),
            book=dict(open=[dict(p, pnl=round((p["px"] - p["e"]) / p["R"] * p["risk"])) for p in B["open"] if p["kind"] == "Champion"], n=len(D), win=round(100 * sum(p["r"] > 0 for p in D) / len(D)) if D else None, avg=round(sum(p["r"] for p in D) / len(D), 2) if D else None, pnl=sum(p["pnl"] for p in D)))
def bars(sym):
    j = mk._chart(sym, "1y", "1d"); q = j["indicators"]["quote"][0]; return [(dt.datetime.fromtimestamp(t, mk.IST).date().isoformat(), *(q[k][i] for k in ("open", "high", "low", "close"))) for i, t in enumerate(j["timestamp"]) if None not in [q[k][i] for k in ("open", "high", "low", "close")]]
