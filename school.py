"""The day school: agents learn moves inside the day from real 5-minute prices, first from Dhan's own five years, then from every live session.
Six setups, both directions: opening range, compression, retest, false break, momentum, day's average price. Every case is judged with entry on the next candle, a stop behind the structure, a target of twice the risk, all out by 15:10, costs and slippage taken off.
A setup is judged only on days that came after the days it learned from. It may open paper trades only after it has earned there. Nothing in this file can reach a broker."""
import datetime as dt, json, math, os, threading, time, traceback
import numpy as np
import council as CO, data as D, panel as PN
N = 75; FIRST, LASTIN, OUT = 6, 63, 71          # candles of the day: first decision 9:45, last 14:30, all out at the close of the 15:10 candle
SLIP = .0003; COST = .00053          # each side; and taxes, fees and brokerage of one round trip inside the day
SET = ("OR", "COMP", "RETEST", "FAKE", "MOM", "VWAP"); HI = dict(OR="सुबह के दायरे का टूटना", COMP="कंप्रेशन से निकलना", RETEST="टूटने के बाद रीटेस्ट", FAKE="नकली ब्रेकआउट, उल्टी चाल", MOM="तेज़ momentum", VWAP="दिन के औसत भाव से वापसी")
F = ("bar", "risk", "cost", "gap", "move", "nifty", "slope", "rs", "vol", "vwap", "comp", "d5", "used", "prev", "body")
def grid(t, o, h, l, c, v):
    """(days as ordinals, 6 arrays [day, candle]) from bars in epoch seconds; only days with at least 70 candles. A missing candle repeats the last close with no volume."""
    x = np.asarray(t, float) + 19800; d = (x // 86400).astype(int); b = ((x % 86400) // 60 - 555) // 5; ok = (b >= 0) & (b < N); d, b = d[ok], b[ok].astype(int); U, n = np.unique(d, return_counts=True); U = U[n >= 70]; G = np.full((5, len(U), N), np.nan); i = np.searchsorted(U, d); q = (i < len(U)); q[q] = U[i[q]] == d[q]
    for k, a in enumerate((o, h, l, c, v)): G[k][i[q], b[q]] = np.asarray(a, float)[ok][q]
    O, H, L, C, V = G; V = np.nan_to_num(V)
    for j in range(N):
        m = np.isnan(C[:, j]); p = C[:, j - 1] if j else np.where(np.isnan(O[:, 1]), np.nanmean(C, 1) if len(C) else 0, O[:, 1])
        for a in (O, H, L, C): a[m, j] = p[m]
    return U + 719163, O, H, L, C, V
def sig(o, h, l, c, v, ph, pl, a5, i0=FIRST, i1=LASTIN):
    """{(setup, side): (candle, level behind which the stop goes)}: the first of each kind today. Only closed candles are read."""
    S = {}; n = len(c); cv = np.cumsum(v); vw = np.cumsum((h + l + c) / 3 * np.maximum(v, 1)) / np.cumsum(np.maximum(v, 1)); mx, mn = np.maximum.accumulate(h), np.minimum.accumulate(l); orh, orl = h[:6].max(), l[:6].min()
    def put(k, s, i, lv): S.setdefault((k, s), (i, lv))
    brk = {1: None, -1: None}
    for i in range(i0, min(n, i1 + 1)):
        rg = max(h[i] - l[i], 1e-9); pos = (c[i] - l[i]) / rg; va = v[max(0, i - 12):i].mean() if i else 0; hot = v[i] > 1.3 * va
        for s in (1, -1):
            up = s > 0; good = pos > .6 if up else pos < .4
            if good and hot and (c[i] > orh >= c[i - 1] if up else c[i] < orl <= c[i - 1]): put("OR", s, i, (l if up else h)[max(0, i - 5):i + 1].min() if up else h[max(0, i - 5):i + 1].max())
            if i >= 13 and (("COMP", s) not in S):
                for w in (12, 24, 36):
                    if i < w: break
                    a, b = h[i - w:i].max(), l[i - w:i].min()
                    if a - b < .9 * a5[i - 1] * w ** .5 and hot and good and (c[i] > a if up else c[i] < b): put("COMP", s, i, b if up else a); break
            lv = ph if up else pl
            if brk[s] is None and (c[i] > lv if up else c[i] < lv) and i > 1: brk[s] = i
            elif brk[s] is not None and i - brk[s] >= 3 and good and (abs(l[i] - lv) < .5 * a5[i] and c[i] > lv and c[i] > o[i] if up else abs(h[i] - lv) < .5 * a5[i] and c[i] < lv and c[i] < o[i]): put("RETEST", s, i, l[i - 2:i + 1].min() if up else h[i - 2:i + 1].max())
            x = pl if up else ph; y = orl if up else orh
            for z in (x, y):
                if up and mn[i] < z - .3 * a5[i] and l[i - 4:i].min() < z and c[i] > z and c[i - 1] <= z and good: put("FAKE", 1, i, mn[i])
                if not up and mx[i] > z + .3 * a5[i] and h[i - 4:i].max() > z and c[i] < z and c[i - 1] >= z and good: put("FAKE", -1, i, mx[i])
            m = (c[i] / o[0] - 1) * s
            if i >= 9 and m > .012 and hot and good and (c[i] > mx[i - 1] and c[i] > vw[i] if up else c[i] < mn[i - 1] and c[i] < vw[i]): put("MOM", s, i, l[i - 5:i + 1].min() if up else h[i - 5:i + 1].max())
            if i >= 12 and good and (c[i] - o[0]) * s > 0 and (c[i - 3] - vw[i - 3]) * s > 0 and (l[i] <= vw[i] < c[i] and c[i] > o[i] if up else h[i] >= vw[i] > c[i] and c[i] < o[i]): put("VWAP", s, i, l[i - 2:i + 1].min() if up else h[i - 2:i + 1].max())
    return S
def plan(e, lv, s, a):
    """(stop, risk as a part of the price) with a little room behind the level; None when too near for the costs or too far."""
    st = lv - s * .25 * a; r = (e - st) * s / e
    if r > .02: return None
    if r < .004: r = .004; st = e * (1 - s * r)
    return st, r
def walk(o, h, l, c, j, s, st, r):
    """One case from candle j's open to its end: (net result in risks with the 1:2 target, the same with a stop that follows twelve candles, exit candle)."""
    e = o[j] * (1 + s * SLIP); R = e * r; k = (COST + SLIP) / r; tg = e + 2 * s * R; A = B = None; tr = st; q = j
    for i in range(j, OUT + 1):
        lo, hi = (l[i], h[i]) if s > 0 else (h[i], l[i])
        if A is None:
            if (lo - st) * s <= 0: A = min(0., (o[i] - st) * s / R) - 1; q = i
            elif (hi - tg) * s >= 0: A = 2.; q = i
        if B is None:
            if (lo - tr) * s <= 0: B = ((o[i] if (o[i] - tr) * s < 0 else tr) - e) * s / R
            else:
                z = (l[max(0, i - 11):i + 1].min() if s > 0 else h[max(0, i - 11):i + 1].max())
                if (c[i] - e) * s > R: tr = max(tr * s, z * s, e * s) * s
        if A is not None and B is not None: break
    x = (c[OUT] - e) * s / R
    if A is None: A = x; q = OUT
    return A - k, (x if B is None else B) - k, q
def ctx(O, H, L, C, V, d):
    """What is known before day d opens; None when the past is too short."""
    if d < 15 or np.any(np.abs(O[d - 14:d, 0] / C[d - 15:d - 1, -1] - 1) > .2): return None          # a split or bonus inside the window would spoil every measure
    ph, pl, pc = H[d - 1].max(), L[d - 1].min(), C[d - 1, -1]; hh, ll = H[d - 14:d].max(1), L[d - 14:d].min(1); cl = C[d - 15:d - 1, -1]; atr = float(np.mean(np.maximum(hh, cl) - np.minimum(ll, cl))); return dict(ph=ph, pl=pl, pc=pc, atr=atr, d5=pc / C[d - 6, -1] - 1, cv=np.cumsum(V[d - 14:d], 1).mean(0), bar=float((H[d - 5:d] - L[d - 5:d]).mean()))
def feat(x, o, h, l, c, v, i, s, r, nm):
    """The state of the case at the close of candle i. nm: NIFTY's move from yesterday's close at each candle."""
    A = x["atr"]; vw = (np.sum((h[:i + 1] + l[:i + 1] + c[:i + 1]) / 3 * np.maximum(v[:i + 1], 1)) / np.maximum(v[:i + 1], 1).sum()); hi, lo = h[:i + 1].max(), l[:i + 1].min(); n0 = nm[i]; mv = c[i] / x["pc"] - 1; w = max(0, i - 24)
    return [i / N, 100 * r, (COST + 2 * SLIP) / r, s * (o[0] - x["pc"]) / A, s * (c[i] - o[0]) / A, 100 * s * n0, 100 * s * (n0 - nm[max(0, i - 6)]), 100 * s * (mv - n0), math.log(max(v[:i + 1].sum(), 1) / max(x["cv"][i], 1)) if x["cv"][i] > 0 else 0., s * (c[i] - vw) / A, (h[w:i].max() - l[w:i].min()) / A, 100 * s * x["d5"], (hi - lo) / A, s * (c[i] - (x["ph"] + x["pl"]) / 2) / A, s * (c[i] - o[i]) / max(x["bar"], 1e-9)]
def a5of(h, l, c): return np.array([(h[max(0, i - 11):i + 1] - l[max(0, i - 11):i + 1]).mean() for i in range(len(h))])
def learn(bars, nifty):
    """All cases of one name: array of [day, setup, side, 1:2 result, following-stop result, exit candle, features...]. nifty: {day: its move at each candle}."""
    D, O, H, L, C, V = grid(*bars); R = []
    for d in range(15, len(D)):
        nm = nifty.get(int(D[d])); x = ctx(O, H, L, C, V, d)
        if nm is None or x is None or x["atr"] <= 0 or abs(O[d, 0] / x["pc"] - 1) > .2: continue
        o, h, l, c, v = O[d], H[d], L[d], C[d], V[d]; a5 = a5of(h, l, c)
        for (k, s), (i, lv) in sig(o, h, l, c, v, x["ph"], x["pl"], a5).items():
            e = o[i + 1] * (1 + s * SLIP); p = plan(e, lv, s, a5[i])
            if not p: continue
            a, b, q = walk(o, h, l, c, i + 1, s, *p); R.append([D[d], SET.index(k), s, a, b, q, *feat(x, o, h, l, c, v, i, s, p[1], nm)])
    return np.array(R, np.float32).reshape(-1, 6 + len(F))
def nifty_moves(bars): D, O, H, L, C, V = grid(*bars); return {int(D[i]): C[i] / C[i - 1, -1] - 1 for i in range(1, len(D))}
# ---------- the brain: one ridge model over all cases, built from sums, so a new day is simply added ----------
LO = np.array([0, .3, .05, -2, -3, -3, -1.5, -5, -2, -2, 0, -12, 0, -2, -3], float); UP = np.array([1, 2, .35, 2, 3, 3, 1.5, 5, 2.5, 2, 1.5, 12, 3, 2, 4], float)
def design(X):
    """The columns the brain sees: every state scaled and squared, which setup and side, and the setup together with the states that matter most."""
    f = 2 * (np.clip(np.nan_to_num(X[:, 6:].astype(float)), LO, UP) - LO) / (UP - LO) - 1; k = X[:, 1].astype(int) * 2 + (X[:, 2] < 0); E = np.eye(12)[k]; return np.concatenate([f, f ** 2, E] + [E * f[:, [j]] for j in (0, 2, 5, 8, 9, 10)], 1)
P = 15 * 2 + 12 * 7; RIDGE = 300.; TOP = .01; NEED = 100; WARM = 60
class Brain:
    """Learns the result of a case from its state. rec holds only cases chosen before their result was known."""
    def __init__(self): self.A = np.zeros((P, P)); self.b = np.zeros(P); self.n = 0; self.w = None; self.cut = None; self.q = []; self.days = 0
    def add(self, X, y=3):
        """Finished cases. y: the column of the result, 3 with the 1:2 target, 4 with the following stop."""
        if not len(X): return
        Z = design(X); y = np.clip(X[:, y].astype(float), -1.5, 3); self.A += Z.T @ Z; self.b += Z.T @ y; self.n += len(X); self.days += len(np.unique(X[:, 0]))
    def fit(self, recent=None):
        self.w = np.linalg.solve(self.A + RIDGE * np.eye(P), self.b)
        if recent is not None and len(recent): self.cut = max(0., float(np.quantile(self.say(recent), 1 - TOP)))
    def say(self, X): return design(X) @ self.w
def two(X, s, n=2):
    """The first n chosen cases of each day in the order they appeared, best score first among those of the same candle."""
    out = []; o = np.lexsort((-s, X[:, 6], X[:, 0])); c = {}
    for i in o:
        d = X[i, 0]
        if c.get(d, 0) < n: c[d] = c.get(d, 0) + 1; out.append(i)
    return np.array(out, int)
def stats(v):
    v = np.asarray(v, float); n = len(v)
    if not n: return dict(n=0, win=None, avg=None, pf=None, t=None)
    g, l = v[v > 0].sum(), -v[v < 0].sum(); return dict(n=n, win=round(100 * float((v > 0).mean())), avg=round(float(v.mean()), 3), pf=round(float(g / l), 2) if l > 0 else None, t=round(float(v.mean() / max(v.std(), 1e-9) * n ** .5), 1))
def march(X, step=21, y=3):
    """Walk forward: learn the past, choose in the next month, look at the result, add it, go on. Returns (brain, chosen rows with a last column for the two a day)."""
    X = X[np.argsort(X[:, 0], kind="stable")]; D = np.unique(X[:, 0]); B = Brain(); got = []
    if len(D) <= WARM: B.add(X, y); B.fit(X) if len(X) else None; return B, np.zeros((0, X.shape[1] + 1), np.float32)
    B.add(X[X[:, 0] < D[WARM]], y)
    for a in range(WARM, len(D), step):
        old = X[(X[:, 0] >= D[max(0, a - 120)]) & (X[:, 0] < D[a])][::3]; B.fit(old); new = X[(X[:, 0] >= D[a]) & (X[:, 0] <= D[min(a + step, len(D)) - 1])]; s = B.say(new); q = s > B.cut; Y = new[q]
        if len(Y): f = np.zeros(len(Y), np.float32); f[two(Y, s[q])] = 1; got.append(np.c_[Y, f])
        B.add(new, y)
    B.fit(X[X[:, 0] >= D[max(0, len(D) - 120)]][::3]); return B, np.concatenate(got) if got else np.zeros((0, X.shape[1] + 1), np.float32)
def verdict(G, y=3, pop=0):
    """May it trade on paper? Judged on the two cases a day it would have taken: enough of them, a gain after costs in both halves that chance would seldom give, and more wins than the owner's own limit."""
    v = G[G[:, -1] == 1, y] if len(G) else np.zeros(0); r = stats(v); h = [stats(x) for x in np.array_split(v, 2)]; r["halves"] = [x["avg"] for x in h]; r["all"] = stats(G[:, y]) if len(G) else stats([]); r["ok"] = bool(r["n"] >= NEED and r["pf"] and r["pf"] >= 1.1 and r["t"] >= 2 and r["win"] > pop and all(x["avg"] > 0 for x in h)); return r

# ---------- the school itself ----------
START, SMALL, FULL, NAMES, YEARS, SPAN = 2e6, 2000., 5000., 120, 5, 88
FORM = {3: "1:2 लक्ष्य", 4: "साथ चलता stop"}
def plain(x):
    """Numbers as JSON can hold them."""
    return {str(k): plain(v) for k, v in x.items()} if isinstance(x, dict) else [plain(v) for v in x] if isinstance(x, (list, tuple)) else x.item() if isinstance(x, np.generic) else x
class School:
    """Runs by itself: history at night, learning after every session, practice in every live session. Practice trades risk Rs 2,000 of its own paper money; only a brain that has passed risks up to Rs 5,000."""
    def __init__(self, E, folder):
        self.E, self.s = E, E.s; self.d = os.path.join(folder, "school"); os.makedirs(self.d, exist_ok=True); self.lock = threading.RLock(); self.B = None; self.y = 3; self.cx = {}; self.T = {}; self.V0 = {}; self.nf = None; self.day = None; self.done = -1; self.stop = False; self.ask = {}; self.look = None; self.busy = None
        try:
            z = np.load(os.path.join(self.d, "brain.npz")); B = Brain(); B.w = z["w"]; B.cut = float(z["cut"]); B.n = int(z["n"]); self.B, self.y = B, int(z["y"])
        except Exception: pass
        try: self.cx = {k: {**v, "cv": np.array(v["cv"])} for k, v in json.load(open(os.path.join(self.d, "ctx.json"))).items()}
        except Exception: pass
    def off(self): return bool(self.s.get("school_off"))
    def P(self, st="OPEN"): return self.s.pos("DAY", st)
    # ---------- history ----------
    def names(self):
        """The F&O shares with the largest turnover."""
        L = set(self.E.arena.fo.get("L") or {}); F = self.E.arena.feats; X = [(float(np.mean(f["c"][-60:] * f["v"][-60:])), s) for s, f in F.items() if s in L]; return [s for _, s in sorted(X, reverse=True)[:NAMES]]
    def bars(self, y, a, b):
        """(columns, source): Dhan's candles in pieces of 88 days, or Yahoo's last sixty days while Dhan does not answer."""
        dn = self.E.dn
        if dn.on():
            try:
                R = []; t = b
                while t >= a:
                    j = dn.candles(y, max(a, t - dt.timedelta(SPAN)), t)
                    if j is None and R: break          # before the share was listed
                    if j: R.insert(0, j)
                    t -= dt.timedelta(SPAN + 1)
                if R: return [sum((r[k] for r in R), []) for k in range(6)], "dhan"
            except Exception as e: self.why = f"{type(e).__name__}: {e}"[:80]
        c = D.chart(y, "60d", "5m"); q = c["indicators"]["quote"][0]; X = [z for z in zip(c["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in z]; return [list(z) for z in zip(*X)], "yahoo"
    why = None
    def file(self, s): return os.path.join(self.d, s.replace("&", "_and_") + ".npz")
    def keep(self, s, X, src, upto, since):
        t = self.file(s) + ".tmp.npz"; np.savez_compressed(t, d=X[:, 0].astype(np.int32), x=X[:, 1:].astype(np.float16), src=src, upto=upto, since=since); os.replace(t, self.file(s))
    def read(self, s):
        try: z = np.load(self.file(s)); return np.c_[z["d"].astype(np.float32), z["x"].astype(np.float32)], str(z["src"]), str(z["upto"]), str(z["since"])
        except Exception: return None, None, "", ""
    def study(self, s, last, NF):
        """One name: the whole past the first time, afterwards only the new sessions. Returns True when something was read."""
        X, src, upto, since = self.read(s); dn = self.E.dn.on(); full = X is None or src == "yahoo" and dn and self.dhan_ok
        if not full and upto >= last.isoformat() and s in self.cx and self.cx[s].get("day") == last.isoformat(): return False
        a = last - dt.timedelta(365 * YEARS if full else 45); C, z = self.bars(s + ".NS", a, last); G = grid(*C)
        if full and X is not None and z == "yahoo": return False
        if not len(G[0]): return False
        N_ = learn(C, NF)
        if not full: N_ = np.concatenate([X, N_[N_[:, 0] > (X[:, 0].max() if len(X) else 0)]]); z = src
        self.keep(s, N_, z, last.isoformat(), since if not full else dt.date.fromordinal(int(G[0][0])).isoformat())
        U, O, H, L, K, V = G; c = ctx(np.r_[O, O[-1:]], np.r_[H, H[-1:]], np.r_[L, L[-1:]], np.r_[K, K[-1:]], np.r_[V, V[-1:]], len(U))
        if c and int(U[-1]) == last.toordinal(): self.cx[s] = {k: v if k == "cv" else float(v) for k, v in c.items()} | dict(day=last.isoformat())
        else: self.cx.pop(s, None)
        return True
    dhan_ok = False
    # ---------- the test of the famous traders' methods, on the same candles ----------
    def old(self, y, last):
        """The candles of the last five years of one name, kept on the disk after the first reading; later only the new days are asked for."""
        os.makedirs(os.path.join(self.d, "bars"), exist_ok=True); f = os.path.join(self.d, "bars", y.replace("&", "_and_").replace("^", "") + ".npz"); X = None; a = last - dt.timedelta(365 * YEARS)
        try: z = np.load(f); X = np.r_[[z["t"].astype(np.float64)], np.cumsum(z["p"], 1) / 100, [z["v"].astype(np.float64)]]
        except Exception: pass
        if X is not None and dt.datetime.fromtimestamp(X[0, -1], D.IST).date() >= last: return X
        C, src = self.bars(y, a if X is None else dt.datetime.fromtimestamp(X[0, -1], D.IST).date() - dt.timedelta(1), last)
        if src != "dhan": raise ValueError("Dhan का इतिहास नहीं आया")
        C = np.array(C, float); C = C if X is None else np.c_[X[:, X[0] < C[0, 0]], C]; C = C[:, C[0] >= C[0, -1] - 366 * YEARS * 86400]; p = np.round(C[1:5] * 100).astype(np.int64); t = f + ".tmp.npz"; np.savez_compressed(t, t=C[0].astype(np.int64), p=np.diff(p, axis=1, prepend=0).astype(np.int32), v=C[5].astype(np.uint32)); os.replace(t, f); return C
    def lab(self, last):
        """The studies that need the owner's candles, one after another; each is done once and kept."""
        for f in (self.known, self.feet, self.momentum, self.runs, self.blast):
            if D.nse_open() or self.stop or self.off(): return
            try: f(last); self.E.err.pop("रिसर्च " + f.__name__, None)
            except Exception as e: self.E.err["रिसर्च " + f.__name__] = f"{type(e).__name__}: {e}"[:120]
            self.busy = None
    def feet(self, last):
        """Breaks of the 5-minute structure with volume against the same minutes and the larger structure (foot.py), five years of the owner's candles; up to 2024 one stretch, from 2025 the other."""
        import foot as F
        g = self.s.get("foot") or {}
        if g.get("ver") == F.VER or not self.dhan_ok: return
        N_ = self.names(); NF = nifty_moves(self.old("^NSEI", last)); X = []; miss = []
        for i, s in enumerate(N_):
            if D.nse_open() or self.stop or self.off(): return
            self.busy = dict(i=i, of=len(N_), at=time.time(), s=s, lab="foot")
            try: X.append(F.cases(self.old(s + ".NS", last), NF))
            except Exception as e: miss.append(f"{s}: {type(e).__name__}")
            time.sleep(.05)
        if len(X) < .8 * len(N_): raise ValueError(f"सिर्फ़ {len(X)} शेयर आए")
        self.s.set("foot", plain(dict(F.judge(np.concatenate(X), dt.date(2025, 1, 1).toordinal()), names=len(X), miss=miss[:5], at=time.time()))); self.s.log("system", "Live Footprint की 5 साल की जाँच पूरी")
    def momentum(self, last):
        """Momentum of every length on one-minute prices of the indices (ride.py)."""
        import ride as R
        g = self.s.get("ride") or {}; g = g if g.get("ver") == R.VER else dict(ver=R.VER, idx={}, jumps={})
        for y, n in (("^NSEI", "NIFTY"), ("^NSEBANK", "BANKNIFTY"), ("^BSESN", "SENSEX")):
            if n in g["idx"] or not self.dhan_ok: continue
            f = os.path.join(self.d, "bars", n + "_1m.npz"); X = None
            try: z = np.load(f); X = [z[k] for k in "tohlc"]
            except Exception: pass
            if X is None:
                P = []; a = last - dt.timedelta(365 * YEARS)
                while a <= last:
                    if D.nse_open() or self.stop: return
                    self.busy = dict(i=(a - last).days + 365 * YEARS, of=365 * YEARS, at=time.time(), s=n, lab="ride"); b = min(a + dt.timedelta(60), last); c = self.E.dn.candles(y, a, b, 1)
                    if c: P.append(np.array(c, float)[:5])
                    a = b + dt.timedelta(1)
                X = np.concatenate(P, 1); X = X[:, np.unique(X[0], return_index=True)[1]]; h = np.array([(dt.datetime.fromtimestamp(t, D.IST).hour * 60 + dt.datetime.fromtimestamp(t, D.IST).minute) for t in X[0]]); X = X[:, (h >= 555) & (h < 930) & (X[4] > 0)]; np.savez_compressed(f, t=X[0].astype(np.int64), **{k: X[i + 1].astype(np.float32) for i, k in enumerate("ohlc")})
            x = R.line(*R.real(X)); g["idx"][n] = R.report(n, x); g["jumps"][n] = R.jumps(x, (100, 200) if n == "NIFTY" else (250, 500)); self.s.set("ride", plain(g))
    def runs(self, last):
        """Momentum bought as CALL and PUT, held only while it runs (omom.py)."""
        import omom as O
        if (self.s.get("omom") or {}).get("ver") == O.VER or not self.dhan_ok: return
        def busy(i, of, a): self.busy = dict(i=i, of=of, at=time.time(), s=f"NIFTY CALL/PUT {a}", lab="omom")
        g = O.study(self.E.dn, last, os.path.join(self.d, "near"), lambda: D.nse_open() or self.stop or self.off(), busy, lambda R: self.s.set("omom_probe", plain(R)), lambda g: self.s.set("omom_part", plain(g)))
        if g: self.s.set("omom", plain(g)); self.s.log("system", "ऑप्शन Momentum की पढ़ाई पूरी")
    def blast(self, last):
        """Expiry-day option buying on minute prices (gamma.py)."""
        import gamma as G
        g = self.s.get("gamma") or {}
        if g.get("ver") == G.VER and len(g.get("idx", {})) == 2 or not self.dhan_ok: return
        f = os.path.join(self.d, "opt"); os.makedirs(f, exist_ok=True); g = g if g.get("ver") == G.VER else dict(ver=G.VER, idx={}, miss={})
        for n in ("NIFTY", "SENSEX"):
            if n in g["idx"]: continue
            L, X = [], [d for d in G.days(n) if d >= last - dt.timedelta(365 * YEARS - 5)]; miss = []
            for i, d in enumerate(reversed(X)):
                if D.nse_open() or self.stop: return
                self.busy = dict(i=i, of=len(X), at=time.time(), s=f"{n} {d}", lab="gamma"); z = G.fetch(self.E.dn, n, d, f)
                if z: L.append((d, *z))
                else: miss.append(d.isoformat())
            if len(L) < 50: raise ValueError(f"{n}: सिर्फ़ {len(L)} दिन आए")
            g["idx"][n] = G.report(n, L[::-1]); g["miss"][n] = miss[:20]; self.s.set("gamma", plain(g))
    def known(self, last):
        """Fourteen methods of known traders on five years of the owner's data: 2022-24 chooses, 2025-26 judges."""
        import gurus as G
        st = self.s.get("gurus") or {}
        if st.get("ver") == G.VER and st.get("day", "") >= (last - dt.timedelta(27)).isoformat() or not self.dhan_ok: return
        N_ = self.names(); NF = nifty_moves(self.old("^NSEI", last)); X = []; I = []; miss = []
        for i, s in enumerate(N_):
            if D.nse_open() or self.stop or self.off(): return
            self.busy = dict(i=i, of=len(N_), at=time.time(), s=s, lab=True)
            try: X.append(G.learn(self.old(s + ".NS", last), NF))
            except Exception as e: miss.append(f"{s}: {type(e).__name__}")
            time.sleep(.05)
        if len(X) < .8 * len(N_): raise ValueError(f"सिर्फ़ {len(X)} शेयर आए")
        for y in ("^NSEI", "^NSEBANK"): I.append(G.learn(self.old(y, last), NF, G.FUT))
        X = np.concatenate(X); R = G.judge(X); J = [dict(r, idx=k) for k, Y in zip(("NIFTY", "BANKNIFTY"), I) for r in G.judge(Y, top_n=())]
        self.s.set("gurus", dict(ver=G.VER, day=last.isoformat(), at=time.time(), n=len(X), names=len(N_) - len(miss), miss=miss[:5], days=len(np.unique(X[:, 0])), tried=len(R) + len(J), pick=sum(r["pick"] for r in R + J), ok=[r for r in R + J if r["ok"]], rows=G.table(R, J)))
    def night(self):
        """Market closed: read what is missing, then learn everything again from the first day, judged day after day."""
        H = self.E.H; n = D.now()
        if not H.days or H.days[-1] < D.last_done(n) or not self.E.arena.feats or not self.E.arena.fo.get("L"): return
        last = H.days[-1]; st = self.s.get("school") or {}; self.dhan_ok = self.probe(last)
        if st.get("day") == last.isoformat() and st.get("ver") == VER and (st.get("src") == "dhan" or not self.dhan_ok) and self.B is not None: return self.lab(last)
        N_ = self.names(); a = last - dt.timedelta(365 * YEARS); C, src = self.bars("^NSEI", a, last); NF = nifty_moves(C); new = 0; self.busy = dict(i=0, of=len(N_), at=time.time())
        for i, s in enumerate(N_):
            if D.nse_open() or self.stop or self.off(): break          # the live session has the first right to Dhan's limits
            self.busy = dict(i=i, of=len(N_), at=time.time(), s=s)
            try: new += self.study(s, last, NF)
            except Exception as e: self.bad = f"{s}: {type(e).__name__}"[:80]
            time.sleep(.05)
            if i % 20 == 19: self.lesson(N_, last)          # what is there already is used at once
        self.lesson(N_, last); t = os.path.join(self.d, "ctx.json"); json.dump({k: {**v, "cv": np.round(v["cv"], 1).tolist()} for k, v in self.cx.items()}, open(t + ".tmp", "w")); os.replace(t + ".tmp", t); self.lab(last); self.busy = None
    bad = None
    def probe(self, last):
        dn = self.E.dn
        if not dn.on(): return False
        try: return bool(dn.candles("^NSEI", last - dt.timedelta(7), last))
        except Exception as e: self.why = f"{type(e).__name__}: {e}"[:80]; return False
    def lesson(self, N_, last):
        X = []; srcs = []; since = "9"; full = 0
        for s in N_:
            x, src, upto, a = self.read(s)
            if x is not None and len(x): X.append(x); srcs.append(src); since = min(since, a); full += upto == last.isoformat()
        if not X: return
        n = len(X); X = np.concatenate(X); pop = self.E.cfg()["pop"]; R = {}
        for y in FORM: B, G = march(X, y=y); R[y] = (B, G, verdict(G, y, pop))
        y = max(R, key=lambda y: (R[y][2]["ok"], R[y][2]["avg"] if R[y][2]["avg"] is not None else -9)); B, G, v = R[y]; self.B, self.y = B, y
        t = os.path.join(self.d, "brain.npz"); np.savez(t + ".tmp.npz", w=B.w, cut=B.cut or 0., n=B.n, y=y); os.replace(t + ".tmp.npz", t); YR = {}
        for r in G[G[:, -1] == 1] if len(G) else []: YR.setdefault(dt.date.fromordinal(int(r[0])).year, []).append(r[y])
        cell = [dict(k=k, side=sd, **{a: b for a, b in stats(X[(X[:, 1] == i) & (X[:, 2] == sd), y]).items() if a != "t"}) for i, k in enumerate(SET) for sd in (1, -1)]
        all_ = full >= .95 * len(N_); self.s.set("school", dict(day=last.isoformat() if all_ else None, ver=VER, src="dhan" if srcs.count("dhan") > .9 * n else "yahoo" if "dhan" not in srcs else "mix", names=n, of=len(N_), n=len(X), days=len(np.unique(X[:, 0])), since=since, at=time.time(), y=y, v=v, other={FORM[k]: r[2]["avg"] for k, r in R.items()}, years={k: [len(z), round(100 * float(np.mean(np.array(z) > 0))), round(float(np.mean(z)), 3)] for k, z in sorted(YR.items())}, cell=cell, ok=v["ok"]))
    # ---------- the live session ----------
    def feed(self, n):
        """Today's candles from the live prices the agents already read. Candles missed while the server was down are taken from Dhan."""
        j = min(N - 1, int((n.hour * 60 + n.minute - 555) // 5)); q0 = self.E.arena.q; ts = time.time()
        if self.day != n.date(): self.day = n.date(); self.T = {}; self.V0 = {}; self.nf = np.full(N, np.nan); self.done = -1; self.ask = {}
        x = self.E.Q.c.get("^NSEI")
        if x and x.get("prev") and ts - x["at"] < 600: self.nf[j] = x["p"] / x["prev"] - 1
        for s in self.cx:
            q = q0.get(s)
            if not q or ts - q["at"] > 300 or not q.get("p"): continue
            a = self.T.setdefault(s, np.full((5, N), np.nan)); p, v = q["p"], q.get("vol") or 0.; o = self.V0.setdefault(s, dict(j=-1, v=0., hi=0., lo=1e18, last=0.))
            if o["j"] != j and o.get("part") is not None: a[:, o.pop("part")] = np.nan          # seen only from its middle: read again from Dhan
            if o["j"] != j and o["j"] != j - 1 and j: o["part"] = j
            if o["j"] != j: o.update(j=j, v=o["last"] if o["j"] == j - 1 else v if j else 0.); a[0, j] = a[1, j] = a[2, j] = p; a[4, j] = 0.
            a[1, j] = max(a[1, j], p, q["hi"] if q.get("hi") and o["hi"] and q["hi"] > o["hi"] else p); a[2, j] = min(a[2, j], p, q["lo"] if q.get("lo") and o["lo"] < 1e17 and q["lo"] < o["lo"] else p); a[3, j] = p; a[4, j] = max(0., v - o["v"]); o.update(last=v, hi=q.get("hi") or p, lo=q.get("lo") or p)
        return j
    def mend(self, s, j):
        """Fill the candles of today that were not seen."""
        a = self.T[s]
        if not np.isnan(a[3, :j]).any(): return True
        if time.time() - self.ask.get(s, 0) < 600 or not self.E.dn.on(): return False
        self.ask[s] = time.time()
        try: C = self.E.dn.candles(s + ".NS", self.day, self.day)
        except Exception: return False
        for t, o, h, l, c, v in zip(*C) if C else []:
            b = int(((t + 19800) % 86400 // 60 - 555) // 5)
            if 0 <= b < j and int((t + 19800) // 86400) + 719163 == self.day.toordinal() and np.isnan(a[3, b]): a[:, b] = o, h, l, c, v
        for b in range(1, j):
            if np.isnan(a[3, b]) and not np.isnan(a[3, b - 1]): a[:4, b] = a[3, b - 1]; a[4, b] = 0
        return not np.isnan(a[3, :j]).any()
    def tick(self, n):
        if not D.nse_open(n): return
        j = self.feed(n); self.guard(n)
        i = j - 1
        if i <= self.done or i < FIRST or i > LASTIN: return
        today = n.date().isoformat(); K = []; seen = 0; nm = self.nf.copy()
        for b in range(1, N):
            if np.isnan(nm[b]): nm[b] = nm[b - 1]
        nm = np.nan_to_num(nm[::-1])[::-1] if not np.isnan(nm[i]) else None
        if nm is None or self.B is None or self.B.w is None: return
        self.done = i; prev = max((d for d in self.E.H.days if d < n.date()), default=None)
        t0 = time.time()
        for s, x in list(self.cx.items()):
            if s not in self.T or not prev or x["day"] != prev.isoformat() or x["atr"] <= 0: continue
            if not self.mend(s, j):
                if time.time() - t0 > 100: break          # the rest next time; the candle would be old by then
                continue
            o, h, l, c, v = self.T[s][:, :j]; seen += 1; a5 = a5of(h, l, c)
            for (k, sd), (b, lv) in sig(o, h, l, c, v, x["ph"], x["pl"], a5).items():
                if b != i: continue
                e = self.T[s][3, j]; e = float(c[i] if np.isnan(e) else e); p = plan(e * (1 + sd * SLIP), lv, sd, a5[i])
                if p: K.append((np.array([[n.date().toordinal(), SET.index(k), sd, 0, 0, 0, *feat(x, o, h, l, c, v, i, sd, p[1], nm)]], np.float32), s, k, sd, p[0], p[1], float(c[i])))
        S = self.B.say(np.concatenate([x[0] for x in K])) if K else []; Z = sorted(zip(S, K), key=lambda z: -z[0]); self.look = dict(at=time.time(), seen=seen, found=len(K), best=[dict(s=z[1][1], k=HI[z[1][2]], side=z[1][3], sc=round(float(z[0]), 3)) for z in Z[:5]]); self.s.set("school_seen", (lambda y: dict(d=today, n=(y.get("n", 0) if y.get("d") == today else 0) + len(K)))(self.s.get("school_seen") or {}))
        for sc, (x, s, k, sd, st, r, c) in Z:
            if sc <= (self.B.cut or 0): break
            self.enter(n, s, k, sd, st, float(sc), c)
    def ready(self):
        """The brain may use the full size only while its last examination was passed on Dhan's long history."""
        z = self.s.get("school") or {}; return bool(z.get("ok") and z.get("src") == "dhan" and z.get("day"))
    def enter(self, n, s, k, sd, st, sc, c):
        with self.lock:
            A = self.P() + self.P("CLOSED"); today = n.date().isoformat(); T = [p for p in A if p["day"] == today]
            if self.off() or self.E.killed() or self.E.halted() or self.E.tight(s) or s in (self.s.get("kill_syms") or []) or len(T) >= 2 or any(p["sym"] == s for p in T) or self.E.event(s) or CO.why(self.E, s, sd, "day", "दिन वाली टीम"): return
            q = self.E.arena.q.get(s)
            if not q or time.time() - q["at"] > 120: return
            e = q["p"] * (1 + sd * SLIP); r = (e - st) * sd / e
            if not .003 < r < .022 or abs(q["p"] - c) > .3 * abs(c - st): return          # the price has left the case behind
            eq = START + sum(p["pnl"] for p in A if "pnl" in p); risk = min(FULL, .005 * eq) if self.ready() else SMALL; tl = PN.vote(self.E); risk = min(risk, float(self.E.train.rule("*")["cap"])) * PN.size(tl, sd); used = sum(p["e"] * p["q"] for p in self.P()); g = math.floor(min(risk / (e * (r + COST + SLIP)), max(0., 2 * eq - used) / e))
            if g < 1: return
            d = dict(sym=s, k=k, side=sd, e=e, q=g, stop=st, s0=st, tg=e + 2 * sd * e * r if self.y == 3 else None, y=self.y, px=q["p"], best=e, sc=round(sc, 3), tl=tl, day=today, at=time.time(), r0=g * e * r, stage="paper" if self.ready() else "practice", low=0.); self.s.addpos(d, "DAY", "OPEN"); w = "ख़रीदा" if sd > 0 else "बेचा (गिरावट का सौदा)"; self.s.log("trade", f"दिन वाली टीम: {s} {w}, ₹{e:,.1f}, stop ₹{st:,.1f}। {HI[k]}"); self.E.note(f"दिन वाली टीम: {s}", f"{HI[k]}, {w} ₹{e:,.1f} पर, stop ₹{st:,.1f} (नकली पैसा)")
    def shut(self, p, px, why): x = px * (1 - p["side"] * SLIP); p.update(px=x, status="CLOSED", xw=why, closed=time.time()); p["pnl"] = (x - p["e"]) * p["side"] * p["q"] - COST * p["e"] * p["q"]; p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p); self.s.log("trade", f"दिन वाली टीम: {p['sym']} बंद, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}")
    def guard(self, n):
        """Every open trade at every look: stop, target, the stop that follows, and nothing is kept overnight."""
        with self.lock:
            for p in self.P():
                s = p["side"]; q = self.E.arena.q.get(p["sym"]); ok = q and time.time() - q["at"] < 300
                if p["day"] != n.date().isoformat(): self.shut(p, q["p"] if ok else p["px"], "पिछले दिन बंद नहीं हो पाया था"); continue
                if not ok:
                    if n.time() >= dt.time(15, 20): self.shut(p, p["px"], "भाव नहीं आया, आख़िरी भाव पर बंद")
                    continue
                c = q["p"]; p["px"] = c; p["low"] = min(p["low"], (c - p["e"]) * s * p["q"]); a = self.T.get(p["sym"]); j = min(N - 1, int((n.hour * 60 + n.minute - 555) // 5))
                if (c - p["stop"]) * s <= 0: self.shut(p, c, "stop लगा" if (p["stop"] - p["e"]) * s < 0 else "साथ चलता stop लगा")
                elif p["tg"] and (c - p["tg"]) * s >= 0: self.shut(p, p["tg"], "1:2 लक्ष्य मिला")
                elif self.E.emergency(): self.shut(p, c, self.E.emergency())
                elif n.time() >= dt.time(15, 10): self.shut(p, c, "दिन ख़त्म, रात में नहीं रखते")
                else:
                    if p["y"] == 4 and a is not None and j > 11 and (c - p["e"]) * s > abs(p["e"] - p["s0"]): z = float(np.nanmin(a[2, j - 12:j]) if s > 0 else np.nanmax(a[1, j - 12:j])); p["stop"] = max(p["stop"] * s, z * s, p["e"] * s) * s
                    self.s.put(p)
    def run(self):
        time.sleep(90)
        while True:
            n = D.now()
            try:
                if D.nse_open(n): self.tick(n)
                self.E.err.pop("दिन वाली टीम", None)
            except Exception as e: self.E.err["दिन वाली टीम"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(15 if D.nse_open(n) else 60)
    def nights(self):
        time.sleep(150)
        while True:
            n = D.now()
            try:
                if not self.off() and not D.nse_open(n) and not (D.tday(n.date()) and dt.time(8, 45) <= n.time() < dt.time(9, 15)): self.night()
                self.E.err.pop("दिन की ट्रेनिंग", None)
            except Exception as e: self.E.err["दिन की ट्रेनिंग"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            finally: self.busy = None
            time.sleep(900)
    def health(self): z = self.s.get("school") or {}; b = self.busy; return dict(busy=[b["i"], b["of"]] if b else None, src=z.get("src"), names=z.get("names"), n=z.get("n"), days=z.get("days"), since=z.get("since"), day=z.get("day"), ok=z.get("ok"), v=z.get("v"), other=z.get("other"), ctx=len(self.cx), open=len(self.P()), closed=len(self.P("CLOSED")), look=self.look and {k: self.look[k] for k in ("seen", "found")}, why=self.why, bad=self.bad, lab=(lambda g: g and dict(day=g["day"], n=g["n"], tried=g["tried"], pick=g["pick"], ok=g["ok"][:12], rows=g["rows"], miss=g["miss"]))(self.s.get("gurus")))
    def gurus(self):
        import gurus as G
        g = self.s.get("gurus"); return g and dict({k: g[k] for k in ("day", "n", "names", "days", "tried")}, rows=[dict(r, n=G.G[r["k"]][0], who=G.G[r["k"]][1], w=G.G[r["k"]][2], ex=G.EX[r["ex"]]) for r in g["rows"]], ok=len(g["ok"]))
    def view(self):
        O, C = self.P(), self.P("CLOSED"); z = self.s.get("school") or {}; f = lambda p: dict(s=p["sym"], k=HI[p["k"]], side=p["side"], e=round(p["e"], 2), px=round(p["px"], 2), stop=round(p["stop"], 2), tg=p["tg"] and round(p["tg"], 2), q=p["q"], d=p["day"], w=p.get("xw"), stage=p["stage"], ml=round(p["r0"] + COST * p["e"] * p["q"]), pnl=round(p["pnl"] if "pnl" in p else (p["px"] - p["e"]) * p["side"] * p["q"] - COST * p["e"] * p["q"])); sn = self.s.get("school_seen") or {}
        return dict(off=self.off(), busy=self.busy, st={**z, "form": FORM.get(z.get("y")), "cell": [{**c, "k": HI[c["k"]]} for c in z.get("cell", [])]}, ready=self.ready(), eq=round(START + sum(p["pnl"] for p in C) + sum(f(p)["pnl"] for p in O)), open=[f(p) for p in O], closed=[f(p) for p in C[::-1][:20]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, look=self.look, today=sn.get("n") if sn.get("d") == D.now().date().isoformat() else 0, need=NEED, gurus=self.gurus(), pop=self.E.cfg()["pop"])
VER = 1
