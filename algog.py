"""Greeks algos: the 135 strategies of the list the owner shared on 28 Dec 2026, each written as one rule that a machine can follow. The same functions serve the test on NSE's old closing prices (research/algo_2026-12-28) and the live screen, so what is shown is what was tested. No network, no orders.
A rule is: when (gate), which way (d), what to buy and sell (structure), how to keep the Greeks in place (hedge), when to leave (exit). Rows that are calculators or guards and not trades are marked tool."""
import math
import numpy as np
R = .06; Y = 365.
erf = np.vectorize(math.erf, otypes=[float]); N = lambda x: .5 * (1 + erf(np.asarray(x, float) / 2 ** .5)); n_ = lambda x: np.exp(-np.asarray(x, float) ** 2 / 2) / (2 * math.pi) ** .5
def price(F, K, T, v, cp):
    """An option on the forward price F (Black 1976)."""
    F, K, v = np.asarray(F, float), np.asarray(K, float), np.maximum(np.asarray(v, float), 1e-4); cp = np.asarray(cp)
    if T <= 1e-6: return np.maximum(0., (F - K) * cp)
    s = v * T ** .5; a = np.log(F / K) / s + s / 2; return math.exp(-R * T) * cp * (F * N(cp * a) - K * N(cp * (a - s)))
def greeks(F, K, T, v, cp):
    """Delta, Gamma, Theta a day, Vega and Rho a point, for one option on one unit."""
    T = max(T, 1e-4); v = max(float(v), 1e-3); s = v * T ** .5; a = math.log(F / K) / s + s / 2; b = a - s; D = math.exp(-R * T); p = float(n_(a)); Nc = lambda x: .5 * math.erfc(-x / 2 ** .5); pr = D * cp * (F * Nc(cp * a) - K * Nc(cp * b))
    return dict(delta=D * cp * Nc(cp * a), gamma=D * p / (F * s), theta=(-D * F * p * v / (2 * T ** .5) + R * pr) / Y, vega=D * F * p * T ** .5 / 100, rho=(cp * K * T * D * Nc(cp * b)) / 100)
def ivs(P, F, K, T, cp):
    """Volatility of many closing prices at once; nan where the price is no more than intrinsic value."""
    P, K, cp = np.asarray(P, float), np.asarray(K, float), np.asarray(cp); a, b = np.full(len(P), .01), np.full(len(P), 3.)
    for _ in range(26): m = (a + b) / 2; up = price(F, K, T, m, cp) > P; b = np.where(up, m, b); a = np.where(up, a, m)
    v = (a + b) / 2; return np.where((v > .02) & (v < 2.8) & (P > np.maximum(0, (F - K) * cp) * math.exp(-R * T) + 1e-3), v, np.nan)
class Chain:
    """One expiry on one day. rows: strike, side, price, open interest, volume. S the index or share, F its forward."""
    def __init__(self, S, T, K, cp, P, oi, vol, F=None, bid=None, ask=None):
        self.S, self.T = float(S), max(float(T), 1e-4); K, cp, P = np.asarray(K, float), np.asarray(cp, int), np.asarray(P, float); self.K, self.cp, self.P, self.oi, self.v = K, cp, P, np.asarray(oi, float), np.asarray(vol, float); self.ok = False; self.bid, self.ask = bid, ask
        self.ix = {(float(k), int(c)): i for i, (k, c) in enumerate(zip(K, cp))}
        if F is None:
            near = sorted({k for k in K if (k, 1) in self.ix and (k, -1) in self.ix and P[self.ix[k, 1]] > 0 and P[self.ix[k, -1]] > 0}, key=lambda k: abs(k - S))[:5]; F = float(np.median([k + (P[self.ix[k, 1]] - P[self.ix[k, -1]]) * math.exp(R * self.T) for k in near])) if near else S * math.exp(R * self.T)
        self.F = float(F); m = ((K - self.F) * cp >= 0) & (np.abs(np.log(K / self.F)) < min(.35, max(.05, 1.6 * self.T ** .5))) & (P > .05) & (self.v > 0)
        if m.sum() < 5: return
        v = ivs(P[m], self.F, K[m], self.T, cp[m]); g = np.isfinite(v)
        if g.sum() < 5: return
        k, v = K[m][g], v[g]; o = np.argsort(k); k, v = k[o], v[o]; x = np.log(k / self.F) / self.T ** .5; w = np.sqrt(np.maximum(self.v[m][g][o], 1)); med = np.median(v); q = np.abs(v / med - 1) < 1.2; k, v, x, w = k[q], v[q], x[q], w[q]
        if len(k) < 5: return
        self.fit = np.polyfit(x, v, 2, w=w ** .5); self.k, self.iv = k, v; self.x = x; self.atm = float(np.interp(self.F, k, v)); self.ok = .02 < self.atm < 2.
        self.strikes = np.unique(K)
    def vol(self, K): return float(np.interp(K, self.k, self.iv))
    def model(self, K, cp): return float(price(self.F, K, self.T, self.vol(K), cp))
    def px(self, K, cp):
        """The traded price, unless nobody traded it today or it is far from its neighbours (an old print): then the price that the neighbours' volatility gives."""
        i = self.ix.get((float(K), int(cp))); m = self.model(K, cp)
        if i is None or self.v[i] <= 0 or self.P[i] <= 0: return m
        return float(self.P[i]) if abs(self.P[i] - m) <= max(.12 * m, .0015 * self.S) else m
    def at(self, sd):
        """The listed strike that lies sd usual moves away (until this expiry)."""
        t = self.F * math.exp(sd * self.atm * self.T ** .5); return float(self.strikes[np.abs(self.strikes - t).argmin()])
    def g(self, K, cp): return greeks(self.F, K, self.T, self.vol(K), cp)
    def gex(self):
        """Gamma of the open contracts by the usual assumption that dealers hold the CALLs and are short the PUTs; its share (-1 to 1), the price at which it changes sign, and the strike with the most of it."""
        m = np.abs(self.K / self.F - 1) < .08; K, cp, oi = self.K[m], self.cp[m], self.oi[m]
        if oi.sum() <= 0: return 0., self.S, self.S
        v = np.interp(K, self.k, self.iv); f = lambda F: n_((np.log(F / K) + v * v * self.T / 2) / (v * self.T ** .5)) / (F * v * self.T ** .5) * oi * cp; g = f(self.F); G = [(F, float(f(F).sum())) for F in self.F * np.linspace(.94, 1.06, 25)]; z = [(a[0] + b[0]) / 2 for a, b in zip(G, G[1:]) if a[1] * b[1] < 0]
        t = {}
        for k, x in zip(K, np.abs(g)): t[k] = t.get(k, 0) + x
        return float(g.sum() / max(np.abs(g).sum(), 1e-12)), float(min(z, key=lambda x: abs(x - self.F))) if z else (self.F * .94 if g.sum() > 0 else self.F * 1.06), float(max(t, key=t.get))
KEYS = ("S", "iv", "skew", "curv", "term", "gex", "flip", "pin", "fwd")
def measure(near, mon, far):
    """What one day's chains say, in one row (KEYS). near: the first expiry at least 3 days off, mon: the month's contract, far: the month after."""
    a = mon if mon and mon.ok else near; b = far if far and far.ok else None; T30 = 30 / Y
    if b and b.T > a.T: w = min(max((T30 - a.T) / (b.T - a.T), 0), 1); iv = (((1 - w) * a.atm ** 2 * a.T + w * b.atm ** 2 * b.T) / ((1 - w) * a.T + w * b.T)) ** .5
    else: iv = a.atm
    d = .7 * a.atm; f = lambda x: float(np.polyval(a.fit, x)); g = (near if near and near.ok else a).gex(); fw = max((b.atm ** 2 * b.T - a.atm ** 2 * a.T) / (b.T - a.T), 1e-6) ** .5 if b and b.T > a.T + .01 else iv
    return [a.S, iv, f(-d) - f(d), f(-1.4 * d) + f(1.4 * d) - 2 * f(0), a.atm / b.atm if b else 1., *g, fw]
# ---------- the state of the market, from finished days only ----------
def roll(x, n, f):
    o = np.full(len(x), np.nan)
    if len(x) >= n: o[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=-1)
    return o
def zs(x, n): m, s = roll(x, n, np.nanmean), roll(x, n, np.nanstd); return (x - m) / np.maximum(s, 1e-9)
def ref(x, k): return np.r_[np.full(k, np.nan), x[:-k]]
def states(H):
    """Every number the rules look at, by day. H: {key of KEYS: array}."""
    S, iv = np.asarray(H["S"], float), np.asarray(H["iv"], float); n = len(S); r = np.diff(np.log(S), prepend=np.log(S[0])); sd = lambda k: np.sqrt(roll(r * r, k, np.mean) * 252); rv5, rv20, rv60 = sd(5), sd(20), sd(60); m20, m50 = roll(S, 20, np.mean), roll(S, 50, np.mean); hi, lo = roll(S, 20, np.max), roll(S, 20, np.min); W = min(252, max(60, n - 1)); mx, mn = roll(iv, W, np.nanmax), roll(iv, W, np.nanmin)
    rank = np.full(n, np.nan); w = np.lib.stride_tricks.sliding_window_view(iv, W) if n >= W else np.zeros((0, 1))
    if len(w): rank[W - 1:] = (w < w[:, -1:]).mean(-1)
    rg = (hi - lo) / S / np.maximum(rv60 / 252 ** .5, 1e-4); u = rv20 / 252 ** .5; har = .3 * rv5 + .4 * rv20 + .3 * rv60
    d = dict(S=S, iv=iv, rv5=rv5, rv20=rv20, rv60=rv60, har=har, tr=np.where((S > m20) & (m20 > m50), 1, np.where((S < m20) & (m20 < m50), -1, 0)), m1=r / np.maximum(ref(u, 1), 1e-4), m5=(S / ref(S, 5) - 1) / np.maximum(u * 5 ** .5, 1e-4), m10=(S / ref(S, 10) - 1) / np.maximum(u * 10 ** .5, 1e-4), ivr=(iv - mn) / np.maximum(mx - mn, 1e-4), ivp=rank, vrp=iv / np.maximum(har, .02), iv5=iv / ref(iv, 5) - 1, iv10=iv / ref(iv, 10) - 1, ivz=zs(iv, 20), sk=H["skew"], skz=zs(H["skew"], 60), cuz=zs(H["curv"], 60), term=H["term"], tz=zs(H["term"], 60), gex=H["gex"], flip=H["flip"], pin=H["pin"], fwd=H["fwd"], fz=zs(H["fwd"] / iv, 60),
             comp=np.where(np.isfinite(rg), rg < np.nan_to_num(roll(np.nan_to_num(rg, nan=9), 120, lambda x, axis: np.quantile(x, .2, axis=axis))), False), miz=zs(np.log(np.maximum(iv, .01) / np.maximum(har, .02)), 120))
    d["cross"] = np.where((S < H["flip"]) & (ref(S, 1) >= ref(H["flip"], 1)), -1, np.where((S > H["flip"]) & (ref(S, 1) <= ref(H["flip"], 1)), 1, 0)); d["cal"] = np.arange(n); return {k: np.asarray(v, float) for k, v in d.items()}
FEAT = ("tr", "m1", "m5", "m10", "ivr", "vrp", "iv5", "ivz", "skz", "tz", "gex", "comp", "miz")
class Z:
    """The state of one day; a number that is missing is nan and fails every comparison."""
    def __init__(s, D, i, rate=0, **k): s.__dict__.update({a: float(v[i]) for a, v in D.items()}, rate=rate, **k)
def feats(D): return np.nan_to_num(np.clip(np.stack([D[k] for k in FEAT], 1), -4, 4))
def ridge(X, y, l=50.): X = np.c_[X, np.ones(len(X))]; A = X.T @ X + l * np.eye(X.shape[1]); A[-1, -1] -= l; return np.linalg.solve(A, X.T @ y)
def learned(w, x): return dict(zip(("pd", "pm", "pv", "ps"), (float(np.r_[x, 1.] @ np.asarray(v)) for v in w)))
# repo rate of the Reserve Bank: day of a change and its direction; `rate` is the last change of the past 120 days
REPO = [("2018-06-06", 1), ("2018-08-01", 1), ("2019-02-07", -1), ("2019-04-04", -1), ("2019-06-06", -1), ("2019-08-07", -1), ("2019-10-04", -1), ("2020-03-27", -1), ("2020-05-22", -1), ("2022-05-04", 1), ("2022-06-08", 1), ("2022-08-05", 1), ("2022-09-30", 1), ("2022-12-07", 1), ("2023-02-08", 1), ("2025-02-07", -1), ("2025-04-09", -1), ("2025-06-06", -1), ("2025-12-05", -1)]
def rate(day, L=REPO):
    x = [d for t, d in L if 0 <= (day - type(day).fromisoformat(t)).days <= 120]; return x[-1] if x else 0
# ---------- structures: (quantity, 1 CALL / -1 PUT / 0 future, place in usual moves, 1 when in the far month) ----------
def debit(d, a=0., b=1.): return [(1, d, a * d, 0), (-1, d, b * d, 0)]
def credit(d, a=.5, b=1.3): return [(-1, -d, -a * d, 0), (1, -d, -b * d, 0)]
def condor(a=.8, b=1.6): return [(-1, 1, a, 0), (1, 1, b, 0), (-1, -1, -a, 0), (1, -1, -b, 0)]
def fly(w=1.2): return [(-1, 1, 0, 0), (-1, -1, 0, 0), (1, 1, w, 0), (1, -1, -w, 0)]
def revfly(w=1.2): return [(-q, c, x, f) for q, c, x, f in fly(w)]
def strad(f=0): return [(1, 1, 0, f), (1, -1, 0, f)]
def strang(a=.6, f=0): return [(1, 1, a, f), (1, -1, -a, f)]
def cal(x=0., c=1): return [(-1, c, x, 0), (1, c, x, 1)]
def dcal(a=.6): return cal(a, 1) + cal(-a, -1)
def opt(d, x=0., f=0): return [(1, d, x * d, f)]
def diag(d): return [(1, d, -.3 * d, 1), (-1, d, .7 * d, 0)]
def ratio(d): return [(1, d, 0, 0), (-2, d, .8 * d, 0), (1, d, 1.8 * d, 0)]
def back(d): return [(-1, d, 0, 0), (2, d, .7 * d, 0)]
def lfly(z, w=.8): x = lambda K: K; return [(1, 1, ("p", z.pin, -w), 0), (-2, 1, ("p", z.pin, 0), 0), (1, 1, ("p", z.pin, w), 0)]
def bwb(d): return [(1, d, .2 * d, 0), (-2, d, .8 * d, 0), (1, d, 1.8 * d, 0)]
def synth(d): return [(1, d, 0, 0), (-1, -d, 0, 0)]
def prot(d): return [(d, 0, 0, 0), (1, -d, -.5 * d, 0)]
def collar(d): return prot(d) + [(-1, d, .8 * d, 0)]
def cover(d): return [(d, 0, 0, 0), (-1, d, .7 * d, 0)]
def riskrev(d): return [(-1, -d, -.7 * d, 0), (1, -d, -1.5 * d, 0), (1, d, .7 * d, 0)]          # the dear wing is sold with a hedge, the cheap one bought
def match(k): return [("m", k)]          # near ATM pair sold, far pair bought in the ratio that makes the named Greek zero
CAND = dict(up_debit=lambda z: debit(1), dn_debit=lambda z: debit(-1), up_credit=lambda z: credit(1), dn_credit=lambda z: credit(-1), condor=lambda z: condor(), condor_wide=lambda z: condor(1.1, 1.9), fly=lambda z: fly(), rev=lambda z: revfly(), strangle=lambda z: strang(), up_ratio=lambda z: ratio(1), dn_ratio=lambda z: ratio(-1))
def best(z, ch, how="ev", pop=0):
    """Every candidate priced on today's chain, its result at expiry worked out over the moves that the forecast volatility allows; the best one, or None. how: ev (gain for each rupee at risk), calm (least Greeks among those that gain), rho (also counts interest), prob."""
    s = max(z.har, .05) * ch.T ** .5; X = ch.F * np.exp(np.linspace(-3, 3, 61) * s + .25 * np.clip(z.tr, -1, 1) * s); w = n_(np.linspace(-3, 3, 61)); w = w / w.sum(); O = []
    for k, f in CAND.items():
        L = place(f(z), ch, None)
        if L is None: continue
        y = sum(l["q"] * (np.maximum(0, (X - l["K"]) * l["cp"]) - l["p"]) for l in L); c = sum(abs(l["q"]) * (.01 * l["p"] + .3) for l in L); y = y - c; ml = -float(y.min())
        if ml <= 0: continue
        ev, pp = float(w @ y) / ml, float(w @ (y > 0)); G = book(L, ch); t = abs(G["delta"]) + abs(G["gamma"]) * ch.S * .01 + abs(G["vega"]) / ch.S * 1e3 + (abs(G["rho"]) / ch.S * 1e2 if how == "rho" else 0)
        if ev > .05 and pp >= pop: O.append(((-t if how == "calm" else pp if how == "prob" else ev), k, f(z)))
    return max(O, key=lambda o: o[0])[1:] if O else None
def place(L, ch, far, z=None):
    """Structure to real contracts with today's prices. None when a contract, or the far month, is missing."""
    if L and L[0][0] == "m":
        if not far or not far.ok or far.T < ch.T + .03: return None
        k = L[0][1]; a, b = ch.at(0), far.at(0); g = lambda c, K: c.g(K, 1)[k] + (c.g(K, -1)[k] if k != "rho" else -c.g(K, -1)[k]); r = g(ch, a) / g(far, b) if g(far, b) else 0; r = min(max(abs(r), .3), 3.); return [dict(q=q, cp=c, K=K, p=x.px(K, c), f=f) for q, c, K, x, f in ((-1, 1, a, ch, 0), (-1, -1, a, ch, 0), (r, 1, b, far, 1), (r, -1, b, far, 1))]
    O = []; seen = set()
    for q, cp, x, f in L:
        c = far if f else ch
        if c is None or not c.ok or f and c.T < ch.T + .03: return None
        if not cp: O.append(dict(q=q, cp=0, K=0., p=c.F, f=f)); continue
        if isinstance(x, tuple): t = x[1] * math.exp(x[2] * c.atm * c.T ** .5); K = float(c.strikes[np.abs(c.strikes - t).argmin()])
        elif f and L[0][2] == x and L[0][1] == cp and O: K = float(c.strikes[np.abs(c.strikes - O[-1]["K"]).argmin()])
        else: K = c.at(x)
        if (cp, K, f) in seen or not c.k[0] * .97 <= K <= c.k[-1] * 1.03: return None
        seen.add((cp, K, f)); O.append(dict(q=q, cp=cp, K=K, p=c.px(K, cp), f=f))
    return O
def book(L, ch=None, far=None):
    G = dict(delta=0., gamma=0., theta=0., vega=0., rho=0.)
    for l in L:
        g = l.get("g") or (dict(delta=1., gamma=0., theta=0., vega=0., rho=0.) if not l["cp"] else ((far if l["f"] else ch) or l["c"]).g(l["K"], l["cp"]) if ch or "c" in l else None)
        if g: G = {k: G[k] + l["q"] * g[k] for k in G}
    return G
def limits(L, ch, far):
    """Largest loss and gain at the near expiry in points (None: no limit), and the break-even prices. A far leg is priced by its volatility."""
    Ks = sorted({l["K"] for l in L if l["cp"]} or {ch.F}); g = np.unique(np.r_[np.linspace(ch.F * .8, ch.F * 1.2, 241), Ks, ch.F * .5, ch.F * 1.6]); dT = far.T - ch.T if far else 0; y = np.zeros(len(g))
    for l in L: y += l["q"] * ((g if not l["cp"] else price(g, l["K"], dT, far.vol(l["K"]), l["cp"]) if l["f"] else np.maximum(0, (g - l["K"]) * l["cp"])) - l["p"])
    up = sum(l["q"] for l in L if l["cp"] >= 0); i = np.where((y[:-1] > 0) != (y[1:] > 0))[0]; be = [float(g[j] - y[j] * (g[j + 1] - g[j]) / (y[j + 1] - y[j])) for j in i]; dn = sum(l["q"] for l in L if l["cp"] < 0) - sum(l["q"] for l in L if not l["cp"]); return (None if up < -1e-6 or dn < -1e-6 and sum(l["q"] for l in L if not l["cp"]) else -float(y.min())), (None if up > 1e-6 else float(y.max())), be, g, y
def narrow(L, ch, far, cap):
    """The same structure drawn together until its largest loss fits the owner's limit (cap, in points): each hedge moves one listed strike at a time towards the leg it covers. None when it cannot fit."""
    L = [dict(l) for l in L]; st = ch.strikes
    for _ in range(80):
        ml = limits(L, ch, far)[0]
        if ml is None: return None
        if ml <= cap: return L if ml > 0 else None
        P = []
        for a in L:
            for b in L:
                if a is not b and a["cp"] and a["cp"] == b["cp"] and not a["f"] and not b["f"] and a["q"] * b["q"] < 0 and a["q"] > 0: P.append((abs(a["K"] - b["K"]), a, b))
        P.sort(key=lambda p: -p[0]); ok = False
        for _, a, b in P:
            m = a if (a["K"] - b["K"]) * a["cp"] > 0 else b; o = b if m is a else a; i = int(np.abs(st - m["K"]).argmin()) + (-1 if m["K"] > o["K"] else 1)
            if not 0 <= i < len(st) or abs(float(st[i]) - o["K"]) < 1e-6 or any(l["cp"] == m["cp"] and l["K"] == float(st[i]) for l in L): continue
            m["K"] = float(st[i]); m["p"] = ch.px(m["K"], m["cp"]); ok = True; break
        if not ok: return None
