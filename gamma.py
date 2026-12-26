"""Expiry-day option buying, the "gamma blast" (27 Dec 2026, the owner's question). Minute prices of the options that expired, from Dhan's five years, on expiry days only.
`peaks` says with hindsight what the best purchase of the day would have become. `tests` buys by rules that use only what was known, on every expiry day, the many quiet ones too. Before 2025 chooses, 2025-26 judges."""
import datetime as dt, json, os, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); VER = 1; W = 375; OUT = 372          # 15:27
FEE, TICK = .02, .05          # both ways together: tax, exchange, brokerage and slippage; at least a tick each way
RULE = dict(brk="दिन का सिरा टूटे तो उसी तरफ़ का option", box="30 मिनट का छोटा दायरा टूटे तो उसी तरफ़", mom="5 मिनट की तेज़ चाल की तरफ़", both="तय समय पर CALL और PUT दोनों")
AT = {"11:30": 135, "13:00": 225, "13:30": 255, "14:00": 285, "14:30": 315}; OTM = (0, 1, 2, 3)
EX = dict(end="अंत तक", half="आधा डूबे तो बाहर", trail="सबसे ऊपर से 40% गिरे तो बाहर", x3="3 गुना पर बेचें", x5="5 गुना पर बेचें")
def days(s): return [dt.date.fromisoformat(x) for x in json.load(open(os.path.join(HERE, "expiry.json")))[s]]
def fetch(dn, s, d, folder, sleep=time.sleep):
    """One expiry day of one index as fixed strikes: K, cp, P (contracts by [o, h, l, c] by minute), S (index by minute). Kept on the disk."""
    f = os.path.join(folder, f"{s}_{d}.npz")
    if os.path.exists(f): z = np.load(f); return z["K"], z["cp"], z["P"], z["S"]
    A = {}; S = np.full(W, np.nan, np.float32); t0 = dt.datetime(d.year, d.month, d.day, 9, 15, tzinfo=dt.timezone(dt.timedelta(hours=5.5))).timestamp(); got = 0
    for cp in (1, -1):
        for k in range(-10, 11):
            for t in range(6):
                try: x = dn.past(s, k, cp, d); break
                except Exception:
                    if t == 5: raise
                    sleep(12 * (t + 1))
            if not x: continue
            for T, o, h, l, c, v, K, u in zip(*x):
                i = int((T - t0) // 60)
                if not 0 <= i < W or c <= 0 or K <= 0: continue
                a = A.setdefault((K, cp), np.full((4, W), np.nan, np.float32)); a[:, i] = o, h, l, c; S[i] = u; got += 1
    if got < 3000: return None
    Q = sorted(A); K = np.array([q[0] for q in Q], np.float32); cp = np.array([q[1] for q in Q], np.int8); P = np.stack([A[q] for q in Q]); np.savez_compressed(f, K=K, cp=cp, P=P, S=S); return K, cp, P, S
def fill(P):
    """Last price carried on through minutes without a trade."""
    C = P[:, 3].copy()
    for i in range(1, W): C[:, i] = np.where(np.isnan(C[:, i]), C[:, i - 1], C[:, i])
    return C
def peaks(K, cp, P, S, low=2.):
    """[multiple, strike, side, minute in, price in, minute of the top, top] of the best single purchase of the day at a price of at least `low`."""
    C, H = P[:, 3], np.where(np.isnan(P[:, 1]), -1, P[:, 1]); F = np.maximum.accumulate(H[:, ::-1], 1)[:, ::-1]; M = np.full(C.shape, 0.); ok = (C[:, :-1] >= low) & (F[:, 1:] > 0); M[:, :-1][ok] = (F[:, 1:] / np.where(ok, C[:, :-1], 1))[ok]; a, i = np.unravel_index(M.argmax(), M.shape)
    if M[a, i] <= 0: return None
    j = i + 1 + int(H[a, i + 1:].argmax()); return [round(float(M[a, i]), 1), float(K[a]), int(cp[a]), int(i), round(float(C[a, i]), 2), int(j), round(float(H[a, j]), 2)]
def buy(K, cp, P, C, S, i, s, o, ex):
    """What one rupee becomes: option of side s, o strikes out of the money, bought in the minute after i. None when it has no price."""
    U = np.unique(K); u = S[i]; a = np.abs(U - u).argmin() + s * o
    if not 0 <= a < len(U): return None
    q = np.where((K == U[a]) & (cp == s))[0]
    if not len(q) or i + 1 >= OUT: return None
    q = q[0]; e = P[q, 0, i + 1]; e = e if np.isfinite(e) else C[q, i]
    if not np.isfinite(e) or e < 1: return None
    e = e + max(TICK, .005 * e); top = e; x = None
    for j in range(i + 1, OUT + 1):
        h, l, c = P[q, 1, j], P[q, 2, j], C[q, j]; h, l = (c if np.isnan(h) else h), (c if np.isnan(l) else l)
        if ex in ("half", "x3", "x5") and l <= .5 * e: x = min(.5 * e, P[q, 0, j] if np.isfinite(P[q, 0, j]) else .5 * e); break
        if ex == "trail" and c <= .6 * top: x = c; break
        if ex in ("x3", "x5") and h >= int(ex[1]) * e: x = int(ex[1]) * e; break
        top = max(top, c)
    x = C[q, OUT] if x is None else x; return max(0., (x - max(TICK, .005 * x)) / e - (FEE - .01)), i + 1, j, round(float(e), 2), round(float(x), 2), float(U[a])
def entry(S, k, t):
    """(minute, side) of the first signal at or after minute t, from the index alone; None when there is none before 15:10."""
    if k == "both": return (t, 0)
    r = np.diff(S, prepend=S[0])
    for i in range(max(t, 40), 355):
        x = S[i]
        if not np.isfinite(x): continue
        if k == "brk": h, l = np.nanmax(S[:i]), np.nanmin(S[:i]); s = 1 if x > h else -1 if x < l else 0
        elif k == "box": b = S[i - 30:i]; h, l = np.nanmax(b), np.nanmin(b); s = (1 if x > h else -1 if x < l else 0) if h - l < .0022 * x else 0
        else: v = np.nanstd(r[max(1, i - 125):i - 5]) * 5 ** .5; m = x - S[i - 5]; s = int(np.sign(m)) if v > 0 and abs(m) > 3 * v else 0
        if s: return i, s
    return None
def tests(L):
    """L: [(day, K, cp, P, S)]. One row a rule, start time, strike and exit, with every trade."""
    R = {}
    for d, K, cp, P, S in L:
        C = fill(P); S = S.copy()
        for i in range(1, W): S[i] = S[i] if np.isfinite(S[i]) else S[i - 1]
        for k in RULE:
            for t, m in AT.items():
                g = entry(S, k, m)
                if not g: continue
                for o in OTM:
                    for ex in EX:
                        X = [buy(K, cp, P, C, S, g[0], s, o, ex) for s in ((1, -1) if g[1] == 0 else (g[1],))]
                        if any(x is None for x in X): continue
                        R.setdefault((k, t, o, ex), []).append((d, float(np.mean([x[0] for x in X])), g[1], *X[0][1:]))
    return R
def st(m):
    m = np.asarray(m, float); r = m - 1; n = len(r)
    if n < 2: return dict(n=n)
    w, l = r[r > 0].sum(), -r[r < 0].sum(); return dict(n=n, win=int(round(100 * (r > 0).mean())), avg=round(float(m.mean()), 3), pf=round(float(w / l), 2) if l else None, t=round(float(r.mean() / max(r.std(), 1e-9) * n ** .5), 1), max=round(float(m.max()), 1), net1000=int(round(1000 * r.sum())))
def report(s, L, cut=dt.date(2025, 1, 1)):
    A = []
    for d, *x in L:
        p = peaks(*x)
        if p: A.append([d.isoformat(), *p])
    late = []
    for d, K, cp, P, S in L:
        Q = P.copy(); Q[:, :, :225] = np.nan; p = peaks(K, cp, Q, S)
        if p: late.append([d.isoformat(), *p])
    R = tests(L); rows = []
    for (k, t, o, ex), v in R.items():
        a, b = [x[1] for x in v if x[0] < cut], [x[1] for x in v if x[0] >= cut]; p, q = st(a), st(b); rows.append(dict(k=k, t=t, o=o, ex=ex, a=p, b=q, all=st([x[1] for x in v]), ok=bool(p["n"] >= 40 and p.get("pf") and p["pf"] >= 1.1 and p["t"] >= 2 and q["n"] >= 25 and q.get("pf") and q["pf"] >= 1.1 and q["t"] >= 1)))
    best = max((r for r in rows if r["a"]["n"] >= 40), key=lambda r: r["a"]["t"], default=None); out = dict(name=s, days=len(L), a=L[0][0].isoformat(), b=L[-1][0].isoformat(), day=sorted(A, key=lambda x: -x[1])[:60], late=sorted(late, key=lambda x: -x[1])[:60], size={str(n): sum(x[1] >= n for x in late) for n in (3, 5, 10, 20, 50, 100)}, years={}, tried=len(rows), ok=[r for r in rows if r["ok"]], best=best, top=sorted(rows, key=lambda r: -(r["all"].get("t") or -9))[:12], simple=[r for r in rows if r["k"] == "both" and r["ex"] == "end"])
    for y in sorted({x[0][:4] for x in late}): z = [x[1] for x in late if x[0][:4] == y]; out["years"][y] = dict(n=len(z), b5=sum(v >= 5 for v in z), b10=sum(v >= 10 for v in z), med=round(float(np.median(z)), 1))
    if best: v = R[best["k"], best["t"], best["o"], best["ex"]]; out["trades"] = [[x[0].isoformat(), round(x[1], 2), *x[2:]] for x in sorted(v, key=lambda x: -x[1])[:30]]; Y = {}; [Y.setdefault(x[0].year, []).append(x[1]) for x in v]; out["byyear"] = {str(y): st(z) for y, z in sorted(Y.items())}
    return out
