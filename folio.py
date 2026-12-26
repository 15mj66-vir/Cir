"""Portfolio department (26 Dec 2026, from the owner's screenshots of ChatGPT's six-engine plan): every open trade of the account seen as one book.
Where the risk comes from, how to split money for the least swing (minimum variance), added-up Greeks, whole NIFTY lots that would take the market part away, and the Portfolio Guardian: a new purchase that lifts the loss of a one-in-twenty day above 1.5% of capital is refused.
It can refuse a trade. It cannot place, enlarge or close one. pfmath.py is the same file as in the Intelligent AI Trading branch."""
import datetime as dt, json, math
import numpy as np
import dates as DT, market as mk, pfmath as PF, quant, strategies as st
# 30 most traded NSE shares picked anew each month from the 250 days before, 0.25% cost on every rupee moved, 5 March 2013 to 23 Dec 2026. The price files hold mostly shares that still trade today, so real yearly figures would be somewhat lower.
TEST = dict(rows=[["सबसे शांत बँटवारा (Minimum Variance)", 9.6, 14.9, 34.8], ["सबमें बराबर पैसा", 7.8, 20.7, 55.2], ["NIFTY (लाभांश के बिना)", 11.6, 16.1, 38.4]], years="14 में से 14 साल बराबर बँटवारे से शांत रहा", hedge=dict(bare=[8.4, 20.5], hedged=[-4.7, 9.3]), miss=5.5)
def shrink(R, a=.1):
    """Covariance of daily returns (one row per name), with the off-diagonal part pulled 10% towards zero so that a short history is not over-trusted."""
    V = np.atleast_2d(np.cov(R)); return (1 - a) * V + a * np.diag(np.diag(V))
def simplex(v, cap):
    """Nearest weights that are not negative, not above cap and add up to one."""
    if cap * len(v) < 1: raise ValueError("cap बहुत छोटा है")
    lo, hi = v.min() - cap, v.max()
    for _ in range(60):
        m = (lo + hi) / 2
        if np.clip(v - m, 0, cap).sum() > 1: lo = m
        else: hi = m
    w = np.clip(v - hi, 0, cap); return w / w.sum()
def minvar(V, cap=.2, steps=4000):
    """Long-only weights with the smallest possible variance (accelerated projected gradient)."""
    n = len(V); cap = max(cap, 1 / n); V = V / np.trace(V) * n; h = 1 / np.linalg.eigvalsh(V)[-1]; w = y = np.full(n, 1 / n); t = 1.
    for _ in range(steps):
        x = simplex(y - h * (V @ y), cap); u = (1 + math.sqrt(1 + 4 * t * t)) / 2; y = x + (t - 1) / u * (x - w); d = np.abs(x - w).max(); w, t = x, u
        if d < 1e-9: break
    return w
def vol(w, V): return float(np.sqrt(max(w @ V @ w, 0)) * math.sqrt(252) * 100)
class Folio:
    def __init__(self, E): self.E = E
    def closes(self, s):
        """{day: close} of a share or an index, or None."""
        b = self.E.sc.B.get({"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN"}.get(s, s)); x = b["ser"] if b else self.E.bars.get(s); return DT.series(x.dates, x.close) if x is not None else None
    def moves(self, L, need=200):
        """Daily moves of these names over the same days (dates.py), as {name: moves}. A name that is missing here counts as riskier than the market."""
        P = {s: self.closes(s) for s in dict.fromkeys(L)}; P = {s: p for s, p in P.items() if p}; return DT.returns(P, need, keep=250, log=False)[1] if P else {}
    def item(self, sym, inst, qty, px, n=None, R=None):
        """One trade as rupees of delta and gamma. A two-sided option trade can lose no more than its known limit."""
        n = n or mk.now(); u = sym if inst["kind"] == "EQ" else inst.get("und") or "NIFTY"; r = (self.moves([u]) if R is None else R).get(u)
        if inst["kind"] == "EQ": return dict(n=sym, r=r, d=qty * px)
        G = inst.get("greeks") or {}; b = self.E.sc.B.get({"NIFTY": "^NSEI", "SENSEX": "^BSESN"}.get(u, u)); S = float((self.E.spot.get(u) or (None,))[0] or (b["c"][-1] if b else 0)); lots = qty / inst["lot"]; g = None
        try:                                                        # today's Greeks from the strikes; the ones of the entry day when that is not possible
            if any("(" in l["label"] for l in inst["legs"]) or not S or not G.get("iv"): raise ValueError
            T = max((dt.datetime.combine(dt.date.fromisoformat(inst["expiry"]), dt.time(15, 30), mk.IST) - n).total_seconds() / (365 * 86400), 1e-4); g = dict(delta=0., gamma=0., theta=0., vega=0.)
            for l in inst["legs"]:
                k, c = l["label"].split()[-2:]
                for a, x in quant.greeks(S, float(k), T, G["iv"] / 100, c.lower()).items():
                    if a in g: g[a] += l["g"] * x * inst["lot"]
        except (ValueError, KeyError): g = {a: G.get(a) or 0. for a in ("delta", "gamma", "theta", "vega")}
        return dict(n=u, r=r, d=g["delta"] * S * lots, g=g["gamma"] * S * S * lots, th=g["theta"] * lots, ve=g["vega"] * lots, lo=inst["ml"] * qty)
    def rows(self, mode):
        out = []
        for t in self.E.open_trades(mode):
            q = t["bought"] - t["sold"] if t["bought"] else t["qty"]
            if q > 0: out.append((t["symbol"], json.loads(t["inst"]), q, t["last"] or self.E.avg(t) or t["init_stop"]))
        return out
    def book(self, L):
        """L: (symbol, instrument, quantity, price). All of them are seen over the same days as NIFTY."""
        R = self.moves(["NIFTY"] + [s if i["kind"] == "EQ" else i.get("und") or "NIFTY" for s, i, *_ in L]); m = R.get("NIFTY")
        if m is None: return None
        return PF.book([z for z in (self.item(*x, R=R) for x in L) if z["d"] or z.get("g")], m, self.E.capital())
    def why(self, p, mode):
        """Asked by Engine.guard before every new trade. None: no objection."""
        L = self.rows(mode); w = PF.why(self.book(L + [(p["symbol"], json.loads(p["inst"]), p["qty"], p["ref"])]), self.book(L)); return w and "Portfolio Guardian: " + w
    def split(self, names, cap):
        R = list(self.moves(names).items())
        if len(R) < 3: return None
        V = shrink(np.array([r for _, r in R])); w = minvar(V, cap); e = np.full(len(w), 1 / len(w)); o = np.argsort(-w); return dict(rows=[[R[i][0], round(100 * float(w[i]))] for i in o if w[i] >= .005][:8], calm=round(vol(w, V), 1), equal=round(vol(e, V), 1), n=len(R))
    def view(self):
        E = self.E; m = E.mode(); cap = E.capital(); L = self.rows(m); B = self.book(L); b = E.sc.B.get("^NSEI"); S = float(b["c"][-1]) if b else 0
        big = sorted((s for s in E.sc.B if s in E.sc.rows and E.sc.rows[s]["kind"] == "S"), key=lambda s: -float(np.mean(np.asarray(E.sc.B[s]["c"], float)[-120:] * np.asarray(E.sc.B[s]["ser"].volume, float)[-120:])))[:30] if E.sc.B else []
        out = dict(limit=PF.LIMIT * cap, ready=b is not None, book=None, best=self.split(big, .1), mine=self.split(sorted({t["symbol"] for t in E.open_trades(m) if json.loads(t["inst"])["kind"] == "EQ"}), .4), test=TEST)
        if B:
            lot = st.lot("NIFTY", mk.expiry("NIFTY", 0, E.exp_dates("NIFTY")).isoformat()) * S; H = PF.hedge(B, lot); out["book"] = {k: B[k] for k in ("n", "loss", "worst", "pct", "beta", "corr", "split", "gamma", "theta", "vega", "miss")} | dict(delta1=B["delta"] / 100, share=[[a, round(100 * x)] for a, x in B["share"][:6]], lots=H["lots"], cut=round(H["real"]), half=lot / 2)
        return out
