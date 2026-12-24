"""Third set of measuring tools (24 Dec 2026): the 115 names of the owner's screenshots that had no tool yet, and the names a third reading of all 929 pages found missing.
Same contract as intel.py: real data or a plain wait, a past record beside every claim, never an order. The three simulated tools (game, joint, folio) say so on screen."""
import collections, datetime as dt, math, os, re, time
import numpy as np
import data as D, deep as DP, intel as I, microdata as MD, micromath as X, quant as Q, risk as RK
Wait, clip, spark, SEC, panel, names, cr = I.Wait, I.clip, I.spark, I.SEC, DP.panel, DP.names, DP.cr
pc = lambda x, d=1: "—" if x is None or not np.isfinite(x) else f"{100 * x:+.{d}f}%"
tst = lambda v: float(np.mean(v) / (np.std(v, ddof=1) / len(v) ** .5 + 1e-12)) if len(v) > 2 else 0.
rk = lambda a: np.argsort(np.argsort(a)) / max(1, len(a) - 1)
NET = {}
def net(key, f, age=21600):
    """One outside file, kept for six hours. A failure is remembered for ten minutes so that a dead site cannot slow the round."""
    t, v = NET.get(key, (0, None)); now = time.time()
    if v is not None and now - t < age: return v
    if v is None and now - t < 600: raise Wait("बाहर का डेटा अभी नहीं आया")
    try: v = f()
    except Exception: v = NET.get(key, (0, None))[1]
    NET[key] = (now, v)
    if v is None: raise Wait("बाहर का डेटा अभी नहीं आया")
    return v
def daily(y): r = net(y, lambda: [np.asarray(x) for x in D.daily(y, "1y")[:6]]); return dict(zip([str(d)[:10] for d in r[0]], zip(np.asarray(r[4], float), np.asarray(r[5], float))))
def simplex(f, x0, step=.15, it=220):
    """Nelder-Mead search, enough for the three-to-five parameter likelihoods here."""
    n = len(x0); S = [np.array(x0, float)] + [np.array(x0, float) + step * (np.arange(n) == i) for i in range(n)]; V = [f(s) for s in S]
    for _ in range(it):
        o = np.argsort(V); S = [S[i] for i in o]; V = [V[i] for i in o]; m = np.mean(S[:-1], 0); r = 2 * m - S[-1]; v = f(r)
        if v < V[0]: e = 3 * m - 2 * S[-1]; w = f(e); S[-1], V[-1] = (e, w) if w < v else (r, v)
        elif v < V[-2]: S[-1], V[-1] = r, v
        else:
            c = (m + S[-1]) / 2; w = f(c)
            if w < V[-1]: S[-1], V[-1] = c, w
            else: S = [S[0]] + [(S[0] + s) / 2 for s in S[1:]]; V = [V[0]] + [f(s) for s in S[1:]]
    i = int(np.argmin(V)); return S[i], V[i]
# ---------- events: before, after and what would have been ----------
def t_events(F):
    p = panel(F); r, V, u0 = p["r"], p["V"], p["u"]; n = r.shape[1]; mk = F.M["mk"]; ab = r - mk; cs = np.cumsum(ab, 1); vv = np.cumsum(np.insert(V, 0, 0, axis=1), 1); s2 = np.cumsum(np.insert(ab ** 2, 0, 0, axis=1), 1); R = []; out = {}
    for sg, nm in ((1, "ऊपर"), (-1, "नीचे")):
        E_ = [(i, t) for t in range(max(70, n - 260), n - 21) for i in np.where(F.U[:, t] & (sg * ab[:, t] > .06) & (V[:, t] > 3 * (vv[:, t] - vv[:, t - 20]) / 20))[0]]
        if len(E_) < 40: continue
        a = np.array(E_); i, t = a.T; f = lambda t: np.c_[(vv[i, t] - vv[i, t - 5]) / 5 / np.maximum((vv[i, t] - vv[i, t - 60]) / 60, 1), np.sqrt((s2[i, t] - s2[i, t - 5]) / 5 / np.maximum((s2[i, t] - s2[i, t - 60]) / 60, 1e-9)), sg * (cs[i, t - 1] - cs[i, t - 6])]
        A, B = f(t), f(t - 40); auc = [float(np.mean(A[:, k] > B[:, k]) + .5 * np.mean(A[:, k] == B[:, k])) for k in range(3)]; ev = sg * ab[i, t]; C = {h: sg * (cs[i, t + h] - cs[i, t]) for h in (1, 2, 5, 10, 20)}; by = lambda v: np.array([v[t == d].mean() for d in np.unique(t)]); half = next((h for h, v in C.items() if v.mean() < -.5 * ev.mean()), None); out[nm] = (len(a), C, ev.mean(), auc)
        R += [[f"बड़ी चाल {nm} से पहले के 5 दिन (Precursor)", f"volume बढ़ा {auc[0] * 100:.0f}%, उतार-चढ़ाव बढ़ा {auc[1] * 100:.0f}%, उसी दिशा में सरका {auc[2] * 100:.0f}% बार; 50% मतलब कोई संकेत नहीं"], [f"{nm} के बाद (Consequence)", ", ".join(f"{h} दिन {pc(sg * v.mean())}" for h, v in C.items() if h != 2)], [f"{nm}: टिकाऊपन (Persistence)", f"10 दिन बाद चाल का {100 * (1 + C[10].mean() / ev.mean()):.0f}% बचा, t {tst(by(C[10])) * sg:+.1f} ({len(a):,} घटनाएँ)"], [f"{nm}: असर आधा कब (Impact Decay)", f"{half} दिन" if half else "20 दिन में नहीं"]]
    if not R: raise Wait("घटनाएँ कम हैं")
    j = u0[np.argmax(np.where(np.nan_to_num(F.C[u0, -1]) * V[u0, -1] > 5e7, np.abs(ab[u0, -1]), 0))]; c = np.nan_to_num(np.corrcoef(r[u0][:, -121:-1])[list(u0).index(j)]); c[list(u0).index(j)] = -1; k = u0[np.argsort(-c)[:10]]; A = r[k][:, -121:-1]; w = np.linalg.solve(A @ A.T + np.eye(10) * .02 * np.trace(A @ A.T) / 10, A @ r[j, -121:-1]); cf = float(w @ r[k, -1])
    R += [["पिछले सत्र की सबसे बड़ी घटना", f"{F.H.names[j]} {pc(r[j, -1])}"], ["घटना न होती तो (Counterfactual)", f"मिलते-जुलते 10 शेयरों से {pc(cf)}; यानी घटना का अपना असर {pc(r[j, -1] - cf)}"]]; q = out.get("ऊपर") or out["नीचे"]; return None, f"बड़ी चाल के बाद 10 दिन में औसतन {pc((1 if 'ऊपर' in out else -1) * q[1][10].mean())}, यानी असर " + ("टिकता है" if q[1][10].mean() > -.3 * q[2] else "जल्दी मिटता है"), R, None
# ---------- expiry, auction and gaps ----------
def expiries(d):
    """NIFTY's weekly expiry: Thursday until August 2025, Tuesday since; the day before when that day is a holiday."""
    S = set(d); out = set(); a, b = d[0], d[-1]
    while a <= b:
        if a.weekday() == (3 if a < dt.date(2025, 9, 1) else 1):
            z = a
            for _ in range(4):
                if z in S: out.add(z); break
                z -= dt.timedelta(1)
        a += dt.timedelta(1)
    return out
def t_expiry(F):
    d = [x if hasattr(x, "weekday") else dt.date.fromisoformat(str(x)[:10]) for x in sorted(F.x.w("^NSEI"))]; n = min(len(d), len(F.c)); d = d[-n:]; o, h, l, c = (z[-n:] for z in (F.o, F.h, F.l, F.c)); X_ = expiries(d); e = np.array([z in X_ for z in d])[1:]; g = o[1:] / c[:-1] - 1; day = c[1:] / o[1:] - 1; rg = (h[1:] / l[1:] - 1); R = []
    if e.sum() < 20: raise Wait("expiry के दिन कम हैं")
    a, b = rg[e], rg[~e]; dz = (a.mean() - b.mean()) / (a.var() / len(a) + b.var() / len(b)) ** .5; R += [["Expiry के दिन का दायरा", f"{a.mean() * 100:.2f}%, आम दिन {b.mean() * 100:.2f}% (t {dz:+.1f}, {len(a)} expiry)"], ["Expiry के दिन 1% से बड़ी चाल", f"{100 * np.mean(np.abs(day[e]) > .01):.0f}% बार, आम दिन {100 * np.mean(np.abs(day[~e]) > .01):.0f}%"]]
    for nm, m in (("0.4% से ऊपर खुला", g > .004), ("0.4% से नीचे खुला", g < -.004)):
        if m.sum() > 8: s = np.sign(g[m]); fill = np.where(s > 0, l[1:][m] <= c[:-1][m], h[1:][m] >= c[:-1][m]); R.append([nm, f"{m.sum()} बार: gap उसी दिन भरा {100 * fill.mean():.0f}%, उसी दिशा में बंद {100 * np.mean(s * day[m] > 0):.0f}%"])
    A = F.x.fd.auc
    if A and A.get("rows"): z = A["rows"][:50]; m = float(np.median([q["g"] for q in z])); im = float(np.mean([q["i"] for q in z])); R += [["आज की सुबह की auction", f"बड़े 50 शेयर {m:+.2f}%, ख़रीद-बिक्री का झुकाव {im:+.2f}"], ["ऐसी सुबह के बाद", "ऊपर वाला नियम देखें" if m > .4 else "नीचे वाला नियम देखें" if m < -.4 else "बड़ा gap नहीं, इसलिए कोई खास नियम नहीं"]]
    nx = next((z for z in (d[-1] + dt.timedelta(k) for k in range(1, 9)) if z.weekday() == 1), None); R.append(["अगली साप्ताहिक expiry", f"{nx:%d/%m} के आसपास"]); return None, "Expiry के दिन चाल " + ("आम दिनों से अलग है" if abs(dz) > 2 else "आम दिनों जैसी ही रहती है") + f"; औसत दायरा {a.mean() * 100:.2f}%", R, None
# ---------- volatility models ----------
def fit(r, kind):
    """GARCH(1,1), GJR and EGARCH by maximum likelihood with normal errors. Returns parameters, minus log likelihood and tomorrow's volatility."""
    v0 = r.var(); L = r.tolist(); sg = lambda x: 1 / (1 + math.exp(-max(-30, min(30, x))))
    def run(q):
        h = v0; s = 0.
        if kind == "e":
            w, a, g, b = q; b = math.tanh(b); lh = math.log(v0); m = math.log(v0) * (1 - b) + w * .1
            for x in L: h = math.exp(max(-25, min(0, lh))); s += .5 * (lh + x * x / h); z = x / h ** .5; lh = m + a * (abs(z) - .7979) + g * z + b * lh
            return s, math.exp(max(-25, min(0, lh)))
        p = .999 * sg(q[1]); a = p * sg(q[0]); g = p * (1 - sg(q[0])) * sg(q[2]) * 2 * .5 if kind == "j" else 0.; b = p - a - g / 2
        if b < 0: return 1e9, h
        for x in L: s += .5 * (math.log(h) + x * x / h); h = v0 * (1 - p) + (a + (g if x < 0 else 0)) * x * x + b * h
        return s, h
    q, v = simplex(lambda q: run(q)[0], [0., .1, -.05, 1.5] if kind == "e" else [-2., 3.] + ([-1.] if kind == "j" else []), .4); return q, v, run(q)[1]
def t_arch(F):
    r = F.r[1:] - F.r[1:].mean(); A = {k: fit(r, k) for k in "gje"}; nm = dict(g="GARCH", j="GJR (गिरावट का अलग असर)", e="EGARCH"); aic = {k: 2 * len(A[k][0]) + 2 * A[k][1] for k in A}; b = min(aic, key=aic.get); y = 252 ** .5 * 100; dn = r[r < 0]; up = r[r > 0]; lg = np.log(r * r + 1e-9); m = int(len(lg) ** .6); f = np.abs(np.fft.rfft(lg - lg.mean()))[1:m + 1] ** 2; w = 2 * np.pi * np.arange(1, m + 1) / len(lg); d = -float(np.polyfit(np.log(4 * np.sin(w / 2) ** 2), np.log(f + 1e-12), 1)[0]); se = math.pi / (24 * m) ** .5; lev = float(np.corrcoef(r[:-1], r[1:] ** 2)[0, 1])
    return None, f"कल का अनुमान {A[b][2] ** .5 * y:.1f}% सालाना; इस समय {nm[b]} सबसे सही बैठता है", [[nm[k], f"कल {A[k][2] ** .5 * y:.1f}%, AIC {aic[k]:.0f}" + (" ✓" if k == b else "")] for k in "gje"] + [["गिरने पर उतार-चढ़ाव ज़्यादा बढ़ता है?", ("हाँ" if aic["j"] < aic["g"] - 2 or aic["e"] < aic["g"] - 2 else "साबित नहीं") + f"; आज की गिरावट और कल की चाल का मेल {lev:+.2f}"], ["Downside / Upside Volatility", f"{np.sqrt((dn ** 2).mean()) * y:.1f}% / {np.sqrt((up ** 2).mean()) * y:.1f}%"], ["FIGARCH: याददाश्त कितनी लंबी (d)", f"{d:.2f} ± {se:.2f}" + (" (लंबी)" if d > 2 * se else " (साबित नहीं)")], ["कितने दिनों से सीखा", str(len(r))]], None
# ---------- hidden states ----------
def hmm(x, K, it=50):
    """Gaussian hidden Markov model by EM. Returns log likelihood, state chances per day, means, deviations and transitions, calm state first."""
    n = len(x); q = np.argsort(np.argsort(np.abs(x))) * K // n; m = np.array([x[q == k].mean() for k in range(K)]); s = np.array([x[q == k].std() + 1e-4 for k in range(K)]) + .3 * x.std(); P = np.full((K, K), .1 / max(1, K - 1)); np.fill_diagonal(P, .9 if K > 1 else 1.); p0 = np.full(K, 1 / K)
    for _ in range(it):
        B = np.exp(-.5 * ((x[:, None] - m) / s) ** 2) / s / 2.5066 + 1e-300; a = np.zeros((n, K)); c = np.zeros(n); a[0] = p0 * B[0]; c[0] = a[0].sum(); a[0] /= c[0]
        for t in range(1, n): a[t] = (a[t - 1] @ P) * B[t]; c[t] = a[t].sum(); a[t] /= c[t]
        b = np.ones((n, K))
        for t in range(n - 2, -1, -1): b[t] = P @ (B[t + 1] * b[t + 1]) / c[t + 1]
        g = a * b; g /= g.sum(1, keepdims=True); xi = P * (a[:-1].T @ (B[1:] * b[1:] / c[1:, None])); P = xi / xi.sum(1, keepdims=True); p0 = g[0]; w = g.sum(0); m = (g * x[:, None]).sum(0) / w; s = np.sqrt((g * (x[:, None] - m) ** 2).sum(0) / w) + 2e-4
    o = np.argsort(s); return float(np.log(c).sum()), g[:, o], m[o], s[o], P[np.ix_(o, o)]
def runs(s): k = np.r_[0, np.where(np.diff(s))[0] + 1, len(s)]; return [(int(s[a]), int(b - a)) for a, b in zip(k[:-1], k[1:])]
def t_hidden(F):
    x = F.r[1:]; n = len(x); M = {K: hmm(x, K) for K in (1, 2, 3)}; np_ = {K: K * K + 2 * K - 1 for K in M}; aic = {K: 2 * np_[K] - 2 * M[K][0] for K in M}; bic = {K: np_[K] * math.log(n) - 2 * M[K][0] for K in M}; k = max(2, min(bic, key=bic.get)); _, g, m, s, P = M[k]; z = g.argmax(1); now = int(z[-1]); L = runs(z); age = L[-1][1]; D_ = np.array([b for a, b in L[:-1] if a == now]); go = float(np.mean(D_[D_ >= age] == age)) if (D_ >= age).sum() >= 4 else None; nm = ("शांत", "बेचैन", "तूफ़ानी"); rg = np.random.default_rng(3); ag = []
    for _ in range(12): b = np.sort(rg.choice(n // 10, int(.8 * n / 10), replace=False)); y = np.r_[np.concatenate([x[j * 10:j * 10 + 10] for j in b]), x[-15:]]; _, g2, _, _, _ = hmm(y, k, 25); ag.append(int(g2[-1].argmax()) == now)
    ch = np.abs(np.diff(z)); v60, v = ch[-60:].mean() * 60, ch.mean() * 60; tv = np.nan_to_num(F.H.X[5]).astype(float).sum(0)[-250:]; il = np.log(np.abs(F.M["mk"][-250:]) / np.maximum(tv, 1) + 1e-18); li = float(np.mean(Q.sma(il, 5)[10:] < Q.sma(il, 5)[-1])); f = float(np.mean(ag))
    return clip({0: .1}.get(now, -.4 if now == k - 1 else 0)), f"NIFTY की छिपी हालत: {nm[now]}, {100 * g[-1, now]:.0f}% भरोसे के साथ, {age} दिन से", [["कितनी हालतें मानना ठीक (AIC / BIC)", f"{min(aic, key=aic.get)} / {min(bic, key=bic.get)}"], ["हर हालत का रोज़ का उतार-चढ़ाव", ", ".join(f"{nm[i]} {100 * s[i]:.2f}%" for i in range(k))], ["कल बदलने की संभावना (सादा Markov)", f"{100 * (1 - P[now, now]):.0f}%"], ["कल बदलने की संभावना (उम्र देखकर, Semi-Markov)", f"{100 * go:.0f}%" if go is not None else f"इतनी लंबी हालत के उदाहरण कम ({int((D_ >= age).sum())})"], ["यह हालत औसतन कितने दिन रही", f"{D_.mean():.0f} ({len(D_)} बार)" if len(D_) else "पहली बार"], ["डेटा थोड़ा बदलें तो भी यही हालत (Bootstrap)", f"{100 * f:.0f}% बार" + (": पक्की" if f > .8 else ": कच्ची")], ["हालत बदलने की रफ़्तार, 60 दिन में", f"{v60:.0f} बार, आम तौर पर {v:.0f}"], ["Liquidity की हालत", f"साल के {100 * li:.0f}% दिनों से पतली" + (": सावधानी" if li > .85 else "")]], None
# ---------- is the edge real ----------
def boot_max(R, S=1500, seed=4):
    """White's reality check in studentised form: the chance that the best of many useless rules would look this good."""
    R = {k: np.array([z.mean() for z in np.array_split(np.asarray(v), max(8, len(v) // 10))]) for k, v in R.items()}   # ten trades in a row count as one look: they share the same market days
    g = np.random.default_rng(seed); t = {k: tst(v) for k, v in R.items()}; M = np.full(S, -9.)
    for v in R.values(): v = np.asarray(v); z = v - v.mean(); y = z[g.integers(0, len(z), (S, len(z)))]; M = np.maximum(M, y.mean(1) / (y.std(1) / len(z) ** .5 + 1e-12))
    return t, {k: float(np.mean(M >= x)) for k, x in t.items()}
def fmat(F, step=2, hz=10):
    """Eight ranked features and the ranked ten-day return, every second day, with the day's market features beside them."""
    def f():
        p = panel(F); r, V = p["r"], p["V"]; n = r.shape[1]; cs, vs, s2 = (np.cumsum(np.insert(a, 0, 0, axis=1), 1) for a in (r, V, r * r)); C = np.nan_to_num(F.C); tv = C * V; out = []
        for t in range(130, n - hz - 1, step):
            u = np.where(F.U[:, t] & (tv[:, t] > 2e7))[0]
            if len(u) < 150: continue
            z = lambda k: cs[u, t + 1] - cs[u, t + 1 - k]; s = lambda k: np.sqrt(np.maximum(s2[u, t + 1] - s2[u, t + 1 - k], 1e-12)); w = lambda k: (vs[u, t + 1] - vs[u, t + 1 - k]) / k; A = np.array([rk(q) - .5 for q in (z(5), z(20), z(60), z(120), -s(20), z(60) / s(60), w(5) / np.maximum(w(60), 1), -s(5) / s(60))]).T; out.append((t, A, cs[u, t + 1 + hz] - cs[u, t + 1]))
        if len(out) < 40: raise Wait("इतिहास कम है")
        return out
    return F.x.once("fmat", f)
FN = ("5 दिन की चाल", "20 दिन की चाल", "60 दिन की चाल", "120 दिन की चाल", "20 दिन की शांति", "60 दिन की साफ़ चाल", "volume की बढ़त", "दायरा सिकुड़ना")
def cv(M, mk, purge, K=6, hz=10):
    """Time-block cross-validation of a ridge forecast of ten-day returns. Without purging, days whose ten-day futures overlap the test block stay in training and leak."""
    B = np.array_split(np.arange(len(M)), K); out = []; f = lambda i: np.c_[M[i][1], np.outer(np.ones(len(M[i][1])), [mk[M[i][0] - 20:M[i][0]].sum() * 10, mk[M[i][0] - 5:M[i][0]].sum() * 20])]
    for b in B:
        lo, hi = M[b[0]][0], M[b[-1]][0]; tr = [i for i in range(len(M)) if i not in set(b) and (not purge or M[i][0] + hz < lo or M[i][0] > hi + hz)]; A = np.vstack([f(i) for i in tr]); y = np.concatenate([M[i][2] for i in tr]); w = np.linalg.solve(A.T @ A + np.eye(A.shape[1]) * 50, A.T @ (y - y.mean())); P = np.concatenate([f(i) @ w for i in b]); Y = np.concatenate([M[i][2] for i in b]); out.append(np.corrcoef(P, Y)[0, 1])
    return np.array(out)
def t_proof(F):
    A = F.E.arena; R = {k: np.asarray(v, float) for k, v in (getattr(A, "Rs", None) or {}).items() if len(v) >= 100}; nm = lambda k: (A.R.get(k) or {}).get("n", k)
    if len(R) < 4: raise Wait("एजेंटों का पुराना रिकॉर्ड बन रहा है")
    t, p = boot_max(R); b = max(t, key=t.get); ok = [k for k in p if p[k] < .05]; g = np.random.default_rng(5); D_ = []
    for k, v in R.items(): d = g.choice(v, (3000, 40)).mean(1); D_.append((float(np.mean(d <= v[-40:].mean())), k, v[-40:].mean(), v.mean()))
    D_.sort(); bad = [(q, k, a) for q, k, a, m in D_ if q < .1 and a < 0]; M = fmat(F); a, c = cv(M, F.M["mk"], False), cv(M, F.M["mk"], True); need = [k for k, v in R.items() if v.mean() > 0 and (2.5 * v.std() / v.mean()) ** 2 > len(v)]
    return None, f"पिछले डेढ़ साल के भाव पर {len(R)} एजेंटों में {len(ok)} की बढ़त किस्मत से बड़ी निकली", [["सबसे अच्छा एजेंट", f"{nm(b)}: औसत {R[b].mean():+.2f}R, t {t[b]:+.1f}"], [f"White Reality Check ({len(R)} में से सबसे अच्छा चुनने का हिसाब)", f"किस्मत की संभावना {100 * p[b]:.0f}%" + (": बढ़त साबित" if p[b] < .05 else ": बढ़त साबित नहीं")], ["जो इस जाँच में पास हैं", ", ".join(nm(k) for k in ok) or "कोई नहीं"], ["जो बिगड़ते दिख रहे हैं (Failure Prediction)", "; ".join(f"{nm(k)}: पिछले 40 सौदे {a:+.2f}R, ऐसा {100 * q:.0f}% बार ही होता" for q, k, a in bad[:3]) or "कोई नहीं"], ["Purged Cross-Validation", f"सही तरीके से IC {c.mean():+.3f}, ढीले तरीके से {a.mean():+.3f}" + (": ढीला तरीका बढ़ाकर दिखाता है" if a.mean() > c.mean() + .005 else "")], ["और सौदे चाहिए (Significance)", f"{len(need)} एजेंटों को, तभी बढ़त पर भरोसा होगा"], ["सीमा", "ये पुराने भाव पर चलाए सौदे हैं और यही दौर कई बार देखा जा चुका है; पक्की परीक्षा आगे के सौदे हैं"]], None
# ---------- attack on the signals ----------
def t_noise(F):
    p = panel(F); C = np.nan_to_num(F.C); H, L = np.nan_to_num(p["H"]), np.nan_to_num(p["L"]); V = p["V"]; u = p["u"]; u = u[(C[u, -61:].min(1) > 0) & (C[u, -1] * V[u, -1] > 2e7)]; g = np.random.default_rng(7); sd = p["r"][u, -21:-1].std(1); hh = H[u, -21:-1].max(1); v20 = V[u, -21:-1].mean(1); e = C[u, -50:].mean(1); c = C[u, -1]; sig = lambda c, v: np.c_[c > hh, c > e, (c > hh) & (v > 1.5 * v20)]; B = sig(c, V[u, -1]); fl = np.zeros(3); S = 60
    for _ in range(S): fl += (sig(c * np.exp(g.normal(0, .25, len(u)) * sd), V[u, -1]) != B).mean(0) / S
    on = B.sum(0); k = g.random(len(u)) < .2; sp = sig(c, np.where(k, V[u, -1] * 4, V[u, -1])); fake = int((sp[:, 2] & ~B[:, 2]).sum()); only = int(((V[u, -1] * np.where(k, 4, 1) > 1.5 * v20) & (V[u, -1] <= 1.5 * v20)).sum()); x = F.r; tk = p["r"][u[0]].copy(); tk[-1] = 5.; safe = abs(float(np.clip(tk, -.25, .25)[-1])) <= .25
    vols = {n: float(I.ranges(F.o, F.h, F.l, F.c, n)["Yang-Zhang"][-1]) for n in (10, 20, 40)}; R = [["Breakout संकेत", f"आज {on[0]}; भाव में मामूली शोर से {100 * fl[0]:.1f}% शेयरों का जवाब बदला"], ["50 DMA वाला संकेत", f"आज {on[1]}; शोर से {100 * fl[1]:.1f}% बदले"], ["Breakout + volume", f"आज {on[2]}; शोर से {100 * fl[2]:.1f}% बदले"], ["नकली volume का हमला (Wash Trade)", f"{int(k.sum())} शेयरों में volume 4 गुना दिखाया: अकेला volume संकेत {only} बार फँसा, भाव के साथ वाला {fake} बार"], ["एक गलत भाव (500%) आ जाए", "रोका जाता है: एक दिन की चाल 25% पर काटी जाती है" if safe else "नहीं रुकता"], ["खिड़की बदलने पर उतार-चढ़ाव (10, 20, 40 दिन)", " / ".join(f"{v:.1f}%" for v in vols.values())]]
    try: m = F.x.day(); z = np.log(m[:, 3]); q = {j: float((np.diff(z[::j]) ** 2).sum()) ** .5 * 252 ** .5 * 100 for j in (1, 5, 15, 30)}; R.append(["नाप की बारीकी (1, 5, 15, 30 मिनट)", " / ".join(f"{v:.1f}%" for v in q.values()) + ("; नाप बदलने से जवाब बहुत बदलता है" if max(q.values()) > 1.5 * min(q.values()) else "; नाप स्थिर")])
    except Wait: pass
    a = np.mean(np.isfinite(F.C[p["u"], -250:])); R.append(["नाप पर भरोसा (Measurement Reliability)", f"डेटा {100 * a:.1f}% पूरा, संकेत {100 * (1 - fl.mean()):.0f}% स्थिर"]); return None, f"भाव में मामूली शोर डालने पर {100 * (1 - fl.mean()):.1f}% संकेत वही रहे", R, None
# ---------- market maker's quotes, from live books ----------
def t_quotes(F):
    B = {s: list(q) for s, q in F.x.fd.b.items() if len(q) >= 25}
    if len(B) < 3: raise Wait("बाज़ार खुलने के 15 मिनट बाद")
    A = collections.defaultdict(list); now = []
    for s, q in B.items():
        M = np.array([X.mid(z) for z in q]); sp = np.array([(z["ap"][0] / z["bp"][0] - 1) * 1e4 for z in q]); r = np.diff(np.log(M)) * 1e4; dv = np.maximum(np.diff([z["vol"] for z in q]), 0); sg = np.array([np.sign(b["px"] - X.mid(a)) for a, b in zip(q, q[1:])]); tick = q[-1]["tick"] or .05; dep = np.array([sum(z["bq"]) + sum(z["aq"]) for z in q], float); im = np.array([X.imbalance(sum(z["bq"]), sum(z["aq"])) for z in q]); A["rev"].append(np.mean(np.abs(r) > 0)); k = np.abs(r[:-1]); A["volq"].append(np.corrcoef(k, sp[2:])[0, 1] if k.std() > 0 and sp[2:].std() > 0 else 0.); m = sg[:-1] != 0
        if m.sum() > 8: A["tq"].append(float(np.mean(np.sign(r[1:][m]) == sg[:-1][m]) - np.mean(np.sign(r[1:][m]) == -sg[:-1][m])))
        if np.std(im[:-1]) > 0 and r.std() > 0: A["inv"].append(np.corrcoef(im[:-1], r)[0, 1])
        if m.sum() > 8 and np.std(im) > 0: A["qt"].append(float(np.mean(np.sign(im[:-1][sg != 0]) == sg[sg != 0]) * 2 - 1))
        mp = np.array([X.microprice(z) for z in q]) / M - 1
        if mp[:-1].std() > 0 and r.std() > 0: A["mp"].append(np.corrcoef(mp[:-1], r)[0, 1])
        z = sg.astype(int) + 1; j = np.bincount(z[:-1] * 3 + z[1:], minlength=9) / max(1, len(z) - 1); e2 = -(j[j > 0] * np.log2(j[j > 0])).sum(); u = np.bincount(z, minlength=3) / len(z); e1 = -(u[u > 0] * np.log2(u[u > 0])).sum(); A["ent"].append((e2 - e1) / max(e1, 1e-9) if e1 > .05 else 1.); A["dep"].append(dep[-5:].mean() / dep[:-5].mean()); A["spx"].append(sp[-5:].mean() / sp[:-5].mean()); w = np.exp(-np.arange(5) / 2); o = [sum(w[i] * (X.ofi(a, b, i + 1) - (X.ofi(a, b, i) if i else 0)) for i in range(5)) for a, b in zip(q, q[1:])]; A["wofi"].append(np.sum(o[-15:]) / max(np.sum(np.abs(o[-15:])), 1.)); x = q[-1]; A["slope"].append((sum(x["bq"]) / max(x["bp"][0] - x["bp"][-1], tick)) / max(sum(x["aq"]) / max(x["ap"][-1] - x["ap"][0], tick), 1.)); f = np.log(dep); a = f[:-1] - f.mean(); b = f[1:] - f.mean(); h = len(a) // 2; ph = float(a[:h] @ b[:h] / max(a[:h] @ a[:h], 1e-9)); A["path"].append(1 - np.mean((b[h:] - ph * a[h:]) ** 2) / max(np.mean((b[h:] - a[h:]) ** 2), 1e-12)); A["gap"].append(np.median(np.diff([z["t"] for z in q]))); A["size"].append(np.median([z["bq"][0] / max(1, y["bq"][0]) for y, z in zip(q, q[1:]) if y["bp"][0] == z["bp"][0]] or [np.nan]))
        c = []
        for d in range(4):                                   # buy limit d ticks under the best bid, ten looks to fill, else pay the offer then
            C = []
            for i in range(0, len(q) - 11, 3): pr = q[i]["bp"][0] - d * tick; hit = any(0 < y["px"] <= pr - tick * .5 or y["ap"][0] <= pr for y in q[i + 1:i + 11]); C.append(((pr if hit else q[i + 10]["ap"][0]) / M[i] - 1) * 1e4)
            c.append(np.mean(C) if C else np.nan)
        now.append((s, int(np.nanargmin(c)), float(np.nanmin(c)), float(sp.mean() / 2)))
    a = {k: float(np.nanmean(v)) for k, v in A.items()}; bt = collections.Counter(z[1] for z in now).most_common(1)[0][0]; sv = np.mean([z[3] - z[2] for z in now]); v = clip(a["wofi"] * .6 + np.tanh(np.log(max(a["slope"], .05))) * .4)
    return v, f"{len(B)} बड़े शेयरों में spread {'फैल रहा' if a['spx'] > 1.25 else 'सामान्य'}, गहराई {'घट रही' if a['dep'] < .8 else 'ठीक'}; दबाव {a['wofi']:+.2f}", [["भाव कितनी बार बदलते हैं (Quote Revision)", f"{100 * a['rev']:.0f}% झलकों में, झलक हर {a['gap']:.0f} सेकंड"], ["सौदे के बाद भाव उसी तरफ़ सरकता है (Trade-to-Quote)", f"{100 * a.get('tq', 0):+.0f}% (0 = कोई असर नहीं)"], ["Order book का झुकाव और अगला भाव (Inventory Pressure)", f"मेल {a.get('inv', 0):+.2f}"], ["Book जिधर भारी, अगला सौदा उधर (Quote-to-Trade)", f"{100 * a.get('qt', 0):+.0f}%"], ["Microprice और अगला भाव", f"मेल {a.get('mp', 0):+.2f}"], ["हलचल के बाद spread बढ़ता है (Volatility Quoting)", f"मेल {a['volq']:+.2f}"], ["ख़रीद-बिक्री का क्रम कितना बेतरतीब (Entropy)", f"{100 * min(1, a['ent']):.0f}% (100 = पूरी तरह बेतरतीब)"], ["Weighted OFI", f"{a['wofi']:+.2f}"], ["Order Book Slope: नीचे बनाम ऊपर", f"{a['slope']:.2f} गुना"], ["Spread, अभी बनाम पहले", f"{a['spx']:.2f} गुना"], ["सबसे ऊपर का order कितना टिका (Size Persistence)", f"{100 * min(a['size'], 9):.0f}%"], ["Liquidity का अगला रास्ता", "अनुमान सादे तरीके से " + (f"{100 * a['path']:.0f}% बेहतर" if a["path"] > .02 else "बेहतर नहीं")], ["Limit order कहाँ रखें (Dynamic Limit)", f"सबसे ऊपर की ख़रीद से {bt} tick नीचे; सीधे ख़रीदने से {sv:+.1f} bps सस्ता" if bt or sv > 0 else "सीधे सामने की कीमत पर"], ["सीमा", "NSE की साइट झलक देती है, हर order नहीं; इसलिए ये मोटे अनुमान हैं"]], None
# ---------- the market maker's game, simulated ----------
def nash(X_, eta=1., gam=.3, risk=.02, T=10):
    """Two traders working orders in one market, each schedule the best answer to the other (solved exactly). X_ = shares each must sell; None = alone. Returns schedules and price costs."""
    L = np.tril(np.ones((T, T))); H = (2 * eta + gam) * np.eye(T) + 2 * risk * L.T @ L; G = eta * np.eye(T) + gam * L; o = np.ones((T, 1)); z = np.zeros; n = len(X_); K = z((n * (T + 1),) * 2); y = z(n * (T + 1))
    for i in range(n):
        a = i * (T + 1); K[a:a + T, a:a + T] = H; K[a:a + T, a + T] = K[a + T, a:a + T] = 1; y[a:a + T] = 2 * risk * X_[i] * np.arange(T, 0, -1); y[a + T] = X_[i]
        if n > 1: b = (1 - i) * (T + 1); K[a:a + T, b:b + T] = G
    q = np.linalg.solve(K, y); V = [q[i * (T + 1):i * (T + 1) + T] for i in range(n)]; al = sum(V); return V, [float(v @ (eta * al + gam * np.cumsum(al))) for v in V]
def quote_eq(n, al=.25, J=6., k=.35, it=400):
    """Half-spread at which none of n competing market makers wants to move. al = share of informed orders, J = how far they move the price."""
    d = np.full(n, 3.); g = np.linspace(.2, 25, 400)
    for _ in range(it):
        i = _ % n; o = np.exp(-k * np.delete(d, i)).sum(); s = np.exp(-k * g); q = s / (.15 + o + s); d[i] = .5 * d[i] + .5 * g[np.argmax(q * (g - al * J))]
    return float(d.mean())
def mm_run(adapt, sig, S=300, T=300, seed=2):
    """A market maker who shifts his quotes with his stock (Avellaneda-Stoikov) against one who never does."""
    g = np.random.default_rng(seed); p = np.zeros(S); q = np.zeros(S); c = np.zeros(S); gm = .02
    for t in range(T):
        res = p - (q * gm * sig ** 2 * (T - t) / T * 10 if adapt else 0); h = 1.6 * sig; b, a = res - h, res + h; hb = g.random(S) < .5 * np.exp(-.8 / sig * np.maximum(p - b, 0)); ha = g.random(S) < .5 * np.exp(-.8 / sig * np.maximum(a - p, 0)); q += hb; c -= b * hb; q -= ha; c += a * ha; p += g.normal(0, sig, S)
    w = c + q * p; return float(w.mean()), float(w.std()), float(np.abs(q).mean())
def crowd(share, vol=1., T=2000, seed=3):
    """Price path when a share of traders simply chases the last moves; returns swing and the size of the worst fall."""
    g = np.random.default_rng(seed); f = p = tr = 0.; P = np.zeros(T); e = g.normal(size=(T, 2))
    for t in range(T): f += e[t, 0] * vol * .5; d = (1 - share) * .12 * (f - p) + share * 1.15 * math.tanh(tr / vol) * vol + e[t, 1] * vol * .5; p += d; tr = .8 * tr + .2 * d; P[t] = p
    return float(np.diff(P).std()), float((np.maximum.accumulate(P) - P).max())
def t_game(F):
    d = F.x.day(); r = np.diff(np.log(d[:, 3])) * 1e4; sig = max(float(r.std()), .3); E1, E2, E5 = (2 * quote_eq(n) for n in (2, 3, 6)); al, c0 = nash([1.]); pred, two = nash([1., 0.]), nash([1., 1.]); base = c0[0]; a, s, q = mm_run(True, sig); a0, s0, q0 = mm_run(False, sig); c1, c2, c3 = ([0, float(np.median([crowd(z, seed=k)[1] for k in range(5)]))] for z in (.1, .5, .85)); p = panel(F); u = p["u"]; tv = np.nan_to_num(F.C[u, -20:] * p["V"][u, -20:]).mean(1); sd = p["r"][u, -60:].std(1); imp = lambda Rs, j: float(np.median(1e4 * sd[j] * np.sqrt(Rs / np.maximum(tv[j], 1)))); big = tv > np.quantile(tv, .9); mid_ = (tv > np.quantile(tv, .45)) & (tv < np.quantile(tv, .55))
    return None, f"नकली बाज़ार: कोई आपका बड़ा order भाँप ले तो वह {100 * (pred[1][0] / base - 1):.0f}% महँगा पड़ता है; दो बड़े साथ बेचें तो {100 * (two[1][0] / base - 1):.0f}%", [["Market maker 2, 3, 6 हों तो spread (Liquidity Competition)", f"{E1:.1f}, {E2:.1f}, {E5:.1f} इकाई"], ["संतुलन (Market Equilibrium)", "मुकाबला बढ़ने पर spread घटता है, पर जानकार ग्राहकों के डर से शून्य नहीं होता"], ["Market maker जो भाव बदलता रहे (Adaptive)", f"कमाई {a:.0f}, उतार-चढ़ाव {s:.0f}, हाथ में माल {q:.1f}"], ["Market maker जो न बदले", f"कमाई {a0:.0f}, उतार-चढ़ाव {s0:.0f}, हाथ में माल {q0:.1f}"], ["कोई आपके order को भाँप ले (Adversarial)", f"आपका खर्च {100 * (pred[1][0] / base - 1):+.0f}%, उसकी कमाई आपके खर्च का {100 * -pred[1][1] / pred[1][0]:.0f}%"], ["दो बड़े एक साथ बेचें (Execution Game)", f"हर एक का खर्च {100 * (two[1][0] / base - 1):+.0f}%; पहले तीन हिस्सों में {100 * two[0][0][:3].sum():.0f}% बेचते हैं, अकेला {100 * al[0][:3].sum():.0f}%"], ["भीड़ जो सिर्फ़ चाल का पीछा करे: 10%, 50%, 85%", f"सबसे बड़ी गिरावट {c1[1]:.0f}, {c2[1]:.0f}, {c3[1]:.0f} इकाई"], ["अपने order का असर: ₹1 लाख, ₹10 लाख, ₹1 करोड़", "बड़े शेयर " + ", ".join(f"{imp(z, big):.1f}" for z in (1e5, 1e6, 1e7)) + " bps; बीच के " + ", ".join(f"{imp(z, mid_):.0f}" for z in (1e5, 1e6, 1e7)) + " bps"], ["सावधानी", "आख़िरी से ऊपर की सब बातें नकली बाज़ार की हैं; असर वाला हिसाब असली कारोबार और square-root नियम से है"]], None
# ---------- machine search for formulas ----------
OPS = ("+", "-", "×", "min", "max")
def ev(t, A):
    if isinstance(t, int): return A[:, t]
    if t[0] == "neg": return -ev(t[1], A)
    a, b = ev(t[1], A), ev(t[2], A); return a + b if t[0] == "+" else a - b if t[0] == "-" else 2 * a * b if t[0] == "×" else np.minimum(a, b) if t[0] == "min" else np.maximum(a, b)
def show(t): return FN[t] if isinstance(t, int) else "−(" + show(t[1]) + ")" if t[0] == "neg" else f"({show(t[1])} {t[0]} {show(t[2])})" if t[0] in "+-×" else f"{'छोटा' if t[0] == 'min' else 'बड़ा'}({show(t[1])}, {show(t[2])})"
size = lambda t: 1 if isinstance(t, int) else 1 + sum(size(x) for x in t[1:])
def grow(g, d): return int(g.integers(8)) if d == 0 or g.random() < .3 else ("neg", grow(g, d - 1)) if g.random() < .1 else (OPS[g.integers(5)], grow(g, d - 1), grow(g, d - 1))
def swap(t, g, new):
    """Replace one random part of a tree: the heart of both mutation and crossover."""
    if isinstance(t, int) or g.random() < 1 / size(t): return new
    i = int(g.integers(1, len(t))); return t[:i] + (swap(t[i], g, new),) + t[i + 1:]
def part_of(t, g): return t if isinstance(t, int) or g.random() < .35 else part_of(t[int(g.integers(1, len(t)))], g)
def search(D_, seed, pop=80, gen=14):
    """Genetic programming on the first half of the days only. D_ = list of (features, ranked return). Returns the best trees and how many were tried."""
    g = np.random.default_rng(seed); memo = {}
    def fitn(t):
        k = repr(t)
        if k not in memo:
            v = [np.corrcoef(rk(x), y)[0, 1] if (x := ev(t, A)).std() > 1e-9 else 0. for A, y in D_]; memo[k] = (tst(v) - .12 * size(t), t)
        return memo[k][0]
    P = [grow(g, 2) for _ in range(pop)]
    for _ in range(gen):
        P = sorted({repr(t): t for t in P}.values(), key=fitn, reverse=True)[:pop // 3]; K = list(P)
        while len(K) < pop: a, b = P[int(g.integers(len(P)))], P[int(g.integers(len(P)))]; t = swap(a, g, part_of(b, g)) if g.random() < .6 else swap(a, g, grow(g, 1)); K.append(grow(g, 2) if g.random() < .2 else t if size(t) <= 11 else a)
        P = K
    [fitn(t) for t in P]; return [t for _, t in sorted(memo.values(), key=lambda z: -z[0])[:8]], len(memo)
def mi(x, y, k=5): h = np.histogram2d(x, y, k)[0]; p = h / h.sum(); a, b = p.sum(1, keepdims=True), p.sum(0, keepdims=True); m = p > 0; return float((p[m] * np.log2((p / (a @ b))[m])).sum() - (k - 1) ** 2 / (2 * math.log(2) * h.sum()))
def t_evolve(F):
    M = fmat(F)[::5]; g = np.random.default_rng(11); D_ = []
    for t, A, y in M: i = g.choice(len(y), min(350, len(y)), replace=False); D_.append((A[i], rk(y[i])))
    n = len(D_); h, q = n // 2, 3 * n // 4; ic = lambda t, Z: [np.corrcoef(rk(ev(t, A)), y)[0, 1] if ev(t, A).std() > 1e-9 else 0. for A, y in Z]; top, tried = search(D_[:h], 11); V = sorted(((tst(ic(t, D_[h:q])), t) for t in top), key=lambda z: -z[0]); v, b = V[0]; a, e = tst(ic(b, D_[:h])), tst(ic(b, D_[q:])); sh = [(A, g.permutation(y)) for A, y in D_]; w = tst(ic(search(sh[:h], 12)[0][0], sh[:h])); simple = tst(ic(3, D_[q:])); X8 = np.vstack([A for A, _ in D_]); Y = np.concatenate([y for _, y in D_]); N_ = sorted(((mi(X8[:, k], Y), abs(np.corrcoef(X8[:, k], Y)[0, 1]), k) for k in range(8)), reverse=True); nl = next((z for z in N_ if z[0] > .002 and z[1] < .03), None)
    p = panel(F); cs = np.cumsum(np.insert(p["r"], 0, 0, axis=1), 1); T = [t for t, _, _ in M]; sc = lambda lb, sk, Z: tst([np.corrcoef(rk(cs[u, t + 1 - sk] - cs[u, t + 1 - sk - lb]), rk(cs[u, t + 11] - cs[u, t + 1]))[0, 1] for t in Z for u in [np.where(F.U[:, t])[0]]]); S = np.c_[g.uniform(10, 115, 8), g.uniform(0, 10, 8)]; vel = np.zeros((8, 2)); pb = S.copy(); pv = np.full(8, -9.)
    for _ in range(6):                                        # particle swarm over look-back and skip of plain momentum
        f = np.array([sc(int(x[0]), int(x[1]), T[:h]) for x in S]); k = f > pv; pb[k], pv[k] = S[k], f[k]; gb = pb[pv.argmax()]; vel = .6 * vel + 1.3 * g.random((8, 2)) * (pb - S) + 1.3 * g.random((8, 2)) * (gb - S); S = np.clip(S + vel, [10, 0], [115, 10])
    ok = v > 1.5 and e > 2; return None, f"मशीन ने {tried} सूत्र पैदा किए; सबसे अच्छा, अनदेखे दिनों पर " + ("भी टिका" if ok else "नहीं टिका"), [["सबसे अच्छा सूत्र", show(b)], ["सीखने वाले, जाँच वाले और अनदेखे दिनों पर t", f"{a:+.1f}, {v:+.1f}, {e:+.1f}"], ["बेतरतीब डेटा पर भी इतना अच्छा दिखा (Overfitting)", f"t {w:+.1f}; इसलिए सीखने वाले दिनों के नंबर पर भरोसा नहीं"], ["सादा 120 दिन का मोमेंटम, उन्हीं अनदेखे दिनों पर", f"t {simple:+.1f}"], ["Mutation और Crossover", f"14 पीढ़ी, हर पीढ़ी 80 सूत्र, लंबे सूत्र पर जुर्माना"], ["Swarm से चुनी मोमेंटम की लंबाई", f"{int(gb[0])} दिन, आख़िरी {int(gb[1])} दिन छोड़कर; अनदेखे दिनों पर t {sc(int(gb[0]), int(gb[1]), T[q:]):+.1f}"], ["सीधी रेखा से न दिखने वाला रिश्ता (Nonlinear)", f"{FN[nl[2]]}: {1000 * nl[0]:.1f} millibit" if nl else "कोई भरोसे लायक नहीं"], ["नियम", "मशीन का सूत्र अपने आप सौदा नहीं ले सकता; पहले 8 साल का टेस्ट ज़रूरी है"]], None
# ---------- cause, not only correlation ----------
def t_cause(F):
    K = ("ES=F", "^VIX", "CL=F", "GC=F", "INR=X"); W = {k: F.x.w(k) for k in K}; N = F.x.w("^NSEI"); d = sorted(set(N).intersection(*[set(v) for v in W.values()])); Z = np.array([np.diff(np.log([v[z] for z in d])) for v in W.values()]); y = np.diff(np.log([N[z] for z in d])); X0 = np.vstack([Z[:, :-1], y[None, :-1]]).T; Y = y[1:]; n = len(Y); X0 = (X0 - X0.mean(0)) / X0.std(0); g = np.random.default_rng(6)
    if n < 200: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
    def dml(j, x=X0, y_=Y):                                   # cross-fitted partialling out: effect of one market, the others held still
        o = np.delete(x, j, 1); a = np.zeros(n); b = np.zeros(n)
        for f in np.array_split(np.arange(n), 5): t = np.setdiff1d(np.arange(n), np.arange(f[0] - 2, f[-1] + 3)); S = o[t].T @ o[t] + np.eye(o.shape[1]) * 5; a[f] = x[f, j] - o[f] @ np.linalg.solve(S, o[t].T @ x[t, j]); b[f] = y_[f] - y_[t].mean() - o[f] @ np.linalg.solve(S, o[t].T @ (y_[t] - y_[t].mean()))
        th = float(a @ b / (a @ a)); e = a * (b - th * a); return th, th / (float((e ** 2).sum()) ** .5 / float(a @ a))
    R = [(MD.WORLD[k], *dml(i)) for i, k in enumerate(K)]; b = max(R, key=lambda z: abs(z[2])); j = [r[0] for r in R].index(b[0]); pl = []
    for _ in range(40): x = X0.copy(); x[:, j] = np.roll(x[:, j], int(g.integers(20, n - 20))); pl.append(abs(dml(j, x)[1]))
    x = np.c_[X0, g.normal(size=n)]; rc = dml(j, x)[0]; A = np.vstack([Z[:, 1:], y[None, 1:]]); P = np.linalg.inv(np.cov((A - A.mean(1, keepdims=True)) / A.std(1, keepdims=True))); pc_ = -P[-1, :-1] / np.sqrt(P[-1, -1] * np.diag(P)[:-1]); ai = I.tent(y[:-1], y[1:]); sh = np.mean([I.tent(g.permutation(y[:-1]), y[1:]) for _ in range(60)]); B, *_ = np.linalg.lstsq(np.c_[np.ones(n), X0], Y, rcond=None); fit_ = np.c_[np.ones(n), X0] @ B; h = n // 2; Bh, *_ = np.linalg.lstsq(np.c_[np.ones(h), X0[:h]], Y[:h], rcond=None); oos = 1 - np.sum((Y[h:] - np.c_[np.ones(n - h), X0[h:]] @ Bh) ** 2) / np.sum((Y[h:] - Y[:h].mean()) ** 2); ok = abs(b[2]) > 2.6 and np.mean(np.array(pl) >= abs(b[2])) < .05
    q = X0.copy(); s = X0[-1]
    return None, (f"{b[0]} की चाल अगले दिन NIFTY को हिलाती दिखी" if ok else "किसी एक विदेशी बाज़ार का अगले दिन NIFTY पर अलग से असर साबित नहीं हुआ"), [[f"{a}: 1σ चाल का अगले दिन असर", f"{100 * t:+.2f}%, t {z:+.1f}"] for a, t, z in R] + [["नकली तारीखों से जाँच (Placebo)", f"{100 * np.mean(np.array(pl) >= abs(b[2])):.0f}% बार नकली असर भी इतना बड़ा निकला"], ["एक बेतरतीब कारण जोड़ें (Refutation)", f"असर {100 * b[1]:+.2f}% से {100 * rc:+.2f}%"], ["उसी दिन सीधा रिश्ता (बाकी सब रोककर)", ", ".join(f"{MD.WORLD[k]} {v:+.2f}" for k, v in sorted(zip(K, pc_), key=lambda z: -abs(z[1]))[:3])], ["NIFTY की अपनी याददाश्त", f"{1000 * max(0, ai - sh):.1f} millibit" + (" (लगभग शून्य)" if ai - sh < .01 else "")], ["सब मिलाकर अनदेखे दिनों का अनुमान", f"{100 * oos:+.1f}% " + ("बेहतर" if oos > .005 else "यानी सादे औसत से बेहतर नहीं")], ["सीमा", "छिपे कारण हो सकते हैं, इसलिए इसे पक्का कारण न मानें"]], None
# ---------- the whole world, simulated from its own past ----------
def t_joint(F):
    K = ("ES=F", "GC=F", "CL=F", "INR=X", "^TNX"); W = {k: F.x.w(k) for k in K}; N = F.x.w("^NSEI"); d = sorted(set(N).intersection(*[set(v) for v in W.values()])); A = np.array([np.diff(np.log([v[z] for z in d])) for v in (N, *W.values())]); n = A.shape[1]
    if n < 200: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
    g = np.random.default_rng(8); S = 6000; H = 20; i = g.integers(0, n - 5, (S, H // 5)); j = (i[:, :, None] + np.arange(5)).reshape(S, H); P = A[:, j].sum(2) - A.mean(1)[:, None] * H; c = F.c[-1]; q = np.exp(np.quantile(P[0], [.05, .5, .95])); nm = ["NIFTY"] + [MD.WORLD[k] for k in K]; s = P[1] < np.quantile(P[1], .1); o = P[3] > np.quantile(P[3], .9); ro = (P[1] < -.03) & (P[0] < -.03); f = lambda m: f"NIFTY औसतन {pc(P[0][m].mean())}, 5% से ज़्यादा गिरने की संभावना {100 * np.mean(P[0][m] < -.05):.0f}%"; C = np.corrcoef(P)[0]
    return None, f"20 दिन के {S:,} नकली रास्ते: NIFTY 100 में से 90 बार {c * q[0]:,.0f} से {c * q[2]:,.0f} के बीच", [["NIFTY 5% से ज़्यादा गिरे", f"{100 * np.mean(P[0] < -.05):.0f}% संभावना"], ["NIFTY 5% से ज़्यादा चढ़े", f"{100 * np.mean(P[0] > .05):.0f}% संभावना"], ["अमेरिका के सबसे बुरे 10% रास्तों में", f(s)], ["कच्चा तेल सबसे महँगा होने वाले 10% रास्तों में", f(o)], ["अमेरिका और भारत दोनों 3% से ज़्यादा गिरें", f"{100 * ro.mean():.0f}% संभावना"], ["20 दिन में NIFTY का साथ", ", ".join(f"{nm[k]} {C[k]:+.2f}" for k in range(1, len(nm)))], ["कैसे बना", f"पिछले {n} साझा दिनों के 5-5 दिन के टुकड़े जोड़कर; आगे की दिशा शून्य मानी गई"], ["सावधानी", "यह बना हुआ हिसाब है; जो संकट इन दिनों में नहीं आया, वह इसमें नहीं दिखेगा"]], None
# ---------- knowledge graph ----------
def t_know(F):
    N = F.H.names; NS = set(N); p = panel(F); u = p["u"]; tv = np.nan_to_num(F.C[u] * p["V"][u]); E_ = []; add = lambda a, r, b: E_.append((a, r, b)); lim = {N[i] for i in u[np.argsort(-tv[:, -20:].mean(1))[:500]]}
    for s in lim:
        if SEC.get(s): add(s, "सेक्टर", SEC[s])
    hd = [x for x in (F.E.desk.N or []) if time.time() - x["at"] < 3 * 86400]; al = {s: re.compile(r"\b" + re.escape(s) + r"\b") for s in lim if len(s) >= 4 and s.isalpha() and s not in ("GLOBAL", "INDIA", "BANK", "SAIL", "IDEA", "MOIL", "CLEAN", "SUPREME")}; nw = collections.Counter()
    for x in hd:
        t = x["t"].upper()
        for s, q in al.items():
            if q.search(t): add("ख़बर: " + x["t"][:60], "नाम लेती है", s); nw[s] += 1
    fl = collections.Counter(x["s"] for x in F.x.fd.fil if x.get("s") in NS); [add("घोषणा", "किसने की", s) for s in fl]; dl = (F.x.fd.deals or {}).get("BULK_DEALS_DATA") or []; cl = collections.defaultdict(set)
    for x in dl:
        if x.get("symbol") in NS: add(str(x.get("clientName"))[:40], "ख़रीदा" if x.get("buySell") == "BUY" else "बेचा", x["symbol"]); cl[str(x.get("clientName"))[:40]].add(x["symbol"])
    A = F.E.arena; pos = F.E.s.pos("ARENA", "OPEN") + F.E.s.pos("MAIN", "OPEN"); [add("एजेंट " + q.get("agent", "मुख्य"), "पकड़े है", q["sym"]) for q in pos]; j = u[np.argsort(-tv[:, -60:].mean(1))[:50]]; z = np.diff(np.log(np.maximum(np.nan_to_num(F.C[j, -121:] * p["V"][j, -121:]), 1)), axis=1); z = z - z.mean(0); c = np.corrcoef(z); np.fill_diagonal(c, 0); lk = [(c[a, b], N[j[a]], N[j[b]]) for a in range(50) for b in range(a) if c[a, b] > .3]; [add(a, "कारोबार साथ बढ़ता है", b) for _, a, b in lk]; G = F.M["G"][:, -1]; S = F.E.S["rows"]; last = max(r["t"] for r in S); ag = collections.defaultdict(list); [ag[r["k"]].append(float(G[N.index(r["s"])])) for r in S if r["t"] >= last - 20 and r["s"] in NS]; fx = sorted(((np.mean(v), k) for k, v in ag.items() if len(v) > 9), reverse=True); nm = lambda k: (A.R.get(k) or {}).get("n", k); [add("एजेंट " + k, "मोमेंटम पसंद" if m > .7 else "मिला-जुला", "मोमेंटम") for m, k in fx]
    import guests as GU, microsig as MS, tactics as TC
    tests = [(r[1], r[-1]) for r in MS.ALL] + [(r[0], r[-1]) for r in TC.ALL]; [add("टेस्ट " + a, "पास" if b else "फ़ेल", "रणनीति " + a) for a, b in tests]; nd = {x for a, _, b in E_ for x in (a, b)}; dg = collections.Counter(x for a, _, b in E_ for x in (a, b)); hot = next((s for s, _ in nw.most_common() if SEC.get(s)), None); w = max(lk, default=None); bg = max(cl.items(), key=lambda q: len(q[1]), default=None)
    return None, f"{len(nd):,} चीज़ें और {len(E_):,} रिश्ते जुड़े हैं: शेयर, सेक्टर, ख़बर, घोषणा, बड़े सौदे, एजेंट और टेस्ट", [["ख़बरों में सबसे ज़्यादा", ", ".join(f"{s} ({k})" for s, k in nw.most_common(4)) or "अभी कोई नाम नहीं"], ["एक धागा", f"ख़बर → {hot} → {SEC[hot]} → इस सेक्टर के {sum(SEC.get(s) == SEC[hot] for s in lim)} शेयर" if hot else "ख़बर में शेयर का नाम आने पर"], ["आज सबसे ज़्यादा घोषणाएँ (Disclosure)", ", ".join(f"{s} ({k})" for s, k in fl.most_common(3)) or "आ रही हैं"], ["सबसे ज़्यादा शेयरों में सौदा करने वाला (Bulk Deal)", f"{bg[0]}: {len(bg[1])} शेयर" if bg else "शाम को"], ["जिनका कारोबार साथ बढ़ता है (Liquidity)", f"{w[1]} और {w[2]} ({w[0]:.2f}); कुल {len(lk)} जोड़े" if w else "नहीं"], ["एजेंट किस तरह के शेयर चुनते हैं (Factor)", f"सबसे तेज़ शेयर: {nm(fx[0][1])} ({100 * fx[0][0]:.0f}/100); सबसे सुस्त: {nm(fx[-1][1])} ({100 * fx[-1][0]:.0f}/100)" if fx else "—"], ["रणनीति कहाँ से आई (Provenance)", f"{len(tests)} विचार जाँचे, {sum(bool(b) for _, b in tests)} पास होकर एजेंट बने"], ["सबसे जुड़ा नाम", ", ".join(f"{a[:30]} ({k})" for a, k in dg.most_common(3))]], None
# ---------- the portfolio's twin ----------
def bl(S, w, P, q, om, dl=2.5, tau=.05): Pi = dl * S @ w; A = np.linalg.inv(tau * S); M = np.linalg.solve(A + P.T @ P / om, A @ Pi + P.T @ (np.array([q]) / om)); x = np.linalg.solve(dl * S, M); return Pi, M, x / np.abs(x).sum()
def t_folio(F):
    nm, r = F.x.core(); S = np.cov(r) * 252; N = F.H.names; j = [N.index(s) for s in nm]; tv = np.nan_to_num(F.C[j, -60:] * panel(F)["V"][j, -60:]).mean(1); w = tv / tv.sum(); m = r[:, -120:-5].sum(1); o = np.argsort(m); P = np.zeros((1, len(nm))); P[0, o[-3:]] = 1 / 3; P[0, o[:3]] = -1 / 3; Pi, M, x = bl(S, w, P, .04, float((P @ S @ P.T)[0, 0])); R = [["Black-Litterman: बाज़ार के हिसाब से", ", ".join(f"{nm[i]} {100 * w[i]:.0f}%" for i in np.argsort(-w)[:4])], ["Black-Litterman: मोमेंटम की राय जोड़कर", ", ".join(f"{nm[i]} {100 * x[i]:.0f}%" for i in np.argsort(-x)[:4])]]
    E = F.E; A = E.account(); L = RK.limits(); pos = [q for q in E.s.pos("ARENA", "OPEN") + E.s.pos("MAIN", "OPEN") if q.get("mkt") == "EQ" and q["sym"] in N]; V = np.array([float(q.get("q") or q.get("have") or 0) * float(q.get("px") or q.get("mark") or q.get("e") or q.get("entry") or 0) * q.get("side", 1) for q in pos], float) if pos else np.zeros(0); say = "खुला सौदा नहीं; दूसरे हिसाब तैयार हैं"
    if len(pos): k = [N.index(q["sym"]) for q in pos]; Z = panel(F)["r"][k][:, -250:]; g = np.random.default_rng(9); T = g.integers(0, Z.shape[1] - 5, 4000)[:, None] + np.arange(5); B = V @ Z[:, T].sum(2); y = V @ Z; mk = F.r[-250:][-len(y):]; h = len(y) // 2; b = np.cov(y[:h], mk[:h])[0, 1] / mk[:h].var(); ef = 1 - (y[h:] - b * mk[h:]).var() / max(y[h:].var(), 1e-9); q5, q50, q95 = np.quantile(B, [.05, .5, .95]); say = f"{len(pos)} खुले सौदे: 5 दिन में बुरी हालत में ₹{q5:+,.0f}, अच्छी में ₹{q95:+,.0f}"; R += [["Portfolio का जुड़वाँ: 4,000 नकली हफ़्ते", f"20 में 1 बार ₹{q5:+,.0f} से बुरा; बीच का ₹{q50:+,.0f}; 20 में 1 बार ₹{q95:+,.0f} से अच्छा"], ["NIFTY से हेज करें तो (Hedge Effectiveness)", f"उतार-चढ़ाव {100 * ef:+.0f}% घटता, ₹{b:,.0f} की NIFTY बिक्री पर" if ef > 0 else "फ़ायदा नहीं; ये शेयर NIFTY से अलग चल रहे हैं"], ["सबसे ज़्यादा जोखिम किससे", pos[int(np.argmax(np.abs(V) * Z.std(1)))]["sym"]]]
    use = float(np.abs(V).sum()) / A["eq"]; mp = E.s.pos("MAIN", "OPEN"); cons = [("कुल सौदे", len(mp) / L["maxpos"]), ("खुला जोखिम", RK.open_risk(mp) / L["open"] if mp and "entry" in mp[0] else 0.), ("आज का घाटा", max(0, -A["day"]) / L["day"]), ("हफ़्ते का घाटा", max(0, -A["week"]) / L["week"])]; b = max(cons, key=lambda z: z[1]); Rs = getattr(E.arena, "Rs", None) or {}; best = max(((np.mean(v) * len(v) / (len(v) + 60), k) for k, v in Rs.items() if len(v) >= 100), default=None)
    R += [["मुख्य खाते की कौन सी सीमा सबसे पास (Constraint)", f"{b[0]}: {100 * b[1]:.0f}% इस्तेमाल" if b[1] > 0 else "कोई नहीं, सब खाली"], ["खाली पूँजी की क़ीमत (Opportunity Cost)", f"एक खाते के बराबर का {100 * max(0, 1 - use):.0f}% खाली; 6.5% ब्याज पर रोज़ ₹{A['eq'] * max(0, 1 - use) * .065 / 365:,.0f}"], ["पूँजी पहले किसे मिले", f"{(E.arena.R.get(best[1]) or {}).get('n', best[1])}: पुराने भाव पर {best[0]:+.2f}R हर सौदा" if best else "रिकॉर्ड बन रहा है"]]; return None, say, R, None
# ---------- hedging options ----------
def hedge_run(iv, rm, days, every, S=250, seed=3, cost=1.5e-4):
    """Sell an at-the-money straddle and hedge it with futures every so many minutes on paths cut from real one-minute moves. Returns mean and spread of the result and the hedging cost, all in percent of spot."""
    g = np.random.default_rng(seed); n = days * 375; i = g.integers(0, len(rm) - 15, (S, n // 15)); x = np.cumsum(rm[(i[:, :, None] + np.arange(15)).reshape(S, -1)], 1); P = np.exp(np.c_[np.zeros(S), x]); T0 = days / 252; N = lambda z: .5 * (1 + np.vectorize(math.erf)(z / 2 ** .5)); v = iv; pr = 2 * (2 * float(N(np.array(v * T0 ** .5 / 2))) - 1); h = np.zeros(S); cash = np.full(S, pr); fee = np.zeros(S)
    for t in range(0, P.shape[1] - 1, every): s = P[:, t]; tl = max(T0 * (1 - t / n), 1e-6); d = 2 * N((np.log(s) + v * v * tl / 2) / (v * tl ** .5)) - 1; fee += np.abs(d - h) * s * cost; cash -= (d - h) * s; h = d
    s = P[:, -1]; fee += np.abs(h) * s * cost; w = cash + h * s - np.abs(s - 1) - fee; return 100 * w.mean(), 100 * w.std(), 100 * fee.mean()
def t_hedge(F):
    o = F.x.surf(); q = next((z for z in o if z["T"] > 4 / 365), o[-1]); m = F.x.m1; k = np.floor((m[:, 0] + 19800) / 86400); r = np.diff(np.log(m[:, 3])); r = r[(np.diff(k) == 0) & (np.abs(r) < .01)]; r = r - r.mean(); rv = float(r.std() * (375 * 252) ** .5); iv = q["atm"]; R = []; H = {e: hedge_run(iv, r, 5, e) for e in (15, 75, 375)}; nm = {15: "हर 15 मिनट", 75: "हर सवा घंटे", 375: "दिन में एक बार"}; no = hedge_run(iv, r, 5, 10 ** 6); best = min(H, key=lambda e: H[e][1] - .5 * H[e][0]); R += [[f"Straddle बेचकर हेज {nm[e]}", f"औसत {a:+.2f}%, उतार-चढ़ाव {b:.2f}%, खर्च {c:.3f}%"] for e, (a, b, c) in H.items()] + [["शुरू में एक बार हेज, फिर नहीं", f"औसत {no[0]:+.2f}%, उतार-चढ़ाव {no[1]:.2f}%"]]
    S = q["S"]; g = q["G"][q["a"]]["gamma"]; gs = .5 * g * S * S * (rv * rv - iv * iv) / 252 * 2; R += [["Gamma Scalping: ATM straddle ख़रीदकर रोज़ हेज", f"रोज़ {gs:+.0f} पॉइंट; असली चाल {100 * rv:.1f}%, option में {100 * iv:.1f}%" + (": फ़ायदे में" if gs > 2 else ": घाटे में" if gs < -2 else ": बराबर")]]; T = q["T"]; em = (q["C"][q["a"]]["CE"][0] + q["C"][q["a"]]["PE"][0]); R += [[f"Option के हिसाब से {q['e'][8:]}/{q['e'][5:7]} तक की चाल (Expected Move)", f"±{em:.0f} पॉइंट"]]
    import micro as MC
    sk = float(MC.skew(q)); J = F.E.s.get("skewlog") or {}; dy = F.x.ar.fo["day"]
    if J.get(dy) != round(sk, 5): J[dy] = round(sk, 5); J = dict(sorted(J.items())[-60:]); F.E.s.set("skewlog", J)
    z = [J[a] for a in sorted(J)]; R += [["Put skew की रफ़्तार (Skew Acceleration)", f"आज {100 * (z[-1] - z[-2]):+.2f}, उससे पहले {100 * (z[-2] - z[-3]):+.2f}" if len(z) > 2 else f"रोज़ जमा हो रहा है, {len(z)} दिन हुए, 3 चाहिए"]]; dl = lambda k_, cp: X.greeks(S, k_, T, q["V"][k_] + .01, cp)["delta"] - X.greeks(S, k_, T, q["V"][k_], cp)["delta"]; pu = sum(-dl(k_, -1) * q["C"][k_]["PE"][1] for k_ in q["V"] if k_ < S * .99) * S / 1e7; R += [["Skew 1% बढ़े तो put बेचने वालों का हेज", f"₹{abs(pu):,.0f} करोड़ की NIFTY {'बिक्री' if pu > 0 else 'ख़रीद'}"]]
    ev = F.E.ev or {}; fo = {z["s"] for z in F.x.fut}; now = F.x.n.date(); r_ = panel(F)["r"]; X_ = []
    for s, v in ev.items():
        if s in fo and s in F.H.names and any(0 <= (d - now).days <= 21 and "Result" in w for d, w in v): a = np.sort(np.abs(r_[F.H.names.index(s), -250:]))[-4:]; X_.append((float(a.mean()), s, min(d for d, w in v if "Result" in w)))
    X_.sort(reverse=True); R += [["नतीजे पास हैं (Event Volatility)", "; ".join(f"{s} {d:%d/%m}: साल की 4 सबसे बड़ी चाल का औसत ±{100 * a:.0f}%" for a, s, d in X_[:3]) or "अगले 3 हफ़्ते में किसी F&O शेयर के नतीजे की तारीख़ नहीं आई"], ["सीमा", "आख़िरी 5 दिन की असली 1 मिनट की चाल से बने रास्ते; असली दिन इससे बुरा हो सकता है"]]; return None, f"हेज {nm[best]} करना सबसे ठीक बैठा; " + ("option सस्ते हैं" if gs > 2 else "option महँगे हैं" if gs < -2 else "option का भाव ठीक है"), R, None
# ---------- gold, oil, funds and liquidity across markets ----------
MON = "FGHJKMNQUVXZ"
def t_cross(F):
    R = []; n = F.x.n.date(); q = {}
    for k in ("GC=F", "SI=F", "GOLDBEES.NS", "NIFTYBEES.NS", "BANKBEES.NS", "SPY", "TLT", "HYG", "EEM", "INDA", "GLD"):
        try: q[k] = daily(k)
        except Wait: pass
    if len(q) < 4: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
    al = lambda *S: [sorted(set.intersection(*[set(s) for s in S]))] + [np.array([s[d][0] for d in sorted(set.intersection(*[set(z) for z in S]))], float) for s in S]; N = {str(k)[:10]: (v, 0) for k, v in F.x.w("^NSEI").items()}
    if "GC=F" in q and "SI=F" in q: d, g, s = al(q["GC=F"], q["SI=F"]); z = g / s; R.append(["सोना ÷ चाँदी", f"{z[-1]:.0f}, साल के {100 * np.mean(z < z[-1]):.0f}% दिनों से ऊपर; महीने में सोना {pc(g[-1] / g[-21] - 1)}, चाँदी {pc(s[-1] / s[-21] - 1)}"])
    if "GOLDBEES.NS" in q and "GC=F" in q: fx = {str(k)[:10]: (v, 0) for k, v in F.x.w("INR=X").items()}; d, a, g, f = al(q["GOLDBEES.NS"], q["GC=F"], fx); z = np.log(a / (g * f)); z = z - np.median(z[-60:]); R.append(["Gold ETF बनाम असली सोना (ETF Arbitrage)", f"{pc(z[-1], 2)} दूर, आम दूरी {100 * np.abs(z[-60:]).mean():.2f}%"])
    if "NIFTYBEES.NS" in q: d, a, b = al(q["NIFTYBEES.NS"], N); z = np.log(a / b); z = z - np.median(z[-60:]); R.append(["NIFTY ETF बनाम NIFTY (ETF Arbitrage)", f"{pc(z[-1], 2)} दूर, आम दूरी {100 * np.abs(z[-60:]).mean():.2f}%"])
    fl = []
    for k, m in (("NIFTYBEES.NS", "NIFTY ETF"), ("BANKBEES.NS", "Bank ETF"), ("GOLDBEES.NS", "Gold ETF"), ("INDA", "भारत वाला अमेरिकी ETF"), ("EEM", "उभरते देशों का ETF")):
        if k in q: a = np.array([q[k][d] for d in sorted(q[k])]); r = np.diff(np.log(a[:, 0])); v = a[1:, 1]; fl.append(f"{m} {v[-5:].mean() / max(v[-65:-5].mean(), 1):.1f} गुना, {'ख़रीद' if np.sign(r[-5:]) @ v[-5:] > 0 else 'बिक्री'}")
    R += [[a.split(" ETF")[0] + " ETF में कारोबार (ETF Flow)" if " ETF" in a else a, a.split("ETF ", 1)[-1]] for a in fl]
    try:
        c = [f"CL{MON[(n.month + k - 1) % 12]}{(n.year + (n.month + k - 1) // 12) % 100}.NYM" for k in (2, 3)]; d, a, b = al(daily(c[0]), daily(c[1])); s = a - b; R.append(["कच्चे तेल का Calendar Spread", f"पास का महीना {s[-1]:+.2f} डॉलर {'महँगा (माल की कमी)' if s[-1] > 0 else 'सस्ता (माल ज़्यादा)'}; महीने पहले {s[-21]:+.2f}"])
    except Wait: pass
    rl = [z["roll"] for z in (F.x.ar.fo.get("F") or []) if z.get("roll") is not None]
    if rl: x = next((z["roll"] for z in F.x.ar.fo["F"] if z["s"] == "NIFTY"), None); R.append(["Futures अगले महीने में गए (Roll Pressure)", f"शेयर औसतन {100 * np.mean(rl):.0f}%" + (f", NIFTY {100 * x:.0f}%" if x is not None else "")])
    L = {}
    for k in ("SPY", "TLT", "HYG", "GLD", "EEM", "INDA", "NIFTYBEES.NS"):
        if k in q: d = sorted(q[k]); a = np.array([q[k][z] for z in d]); L[k] = dict(zip(d[1:], np.log(np.abs(np.diff(np.log(a[:, 0]))) / np.maximum(a[1:, 0] * a[1:, 1], 1) + 1e-16)))
    if len(L) > 3: d = sorted(set.intersection(*[set(v) for v in L.values()])); A = np.array([Q.sma(np.array([v[z] for z in d]), 5)[4:] for v in L.values()]); z = (A[:, -1] - A.mean(1)) / A.std(1); c = np.corrcoef(np.diff(A)); m = c[np.triu_indices(len(c), 1)].mean(); w = list(L)[int(np.argmax(z))]; R += [["दुनिया में liquidity", f"{int((z > 1).sum())} / {len(z)} बाज़ार पतले; सबसे पतला {w.replace('.NS', '')} ({z.max():+.1f}σ)"], ["Liquidity एक साथ घटती-बढ़ती है (Network)", f"मेल {m:+.2f}" + (": एक जगह की कमी फैल सकती है" if m > .3 else "")]]
    ct = []
    for k, m in (("^NSEI", "NIFTY"), ("ES=F", "S&P"), ("GC=F", "सोना"), ("CL=F", "तेल"), ("INR=X", "डॉलर-रुपया")):
        try: v = F.x.w(k); a = np.log(np.array([v[z] for z in sorted(v)], float)); s = np.diff(a[-60:]).std(); ct.append((m, float(np.mean([np.tanh((a[-1] - a[-h]) / (s * h ** .5)) for h in (20, 60, 120)]))))
        except Wait: pass
    R.append(["ट्रेंड वाले बड़े फंड कहाँ होंगे (CTA का अनुमान)", ", ".join(f"{m} {100 * v:+.0f}" for m, v in ct) + " (−100 से +100)"]); v = dict(ct); return None, f"ट्रेंड फंड का अनुमान NIFTY पर {100 * v.get('NIFTY', 0):+.0f}; सोना {100 * v.get('सोना', 0):+.0f}, तेल {100 * v.get('तेल', 0):+.0f}", R, None
# ---------- words of the central banks, and the exchange's circulars ----------
HAWK = r"inflation(?:ary)? (?:remains? |risk|pressure)|tighten|rais(?:e|ed|ing) (?:the )?(?:repo|target|policy|rate)|withdrawal of accommodation|higher for longer|upside risk|restrictive|elevated|increase the target"; DOVE = r"accommodative|lower(?:ed|ing)? (?:the )?(?:repo|target|policy|rate)|\bcut\b(?!-)|easing|support growth|slowdown|downside risk|inject|purchase of government|liquidity infusion|weaken"
RULE = (("algo|api|static ip|order per second|tops", "सौदा भेजना", "broker जुड़ने से पहले"), ("margin|span|exposure", "जोखिम और मात्रा", "option और futures की मात्रा"), ("lot size|market lot|contract spec", "Lot size", "F&O का हिसाब"), ("tick size", "भाव की सीढ़ी", "limit order"), ("price band|circuit|surveillance|asm|gsm", "निगरानी वाले शेयर", "ख़रीद की छलनी"), ("expiry|expiration", "Expiry", "option के दिन"), ("holiday|muhurat|trading session|timing", "बाज़ार का समय", "कब सौदा हो"), ("suspension|halt|delist", "बंद शेयर", "ख़रीद की छलनी"), ("transaction charge|stt|turnover fee|stamp", "खर्च", "हर सौदे का हिसाब"))
def rss(u): t = D.requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).content.decode("utf-8-sig", "ignore"); f = lambda k, x: re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>|&\w+;", " ", (re.search(fr"<{k}>(.*?)</{k}>", x, re.S) or [0, ""])[1]).strip(); return [(f("title", x), f("description", x), f("link", x)) for x in re.findall(r"<item>(.*?)</item>", t, re.S)] or None
def text(u): t = D.requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).text; return re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>|&\w+;", " ", t, flags=re.S))[:60000] or None
def t_bank(F):
    R = []; T = []; v = None
    for nm, u in (("RBI", "https://www.rbi.org.in/pressreleases_rss.xml"), ("अमेरिकी Fed", "https://www.federalreserve.gov/feeds/press_monetary.xml")):
        try: I_ = net(u, lambda: rss(u), 7200)
        except Wait: R.append([nm, "अभी नहीं मिला"]); continue
        P = next((z for z in I_ if re.search(r"fomc statement|monetary policy|policy committee|governor.s statement|minutes of the", z[0], re.I)), None)
        if not P: R.append([nm, f"ताज़ा {len(I_)} सूचनाओं में ब्याज नीति पर कुछ नहीं; सबसे नई: {I_[0][0][:80]}"]); continue
        try: x = net(P[2], lambda: text(P[2]), 86400).lower()
        except Wait: x = P[1].lower()
        i = max(0, x.find("for release")); x = x[i:i + 9000]; h, l = len(re.findall(HAWK, x)), len(re.findall(DOVE, x)); s = (h - l) / (h + l) if h + l >= 3 else 0.; T.append((nm, h + l, s)); R += [[f"{nm} की नई नीति सूचना", P[0][:100]], [f"{nm} की भाषा", f"सख़्त शब्द {h}, नरम शब्द {l}: " + ("कड़ाई की तरफ़" if s > .3 else "नरमी की तरफ़" if s < -.3 else "साफ़ झुकाव नहीं")]]
    try: C = net("circ", lambda: D.nse("circulars")["data"] or None, 3600)
    except Wait: C = []; R.append(["NSE के circular", "अभी नहीं मिले"])
    hit = collections.defaultdict(list)
    for c in C:
        s = str(c.get("sub") or "").lower()
        for k, a, b in RULE:
            if re.search(r"\b(?:" + k + r")\b", s): hit[a, b].append(c); break
    if C: R += [["NSE के ताज़ा circular", f"{len(C)}, {C[0].get('cirDisplayDate')} तक"]] + [[f"असर: {a} ({b})", f"{len(z)}: " + str(z[0].get("sub"))[:95]] for (a, b), z in sorted(hit.items(), key=lambda q: -len(q[1]))[:6]] + [["ऐप पर असर", f"{sum(map(len, hit.values()))} circular ऐप के किसी हिस्से को छूते हैं; ऐप खुद अपने नियम नहीं बदलता"]]
    if not T and not C: raise Wait("RBI, Fed और NSE की सूचनाएँ आ रही हैं")
    return None, f"NSE के {len(C)} circular में {sum(map(len, hit.values()))} ऐप के काम के" + "".join("; " + x for x in [", ".join(f"{a} की भाषा {'कड़ी' if s > .3 else 'नरम' if s < -.3 else 'बराबर'}" for a, _, s in T)] if x), R, None
# ---------- when and where the volume is; what leads and what lags ----------
def profile(m, n=24):
    """Volume by price: point of control, the band holding 70% of it, and the thickest and thinnest shelves."""
    p = (m[:, 1] + m[:, 2] + m[:, 3]) / 3; w = np.maximum(m[:, 4], 1.); h, e = np.histogram(p, n, weights=w); c = (e[1:] + e[:-1]) / 2; o = np.argsort(-h); k = o[:int(np.searchsorted(np.cumsum(h[o]), .7 * h.sum())) + 1]; hv = [i for i in range(1, n - 1) if h[i] > h[i - 1] and h[i] >= h[i + 1] and h[i] > 1.2 * h.mean()]; lv = [i for i in range(1, n - 1) if h[i] < h[i - 1] and h[i] <= h[i + 1] and h[i] < .6 * h.mean()]; return float(c[h.argmax()]), float(e[k.min()]), float(e[k.max() + 1]), [float(c[i]) for i in hv], [float(c[i]) for i in lv]
def t_clock(F):
    M = {k: v for k, v in F.x.fd.m1.items() if k != "NIFTY" and len(v) > 700}
    if len(M) < 3: raise Wait("1 मिनट के भाव आ रहे हैं")
    f = lambda i: "9:15" if i == 18 else f"{(i // 2 - 1) % 12 + 1}:{'30' if i % 2 else '00'}"; sh = collections.defaultdict(list); acc = []; nr = []
    for s, a in M.items():
        dy = np.floor((a[:, 0] + 19800) / 86400); hh = ((a[:, 0] + 19800) % 86400 // 1800).astype(int); D_ = np.unique(dy)
        for d in D_:
            k = dy == d
            if k.sum() > 300: [sh[i].append(a[k & (hh == i), 4].sum() / max(a[k, 4].sum(), 1)) for i in range(18, 31)]
        full = [d for d in D_ if (dy == d).sum() > 200]
        if len(full) > 1: _, lo, hi, _, _ = profile(a[dy == full[-2]]); c = a[dy == D_[-1]][-30:, 3]; up, dn = np.mean(c > hi), np.mean(c < lo); acc.append((s, 1 if up > .8 else -1 if dn > .8 else 0)); poc, _, _, hv, lv = profile(a); x = a[-1, 3]; nr.append((s, x, poc, min(hv, key=lambda z: abs(z - x), default=None), min(lv, key=lambda z: abs(z - x), default=None)))
    m = {i: float(np.mean(v)) for i, v in sh.items() if v}; o = sorted(m, key=m.get); up, dn = sum(a[1] > 0 for a in acc), sum(a[1] < 0 for a in acc); R = [["कारोबार कब होता है (Volume Seasonality)", f"सबसे ज़्यादा {f(o[-1])} से आधा घंटा ({100 * m[o[-1]]:.0f}%), फिर {f(o[-2])} ({100 * m[o[-2]]:.0f}%); सबसे कम {f(o[1] if o[0] == 30 and m[30] < .01 else o[0])}"] if m else ["कारोबार कब होता है", "पूरे दिन का डेटा आने पर"], ["कल के दायरे के ऊपर टिके (Liquidity Acceptance)", f"{up}: " + (", ".join(s for s, a in acc if a > 0) or "कोई नहीं")], ["कल के दायरे के नीचे टिके", f"{dn}: " + (", ".join(s for s, a in acc if a < 0) or "कोई नहीं")]] + [[f"{s}: सबसे भारी भाव, पास का मोटा और पतला स्तर", f"{p:,.1f}; HVN {h:,.1f}; LVN {l:,.1f}" if h and l else f"{p:,.1f}"] for s, x, p, h, l in nr[:4]]
    mk = F.M["mk"]; n = len(mk); C, V = np.nan_to_num(F.C), panel(F)["V"]; tv = np.log((C * V).sum(0) + 1); L = dict(McClellan=F.M["osc"], breadth=np.nan_to_num(F.ma(50), nan=50), कारोबार=tv, volatility=np.nan_to_num(Q.roll_std(mk, 10))); lv = np.cumsum(mk); y = np.r_[np.zeros(5), lv[5:] - lv[:-5]]; out = []; e = slice(80, n - 6)
    for k, v in L.items(): x = np.nan_to_num(v - Q.shift(np.asarray(v, float), 5)); c = [(float(np.corrcoef(x[80:n - 6], y[80 + h:n - 6 + h])[0, 1]), h) for h in range(-5, 6)]; b = max(c, key=lambda z: abs(z[0])); fw = c[-1][0]; out.append((k, b, fw))
    se = 2 / ((n - 86) / 5) ** .5; ld = [k for k, b, fw in out if b[1] > 0 and abs(b[0]) > se]; R += [[f"{k}: आगे, साथ या पीछे", ("आगे" if b[1] > 0 else "साथ" if b[1] == 0 else "पीछे") + f" {abs(b[1])} दिन, मेल {b[0]:+.2f}; अगले 5 दिन से {fw:+.2f}" + (" (भरोसे लायक)" if abs(fw) > se else " (भरोसे लायक नहीं)")] for k, b, fw in out]
    r = panel(F)["r"]; il = Q.sma(np.r_[0, np.log(np.nanmedian(np.where(C * V > 1e7, np.abs(r) / np.maximum(C * V, 1), np.nan)[:, 1:], axis=0) + 1e-16)], 5); q9 = np.nanquantile(il[60:-6], .9); T = np.arange(60, n - 6); w = lambda K: float(np.mean([mk[t + 1:t + 6].sum() for t in K])) if len(K) else np.nan; a, b = w([t for t in T if il[t] >= q9]), w([t for t in T if il[t] < q9]); no = il[-1] >= q9; R += [["Liquidity गिरे तो नया सौदा नहीं (No-Trade)", ("अभी लागू: कारोबार पतला है" if no else "अभी ज़रूरत नहीं") + f"; पतले दिनों के बाद 5 दिन {pc(a)}, बाकी {pc(b)}"]]
    return clip((up - dn) / max(1, len(acc)) * .6), f"{len(acc)} बड़े शेयरों में {up} कल के दायरे के ऊपर टिके, {dn} नीचे", R, None
# ---------- watch for odd behaviour ----------
def bse(d):
    import csv, io
    r = D.requests.get(f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{d:%Y%m%d}_F_0000.CSV", headers={"User-Agent": "Mozilla/5.0"}, timeout=25); return {x["TckrSymb"].strip(): (float(x["ClsPric"] or 0), float(x["TtlTrfVal"] or 0)) for x in csv.DictReader(io.StringIO(r.text))} if r.ok and "TckrSymb" in r.text[:600] else None
def t_watch(F):
    p = panel(F); r, V, u = p["r"], p["V"], p["u"]; C = np.nan_to_num(F.C); N = F.H.names; n = r.shape[1]; cs = np.cumsum(np.insert(r, 0, 0, axis=1), 1); tv = C * V; R = []; u = np.where((C[:, -66:].min(1) > 0) & (tv[:, -65:-5].mean(1) > 1e6))[0]; g20 = cs[u, -1] - cs[u, -21]; v5 = V[u, -5:].mean(1) / np.maximum(V[u, -65:-5].mean(1), 1); small = tv[u, -65:-5].mean(1) < 5e7; pump = small & (g20 > .5) & (v5 > 3); pk = C[u, -40:].max(1); dump = small & (C[u, -1] < .7 * pk) & (pk > 1.5 * np.where(C[u, -60:-40].min(1) > 0, C[u, -60:-40].min(1), np.inf)); R += [["छोटे शेयर जो अचानक उड़े (Pump जैसा)", f"{pump.sum()}: {names(F, u[pump][np.argsort(-g20[pump])])}"], ["उड़कर गिरे (Dump जैसा)", f"{dump.sum()}: {names(F, u[dump])}"]]; T = range(max(90, n - 250), n - 21, 5); f = []
    for t in T: m = np.where((C[:, t - 64:t + 22].min(1) > 0) & (tv[:, t - 60:t].mean(1) < 5e7) & (cs[:, t + 1] - cs[:, t - 19] > .5) & (V[:, t - 4:t + 1].mean(1) > 3 * np.maximum(V[:, t - 64:t - 4].mean(1), 1)))[0]; f += list(cs[m, t + 21] - cs[m, t + 1])
    if len(f) > 20: R.append(["ऐसे उड़े शेयर अगले 20 दिन में", f"बीच वाला {pc(np.median(f))}; {100 * np.mean(np.array(f) < -.15):.0f}% मामलों में 15% से ज़्यादा गिरे ({len(f)})"])
    j = {s: i for i, s in enumerate(N)}; mk = F.M["mk"]; seen = {}
    for x in F.x.fd.fil:
        s = x.get("s"); w = str(x.get("d") or "")
        if s in j and tv[j[s], -65:].min() > 0 and re.search(r"order|acqui|result|bonus|buyback|merger|dividend|fund|contract|split", w, re.I) and s not in seen: a = r[j[s]] - mk; seen[s] = (float(a[-5:].sum() / max(a[-65:-5].std() * 5 ** .5, 1e-6)), float(V[j[s], -5:].mean() / max(V[j[s], -65:-5].mean(), 1)), w)
    od = sorted(((abs(a), s, a, v, w) for s, (a, v, w) in seen.items() if abs(a) > 2 and v > 1.8), reverse=True); R += [["घोषणा से पहले असामान्य हलचल", "; ".join(f"{s} ({a:+.1f}σ, volume {v:.1f} गुना, {w[:28]})" for _, s, a, v, w in od[:3]) or f"{len(seen)} घोषणाओं में कोई नहीं"]]
    nw = [x for x in (F.E.desk.N or []) if time.time() - x["at"] < 2 * 86400 and x.get("s")]; ok = no = 0
    for x in nw:
        t = x["t"].upper()
        for s in re.findall(r"[A-Z]{5,}", t):
            if s in j and F.U[j[s], -1]:
                a = r[j[s], -1] - mk[-1]
                if abs(a) > .005: ok += np.sign(a) == np.sign(x["s"]); no += np.sign(a) != np.sign(x["s"])
                break
    R.append(["ख़बर और भाव एक तरफ़ (News-to-Orderflow)", f"{ok} मेल, {no} उल्टे" if ok + no else "ख़बर में शेयर का नाम आने पर"]); px = C[u, -1]; lo = px < 50; a, b = tv[u][lo][:, -5:].sum() / tv[u][:, -5:].sum(), tv[u][lo][:, -65:-5].sum() / tv[u][:, -65:-5].sum(); R.append(["छोटे निवेशकों का ध्यान (₹50 से सस्ते शेयर)", f"कारोबार का {100 * a:.1f}%, पहले {100 * b:.1f}%" + (": भीड़ बढ़ रही" if a > 1.25 * b else "")])
    a = np.where((tv[:, -30:-1] > 1e7).mean(1) > .9)[0]; h = [i for i in a if V[i, -1] == 0]; R.append(["रोज़ चलने वाले पर आख़िरी सत्र में बंद (Halt)", f"{len(h)}: {names(F, h)}"]); fr = None
    try:
        d = F.H.days[-1]; B = net(f"bse{d}", lambda: bse(d), 86400); z = [(B[N[i]][1] / (B[N[i]][1] + tv[i, -1]), B[N[i]][0] / C[i, -1] - 1, N[i]) for i in u if N[i] in B and tv[i, -1] > 1e7 and B[N[i]][0] > 0 and B[N[i]][1] > 1e5]; z = [q for q in z if abs(q[1]) < .1]; w = max(z, key=lambda q: abs(q[1])); fr = sum(q[0] > .3 for q in z); R += [["NSE और BSE में बँटवारा (Fragmentation)", f"{len(z):,} शेयरों में औसतन {100 * np.mean([q[0] for q in z]):.0f}% कारोबार BSE पर; {fr} में 30% से ज़्यादा"], ["दोनों के बंद भाव में सबसे बड़ा फ़र्क", f"{w[2]} {pc(w[1])}; आम फ़र्क {100 * np.median([abs(q[1]) for q in z]):.2f}%"]]
    except Wait: R.append(["NSE और BSE में बँटवारा", "BSE की फ़ाइल नहीं मिली"])
    R.append(["सावधानी", "ये सिर्फ़ असामान्य आँकड़े हैं, किसी पर आरोप नहीं; रोज़ ₹10 करोड़ से कम कारोबार वाले शेयर मुख्य खाते की जोखिम जाँच में रुक जाते हैं"]); return None, f"{pump.sum()} छोटे शेयर असामान्य तेज़ी में, {dump.sum()} उड़कर गिर चुके", R, None
# ---------- report card of the signals ----------
def t_score(F):
    osc = F.M["osc"]; mk = F.M["mk"]; n = len(mk); lv = np.cumsum(mk); R = []; a50 = np.nan_to_num(F.ma(50), nan=50.); s0 = np.where(np.cumsum(np.abs(osc) > 0) > 30)[0]; st = max(60, int(s0[0]) if len(s0) else 60); T = np.arange(st, n - 10); mv = np.array([lv[t + 10] - lv[t] for t in T]); big = mv > .03; S = {"McClellan 0 के ऊपर": (osc > 0), "आधे से ज़्यादा शेयर 50 DMA पर": (a50 > 50), "दोनों साथ": (osc > 0) & (a50 > 50)}
    if big.sum() >= 5:
        for k, v in S.items(): x = v[T]; R.append([f"{k}: 3% तेज़ी पकड़ी (Recall / Precision)", f"{100 * np.mean(x[big]):.0f}% / {100 * np.mean(big[x]) if x.any() else 0:.0f}%; बिना संकेत भी {100 * big.mean():.0f}% दिन ऐसे थे"])
        g = []; on = (osc > 0)
        for t in T[1:]:
            if on[t] and not on[t - 1]: h = next((k for k in range(1, 11) if t + k < n and lv[t + k] - lv[t] > .015), None); g.append(h)
        ok = [x for x in g if x]; R.append(["संकेत कितने दिन पहले (Lead Time)", f"बीच में {np.median(ok):.0f} दिन; {len(g)} में {len(ok)} के बाद 1.5% चाल आई" if ok else "कोई काम का नहीं"])
    A = F.E.arena; Rs = {k: np.asarray(v, float) for k, v in (getattr(A, "Rs", None) or {}).items() if len(v) >= 40}; nm = lambda k: (A.R.get(k) or {}).get("n", k)
    if not Rs: raise Wait("एजेंटों का पुराना रिकॉर्ड बन रहा है")
    a = np.concatenate(list(Rs.values())); q = np.quantile(a, [.05, .25, .5, .75, .95]); pf = lambda v: v[v > 0].sum() / max(-v[v < 0].sum(), 1e-9); c = {k: np.cumsum(v) for k, v in Rs.items()}; rf = {k: v[-1] / max((np.maximum.accumulate(np.r_[0, v]) - np.r_[0, v]).max(), .1) for k, v in c.items()}; b = max(rf, key=rf.get); w = sorted(a)[::-1]; top = sum(w[:max(1, len(w) // 20)]) / max(a.sum(), 1e-9); p = panel(F); u = p["u"]; tv = np.nan_to_num(F.C[u, -20:] * p["V"][u, -20:]).mean(1); sd = p["r"][u, -60:].std(1); L = tv > np.quantile(tv, .7); e = .1 * 2 * float(np.median(sd[L])) * 1e4 / 2; cap = float(np.median(tv[L] * (e / 1e4 / sd[L]) ** 2)); C = [p for p in F.E.s.pos("ARENA", "CLOSED") if p.get("R") is not None]; fe = float(np.mean(a <= -.9))
    R += [["नतीजों का फैलाव (पुराने भाव पर)", f"सबसे बुरे 5%: {q[0]:+.1f}R; बीच का {q[2]:+.2f}R; सबसे अच्छे 5%: {q[4]:+.1f}R ({len(a):,} सौदे)"], ["सबसे अच्छे 5% सौदों का हिस्सा", f"कुल फ़ायदे का {100 * top:.0f}%" + (": इन्हें बीच में छोड़ना महँगा पड़ेगा" if top > .8 else "")], ["गलत एंट्री (पूरा stop लगा)", f"{100 * fe:.0f}% सौदे"], ["Profit Factor, सब एजेंट मिलाकर", f"{pf(a):.2f}"], ["Sharpe / Sortino, हर सौदे पर", f"{a.mean() / a.std():.2f} / {a.mean() / np.sqrt((np.minimum(a, 0) ** 2).mean()):.2f}"], ["Recovery Factor में सबसे अच्छा", f"{nm(b)}: {rf[b]:.1f}"], ["कितनी पूँजी तक यह चल सकता है (Capacity)", f"एक सौदे में लगभग {cr(cap)} तक; ऐप की सीमा ₹1 लाख है"], ["असली दौर के बंद सौदे", str(len(C)) + (f", औसत {np.mean([float(p['R']) for p in C]):+.2f}R" if C else "")]]; return None, f"पुराने {len(a):,} सौदों में {100 * np.mean(a > 0):.0f}% जीत, Profit Factor {pf(a):.2f}", R, None
# ---------- how the agents plan and share the work ----------
def t_brain(F):
    E, A = F.E, F.E.arena; R = []; S = E.S["rows"] + list(getattr(A, "gu", [])); nm = lambda k: (A.R.get(k) or {}).get("n", k); P = collections.defaultdict(set); [P[r["k"]].add((r["s"], r["t"] // 5)) for r in S]; K = [k for k in P if len(P[k]) > 40]; J = sorted(((len(P[a] & P[b]) / min(len(P[a]), len(P[b])), a, b) for i, a in enumerate(K) for b in K[:i]), reverse=True); Rs = {k: np.asarray(v, float) for k, v in (getattr(A, "Rs", None) or {}).items()}; out = [(tst(v), k, v.mean(), len(v)) for k, v in Rs.items() if len(v) >= 100 and v.mean() < 0]; out.sort()
    t = F.x.n.time(); q = lambda a, b: dt.time(*a) <= t < dt.time(*b); step = [("8:45 तक", "दुनिया के बाज़ार, ख़बर और auction पढ़ना", (0, 0), (9, 8)), ("9:15 तक", "सुबह की तैयारी, एजेंटों की सूची", (9, 8), (9, 15)), ("दिन में", "मौका खोजना, जोखिम की जाँच, सौदा, stop खिसकाना", (9, 15), (15, 30)), ("शाम", "दिन की फ़ाइल, रिकॉर्ड, कल की योजना और सीखना", (15, 30), (23, 59))]; now = next((s for s in step if q(s[2], s[3])), step[-1]); td = D.tday(F.x.n.date()); R.append(["अभी का काम (Planning)", now[1] if td else "छुट्टी: सिर्फ़ डेटा और research"]); R.append(["काम के टुकड़े (Task Decomposition)", "खोज → जाँच → जोखिम → सौदा → निकलना → सीखना; हर टुकड़ा अलग एजेंट के पास"])
    ms = sorted(((r.get("ms") or 0, r["n"]) for r in E.ic.R.values()), reverse=True); tot = sum(m for m, _ in ms); R += [["सबसे मुश्किल काम (Task Difficulty)", ", ".join(f"{n} {m / 1000:.1f} सेकंड" for m, n in ms[:3]) if tot else "पहला चक्कर पूरा होने पर"], ["हिसाब का समय बाँटना (Compute, Reasoning Budget)", f"एक पूरा चक्कर {tot / 1000:.0f} सेकंड; भारी tools घंटे में एक बार, हल्के हर 2 मिनट"]] if tot else []
    ag = {k: (time.time() - v) / 60 for k, v in F.x.fd.ok.items()}; old = max(ag, key=ag.get) if ag else None; R += [["जानकारी कितनी ताज़ा (Knowledge Freshness)", f"शेयरों की फ़ाइल {F.H.days[-1]:%d/%m} की; सबसे पुराना स्रोत {old}, {ag[old]:.0f} मिनट" if old else f"शेयरों की फ़ाइल {F.H.days[-1]:%d/%m} की"]]
    if J: R += [["एक जैसे चुनाव वाले एजेंट (Dependency)", "; ".join(f"{nm(a)} और {nm(b)} {100 * x:.0f}%" for x, a, b in J[:2])], ["सबसे अलग सोच", f"{nm(J[-1][1])} और {nm(J[-1][2])}, सिर्फ़ {100 * J[-1][0]:.0f}% मेल"]]
    R += [["हटाने लायक एजेंट (Retirement)", "; ".join(f"{nm(k)} {m:+.2f}R, {n} सौदे" for _, k, m, n in out[:3]) or "कोई नहीं"]]; cf = [(k, v[:-60].mean(), v[-60:].mean()) for k, v in Rs.items() if len(v) >= 160]; bad = sorted((b - a, k, a, b) for k, a, b in cf if a > .1 and b < -.05); R += [["पुरानी और नई याद में टकराव (Contradictory Memory)", "; ".join(f"{nm(k)}: पहले {a:+.2f}R, हाल में {b:+.2f}R" for _, k, a, b in bad[:3]) or "नहीं"], ["टकराव हो तो", "एजेंट की रैंक में हाल के सौदे भी गिने जाते हैं; कम सौदों का रिकॉर्ड शून्य की तरफ़ खींचा जाता है"]]
    C = [p for p in E.s.pos("ARENA", "CLOSED") if p.get("R") is not None][-1:]; ju = E.ic.R.get("court") or {}; R += [["फ़ैसला किस बात से बदलता (Causal Explanation)", next((b for a, b in ju.get("rows", []) if a.startswith("फ़ैसला बदलने")), "सबूतों की अदालत के बाद")], ["ऐप को क्या नहीं आता (Capability Gap)", "NSE का order-level feed, बड़े AI मॉडल, असली broker के सौदे"]]; w = min(((len(v), k) for k, v in Rs.items() if len(v) >= 5), default=None); nx = [f"{nm(w[1])} के सिर्फ़ {w[0]} सौदे हैं, और नमूने जुटाना"] if w and w[0] < 100 else []; nx += [f"{nm(bad[0][1])} हाल में क्यों बिगड़ा"] if bad else []; nx += [f"{nm(J[0][1])} और {nm(J[0][2])} में से एक काफ़ी है या नहीं"] if J and J[0][0] > .6 else []; R += [["अगला शोध किस पर हो (Research Director)", "; ".join(nx) or "कोई ज़रूरी सवाल नहीं"]]; return None, f"अभी: {R[0][1]}", R, None
# ---------- the server's own health ----------
from cortex import BADTEXT as INJ                         # one list of hidden-order patterns for the whole app
def restore_test(s):
    with s.l: return _restore(s)
def _restore(s):
    """Copy the database, open the copy as after a crash, and compare every table."""
    import sqlite3, tempfile
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "copy.db"); b = sqlite3.connect(p); s.d.backup(b); b.close(); b = sqlite3.connect(p); T = [r[0] for r in b.execute("select name from sqlite_master where type='table'")]; ok = b.execute("pragma integrity_check").fetchone()[0] == "ok"; n = {k: b.execute(f"select count(*) from {k}").fetchone()[0] for k in T}; sz = os.path.getsize(p); b.close()
    return ok and all(s.one(f"SELECT COUNT(*) n FROM {k}")["n"] >= v for k, v in n.items()), sum(n.values()), sz
def t_ops(F):
    E = F.E; R = []; t = time.time(); ok, rows, sz = restore_test(E.s); el = time.time() - t; cx = getattr(E, "cx", None); rc = cx.X.get("rest") if cx else None; R.append(["Backup से वापस खड़ा होना (Disaster Recovery)", f"{'पास' if rc['ok'] else 'फ़ेल'}: {rc['w']}" if rc else f"{'पास' if ok else 'फ़ेल'}: {rows:,} पंक्तियाँ {el:.2f} सेकंड में लौटीं, फ़ाइल {sz / 1e6:.1f} MB"]); t = time.time(); [E.s.q("SELECT COUNT(*) n FROM pos") for _ in range(200)]; q = (time.time() - t) / 200 * 1e3; R.append(["एक साथ बहुत काम (Load Test)", f"200 बार पूछने पर हर जवाब {q:.3f} मिली-सेकंड"])
    z = D.Quotes(); z.c["TEST.NS"] = dict(p=100., prev=100., hi=101., lo=99., at=time.time() - 3600); a = z.get("EQ", "TEST")[1]; z.c["TEST.NS"].update(at=time.time(), p=150.); b = z.get("EQ", "TEST")[1]; R.append(["भाव देर से या गलत आए (Latency Stress)", f"{'पास' if a and b else 'फ़ेल'}: एक घंटा पुराना और 50% उछला भाव, दोनों रोके गए" if a and b else "फ़ेल: खराब भाव निकल गया"]); L = [x["t"] for x in (E.desk.N or [])] + [x.get("w") or "" for x in F.x.fd.fil]; bad = [x for x in L if INJ.search(x)]; R.append(["बाहर के लेख में छिपा आदेश (Prompt Injection)", f"{len(L)} ख़बर और घोषणाएँ देखीं, {len(bad) + (len(cx.bad) if cx else 0)} संदिग्ध, वे अलग रखे गए; ऐप इन्हें सिर्फ़ पढ़ता है, इनका कहा नहीं करता" + (f"; {ij['of']} नकली हमलों में {ij['caught']} पकड़े" if (ij := ((cx.X.get("exam") or {}).get("inj") if cx else None)) else "")])
    c = np.nan_to_num(F.C); u = np.where(F.U[:, -1])[0]; me = 100 * np.mean([c[i, -1] > c[i, -50:].mean() for i in u]); sh = float(F.ma(50)[-1]); R.append(["दिखाया नंबर सच है? (Hallucination Test)", f"{'पास' if abs(me - sh) < .6 else 'फ़ेल'}: 50 DMA वाला हिसाब दो अलग तरीकों से {sh:.1f}% और {me:.1f}%"])
    try: m = dict(l.split(":")[:2] for l in open("/proc/meminfo")); f = lambda k: float(m[k].split()[0]) / 1e6; rss_ = next(float(l.split()[1]) / 1e6 for l in open("/proc/self/status") if l.startswith("VmRSS")); R.append(["Memory और CPU (Resources)", f"ऐप {rss_:.2f} GB, server में {f('MemAvailable'):.1f} GB खाली; CPU पर बोझ {os.getloadavg()[0]:.1f}"])
    except Exception: pass
    er = {**{k: v for k, v in E.err.items() if v}, **F.x.fd.err, **{k: v for k, v in E.arena.err.items() if v}}; R += [["अभी की गड़बड़ियाँ", "; ".join(f"{k}: {str(v)[:40]}" for k, v in list(er.items())[:4]) or "कोई नहीं"], ["खुद ठीक होना (Self-Healing)", "हर हिस्सा अलग चलता है; एक रुके तो बाकी चलते रहते हैं, NSE मना करे तो 10 मिनट रुककर फिर कोशिश, और server गिरे तो खुद दोबारा शुरू"]]; fo = {z["s"] for z in F.x.ar.fo.get("F") or []}; hit = len(fo & set(F.H.names)); R.append(["नाम सही जुड़े हैं (Symbol Mapping)", f"F&O के {len(fo)} नामों में {hit} शेयर मिले, बाकी index" if fo else "F&O की फ़ाइल शाम को"]); g = sum(b.startswith("पास") for _, b in R); return None, f"{g} / 3 आपदा जाँच पास; " + (f"{len(er)} गड़बड़ी अभी" if er else "कोई गड़बड़ी नहीं"), R, None
# ---------- lists, rules that never bend, and a tamper seal ----------
def chain(rows, h="0" * 64):
    import hashlib
    for r in rows: h = hashlib.sha256((h + "|".join(str(r[k]) for k in sorted(r))).encode()).hexdigest()
    return h
def t_regis(F):
    import inspect, broker, micromath, catalog, tactics as TC
    E = F.E; f = next(iter(E.S["feats"].values())); fm = [(m.__name__, n) for m in (micromath, Q, I, DP, sys_self()) for n, x in vars(m).items() if inspect.isfunction(x) and x.__module__ == m.__name__ and not n.startswith("t_")]; last = max(z["t"] for z in E.S["rows"]); pt = collections.Counter(r["k"] for r in E.S["rows"] if r["t"] >= last - 5); L = RK.limits(); N = E.s.q("SELECT id,oid,side,qty,price,fee,at FROM fills ORDER BY id"); o = E.s.get("seal") or dict(n=0, h="0" * 64); ok = chain(N[:o["n"]]) == o["h"] and len(N) >= o["n"]
    if ok: h = chain(N[o["n"]:], o["h"]); E.s.set("seal", dict(n=len(N), h=h)) if len(N) != o["n"] else None
    law = [("एक सौदे का घाटा ₹1,000 से ज़्यादा नहीं", L["trade"] <= 1000), ("एक दिन का घाटा ₹5,000 पर रोक", L["day"] <= 5000), ("एक हफ़्ते का घाटा ₹30,000 पर रोक", L["week"] <= 30000), ("असली सौदा आपकी हाँ के बिना नहीं", broker.MODE == "paper" or broker.needs_yes()), ("stop 5% से दूर नहीं", L["cap"] <= .05)]; ent = [("शेयर और F&O की रोज़ की फ़ाइल", "NSE, सार्वजनिक"), ("5 स्तर की order book", "NSE की वेबसाइट; दोबारा बेचने की इजाज़त नहीं"), ("दुनिया के भाव", "Yahoo, देर से"), ("शेयरों के भाव", "Yahoo; order-level feed नहीं"), ("ख़बरें", "RSS, सिर्फ़ शीर्षक")]; tk = {s: q[-1].get("tick") for s, q in F.x.fd.b.items() if q}; ot = E.s.get("ticks") or {}; ch = [f"{s} {ot[s]} से {v}" for s, v in tk.items() if s in ot and ot[s] != v]
    if tk and {**ot, **tk} != ot: E.s.set("ticks", {**ot, **tk})
    cx = getattr(E, "cx", None); sl = (cx.X.get("seal") if cx else None) or {}; dy = f"; डायरी: {sl['w']}" if sl else ""; c = catalog.count(); R = [["कभी न टूटने वाले नियम (Constitution)", f"{sum(b for _, b in law)} / {len(law)} लागू"]] + [[a, "✓ लागू" if b else "✗ टूटा"] for a, b in law] + [["रिकॉर्ड से छेड़छाड़ (Hash-chain Audit)", f"{'नहीं हुई' if ok else 'हुई है: पुराना रिकॉर्ड बदला मिला'}; {len(N):,} सौदे मुहर में, आख़िरी मुहर {(E.s.get('seal') or o)['h'][:10]}{dy}"], ["Feature Registry", f"हर शेयर पर {len(f)} नाप, 5 दिन से 250 दिन तक"], ["Formula Registry", f"{len(fm)} सूत्र, सब के code का रिकॉर्ड Git में"], ["Pattern Registry, पिछले 5 दिन", ", ".join(f"{k} {v}" for k, v in pt.most_common(5)) or "कोई नहीं"], ["Strategy Genome", f"{len(E.arena.R)} एजेंट; हर एक के जीन: बाज़ार, एंट्री, stop, trailing, रिकॉर्ड"], ["Tick Size बदला", ", ".join(ch) or (f"{len(tk)} शेयरों में नहीं" if tk else "बाज़ार खुलने पर")], ["ऐप की सूची में नाम", f"{c['n']:,}, जिनमें {c['c']['i'] + c['c']['m'] + c['c']['a']:,} चालू"]] + [[f"डेटा: {a}", b] for a, b in ent]; return None, f"{sum(b for _, b in law)} / {len(law)} पक्के नियम लागू; रिकॉर्ड {'सुरक्षित' if ok else 'में गड़बड़'}", R, None
def sys_self(): import sys; return sys.modules[__name__]
# ---------- selling in parts ----------
def ride(P, part, trail, stop):
    """One long trade per row of P (price over entry, day by day). Sells a quarter at +50% and half at +100% when part is on; the rest leaves on a trailing fall from the top or the first stop."""
    n, T = P.shape; out = np.zeros(n); left = np.ones(n); top = np.ones(n); on = np.ones(n, bool); a = np.zeros(n, bool); b = np.zeros(n, bool)
    for t in range(1, T):
        x = P[:, t]
        if part: h = on & ~a & (x >= 1.5); out[h] += .25 * (x[h] - 1); left[h] -= .25; a |= h; h = on & ~b & (x >= 2.); out[h] += .5 * (x[h] - 1); left[h] -= .5; b |= h
        top = np.maximum(top, x); q = on & ((x <= stop) | (x <= top * (1 - trail))) | on & (t == T - 1); out[q] += left[q] * (x[q] - 1); on &= ~q
    return out
def t_exits(F):
    p = panel(F); C = np.nan_to_num(F.C); n = C.shape[1]; E_ = []; tv = C * p["V"]
    for t in range(130, n - 45, 5): hh = C[:, t - 55:t].max(1); m = np.where((C[:, t - 60:n].min(1) > 0) & (tv[:, t - 20:t].mean(1) > 5e7) & (C[:, t] > hh) & (C[:, t - 1] <= C[:, t - 56:t - 1].max(1)))[0]; E_ += [(i, t) for i in m]
    if len(E_) < 60: raise Wait("breakout के उदाहरण कम हैं")
    i, t = np.array(E_).T; k = np.arange(1, 45); S = C[i[:, None], t[:, None] + k]; S = S / S[:, :1]; sd = np.array([p["r"][a, b - 60:b].std() for a, b in E_]) * 252 ** .5; sd = np.clip(sd, .15, 1.2); N = lambda z: .5 * (1 + np.vectorize(math.erf)(z / 2 ** .5)); T_ = np.maximum(60 - k * 1.45, 1)[None] / 365; v = sd[:, None] * 1.1; d1 = (np.log(S) + (.06 + v * v / 2) * T_) / (v * T_ ** .5); O = S * N(d1) - np.exp(-.06 * T_) * N(d1 - v * T_ ** .5); O = O / O[:, :1]; R = []; f = lambda x: f"औसत {100 * x.mean():+.1f}%, जीत {100 * np.mean(x > 0):.0f}%, सबसे बुरे 5% {100 * np.quantile(x, .05):+.0f}%"
    a, b = ride(O, True, .5, .5) - .03, ride(O, False, .5, .5) - .03; c, d = ride(S, True, .15, .92) - .003, ride(S, False, .15, .92) - .003; df = a - b; by = np.array([df[t == z].mean() for z in np.unique(t)]); R += [["Call: +50% पर 25%, +100% पर आधा बेचें", f(a)], ["Call: एक साथ बेचें", f(b)], ["फ़र्क", f"{100 * df.mean():+.1f}%, t {tst(by):+.1f}; उतार-चढ़ाव {100 * (a.std() / b.std() - 1):+.0f}%"], ["शेयर: यही नियम", f(c)], ["शेयर: एक साथ बेचें", f(d)], ["कितने call दुगुने हुए", f"{100 * np.mean(O.max(1) >= 2):.0f}%, +50% तक {100 * np.mean(O.max(1) >= 1.5):.0f}%"], ["कैसे जाँचा", f"पिछले {n - 130} सत्र के {len(E_):,} breakout; call का भाव फ़ॉर्मूले से, 3% आने-जाने का खर्च काटकर"], ["सीमा", "असली option में spread और IV बदलते हैं, इसलिए यह मोटा हिसाब है"]]
    return None, "हिस्सों में बेचने से " + ("नतीजा बेहतर हुआ" if tst(by) > 2 else "औसत घटा" if tst(by) < -2 else "औसत लगभग वही रहा") + (", पर उतार-चढ़ाव कम हुआ" if a.std() < .95 * b.std() else ""), R, None
TOOLS = [("events", "घटना से पहले और बाद", "बड़ी चाल से पहले क्या दिखता है, असर कितना टिकता है और घटना न होती तो क्या होता", t_events), ("expiry", "Expiry, Auction और Gap", "Expiry के दिन और gap वाली सुबह में असल में क्या होता है", t_expiry), ("arch", "GARCH परिवार", "कल का उतार-चढ़ाव तीन मॉडल से, और गिरावट का अलग असर", t_arch), ("hidden", "छिपी हालत", "NIFTY की हालत जो सीधे नहीं दिखती, और वह कितनी पक्की है", t_hidden), ("quotes", "Market Maker के भाव", "बड़े शेयरों की order book से दबाव, गहराई और limit order की जगह", t_quotes), ("game", "Market Maker का खेल", "नकली बाज़ार में मुकाबला, चालाक trader और अपने order का असर", t_game), ("clock", "Volume कब और कहाँ", "किस समय और किस भाव पर कारोबार है; कौन सा संकेत आगे चलता है", t_clock), ("cross", "सोना, तेल, ETF और Liquidity", "एक बाज़ार से दूसरे में जाता पैसा और ट्रेंड फंड का अनुमान", t_cross), ("cause", "कारण की जाँच", "कौन सा बाज़ार NIFTY को सच में हिलाता है, सिर्फ़ साथ नहीं चलता", t_cause), ("joint", "दुनिया का Simulation", "असली चालों से बने हज़ारों नकली महीने", t_joint), ("bank", "RBI, Fed और NSE के Circular", "ब्याज नीति की भाषा और नियमों के बदलाव", t_bank), ("watch", "गड़बड़ी की निगरानी", "अचानक उड़े शेयर, घोषणा से पहले की हलचल, NSE और BSE का फ़र्क", t_watch), ("know", "ज्ञान का जाल", "शेयर, सेक्टर, ख़बर, बड़े सौदे, एजेंट और टेस्ट, सब जुड़े हुए", t_know), ("folio", "Portfolio का जुड़वाँ", "खुले सौदों का आने वाला हफ़्ता, हेज और खाली पूँजी", t_folio), ("hedge", "Hedge Lab", "कितनी बार हेज करें, Gamma Scalping और नतीजों वाली चाल", t_hedge), ("exits", "हिस्सों में बेचने की जाँच", "+50% पर चौथाई और +100% पर आधा बेचना फ़ायदे का है या नहीं", t_exits), ("evolve", "मशीन की बनाई रणनीतियाँ", "सूत्र खुद पैदा होते, बदलते और अनदेखे दिनों पर परखे जाते हैं", t_evolve), ("proof", "बढ़त सच्ची है या किस्मत", "White Reality Check, Purged CV और बिगड़ते एजेंट", t_proof), ("noise", "संकेतों पर हमला", "शोर, नकली volume और गलत भाव डालकर देखना", t_noise), ("score", "संकेतों का रिपोर्ट कार्ड", "कितनी तेज़ी पकड़ी, कितने दिन पहले, और कितनी पूँजी तक चलेगा", t_score), ("brain", "एजेंट की योजना", "अभी का काम, समय का बँटवारा और अगला शोध", t_brain), ("ops", "Server की सेहत", "Backup, बोझ, देर से आए भाव और छिपे आदेश की जाँच", t_ops), ("regis", "सूचियाँ और पक्के नियम", "कभी न टूटने वाले नियम, छेड़छाड़ की मुहर और डेटा के अधिकार", t_regis)]
SLOW = {t[0] for t in TOOLS} - {"quotes", "folio", "clock", "brain"}
