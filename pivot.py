"""VCP by the pivot: the wider of the app's two VCP tests (vcp.py is the strict one, bought near the close). Finds the pattern, says why a share fails, names the pivot and the stop.
One pure reader, used both by the NSE test (2010-2026) and by the live app, so the app trades exactly what was tested.

Steps (Minervini): 1. trend template, 2. a base of pullbacks, each smaller than the one before, 3. volume dries up on the right,
4. the pivot (top of the last, smallest pullback), 5. buy only when the price crosses the pivot."""
import numpy as np

def contractions(h, l, a, p0, n):
    """[(top bar, top, low bar, low, depth %)] from the base high p0 to bar n-1. Every next top is the highest high after the last low.
    Swings smaller than half an ATR are noise and end the list."""
    out = []; p = p0
    while len(out) < 7:
        if n - p < 3: break
        q = p + 1 + int(np.argmin(l[p+1:n])); t, b = float(h[p]), float(l[q])
        if t - b < .5 * a: break
        out.append((p, t, q, b, 100 * (t - b) / t))
        if n - q < 3: break
        p = q + 1 + int(np.argmax(h[q+1:n]))
    return out

def trend(c, h, l, s50, s150, s200, s200_old, rs):
    """The eight points of the trend template: [(what, passed)]. rs: percentile of the past year's strength among all shares."""
    q = c[-1]; hi, lo = float(h[-252:].max()), float(l[-252:].min())
    return [("भाव 150 और 200 दिन के औसत के ऊपर", q > s150 and q > s200), ("150 दिन का औसत 200 के ऊपर", s150 > s200), ("200 दिन का औसत एक महीने से चढ़ रहा", s200 > s200_old),
            ("50 दिन का औसत 150 और 200 के ऊपर", s50 > s150 and s50 > s200), ("भाव 50 दिन के औसत के ऊपर", q > s50), ("साल के सबसे नीचे से 30% ऊपर", q >= 1.3 * lo), ("साल की ऊँचाई के 25% के अंदर", q >= .75 * hi), ("100 में से 70 शेयरों से मज़बूत", rs is not None and rs >= .70)]

def read(h, l, c, v, a, look=120):
    """The base at the last bar. h, l, c, v: daily arrays, oldest first; a: ATR. None when there is no base at all."""
    n = len(c)
    if n < 60: return None
    s = max(0, n - look); p0 = s + int(np.argmax(h[s:])); L = contractions(h, l, a, p0, n)
    if not L: return None
    v50 = max(float(v[-50:].mean()), 1.); d = [x[4] for x in L]; last = L[-1]; up = v[p0:][np.diff(c[p0-1:]) > 0].sum() if p0 else 0; dn = v[p0:][np.diff(c[p0-1:]) < 0].sum() if p0 else 0
    return dict(days=n - 1 - p0, depth=d, n=len(L), first=d[0], last=d[-1], pivot=last[1], low=last[3], top=L[0][1], dry=float(v[-5:].mean()) / v50, dry1=float(v[-10:].min()) / v50, tight=100 * float(c[-5:].max() - c[-5:].min()) / float(c[-1]), ud=float(up / max(dn, 1)), bars=[(x[0] - n, x[2] - n) for x in L])

# ---------- the live part ----------
import datetime as dt, json, os, time
import market as mk
from scanner import ewm
TEST = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pivot_test.json")))
KIND = "VCP Pivot"
GATE, TOV, NEAR, MAXRISK, HOLD = .50, 5e7, 1.5, .12, 57   # strong share of the market, daily turnover, ATRs under the pivot, widest stop, calendar days (40 sessions)
WHY = "बाज़ार कमज़ोर है: सिर्फ़ {:.0f}% शेयर 50 दिन के औसत के ऊपर हैं, 50% से ज़्यादा चाहिए"
f2 = lambda x: round(float(x), 2)
def judge(X):
    """One share after the close: X = daily (day, open, high, low, close, volume). Everything except strength against the other shares, which needs all of them."""
    if len(X) < 253: return None
    d, o, h, l, c, v = X.T; q = float(c[-1]); m = lambda n, k=0: float(c[len(c)-n-k:len(c)-k].mean()); r = dict(up=q > m(50), day=dt.date.fromordinal(int(d[-1])).isoformat(), st=.4 * q / c[-64] + .2 * q / c[-127] + .2 * q / c[-190] + .2 * q / c[-253], ok=False)
    j = c[-252:] / c[-253:-1]; tov = float(np.median((c * v)[-60:]))
    if tov < TOV or q < 20 or (j < .6).any() or (j > 1.7).any(): return r   # too thin, or an unadjusted split
    p = np.r_[c[0], c[:-1]]; A = float(ewm(np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))), 1 / 14)[-1]); b = read(h[-160:], l[-160:], c[-160:], v[-160:], A)
    r.update(ok=True, px=f2(q), atr=f2(A), tov=round(tov / 1e7), m=(m(50), m(150), m(200), m(200, 21)), hi=float(h[-252:].max()), lo=float(l[-252:].min()), b=b); return r
def verdict(r, rs):
    """Every condition with a tick or a cross, in words the owner can check on a chart."""
    q, (s50, s150, s200, old), b = r["px"], r["m"], r["b"]; T = trend(np.array([q]), np.array([r["hi"]]), np.array([r["lo"]]), s50, s150, s200, old, rs); A = r["atr"]
    if b: stop = b["low"] - .25 * A; w = (b["pivot"] - stop) / b["pivot"]
    P = [] if not b else [("आधार कम से कम 10 दिन का", b["days"] >= 10), ("2 या ज़्यादा सिकुड़न, हर अगली छोटी", b["n"] >= 2 and all(y < x for x, y in zip(b["depth"], b["depth"][1:]))), ("भाव pivot के ठीक नीचे", 0 < b["pivot"] - q <= NEAR * A), ("Stop 12% के अंदर", .01 < w <= MAXRISK)]
    return T, P

class Pivot:
    """Fed by the reader of all shares each evening. In market hours it buys the pivot break with paper money in the test book, only in a strong market."""
    def __init__(self, hub):
        self.H, self.E, self.new, self.R, self.near, self.sum, self.day, self.live_, self.live_at = hub, hub.E, {}, {}, [], None, None, {}, None
        x = self.E.s.get("pivot")
        if x: self.R, self.near, self.sum, self.day = {r["s"]: r for r in x["r"]}, x["near"], x["sum"], x["d"]
    def add(self, sym, X):
        if sym.endswith(".NS"):
            r = judge(X)
            if r: self.new[sym] = r
    def finish(self, day):
        A, self.new = {s: r for s, r in self.new.items() if r["day"] == day}, {}
        if len(A) < 500: return   # too few shares to measure the market
        o = sorted(A, key=lambda s: A[s]["st"]); rank = {s: (i + 1) / len(o) for i, s in enumerate(o)}; R, near, tt = {}, [], 0
        for s, r in A.items():
            if not r["ok"]: continue
            T, P = verdict(r, rank[s]); up = all(k for _, k in T); tt += up; b = r["b"]
            if not up or not b or b["n"] < 2: continue
            x = dict(s=s, t=s[:-3], px=r["px"], rs=round(100 * rank[s]), atr=r["atr"], tov=r["tov"], days=b["days"], depth=[round(z, 1) for z in b["depth"]], pivot=f2(b["pivot"]), stop=f2(b["low"] - .25 * r["atr"]), dry=round(100 * b["dry"]), gap=round(100 * (b["pivot"] / r["px"] - 1), 1), chk=[[n, bool(k)] for n, k in T + P], bars=[list(z) for z in b["bars"]])
            x["risk"] = round(100 * (x["pivot"] - x["stop"]) / x["pivot"], 1)
            if all(k for _, k in P): R[s] = x
            elif sum(not k for _, k in P) == 1 and P[0][1] and x["gap"] <= 10: near.append(x)
        key = lambda x: (-x["rs"]); self.R = dict(sorted(R.items(), key=lambda z: key(z[1]))); self.near = sorted(near, key=key)[:40]; self.day = day; self.live_ = {}
        self.sum = dict(n=len(A), breadth=round(sum(r["up"] for r in A.values()) / len(A), 4), tt=tt, vcp=len(R)); self.E.s.set("pivot", dict(r=list(self.R.values()), near=self.near, sum=self.sum, d=day))
        self.E.s.log(f"VCP Pivot: {len(R)} शेयर तैयार, {100 * self.sum['breadth']:.0f}% शेयर 50 दिन के औसत के ऊपर" + ("" if self.sum["breadth"] > GATE else "; बाज़ार कमज़ोर, शेयरों की नई खरीद बंद"))
    def why(self, n=None):
        """None when shares may be bought; otherwise the reason. Tested: breakouts of every kind lost in weak markets since 2025. Not measured lately means no."""
        if not self.sum or not self.day or (mk.last_done(n) - dt.date.fromisoformat(self.day)).days > 4: return "बाज़ार की ताकत अभी नापी नहीं गई; शाम को सभी शेयर पढ़ने के बाद खरीद खुलेगी"
        return None if self.sum["breadth"] > GATE else WHY.format(100 * self.sum["breadth"])
    # ---------- market hours ----------
    def live(self, n=None):
        import world as wd
        n = n or mk.now(); self.book(n)
        if not mk.is_open(n) or self.day != mk.last_done(n).isoformat() or not self.R: return
        Q = wd.spark(list(self.R)); out = {}
        for s, r in self.R.items():
            q = Q.get(s)
            if not q or n.timestamp() - q["at"] > 1500 or dt.datetime.fromtimestamp(q["at"], mk.IST).date() != n.date(): continue
            far = (q["px"] - r["pivot"]) / r["atr"]; out[s] = dict(px=f2(q["px"]), at=q["at"], state="दूर निकल गया" if far > .5 else "Pivot टूटा" if far > 0 else "टूटकर वापस अंदर" if q["hi"] > r["pivot"] else "इंतज़ार", go=0 < far <= .5)
        self.live_, self.live_at = out, time.time()
        if mk.entry_ok(n): self.enter(n)
    def enter(self, n):
        """Paper money only. Risk 0.5% of capital, stop under the last contraction."""
        S = self.E.s; B = S.get("lab") or dict(open=[], done=[]); day = n.date().isoformat(); cap = self.E.capital(); M = [p for p in B["open"] if p["kind"] == KIND]; D = [p for p in B["done"] if p["kind"] == KIND]; held = {p["s"] for p in B["open"]}
        if self.why(n) or S.get("kill") or sum(p["pnl"] for p in B["done"] if p["xd"] == day) <= -.015 * cap: return
        left = min(6 - len(M), 3 - sum(p["d"] == day for p in M + D)); new = False
        for s, x in self.live_.items():
            r = self.R[s]
            if left <= 0: break
            if not x["go"] or s in held or self.H.world.bad(r["t"]) or any(p["s"] == s and (n.date() - dt.date.fromisoformat(p["xd"])).days < 14 for p in D): continue
            e = x["px"] * 1.0005; R = e - r["stop"]; risk = min(.005 * cap, .2 * cap * R / e); left -= 1; new = True
            B["open"].append(dict(s=s, n=r["t"], kind=KIND, d=day, e=f2(e), stop=r["stop"], s0=r["stop"], R=R, t2=f2(e + 2 * R), risk=round(risk), c=.003, px=x["px"], td=day, why=f"VCP pivot ₹{r['pivot']:,.2f} टूटा"))
            S.log(f"परीक्षण खाता (नकली पैसा): {r['t']} खरीदा {e:,.2f}, stop {r['stop']:,.2f}, VCP", "trade")
        if new: S.set("lab", B)
    def book(self, n):
        """After each close: the stop climbs under the newest swing low of three days each side, exactly as tested. It never falls."""
        S = self.E.s; B = S.get("lab") or dict(open=[], done=[]); k = mk.last_done(n).isoformat(); hit = False
        for p in B["open"]:
            if p["kind"] != KIND or p.get("cd") == k or k < p["d"]: continue
            try: X = [b for b in daily(p["s"]) if b[0] <= k]
            except Exception: continue
            if not X or X[-1][0] != k: continue
            h, l, c = (np.array([b[i] for b in X], float) for i in (1, 2, 3)); q = np.r_[c[0], c[:-1]]; A = ewm(np.maximum(h - l, np.maximum(abs(h - q), abs(l - q))), 1 / 14); i = next(j for j, b in enumerate(X) if b[0] >= p["d"]); p["cd"], hit = k, True
            for t in range(max(i, 6), len(X)):
                j = t - 3; z = float(l[j] - .25 * A[t])
                if l[j] <= min(l[j-3:j].min(), l[j+1:j+4].min()) and p["stop"] < z < c[t]: p["stop"] = f2(z)
        if hit: S.set("lab", B)
    def view(self):
        B = self.E.s.get("lab") or dict(open=[], done=[]); D = [p for p in B["done"] if p["kind"] == KIND]
        return dict(day=self.day, sum=self.sum, why=self.why(), gate=GATE, live=self.live_, live_at=self.live_at, test=TEST, ready=list(self.R.values())[:60], near=self.near[:25],
            book=dict(open=[dict(p, pnl=round((p["px"] - p["e"]) / p["R"] * p["risk"])) for p in B["open"] if p["kind"] == KIND], done=D[::-1][:10], n=len(D), win=round(100 * sum(p["r"] > 0 for p in D) / len(D)) if D else None, avg=round(sum(p["r"] for p in D) / len(D), 2) if D else None, pnl=sum(p["pnl"] for p in D)))
def daily(sym):
    j = mk._chart(sym, "1y", "1d"); q = j["indicators"]["quote"][0]; return [(dt.datetime.fromtimestamp(t, mk.IST).date().isoformat(), *(q[k][i] for k in ("high", "low", "close"))) for i, t in enumerate(j["timestamp"]) if None not in [q[k][i] for k in ("high", "low", "close")]]
