"""VCP, strict (Mark Minervini's volatility contraction): a strong share whose pullbacks get smaller and smaller on drying volume, then a close above the last high on heavy volume.
Every condition is known when buying. Test: 1,355 liquid NSE shares listed today, 10 years of daily prices, after 0.25% charges, bought near the close of the breakout day."""
import datetime as dt
import numpy as np
from scanner import ewm
VOL, RS, STOP, NEAR, BY15 = 1.5, .85, 2., 1.5, .89   # breakout volume, strength rank, stop in daily ATRs, distance to the level, share of a day's volume done by 15:15
TEST = dict(n=69, win=36, avg=.14, pf=1.35, first=1.26, second=1.43, new=.155, best=8.6)
def sma(x, n): return float(x[-n:].mean())
def strength(X):
    """One-year rise with the last three months counted twice; ranked against all shares afterwards."""
    c = X[:, 4]
    return None if len(c) < 253 or float((c * X[:, 5])[-50:].mean()) < 1e7 else float(.4 * c[-1] / c[-64] + .2 * c[-1] / c[-127] + .2 * c[-1] / c[-190] + .2 * c[-1] / c[-253])
def waves(h, l):
    """Pullbacks inside one base: high, low, the next lower high, its higher low ... as (bar of high, bar of low, depth)."""
    n = len(h); a = int(np.argmax(h)); W = []
    while a < n - 1 and len(W) < 8:
        z = a + 1 + int(np.argmin(l[a+1:])); W.append((a, z, float((h[a] - l[z]) / h[a])))
        if z >= n - 1: break
        a = z + 1 + int(np.argmax(h[z+1:]))
    return W
def read(X):
    """The pattern after the close, or None. Strength against other shares is checked later."""
    if len(X) < 260: return None
    d, o, h, l, c, v = X.T; q = c[-1]; j = c[-260:] / c[-261:-1] if len(c) > 260 else c[1:] / c[:-1]
    if q < 20 or (j < .6).any() or (j > 1.6).any() or float((c * v)[-50:].mean()) < 5e7: return None
    m50, m150, m200 = sma(c, 50), sma(c, 150), sma(c, 200)
    if not (q > m50 > m150 > m200 > float(c[-222:-22].mean()) and q >= 1.3 * l[-250:].min() and q >= .75 * h[-250:].max()): return None   # a clear uptrend
    H, L, V = h[-130:], l[-130:], v[-130:]; W = waves(H, L)
    if W and 129 - W[-1][0] < 2: W = W[:-1]
    if len(W) < 2 or 129 - W[0][0] < 15: return None
    p = [w[2] for w in W]; a, z = W[-1][:2]; v50 = sma(v, 50); dry = float(V[a:].mean() / v50); pc = np.r_[c[0], c[:-1]]; A = float(ewm(np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))), 1 / 14)[-1]); lv = float(H[a:].max())
    if not (.08 <= p[0] <= .35 and p[-1] <= .10 and all(y <= .75 * x for x, y in zip(p, p[1:])) and dry < .9 and (lv - q) / A <= NEAR): return None
    return dict(px=round(float(q), 2), lv=round(lv, 2), low=round(float(L[z:].min()), 2), atr=round(A, 2), hi=round(float(h[-250:].max()), 2), v50=float(v50), dry=round(100 * dry), w=[round(100 * x, 1) for x in p], days=129 - W[0][0], day=dt.date.fromordinal(int(d[-1])).isoformat())
def judge(r, px, vol, part=BY15):
    """Buy now? `vol` is today's volume so far and `part` the share of a day's volume usually done by now. Gives why not, or the stop."""
    e = px * 1.0005; stop = max(r["low"] - .1 * r["atr"], e - STOP * r["atr"]); pace = vol / part / r["v50"] if r["v50"] else 0; room = 99. if e >= r["hi"] * .999 else (r["hi"] - e) / (e - stop) if e > stop else 0
    why = f"₹{r['lv']:,.2f} अभी टूटा नहीं" if px <= r["lv"] else "भाव बहुत आगे निकल गया" if px > r["lv"] + r["atr"] else f"volume कम: सामान्य का {pace:.1f} गुना, चाहिए {VOL} गुना" if pace < VOL else "1:2 का रास्ता खाली नहीं: ऊपर साल की ऊँचाई पास है" if room < 2 else None
    return dict(ok=why is None, why=why, e=e, stop=round(stop, 2), pace=round(pace, 2), room=round(room, 1))
class Vcp:
    def __init__(self, hub): self.H, self.S, self.new, self.rs, self.L, self.day, self.n, self.now = hub, hub.E.s, {}, {}, {}, None, 0, {}; self.load()
    def load(self):
        x = self.S.get("vcp")
        if x: self.L, self.day, self.n = {r["s"]: r for r in x["r"]}, x["d"], x["n"]
    def add(self, sym, X):
        if not sym.endswith(".NS"): return
        k = strength(X)
        if k is None: return
        self.rs[sym] = (k, int(X[-1][0])); r = read(X)
        if r: self.new[sym] = r
    def finish(self, day):
        """Keep the patterns of the strongest 15% of all shares."""
        t = dt.date.fromisoformat(day).toordinal(); K = sorted(v[0] for v in self.rs.values() if v[1] == t); new, rs = self.new, self.rs; self.new, self.rs = {}, {}
        if len(K) < 300: return
        rank = lambda s: float(np.searchsorted(K, rs[s][0]) / len(K)); L = [dict(r, s=s, t=s[:-3], rs=round(100 * rank(s))) for s, r in new.items() if r["day"] == day and rank(s) >= RS]
        self.L, self.day, self.n, self.now = {r["s"]: r for r in L}, day, len(K), {}; self.S.set("vcp", dict(r=L, d=day, n=len(K))); self.S.log(f"VCP की सख़्त जाँच: {len(K)} शेयर, {len(L)} पर पूरा pattern")
    judge = staticmethod(judge)
    def strict(self): return self.S.get("vcp_only", True)
    def has(self, sym):
        s = sym if sym.endswith((".NS", ".BO")) else sym + ".NS"; return s in self.L
    def view(self):
        import market as mk
        return dict(on=self.strict(), day=self.day, n=self.n, fresh=self.day == mk.last_done().isoformat(), test=TEST, list=sorted((dict(r, road=judge(r, r["lv"] * 1.0005, 9e18)["room"] >= 2, **(self.now.get(s) or {})) for s, r in self.L.items()), key=lambda r: (r["lv"] - r["px"]) / r["atr"]))
