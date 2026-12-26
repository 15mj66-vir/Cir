"""Momentum of every length (27 Dec 2026, the owner: a move of one minute is held a minute, a move of a month a month, up or down). One-minute prices of the indices, one unbroken line through nights and weekends.
A move begins when the change over a span (1 minute to 1 month) is several times what is usual for that span; the trade is held for as long as the move goes on and left when it gives back too much or turns. No clock closes it. What comes before 2025 chooses, 2025-26 judges.
`moves` counts with hindsight; `play` uses only what was known, enters and leaves at the next minute's opening price, and pays the costs."""
import datetime as dt
import numpy as np
IST = dt.timezone(dt.timedelta(hours=5.5)); VER = 2; COST = .0006          # an index future, both ways: tax, fees, brokerage, slippage
SPAN = {1: "1 मिनट", 2: "2 मिनट", 5: "5 मिनट", 15: "15 मिनट", 30: "30 मिनट", 60: "1 घंटा", 375: "1 दिन", 1875: "1 हफ़्ता", 7875: "1 महीना", 23625: "3 महीने"}; Z = (2., 3., 5.)
EX = dict(tr2="2 गुना आम चाल जितनी वापसी", gb35="सबसे ऊँचे फ़ायदे का 35% लौटे", gb50="सबसे ऊँचे फ़ायदे का आधा लौटे", flip="उसी पैमाने की चाल पलटे")
HOLD = ((2, "2 मिनट तक"), (5, "5 मिनट तक"), (30, "30 मिनट तक"), (375, "1 दिन तक"), (1875, "1 हफ़्ते तक"), (7875, "1 महीने तक"), (23625, "3 महीने तक"), (10 ** 9, "3 महीने से ज़्यादा"))
OPEN = {dt.date(2024, 1, 20), dt.date(2024, 3, 2), dt.date(2024, 5, 18), dt.date(2025, 2, 1), dt.date(2026, 2, 1)}          # weekend days on which NSE published closing prices
def real(X):
    """Without the exchanges' mock sessions: on some Saturdays the feed carries invented prices with jumps of a thousand points in a minute."""
    D = np.array([dt.datetime.fromtimestamp(t, IST).date().toordinal() for t in X[0]]); bad = [d for d in np.unique(D) if (d + 6) % 7 > 4 and dt.date.fromordinal(int(d)) not in OPEN]; ok = ~np.isin(D, bad); return [np.asarray(q)[ok] for q in X]
def line(T, O, H, L, C, day=375):
    """Facts of the whole line. day: candles in a day (1 for daily prices)."""
    T = np.asarray(T); O, H, L, C = (np.asarray(x, float) for x in (O, H, L, C)); n = len(C); D = np.array([dt.datetime.fromtimestamp(t, IST).date().toordinal() for t in T]) if day > 1 else np.arange(n); a = np.r_[0, np.where(np.diff(D))[0] + 1]; k = np.searchsorted(a, np.arange(n), "right") - 1; return dict(T=T, O=O, H=H, L=L, C=C, D=D, a=a, k=k, day=day)
def change(x, m):
    """(change over m candles, its usual size), both known at each candle. Spans under a day start at the day's opening price at the earliest."""
    C, O, a, k, day = x["C"], x["O"], x["a"], x["k"], x["day"]; n = len(C); i = np.arange(n)
    if m < day:
        j = i - m; full = j >= a[k]; b = np.where(full, C[np.maximum(j, 0)], O[a[k]]); r = C / b - 1; q = np.where(full, r * r, 0.); s = np.add.reduceat(q, a); c = np.add.reduceat(full.astype(float), a); u = np.full(len(a), np.nan)
        for d in range(20, len(a)): u[d] = np.sqrt(s[d - 20:d].sum() / max(c[d - 20:d].sum(), 1))
        return np.where(i - a[k] >= 1, r, 0.), u[k]
    e = np.r_[a[1:], n] - 1; dc = C[e]; dr = np.r_[0, dc[1:] / dc[:-1] - 1]; u = np.full(len(a), np.nan)
    for d in range(61, len(a)): u[d] = dr[d - 60:d].std()
    r = np.zeros(n); r[m:] = C[m:] / C[:-m] - 1; return r, u[k] * (m / day) ** .5
def play(x, m, z, ex, side=0, cost=COST, f=None):
    """All trades of one span: [candle in, candle out, side, entry, exit, net %, points after costs, best % on the way]."""
    r, u = f or change(x, m); C, O = x["C"], x["O"]; n = len(C); q = np.nan_to_num(r / u); up, dn = q > z, q < -z; g = np.zeros(n, int)
    if side >= 0: g[1:][up[1:] & ~up[:-1]] = 1
    if side <= 0: g[1:][dn[1:] & ~dn[:-1]] = -1
    E = np.where(g)[0]; R = []; p = 0
    while p < len(E):
        i = E[p]; s = g[i]
        if i + 1 >= n: break
        e = O[i + 1]; w = u[i]; top = 0.; b, step, out = i + 1, 64, None
        while b < n:
            c = np.arange(b, min(n, b + step)); v = (C[c] / e - 1) * s; t = np.maximum.accumulate(np.r_[top, v])[1:]; back = t - v
            bad = back > 2 * w if ex == "tr2" else back > np.maximum(1.5 * w, (.35 if ex == "gb35" else .5) * t) if ex[0] == "g" else (r[c] * s <= 0) | (back > 3 * w)
            if bad.any(): h = bad.argmax(); top = t[h]; out = c[h]; break
            top = t[-1]; b += step; step = min(step * 4, 65536)
        j = n - 1 if out is None else min(out + 1, n - 1); y = C[j] if out is None or out + 1 >= n else O[j]; R.append((i + 1, j, s, e, y, 100 * ((y / e - 1) * s - cost), (y - e) * s - cost * e, 100 * top)); p = np.searchsorted(E, j)
        if out is None: break
    return np.array(R, float).reshape(-1, 8)
def moves(x, m, z=3., lim=60):
    """With hindsight: separate moves over this span of at least z times the usual size, the largest first. [when it began, when it ended, %, points]"""
    r, u = change(x, m); C = x["C"]; q = np.abs(np.nan_to_num(r / u)); I = np.where(q >= z)[0]; R = []; last = -1
    while len(I):
        i = I[0]; w = I[I < i + m]; j = w[np.abs(r[w]).argmax()]; b = max(j - m, x["a"][x["k"][j]] - 1 if m < x["day"] else 0, 0); R.append((b, j, 100 * r[j], C[j] - C[j] / (1 + r[j]))); I = I[I >= j + m]
    return R
def runs(x, back):
    """With hindsight: the line cut into moves that each went on until `back` per cent of the price was given up. [began, ended, days, minutes, %, points]"""
    C = x["C"]; b = back / 100; R = []; way, lo, hi, il, ih = 0, C[0], C[0], 0, 0
    def put(i, j): R.append([when(x, i), when(x, j), int(x["k"][j] - x["k"][i] + 1), int(j - i), round(100 * (C[j] / C[i] - 1), 2), int(round(C[j] - C[i]))])
    for i in range(1, len(C)):
        c = C[i]
        if way >= 0 and c > hi: hi, ih = c, i
        if way <= 0 and c < lo: lo, il = c, i
        if way == 0 and c <= hi * (1 - b): way = -1; lo, il = c, i
        elif way == 0 and c >= lo * (1 + b): way = 1; hi, ih = c, i
        elif way > 0 and c <= hi * (1 - b): put(il, ih); way = -1; lo, il = c, i
        elif way < 0 and c >= lo * (1 + b): put(ih, il); way = 1; hi, ih = c, i
    return R
def tally(R):
    """How long the moves went on, and how many of each length."""
    o = []; a = 0
    for lim, w in HOLD: v = [r for r in R if a < r[3] <= lim]; o.append([w, len(v), sum(r[4] > 0 for r in v), round(float(np.mean([abs(r[4]) for r in v])), 2) if v else None]); a = lim
    return o
def when(x, i): t = dt.datetime.fromtimestamp(x["T"][int(i)], IST); return t.strftime("%Y-%m-%d %H:%M" if x["day"] > 1 else "%Y-%m-%d")
def st(p, pts=None):
    n = len(p)
    if n < 2: return dict(n=n)
    w, l = p[p > 0].sum(), -p[p < 0].sum(); return dict(n=n, win=int(round(100 * (p > 0).mean())), avg=round(float(p.mean()), 3), sum=round(float(p.sum()), 1), pf=round(float(w / l), 2) if l else None, t=round(float(p.mean() / max(p.std(), 1e-9) * n ** .5), 1), **({} if pts is None else dict(pts=int(pts.sum()))))
def report(name, x, spans=tuple(SPAN), cut=dt.date(2025, 1, 1), cost=COST, zm=lambda m: 3. if m <= 375 else 1.5, need=(60, 25)):
    yr = np.array([dt.datetime.fromtimestamp(x["T"][i], IST).year for i in x["a"]])[x["k"]]; c = int(np.searchsorted(x["T"], dt.datetime(cut.year, cut.month, cut.day, tzinfo=IST).timestamp())); out = dict(name=name, days=len(x["a"]), a=when(x, 0), b=when(x, len(x["C"]) - 1), spans={}); every = []
    row = lambda t: [when(x, t[0]), when(x, t[1]), int(t[2]), round(t[3], 1), round(t[4], 1), round(t[5], 2), int(round(t[6]))]
    for m in spans:
        f = change(x, m); M = moves(x, m, zm(m)); Y = {}; [Y.setdefault(int(yr[j]), []).append(p) for _, j, p, _ in M]; o = dict(n=len(M), years={str(y): dict(n=len(v), up=sum(a > 0 for a in v), avg=round(float(np.mean(np.abs(v))), 2)) for y, v in sorted(Y.items())}, big=[[when(x, b), when(x, j), round(p, 2), int(round(q))] for b, j, p, q in sorted(M, key=lambda v: -abs(v[2]))[:40]]); R = []
        for z in Z if m <= 375 else (1., 1.5, 2.):
            for ex in EX:
                for s in (0, 1, -1):
                    t = play(x, m, z, ex, s, cost, f); a = t[:, 0] < c; p, q = st(t[a, 5], t[a, 6]), st(t[~a, 5], t[~a, 6]); nd = need if m <= 375 else (15, 6); ok = bool(p["n"] >= nd[0] and p.get("pf") and p["pf"] >= 1.1 and p["t"] >= 2 and q["n"] >= nd[1] and q.get("pf") and q["pf"] >= 1.1 and q["t"] >= 1); R.append((dict(z=z, ex=ex, s=s, a=p, b=q, all=st(t[:, 5], t[:, 6]), ok=ok), t))
        every += R; G = [r for r in R if r[0]["a"]["n"] >= (nd[0])]
        if G: b, t = max(G, key=lambda r: r[0]["a"]["t"]); o["best"] = b; T_ = t[t[:, 5].argsort()[::-1]]; o["top"] = [row(v) for v in T_[:25]]; o["low"] = [row(v) for v in T_[-5:]]; y = yr[t[:, 0].astype(int)]; o["byyear"] = {str(k): st(t[y == k, 5], t[y == k, 6]) for k in np.unique(y)}; h = t[:, 1] - t[:, 0]; lo = 0; o["hold"] = []
        if G:
            for lim, w in HOLD if x["day"] > 1 else (): z_ = (h > lo) & (h <= lim) if lo else h <= lim; o["hold"].append([w, *[st(t[z_, 5], t[z_, 6]).get(k) for k in ("n", "win", "sum", "pts")]]); lo = lim
        o["good"] = max((r[0] for r in R if r[0]["all"]["n"] >= nd[0]), key=lambda r: r["all"]["t"], default=None); o["ok"] = [r[0] for r in R if r[0]["ok"]]; out["spans"][str(m)] = o
    
    if x["day"] > 1: out["runs"] = {str(b): dict(n=len(q), tally=tally(q), big=sorted(q, key=lambda v: -abs(v[4]))[:30]) for b in (.3, 1, 3) for q in [runs(x, b)]}
    out["tried"] = len(every); out["picked"] = sum(bool(r[0]["a"]["n"] >= need[0] and (r[0]["a"].get("t") or 0) >= 2 and r[0]["a"]["pf"] >= 1.1) for r in every); return out
def jumps(x, pts=(100, 200)):
    """One-minute jumps in points, the first minute of the day apart (that is the night's gap), with what the next minutes did."""
    C, O, a, k = x["C"], x["O"], x["a"], x["k"]; i = np.arange(len(C)); d = np.r_[0, np.diff(C)]; d[a] = C[a] - O[a]; first = i - a[k] < 1; R = []
    for j in np.where(~first & (np.abs(d) >= pts[0]))[0]:
        s = np.sign(d[j]); e = np.r_[a[1:], len(C)][k[j]] - 1; g = lambda q: int(round((C[min(j + q, e)] - C[j]) * s)); R.append([when(x, j), int(round(d[j])), g(1), g(5), g(15), g(60), int(round((C[e] - C[j]) * s))])
    return dict(n=len(R), n200=sum(abs(r[1]) >= pts[1] for r in R), rows=sorted(R, key=lambda r: -abs(r[1]))[:80], mean=[round(float(np.mean([r[q] for r in R])), 1) for q in range(2, 7)] if R else None)
