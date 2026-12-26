"""The intelligence centre: twenty measuring tools from the owner's 1,457 screenshots of 24 Dec 2026 (GM-UFIOS V4 to V75, Martin Luk, Tito Adhikary, Money Making V7).
Each tool computes on real data or says what it is waiting for. A tool that claims to look ahead carries its own past record beside the reading. None of them can place an order or change a risk limit."""
import collections, datetime as dt, json, math, os, threading, time, traceback
import broker
import numpy as np
import data as D, micro as MC, microdata as MD, micromath as X, quant as Q, risk as RK, tactics as TC
Wait = MC.Wait
STATE = ("शांत दायरा", "बेचैन दायरा", "तेज़ी का ट्रेंड", "मंदी का ट्रेंड", "तनाव")
try: SEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sector.json")))
except Exception: SEC = {}
f1 = lambda x, d=1: "—" if x is None or not np.isfinite(x) else f"{x:,.{d}f}"
sg = lambda x, d=1: "—" if x is None or not np.isfinite(x) else f"{x:+,.{d}f}"
clip = lambda x: float(np.clip(np.nan_to_num(x), -1, 1))
def spark(v, n=90): v = np.asarray(v, float)[-n:]; return [round(float(x), 4) for x in v if np.isfinite(x)]
def pct(v, n=250): v = np.asarray(v, float); v = v[np.isfinite(v)][-n:]; return float(100 * np.mean(v[:-1] < v[-1])) if len(v) > 20 else np.nan
# ---------- mathematics that other files do not have ----------
def ranges(o, h, l, c, n=20):
    """Yearly volatility, in percent, by five estimators."""
    y = 252 ** .5 * 100; hl, co = np.log(h / l), np.log(c / o); r = np.diff(np.log(c), prepend=np.nan); r[0] = 0
    return {"बंद भाव से": Q.roll_std(r, n) * y, "Parkinson": np.sqrt(Q.sma(hl ** 2, n) / (4 * math.log(2))) * y, "Garman-Klass": np.sqrt(np.maximum(Q.sma(.5 * hl ** 2 - (2 * math.log(2) - 1) * co ** 2, n), 0)) * y, "Yang-Zhang": TC.yz(o, h, l, c, n) * y, "EWMA": np.sqrt(ewma(r ** 2, .06)) * y}
def ewma(x, a):
    y = np.zeros(len(x)); s = float(np.mean(x[:20]))
    for i, v in enumerate(x): s = (1 - a) * s + a * v; y[i] = s
    return y
def har(h, l, start=150):
    """HAR: tomorrow's range variance from the day, week and month. Every forecast is made with the days before it. Returns next-day vol in percent a year, error of the model and of the plain 'same as last month' guess."""
    v = np.log(h / l) ** 2 / (4 * math.log(2)); n = len(v); w, m = Q.sma(v, 5), Q.sma(v, 22); A = np.c_[np.ones(n), v, w, m]; F = np.full(n + 1, np.nan)
    for t in range(max(start, 60), n): B, *_ = np.linalg.lstsq(A[22:t], v[23:t + 1], rcond=None); F[t + 1] = max(A[t] @ B, 1e-8)
    k = np.arange(max(start, 60) + 1, n); q = lambda f: float(np.mean(v[k] / f - np.log(np.maximum(v[k], 1e-9) / f) - 1)); return float(F[n] ** .5 * 252 ** .5 * 100), q(F[k]), q(m[k - 1])
def matrix(s, n=5):
    """Transition counts to probabilities, mean stay and entropy (bits) of each state."""
    C = np.zeros((n, n))
    for a, b in zip(s[:-1], s[1:]): C[a, b] += 1
    P = np.divide(C, C.sum(1, keepdims=True), out=np.zeros_like(C), where=C.sum(1, keepdims=True) > 0); H = -(P * np.log2(np.where(P > 0, P, 1))).sum(1); stay = np.array([1 / max(1 - P[i, i], 1e-9) if C[i].sum() else 0 for i in range(n)]); return C, P, H, stay
def page_hinkley(x, d=.05, lam=8.):
    """Two-sided shift alarm on standardised data. Returns the index of every alarm."""
    out = []; m = u = lo = dn = hi = 0.; n = 0
    for i, v in enumerate(x):
        n += 1; m += (v - m) / n; u += v - m - d; lo = min(lo, u); dn += v - m + d; hi = max(hi, dn)
        if u - lo > lam or hi - dn > lam: out.append(i); m = u = lo = dn = hi = 0.; n = 0
    return out
def tent(a, b, k=3):
    """Transfer entropy a -> b in bits, one day back, with returns cut into k equal groups."""
    q = lambda x: np.searchsorted(np.quantile(x, np.arange(1, k) / k), x); a, b = q(a), q(b); y, y0, x0 = b[1:], b[:-1], a[:-1]; N = np.zeros((k, k, k)); np.add.at(N, (y, y0, x0), 1); p = N / N.sum(); pyx = p.sum(0); py = p.sum(2); p0 = p.sum((0, 2))
    with np.errstate(all="ignore"): z = p * np.log2(p * p0[None, :, None] / (pyx[None] * py[:, :, None])); return float(np.nansum(z))
def flow(a, b, S=200, seed=5):
    g = np.random.default_rng(seed); t = tent(a, b); z = np.array([tent(g.permutation(a), b) for _ in range(S)]); return t - z.mean(), float((1 + (z >= t).sum()) / (S + 1))
def conformal(r, q=.8, cal=120):
    """Split-conformal band for tomorrow. The error of each day is measured in units of the volatility known the evening before. Returns band width, its share of a normal width and how often past bands held."""
    r = np.asarray(r); v = np.sqrt(ewma(r ** 2, .06)); e = np.abs(r[1:]) / np.maximum(v[:-1], 1e-9); ok = []; W = []
    for t in range(cal, len(e)): k = np.quantile(e[t - cal:t], min(1, q * (1 + 1 / cal))); ok.append(e[t] <= k); W.append(k * v[t])
    k = np.quantile(e[-cal:], min(1, q * (1 + 1 / cal))); w = k * v[-1]; return float(w), float(w / np.median(W)) if W else 1., float(np.mean(ok)) if ok else np.nan, len(ok)
def ahead(x, r, h=5):
    """Honest record of a daily indicator: how often its sign matched the market's next h days, on windows that do not overlap, and the rank correlation."""
    n = len(r); y = np.array([r[t + 1:t + 1 + h].sum() if t + h < n else np.nan for t in range(n)]); k = np.arange(60, n - h, h); k = k[np.isfinite(x[k]) & np.isfinite(y[k])]
    if len(k) < 20: return None
    a, b = x[k], y[k]; z = np.abs(a) > 1e-9; rk = lambda v: np.argsort(np.argsort(v)); return dict(n=int(z.sum()), hit=float(100 * np.mean((a[z] > 0) == (b[z] > 0))) if z.any() else None, ic=float(np.corrcoef(rk(a), rk(b))[0, 1]) if a.std() > 0 else 0., base=float(100 * np.mean(b > 0)))
def survive(B, look=30):
    """Life of the best bid: of all looks, how often a buy order resting there would have been reached within each number of looks. A look with no answer yet is censored, not counted as a failure (Kaplan-Meier)."""
    T = []; 
    for q in B.values():
        for i in range(0, len(q) - 3, 3):
            p = q[i]["bp"][0]; hit = next((j for j in range(1, min(look, len(q) - 1 - i) + 1) if q[i + j]["bp"][0] < p or 0 < q[i + j]["px"] < p), 0); T.append((hit or min(look, len(q) - 1 - i), bool(hit)))
    if len(T) < 40: return None
    S = 1.; out = []
    for t in range(1, look + 1): n = sum(a >= t for a, _ in T); d = sum(a == t and h for a, h in T); S *= 1 - d / n if n else 1; out.append(1 - S)
    return out, len(T)
def bocpd(x, lam=60):
    """Bayesian online change-point (Adams-MacKay, normal data, unknown mean and spread). Returns today's chance that the regime is under ten days old and the likeliest age."""
    x = (np.asarray(x) - np.mean(x)) / np.std(x); m, k, a, b = (np.array([v]) for v in (0., 1., 1., 1.)); R = np.array([1.]); lg = np.vectorize(math.lgamma)
    for v in x:
        s2 = b * (k + 1) / (a * k); p = np.exp(lg(a + .5) - lg(a) - .5 * np.log(2 * np.pi * a * s2) - (a + .5) * np.log(1 + (v - m) ** 2 / (2 * a * s2))); g = R * p; R = np.r_[g.sum() / lam, g * (1 - 1 / lam)][:300]; R /= R.sum(); b2 = b + k * (v - m) ** 2 / (2 * (k + 1)); m, k, a, b = np.r_[0, (k * m + v) / (k + 1)][:300], np.r_[1, k + 1][:300], np.r_[1, a + .5][:300], np.r_[1, b2][:300]
    return float(R[:10].sum()), int(R.argmax())
def adwin(x, d=.01):
    """Longest recent window whose mean is not proved different from what came before it (adaptive window)."""
    x = np.asarray(x, float); i = 0; n = len(x)
    while True:
        w = x[i:]; m = len(w); cut = 0
        for c in range(20, m - 20, 5):
            a, b = w[:c], w[c:]; h = 1 / (1 / c + 1 / (m - c)); e = (2 / h * w.var() * math.log(2 * math.log(m) / d)) ** .5 + 2 / (3 * h) * math.log(2 * math.log(m) / d)
            if abs(a.mean() - b.mean()) > e: cut = c
        if not cut: return m
        i += cut
def sprt(r, mu, a=.05, b=.2):
    """Wald's running test on trades: is the average above zero (mu) or not."""
    r = np.asarray(r); s = max(r.std(), 1e-9); L = float(np.sum(mu / s ** 2 * (r - mu / 2))); return L, math.log((1 - b) / a), math.log(b / (1 - a))
def hrp(R):
    """Hierarchical risk parity weights (single linkage, recursive halves)."""
    n = len(R); V = np.cov(R); c = np.corrcoef(R); d = np.sqrt(np.maximum(.5 * (1 - c), 0)); G = [[i] for i in range(n)]
    while len(G) > 1: i, j = min(((i, j) for i in range(len(G)) for j in range(i)), key=lambda z: min(d[a, b] for a in G[z[0]] for b in G[z[1]])); g = G[j] + G[i]; G = [q for k, q in enumerate(G) if k not in (i, j)] + [g]
    w = np.ones(n); S = [G[0]]
    def var(k): v = 1 / np.diag(V)[k]; v /= v.sum(); return float(v @ V[np.ix_(k, k)] @ v)
    while S:
        k = S.pop()
        if len(k) < 2: continue
        a, b = k[:len(k) // 2], k[len(k) // 2:]; f = 1 - var(a) / (var(a) + var(b)); w[a] *= f; w[b] *= 1 - f; S += [a, b]
    return w / w.sum()
def kernel(r):
    """Realised kernel (Parzen weights): daily variance from one-minute returns with quote noise removed."""
    n = len(r); H = max(1, int(round(3.5 * n ** .4 * .3))); g = lambda h: float(r[h:] @ r[:n - h]); p = lambda x: 1 - 6 * x * x + 6 * x ** 3 if x <= .5 else 2 * (1 - x) ** 3; return max(g(0) + 2 * sum(p(h / (H + 1)) * g(h) for h in range(1, H + 1)), 0)
# ---------- facts shared by the tools ----------
class Facts:
    def __init__(self, E, x):
        self.E, self.x = E, x; f = x.nf; k = np.isfinite(f["c"]); self.o, self.h, self.l, self.c = (np.asarray(f[z], float)[k] for z in "ohlc"); self.r = np.diff(np.log(self.c), prepend=np.log(self.c[0])); self.H = E.H; S = E.S
        if S is None: raise Wait("शेयरों का इतिहास आ रहा है")
        self.S = S; self.C, self.U = S["C"], S["U"]; self.M = S.get("mk") or TC.market(S["C"], S["U"], S["RS"], [SEC.get(s) for s in E.H.names]); S["mk"] = self.M
    def ma(self, n):
        """Share of traded names above their own n-day average, per day."""
        def f(): C = np.nan_to_num(self.C); cs = np.cumsum(np.insert(C, 0, 0, axis=1), 1); A = np.full(C.shape, np.inf); A[:, n - 1:] = (cs[:, n:] - cs[:, :-n]) / n; return np.where(self.U.sum(0) > 0, 100 * ((C > A) & self.U).sum(0) / np.maximum(self.U.sum(0), 1), np.nan)
        return self.x.once(f"ma{n}", f)
# ---------- the tools ----------
def t_breadth(F):
    M, r = F.M, F.x.rets(); u = F.U[:, 1:]; adv = ((r > 0) & u).sum(0); dec = ((r < 0) & u).sum(0); V = np.nan_to_num(F.H.X[4][:, 1:]).astype(float); uv = (V * (r > 0) * u).sum(0); dv = (V * (r < 0) * u).sum(0); trin = (adv / np.maximum(dec, 1)) / np.maximum(uv / np.maximum(dv, 1), 1e-6)
    C = F.C; t = C.shape[1] - 1; w = C[:, max(0, t - 249):t + 1]; ok = F.U[:, t]; hi = int((ok & (C[:, t] >= np.nanmax(np.nan_to_num(w), 1))).sum()); lo = int((ok & (C[:, t] <= np.nanmin(np.where(np.isfinite(w), w, np.inf), 1))).sum())
    e = Q.ema(adv / np.maximum(adv + dec, 1), 10); rec = e[-90:]; th = any(rec[i] > .615 and rec[max(0, i - 10):i + 1].min() < .40 for i in range(max(0, len(rec) - 20), len(rec))); eq = float(M["mk"][-20:].sum()); ix = float(F.c[-1] / F.c[-21] - 1); o = M["osc"]; a = F.ma(50)[-1]
    v = clip(.4 * np.tanh(o[-1] / 40) + .4 * (a - 50) / 30 + .2 * np.sign(hi - lo) * min(1, abs(hi - lo) / 30)); return v, f"{a:.0f}% शेयर 50 दिन के औसत से ऊपर; McClellan {o[-1]:+.0f}", [["McClellan Oscillator", sg(o[-1], 0)], ["McClellan Summation, 5 दिन में", sg(M["summ"][-1] - M["summ"][-6], 0)], ["TRIN (Arms Index)", f"{trin[-1]:.2f} ({'ख़रीद हावी' if trin[-1] < .9 else 'बिक्री हावी' if trin[-1] > 1.1 else 'बराबर'})"], ["चढ़े / गिरे", f"{adv[-1]} / {dec[-1]}"], ["साल के नए ऊँचे / नीचे", f"{hi} / {lo}"], ["20, 50, 200 DMA के ऊपर", " / ".join(f"{F.ma(n)[-1]:.0f}%" for n in (20, 50, 200))], ["Breadth Thrust, पिछले 20 दिन", "आया" if th else "नहीं"], ["बराबर वज़न बनाम NIFTY, 20 दिन", f"{eq * 100:+.1f}% / {ix * 100:+.1f}%" + (" (NIFTY कुछ ही शेयरों पर टिका)" if ix > 0 and eq < ix - .02 else "")]], spark(F.ma(50))
def t_vol(F):
    R = ranges(F.o, F.h, F.l, F.c); a, m, b = har(F.h, F.l); y = R["Yang-Zhang"]; p = pct(y); vv = float(np.nanstd(np.diff(np.log(y[-60:])))); return None, f"Yang-Zhang {y[-1]:.1f}%, साल के {p:.0f}% दिनों से ज़्यादा; कल का HAR अनुमान {a:.1f}%", [[k, f"{v[-1]:.1f}%"] for k, v in R.items()] + [["HAR-RV: कल के दायरे का अनुमान", f"{a:.1f}%"], ["HAR की गलती बनाम सादा औसत", f"{m:.2f} / {b:.2f}" + (" (बेहतर)" if m < b else " (बेहतर नहीं)")], ["साल में कितने दिनों से ज़्यादा", f"{p:.0f}%"], ["Volatility की अपनी चाल", f"रोज़ {vv * 100:.1f}%"]], spark(y)
def t_state(F):
    s = F.M["st"][60:]; C, P, H, stay = matrix(s); k = int(s[-1]); run = next((i for i, z in enumerate(s[::-1]) if z != k), len(s)); z = F.M["mk"][60:]; z = (z - z.mean()) / (z.std() + 1e-12); v = np.abs(z); al = page_hinkley((v - v.mean()) / v.std()); g = len(z) - 1 - al[-1] if al else None; nx = sorted(((P[k, j], j) for j in range(5) if j != k), reverse=True)[0]
    return clip({0: .1, 1: -.1, 2: .7, 3: -.7, 4: -1}[k]), f"{STATE[k]}, {run} दिन से; कल भी यही रहने की संभावना {P[k, k] * 100:.0f}%", [["अभी की हालत", STATE[k]], ["कितने दिन से", str(run)], ["औसतन कितने दिन टिकती है", f"{stay[k]:.1f}"], ["कल भी यही", f"{P[k, k] * 100:.0f}%"], ["बदली तो सबसे पहले", f"{STATE[nx[1]]} ({nx[0] * 100:.0f}%)"], ["अगले बदलाव की अनिश्चितता (entropy)", f"{H[k]:.2f} bit, सीमा 2.32"], ["उतार-चढ़ाव बदलने की चेतावनी", f"{g} सत्र पहले (Page-Hinkley)" if g is not None else "साल भर में नहीं"], ["कितने दिनों से सीखा", str(int(C.sum()))]], None, dict(names=STATE, p=[[round(float(x) * 100) for x in q] for q in P], now=k, n=[int(x) for x in C.sum(1)])
def t_flow(F):
    R = []; W = F.x.fd.world
    for k in ("ES=F", "^VIX", "^N225", "DX-Y.NYB", "INR=X", "CL=F", "GC=F", "HG=F", "^NSEBANK"):
        if k not in W: continue
        a, b = F.x.pair(k, n=400)
        if len(a) > 200: t, p = flow(a, b); u, w = flow(b, a); R.append((t, p, k, u, w))
    if not R: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
    R.sort(reverse=True); n = len(R); lead = [z for z in R if z[1] < .05 / n]; return None, (f"{MD.WORLD[lead[0][2]]} NIFTY से एक दिन पहले सूचना देता दिखा" if lead else f"{n} बाज़ारों में कोई भी NIFTY से एक दिन पहले भरोसे लायक सूचना नहीं देता"), [[MD.WORLD[k], f"{max(t, 0) * 1000:.1f} millibit, p {p:.2f}" + (" ✓" if p < .05 / n else "")] for t, p, k, *_ in R] + [["शर्त", f"p {.05 / n:.3f} से कम ({n} जाँच एक साथ)"]], None
def t_conf(F):
    w, z, cov, n = conformal(F.r[1:]); c = F.c[-1]; return None, f"कल NIFTY {c * (1 - w):,.0f} से {c * (1 + w):,.0f} के बीच रहने का 80% दायरा", [["80% दायरा", f"{c * (1 - w):,.0f} – {c * (1 + w):,.0f}"], ["दोनों तरफ़", f"±{w * 100:.2f}%"], ["सामान्य दायरे से", f"{z:.2f} गुना"], ["बीते दिनों में दायरा सही निकला", f"{cov * 100:.0f}% ({n} दिन)"], ["क्या अनिश्चितता बहुत बड़ी है", "हाँ, सौदे टालना ठीक" if z > 1.6 else "नहीं"]], None
def phase(F):
    y = TC.yz(F.o, F.h, F.l, F.c, 10); q = pct(y, 120); c = F.c; e = Q.ema(c, 20); up = c[-1] > e[-1]; m5, m20 = c[-1] / c[-6] - 1, c[-1] / c[-21] - 1; o = F.M["osc"]; hh = c[-1] >= c[-20:].max(); ll = c[-1] <= c[-20:].min(); a = F.ma(50); wk = a[-1] < a[-6] - 3; st = a[-1] > a[-6] + 3
    if (hh or ll) and q > 60: return 2, "नई चाल, बढ़ता दायरा"
    if (up and m20 > .02 and wk) or (not up and m20 < -.02 and st): return 3, "भाव चल रहा है पर ज़्यादातर शेयर साथ छोड़ रहे हैं"
    if np.sign(m5) != np.sign(m20) and abs(m5) > .012: return 4, "हफ़्ते की चाल महीने की चाल से उल्टी"
    if q < 40 and abs(o[-1]) > 20: return 1, "छोटे दायरे में भागीदारी तेज़ी से बदल रही है"
    if q < 50: return 0, "दायरा छोटा, दिशा साफ़ नहीं"
    return 2 if abs(m20) > .02 else 0, "ट्रेंड जारी" if abs(m20) > .02 else "दिशा साफ़ नहीं"
PH = ("जमा / दबाव", "शुरुआत", "फैलाव / ट्रेंड", "थकान", "पलटाव")
def t_move(F):
    k, why = phase(F); st = F.M["st"]; mk = F.M["mk"]; n = len(st); s = st[-1]; up = F.M["osc"] > 0; sd = np.std(mk[-250:]) * 5 ** .5; J = [t for t in range(60, n - 5) if st[t] == s and up[t] == up[-1]]
    if len(J) < 30: J = [t for t in range(60, n - 5) if st[t] == s]
    y = np.array([mk[t + 1:t + 6].sum() for t in J]); al = np.array([mk[t + 1:t + 6].sum() for t in range(60, n - 5)]); p = lambda v: ((v > .5 * sd).mean() * 100, (v < -.5 * sd).mean() * 100) if len(v) else (0, 0); (a, b), (a0, b0) = p(y), p(al); ind = len(J) // 5
    return clip((a - b) / 100 - (a0 - b0) / 100), f"चरण: {PH[k]}। अगले 5 दिन: ऊपर {a:.0f}%, नीचे {b:.0f}%, दायरा {100 - a - b:.0f}%", [["चरण", f"{PH[k]}: {why}"], ["ऊपर जाने की संभावना", f"{a:.0f}% (आम दिन {a0:.0f}%)"], ["नीचे जाने की संभावना", f"{b:.0f}% (आम दिन {b0:.0f}%)"], ["दायरे में", f"{100 - a - b:.0f}%"], ["बराबर की चाल मानी", f"±{.5 * sd * 100:.1f}% (सब शेयरों का औसत)"], ["ऐसे कितने दिन मिले", f"{len(J)}, स्वतंत्र लगभग {ind}"], ["भरोसा", "कम" if ind < 30 else "बीच का"]], None, None, None, dict(phase=k, up=round(a), dn=round(b), few=ind < 30)
def lead(F):
    """The twenty LI indicators: today's value and, where daily history exists, how well each did in the past."""
    M, r = F.M, F.M["mk"]; n = len(r); o = M["osc"]; a50 = np.nan_to_num(F.ma(50), nan=50); a20 = np.nan_to_num(F.ma(20), nan=50); lv = np.cumprod(1 + r); C, U = F.C, F.U; V = np.nan_to_num(F.H.X[4]).astype(float); T = np.nan_to_num(F.H.X[5]).astype(float); tot = (T * U).sum(0); vol = Q.roll_std(r, 10); v60 = Q.sma(np.nan_to_num(vol), 60); z = lambda x, w=60: np.nan_to_num((x - Q.sma(np.nan_to_num(x), w)) / np.maximum(Q.roll_std(np.nan_to_num(x), w), 1e-9)); sg_ = np.sign(np.nan_to_num(lv / Q.ema(lv, 20) - 1)); sq = np.nan_to_num(1 - vol / np.maximum(v60, 1e-9)); da = lambda x, k: x - Q.shift(x, k); ill = Q.sma(np.abs(r) / np.maximum(tot, 1), 5); B = {}
    B["LI-001"] = np.tanh(o / 40) * (vol > v60); B["LI-002"] = np.clip(sq, 0, 1) * np.sign(o); B["LI-006"] = np.tanh(np.nan_to_num(da(a20, 5)) / 15); B["LI-007"] = np.tanh(z(vol)) * sg_; B["LI-013"] = sg_ * (np.sign(a50 - 50) == sg_) * .8; ex = (np.nan_to_num(da(lv, 20)) > 0) & (np.nan_to_num(da(a50, 10)) < -5); ex2 = (np.nan_to_num(da(lv, 20)) < 0) & (np.nan_to_num(da(a50, 10)) > 5); B["LI-014"] = ex2 * 1. - ex * 1.; B["LI-015"] = np.where(np.sign(o) != sg_, np.sign(o), 0) * np.minimum(1, np.abs(o) / 40); B["LI-012"] = np.tanh(z(tot)) * np.sign(r) * (np.abs(r) > np.nan_to_num(vol)); B["LI-019"] = np.nan_to_num(B["LI-006"] + B["LI-013"] + np.tanh(o / 40)) / 3; B["LI-016"] = -np.clip(z(vol) / 3 + z(ill) / 3, 0, 1); B["LI-018"] = np.zeros(n)
    past = {k: ahead(v, r) for k, v in B.items() if k not in ("LI-018",)}; bk = F.x.fd.b and (F.x.F or F.x.old) or {}; av = lambda g: float(np.mean([g(m) for m in bk.values()])) if bk else None; old = " (आख़िरी सत्र)" if bk and not F.x.F else ""
    s = M["st"][60:]; _, P, Hh, _ = matrix(s); tr = 1 - P[s[-1], s[-1]]; R = []
    def ad(k, n_, v, w, st="ok"): R.append(dict(id=k, n=n_, v=None if v is None else round(clip(v), 2) + 0., w=w, st=st, past=past.get(k)))
    def day(k, n_, w): ad(k, n_, B[k][-1], w)
    def bok(k, n_, g, w): v = av(g); ad(k, n_, v, w + old if v is not None else "बाज़ार खुलने पर, 9:15 के बाद", "ok" if v is not None else "wait")
    def tri(k, n_, f):
        try: v, w = f(); ad(k, n_, v, w)
        except Wait as e: ad(k, n_, None, str(e), "wait")
        except Exception: ad(k, n_, None, "डेटा आ रहा है", "wait")
    day("LI-001", "Market Ignition", "भागीदारी की तेज़ी, जब उतार-चढ़ाव भी बढ़े"); day("LI-002", "Pre-Breakout Pressure", f"दायरा सामान्य से {sq[-1] * 100:+.0f}% सिकुड़ा"); bok("LI-003", "Liquidity Vacuum", lambda m: -X.fragile(m), "order book कितनी नाज़ुक है"); bok("LI-004", "Order-Flow Acceleration", lambda m: X.engines(m)["acc"], "ख़रीद-बिक्री का दबाव कितना बदल रहा"); bok("LI-005", "Smart Absorption", X.absorb, "बड़े order भाव हिलाए बिना सोखे जा रहे")
    day("LI-006", "Breadth Thrust", f"5 दिन में 20 DMA के ऊपर वाले शेयर {np.nan_to_num(da(a20, 5))[-1]:+.0f}%"); day("LI-007", "Volatility Expansion", "फैलता दायरा, ट्रेंड की दिशा में")
    def cross(): a, b = F.x.pair("ES=F", lag=1, n=120); c = float(np.corrcoef(a, b)[0, 1]); x = F.x.pair("ES=F", n=5)[0][-1]; return clip(c * x * 60), f"S&P futures {x * 100:+.2f}%; अगले दिन NIFTY से मेल {c:+.2f}"
    tri("LI-008", "Cross-Market Lead-Lag", cross)
    def fut(): z_ = F.x.fut; lb, sb = sum(q["p"] > 0 and q["oi"] > 0 for q in z_), sum(q["p"] < 0 and q["oi"] > 0 for q in z_); return (lb - sb) / max(1, lb + sb), f"{lb} में नई ख़रीद, {sb} में नई बिक्री"
    tri("LI-009", "Futures Positioning Pressure", fut)
    def gam(): g = F.x.gex(); t = sum(g.values()); return None, f"अनुमानित कुल gamma ₹{t:+,.0f} करोड़: " + ("चाल दबती है" if t > 0 else "चाल बढ़ती है")
    tri("LI-010", "Gamma Regime", gam)
    def foot(): R_ = getattr(F.x.L, "M", {}).get("whale") or []; ok = [q for q in R_ if q["rel"] > 0]; v = float(np.mean([q["v"] for q in ok])) if ok else None; return (v, f"{len(ok)} Whale एजेंटों की औसत राय; नाम कभी नहीं, सिर्फ़ निशान")
    tri("LI-011", "Institutional Footprint", foot); day("LI-012", "Breakout Quality", "बड़ी चाल बड़े कारोबार के साथ हो"); day("LI-013", "Trend Continuation", "ट्रेंड और 50 DMA की भागीदारी एक तरफ़"); day("LI-014", "Trend Exhaustion", "भाव चढ़े पर शेयर साथ छोड़ें, या उल्टा"); day("LI-015", "Reversal Early Warning", "भागीदारी ट्रेंड से उल्टी मुड़े"); day("LI-016", "Market Fragility", "उतार-चढ़ाव और पतली liquidity साथ बढ़ें"); bok("LI-017", "Price Impact Acceleration", lambda m: -min(1, m["sp"] / 15), "spread के हिसाब से भाव हिलाना कितना आसान")
    ad("LI-018", "State Transition Risk", None, f"कल हालत बदलने की संभावना {tr * 100:.0f}%"); day("LI-019", "Full-Move Probability", "भागीदारी, ट्रेंड और thrust का जोड़"); g = [p for p in past.values() if p and p["hit"] is not None]; ad("LI-020", "Forecast Reliability", None, f"{len(g)} संकेतों का इतिहास है; {sum(p['hit'] > 50 + 100 / p['n'] ** .5 for p in g)} पक्के तौर पर सिक्का उछालने से बेहतर निकले" if g else "इतिहास कम है"); return sorted(R, key=lambda q: q["id"])
def t_lead(F):
    L = lead(F); F.x.m["lead"] = L; ok = [z for z in L if z["st"] == "ok" and z["v"] is not None]; v = float(np.mean([z["v"] for z in ok])) if ok else 0; return v, f"{sum(z['st'] == 'ok' for z in L)} / 20 चालू; कुल झुकाव {v:+.2f}", [], None, None, L
def t_iv(F):
    v = F.x.w("^INDIAVIX"); d = sorted(v); a = np.array([v[k] for k in d], float)[-250:]; rk = 100 * (a[-1] - a.min()) / max(a.max() - a.min(), 1e-9); y = ranges(F.o, F.h, F.l, F.c)["Yang-Zhang"][-1]; R = [["IV Rank (1 साल)", f"{rk:.0f}"], ["IV Percentile", f"{pct(a):.0f}%"], ["India VIX बनाम असली चाल", f"{a[-1]:.1f}% / {y:.1f}%"], ["Option महँगे या सस्ते", "महँगे" if a[-1] > y * 1.25 else "सस्ते" if a[-1] < y * .95 else "ठीक"]]
    try: o = F.x.surf(); q = o[min(1, len(o) - 1)]; R += [["Put skew (3% नीचे बनाम ऊपर)", f"{MC.skew(q) * 100:+.1f}%"], *higher(q), ["IV की ढलान (पास से दूर)", f"{o[0]['atm'] * 100:.1f}% → {o[min(3, len(o) - 1)]['atm'] * 100:.1f}%"]]
    except Wait: R += [["Skew और ढलान", "F&O की फ़ाइल शाम को"]]
    return None, f"IV Rank {rk:.0f}: option {R[3][1]} हैं", R, spark(a)
def higher(o):
    """Speed (change of gamma for a 100-point move) and colour (change of gamma in one day) of the at-the-money option."""
    s0 = o["F"] * math.exp(-.06 * o["T"]); g = lambda S, T: X.greeks(S, o["a"], T, o["atm"], 1)["gamma"]; b = g(s0, o["T"]); return [["Speed: 100 पॉइंट पर Gamma का बदलाव", f"{100 * (g(s0 + 100, o['T']) / b - 1):+.1f}%"], ["Colour: एक दिन में Gamma का बदलाव", f"{100 * (g(s0, max(o['T'] - 1 / 365, 1e-4)) / b - 1):+.1f}%"]]
def t_ladder(F):
    A = F.E.account(); d = A["dd"]; f = 0 if d >= RK.HALT and not A["reviewed"] and broker.needs_yes() else .5 if d >= RK.WARN else 1; T = max(0, A["peak"] - A["eq"]) if "peak" in A else d * A["eq"]; return None, f"खाता अपने ऊँचे से {d * 100:.1f}% नीचे; अगला सौदा {f * 100:.0f}% मात्रा में", [["0% से 2% गिरावट", "पूरी मात्रा"], ["2% से 3%", "आधी मात्रा"], ["3% या ज़्यादा", "नए सौदे बंद, आपकी समीक्षा तक"], ["अभी", f"{d * 100:.1f}%, यानी {f * 100:.0f}% मात्रा"], ["पूरा वापस आने को चाहिए", f"{100 * (1 / (1 - min(d, .99)) - 1):.1f}% बढ़त"]], None
def closed(E): return E.s.pos("MAIN", "CLOSED") + E.s.pos("ARENA", "CLOSED")
def t_journal(F):
    P = [p for p in closed(F.E) if p.get("R") is not None]; H = F.H; ix = {d.isoformat(): i for i, d in enumerate(H.days)}
    if len(P) < 5: raise Wait(f"कम से कम 5 बंद सौदे चाहिए, अभी {len(P)}")
    R = np.array([float(p["R"]) for p in P]); w, l = R[R > 0], R[R <= 0]; big = float(np.mean(R < -1.25)); st = b = 0
    for r in R: b = b + 1 if r <= 0 else 0; st = max(st, b)
    E_ = []
    for p in P:
        if p.get("mkt") == "EQ" and p.get("day") in ix and p.get("xd") in ix and p["sym"] in H.names and p.get("e"):
            j = H.names.index(p["sym"]); a, z = ix[p["day"]], ix[p["xd"]]; per = p["e"] - p.get("s0", 0)
            if per > 0: E_.append(((np.nanmin(H.X[2][j, a:z + 1]) - p["e"]) / per, (np.nanmax(H.X[1][j, a:z + 1]) - p["e"]) / per))
    rows = [["बंद सौदे", str(len(P))], ["जीत", f"{100 * len(w) / len(R):.0f}%"], ["औसत जीत / हार", f"{w.mean() if len(w) else 0:+.2f}R / {l.mean() if len(l) else 0:+.2f}R"], ["Expectancy", f"{R.mean():+.2f}R"], ["लगातार सबसे ज़्यादा हार", str(st)], ["तय जोखिम से 25% ज़्यादा घाटा", f"{100 * big:.0f}% सौदे"], ["नियम पालन", f"{100 * (1 - big):.0f}%"]]
    if E_: a = np.array(E_); rows += [["औसत उल्टी चाल (MAE)", f"{a[:, 0].mean():+.2f}R"], ["औसत साथ वाली चाल (MFE)", f"{a[:, 1].mean():+.2f}R"], ["MFE में से हाथ आया", f"{100 * R.mean() / a[:, 1].mean():.0f}%" if a[:, 1].mean() > .05 else "—"]]
    return None, f"{len(P)} सौदों का औसत {R.mean():+.2f}R; {100 * (1 - big):.0f}% तय जोखिम के भीतर बंद हुए", rows, spark(np.cumsum(R))
def t_mark(F):
    H = F.H; ix = {d.isoformat(): i for i, d in enumerate(H.days)}; n = len(H.days); G = {1: [], 3: [], 5: []}; N = {s: j for j, s in enumerate(H.names)}
    for p in F.E.s.pos("ARENA", "OPEN") + closed(F.E):
        if p.get("mkt") != "EQ" or p.get("day") not in ix or p["sym"] not in N or not p.get("e"): continue
        a = ix[p["day"]]
        for k in G:
            if a + k < n and np.isfinite(H.X[3][N[p["sym"]], a + k]): G[k].append(H.X[3][N[p["sym"]], a + k] / p["e"] - 1)
    if len(G[1]) < 5: raise Wait("सौदों के बाद के दिनों का भाव जमा हो रहा है")
    return clip(np.mean(G[1]) * 50), f"ख़रीद के अगले दिन औसतन {100 * np.mean(G[1]):+.2f}%", [[f"{k} दिन बाद", f"{100 * np.mean(v):+.2f}% ({len(v)} सौदे)" if v else "अभी नहीं"] for k, v in G.items()] + [["मतलब", "लगातार घाटा दिखे तो एंट्री का समय गलत है"]], None
def t_fill(F):
    B = {s: list(q) for s, q in F.x.fd.b.items() if len(q) > 20}; r = survive(B)
    if not r: raise Wait("बाज़ार खुलने के 15 मिनट बाद")
    p, n = r; return None, f"सबसे ऊपर की ख़रीद कीमत पर रखा order 10 झलक में {p[9] * 100:.0f}% बार पूरा होता", [[f"{k} झलक (लगभग {k * 23 // 60 or '<1'} मिनट)", f"{p[k - 1] * 100:.0f}%"] for k in (3, 10, 20, 30)] + [["नमूने", f"{n:,}"], ["सीमा", "कतार में आपकी जगह NSE की साइट नहीं दिखाती, इसलिए असली संभावना कम होगी"]], None
def t_dis(F):
    V = {z["n"]: z["v"] for z in F.x.L.R.values() if z["st"] == "ok" and z.get("v") is not None and abs(z["v"]) >= .15}
    if len(V) < 10: raise Wait("सूक्ष्म लैब की राय आ रही है")
    a = np.array(list(V.values())); up = float((a > 0).mean()); d = 1 - abs(2 * up - 1); return clip(a.mean()), f"{len(a)} engines में {up * 100:.0f}% ख़रीद की तरफ़; मतभेद {'बड़ा' if d > .7 else 'बीच का' if d > .4 else 'कम'}", [["ख़रीद की तरफ़", str(int((a > 0).sum()))], ["बिक्री की तरफ़", str(int((a < 0).sum()))], ["मतभेद (0 से 1)", f"{d:.2f}"], ["सबसे तेज़ पक्ष में", max(V, key=V.get)], ["सबसे तेज़ विरोध में", min(V, key=V.get)]], None
def t_season(F):
    W = F.x.w("^NSEI"); d = sorted(W); c = np.array([W[k] for k in d], float); r = np.diff(np.log(c)); g = [k if hasattr(k, "weekday") else dt.date.fromisoformat(str(k)[:10]) for k in d[1:]]; nm = ("सोम", "मंगल", "बुध", "गुरु", "शुक्र"); R = []
    for i in range(5): x = r[[k for k, z in enumerate(g) if z.weekday() == i]]; R.append((nm[i], x.mean() * 1e2, x.mean() / (x.std() / max(len(x), 1) ** .5 + 1e-12), len(x)))
    m = [k for k, z in enumerate(g) if z.day <= 3 or z.day >= 29]; x = r[m]; R.append(("महीने का मोड़", x.mean() * 1e2, x.mean() / (x.std() / max(len(x), 1) ** .5 + 1e-12), len(x))); b = [z for z in R if abs(z[2]) > 2.6]; return None, (f"{b[0][0]} का असर दिखता है ({b[0][1]:+.2f}%)" if b else "दिन या महीने का कोई भरोसे लायक असर नहीं"), [[a, f"{q:+.2f}% रोज़, t {t:+.1f} ({n})"] for a, q, t, n in R] + [["शर्त", "t 2.6 से ऊपर (6 जाँच एक साथ)"]], None
def t_group(F):
    j = np.where(F.U[:, -1])[0]; G = F.M["G"][:, -1]; N = F.H.names; S = collections.defaultdict(list); [S[SEC.get(N[i])].append((float(G[i]), N[i])) for i in j if SEC.get(N[i])]; R = sorted(((np.mean([g for g, _ in v]), sum(g >= .9 for g, _ in v), k, v) for k, v in S.items() if len(v) >= 5), key=lambda z: -z[0])
    if not R: raise Wait("सेक्टर की सूची आ रही है")
    return None, f"महीने भर में सबसे आगे {R[0][2]}, सबसे पीछे {R[-1][2]}", [[k, f"{g * 100:.0f}/100; ऊपर के 10% में {n}: " + ", ".join(s for _, s in sorted(v, reverse=True)[:3])] for g, n, k, v in R[:7]] + [["सेक्टर का पता", f"{sum(bool(SEC.get(N[i])) for i in j)} / {len(j)} शेयर"]], None
def t_change(F):
    v = np.log(np.maximum(F.h / F.l - 1, 1e-5))[-400:]; p, age = bocpd(v); w = adwin(v); al = page_hinkley((v - v.mean()) / v.std()); return None, f"उतार-चढ़ाव का मौजूदा दौर {age} दिन पुराना; नया दौर शुरू होने की संभावना {p * 100:.0f}%", [["BOCPD: 10 दिन के भीतर नया दौर", f"{p * 100:.0f}%"], ["BOCPD: दौर की उम्र", f"{age} दिन"], ["ADWIN: कितने दिन एक जैसे", str(w)], ["Page-Hinkley: पिछली चेतावनी", f"{len(v) - 1 - al[-1]} दिन पहले" if al else "नहीं"]], None
def t_intra(F):
    A = F.x.m1; k = np.floor((A[:, 0] + 19800) / 86400); D_ = [A[k == d] for d in np.unique(k)]; D_ = [d for d in D_ if len(d) > 200]
    if not D_: raise Wait("1 मिनट के भाव आ रहे हैं")
    d = D_[-1]; c = d[:, 3]; r = np.diff(np.log(c)); y = 252 ** .5 * 100; q = lambda m: float(np.sum(np.diff(np.log(c[::m])) ** 2)) ** .5 * y; tw = np.cumsum(c) / np.arange(1, len(c) + 1); dev = (c - tw) / max((c - tw).std(), 1e-9); bv = math.pi / 2 * float(np.abs(r[1:]) @ np.abs(r[:-1])); rv = float(r @ r); J = np.where(np.abs(r) > 4 * np.sqrt(max(bv / len(r), 1e-12)))[0]; cl = sum(b - a <= 10 for a, b in zip(J, J[1:]))
    def area(z): h, e = np.histogram((z[:, 1] + z[:, 2]) / 2, 30); o = np.argsort(-h); m = np.cumsum(h[o]) <= .7 * h.sum(); g = o[m] if m.any() else o[:1]; return e[g.min()], e[g.max() + 1]
    R = [["Realized Kernel (शोर हटाकर)", f"{kernel(r) ** .5 * y:.1f}% सालाना"], ["Volatility Signature: 1, 5, 15 मिनट", " / ".join(f"{q(m):.1f}%" for m in (1, 5, 15))], ["Local Variance: पहला और आख़िरी घंटा", f"{np.sum(r[:60] ** 2) ** .5 * 100:.2f}% / {np.sum(r[-60:] ** 2) ** .5 * 100:.2f}%"], ["अचानक उछाल (Jump)", f"{len(J)}, जिनमें {cl} पास-पास"], ["दिन के औसत भाव से दूरी", f"{dev[-1]:+.1f}σ"]]
    a = area(d); hi, lo = d[:, 1], d[:, 2]; n = len(d) // 2; fb = hi[n:].max() > hi[:n].max() * 1.0002 and c[-1] < hi[:n].max(); fs = lo[n:].min() < lo[:n].min() * .9998 and c[-1] > lo[:n].min(); R.append(["Failed Auction / Stop Hunt", "ऊपर टूटकर लौटा" if fb else "नीचे टूटकर लौटा" if fs else "नहीं"])
    if len(D_) > 1: b = area(D_[-2]); R.append(["Value Area", f"{a[0]:,.0f} – {a[1]:,.0f}; कल से " + ("ऊपर खिसका" if a[0] + a[1] > b[0] + b[1] + 2 * (b[1] - b[0]) * .25 else "नीचे खिसका" if a[0] + a[1] < b[0] + b[1] - 2 * (b[1] - b[0]) * .25 else "लगभग वहीं")])
    mv = np.mean([[np.abs(np.diff(np.log(z[i:i + 60, 3]))).mean() * 1e4 if len(z) > i + 30 else np.nan for i in range(0, 360, 60)] for z in D_], 0); R.append(["दिन का सबसे तेज़ घंटा", f"{('9:15', '10:15', '11:15', '12:15', '1:15', '2:15')[int(np.nanargmax(mv))]} से ({len(D_)} दिन का औसत)"]); return None, f"NIFTY के 1 मिनट के भाव से: असली उतार-चढ़ाव {kernel(r) ** .5 * y:.1f}% सालाना", R, spark(c[::4], 100)
def t_port(F):
    nm, r = F.x.core(); w = hrp(r); iv = 1 / r.std(1); iv /= iv.sum(); b = F.r[-250:]; v95, v99 = -np.quantile(b, .05) * 100, -np.quantile(b, .01) * 100; es = -b[b <= np.quantile(b, .05)].mean() * 100; R = [["NIFTY का Value at Risk, 1 दिन", f"95%: {v95:.1f}%, 99%: {v99:.1f}%"], ["उससे बुरे दिनों का औसत (CVaR)", f"{es:.1f}%"], ["HRP के हिसाब से वज़न", ", ".join(f"{nm[i]} {w[i] * 100:.0f}%" for i in np.argsort(-w)[:4])], ["Risk Parity के हिसाब से", ", ".join(f"{nm[i]} {iv[i] * 100:.0f}%" for i in np.argsort(-iv)[:4])]]
    P = [float(p["R"]) for p in closed(F.E) if p.get("R") is not None]
    if len(P) >= 20:
        a = np.array(P); k = a.mean() / max(a.var(), 1e-9); L, hi, lo = sprt(a, .2); R += [["चौथाई Kelly, अपने सौदों से", f"{max(0, 25 * k):.1f}% (सीमा फिर भी 0.5%)"], ["SPRT: क्या बढ़त साबित हुई", "हाँ" if L > hi else "नहीं, बढ़त नहीं है" if L < lo else f"अभी पता नहीं ({len(P)} सौदे)"]]
    else: R.append(["Kelly और SPRT", f"20 बंद सौदों के बाद; अभी {len(P)}"])
    return None, f"100 में से 5 दिन NIFTY {v95:.1f}% से ज़्यादा गिर सकता है", R, None
CTRL = [("सौदा रोकने का बटन (Kill Switch)", 1, "दो बटन चालू: नई एंट्री रोकें, सब बंद करें"), ("हर order का रिकॉर्ड (Audit Trail)", 1, "हर order, कारण और समय server पर दर्ज"), ("जोखिम की जाँच, order से पहले (RMS)", 1, "15 जाँच; एक भी फ़ेल हो तो सौदा नहीं"), ("Position सीमा", 1, "एक शेयर में ₹1 लाख, कुल 15 पोज़ीशन"), ("रणनीति के version का रिकॉर्ड", 1, "हर बदलाव Git में; सूक्ष्म लैब के वज़न के version अलग"), ("एक सेकंड में 10 order से कम (TOPS)", 2, ""), ("Order-to-Trade Ratio", 2, ""), ("Algo ID और exchange registration", 0, "असली broker से जुड़ने पर broker देगा"), ("Static IP", 0, "broker API के लिए ज़रूरी; अभी server का IP तय नहीं"), ("OAuth, 2FA और रोज़ का logout", 0, "broker के लॉगिन पर लागू"), ("API key अलग-अलग", 0, "ऐप में कोई broker key नहीं"), ("Vendor empanelment / Research Analyst", 0, "सिर्फ़ तब, जब algo दूसरों को बेचें"), ("Spoofing, layering, wash trade से बचाव", 1, "ऐप नकली order नहीं लगाता और अपने ही सौदे के सामने order नहीं रखता"), ("Insider trading से बचाव", 1, "सिर्फ़ सार्वजनिक डेटा इस्तेमाल होता है"), ("डेटा का license", 0, "अभी सार्वजनिक NSE/Yahoo डेटा, निजी इस्तेमाल; असली algo के लिए broker feed चाहिए")]
def t_comp(F):
    q = F.E.s.q("SELECT CAST(at AS INTEGER) s, COUNT(*) n FROM orders GROUP BY s ORDER BY n DESC LIMIT 1"); m = q[0]["n"] if q else 0; a = F.E.s.one("SELECT COUNT(*) n, SUM(CASE WHEN filled>0 THEN 1 ELSE 0 END) f FROM orders"); n, f = a["n"] or 0, a["f"] or 0; R = []; ok = no = 0
    for nm, k, w in CTRL:
        if nm.startswith("एक सेकंड"): k, w = int(m <= 10), f"अब तक एक सेकंड में सबसे ज़्यादा {m} paper order"
        elif nm.startswith("Order-to"): k, w = int(not f or n / f < 5), f"{n} order में {f} सौदे" if n else "अभी कोई order नहीं"
        ok += k == 1; no += k == 0; R.append([nm, ("✓ " if k else "असली broker पर: ") + w])
    return None, f"{ok} नियम अभी लागू, {no} असली broker जुड़ने पर लागू होंगे", R, None
def t_audit(F):
    p = sum(r[-1] for r in TC.ALL); return None, f"24 दिसंबर की जाँच: {len(TC.ALL)} नई रणनीतियों में {p} पास", [["भविष्य झाँकना (Look-Ahead)", "संकेत बंद भाव पर, ख़रीद अगले दिन के खुले भाव पर"], ["बंद हो चुके शेयर (Survivorship)", "टेस्ट में शामिल"], ["खर्च और slippage", "हर सौदे में कटे"], ["कई बार कोशिश (Data Snooping)", "नियम टेस्ट से पहले लिखे; 15 आज़माए गए, इसलिए शर्त कड़ी (t 2.5, तीसरे दौर में 3)"], ["Random से मुकाबला", "5 random चुनाव और सादे मोमेंटम, दोनों से बेहतर होना ज़रूरी"], ["Champion-Challenger", "नया एजेंट 20 सौदों के बराबर पुराने रिकॉर्ड के साथ रैंक होता है"], ["बाकी कमी", "जिस दौर पर जाँचा, वह बीत चुका है; असली परीक्षा आगे के सौदे हैं"]], None
TOOLS = [("lead", "20 Leading Indicators", "बाज़ार की चाल से पहले के संकेत, हर एक के पुराने रिकॉर्ड के साथ", t_lead), ("move", "Full-Move Engine", "चाल किस चरण में है और अगले 5 दिन की नापी हुई संभावना", t_move), ("breadth", "Breadth Lab", "कितने शेयर बाज़ार के साथ हैं", t_breadth), ("state", "Market State Map", "बाज़ार की हालत और उसके बदलने की संभावना", t_state), ("vol", "Volatility Lab", "उतार-चढ़ाव पाँच तरीकों से और कल का अनुमान", t_vol), ("conf", "Uncertainty Gate", "कल का दायरा, नापे हुए भरोसे के साथ", t_conf), ("group", "लीडर समूह", "किस सेक्टर में सबसे मज़बूत शेयर इकट्ठे हैं", t_group), ("iv", "IV Lab", "Option महँगे हैं या सस्ते", t_iv), ("flow", "Information Flow", "कौन सा बाज़ार NIFTY से पहले सूचना देता है", t_flow), ("change", "Change-Point Lab", "नया दौर कब शुरू हुआ", t_change), ("intra", "दिन के भीतर की नाप", "1 मिनट के भाव से शोर, उछाल और value area", t_intra), ("port", "Portfolio गणित", "VaR, HRP, Kelly और बढ़त का सबूत", t_port), ("season", "Seasonality", "दिन और महीने का असर, सच में है या नहीं", t_season), ("dis", "मॉडलों का मतभेद", "सब engines एक बात कह रहे हैं या बँटे हुए हैं", t_dis), ("fill", "Order Survival", "Limit order पूरा होने की संभावना", t_fill), ("mark", "Markout", "ख़रीद के बाद भाव किधर गया", t_mark), ("journal", "Discipline Journal", "अपने सौदों की आदतें और गलतियाँ", t_journal), ("ladder", "Drawdown Ladder", "खाता गिरे तो मात्रा अपने आप घटे", t_ladder), ("comp", "Compliance Guardian", "SEBI और NSE के नियमों की सूची", t_comp), ("audit", "Research Auditor", "रणनीति की जाँच ईमानदार थी या नहीं", t_audit)]
SLOW = {"change", "port", "flow", "vol", "season", "lead", "breadth", "group", "conf", "move", "state"}
import deep as DP                                              # the second set uses the helpers above
TOOLS += DP.TOOLS; SLOW |= DP.SLOW
import wide as WD                                             # the third set, for the names left over
TOOLS += WD.TOOLS; SLOW |= WD.SLOW
import extra as EX                                              # five more, and a formula for every tool
TOOLS += EX.TOOLS; SLOW |= EX.SLOW
import free as FR                                              # the fourth set: names that waited for paid data, done with free data
TOOLS += FR.TOOLS; SLOW |= FR.SLOW; EX.FORM.update(FR.FORM)
import corrlab as CL                                           # how markets move together, from the chat of 26 Dec 2026
TOOLS += CL.TOOLS; SLOW |= CL.SLOW; EX.FORM.update(CL.FORM)
import pfguard as PG                                           # every open trade as one book, and the Portfolio Guardian
TOOLS += PG.TOOLS; EX.FORM.update(PG.FORM)
import multi as MU                                             # sixteen markets in rupees, from the chat of 26 Dec 2026
TOOLS += MU.TOOLS; SLOW |= MU.SLOW; EX.FORM.update(MU.FORM)
import panel as PN                                             # the tools' words on every trade, and which tool was right
TOOLS += PN.TOOLS; SLOW |= PN.SLOW; EX.FORM.update(PN.FORM)
def trim():
    """Give the memory of a finished round back to the server, which has under 1 GB."""
    import ctypes, gc
    gc.collect()
    try: ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError): pass
class Center:
    def __init__(self, E): self.E = E; self.R = E.s.get("intel") or {}; self.at = 0; self.key = None; self.err = {}; self.lock = threading.Lock()
    def run(self):
        time.sleep(75)
        while True:
            try: self.build(); trim()
            except Exception as e: self.err["build"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(120 if D.nse_open() else 600)
    def build(self, every=False):
        E = self.E
        with self.lock:
            try: F = Facts(E, MC.Ctx(E.ml)); bad = None
            except Wait as e: F, bad = None, str(e)
            R = {}; hour = int(time.time() // 3600)
            for k, n, w, f in sorted(TOOLS, key=lambda t: t[0] in ("court", "vote")):
                o = self.R.get(k)
                if F and self.at and not every and k in SLOW and k != "lead" and o and o.get("st") == "ok" and o.get("hr") == hour: R[k] = o; continue
                r = dict(k=k, n=n, w=w, fx=EX.FORM.get(k), at=time.time(), hr=hour); t0 = time.time()
                try:
                    if not F: raise Wait(bad)
                    z = f(F); r.update(st="ok", v=None if z[0] is None else round(clip(z[0]), 2), say=z[1], rows=z[2], line=z[3])
                    if len(z) > 4 and z[4]: r["grid"] = z[4]
                    if len(z) > 5 and z[5]: r["li"] = z[5]
                    if len(z) > 6: r.update(z[6])
                    self.err.pop(k, None)
                except Wait as e: r.update(st="wait", say=str(e), rows=[])
                except Exception as e: r.update(st="err", say=f"हिसाब रुका: {type(e).__name__}", rows=[]); self.err[k] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
                r["ms"] = round(1000 * (time.time() - t0)); R[k] = self.R[k] = json.loads(json.dumps(r, default=float).replace("NaN", "null").replace("Infinity", "null"))
            self.R = R; self.at = time.time(); E.s.set("intel", R)
    def health(self): c = collections.Counter(r["st"] for r in self.R.values()); return dict(tools=dict(c), age=int(time.time() - self.at) if self.at else None, stopped=sorted(self.err))
    def brief(self):
        """What the home screen shows of the market: phase, state and the measured chances of the next five days."""
        m, s = self.R.get("move") or {}, self.R.get("state") or {}
        return dict(phase=m.get("phase"), up=m.get("up"), dn=m.get("dn"), few=m.get("few"), state=s["rows"][0][1] if s.get("st") == "ok" else None, at=m.get("at")) if m.get("st") == "ok" and m.get("up") is not None else None
    def view(self): import catalog as CT; return dict(at=self.at, rows=[self.R[k] for k, *_ in TOOLS if k in self.R], test=TC.table(), cat=CT.count())
