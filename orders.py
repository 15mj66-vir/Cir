"""Every single order, with its own number: born, changed, filled, cancelled. NSE sells such a feed only to members, at a high price; the Bitcoin exchange Bitstamp streams it free. So the order-level names of the owner's files are run here on real BTC orders.
What this proves is the method, not anything about Indian shares, and every screen says so. The feed is watched for three minutes in every thirty, which is about 50,000 messages.
`lab(E, T)` turns one recording into plain numbers; the t_ tools only show them. Nothing here can place an order."""
import collections, json, math, threading, time
import numpy as np
SEC, GAP = 180, 1800
def corr(a, b): return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and np.std(a) > 0 and np.std(b) > 0 else 0.
q = lambda v, p: float(np.quantile(v, p)) if len(v) else float("nan")
def record(sec=SEC):
    """One recording. E rows: time in seconds, kind (0 new, 1 changed, 2 gone), order number, side (+1 buy, -1 sell), price, size left, size traded so far. T rows: time, price, size, side of the taker, buy order, sell order."""
    from websockets.sync.client import connect
    E, T, lost, lag, last = [], [], 0, [], None
    with connect("wss://ws.bitstamp.net", open_timeout=15, max_queue=4096) as w:
        for c in ("live_orders_btcusd", "live_trades_btcusd"): w.send(json.dumps(dict(event="bts:subscribe", data=dict(channel=c))))
        t0 = time.time()
        while time.time() - t0 < sec:
            m = json.loads(w.recv(timeout=20)); k, d = m.get("event"), m.get("data") or {}
            if k == "trade": T.append((int(d["microtimestamp"]) / 1e6, float(d["price"]), float(d["amount"]), 1 if d["type"] == 0 else -1, int(d["buy_order_id"]), int(d["sell_order_id"]))); continue
            if k not in ("order_created", "order_changed", "order_deleted"): continue
            if last and m.get("pre_event_id") and m["pre_event_id"] != last: lost += 1
            last = m.get("event_id"); t = int(d["microtimestamp"]) / 1e6; lag.append(time.time() - t); E.append((t, ("order_created", "order_changed", "order_deleted").index(k), int(d["id"]), 1 if d["order_type"] == 0 else -1, float(d["price"]), float(d["amount"]), float(d.get("amount_traded") or 0)))
    return E, T, dict(lost=lost, lag=q(lag, .5), lag9=q(lag, .99))
def hawkes(t, T, it=60):
    """Self-exciting arrivals with one exponential kernel, by EM on at most 3000 events: base rate, share of events caused by earlier ones, half-life."""
    t = np.sort(np.asarray(t, float))[:3000]; n = len(t)
    if n < 100: return None
    t = t - t[0]; T = t[-1]; mu, a, b = .5 * n / T, .5, 5.
    for _ in range(it):
        A = B = 0.; S = N = D = P0 = 0.
        for i in range(1, n):
            g = t[i] - t[i - 1]; e = math.exp(-b * g); B = e * (B + g * (A + 1)); A = e * (A + 1); l = mu + a * b * A; w = a * b * A / l; S += w; D += a * b * B / l; P0 += mu / l
        mu, a, b = max((P0 + 1) / T, 1e-9), min(S / n, .98), min(max(S / max(D, 1e-9), .05), 500)
    return dict(mu=mu, n=a, hl=math.log(2) / b)
def lab(E, T, info=None):
    """All the measurements of one recording."""
    E = sorted(E, key=lambda e: e[0]); t0, t1 = E[0][0], E[-1][0]; O = {}; best = {1: None, -1: None}; B = []; by = {}
    for t, p, a, s, b_, s_ in T: by.setdefault(b_ if s < 0 else s_, []).append((t, a, p)); by.setdefault(s_ if s < 0 else b_, [])
    L = {1: {}, -1: {}}                                     # price levels: order numbers in the order they came
    def top(s): d = L[s]; return (max if s > 0 else min)(d) if d else None
    for e in E:
        t, k, i, s, p, a, f = e
        if k == 0:
            o = O[i] = dict(t=t, s=s, p=p, a=a, f=0., end=None); d = L[s].get(p); o["ahead"] = list(d) if d else []; b = best[s]; o["dist"] = None if b is None else (b - p) * s; o["w"] = sum(O[j]["left"] for j in o["ahead"] if j in O) if d else 0.; o["left"] = a; L[s].setdefault(p, {})[i] = 1
        else:
            o = O.get(i)
            if o is None: continue
            if k == 1: o["f"], o["left"] = f, a; continue
            o["end"] = t; o["f"] = max(o["f"], f); full = o["f"] > 0 and o["left"] <= 1e-9 or i in by and by[i] and sum(x[1] for x in by[i]) >= .99 * o["a"]; o["how"] = "fill" if full else "part" if o["f"] > 0 or by.get(i) else "cancel"; d = L[s].get(o["p"])
            if d: d.pop(i, None); d or L[s].pop(o["p"], None)
        if k == 0: best[s] = p if best[s] is None or (p - best[s]) * s > 0 else best[s]
        elif best[s] is not None and best[s] not in L[s]: best[s] = top(s)
        if best[1] and best[-1] and best[-1] > best[1] and (not B or B[-1][1:] != (best[1], best[-1])): B.append((t, best[1], best[-1]))
    M = np.array(B) if B else np.zeros((1, 3)); mt, mid = M[:, 0], (M[:, 1] + M[:, 2]) / 2; at = lambda x: float(mid[min(len(mid) - 1, max(0, np.searchsorted(mt, x) - 1))]); warm = t0 + min(30, (t1 - t0) * .15); A = [(i, o) for i, o in O.items() if o["t"] > warm]; Dn = [(i, o) for i, o in A if o["end"]]; life = np.array([o["end"] - o["t"] for _, o in Dn]); how = collections.Counter(o["how"] for _, o in Dn); span = t1 - t0; near = lambda o: abs(o["p"] / at(o["t"]) - 1) < .0005; R = dict(msgs=len(E), rate=len(E) / span, sec=span, orders=len(A), trades=len(T), how=dict(how), info=info or {}); C = [(i, o) for i, o in Dn if o["how"] == "cancel"]
    R["life"] = [q(life, p) for p in (.1, .5, .9, .99)]; ages = np.array([t1 - o["t"] for o in O.values() if not o["end"]]); R["age"] = [q(ages, .5), q(ages, .9), len(ages)]
    R["haz"] = [(a, b, 100 * float(((life >= a) & (life < b)).sum() / max(1, (life >= a).sum()))) for a, b in ((0, .1), (.1, 1), (1, 10), (10, 60))]; cn = [i for i, o in enumerate(Dn) if near(o[1])]; R["hazn"] = [q([life[i] for i in cn], .5), q(np.delete(life, cn), .5)]; lb = np.log10(np.maximum(life, 1e-4)); h, ed = np.histogram(lb, 24); pk = [i for i in range(1, 23) if h[i] > h[i - 1] and h[i] >= h[i + 1] and h[i] > .05 * h.sum()]; R["clus"] = [round(10 ** ((ed[i] + ed[i + 1]) / 2), 3) for i in pk][:3]
    # the same player asking again: same side and size within half a second of the cancel
    K = collections.defaultdict(list)
    for i, o in sorted(A, key=lambda z: z[1]["t"]): K[o["s"], round(o["a"], 8)].append(o)
    re_, mv, sz = 0, [], []; used = set(); ct = np.array([o["t"] for _, o in A])
    for i, o in C:
        n = next((x for x in K[o["s"], round(o["a"], 8)] if 0 <= x["t"] - o["end"] < .5 and id(x) not in used), None)
        if n: used.add(id(n)); re_ += 1; mv.append((n["p"] - o["p"]) * o["s"]); sz.append(n["t"] - o["end"])
    R["rep"] = [re_ / max(1, len(C)), q(sz, .5), float(np.mean(np.array(mv) > 0)) if mv else 0., float(np.mean(np.array(mv) < 0)) if mv else 0., re_]; ch = [len(v) for v in K.values() if len(v) > 5]; R["mm"] = [len(ch), sum(ch) / max(1, len(A))]
    pc = lambda L_, g: float(np.mean([(at(o["end"] + g) / at(o["end"]) - 1) * o["s"] * 1e4 for _, o in L_])) if L_ else 0.; big9 = q([o["a"] for _, o in C], .9); bn = [z for z in C if z[1]["a"] > big9 and near(z[1])]; R["after"] = [pc(bn, 1), pc(bn, 10), len(bn)]
    a = np.array([o["a"] for _, o in A]); R["size"] = [q(a, .5), q(a, .99), float(np.mean(np.abs(a * 1e4 - np.round(a * 1e4)) < 1e-6)), len(set(a.round(8))) / max(1, len(a))]; tl = np.sort(a)[-max(20, len(a) // 50):]; R["tail"] = 1 / max(1e-9, float(np.mean(np.log(tl / tl[0]))))
    P = [(i, by[i]) for i in by if len(by[i]) > 1]; R["part"] = [len([i for i in by if by[i]]), len(P), q([x[-1][0] - x[0][0] for _, x in P], .5) if P else 0., how.get("part", 0)]
    # the queue
    Z = [o for _, o in A if o["dist"] is not None and abs(o["dist"]) < 1e-9]; imp = [o for _, o in A if o["dist"] is not None and o["dist"] < 0]; R["join"] = [len(Z), len(imp), q([len(o["ahead"]) for o in Z], .5), q([o["w"] for o in Z], .5)]; gone = lambda o: [O[j]["end"] for j in o["ahead"] if j in O and O[j]["end"] and O[j]["end"] > o["t"]]; W = [(len(o["ahead"]), sum(x < (o["end"] or t1) for x in gone(o)), o) for o in Z if o["ahead"]]; R["move"] = [float(np.mean([b / a for a, b, _ in W])) if W else 0., float(np.mean([o.get("how") in ("fill", "part") for *_, o in W])) if W else 0., float(np.mean([o.get("how") in ("fill", "part") for o in imp])) if imp else 0.]; fr = [o for _, o in Dn if o["how"] in ("fill", "part")]; R["front"] = [q([len(o["ahead"]) for o in fr], .5) if fr else 0., len(fr)]; R["lost"] = float(np.mean([o["how"] == "cancel" and b > .5 * a for a, b, o in W if o["end"]])) if W else 0.
    nt = np.array([o["t"] for _, o in A if near(o)]); TT = [x[0] for x in T if x[0] > warm]; rf = [float((np.searchsorted(nt, x + 1) - np.searchsorted(nt, x))) for x in TT]; R["refill"] = [float(np.mean(rf)) if rf else 0., len(nt) / max(1, t1 - warm)]
    # state-dependent arrival (queue-reactive): what comes, by how thin the spread is
    if len(M) > 50 and len(nt) > 50: sp = M[:, 2] - M[:, 1]; ms = np.median(sp); s_at = sp[np.clip(np.searchsorted(mt, nt) - 1, 0, len(sp) - 1)]; dw = np.diff(mt, append=mt[-1]); R["react"] = [float((s_at <= ms).sum() / max(1e-9, dw[sp <= ms].sum())), float((s_at > ms).sum() / max(1e-9, dw[sp > ms].sum())), float(ms)]
    # time between events, bursts, self-excitement
    te = np.array([e[0] for e in E]); g = np.diff(te); g1 = g[g > 0]; R["gap"] = [q(g, .5) * 1e3, q(g, .99) * 1e3, float(g1.std() / g1.mean()), float(np.mean(g == 0)), int((g < 0).sum())]; c = np.bincount(((te - t0) * 10).astype(int)); R["burst"] = [float(c.max()), float(np.median(c)), int((c > c.mean() + 4 * c.std()).sum())]; s1 = np.bincount((te - t0).astype(int))[:-1]; R["msgz"] = float((s1.max() - s1.mean()) / (s1.std() + 1e-9)); R["fano"] = float(s1.var() / s1.mean()); m2 = s1 > np.quantile(s1, .75); R["reg"] = [float(np.mean(m2[1:][m2[:-1]])) if m2[:-1].any() else 0., .25]
    R["hawk"] = hawkes(nt, span); kd = np.array([e[1] if e[1] != 1 else 2 for e in E]); sd = np.array([e[3] for e in E]); tk = np.array([0 if k == 0 and s > 0 else 1 if k == 0 else 2 if s > 0 else 3 for k, s in zip(kd, sd)]); tr = [(x[0], 4 if x[3] > 0 else 5) for x in T]; al = np.array(sorted([(a_, b_) for a_, b_ in zip(te, tk)] + tr)); bn_ = np.zeros((6, int(span * 5) + 2)); np.add.at(bn_, (al[:, 1].astype(int), ((al[:, 0] - t0) * 5).astype(int).clip(0, bn_.shape[1] - 1)), 1); bz = (bn_ - bn_.mean(1, keepdims=True)) / (bn_.std(1, keepdims=True) + 1e-9); X1, Y1 = bz[:, :-1], bz[:, 1:]; G = np.linalg.solve(X1 @ X1.T + np.eye(6) * .02 * X1.shape[1], X1 @ Y1.T); h2 = X1.shape[1] // 2; Ga, Gb = (np.linalg.solve(x @ x.T + np.eye(6) * .02 * x.shape[1], x @ y.T) for x, y in ((X1[:, :h2], Y1[:, :h2]), (X1[:, h2:], Y1[:, h2:]))); R["cause"] = sorted([[int(i), int(j), round(float(G[i, j]), 3)] for i in range(6) for j in range(6) if i != j and Ga[i, j] * Gb[i, j] > 0 and min(abs(Ga[i, j]), abs(Gb[i, j])) > 3 / h2 ** .5], key=lambda z: -abs(z[2]))[:4]
    sq = collections.Counter(zip(tk[:-2].tolist(), tk[1:-1].tolist(), tk[2:].tolist())); pr = np.bincount(tk, minlength=4) / len(tk); ex = sorted(((n / (len(tk) * pr[a_] * pr[b_] * pr[c_] + 5), n, (a_, b_, c_)) for (a_, b_, c_), n in sq.items() if n > 30), reverse=True); R["seq"] = [round(ex[0][0], 1), ex[0][1], list(ex[0][2])] if ex else None; bs = np.bincount(((te[sd > 0] - t0) * 10).astype(int), minlength=len(c))[:len(c)]; ss = np.bincount(((te[sd < 0] - t0) * 10).astype(int), minlength=len(c))[:len(c)]; R["sync"] = corr(bs, ss)
    tt = np.array([x[0] for x in T]); R["q2t"] = [q([(x[0] - O[j]["t"]) * 1e3 for x in T for j in ((x[4],) if x[3] < 0 else (x[5],)) if j in O], .5), q(np.min(np.abs(te[:, None] - tt[None]), 0) * 1e3, .5) if 0 < len(tt) < 3000 else float("nan")]; R["tt"] = [float(np.mean(np.diff(np.sort(tt)) < .002)) if len(tt) > 2 else 0., float(np.mean((tt % 1) < .05)) if len(tt) else 0.]
    # one big order cut into small ones: the same side again and again, by one hand or in a steady rhythm
    par = collections.defaultdict(list)
    for x in T: par[x[4] if x[3] > 0 else x[5]].append(x)
    big = sorted(((sum(y[2] for y in v), len(v), v[0][3], v[0][0], v[-1][0], abs(v[-1][1] - v[0][1])) for v in par.values()), reverse=True); R["parent"] = [len(par), big[0][1] if big else 0, round(big[0][0], 4) if big else 0]; runs = []; r = []
    for x in sorted(T):
        if r and (x[3] != r[-1][3] or x[0] - r[-1][0] > 15): runs.append(r); r = []
        r.append(x)
    if r: runs.append(r)
    rl = [x for x in runs if len({y[4] if y[3] > 0 else y[5] for y in x}) >= 3]; g = np.random.default_rng(1); sg = np.array([x[3] for x in T]); mx = max((len(x) for x in runs), default=0); null = []
    for _ in range(200):
        z = g.permutation(sg); b_ = np.r_[0, np.where(np.diff(z))[0] + 1, len(z)] if len(z) else np.array([0, 0]); null.append(np.diff(b_).max() if len(b_) > 1 else 0)
    R["meta"] = [len(rl), mx, float(np.mean(np.array(null) >= mx)) if len(sg) else 1., float(np.mean([(at(x[-1][0] + 10) / at(x[-1][0]) - 1) * x[0][3] * 1e4 for x in rl])) if rl else 0., float(np.mean([(at(x[-1][0]) / at(x[0][0]) - 1) * x[0][3] * 1e4 for x in rl])) if rl else 0.]; go = [len(x) for x in runs]; R["more"] = [float(np.mean([n > 3 for n in go if n >= 3])) if any(n >= 3 for n in go) else 0., sum(n >= 3 for n in go)]; cv = [np.std(d) / max(np.mean(d), 1e-9) for x in rl if len(x) > 4 for d in [np.diff([y[0] for y in x])]]; R["rhy"] = [float(min(cv)) if cv else float("nan"), len(cv)]
    # patterns that a surveillance desk looks at. A pattern is a question, not a charge
    bigc = q(a, .98); sp_ = [o for _, o in C if o["a"] >= bigc and near(o) and o["end"] - o["t"] < 2]; tr1 = sum(any(o["t"] <= x[0] <= o["end"] + .5 and x[3] == -o["s"] for x in T) for o in sp_); lay = collections.Counter()
    for i, o in C:
        if o["end"] - o["t"] < 5 and abs(o["p"] / at(o["t"]) - 1) < .002: lay[o["s"], round(o["end"] * 20)] += 1
    st = np.bincount((np.array([o["t"] for _, o in C if o["end"] - o["t"] < .05]) - t0).astype(int), minlength=1); far = [o for _, o in A if abs(o["p"] / at(o["t"]) - 1) > .05]; rt = collections.Counter(round(x[2], 8) for x in T); two = sum(1 for i_ in range(len(T)) for j_ in range(i_ + 1, min(len(T), i_ + 20)) if T[i_][2] == T[j_][2] and T[i_][3] == -T[j_][3] and T[i_][1] == T[j_][1] and T[i_][2] > 1e-3 and abs(T[i_][0] - T[j_][0]) < 2); nz = sorted(((len(v), k) for k, v in K.items()), reverse=True)[:1]
    R["surv"] = dict(spoof=[len(sp_), tr1], layer=sum(n >= 5 for n in lay.values()), stuff=[float(st.max()), float(np.mean(life < .05))], far=len(far) / max(1, len(A)), wash=two, self_=sum(x[4] == x[5] for x in T), noise=[nz[0][0], round(nz[0][1][1], 6)] if nz else [0, 0]); R["at"] = time.time(); R["spr"] = float(np.median((M[:, 2] / M[:, 1] - 1) * 1e4)) if M[0, 1] else 0.; return json.loads(json.dumps(R, default=float).replace("NaN", "null").replace("Infinity", "null"))
class Watch:
    """The recorder: three minutes, then rest. A failure waits half an hour like a success, so the site is never pressed."""
    def __init__(self, s): self.s = s; self.R = s.get("orders"); self.err = None
    def run(self):
        time.sleep(240)
        while True:
            try: self.R = lab(*record()); import intel; intel.trim(); self.s.set("orders", self.R); self.err = None
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:120]
            time.sleep(GAP)
    def start(self): threading.Thread(target=self.run, daemon=True, name="orders").start(); return self
