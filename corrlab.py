"""Correlation Intelligence, from the ChatGPT chat the owner shared on 26 Dec 2026: how markets move together, the calmest split of money, and the hedge ratio.
The app already had the 120-day table of shares, the lower-tail link, HRP, risk parity and Black-Litterman, so none of those is repeated here. New: four windows side by side, rank and changing (DCC) correlation, a breakdown alarm with its own past record, Ledoit-Wolf covariance, minimum variance with each part's share of the risk, a measured hedge ratio, and the joint risk of open trades.
Same contract as intel.py: real data or a plain wait, never an order. `joint` is read by shield.py, where it can only refuse a trade."""
import json, os
import numpy as np
import data as D, dates as DT
AS = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "^CNXIT": "IT शेयर", "^GSPC": "अमेरिका (S&P 500)", "GOLDBEES.NS": "सोना", "LTGILTBEES.NS": "सरकारी बॉन्ड", "BZ=F": "कच्चा तेल", "INR=X": "डॉलर"}
HOLD = ("^NSEI", "^NSEBANK", "^CNXIT", "GOLDBEES.NS", "LTGILTBEES.NS")                       # what money can be put in without a loan
try: REC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "corrlab.json")))
except Exception: REC = {}
# ---------- mathematics ----------
def clean(p, k=.12):
    """Drop a lone wrong price: a jump that is taken back within three days."""
    p = np.array(p, float)
    for i in range(1, len(p) - 1):
        for j in range(i + 1, min(i + 4, len(p))):
            if abs(np.log(p[i] / p[i - 1])) > k and abs(np.log(p[j] / p[i - 1])) < k / 3: p[i:j] = p[i - 1]; break
    return p
def cor(a, b): return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and np.std(a) > 0 and np.std(b) > 0 else 0.
def ranks(a):
    """Ranks from 0, ties averaged."""
    a = np.asarray(a); u, i, n = np.unique(a, return_inverse=True, return_counts=True); return (np.cumsum(n) - (n + 1) / 2)[i]
def spear(a, b): return cor(ranks(a), ranks(b))
def ledoit(X):
    """Ledoit-Wolf (2004): sample covariance pulled towards one common variance. X: days x assets. Returns covariance and the pull, 0 to 1."""
    X = np.asarray(X, float); X = X - X.mean(0); n, p = X.shape; S = X.T @ X / n; m = np.trace(S) / p; d2 = ((S - m * np.eye(p)) ** 2).sum() / p; b2 = min(d2, sum(((np.outer(x, x) - S) ** 2).sum() for x in X) / p / n ** 2); k = b2 / d2 if d2 > 0 else 1.; return k * m * np.eye(p) + (1 - k) * S, float(k)
def minvar(S, cap=1.):
    """Weights with the smallest variance, none below zero, none above cap, sum 1 (projected gradient)."""
    n = len(S); cap = max(cap, 1 / n); w = np.full(n, 1 / n); L = 1 / (2 * np.linalg.eigvalsh(S)[-1])
    for _ in range(4000):
        v = w - L * 2 * S @ w; lo, hi = v.min() - 1, v.max()
        for _ in range(60):
            t = (lo + hi) / 2
            if np.clip(v - t, 0, cap).sum() > 1: lo = t
            else: hi = t
        u = np.clip(v - hi, 0, cap); u /= u.sum()
        if np.abs(u - w).max() < 1e-9: return u
        w = u
    return w
def share(S, w):
    """Each part's share of the whole variance; sums to 1. w(Sw)/w'Sw is this share. The marginal contribution is Sw/sqrt(w'Sw), a different number."""
    v = float(w @ S @ w); return w * (S @ w) / v if v > 0 else np.zeros(len(w))
def dcc(x, y, G=((.01, .97), (.02, .96), (.03, .95), (.04, .94), (.05, .92), (.08, .88), (.02, .90)), base=None):
    """DCC(1,1) after an EWMA volatility for each side; a and b picked by likelihood from a short list. Entry t is the correlation expected for day t, from the days before it. base: take the long-run level from the first days only, for an honest test."""
    def z(r):
        v = np.var(r[:20]); o = np.zeros(len(r))
        for i, q in enumerate(r): o[i] = q / max(v, 1e-12) ** .5; v = .94 * v + .06 * q * q
        return o
    e, f = z(np.asarray(x, float)), z(np.asarray(y, float)); q0 = np.array([np.mean(e * e), np.mean(e * f), np.mean(f * f)]); best = None
    if base: q0 = np.array([np.mean(e[:base] ** 2), np.mean(e[:base] * f[:base]), np.mean(f[:base] ** 2)])
    for a, b in G:
        q = q0.copy(); R = np.zeros(len(e) + 1)
        for i in range(len(e)): R[i] = q[1] / (q[0] * q[2]) ** .5; q = (1 - a - b) * q0 + a * np.array([e[i] * e[i], e[i] * f[i], f[i] * f[i]]) + b * q
        R[-1] = q[1] / (q[0] * q[2]) ** .5; r = np.clip(R[:-1], -.999, .999); l = -.5 * np.sum(np.log(1 - r * r) + (e * e - 2 * r * e * f + f * f) / (1 - r * r))
        if best is None or l > best[0]: best = (l, R, (a, b))
    return best[1], best[2]
def beta(y, x): v = np.var(x); return float(np.cov(y, x, bias=True)[0, 1] / v) if v > 0 else 0.
def hedge(y, x, n=60):
    """Every day the hedge ratio comes from the n days before. Returns today's ratio and how much of the variance of y the hedge took away on days it had not seen."""
    b = np.array([beta(y[t - n:t], x[t - n:t]) for t in range(n, len(y))]); e = y[n:] - b * x[n:]; return beta(y[-n:], x[-n:]), float(1 - e.var() / y[n:].var()), b
def joint(z, C): z = np.asarray(z, float); return float(max(z @ np.asarray(C) @ z, 0) ** .5)
def broke(x, y, a=20, b=120):
    """How far the last a days' correlation has moved from the b days before them, in standard errors (Fisher z). One value per day, nan at the start."""
    n = len(x); o = np.full(n, np.nan); f = lambda r: np.arctanh(np.clip(r, -.999, .999))
    for t in range(a + b, n + 1): o[t - 1] = (f(cor(x[t - a:t], y[t - a:t])) - f(cor(x[t - a - b:t - a], y[t - a - b:t - a]))) / (1 / (a - 3) + 1 / (b - 3)) ** .5
    return o
def kind(r): return "साथ-साथ" if r >= .7 else "थोड़ा साथ" if r >= .3 else "अलग-अलग" if r > -.3 else "उल्टी तरफ़"
# ---------- the two tools of the market tab ----------
def closes(F):
    """Moves of the eight markets over the days all of them have a real price, about two years. A holiday anywhere joins two days into one move for every market; no old price is carried forward."""
    import intel as I, wide as W
    def f():
        P = {}
        for y in AS:
            try: r = W.net("2y" + y, lambda y=y: [np.asarray(v) for v in D.daily(y, "2y")[:5]])
            except I.Wait: continue
            P[y] = DT.series(r[0], clean(r[4]))
        if "^NSEI" not in P or len(P) < 5: raise I.Wait("आठ बाज़ारों का डेटा आ रहा है")
        end = max(P["^NSEI"]); P = {y: p for y, p in P.items() if len(p) >= 300}; d, X, out = DT.returns(P, 260, end, keep=400)
        if "^NSEI" not in X or len(X) < 5: raise I.Wait("आठ बाज़ारों का डेटा अधूरा है")
        return d, X
    return F.x.once("corr8", f)
def pair(X, a, b):
    """Two series ready to compare. America and oil close hours after Mumbai, and Yahoo's dollar day runs by London time, so with them both sides are taken over two days."""
    x, y = X[a], X[b]; far = {"^GSPC", "BZ=F", "INR=X"} & {a, b}; return (x[1:] + x[:-1], y[1:] + y[:-1]) if far else (x, y)
def t_match(F):
    d, X = closes(F); N = "^NSEI"; K_ = [k for k in AS if k in X]; C = [[1. if a == b else cor(*(v[-120:] for v in pair(X, a, b))) for b in K_] for a in K_]; R = []; al = []
    for k in K_[1:]:
        x, y = pair(X, N, k); w = {n: cor(x[-n:], y[-n:]) for n in (20, 60, 120, 250)}; z = broke(x[-140:], y[-140:])[-1] / (2 ** .5 if len(x) < len(X[N]) else 1); R.append([f"NIFTY और {AS[k]}: {kind(w[120])}", f"20 दिन {w[20]:+.2f}, 60 दिन {w[60]:+.2f}, 120 दिन {w[120]:+.2f}, साल {w[250]:+.2f}"])
        if abs(z) > 2: al.append(f"{AS[k]} {w[120]:+.2f} से {w[20]:+.2f}")
    if "^NSEBANK" in X: x, y = X[N][-250:], X["^NSEBANK"][-250:]; q, ab = dcc(x, y); R += [["NIFTY-BANKNIFTY, दर्जे से (Spearman)", f"{spear(x, y):+.2f}"], ["NIFTY-BANKNIFTY, कल का अनुमान (DCC)", f"{q[-1]:+.2f}"]]
    lo = X[N][-250:] <= np.quantile(X[N][-250:], .1); R.append(["NIFTY के साल के सबसे बुरे 25 दिनों में औसत", ", ".join(f"{AS[k]} {100 * X[k][-250:][lo].mean():+.1f}%" for k in K_ if k not in ("^GSPC", "BZ=F", "INR=X"))])
    A, B = REC.get("alarm"), REC.get("bad")
    if B: R.append([f"10 साल के {B['n']} सबसे बुरे हफ़्तों में", f"NIFTY {B['avg']['NIFTY']:+.1f}%, BANKNIFTY {B['avg']['BANKNIFTY']:+.1f}%, सोना {B['avg']['GOLD_ETF']:+.1f}%, सरकारी बॉन्ड {B['avg']['LTGILT']:+.1f}%"])
    if A: R.append(["साथ टूटने की घंटी का पुराना रिकॉर्ड", f"10 साल में {A['episodes']} बार; अगले 20 दिन में 3% से ज़्यादा गिरावट {A['down']}% बार, आम दिनों में {A['dbase']}%। यह गिरावट का संकेत नहीं है"])
    R.append(["सीमा", "अमेरिका, कच्चा तेल और डॉलर मुंबई के समय पर बंद नहीं होते, इसलिए उनका मेल दो-दो दिन की चाल से"]); R.append(["तारीख़ों का मिलान", f"सिर्फ़ वे {len(d)} दिन लिए जिन पर सभी {len(K_)} बाज़ारों का अपना असली भाव है; छुट्टी के दिन पुराना भाव नहीं भरा"]); nm = [AS[k] for k in K_]
    return None, "साथ बदला: " + "; ".join(al) if al else f"NIFTY के साथ BANKNIFTY {C[0][K_.index('^NSEBANK')]:+.2f}, सोना {C[0][K_.index('GOLDBEES.NS')]:+.2f}" if {"^NSEBANK", "GOLDBEES.NS"} <= set(K_) else "मेल की तालिका तैयार", R, None, None, None, dict(mat=dict(n=nm, m=[[round(v, 2) for v in r] for r in C]))
def held(F):
    """Open share trades of every paper account, in rupees, joined by name: names, rupees, 250 daily returns of each."""
    N = F.H.names; V = {}
    for q in F.E.s.pos("ARENA", "OPEN") + F.E.s.pos("MAIN", "OPEN") + F.E.s.pos("TEN", "OPEN") + F.E.s.pos("TRIO", "OPEN") + F.E.s.pos("WAVE", "OPEN"):
        if q.get("mkt", "EQ") == "EQ" and q.get("sym") in N: V[q["sym"]] = V.get(q["sym"], 0) + float(q.get("q") or q.get("have") or 0) * float(q.get("px") or q.get("mark") or q.get("e") or q.get("entry") or 0) * q.get("side", 1)
    S = [s for s, v in V.items() if v]; r = DT.rows(F.C[[N.index(s) for s in S]], keep=250) if S else None; return (S, np.array([V[s] for s in S], float), r) if r is not None else ([], np.zeros(0), None)
def t_calm(F):
    d, X = closes(F); K_ = [k for k in HOLD if k in X]; Z = np.array([X[k][-250:] for k in K_]).T; S, k = ledoit(Z); w = minvar(S, .4); e = np.full(len(K_), 1 / len(K_)); per = 250 / max((d[-1] - d[-251]) / 365.25, .5); yr = lambda u: 100 * (u @ S @ u * per) ** .5; pc = lambda u: ", ".join(f"{AS[K_[i]]} {100 * u[i]:.0f}%" for i in np.argsort(-u) if u[i] > .005)
    R = [["सबसे शांत बँटवारा, एक में 40% से ज़्यादा नहीं", pc(w)], ["साल का उतार-चढ़ाव", f"इससे {yr(w):.1f}%, सब में बराबर बाँटें तो {yr(e):.1f}%, सिर्फ़ NIFTY {yr(np.eye(len(K_))[0]):.1f}%"], ["बराबर बाँटने पर जोखिम कहाँ से आता है", pc(np.maximum(share(S, e), 0))], ["Ledoit-Wolf ने तालिका कितनी सुधारी", f"{100 * k:.0f}%"]]
    if "^NSEBANK" in X: b, ef, _ = hedge(X["^NSEBANK"], X["^NSEI"]); R.append(["BANKNIFTY को NIFTY से हेज करना", f"₹1 लाख BANKNIFTY के सामने ₹{b:.2f} लाख NIFTY; पिछले सवा साल में उतार-चढ़ाव का {100 * max(ef, 0):.0f}% कटा" if ef > 0 else "अभी यह हेज काम नहीं कर रहा"])
    n, V, r = held(F)
    if len(n) > 1: C, _ = ledoit(r.T); q = share(C, V); o = np.argsort(-q)[:3]; R.append([f"खुले {len(n)} शेयरों में जोखिम किसका", ", ".join(f"{n[i]} {100 * q[i]:.0f}%" for i in o)])
    P = REC.get("split")
    if P: R += [[f"{REC['from'][:4]} से अब तक: {a}", f"सालाना {v['cagr']:+.1f}%, सबसे बड़ी गिरावट {v['dd']:.0f}%"] for a, v in P.items() if not a.startswith("बिना")]
    R.append(["सीमा", "यह जोखिम घटाने का हिसाब है, कमाई का वादा नहीं; ऐप इससे अपने आप पैसा नहीं लगाता"]); return None, f"सबसे शांत बँटवारा: {pc(w)}", R, None, None, None, dict(sim=1)
TOOLS = [("match", "कौन सा बाज़ार किसके साथ चलता है", "आठ बाज़ारों का आपसी मेल, चार समय पर, और साथ टूटने की घंटी (Correlation)", t_match), ("calm", "सबसे कम जोखिम वाला बँटवारा और हेज", "पैसा कैसे बाँटें कि उतार-चढ़ाव सबसे कम हो, और हेज कितना रखें (Minimum Variance)", t_calm)]
SLOW = {"match", "calm"}
FORM = dict(match="ρ = cov(x, y) ÷ σₓσᵧ; घंटी: |z(ρ₂₀) − z(ρ₁₂₀)| > 2 मानक त्रुटि; DCC: Qₜ = (1 − a − b)Q̄ + a·εε′ + bQₜ₋₁", calm="min w′Σw, Σw = 1, w ≥ 0; जोखिम का हिस्सा = wᵢ(Σw)ᵢ ÷ w′Σw; हेज β = cov ÷ var")
