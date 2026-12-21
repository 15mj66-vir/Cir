"""Same-day NIFTY/SENSEX signals on closed 5-minute candles. Pure functions; same rules as the tests on 1-minute option prices, Nov 2021 - Nov 2026."""
END = 66   # bar 65 closes at 14:45: no new entry after that
def sessions(bars):
    """[(date, [(minute from 9:15, open, high, low, close)])] from (time, o, h, l, c), full days only except the last."""
    D = {}
    for d, *v in bars: D.setdefault(d.date(), {})[(d.hour * 60 + d.minute - 555) // 5] = v
    ks = sorted(D); return [(k, D[k]) for k in ks if len(D[k]) >= 66 or k == ks[-1]]
def filled(m, n=75):
    """Dense list of candles; a missing one repeats the previous close."""
    out = []; last = next((m[i][3] for i in sorted(m)), None)
    for i in range(n):
        if i in m: out.append(tuple(m[i])); last = m[i][3]
        else: out.append((last,) * 4)
    return out
def context(past):
    """What was known before today's open, from at least 21 earlier sessions."""
    if len(past) < 21: return None
    P = [filled(m) for _, m in past[-21:]]; H = [(max(b[1] for b in p), min(b[2] for b in p), p[-1][3], p[0][0]) for p in P]
    tr = [max(H[j][0], H[j-1][2]) - min(H[j][1], H[j-1][2]) for j in range(len(H) - 14, len(H))]
    sig = [sum(abs(p[i][3] / h[3] - 1) for p, h in zip(P[-14:], H[-14:])) / 14 for i in range(75)]
    c = [h[2] for h in H[-20:]]; return dict(ph=H[-1][0], pl=H[-1][1], pc=H[-1][2], atr=sum(tr) / 14, up=H[-1][2] > sum(c) / 20, sig=sig)
def signals(ctx, b, expiry):
    """{strategy: [(closed bar index, side)]} for today's candles b so far."""
    n = len(b); o, h, l, c = ([x[k] for x in b] for k in range(4)); E = min(n, END); S = {}
    if not n: return S
    avg, t = [], 0
    for i in range(n): t += (h[i] + l[i] + c[i]) / 3; avg.append(t / (i + 1))
    tr = [max(h[i], c[i-1] if i else ctx["pc"]) - min(l[i], c[i-1] if i else ctx["pc"]) for i in range(n)]; a5 = [sum(tr[max(0, i-11):i+1]) / len(tr[max(0, i-11):i+1]) for i in range(n)]
    for i in range(12, E):   # pullback to the day's average price, first of the day
        s = 1 if c[i] > avg[i] >= l[i] and c[i] > o[i] and c[i-3] > avg[i-3] and c[i] > o[0] else -1 if c[i] < avg[i] <= h[i] and c[i] < o[i] and c[i-3] < avg[i-3] and c[i] < o[0] else 0
        if s:
            if i < 30: S["expiry_pullback" if expiry else "day_pullback"] = [(i, s)]
            break
    for i in range(5, E, 6):   # move from the open 1.3 times larger than usual for this time of day
        s = 1 if c[i] > max(o[0], ctx["pc"]) * (1 + 1.3 * ctx["sig"][i]) else -1 if c[i] < min(o[0], ctx["pc"]) * (1 - 1.3 * ctx["sig"][i]) else 0
        if s: S["noise_break"] = [(i, s)]; break
    if expiry:
        for i in range(1, E):   # first 5-minute range breaks in the direction of the 20-day trend
            s = 1 if c[i] > h[0] else -1 if c[i] < l[0] else 0
            if s:
                if (s > 0) == ctx["up"]: S["expiry_open_break"] = [(i, s)]
                break
        if n >= 12: S["expiry_fly"] = [(11, 1)]
    q = [(i, 1 if c[i] > o[i] else -1) for i in range(6, E) if abs(c[i] - o[i]) > 1.8 * a5[i-1] and abs(c[i] - o[i]) > .7 * (h[i] - l[i])]
    q = [(i, s) for i, s in q if (c[i] - avg[i]) * s > 0 and (c[i] - o[0]) * s > 0][:4]
    if q: S["scalp_thrust"] = q
    return S
def zone(b, m0, n, up):
    """Stop level on the index: lowest low (CALL) or highest high (PUT) of the last n candles, only ever tightening. m0: entry minute from 9:15."""
    lv = None
    for k in range(m0 // 5 + 1, len(b) + 1):
        if k - m0 // 5 >= n // 2:
            z = min(x[2] for x in b[max(0, k-n):k]) if up else max(x[1] for x in b[max(0, k-n):k]); lv = z if lv is None else max(lv, z) if up else min(lv, z)
    return lv
