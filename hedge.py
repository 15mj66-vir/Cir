"""Hedging mathematics of the owner's master class (228-page file, 26 Dec 2026), one function per formula, no network and no orders.
A leg is a dict: q (signed lots, + bought), cp (1 call, -1 put, 0 future), K, p (price paid), T (years left), v (volatility). Prices are per unit; rupees = points x lot.
Every option is priced again in full when price, volatility or time changes (page 87): no result here rests on Delta alone. Every worked example of the file is a test in tests/test_hedge.py."""
import math
import numpy as np
R = .06; SQ = math.sqrt
cdf = lambda x: .5 * math.erfc(-x / SQ(2)); pdf = lambda x: math.exp(-x * x / 2) / SQ(2 * math.pi)
def z_of(p):
    a, b = -9., 9.
    for _ in range(70): m = (a + b) / 2; a, b = (m, b) if cdf(m) < p else (a, m)
    return (a + b) / 2
# ---------- pages 128-131: premium and the pricing model ----------
def intrinsic(S, K, cp): return max(0., (S - K) * cp)
def split(p, S, K, cp): i = intrinsic(S, K, cp); return i, p - i                                    # intrinsic value, time value
def d12(S, K, T, v, r=R, q=0.): a = v * SQ(T); d = (math.log(S / K) + (r - q + v * v / 2) * T) / a; return d, d - a
def price(S, K, T, v, cp, r=R, q=0.):
    if T <= 1e-9 or v <= 0: return intrinsic(S, K, cp)
    a, b = d12(S, K, T, v, r, q); return cp * (S * math.exp(-q * T) * cdf(cp * a) - K * math.exp(-r * T) * cdf(cp * b))
def greeks(S, K, T, v, cp, r=R, q=0.):
    """Delta, Gamma, Theta a day, Vega and Rho a point, and the second-order ones: Vanna, Vomma, Charm, Speed, Colour."""
    T = max(T, 1e-6); a, b = d12(S, K, T, v, r, q); s = v * SQ(T); n = pdf(a); Dq, Dr = math.exp(-q * T), math.exp(-r * T); g = Dq * n / (S * s)
    return dict(delta=cp * Dq * cdf(cp * a), gamma=g, theta=(-S * Dq * n * v / (2 * SQ(T)) - cp * r * K * Dr * cdf(cp * b) + cp * q * S * Dq * cdf(cp * a)) / 365, vega=S * Dq * n * SQ(T) / 100, rho=cp * K * T * Dr * cdf(cp * b) / 100,
                vanna=-Dq * n * b / v / 100, vomma=S * Dq * n * SQ(T) * a * b / v / 1e4, charm=(cp * q * Dq * cdf(cp * a) - Dq * n * (2 * (r - q) * T - b * s) / (2 * T * s)) / 365, speed=-g / S * (a / s + 1), colour=Dq * n / (2 * S * T * s) * (2 * q * T + 1 + a * (2 * (r - q) * T - b * s) / s) / 365)
def iv(p, S, K, T, cp, r=R, q=0.):
    if not p or p <= intrinsic(S * math.exp(-q * T), K * math.exp(-r * T), cp) + 1e-6: return None
    a, b = .005, 4.
    for _ in range(60): m = (a + b) / 2; a, b = (a, m) if price(S, K, T, m, cp, r, q) > p else (m, b)
    return m if .01 < m < 3.9 else None
def carry(S, F, T, r=R): return r - math.log(F / S) / max(T, 1e-6)                                       # the dividend yield that the futures price implies
# ---------- pages 126-127, 86-87: position value ----------
def leg(q, cp, K, p, T=0., v=.15): return dict(q=q, cp=cp, K=float(K), p=float(p), T=T, v=v)
def val(l, S, dv=0., dt=0., r=R, q=0., skew=0., S0=None):
    """One leg after a change. dv in volatility (0.05 = five points), dt in years, skew: extra volatility for each 1% that the strike lies below today's price (and less above)."""
    T = max(l["T"] - dt, 0.)
    if not l["cp"]: return S * math.exp((r - q) * T)
    v = max(.02, l["v"] + dv + (skew * 100 * (1 - l["K"] / S0) if skew and S0 else 0)); return price(S, l["K"], T, v, l["cp"], r, q)
def pnl(L, S, lot=1, **k): return sum(l["q"] * (val(l, S, **k) - l["p"]) for l in L) * lot              # sum of signed quantity x (new price - price paid)
def net(L): return -sum(l["q"] * l["p"] for l in L if l["cp"])                                           # + credit, - debit, per unit
def near_T(L): return min([l["T"] for l in L if l["cp"]] or [0.])
# ---------- pages 47-50, 101-105: Greeks of the whole position ----------
def book(L, S, lot=1, r=R, q=0.):
    G = {}
    for l in L:
        g = greeks(S, l["K"], l["T"], l["v"], l["cp"], r, q) if l["cp"] else dict(delta=1.)
        for k, x in g.items(): G[k] = G.get(k, 0.) + l["q"] * x * lot
    for k in ("delta", "gamma", "theta", "vega", "rho", "vanna", "vomma", "charm", "speed", "colour"): G.setdefault(k, 0.)
    return G
def rupees(G, S):
    """Page 45: Greeks of two indices may be added only in one unit. Rupees for a 1% move, the extra from Gamma, a day, one point of volatility."""
    return dict(d1=G["delta"] * S * .01, g1=.5 * G["gamma"] * (S * .01) ** 2, day=G["theta"], v1=G["vega"])
# ---------- payoff, break-even, chance ----------
def profile(L, S, lot, fee=0., moves=None, v=None, r=R, q=0., n=81):
    """Result at the nearest expiry, later legs priced by the model (page 108-111). moves: past percentage moves of the same length in the same market state; without them the chance comes from volatility."""
    T = near_T(L); ks = sorted({l["K"] for l in L if l["cp"]}); f = lambda s: pnl(L, s, lot, dt=T, r=r, q=q) - fee; up = sum(l["q"] for l in L if l["cp"] >= 0); dn = sum(l["q"] for l in L if not l["cp"]) - sum(l["q"] for l in L if l["cp"] < 0)
    v = v or max([l["v"] for l in L if l["cp"]] or [.15]); sd = v * SQ(max(T, 1e-6)); w = max(4 * sd, .06); g = np.unique(np.r_[np.linspace(S * (1 - w), S * (1 + w), 401), ks, S * .4, S * .7, S * 1.4, S * 2, .01]); y = np.array([f(x) for x in g])
    uL, uG = up < -1e-9, up > 1e-9; i = np.where((y[:-1] > 0) != (y[1:] > 0))[0]; be = [round(float(g[j] - y[j] * (g[j + 1] - g[j]) / (y[j + 1] - y[j])), 1) for j in i]
    if moves is not None and len(moves) > 20: Y = np.interp(S * (1 + np.asarray(moves)), g, y)
    else: z = np.array([z_of((k + .5) / 400) for k in range(400)]) if not hasattr(profile, "z") else profile.z; profile.z = z; Y = np.interp(S * np.exp((r - q - v * v / 2) * T + sd * z), g, y)
    gx = np.linspace(S * (1 - max(3 * sd, .03)), S * (1 + max(3 * sd, .03)), n); return dict(net=round(net(L) * lot, 2), ml=None if uL else round(-float(y.min()), 2), mg=None if uG else round(float(y.max()), 2), uL=bool(uL), uG=bool(uG), be=be, pop=round(100 * float((Y > 0).mean()), 1), ev=round(float(Y.mean()), 1), bad=round(float(np.quantile(Y, .05)), 1), curve=[[round(float(a)), round(float(b))] for a, b in zip(gx, np.interp(gx, g, y))])
# ---------- pages 107-124, 146-151, 195-211: the strategies ----------
STRAT = dict(  # name, view, page, legs (q, cp, strike place in units of the wing, 0 near / 1 far expiry); a place x means ATM + x wings, "s" is the distance of the sold leg
    bull_call=("Bull Call Spread", "up", "120-124, 211", [(1, 1, 0, 0), (-1, 1, "w", 0)]), bear_put=("Bear Put Spread", "down", "210", [(1, -1, 0, 0), (-1, -1, "-w", 0)]),
    bull_put=("Bull Put Spread", "up", "118-119, 150", [(-1, -1, "-s", 0), (1, -1, "-s-w", 0)]), bear_call=("Bear Call Spread", "down", "163-186, 203-205", [(-1, 1, "s", 0), (1, 1, "s+w", 0)]),
    condor=("Iron Condor", "range", "114-117, 149, 209", [(-1, 1, "s", 0), (1, 1, "s+w", 0), (-1, -1, "-s", 0), (1, -1, "-s-w", 0)]), fly=("Iron Butterfly", "range", "112-114, 207", [(-1, 1, 0, 0), (-1, -1, 0, 0), (1, 1, "w", 0), (1, -1, "-w", 0)]),
    calendar=("Calendar Spread", "range", "110-112, 196, 208", [(-1, 1, 0, 0), (1, 1, 0, 1)]), diagonal=("Diagonal Spread", "up", "108-109, 147, 196", [(-1, 1, "s", 0), (1, 1, 0, 1)]),
    straddle=("Long Straddle", "big", "95-97, 147", [(1, 1, 0, 0), (1, -1, 0, 0)]), strangle=("Long Strangle", "big", "95", [(1, 1, "s", 0), (1, -1, "-s", 0)]), rev_condor=("Reverse Iron Condor", "big", "115 (उल्टा)", [(1, 1, "s", 0), (-1, 1, "s+w", 0), (1, -1, "-s", 0), (-1, -1, "-s-w", 0)]),
    prot_put=("Protective Put (Future + PUT)", "up", "107, 147, 199-202", [(1, 0, 0, 0), (1, -1, 0, 0)]), prot_call=("Protective Call (Future बिक्री + CALL)", "down", "198-199", [(-1, 0, 0, 0), (1, 1, 0, 0)]),
    covered=("Covered Call", "up", "200-201", [(1, 0, 0, 0), (-1, 1, "s", 0)]), collar=("Collar", "up", "105-107, 200", [(1, 0, 0, 0), (1, -1, "-w", 0), (-1, 1, "w", 0)]), collar_dn=("Collar, नीचे की दिशा", "down", "105-107 (उल्टा)", [(-1, 0, 0, 0), (1, 1, "w", 0), (-1, -1, "-w", 0)]))
VIEW = dict(up="ऊपर", down="नीचे", range="दायरे में", big="बड़ी चाल, दिशा नहीं पता")
def places(code, s, w): return [(q, cp, 0. if x == 0 else eval_place(x, s, w), far) for q, cp, x, far in STRAT[code][3]]
def eval_place(x, s, w): return dict(w=w, s=s).get(x) or {"-w": -w, "-s": -s, "s+w": s + w, "-s-w": -s - w}[x]
# ---------- pages 152-160: how much hedge ----------
def lots(x, lot): return int(math.copysign(math.floor(abs(x) / lot + .5), x)) if lot else 0
def delta_hedge(D, lot):
    """Futures that bring Delta to zero, in whole lots, and what stays over (page 98-99: +30 needs +30, one lot of 65 leaves +35, so half a lot is left alone)."""
    n = lots(-D, lot); left = D + n * lot; return dict(units=-D, lots=n, left=left, ways=["Future के पूरे लॉट" if n else "Future का एक लॉट ज़रूरत से बड़ा है", "दूसरी strike का option", "सौदे का आकार घटाना"])
def units(have, one): return -have / one if one else None                                                # Gamma -0.08 against +0.04 needs 2; Vega -1500 against +300 needs 5
def neutral(D, G, V, a, b):
    """Two options and futures that bring Delta, Gamma and Vega to zero together (Level 4, topic 3)."""
    M = np.array([[a["gamma"], b["gamma"]], [a["vega"], b["vega"]]]); 
    if abs(np.linalg.det(M)) < 1e-14: return None
    x, y = np.linalg.solve(M, [-G, -V]); return dict(a=float(x), b=float(y), fut=float(-(D + x * a["delta"] + y * b["delta"])))
# ---------- pages 183, 160-162: time decay ----------
def decay_flat(p, th, d): return max(0., p + th * d)                                                       # the file's own simple table
def decay(S, K, T, v, cp, days, r=R, q=0.): return [price(S, K, max(T - d / 365, 0), v, cp, r, q) for d in days]
def stage(dte):
    """Pages 178-180: four stages of a monthly hedge."""
    return (1, "शुरुआती हेज", "Trend और IV देखें; credit या calendar spread; Delta और Vega की शुरुआती सीमा") if dte > 20 else (2, "सौदे की देखरेख", "Theta, OI और strike के बदलाव, Delta का खिसकना") if dte > 10 else (3, "Gamma का जोखिम", "Delta तेज़ी से बदलता है: हेज ठीक करें, आकार घटाएँ") if dte > 4 else (4, "Expiry का जोखिम", "अचानक चाल, कम ख़रीदार-बेचने वाले; तय नियम से बाहर निकलें")
# ---------- pages 83-84, 142-144, 71-76, 58-66: costs, size and limits ----------
def after_cost(gross, *c): return gross - sum(c)
def slippage(pts, legs, lot): return pts * legs * lot
def charges(L, lot, sides=2):
    """Brokerage with GST and the exchange and tax part, for entry and exit of every leg, rupees."""
    return sum(23.6 * sides + (.0009 * l["p"] * lot * abs(l["q"]) if not l["cp"] else (.0015 + .0007) * l["p"] * lot * abs(l["q"])) for l in L)
def size(capital, pct, loss, cost, n=1):
    b = capital * pct / 100; one = loss + cost; return dict(budget=b, total=one * n, used=100 * one * n / b if b else None, ok=one * n <= b, most=int(b // one) if one > 0 else 0)
LEVELS = [(.25, "छोटा"), (.5, "सामान्य: आपकी पक्की सीमा"), (.75, "ऊँचा: सिर्फ़ जानकारी, बंद"), (1., "विशेष: सिर्फ़ जानकारी, बंद"), (1.5, "दिन की आपात सीमा: नए सौदे बंद")]
def emergency(day_pnl, capital, pct=1.5):
    """Pages 56-59: what happens at the emergency line. It is a trigger, not a promise: a gap can pass it."""
    u = -day_pnl / (capital * pct / 100) if day_pnl < 0 else 0.; return dict(used=round(100 * u), level=2 if u >= 1 else 1 if u >= .7 else 0, do=["नए सौदे बंद", "खुले सौदों की तुरंत जाँच", "हेज और stop की जाँच", "घटाएँ या बंद करें", "Kill Switch", "आपको सूचना"] if u >= 1 else ["नए सौदे से पहले जाँच", "आकार घटाएँ"] if u >= .7 else [])
# ---------- pages 36-44: correlation and the cross hedge ----------
def corr(x, y): x, y = np.asarray(x, float), np.asarray(y, float); s = x.std() * y.std(); return float(((x - x.mean()) * (y - y.mean())).mean() / s) if s > 0 else 0.
def beta(rho, sy, sx): return rho * sy / sx                                                                # 0.75 x 1.5 / 1 = 1.125
def corr_watch(x, y):
    c = {n: corr(x[-n:], y[-n:]) for n in (20, 60, 120)}; b = c[20] < .3 or c[120] - c[20] > .3; return dict(c, broken=bool(b))
def hedge_ratio(En, Eb): return -En / Eb if Eb else None                                                   # H* = -E_N / E_B
def min_var(rs, rf, Vs=1., Vf=1.):
    """Level 4, topic 2: the futures value that leaves the least variance, and how much variance goes (page 14)."""
    b = float(np.cov(rs, rf)[0, 1] / np.var(rf, ddof=1)); return dict(h=b * Vs / Vf, he=effect(np.asarray(rs), np.asarray(rs) - b * np.asarray(rf)))
def effect(raw, hedged): a, b = float(np.var(raw)), float(np.var(hedged)); return 1 - b / a if a > 0 else 0.
def effect_var(a, b): return 1 - b / a                                                                     # 1 - 40 / 100 = 60%
# ---------- pages 29-34: value at risk ----------
def var_es(sd, conf=.95): z = 1.645 if conf == .95 else z_of(conf); return z * sd, pdf(z) / (1 - conf) * sd
def hist_var(P, conf=.95): P = np.sort(np.asarray(P, float)); k = max(1, int(math.floor(len(P) * (1 - conf)))); return -float(P[k - 1]), -float(P[:k].mean())
# ---------- pages 26-30: Monte Carlo of two indices, every option priced again ----------
def two(n, sn, sb, rho, seed=7, df=0, jump=0., js=.03):
    """Joint returns: normal, or with fat tails (df) and jumps, as the file asks of a real system."""
    g = np.random.default_rng(seed); a, b = g.standard_normal((2, n)); b = rho * a + SQ(1 - rho * rho) * b
    if df: k = np.sqrt((df - 2) / g.chisquare(df, n)); a, b = a * k, b * k
    a, b = a * sn, b * sb
    if jump: j = (g.random(n) < jump) * g.normal(-js / 2, js, n); a, b = a + j, b + 1.2 * j
    return a, b
def table(L, S, lot, days, m, dvs, r=R, q=0.):
    """P&L of one position on a grid of moves and volatility changes, so that thousands of cases need no loop."""
    return np.array([[pnl(L, S * (1 + x), lot, dv=d, dt=days / 365, r=r, q=q) for x in m] for d in dvs])
def monte(books, n=10000, days=5, rho=.75, seed=7, df=5, jump=.02, shock=.6):
    """books: [dict(L, S, lot, sd (daily move), q)], at most two. Volatility rises when price falls (shock points for each 1%)."""
    sn = books[0]["sd"] * SQ(days); sb = (books[1]["sd"] if len(books) > 1 else books[0]["sd"]) * SQ(days); X = two(n, sn, sb, rho, seed, df, jump * days / 5); m = np.linspace(-.25, .25, 101); dvs = np.linspace(-.08, .3, 20); tot = np.zeros(n)
    for b, x in zip(books, X):
        Z = table(b["L"], b["S"], b["lot"], days, m, dvs, q=b.get("q", 0.)); x = np.clip(x, -.249, .249); d = np.clip(-shock * x, -.08, .299); i = np.floor((x + .25) / .005).astype(int); j = np.floor((d + .08) / .02).astype(int); u, w = (x + .25) / .005 - i, (d + .08) / .02 - j; j2 = np.minimum(j + 1, 19); tot += (1 - w) * ((1 - u) * Z[j, i] + u * Z[j, i + 1]) + w * ((1 - u) * Z[j2, i] + u * Z[j2, i + 1])
    v, e = hist_var(tot); return dict(best=float(tot.max()), mid=float(np.median(tot)), p5=float(np.quantile(tot, .05)), p1=float(np.quantile(tot, .01)), lose=100 * float((tot < 0).mean()), var=v, es=e, mean=float(tot.mean()), err=float(tot.std() / SQ(n)), n=n)
# ---------- pages 21-25: skew and the surface ----------
def skew(iv_put, iv_call): return iv_put - iv_call
def surface(L, S, lot, r=R, q=0.):
    """Three separate volatility risks: all strikes together, steeper skew, and near months rising more than far ones."""
    b = pnl(L, S, lot, r=r, q=q); term = sum(l["q"] * (val(l, S, dv=.05 * SQ(min(1., .08 / max(l["T"], .02))) if l["cp"] else 0, r=r, q=q) - val(l, S, r=r, q=q)) for l in L) * lot; return dict(par=pnl(L, S, lot, dv=.05, r=r, q=q) - b, skew=pnl(L, S, lot, skew=.005, S0=S, r=r, q=q) - b, term=term)
# ---------- pages 85-90, 15-17, 142: stress ----------
def exit_cost(L, lot, k=1.): return sum(abs(l["q"]) * max(.5, .01 * l["p"]) * lot * k for l in L)
def stress(books, capital, cap, gap=.02):
    """Tests A to G of page 16 with the 1, 2 and 3% moves of page 142. books: [dict(n, L, S, lot, q, beta)]; beta is the move of this index for 1% of NIFTY."""
    base = [pnl(b["L"], b["S"], b["lot"], q=b.get("q", 0.)) for b in books]; bn = [b["n"] != "NIFTY" for b in books]
    def run(nm, mv, dv=0., liq=1., days=0.):
        g = sum(pnl(b["L"], b["S"] * (1 + m), b["lot"], dv=dv, dt=days / 365, q=b.get("q", 0.)) - z for b, m, z in zip(books, mv, base)); x = sum(exit_cost(b["L"], b["lot"], liq) for b in books); return dict(n=nm, gross=round(g), exit=round(x), net=round(g - x), left=round(capital + g - x), ok=g - x >= -cap)
    be = lambda m: [m * (b.get("beta") or 1.2) if k else m for b, k in zip(books, bn)]; two_ = lambda a, b: [b if k else a for k in bn]; O = [run("A: NIFTY +1%, BANK NIFTY +2%", two_(.01, .02)), run("B: NIFTY −1%, BANK NIFTY −2%", two_(-.01, -.02)), run("C: IV +5 अंक", two_(0, 0), .05), run("D: IV +10 अंक", two_(0, 0), .10), run("E: मेल टूटा, NIFTY स्थिर, BANK NIFTY −2%", two_(0, -.02), .03), run(f"F: रात का gap +{gap:.0%}", be(gap), .02, 1.5, 1), run(f"F: रात का gap −{gap:.0%}", be(-gap), .05, 1.5, 1), run("G: ख़रीदार-बेचने वाले गायब", two_(0, 0), .02, 4.)]
    O += [run(f"{'+' if m > 0 else '−'}{abs(m):.0%} दोनों साथ", be(m), 0. if m > 0 else .02) for m in (-.03, -.02, .02, .03)]; w = min(O, key=lambda r: r["net"]); return dict(rows=O, worst=w["net"], name=w["n"], ok=all(r["ok"] for r in O))
# ---------- pages 91-94: margin ----------
def margin(L, S, lot, r=R, q=0., scan=.0932, vs=.04, elm=.02):
    """An estimate in the manner of SPAN: the worst of sixteen price and volatility cases, extreme-loss margin on every sold leg, less option value. The broker's calculator is the real answer."""
    b = pnl(L, S, lot, r=r, q=q); W = [pnl(L, S * (1 + scan * k / 3), lot, dv=d, dt=1 / 365, r=r, q=q) - b for k in (-3, -2, -1, 0, 1, 2, 3) for d in (vs, -vs)] + [.35 * (pnl(L, S * (1 + 2 * scan * k), lot, r=r, q=q) - b) for k in (-1, 1)]; sp = max(0., -min(W)); sold = sum(-l["q"] for l in L if l["q"] < 0 or not l["cp"] and l["q"] > 0) if any(l["cp"] == 0 for l in L) else sum(-l["q"] for l in L if l["q"] < 0); el = elm * S * lot * abs(sold); pr = max(0., -net(L) * lot); tot = sp + el + pr
    if all(l["cp"] for l in L) and sum(l["q"] for l in L if l["cp"] > 0) >= 0: tot = min(tot, 1.15 * max(-pnl(L, s, lot, dt=near_T(L), r=r, q=q) for s in [.01, S * .5, S, S * 1.5, S * 3] + [l["K"] for l in L]) + 500)          # a spread whose loss is fixed never needs more than that loss
    return dict(span=round(sp), elm=round(el), premium=round(pr), total=round(tot))
# ---------- pages 19-20: when to act ----------
def triggers(x):
    """The eight lines of page 18-19. x holds what is measured now; a missing number is not judged."""
    g = lambda k: x.get(k); T = [("Delta बढ़ा", g("d1") is not None and abs(g("d1")) > g("band"), "हेज दोबारा गिनें"), ("Gamma बहुत नकारात्मक", g("g1") is not None and g("g1") < -.35 * g("cap"), "जोखिम घटाएँ या Gamma ख़रीदें"), ("Vega बहुत नकारात्मक", g("v1") is not None and 5 * g("v1") < -.6 * g("cap"), "Volatility का stress test"), ("Theta कमज़ोर", bool(g("sells")) and (g("day") or 0) <= 0, "strategy पर दोबारा सोचें"), ("मेल टूटा", bool(g("broken")), "Cross-hedge दोबारा गिनें"), ("Margin ज़्यादा लगा", (g("mgn") or 0) > .6, "सौदे घटाने पर विचार"), ("ख़रीदार-बेचने वाले कम", (g("spread") or 0) > .06, "नया सौदा बंद"), ("आपात सीमा पास", (g("used") or 0) >= 70, "तुरंत जोखिम घटाएँ")]
    return [dict(n=n, on=bool(o), do=d) for n, o, d in T]
def band(S, gamma, cost=1.5e-4, risk=1e-6):
    """Level 4, topic 10 (Whalley and Wilmott): Delta may drift this far before a hedge is worth its cost."""
    return (1.5 * cost * S * gamma * gamma / risk) ** (1 / 3)
# ---------- pages 95-97: gamma scalping ----------
def scalp(gamma, S, rv, iv_, days=1, cost=0.): return .5 * gamma * S * S * (rv * rv - iv_ * iv_) * days / 252 - cost
def day_even(theta, gamma): return SQ(-2 * theta / gamma) if theta * gamma < 0 else None                      # points a day at which Gamma pays for Theta
# ---------- Level 4, pages 1-4: the twelve topics that the file only names ----------
def optimise(C, mu=None, cap=.4, n=4000):
    """Topic 1: weights with the least variance (or the best return for its risk), no selling, no name above cap. Projected gradient."""
    C = np.asarray(C, float); k = len(C); w = np.ones(k) / k; m = np.zeros(k) if mu is None else np.asarray(mu, float); cap = max(cap, 1 / k); st = .5 / np.linalg.eigvalsh(C)[-1]
    for _ in range(n):
        y = w - st * (C @ w - m); a, b = y.min() - 1, y.max()
        for _ in range(50): t = (a + b) / 2; a, b = (t, b) if np.clip(y - t, 0, cap).sum() > 1 else (a, t)
        w = np.clip(y - t, 0, cap)
    return w
def heston(S, K, T, cp, v0, kap, th, xi, rho, r=R, q=0., N=4000):
    """Topic 4: price when volatility itself moves (characteristic function in the stable form)."""
    a = (np.arange(N) + .5) * math.pi / 2 / N; u = .5 * np.tan(a); x = math.log(S / K) + (r - q) * T
    def phi(z): d = np.sqrt((rho * xi * 1j * z - kap) ** 2 + xi * xi * (1j * z + z * z)); g = (kap - rho * xi * 1j * z - d) / (kap - rho * xi * 1j * z + d); e = np.exp(-d * T); return np.exp(1j * z * x + kap * th / xi ** 2 * ((kap - rho * xi * 1j * z - d) * T - 2 * np.log((1 - g * e) / (1 - g))) + v0 / xi ** 2 * (kap - rho * xi * 1j * z - d) * (1 - e) / (1 - g * e))
    m = K * math.exp(-r * T) / math.pi * float(np.sum(np.nan_to_num(np.real(phi(u - .5j)))) * 2 * math.pi / 2 / N); c = S * math.exp(-q * T) - m; return c if cp > 0 else c - S * math.exp(-q * T) + K * math.exp(-r * T)
def vol_edge(iv_, rv, vega, theta=0.): return dict(gap=100 * (iv_ - rv), side="बेचने वाले के पक्ष में" if iv_ > 1.1 * rv else "ख़रीदने वाले के पक्ष में" if iv_ < .95 * rv else "बराबर", worth=abs(iv_ - rv) * 100 * vega)       # topic 5
def implied_corr(ix, w, s): w, s = np.asarray(w, float), np.asarray(s, float); a = float((w * w * s * s).sum()); b = float((w * s).sum()) ** 2 - a; return (ix * ix - a) / b if b > 0 else None             # topic 6: dispersion
def tail(S, K, p, lot, value, drop=.1): u = math.ceil(value / (S * lot)); c = p * lot * u; gain = max(0., K - S * (1 - drop)) * lot * u - c; return dict(lots=u, cost=c, pct=100 * c / value, loss0=-drop * value, loss1=-drop * value + gain)          # topic 9
def recover(asked, filled):
    """Topics 11, 12 and page 81: legs that did not fill. Buys go first; a sale without its hedge is never left open."""
    miss = [i for i, (a, f) in enumerate(zip(asked, filled)) if abs(f) < abs(a)]; bare = sum(-f for f in filled if f < 0) > sum(f for f in filled if f > 0); return dict(ok=not miss, miss=miss, block=bool(miss), do=[] if not miss else ["नए सौदे बंद", "बिका हुआ हिस्सा तुरंत वापस ख़रीदें" if bare else "बचा हुआ हिस्सा limit भाव पर दोबारा भेजें", "30 सेकंड में न भरे तो पूरा सौदा बंद", "आपको सूचना"])
def order_of(L): return sorted(range(len(L)), key=lambda i: -L[i]["q"])                                      # bought legs before sold legs
def wide(bid, ask): m = (bid + ask) / 2; return (ask - bid) / m if m > 0 else 9.
