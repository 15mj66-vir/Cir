"""The strategy factory's inventor: it writes its own ranking formulas, breeds the better ones and tries hard to disprove them.
A formula is data, a small tree of allowed names, never code: nothing is evaluated by Python, and a tree cannot grow past MAXN nodes.
Proof asked of a formula, in this order: it is chosen on the first part of the history only; it must beat the best formula that the same search finds when the future returns are shuffled between shares
(so luck from trying many formulas is priced in); it must then earn after costs on the last part, which the search never saw. One formula at most comes out, and it only gets a paper account."""
import numpy as np
COST = .0036                                              # one round trip, delivery, with slippage
HOLD, TOP, MAXN = 10, 20, 9
TERM = dict(r5="5 दिन की चाल", r21="1 महीने की चाल", r63="3 महीने की चाल", r126="6 महीने की चाल", vol="रोज़ का उतार-चढ़ाव", vr="volume की बढ़त", hi="साल के ऊँचे से नज़दीकी", rng="5 दिन के दायरे में जगह", sq="दायरे की सिकुड़न", to="कारोबार", smooth="चाल की सफ़ाई")
OP = dict(add="+", sub="−", mul="×", mn="दोनों में छोटा", mx="दोनों में बड़ा", neg="उल्टा")

def rank(X, U):
    """Place of each share among the day's tradable shares, -1 to 1. Others are nan."""
    Y = np.where(U & np.isfinite(X), X, np.nan); o = np.argsort(np.where(np.isnan(Y), np.inf, Y), 0); r = np.empty(Y.shape, np.float32); np.put_along_axis(r, o, np.broadcast_to(np.arange(len(Y), dtype=np.float32)[:, None], Y.shape), 0); n = np.isfinite(Y).sum(0); r = 2 * r / np.maximum(n - 1, 1) - 1; r[~np.isfinite(Y)] = np.nan; return r

def terms(X, U):
    """X: open, high, low, close, volume, value; shares by days. Every number on day t uses days up to t only."""
    o, h, l, c, v, t = (np.asarray(x, np.float64) for x in X); m, n = c.shape; c = c.copy()
    for i in range(1, n): k = np.isnan(c[:, i]); c[k, i] = c[k, i - 1]
    lag = lambda a, k: np.concatenate([np.full((m, k), np.nan), a[:, :-k]], 1); S = lambda a, k: (lambda z: np.concatenate([np.full((m, k - 1), np.nan), z[:, k:] - z[:, :-k]], 1) / k)(np.cumsum(np.insert(np.nan_to_num(a), 0, 0, 1), 1))
    def ext(a, k, f):                                     # running max or min in log steps
        b = a.copy(); w = 1
        while w < k: s = min(w, k - w); b = f(b, np.concatenate([np.full((m, s), np.nan), b[:, :-s]], 1)); w += s
        return b
    L = np.log(c); r = L - lag(L, 1); H, W = np.where(np.isnan(h), c, h), np.where(np.isnan(l), c, l); sd = np.sqrt(np.maximum(S(r * r, 21) - S(r, 21) ** 2, 0)); mv = S(v, 5) / np.maximum(S(v, 50), 1)
    a5, b5, a20, b20 = ext(H, 5, np.fmax), ext(W, 5, np.fmin), ext(H, 20, np.fmax), ext(W, 20, np.fmin); a60, b60 = ext(H, 60, np.fmax), ext(W, 60, np.fmin)
    F = dict(r5=L - lag(L, 5), r21=L - lag(L, 21), r63=L - lag(L, 63), r126=L - lag(L, 126), vol=sd, vr=mv, hi=c / ext(H, 250, np.fmax), rng=(c - b5) / np.maximum(a5 - b5, 1e-9), sq=(a20 - b20) / np.maximum(a60 - b60, 1e-9), to=S(t, 60), smooth=np.abs(L - lag(L, 63)) / np.maximum(63 * S(np.abs(r), 63), 1e-9))
    return {k: rank(x, U) for k, x in F.items()}, c

def ev(T, F):
    if isinstance(T, str): return F[T]
    a = ev(T[1], F)
    if T[0] == "neg": return -a
    b = ev(T[2], F)
    return a + b if T[0] == "add" else a - b if T[0] == "sub" else a * b if T[0] == "mul" else np.minimum(a, b) if T[0] == "mn" else np.maximum(a, b)
def size(T): return 1 if isinstance(T, str) else 1 + sum(size(x) for x in T[1:])
def text(T): return TERM[T] if isinstance(T, str) else f"उल्टा({text(T[1])})" if T[0] == "neg" else f"{OP[T[0]]}({text(T[1])}, {text(T[2])})" if T[0] in ("mn", "mx") else f"({text(T[1])} {OP[T[0]]} {text(T[2])})"
def valid(T):
    """Only known names, only the right shape, never too large: a stored formula is checked again before each use."""
    if isinstance(T, str): return T in TERM
    return isinstance(T, (list, tuple)) and len(T) > 1 and T[0] in OP and len(T) == (2 if T[0] == "neg" else 3) and size(T) <= MAXN and all(valid(x) for x in T[1:])
def grow(g, d=2):
    if d == 0 or g.random() < .3: return str(g.choice(list(TERM)))
    k = str(g.choice(list(OP))); return (k, grow(g, d - 1)) if k == "neg" else (k, grow(g, d - 1), grow(g, d - 1))
def parts(T, p=()): return [p] + ([] if isinstance(T, str) else [q for i, x in enumerate(T[1:], 1) for q in parts(x, p + (i,))])
def at(T, p): return T if not p else at(T[p[0]], p[1:])
def put(T, p, x): return x if not p else tuple(put(y, p[1:], x) if i == p[0] else y for i, y in enumerate(T))
def child(g, a, b):
    if g.random() < .5: P = parts(a); T = put(a, P[g.integers(len(P))], grow(g, 1))
    else: P, Q = parts(a), parts(b); T = put(a, P[g.integers(len(P))], at(b, Q[g.integers(len(Q))]))
    return T if size(T) <= MAXN else a

def ahead(c, U, hold=HOLD):
    """Return from the next close to the close `hold` days later, less the average share of that day."""
    n = c.shape[1]; Y = np.full(c.shape, np.nan)
    if n > hold + 1: Y[:, :n - hold - 1] = c[:, hold + 1:] / c[:, 1:n - hold] - 1
    Y = np.where(U & np.isfinite(Y), np.clip(Y, -.5, .5), np.nan)
    with np.errstate(all="ignore"): return Y - np.nansum(Y, 0) / np.maximum(np.isfinite(Y).sum(0), 1)
def basket(V, Y, D, top=TOP, cost=COST):
    """Excess return of the `top` best shares on each rebalancing day, after the cost of what was exchanged."""
    out, old = [], set()
    for t in D:
        v = np.where(np.isfinite(Y[:, t]), V[:, t], np.nan); k = np.flatnonzero(np.isfinite(v))
        if len(k) < 5 * top: continue
        b = k[np.argsort(-v[k], kind="stable")[:top]]; new = set(b.tolist()); out.append(float(Y[b, t].mean()) - cost * len(new - old) / top); old = new
    return np.array(out)
def tstat(x): return float(x.mean() / x.std(ddof=1) * len(x) ** .5) if len(x) > 5 and x.std() > 0 else 0.
def fit(T, F, Y, D): return tstat(basket(ev(T, F), Y, D)) - .05 * size(T)       # a longer formula must earn its length

def search(F, Y, D, seed=0, pop=60, gens=6):
    g = np.random.default_rng(seed); P = [t for t in TERM] + [("neg", t) for t in TERM]; P += [grow(g) for _ in range(pop - len(P))]; M = {}
    def f(T):
        k = repr(T)
        if k not in M: M[k] = fit(T, F, Y, D)
        return M[k]
    for _ in range(gens):
        P = sorted({repr(T): T for T in P}.values(), key=f, reverse=True)[:pop // 4]; n = len(P); P = P + [child(g, P[min(g.integers(n), g.integers(n))], P[g.integers(n)]) for _ in range(pop - n)]
    b = max(P, key=f); return b, f(b), len(M)
def shuffled(Y, seed):
    """The same returns given to other shares, whole histories at a time: what the search finds here is luck."""
    g = np.random.default_rng(seed); k = np.flatnonzero(np.isfinite(Y).mean(1) > .4); Z = Y.copy(); Z[k] = Y[g.permutation(k)]; return Z

def lab(X, U, start=130, split=.6, nulls=8, seed=0, pop=60, gens=6, tick=lambda: None):
    """One full research round. Returns the verdict with every number that led to it."""
    F, c = terms(X, U); Y = ahead(c, U); n = c.shape[1]; D = np.arange(start, n - HOLD - 1, HOLD); q = int(len(D) * split)
    if q < 8 or len(D) - q < 5: return dict(ok=False, w="इतिहास अभी छोटा है")
    A, B = D[:q], D[q + 1:]; T, s, tried = search(F, Y, A, seed, pop, gens); N = []
    for i in range(nulls): N.append(search(F, shuffled(Y, 900 + seed * 50 + i), A, seed + i + 1, pop, gens)[1]); tick()
    z = basket(ev(T, F), Y, B); y = 252 / HOLD; bar = max(N); t2 = tstat(z); a = float(z.mean()) if len(z) else 0.
    C = [("किस्मत से बेहतर", s > bar, f"इसका अंक {s:.2f}; {nulls} बार फेरबदल किए डेटा पर मिला सबसे अच्छा अंक {bar:.2f}"), ("अनदेखे दिनों में फ़ायदा", a > 0, f"खर्च काटकर औसत शेयर से साल में {a * y * 100:+.1f}% अलग"), ("अनदेखे दिनों में पक्का", t2 >= 1.65, f"t = {t2:.2f}, कम से कम 1.65 चाहिए")]
    return dict(ok=all(x[1] for x in C), T=T, say=text(T), tried=tried * (nulls + 1), s=round(s, 2), bar=round(bar, 2), a=round(a * y, 4), t=round(t2, 2), n=len(z), win=round(float((z > 0).mean()), 2) if len(z) else None, checks=[dict(n=x[0], ok=bool(x[1]), w=x[2]) for x in C], w="पास" if all(x[1] for x in C) else "फ़ेल: " + ", ".join(x[0] for x in C if not x[1]))
def today(T, X, U):
    """The formula's best shares on the last stored day, best first."""
    if not valid(T): raise ValueError("सूत्र मान्य नहीं")
    F, _ = terms(X, U); v = ev(T, F)[:, -1]; k = np.flatnonzero(np.isfinite(v)); return k[np.argsort(-v[k], kind="stable")[:TOP]]
