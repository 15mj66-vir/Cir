"""The mathematics of the micro engines: order-book flow from successive looks, and the statistical models. Pure functions on numbers; each is tested in tests/test_micro.py."""
import math
import numpy as np
TINY = 1e-12
def ncdf(x): return .5 * (1 + math.erf(x / 2 ** .5))
def tanh(x): return float(np.tanh(np.nan_to_num(x)))
# ---------- one share's order book ----------
def imbalance(b, a): return (b - a) / (b + a) if b + a > 0 else 0.
def microprice(x): b, a = x["bq"][0], x["aq"][0]; return (x["ap"][0] * b + x["bp"][0] * a) / (b + a)
def mid(x): return (x["bp"][0] + x["ap"][0]) / 2
def ofi(p, x, lv=1):
    """Order-flow imbalance between two looks (Cont, Kukanov, Stoikov), summed over the first lv levels."""
    s = 0.
    for k in range(lv):
        if x["bp"][k] >= p["bp"][k]: s += x["bq"][k]
        if x["bp"][k] <= p["bp"][k]: s -= p["bq"][k]
        if x["ap"][k] <= p["ap"][k]: s -= x["aq"][k]
        if x["ap"][k] >= p["ap"][k]: s += p["aq"][k]
    return s
def change(p, x):
    """Quantity that joined and left at prices visible in both looks. Trades are taken out of what left, so the rest is cancelled or moved. An estimate: single orders are not in the feed."""
    add = [0., 0.]; out = [0., 0.]
    for i, (P, Q) in enumerate((("bp", "bq"), ("ap", "aq"))):
        a, b = dict(zip(p[P], p[Q])), dict(zip(x[P], x[Q]))
        lo = max(min(a), min(b)) if i == 0 else None; hi = min(max(a), max(b)) if i == 1 else None
        for z in set(a) | set(b):
            if z <= 0 or i == 0 and z < lo or i == 1 and z > hi: continue
            d = b.get(z, 0) - a.get(z, 0)
            if d > 0: add[i] += d
            else: out[i] -= d
    dv = max(0., x["vol"] - p["vol"]); return add, out, dv, max(0., sum(out) - dv)
def flow(B, need=8):
    """All order-book numbers of one share from its looks. None with fewer than `need`."""
    B = list(B)[-80:]
    if len(B) < need: return None
    n = len(B); M = np.array([mid(x) for x in B]); sp = np.array([x["ap"][0] - x["bp"][0] for x in B]); db, da = np.array([sum(x["bq"]) for x in B]), np.array([sum(x["aq"]) for x in B]); dep = db + da; dt = np.maximum(np.diff([x["t"] for x in B]), .1); D = max(float(np.median(dep)), 1.)
    I1 = np.array([imbalance(x["bq"][0], x["aq"][0]) for x in B]); I5 = np.array([imbalance(b, a) for b, a in zip(db, da)]); w = np.exp(-np.arange(5) / 2); IW = np.array([imbalance(float(np.dot(w, x["bq"])), float(np.dot(w, x["aq"]))) for x in B])
    o1, o5 = (np.array([ofi(p, x, k) for p, x in zip(B, B[1:])]) for k in (1, 5)); r = np.diff(M); C = [change(p, x) for p, x in zip(B, B[1:])]; add = np.array([c[0] for c in C]); out = np.array([c[1] for c in C]); dv = np.array([c[2] for c in C]); can = np.array([c[3] for c in C])
    sg = np.array([np.sign(x["px"] - mid(p)) or np.sign(x["px"] - p["px"]) for p, x in zip(B, B[1:])]); sv = sg * dv; V = max(dv.sum(), 1.); h = len(o5) // 2; tick = B[-1]["tick"] or .05; rk = r / tick
    y = o5 / D; lam = float(np.dot(y, rk) / max(np.dot(y, y), TINY)); e = rk - lam * y; r2 = float(1 - e.var() / rk.var()) if rk.var() > 0 else 0.; vy = sv / V; imp = float(np.dot(sv, rk) / max(np.dot(sv, sv), TINY)) * V if V > 1 else 0.
    drop = [i for i in range(1, n) if dep[i] < .6 * dep[i - 1]]; rec = []; lost = back = 0.
    for i in drop:
        k = next((j for j in range(i, n) if dep[j] >= .85 * dep[i - 1]), None); lost += dep[i - 1] - dep[i]; back += min(max(dep[i:min(n, i + 6)]) - dep[i], dep[i - 1] - dep[i]); rec.append((B[k]["t"] - B[i]["t"]) if k is not None else np.inf)
    run = 1
    while run < n and np.sign(I5[-run - 1]) == np.sign(I5[-1]) and I5[-1] != 0: run += 1
    flee = np.minimum(add[:-1].sum(1), can[1:]).sum() / max(add[:-1].sum(), 1) if len(add) > 1 else 0.
    side = 1 if sv.sum() > 0 else -1; hid = [max(0., dv[i] - max(0., (B[i]["aq"][0] if sg[i] > 0 else B[i]["bq"][0]))) for i in range(len(dv)) if abs(r[i]) < tick]; same = sum(1 for i in range(len(dv)) if abs(r[i]) < tick and dv[i] > 0)
    q = B[-1]; use = {1: "aq", -1: "bq"}; T = float(dt.sum()); eat = float((out[:, 1]).sum() / T), float((out[:, 0]).sum() / T); dep_t = [q["aq"][0] / max(eat[0], TINY), q["bq"][0] / max(eat[1], TINY)]
    fill, adv = [], []
    for i in range(max(0, n - 40), n - 4):                                                        # a small buy order resting at the best bid behind all that is there: did its turn come within the next looks, and where was the price afterwards
        need_ = B[i]["bq"][0]; got = 0.; k = None
        for j in range(i, min(n - 1, i + 8)):
            if B[j + 1]["bp"][0] < B[i]["bp"][0]: k = j + 1; break
            if sg[j] < 0 and B[j]["bp"][0] == B[i]["bp"][0]: got += dv[j]
            if got > need_: k = j + 1; break
        fill.append(k is not None)
        if k is not None: adv.append((M[min(n - 1, k + 4)] - B[i]["bp"][0]) / tick)
    z = (dv - dv.mean()) / (dv.std() + TINY); big = z > 2; swp = sum(1 for i in range(len(r)) if abs(r[i]) >= 2 * tick and dv[i] > dv.mean()); lay = 0
    for i in range(1, n - 1):
        for s in ("bq", "aq"):
            if sum(B[i][s][k] > 2 * max(B[i - 1][s][k], 1) for k in range(5)) >= 3 and sum(B[i + 1][s]) < .6 * sum(B[i][s]) and dv[i] < .1 * sum(B[i][s]): lay += 1
    c1, c2 = sv[:h].sum(), sv[h:].sum(); mv = float(r.sum() / tick); med = float(np.median(sp)); hf = np.diff(np.log(M)); noise = -float(np.mean(hf[1:] * hf[:-1])) if len(hf) > 2 else 0.
    return dict(n=n, t=q["t"], span=T, px=q["px"] or M[-1], mid=float(M[-1]), tick=tick, imb1=float(I1[-1]), imb=float(I5[-1]), imbw=float(IW[-1]), imba=float(I5.mean()), total=imbalance(q["tb"], q["ts"]), micro=float((microprice(q) - M[-1]) / max(sp[-1], TINY)), run=run, ofi1=float(o1.sum() / D), ofi=float(o5.sum() / D), acc=float((o5[h:].sum() - o5[:h].sum()) / D), lam=lam, r2=r2, imp=imp,
        delta=float(sv.sum() / V), d2=float((c2 - c1) / V), aggr=float((sg[dv > 0] > 0).mean()) if (dv > 0).any() else .5, mv=mv, vol=float(dv.sum()), burst=float(z[-3:].max()) if len(z) > 3 else 0., big=int(big.sum()), bigside=float(sv[big].sum() / max(dv[big].sum(), 1)), size=float(np.percentile(dv, 90) / max(np.median(dv), 1)), bigrow=int(max((sum(1 for _ in g) for g in np.split(big, np.where(~big)[0]) if g.any()), default=0)),
        arr=float(add.sum() / T), can=float(can.sum() / T), c2e=float(can.sum() / V), life=float(D / max(out.sum() / T, TINY)), flee=float(flee), t2q=float((dv > 0).sum() / max(((add.sum(1) + out.sum(1)) > 0).sum(), 1)), hid=float(sum(hid) / V), hidn=int(sum(x > 0 for x in hid)), same=same, moves=int(((np.array([x["bp"][0] for x in B[1:]]) != np.array([x["bp"][0] for x in B[:-1]]))).sum()),
        sp=float(sp[-1] / M[-1] * 1e4), spt=float(sp[-1] / tick), spr=float(sp[-1] / max(med, TINY)), dep=float(dep[-1]), depr=float(dep[-1] / D), bidr=float(db[-1] / max(np.median(db), 1)), askr=float(da[-1] / max(np.median(da), 1)), grad=float((sum(q["bq"][3:]) + sum(q["aq"][3:])) / max(q["bq"][0] + q["aq"][0], 1)), mig=float((np.dot(q["bq"], range(5)) / max(db[-1], 1)) - np.mean([np.dot(x["bq"], range(5)) / max(sum(x["bq"]), 1) for x in B])),
        shocks=len(drop), rec=float(back / lost) if lost > 0 else None, rect=float(np.median(rec)) if rec else None, ask_back=float(add[:, 1].sum() / max(out[:, 1].sum(), 1)), bid_back=float(add[:, 0].sum() / max(out[:, 0].sum(), 1)), upt=float(min(dep_t[0], 1e4)), dnt=float(min(dep_t[1], 1e4)), sweep=swp, layer=lay,
        fill=float(np.mean(fill)) if fill else None, adv=float(np.mean(adv)) if adv else None, wall=float(max(q["bq"]) / max(np.mean(q["bq"]), 1)), wallp=q["bp"][int(np.argmax(q["bq"]))], awall=float(max(q["aq"]) / max(np.mean(q["aq"]), 1)), awallp=q["ap"][int(np.argmax(q["aq"]))], vwap=100 * (M[-1] / q["vwap"] - 1) if q["vwap"] else 0., noise=noise, turn=q["vol"] * M[-1], dlv=q["dlv"], ic=q["ic"], depr_=float(dep[-1] * M[-1]))
def fragile(m): return float(np.clip(.35 * max(0, 1 - m["depr"]) + .25 * max(0, m["spr"] - 1) / 2 + .2 * (1 - (m["rec"] if m["rec"] is not None else 1)) + .2 * min(1, m["c2e"] / 5), 0, 1))
def absorb(m):
    """Heavy one-sided trading that does not move the price while the other side keeps coming back. +: sellers are being absorbed, -: buyers are."""
    if abs(m["delta"]) < .25 or m["mv"] * np.sign(m["delta"]) > 1: return 0.
    b = m["ask_back"] if m["delta"] > 0 else m["bid_back"]; return float(-np.sign(m["delta"]) * min(1, abs(m["delta"])) * min(1, b))
def engines(m):
    """The signed opinion of each engine about the next minutes. Their record against the later price decides how much each one counts."""
    f = fragile(m); return dict(imb=tanh(1.5 * m["imbw"]), micro=tanh(3 * m["micro"]), ofi=tanh(m["ofi"]), acc=tanh(m["acc"]), delta=tanh(1.5 * m["delta"]), total=tanh(2 * m["total"]), run=float(np.sign(m["imb"]) * min(1, m["run"] / 12)), absorb=absorb(m), queue=tanh(math.log(max(m["dnt"], .1) / max(m["upt"], .1)) / 2), big=m["bigside"] * min(1, m["big"] / 3), press=tanh(m["bidr"] - m["askr"]), vwap=tanh(m["vwap"] * 2), diverge=float(-np.sign(m["mv"]) * .5 if m["mv"] * m["delta"] < 0 else 0))
# ---------- statistics ----------
def hawkes(t, T):
    """Self-exciting event model on event times in minutes: base rate, branching ratio (share of events caused by earlier ones) and decay. Best of a grid by likelihood."""
    t = np.asarray(t, float); n = len(t)
    if n < 15: return None
    best = (-n * math.log(T / n) - n, n / T, 0., 1.)
    for b in (.1, .2, .4, .8, 1.6, 3.):
        A = np.zeros(n)
        for i in range(1, n): A[i] = math.exp(-b * (t[i] - t[i - 1])) * (1 + A[i - 1])
        for a in np.arange(.05, .96, .05):
            mu = n / T * (1 - a); L = float(np.log(mu + a * b * A).sum() - mu * T - a * (1 - np.exp(-b * (T - t))).sum())
            if L > best[0]: best = (L, mu, float(a), b)
    return dict(mu=best[1], n=best[2], b=best[3], gain=best[0] - (-n * math.log(T / n) - n))
def jumps(r):
    """Realized against bipower variation (Barndorff-Nielsen, Shephard): share of the day's movement that came from jumps, and its z."""
    r = np.asarray(r, float); n = len(r)
    if n < 30: return None
    rv = float((r * r).sum()); a = np.abs(r); bv = math.pi / 2 * n / (n - 1) * float((a[1:] * a[:-1]).sum()); tq = n * 1.7432 * n / (n - 2) * float(((a[2:] * a[1:-1] * a[:-2]) ** (4 / 3)).sum()); z = (1 - bv / max(rv, TINY)) / math.sqrt(.609 / n * max(1, tq / max(bv * bv, TINY))); return dict(rv=rv, share=max(0., 1 - bv / max(rv, TINY)), z=z, k=int(np.argmax(a)), big=float(r[np.argmax(a)]))
def garch(r):
    """GARCH(1,1) with the long variance fixed to the sample's, best of a grid. Returns next-day volatility and persistence."""
    r = np.asarray(r, float) - np.mean(r); v = r.var(); best = None
    for a in (.02, .04, .06, .08, .1, .13, .16, .2):
        for b in (.7, .75, .8, .84, .88, .9, .92, .94, .96):
            if a + b >= .999: continue
            h = v; L = 0.
            for x in r: L -= .5 * (math.log(h) + x * x / h); h = v * (1 - a - b) + a * x * x + b * h
            if best is None or L > best[0]: best = (L, a, b, h)
    return dict(a=best[1], b=best[2], next=math.sqrt(best[3]), long=math.sqrt(v), pers=best[1] + best[2])
def hmm(r, it=40):
    """Two hidden states with their own mean and spread (Baum-Welch). Returns the chance of the calm state now and each state's numbers. State 0 is the calm one."""
    r = np.asarray(r, float); n = len(r); s = r.std(); mu = np.array([r.mean(), r.mean()]); sd = np.array([.6 * s, 1.6 * s]); A = np.array([[.96, .04], [.08, .92]]); p = np.array([.6, .4])
    for _ in range(it):
        E = np.exp(-.5 * ((r[:, None] - mu) / sd) ** 2) / sd + 1e-300; a = np.zeros((n, 2)); c = np.zeros(n); b = np.ones((n, 2)); a[0] = p * E[0]; c[0] = a[0].sum(); a[0] /= c[0]
        for t in range(1, n): a[t] = (a[t - 1] @ A) * E[t]; c[t] = a[t].sum(); a[t] /= c[t]
        for t in range(n - 2, -1, -1): b[t] = A @ (E[t + 1] * b[t + 1]) / c[t + 1]
        g = a * b; g /= g.sum(1, keepdims=True); x = np.einsum("ti,ij,tj->ij", a[:-1], A, E[1:] * b[1:] / c[1:, None]); A = x / x.sum(1, keepdims=True); p = g[0]; w = g.sum(0); mu = (g * r[:, None]).sum(0) / w; sd = np.sqrt((g * (r[:, None] - mu) ** 2).sum(0) / w) + 1e-9
    k = int(np.argmin(sd)); return dict(calm=float(g[-1, k]), mu=(float(mu[k]), float(mu[1 - k])), sd=(float(sd[k]), float(sd[1 - k])), stay=(float(A[k, k]), float(A[1 - k, 1 - k])))
def kalman(p, q=.02):
    """Local level and slope of a log price. q: how quickly the fair value may move, relative to the noise. Returns fair value, slope a day and the gap in noise units."""
    y = np.log(np.asarray(p, float)); R = max(np.diff(y).var(), 1e-10); x = np.array([y[0], 0.]); P = np.eye(2) * R * 10; F = np.array([[1., 1.], [0., 1.]]); W = np.diag([q * R, q * R / 50]); s = 1.; e = 0.
    for z in y[1:]: x = F @ x; P = F @ P @ F.T + W; s = P[0, 0] + R; k = P[:, 0] / s; e = z - x[0]; x = x + k * e; P = P - np.outer(k, P[0])
    return dict(fair=float(math.exp(x[0])), slope=float(x[1]), gap=float((y[-1] - x[0]) / math.sqrt(R)), z=float(e / math.sqrt(s)))
def evt(r, u=.92):
    """Generalized Pareto tail of losses by probability-weighted moments. Returns the 99% and 99.9% one-day loss and the tail index."""
    x = -np.asarray(r, float); th = np.quantile(x, u); y = np.sort(x[x > th] - th); n = len(y)
    if n < 12: return None
    a0 = y.mean(); a1 = float((y * (1 - (np.arange(1, n + 1) - .35) / n)).mean()); xi = 2 - a0 / (a0 - 2 * a1); xi = float(np.clip(xi, -.4, .8)); be = 2 * a0 * a1 / (a0 - 2 * a1); z = n / len(x); f = lambda q: th + (be / xi * (((1 - q) / z) ** -xi - 1) if abs(xi) > 1e-6 else -be * math.log((1 - q) / z)); v = f(.99); return dict(v99=float(v), v999=float(f(.999)), es=float((v + be - xi * th) / (1 - xi)) if xi < 1 else None, xi=xi, n=n)
def taildep(a, b, q=.1):
    """Of the worst days of a, the share that were also among the worst of b: the lower-tail dependence of their copula at q."""
    a, b = np.asarray(a), np.asarray(b); A = a <= np.quantile(a, q); return float((A & (b <= np.quantile(b, q))).sum() / max(A.sum(), 1))
def adf(y):
    """Dickey-Fuller t with one lag and a constant. Below -2.86 the series returns to its mean (5% level)."""
    y = np.asarray(y, float); d = np.diff(y); X = np.c_[y[1:-1], d[:-1], np.ones(len(d) - 1)]; z = d[1:]; w, *_ = np.linalg.lstsq(X, z, rcond=None); e = z - X @ w; s = e @ e / max(len(z) - 3, 1); return float(w[0] / math.sqrt(s * np.linalg.inv(X.T @ X)[0, 0]))
def coint(a, b):
    """Engle-Granger on log prices: hedge ratio, t, today's gap in standard deviations, half life in days."""
    a, b = np.log(a), np.log(b); k, c = np.polyfit(b, a, 1); e = a - k * b - c; t = adf(e); d = np.diff(e); g = float(np.dot(e[:-1], d) / max(np.dot(e[:-1], e[:-1]), TINY)); return dict(k=float(k), t=t, z=float(e[-1] / max(e.std(), TINY)), hl=float(-math.log(2) / g) if g < 0 else None)
def boot(x, n=400, seed=1):
    x = np.asarray(x, float); g = np.random.default_rng(seed); m = x[g.integers(0, len(x), (n, len(x)))].mean(1); return float(np.quantile(m, .05)), float(np.quantile(m, .95)), float((m > 0).mean())
def bh(p, q=.1):
    """Benjamini-Hochberg: how many of the tests survive when their number is taken into account."""
    s = np.sort(np.asarray(p, float)); k = np.where(s <= q * np.arange(1, len(s) + 1) / len(s))[0]; return int(k[-1] + 1) if len(k) else 0
def almgren(X, sig, eta, lam, N=10):
    """Almgren-Chriss: the share of the order for each of N slices, given volatility a slice, temporary impact and dislike of risk."""
    k = math.acosh(1 + .5 * lam * sig * sig / eta) if eta > 0 and lam > 0 else 0.; k = min(k, 20.)
    if k < 1e-6: return [1 / N] * N
    s = lambda j: math.sinh(min(k * (N - j), 600)) / math.sinh(min(k * N, 600)); return [s(j) - s(j + 1) for j in range(N)]
def metrics(R):
    """Quality numbers of a list of results in R (one trade's risk = 1)."""
    R = np.asarray(R, float); w, l = R[R > 0].sum(), -R[R < 0].sum(); e = np.cumsum(R); dd = float((np.maximum.accumulate(np.r_[0, e]) - np.r_[0, e]).max()); dn = math.sqrt((np.minimum(R, 0) ** 2).mean()); return dict(n=len(R), net=float(R.sum()), dd=dd, sharpe=float(R.mean() / max(R.std(), TINY)), sortino=float(R.mean() / max(dn, TINY)), pf=float(w / max(l, TINY)), exp=float(R.mean()), win=float((R > 0).mean()), aw=float(R[R > 0].mean()) if (R > 0).any() else 0., al=float(R[R < 0].mean()) if (R < 0).any() else 0., rec=float(R.sum() / max(dd, TINY)), tail=float(np.quantile(R, .02)), t=float(R.mean() / max(R.std(), TINY) * math.sqrt(len(R))))
# ---------- options ----------
def bs(S, K, T, v, cp, r=.06): d = (math.log(S / K) + (r + v * v / 2) * T) / (v * T ** .5); e = d - v * T ** .5; return cp * (S * ncdf(cp * d) - K * math.exp(-r * T) * ncdf(cp * e))
def iv(p, S, K, T, cp, r=.06):
    a, b = .02, 2.
    if not bs(S, K, T, a, cp, r) < p < bs(S, K, T, b, cp, r): return None
    for _ in range(40):
        m = (a + b) / 2
        if bs(S, K, T, m, cp, r) < p: a = m
        else: b = m
    return a
def greeks(S, K, T, v, cp, r=.06):
    q = T ** .5; d = (math.log(S / K) + (r + v * v / 2) * T) / (v * q); e = d - v * q; n = math.exp(-d * d / 2) / 2.5066283; return dict(delta=ncdf(d) - (cp < 0), gamma=n / (S * v * q), theta=(-(S * n * v / (2 * q)) - cp * r * K * math.exp(-r * T) * ncdf(cp * e)) / 365, vega=S * n * q / 100, vanna=-n * e / v / 100, charm=-n * (2 * r * T - e * v * q) / (2 * T * v * q) / 365)
