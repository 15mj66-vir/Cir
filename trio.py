"""The three-pair team (27 Dec 2026, on the owner's yes). Three ways to buy a strong share, each only in the market in which it paid on every NSE share of 2016-2026, the dead ones too (research/regimes_2026-12-27).
1. Dip in a Minervini trend while NIFTY is above its 200-day average. 2. RSI(2) dip in a share that was in its momentum phase the day before, while NIFTY's 10-day average is above the 20-day and both rise. 3. At the end of a month, the thirty strongest shares of the past twelve months, the last month left out.
The strongest come first, at most two new shares a day and ten in all. Stop two ATR below, then three ATR under the highest close, out after 120 sessions. Paper only, in an account of its own of 10 lakh, so that the owner's limit of 5,000 rupees a trade is the 0.5% that was tested."""
import numpy as np
import data as D, quant as Q
from ten import Ten
KIND = dict(DIP="मज़बूत शेयर की छोटी गिरावट", RSI="तेज़ शेयर की छोटी गिरावट", TOP="साल के सबसे तेज़ 30 शेयरों में")
WHEN = dict(DIP="NIFTY 200 दिन के औसत से ऊपर", RSI="NIFTY का 10 दिन का औसत 20 दिन वाले से ऊपर, दोनों चढ़ते हुए", TOP="महीने का आख़िरी दिन")
PAST = dict(a="2016–21", b="2022–26", rows=[["तीनों साथ", 20.0, 15.5], ["NIFTY", 14.9, 7.6]], dd=[23.3, 17.1], win=39)
sma = lambda x, n: np.convolve(x, np.ones(n) / n)[:len(x)]          # right from bar n - 1 on
def mood(c):
    """What NIFTY allows, from its closes: (pair 1, pair 2)."""
    a, b, d = sma(c, 10), sma(c, 20), sma(c, 200); return bool(c[-1] > d[-1]), bool(a[-1] > b[-1] and a[-1] > a[-2] and b[-1] > b[-2])
def momentum(h, l, c, v, e20, e50, e200, atr, j):
    """The share was in its momentum phase at bar j: rising averages in order, over 10% in sixty sessions, neither squeezed nor run too far."""
    if not (c[j] > e20[j] > e50[j] > e200[j] and c[j] / c[j - 60] > 1.1): return False
    w = np.lib.stride_tricks.sliding_window_view(c[j - 268:j + 1], 20); sd = w.std(1) / w[:, -1]; rg = lambda n: h[j - n + 1:j + 1].max() - l[j - n + 1:j + 1].min()
    if sd[-1] <= np.quantile(sd, .15) and rg(10) < .6 * rg(50): return False
    r = Q.rsi(c, 14)[j]; return not ((c[j] - e20[j]) / atr[j] > 3.5 and (v[j] > 2 * v[j - 20:j].mean() or r > 80)) and r >= 22
def look(o, h, l, c, v, t):
    """Facts of one share on its last bar, or None when it is too young, too cheap or too thin. k: pairs 1 and 2 as far as the share itself goes; a signal of the five sessions before is not taken again."""
    j = len(c) - 1
    if j < 270 or c[j] <= 20 or np.median(t[-60:]) <= 5e7: return None
    atr, e20, e50, e200, m150, r2 = Q.wilder(Q.true_range(h, l, c), 14), Q.ema(c, 20), Q.ema(c, 50), Q.ema(c, 200), sma(c, 150), Q.rsi(c, 2)
    dip = lambda i: c[i] > e50[i] > m150[i] > e200[i] and c[i] > 1.3 * l[max(i - 250, 0):i].min() and c[i] > .75 * h[max(i - 250, 0):i].max() and r2[i] < 10; rsi = lambda i: c[i] > e200[i] and r2[i] < 10
    fresh = lambda f: bool(f(j) and not any(f(i) for i in range(j - 5, j))); K = (["DIP"] if fresh(dip) else []) + (["RSI"] if fresh(rsi) and momentum(h, l, c, v, e20, e50, e200, atr, j - 1) else [])
    return dict(k=K, c=float(c[j]), a=float(atr[j]), mom=float(c[j - 21] / c[j - 250] - 1))
class Trio(Ten):
    BOOK, KEY, TITLE, NAMES = "TRIO", "trio", "तीन जोड़ियों वाली टीम", KIND; START, RISK, NEW, MAXP, WT, STOP, TRAIL, HOLD, MINF = 1e6, 5000., 2, 10, .10, 2., 3., 120, .1; DAY = .015
    def closed(self, pl): return bool(pl.get("eq")) and self.eq()[0] <= pl["eq"] * (1 - self.DAY)          # the owner's daily limit: no new trade after a loss of 1.5% in the day
    def range(self, p, h, l, c, k): return float(Q.wilder(Q.true_range(h, l, c), 14)[k])
    def choose(self, H, day):
        nx = D.next_day(day); up, go = mood(self.E.nf["c"]); end = nx.month != day.month; L = []
        for i, s in enumerate(H.names):
            ix, o, h, l, c, v = H.bars(s)
            if not len(ix) or ix[-1] != len(H.days) - 1: continue
            r = look(*(np.asarray(x, float) for x in (o, h, l, c, v)), np.nan_to_num(H.X[5][i].astype(float))[ix])
            if r: L.append(dict(r, s=s))
        L.sort(key=lambda r: -r["mom"]); R = []
        for n, r in enumerate(L):
            k = [x for x in r["k"] if (up if x == "DIP" else go)] + (["TOP"] if end and n < 30 else [])
            if k: R.append(dict(r, k=k))
        self.s.set("trio_plan", dict(day=day.isoformat(), for_=nx.isoformat(), g=None, up=up, go=go, end=end, n=len(L), found=len(R), rows=R[:12], eq=self.eq()[0]))
    def ev(self): return PAST
    def view(self):
        pl = self.plan(); C = self.P("CLOSED"); by = {k: [p["pnl"] for p in C if p["k"][0] == k] for k in KIND}
        return dict(super().view(), mood=[dict(n=KIND[k], w=WHEN[k], ok=bool(pl.get(x))) for k, x in (("DIP", "up"), ("RSI", "go"), ("TOP", "end"))], by=[dict(n=KIND[k], c=len(v), w=sum(x > 0 for x in v), p=round(sum(v))) for k, v in by.items() if v])
    def health(self): pl = self.plan(); return dict(day=pl.get("day"), up=pl.get("up"), go=pl.get("go"), end=pl.get("end"), n=pl.get("n"), found=pl.get("found"), rows=[[r["s"], r["k"]] for r in pl.get("rows", [])[:4]], open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()[0]), off=self.off())
