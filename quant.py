"""Option mathematics (Black-Scholes-Merton) and account statistics. Pure functions, no I/O.
Units: theta and charm per calendar day; vega, vomma, vanna per 1 IV point; rho per 1% rate."""
import math, random
R = 0.065   # assumed risk-free rate, annual
N = lambda x: .5 * (1 + math.erf(x / math.sqrt(2)))
n = lambda x: math.exp(-x * x / 2) / math.sqrt(2 * math.pi)

def price(S, K, T, v, kind, r=R):
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T); D = math.exp(-r * T)
    return S * N(d1) - K * D * N(d2) if kind == "ce" else K * D * N(-d2) - S * N(-d1)
def greeks(S, K, T, v, kind, r=R):
    q = math.sqrt(T); d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * q); d2 = d1 - v * q; D = math.exp(-r * T); c = kind == "ce"; s = 1 if c else -1
    vega = S * n(d1) * q
    return dict(delta=N(d1) if c else N(d1) - 1, gamma=n(d1) / (S * v * q), theta=(-S * n(d1) * v / (2 * q) - s * r * K * D * N(s * d2)) / 365, vega=vega / 100, rho=s * K * T * D * N(s * d2) / 100,
        vanna=-n(d1) * d2 / v / 100, vomma=vega * d1 * d2 / v / 1e4, charm=-n(d1) * (2 * r * T - d2 * v * q) / (2 * T * v * q) / 365)
def iv(p, S, K, T, kind, r=R):
    """Implied volatility by bisection; None when the price cannot come from any volatility."""
    a, b = .01, 3.0
    if T <= 0 or not price(S, K, T, a, kind, r) <= p <= price(S, K, T, b, kind, r): return None
    for _ in range(60):
        m = (a + b) / 2
        if price(S, K, T, m, kind, r) < p: a = m
        else: b = m
    return (a + b) / 2
def spread(legs, S, T, net, lot):
    """legs [(sign, strike, kind, price)]; T in years, one value or one per leg. Rupee Greeks, and profit odds and break-evens at the nearest expiry."""
    Ts = T if isinstance(T, list) else [T] * len(legs); T = min(Ts); V = [iv(p, S, K, t, k) for (_, K, k, p), t in zip(legs, Ts)]
    if None in V: return None
    G = {}
    for (g, K, k, _), v, t in zip(legs, V, Ts):
        for a, b in greeks(S, K, t, v, k).items(): G[a] = G.get(a, 0) + g * b * lot
    v = min(zip(V, legs), key=lambda x: abs(x[1][1] - S))[0]; sd = v * math.sqrt(T); m = math.log(S) + (R - v * v / 2) * T
    val = lambda x, K, k, u, t: price(x, K, t - T, u, k) if t - T > 1e-6 else max(0, (x - K) if k == "ce" else (K - x))
    pay = lambda x: sum(g * val(x, K, k, u, t) for (g, K, k, _), u, t in zip(legs, V, Ts)) - net
    pop, be, last, M = 0, [], None, 1200; cdf = lambda x: N((math.log(x) - m) / sd); x0 = S * math.exp(-5 * sd)
    for i in range(1, M + 1):
        x1 = S * math.exp(-5 * sd + 10 * sd * i / M); y = pay((x0 + x1) / 2)
        if y > 0: pop += cdf(x1) - cdf(x0)
        if last is not None and (y > 0) != (last > 0): be.append(round(x0))
        last, x0 = y, x1
    return dict(iv=round(v * 100, 1), pop=round(100 * pop), be=be, move=round(S * sd), **{k: round(x, 4) for k, x in G.items()})

def stats(pnl, capital, seed=1):
    """Figures for a list of closed-trade results in rupees, oldest first."""
    k = len(pnl)
    if k < 2: return None
    m = sum(pnl) / k; sd = math.sqrt(sum((x - m) ** 2 for x in pnl) / (k - 1)); lo = math.sqrt(sum(min(0, x) ** 2 for x in pnl) / k); l = [x for x in pnl if x < 0]; w = [x for x in pnl if x > 0]
    def dd(x):
        e = pk = d = 0
        for v in x: e += v; pk = max(pk, e); d = max(d, pk - e)
        return d
    rnd = random.Random(seed); mc = sorted(dd([rnd.choice(pnl) for _ in range(k)]) for _ in range(500)) if k >= 10 else None
    return dict(n=k, avg=m, sd=sd, sharpe=round(m / sd, 2) if sd else None, sortino=round(m / lo, 2) if lo else None, t=round(m / sd * math.sqrt(k), 1) if sd else None, dd=dd(pnl), dd_pct=round(100 * dd(pnl) / capital, 1),
        rr=round((sum(w) / len(w)) / (-sum(l) / len(l)), 2) if w and l else None, mc95=mc[474] if mc else None)
