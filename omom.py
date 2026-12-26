"""Momentum in options only (27 Dec 2026, the owner's rule: up is a CALL, down is a PUT, held only while the move runs, out the moment it turns, nothing while there is no move).
The study: five years of one-minute NIFTY option prices from Dhan, expired contracts too. `whole` buys at the first candle of a run and sells at its last, which nobody can know in time. `trades` buys only after the run has shown itself. `why` counts what each loser died of. Before 2025 chooses, 2025-26 judges.
The team: takes the rule the study chose, on paper, in an account of its own of 10 lakh, and says plainly whether that rule passed."""
import datetime as dt, math, os, threading, time, traceback
import numpy as np
import data as D, opt
VER = 1; W = 375; LAST = 360; YEARS = 5; NEAR = 6; CUT = "2025-01-01"          # out by 15:15
LOT, FIX, TAX, SLIP, TICK = 65, 47.2, .0035, .0025, .05          # rupees a lot both ways, tax and exchange on the premium, half the bid-ask each way
SIG = {**{f"r{n}_{m}": f"{m} मिनट की लगातार {n} कैंडल एक तरफ़" for n in (3, 5) for m in (1, 3, 5, 15)}, **{f"m{n}": f"{n} मिनट में आम से 3 गुना तेज़ चाल" for n in (5, 15, 30)}}
OFF = {-2: "100 पॉइंट अंदर का (ITM)", 0: "ATM", 2: "100 पॉइंट बाहर का (OTM)"}; EX = dict(fade="दम घटते ही बाहर (कैंडल छोटी, रफ़्तार धीमी, volume कम: तीन में से दो)", read="दम घटते ही, या VWAP, RSI, EMA, OI और IV उल्टे होते ही बाहर", flip="पहली उल्टी कैंडल पर बाहर", trail="सबसे ऊपर से 25% गिरे तो बाहर", end="3:15 तक रखना"); FIL = dict(any="हर मोमेंटम", vote="सिर्फ़ जब VWAP, RSI, EMA, OI और IV में से ज़्यादातर साथ हों", strong="सिर्फ़ जब दम बढ़ रहा हो (आख़िरी कैंडल बड़ी और volume ज़्यादा)", trend="सिर्फ़ जब दिन का नया सिरा बन रहा हो"); STOP = .30
WHY = dict(turn="चाल वहीं रुकी या पलट गई", decay="चाल सही थी, पर premium नहीं बढ़ा", cost="फ़ायदा था, खर्च खा गया")
IND = dict(vwap="VWAP: भाव औसत के किस तरफ़", rsi="RSI: ताकत किस तरफ़, थकान है या नहीं", ema="EMA 9 और 21: छोटा ट्रेंड", oi="OI में बदलाव: PUT में ज़्यादा बना या CALL में", iv="IV: premium फूल रहा है या पिचक रहा है")
# ---------- prices ----------
def fetch(dn, a, b, folder, sleep=time.sleep, more=True):
    """Every session from a to b (at most 28 days) as fixed strikes: [(day, K, cp, C, S, V, O, I)], C the last price of each contract by minute, V the contracts traded in all of them, O the open interest of each, I the volatility at the money. Kept on the disk."""
    f = os.path.join(folder, f"neari_{a}_{b}.npz")
    if os.path.exists(f):
        z = np.load(f); return [(str(d), z[f"K{i}"], z[f"c{i}"], z[f"C{i}"], z[f"S{i}"], z[f"V{i}"], z[f"O{i}"], z[f"I{i}"]) for i, d in enumerate(z["days"])]
    A, S, V, O, I = {}, {}, {}, {}, {}; ist = dt.timezone(dt.timedelta(hours=5.5))
    for cp in (1, -1):
        for k in range(-NEAR, NEAR + 1):
            for t in range(6):
                try: x = dn.past("NIFTY", k, cp, a, b, more); break
                except Exception:
                    if t == 5: raise
                    sleep(12 * (t + 1))
            if not x:
                if k == -NEAR and cp > 0 and a == b and not dn.past("NIFTY", 0, 1, a, b, more): return []          # a holiday
                continue
            for T, o, h, l, c, v, K, u, oi, iv in zip(*x, *([[0.] * len(x[0])] * 2 if len(x) == 8 else [])):
                z = dt.datetime.fromtimestamp(T, ist); i = z.hour * 60 + z.minute - 555
                if not 0 <= i < W or c <= 0 or K <= 0 or u <= 0: continue
                d = z.date().isoformat(); A.setdefault(d, {}).setdefault((K, cp), np.full(W, np.nan, np.float32))[i] = c; O.setdefault(d, {}).setdefault((K, cp), np.full(W, np.nan, np.float32))[i] = oi if oi > 0 else np.nan; V.setdefault(d, np.zeros(W, np.float32))[i] += v; S.setdefault(d, np.full(W, np.nan, np.float32))[i] = u
                if k == 0 and iv > 0: I.setdefault(d, np.full((2, W), np.nan, np.float32))[0 if cp > 0 else 1, i] = iv
    R = [(d, np.array([q[0] for q in sorted(A[d])], np.float32), np.array([q[1] for q in sorted(A[d])], np.int8), np.stack([A[d][q] for q in sorted(A[d])]), S[d], V[d], np.stack([O[d][q] for q in sorted(A[d])]), np.nan_to_num(I[d][0], nan=0) / 2 + np.nan_to_num(I[d][1], nan=0) / 2 if d in I else np.zeros(W, np.float32)) for d in sorted(A) if np.isfinite(S[d]).sum() > 300]
    if not R: return R
    np.savez_compressed(f + ".tmp.npz", days=np.array([r[0] for r in R]), **{n + str(i): r[j] for i, r in enumerate(R) for j, n in ((1, "K"), (2, "c"), (3, "C"), (4, "S"), (5, "V"), (6, "O"), (7, "I"))}); os.replace(f + ".tmp.npz", f); return R
def probe(dn, last):
    """How many days Dhan gives in one call, and with which columns: asked once before the long reading. (days, with interest and volatility, what each try said)."""
    R = []; e = last - dt.timedelta(40)
    while e.weekday(): e -= dt.timedelta(1)
    for n, more in ((27, True), (27, False), (13, True), (6, True), (4, True), (1, True), (0, True), (6, False), (0, False)):
        dn.odd = None
        try: x = dn.past("NIFTY", 0, 1, e, e + dt.timedelta(n), more)
        except Exception as q: x = None; dn.odd = f"{type(q).__name__}: {q}"
        k = len({int(t // 86400) for t in x[0]}) if x else 0; R.append([n, more, k, len(x[0]) if x else 0, getattr(dn, "odd", None)])
        if k >= max(1, n * 5 // 10): return n, more, R
    return None, None, R
def carry(X):
    X = np.array(X, float); i = np.where(np.isfinite(X), np.arange(X.shape[-1]), 0); np.maximum.accumulate(i, -1, out=i); return np.take_along_axis(X, i, -1)
def filled(K, cp, C, S):
    """Prices carried through minutes without a trade, never below what the contract is worth at once."""
    S = carry(S); g = np.where(np.isfinite(S))[0]; S[:g[0]] = S[g[0]]; X = carry(C); v = np.maximum(0, (S[None] - K[:, None]) * cp[:, None]); return np.where(np.isfinite(C), X, np.fmax(X, v)), S
# ---------- momentum ----------
def usual(S): r = np.diff(S, prepend=S[0]); q = np.cumsum(np.r_[0., r * r]); i = np.arange(len(S)); a = np.maximum(i - 120, 1); return np.sqrt(np.maximum(q[i + 1] - q[a], 0) / np.maximum(i + 1 - a, 1))
def signals(S, k):
    """[(minute at whose close it is known, side, first minute of the move)] from closed candles alone."""
    n = len(S); R = []
    if k[0] == "m":
        w = int(k[1:]); u = usual(S)
        for i in range(max(40, w), n):
            z = u[i - w] * w ** .5; m = S[i] - S[i - w]
            if z > 0 and abs(m) > 3 * z: R.append((i, int(np.sign(m)), i - w))
        return R
    N, m = (int(x) for x in k[1:].split("_")); c = S[m - 1::m]; s = np.sign(np.diff(c, prepend=S[0])); run = 0; p = 0
    for j, x in enumerate(s):
        run = run + 1 if x and x == p else 1 if x else 0; p = x
        if run == N: R.append(((j + 1) * m - 1, int(x), (j + 1 - N) * m))
    return R
def trend(S, i, s): d = S[:i + 1]; h, l = d.max(), d.min(); return bool((S[i] - S[0]) * s > 0 and (h - S[i] if s > 0 else S[i] - l) <= .1 * (h - l))
def tf(k): return int(k.split("_")[1]) if k[0] == "r" else 5
def turned(S, i, s, m):
    """The minute at which the first candle against the side has closed, after minute i."""
    for j in range((i + 1) // m + 1, len(S) // m + 1):
        if (S[j * m - 1] - S[max(j * m - 1 - m, 0)]) * s < 0 and j * m - 1 > i: return j * m - 1
    return len(S)
def force(S, V, i, s, a, m):
    """How strong the move was when it was found: points and contracts for each m minutes of it."""
    k = max((i + 1 - a) / m, 1); return max((S[i] - S[max(a - 1, 0)]) * s / k, .01), (float(V[a:i + 1].sum()) / k if V is not None else 0.)
def pulse(S, V, i, s, a, m, z):
    """The running market read again at every minute after i, up to z: three signs that the move is losing its force. Rows: candle shrunk, no speed, volume gone."""
    b, vb = force(S, V, i, s, a, m); t = np.arange(i + 1, z + 1); mv = (S[t] - S[np.maximum(t - m, 0)]) * s; bf = (S[np.maximum(t - m, 0)] - S[np.maximum(t - 2 * m, 0)]) * s
    X = np.maximum.accumulate(S * s); old = X[np.maximum(t - m, 0)]; q = np.cumsum(np.r_[0., V]) if V is not None else None; vol = (q[t + 1] - q[np.maximum(t + 1 - m, 0)]) if q is not None and vb > 0 else np.full(len(t), np.inf)
    return np.stack([mv < .5 * b, (mv < bf) & (X[t] <= old), vol < .6 * vb])
def strong(S, V, i, s, a, m):
    """Is the force growing: the last candle at least as large as the average of the run, on more volume than in the half hour before."""
    b, vb = force(S, V, i, s, a, m); u = max(a - 30, 0); return bool((S[i] - S[max(i - m, 0)]) * s >= b and (V is None or a < 5 or vb > float(V[u:a].sum()) / (a - u) * m))
def positions(cp, O):
    """Open interest made in the last half hour, PUT less CALL, as a part of all of it, by minute: sellers of PUTs hold the market up, sellers of CALLs hold it down."""
    X = np.asarray(O, float); d = np.full_like(X, np.nan); d[:, 30:] = X[:, 30:] - X[:, :-30]; f = np.isfinite(d); tot = np.where(f, X, 0).sum(0); return np.where(tot > 0, (np.where(f, d, 0) * -cp[:, None]).sum(0) / np.maximum(tot, 1), np.nan)
def ema(x, n): return np.array(_ema(x.tolist(), 2 / (n + 1)))
def _ema(x, a):
    y = x[0]; R = []
    for v in x: y += a * (v - y); R.append(y)
    return R
def gauges(S, V, oi, iv):
    """The indicators by minute from what was known then: VWAP, RSI(14) on five-minute steps, EMA 9 and 21 of five minutes, positions, change of volatility in a quarter of an hour."""
    n = len(S); v = np.asarray(V, float) + 1e-9 if V is not None else np.ones(n); vw = np.cumsum(S * v) / np.cumsum(v); r = np.zeros(n); r[5:] = S[5:] - S[:-5]; u, d = np.zeros(n), np.zeros(n)
    for j in range(min(14, (n + 4) // 5)): u[5 * j:] += np.maximum(r, 0)[:n - 5 * j]; d[5 * j:] += np.maximum(-r, 0)[:n - 5 * j]
    rsi = np.where((u + d > 0) & (np.arange(n) >= 40), 100 * u / np.maximum(u + d, 1e-9), np.nan); iv = np.where(np.asarray(iv, float) > 0, iv, np.nan) if iv is not None else np.full(n, np.nan); di = np.full(n, np.nan); di[15:] = iv[15:] / iv[:-15] - 1; return dict(vwap=vw, rsi=rsi, ema=ema(S, 45) - ema(S, 105), oi=oi if oi is not None else np.full(n, np.nan), iv=di)
def votes(S, g, s):
    """Each indicator for (1), against (-1) or silent (0) about side s, by minute. A tired RSI is against."""
    z = lambda x: np.nan_to_num(x); r = np.where(np.isfinite(g["rsi"]), g["rsi"], 50.); r = r if s > 0 else 100 - r
    return np.stack([np.sign(S - g["vwap"]) * s, np.where(r > 85, -1, np.where(r >= 55, 1, np.where(r <= 45, -1, 0))), np.sign(g["ema"]) * s, np.where(np.abs(z(g["oi"])) > .005, np.sign(z(g["oi"])) * s, 0), np.where(z(g["iv"]) > .01, 1, np.where(z(g["iv"]) < -.01, -1, 0))]).astype(int)
def net(e, x):
    """What is left of one rupee of premium after every cost, less one."""
    a, b = e + max(TICK, SLIP * e), max(0., x - max(TICK, SLIP * x)); return (b - TAX * (a + b) / 2 - FIX / LOT) / a - 1
def pick(K, cp, u, s, o):
    q = np.where(cp == s)[0]
    if not len(q): return None
    at = round(u / 50) * 50 + 50 * o * s; j = q[np.abs(K[q] - at).argmin()]; return j if abs(K[j] - at) < 30 else None
def one(c, S, V, i, s, a0, ex, m, B=None):
    """Bought at the close of minute i + 1: (minute out, price in, price out)."""
    a = i + 1; z = min(LAST, W - 1)
    if a >= z or not np.isfinite(c[a]) or c[a] < 3: return None
    e = c[a]; p = c[a:z + 1]; hit = p <= (1 - STOP) * e
    if ex == "flip": t = turned(S, i, s, m) + 1 - a; hit[max(t, 1):] = True
    elif ex in ("fade", "read"):
        t = turned(S, i, s, m) + 1 - a; hit[max(t, 1):] = True; w = pulse(S, V, i, s, a0, m, z).sum(0) >= 2; w = w | (B[:, i + 1:z + 1].sum(0) <= -2) if ex == "read" else w; hit[1:] |= w[:len(hit) - 1]          # known at the close of a minute, sold in the next
    elif ex == "trail": hit |= p <= .75 * np.maximum.accumulate(p)
    hit[0] = False; j = int(hit.argmax()) if hit.any() else len(p) - 1; return a + j, float(e), float(p[j])
def trades(L):
    """Every rule on every day; one position at a time. {(signal, filter, strike, exit): [(day, side, net, gross, points caught, minute in, minute out)]}"""
    R = {}
    for d, K, cp, C, S, V, G in L:
        for k in SIG:
            m = tf(k); g = [(i, s, a, [f for f, y in (("any", True), ("vote", G[s][:, i].sum() >= 3), ("strong", strong(S, V, i, s, a, m)), ("trend", trend(S, i, s))) if y]) for i, s, a in signals(S, k) if i < LAST - 15]
            for o in OFF:
                for ex in EX:
                    T = {}
                    for i, s, a, F in g:
                        if i < 5 or all(T.get(f, -1) >= i for f in F): continue
                        q = pick(K, cp, S[i], s, o); r = None if q is None else one(C[q], S, V, i, s, a, ex, m, G[s])
                        if not r: continue
                        v = (d, s, net(r[1], r[2]), r[2] / r[1] - 1, float((S[r[0]] - S[i + 1]) * s), i + 1, r[0], tuple(G[s][:, i].tolist()))
                        for f in F:
                            if T.get(f, -1) < i: T[f] = r[0]; R.setdefault((k, f, o, ex), []).append(v)
    return R
def whole(L, k="r5_5"):
    """The same runs with hindsight: in at the first minute of the first candle, out at the close of the last one. And how far the index went before we could know, and after."""
    R = []; m = tf(k)
    for d, K, cp, C, S, V, G in L:
        for i, s, a in signals(S, k):
            if i >= LAST - 15 or a < 1: continue
            t = turned(S, i, s, m); z = min(t - m if t < len(S) else LAST, LAST); q = pick(K, cp, S[a], s, 0)
            if q is None or not np.isfinite(C[q][a - 1]) or C[q][a - 1] < 3: continue
            R.append((d, net(C[q][a - 1], C[q][z]), (S[i] - S[a - 1]) * s, (S[z] - S[i]) * s, (S[min(t, LAST)] - S[i]) * s, z == i))
    r = np.array([x[1:] for x in R], float)
    return dict(n=len(R), win=round(100 * float((r[:, 0] > 0).mean())), avg=round(100 * float(r[:, 0].mean()), 1), before=round(float(r[:, 1].mean()), 1), after=round(float(r[:, 2].mean()), 1), kept=round(float(r[:, 3].mean()), 1), ended=round(100 * float(r[:, 4].mean()))) if len(R) else dict(n=0)
def st(v):
    r = np.array([x[2] for x in v], float); n = len(r)
    if n < 2: return dict(n=n)
    w, l = r[r > 0].sum(), -r[r < 0].sum(); D_ = {}; [D_.setdefault(x[0], []).append(x[2]) for x in v]; y = np.array([sum(x) for x in D_.values()]); return dict(n=n, win=round(100 * float((r > 0).mean())), avg=round(100 * float(r.mean()), 2), gross=round(100 * float(np.mean([x[3] for x in v])), 2), pts=round(float(np.mean([x[4] for x in v])), 2), pf=round(float(w / l), 2) if l else None, t=round(float(y.mean() / max(y.std(), 1e-9) * len(y) ** .5), 1), up=round(100 * float(r[r > 0].mean()), 1) if w else 0, dn=round(100 * float(r[r < 0].mean()), 1) if l else 0)
def why(v):
    n = dict(turn=0, decay=0, cost=0)
    for x in v:
        if x[2] < 0: n["cost" if x[3] > 0 else "decay" if x[4] > 0 else "turn"] += 1
    t = sum(n.values()); return dict(n=t, **{k: round(100 * q / max(t, 1)) for k, q in n.items()})
def report(R, L):
    rows = []
    for (k, f, o, ex), V in R.items():
        for sd in (0, 1, -1):
            v = [x for x in V if not sd or x[1] == sd]; a, b = st([x for x in v if x[0] < CUT]), st([x for x in v if x[0] >= CUT]); rows.append(dict(k=k, f=f, o=o, ex=ex, side=sd, a=a, b=b, ok=bool(a["n"] >= 100 and b["n"] >= 50 and (a.get("pf") or 0) >= 1.1 and a["t"] >= 2 and (b.get("pf") or 0) >= 1.1 and b["t"] >= 1)))
    c = [r for r in rows if r["a"]["n"] >= 100]; best = max(c, key=lambda r: r["a"]["t"], default=None); f = lambda r: R[(r["k"], r["f"], r["o"], r["ex"])]; own = next((r for r in rows if (r["k"], r["f"], r["o"], r["ex"], r["side"]) == ("r5_5", "strong", 0, "read", 0)), None)
    out = dict(ver=VER, days=len({x[0] for x in L}), a=L[0][0], b=L[-1][0], tried=len(rows), ok=[r for r in rows if r["ok"]], best=best, own=own, top=sorted(c, key=lambda r: -r["a"]["t"])[:15], worst=sorted(c, key=lambda r: r["a"]["t"])[:3])
    out["exits"] = {k: {fl: {ex: dict(st(R[(k, fl, 0, ex)]), w=why(R[(k, fl, 0, ex)])) for ex in EX if (k, fl, 0, ex) in R} for fl in FIL} for k in ("r3_5", "r5_5")}
    v = R.get(("r3_5", "any", 0, "fade"), []); out["ind"] = {k: {n: [st([x for x in v if x[7][j] == q and (x[0] < CUT) == e]) for e in (True, False)] for n, q in (("with", 1), ("against", -1))} for j, k in enumerate(IND)}
    if own: out["ownwhy"] = why(f(own))
    if best:
        v = [x for x in f(best) if not best["side"] or x[1] == best["side"]]; out["bestwhy"] = why(v); Y = {}; [Y.setdefault(x[0][:4], []).append(x) for x in v]; out["years"] = {y: st(z) for y, z in sorted(Y.items())}
    return out
def prepare(d, K, cp, C, S, V, O, I): C, S = filled(K, cp, C, S); g = gauges(S, V, positions(cp, O), I); return (d, K, cp, C, S, V, {s: votes(S, g, s) for s in (1, -1)}), g
def study(dn, last, folder, stop, busy, say=lambda R: None, part=lambda g: None):
    """All of it, a month at a time, so that the machine's memory stays small. None when it was interrupted; the months read so far are on the disk."""
    os.makedirs(folder, exist_ok=True); R, H, days = {}, {k: [] for k in ("r3_5", "r5_5")}, []; a = last - dt.timedelta(365 * YEARS - 5); X = []; n, more, tried = probe(dn, last); say(tried)
    if n is None: raise ValueError("Dhan ने पुराने ऑप्शन भाव नहीं दिए")
    while a <= last: b = min(a + dt.timedelta(n), last); X += [(a, b)] if n or a.weekday() < 5 else []; a = b + dt.timedelta(1)
    more_ = {}; prem = []; import plays; PR, PF, PT, mem = {}, {}, {}, (None, None)
    for i, (a, b) in enumerate(X):
        if stop(): return None
        busy(i, len(X), a); q = [more_.pop(str(a))] if a == b and str(a) in more_ else fetch(dn, a, b, folder, more=more); more_.update({x[0]: x for x in q if x[0] > str(b)})          # Dhan often sends the next day along: used once, and it saves that day's reading
        more_ = {k: v for k, v in more_.items() if k > str(b)}; Z = [prepare(*x) for x in q if str(a) <= x[0] <= str(b)]; L = [x for x, _ in Z]
        for x, y in Z: mem = plays.collect((*x[:6], y), PR, PF, PT, mem)
        for k, v in trades(L).items(): R.setdefault(k, []).extend(v)
        if not L: continue
        for k in H: H[k].append(whole(L, k))
        days += [(x[0],) for x in L]; prem += [float(C[q][60]) for d, K, cp, C, S, V, G in L for q in [pick(K, cp, S[60], 1, 0)] if q is not None and np.isfinite(C[q][60])]
        if len(days) % 120 == 0 and len(days) < 1100: part(result(R, H, days, prem, PR, PF, PT))
    if len(days) < 200: raise ValueError(f"सिर्फ़ {len(days)} दिन आए")
    return result(R, H, days, prem, PR, PF, PT)
def result(R, H, days, prem, PR, PF, PT):
    import plays; g = report(R, days); g["whole"] = {}; g["prem"] = round(float(np.median(prem)), 1)
    for k, v in H.items(): v = [x for x in v if x["n"]]; n = sum(x["n"] for x in v); g["whole"][k] = dict(n=n, **{q: round(sum(x[q] * x["n"] for x in v) / n, 1) for q in ("win", "avg", "before", "after", "kept", "ended")})
    g["plays"] = plays.report(PR, PF, PT); return g
# ---------- the team ----------
START, RISK, DAY, MOST = 1e6, 5000., .015, 5; FIRST = dict(k="r5_5", f="strong", o=0, ex="read", side=0)
class Omom:
    BOOK, TITLE = "OMOM", "ऑप्शन Momentum टीम"
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.look = None; self.vd = None; self.vc = {}; self.oc = {}; self.ic = {}; self.read = None; self.S = None
    def off(self): return bool(self.s.get("omom_off"))
    def P(self, st="OPEN"): return self.s.pos(self.BOOK, st)
    def lab(self): return self.s.get("omom") or {}
    def rule(self): b = self.lab().get("best"); return {k: b[k] for k in FIRST} if b else FIRST
    def ready(self): b = self.lab().get("best"); return bool(b and b["ok"])
    def eq(self): return START + sum(p["pnl"] for p in self.P("CLOSED")) + sum(self.gain(p) for p in self.P())
    def fee(self, p, x): return FIX * p["q"] / LOT + TAX * (p["e"] + x) / 2 * p["q"]
    def gain(self, p): return (p["px"] - p["e"]) * p["q"] - self.fee(p, p["px"])
    def minutes(self):
        """NIFTY by the minute since 9:15 today, closed minutes only."""
        n = D.now(); d = n.date(); X = np.full(W, np.nan); C = None
        try:
            if self.E.dn.on(): C = self.E.dn.candles("^NSEI", d, d, 1)
        except Exception: C = None
        if C: T, c = C[0], C[4]
        else: j = D.chart("^NSEI", "1d", "1m"); T, c = j["timestamp"], j["indicators"]["quote"][0]["close"]
        for t, v in zip(T, c):
            z = dt.datetime.fromtimestamp(t, D.IST); i = z.hour * 60 + z.minute - 555
            if z.date() == d and 0 <= i < W and v and t + 60 <= n.timestamp(): X[i] = v
        g = np.where(np.isfinite(X))[0]
        if not len(g): return None
        X = carry(X[:g[-1] + 1]); X[:g[0]] = X[g[0]]; return X
    def volume(self, ch, n):
        """Contracts traded by minute in the strikes near the index, from the running totals of the chain."""
        d = n.date(); i = n.hour * 60 + n.minute - 555
        if self.vd != d: self.vd, self.vc, self.oc, self.ic, self.mid = d, {}, {}, {}, round(ch["S"] / 50) * 50          # the same strikes all day, so that the total only grows
        self.vc[i] = float(sum(x["v"] for (K, _), x in ch["C"].items() if abs(K - self.mid) <= 100 * NEAR)); at = float(round(ch["S"] / 50) * 50)
        self.oc[i] = {q: x["oi"] for q, x in ch["C"].items() if abs(q[0] - at) <= 50 * NEAR and x["oi"] > 0}; v = [x["iv"] for x in (ch["C"].get((at, 1)), ch["C"].get((at, -1))) if x and x["iv"] > 0]; self.ic[i] = sum(v) / len(v) if v else 0.
        self.oc = {q: x for q, x in self.oc.items() if q >= i - 40}
    def gauge(self, S, V):
        """The same indicators on today's running market; the last minute of positions and volatility from the readings of the chain."""
        n = len(S); oi, iv = np.full(n, np.nan), np.zeros(n); j = max(self.oc, default=None); o = min((x for x in self.oc if 25 <= (j or 0) - x <= 35), key=lambda x: abs(j - x - 30), default=None)
        if o is not None: a, b = self.oc[j], self.oc[o]; q = [x for x in a if x in b]; T = sum(a[x] for x in q); oi[-1] = sum((b[x] - a[x]) * x[1] for x in q) / T if T else np.nan
        for i, v in self.ic.items():
            if v and i < n: iv[i] = v
        if self.ic and not iv[-1]: iv[-1] = self.ic[max(self.ic)]
        if n > 15 and not iv[-16]: z = [i for i in self.ic if abs(i - (n - 16)) <= 3 and self.ic[i]]; iv[-16] = self.ic[min(z, key=lambda i: abs(i - n + 16))] if z else 0
        g = gauges(S, V, oi, iv); f = lambda x, k: round(float(x), k) if np.isfinite(x) else None; return g, dict(px=f(S[-1], 1), vwap=f(g["vwap"][-1], 1), rsi=f(g["rsi"][-1], 0), ema=f(g["ema"][-1], 1), oi=f(100 * oi[-1], 2), iv=f(iv[-1], 1) or None, div=f(100 * g["iv"][-1], 1))
    def flow(self, k):
        """The first k minutes of today as contracts a minute; None when a reading is missing in the last half hour."""
        g = [x for x in sorted(self.vc) if x >= k - 75]
        if len(g) < 2 or g[0] > max(k - 30, 1) or g[-1] < k - 1 or max(np.diff(g)) > 5: return None
        c = np.interp(np.arange(k + 1), g, [self.vc[x] for x in g]); return np.maximum(np.diff(c), 0)
    def analyse(self, S, V, s, i, a, m):
        """What the running market looks like now, for the owner and for the exit."""
        j = len(S) - 1; b, vb = force(S, V, i, s, a, m); mv = (S[j] - S[max(j - m, 0)]) * s; w = pulse(S, V, i, s, a, m, j)[:, -1] if j > i else np.zeros(3, bool); vol = None if V is None or vb <= 0 else round(100 * float(V[max(j + 1 - m, 0):j + 1].sum()) / vb)
        return dict(at=D.now().timestamp(), side=s, m=m, size=round(100 * float(mv / b)), slow=bool(w[1]), vol=vol, weak=int(w.sum()), w=["मोमेंटम में दम है", "एक निशान कमज़ोर", "दम घट गया", "दम ख़त्म"][int(w.sum())])
    def quiet(self, S, V, m):
        """No trade open: the last candle against the half hour before it."""
        i = len(S) - 1; a = max(i - 6 * m, 0)
        if i < 2 * m: return None
        mv = float(S[i] - S[i - m]); z = float(np.abs(np.diff(S[i::-m][:7])).mean()); vb = float(V[a:].mean()) * m if V is not None else 0
        return dict(at=D.now().timestamp(), side=int(np.sign(mv)), m=m, size=round(100 * abs(mv) / z) if z else None, slow=None, vol=round(100 * float(V[-m:].sum()) / vb) if vb else None, weak=None, w="अभी कोई सौदा खुला नहीं")
    def expiry(self, n):
        X = getattr(self.E.O, "known", None)
        if X is None or self.E.every("omomx", 7200): self.E.O.expiries(True); X = self.E.O.known
        return min((x for x in X if x >= n.date()), default=None)
    def sell(self, p, x, why):
        p.update(px=x, status="CLOSED", xw=why, closed=time.time()); p["pnl"] = self.gain(p); p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p); self.s.log("trade", f"{self.TITLE}: {p['label']} बेचा, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}")
    def greeks(self, p, z, u, n):
        """The Greeks of what is held, now and at entry."""
        e = dt.date.fromisoformat(p["exp"]); T = opt.years(e, n); v = opt.iv((z["bid"] + (z["ask"] or z["bid"])) / 2, u, p["K"], T, p["side"])
        return {k: round(x, 4 if k == "gamma" else 2) for k, x in dict(opt.greeks(u, p["K"], T, v, p["side"]), iv=100 * v).items() if k in ("delta", "gamma", "theta", "vega", "iv")} if v else None
    def manage(self, p, S, n):
        ch = self.E.O.chain(dt.date.fromisoformat(p["exp"]), 8); self.volume(ch, n); z = ch["C"].get((p["K"], p["side"])) or {}; b = z.get("bid") or 0; m = tf(p["rule"]["k"]); t = turned(S, p["i"], p["side"], m) if S is not None else W
        if b <= 0: return
        p["px"] = b; p["top"] = max(p["top"], b); p["low"] = min(p.get("low", 0), self.gain(p)); done = S is not None and t < len(S); ex = p["rule"]["ex"]; A = self.analyse(S, self.flow(len(S)), p["side"], p["i"], p["a"], m) if S is not None and len(S) - 1 > p["i"] else None; self.read = A or self.read; against = False
        if S is not None and len(S) - 1 > p["i"]:
            g, A["g"] = self.gauge(S, self.flow(len(S))); w = votes(S, g, p["side"])[:, -1]; A["votes"] = w.tolist(); against = int(w.sum()) <= -2
        try: p["gk"] = self.greeks(p, z, ch["S"], n) or p.get("gk"); p.setdefault("gk0", p["gk"])
        except (ValueError, ZeroDivisionError, OverflowError): pass
        if self.E.emergency(): self.sell(p, b, self.E.emergency())
        elif b <= p["stop"]: self.sell(p, b, "stop लगा")
        elif ex in ("fade", "read") and A and A["weak"] >= 2: self.sell(p, b, "दम घटा: " + ", ".join(([f"कैंडल शुरू की {max(A['size'], 0)}% रह गई"] if A["size"] < 50 else []) + (["रफ़्तार धीमी"] if A["slow"] else []) + ([f"volume {A['vol']}% रह गया"] if A["vol"] is not None and A["vol"] < 60 else [])))
        elif ex == "read" and against: self.sell(p, b, "इंडिकेटर उल्टे हुए: " + ", ".join(k.upper() for k, x in zip(IND, A["votes"]) if x < 0))
        elif ex in ("flip", "fade", "read") and done: self.sell(p, b, "मोमेंटम पलटा, तुरंत बाहर")
        elif ex == "trail" and b <= .75 * p["top"]: self.sell(p, b, "ऊपर से 25% लौटा")
        elif n.time() >= dt.time(15, 15) or p["day"] != n.date().isoformat(): self.sell(p, b, "दिन ख़त्म")
        else: self.s.put(p)
    def tick(self, n):
        if not D.nse_open(n) or n.time() < dt.time(9, 20): return
        with self.lock:
            O = self.P(); today = n.date().isoformat(); S = self.S = self.minutes()
            for p in O: self.manage(p, S, n)
            r = self.rule(); T = [p for p in self.P() + self.P("CLOSED") if p["day"] == today]; self.look = dict(at=n.isoformat(), w="मोमेंटम का इंतज़ार")
            if S is not None and not O:
                e = self.expiry(n)
                if e: self.volume(self.E.O.chain(e, 50), n)
                V = self.flow(len(S)); self.read = self.quiet(S, V, tf(r["k"]))
                if self.read: g, self.read["g"] = self.gauge(S, V); self.read["votes"] = votes(S, g, self.read["side"] or 1)[:, -1].tolist()
            if S is None or self.P() or self.off() or self.E.halted() or n.time() >= dt.time(15, 0): return
            if len(T) >= MOST or sum(p.get("pnl", 0) for p in T) <= -DAY * START + RISK: self.look["w"] = "आज की हद पूरी, अब कल"; return
            g = [x for x in signals(S, r["k"]) if len(S) - 1 - x[0] <= 1]
            if not g: return
            i, s, a = g[-1]; key = f"{today}:{i}:{s}"; w = "CALL" if s > 0 else "PUT"
            if self.s.get("omom_last") == key: return
            self.s.set("omom_last", key)
            if r["side"] and r["side"] != s: self.look["w"] = f"{w} वाली तरफ़ यह नियम नहीं लेता"; return
            if r["f"] == "trend" and not trend(S, i, s): self.look["w"] = "चाल है, पर दिन का नया सिरा नहीं; छोड़ा"; return
            if r["f"] == "strong" and not strong(S, self.flow(len(S)), i, s, a, tf(r["k"])): self.look["w"] = f"{w} की चाल दिखी, पर दम बढ़ नहीं रहा; छोड़ा"; return
            if r["f"] == "vote" and votes(S, self.gauge(S, self.flow(len(S)))[0], s)[:, -1].sum() < 3: self.look["w"] = f"{w} की चाल दिखी, पर इंडिकेटर साथ नहीं; छोड़ा"; return
            bad = self.E.room.why("NIFTY", s, "day", self.TITLE)
            if bad: self.look["w"] = bad; self.s.log("trade", f"{self.TITLE}: NIFTY {w} छोड़ा। {bad}"); return
            self.buy(n, s, i, a, S, r)
    def buy(self, n, s, i, a0, S, r):
        e = self.expiry(n)
        if not e: return
        ch = self.E.O.chain(e, 5); C = ch["C"]; K = float(round(ch["S"] / 50) * 50 + 50 * r["o"] * s); z = C.get((K, s)); w = "CALL" if s > 0 else "PUT"
        if not z or not z["bid"] or not z["ask"] or z["ask"] < 3 or time.time() - ch["at"] > 240: self.look["w"] = "ऑप्शन का ताज़ा भाव नहीं मिला"; return
        if z["ask"] - z["bid"] > max(.02 * z["ask"], .5): self.look["w"] = "Bid-Ask का फ़र्क बहुत बड़ा"; return
        a = z["ask"]; per = LOT * (STOP * a + TAX * a) + FIX; k = math.floor(min(RISK / per, .1 * START / (a * LOT)))
        if k < 1: self.look["w"] = "एक lot में भी नुकसान ₹5,000 से ऊपर जा सकता है"; return
        p = dict(sym="NIFTY", side=s, K=K, exp=e.isoformat(), label=f"NIFTY {K:.0f} {w}", e=a, q=k * LOT, stop=(1 - STOP) * a, top=a, px=z["bid"], i=i, a=a0, S=float(S[-1]), day=n.date().isoformat(), r0=per * k, rule=r, ok=self.ready(), at=time.time()); self.s.addpos(p, self.BOOK, "OPEN"); self.s.log("trade", f"{self.TITLE}: {p['label']} ख़रीदा, ₹{a:,.2f}, {p['q']} units, stop ₹{p['stop']:,.2f}। {SIG[r['k']]}"); self.look["w"] = p["label"] + " ख़रीदा"
    def run(self):
        while True:
            n = D.now()
            try: self.S = None; self.tick(n); self.E.plays.tick(n, self.S, self.flow(len(self.S)) if self.S is not None else None); self.E.err.pop(self.TITLE, None)
            except Exception as e: self.E.err[self.TITLE] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(15 if D.nse_open(n) else 60)
    def say(self, r): return [SIG[r["k"]], FIL[r["f"]], {0: "CALL और PUT दोनों", 1: "सिर्फ़ CALL", -1: "सिर्फ़ PUT"}[r["side"]], OFF[r["o"]], EX[r["ex"]]]
    def view(self):
        O, C = self.P(), self.P("CLOSED"); g = self.lab(); f = lambda p: dict(n=p["label"], e=round(p["e"], 2), px=round(p["px"], 2), stop=round(p["stop"], 2), q=p["q"], d=p["day"], w=p.get("xw"), ml=round(p["r0"]), gk=p.get("gk"), gk0=p.get("gk0"), pnl=round(p.get("pnl", self.gain(p)))); b = self.E.school.busy
        return dict(off=self.off(), eq=round(self.eq()), open=[f(p) for p in O], closed=[f(p) for p in C[::-1][:20]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, look=self.look, read=self.read, rule=self.say(self.rule()), ready=self.ready(), busy=[b["i"], b["of"]] if b and b.get("lab") == "omom" else None, why=WHY, ind=IND, lab={k: g.get(k) for k in ("days", "a", "b", "tried", "best", "own", "ownwhy", "bestwhy", "years", "whole", "exits", "ind")} | dict(nok=len(g["ok"])) if g.get("ver") == VER else None)
    def health(self): return dict(off=self.off(), rule=self.rule(), ok=self.ready(), open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()), look=self.look, read=self.read, lab=bool(self.lab()))
