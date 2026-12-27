"""Every rule of algor.py on real closing prices of options (NSE 2018 on, BSE 2024 on). One position of a rule at a time in a name, seen at one close and taken at the next, one lot at today's size.
A trade is left the day its state turns over (algor.against). Costs: 23.6 rupees a leg and side, taxes, and half the bid-ask spread: 0.5% of the premium for an index, 1.5% for a share. R is the result over the largest possible loss (without a limit: the loss at a move of 2.5 usual sizes).
usage: bt.py measure SYM... | learn | sim SYM..."""
import sys, os, pickle, glob, json, datetime as dt, math, numpy as np, polars as pl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")); W = "/home/claude/w/"
import algog as G, algor as AR
from scipy.special import erf; G.erf = erf
CAP = float(os.environ.get("CAP", 0)); TAG = "c" if CAP else "t"          # CAP: largest loss in parts of the price; hedges are drawn in until it fits
LOT = dict(NIFTY=65, BANKNIFTY=30, FINNIFTY=60, MIDCPNIFTY=120, SENSEX=20); YH = dict(NIFTY="^NSEI", BANKNIFTY="^NSEBANK", SENSEX="^BSESN")
def load(s):
    q = pl.concat([pl.read_parquet(f).filter(pl.col("s") == s) for f in sorted(glob.glob(W + "fo/*.parquet"))]).unique(["d", "e", "k", "cp"]).sort("d", "e", "k"); D = {}
    for (d, e), g in q.group_by(["d", "e"], maintain_order=True): D.setdefault(d, {})[e] = (g["k"].to_numpy(), g["cp"].to_numpy(), g["c"].to_numpy(), g["oi"].to_numpy(), g["v"].to_numpy(), float(g["S"].max()), bool(g["m"].any()))
    return D
def closes(s, D):
    C = {}
    if s in YH:
        j = json.load(open(W + f"y_{YH[s]}.json"))["chart"]["result"][0]; C = {dt.datetime.utcfromtimestamp(t + 19800).date(): c for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]) if c}
    for d, E in D.items():
        if d in C: continue
        x = [v[5] for v in E.values() if v[5] > 0]
        if x: C[d] = x[0]; continue
        f = [(e, v[2][v[1] == 0]) for e, v in sorted(E.items()) if (v[1] == 0).any()]
        if f and f[0][1][0] > 0: C[d] = float(f[0][1][0]) * math.exp(-G.R * max((f[0][0] - d).days, 0) / 365)
    return C
class Book:
    def __init__(b, s): b.s = s; b.D = load(s); b.C = closes(s, b.D); b.days = [d for d in sorted(b.D) if d in b.C]; b.c = {}
    def ch(b, d, e):
        if (d, e) not in b.c:
            x = b.D[d].get(e); o = None
            if x and e > d:
                m = x[1] != 0; f = x[2][~m]; T = (e - d).days / 365
                if m.sum() >= 10: o = G.Chain(b.C[d], T, x[0][m], x[1][m], x[2][m], x[3][m], x[4][m], F=float(f[0]) if len(f) and f[0] > 0 and x[4][~m][0] > 0 else None); o = o if o.ok else None
            b.c[d, e] = o
        return b.c[d, e]
    def exps(b, d):
        E = b.D[d]; al = [e for e in sorted(E) if (E[e][1] != 0).sum() >= 10]; mo = [e for e in al if E[e][6]]; near = next((e for e in al if (e - d).days >= 3), None); mon = next((e for e in mo if (e - d).days >= 12), None) or (mo[-1] if mo else None); far = next((e for e in mo if mon and e > mon), None); wk = next((e for e in al if 4 <= (e - d).days <= 9), None); return near, mon, far, wk
def measure(s):
    b = Book(s); R = []
    for d in b.days:
        n, m, f, _ = b.exps(d); g = lambda e: b.ch(d, e) if e else None; a = g(m) or g(n)
        if a: R.append((d, G.measure(g(n), a, g(f))))
    b.c = {}; pickle.dump(R, open(W + f"m_{s}.pkl", "wb")); print(s, len(b.days), len(R), R[-1][0] if R else None, flush=True)
def hist(s):
    R = pickle.load(open(W + f"m_{s}.pkl", "rb")); H = {k: np.array([r[1][i] for r in R], float) for i, k in enumerate(G.KEYS)}; S = H["S"].copy(); f = np.ones(len(S))
    for i in range(1, len(S)):
        q = S[i] / S[i - 1]
        if q < .82 or q > 1.22: f[:i] *= q
    H["S"], H["flip"] = S * f, H["flip"] * f; return [r[0] for r in R], H, {R[i][0] for i in range(1, len(S)) if not .82 <= S[i] / S[i - 1] <= 1.22}
def targets(D):
    S, iv, sk = D["S"], D["iv"], D["sk"]; n = len(S); fw = lambda x: np.r_[x[5:], np.full(5, np.nan)]; r = fw(S) / S - 1; return np.stack([np.clip(r / np.maximum(D["rv20"] * (5 / 252) ** .5, 1e-4), -3, 3), np.clip(np.abs(r) / (.8 * iv * (5 / 252) ** .5), 0, 4), np.clip(fw(iv) / iv - 1, -.5, .5), np.clip((fw(sk) - sk) / np.nanstd(sk), -3, 3)], 1)
def learn(names, tag):
    """One ridge for each year, from the days before it only."""
    X, Y, D_ = [], [], []
    for s in names: d, H, _ = hist(s); Z = G.states(H); X.append(G.feats(Z)); Y.append(targets(Z)); D_ += d
    X, Y = np.concatenate(X), np.concatenate(Y); Dn = np.array([x.toordinal() for x in D_]); O = {}
    for y in range(2019, 2028):
        m = (Dn < dt.date(y, 1, 1).toordinal() - 10) & np.isfinite(Y).all(1)
        if m.sum() < 200: continue
        O[y] = [G.ridge(X[m], Y[m, j]).tolist() for j in range(4)]; t = (Dn >= dt.date(y, 1, 1).toordinal()) & (Dn < dt.date(y + 1, 1, 1).toordinal()) & np.isfinite(Y).all(1)
        if t.sum(): P = np.c_[X[t], np.ones(t.sum())] @ np.array(O[y]).T; print(tag, y, m.sum(), [round(float(np.corrcoef(P[:, j], Y[t, j])[0, 1]), 3) for j in range(4)], flush=True)
    pickle.dump(O, open(W + f"w_{tag}.pkl", "wb"))
def sim(s, tag):
    b = Book(s); dd, H, brk = hist(s); D = G.states(H); X = G.feats(D); ML = pickle.load(open(W + f"w_{tag}.pkl", "rb")); ix = s in LOT; Sl = b.C[b.days[-1]]; P, O = {}, []; slip = (lambda p, S: max(.00001 * S, .005 * p)) if ix else (lambda p, S: max(.0001 * S, .015 * p)); RU = [r for r in AR.A.values() if r["kind"] == "algo"]
    def cost(L, px, S, lot): return sum(23.6 / lot + (.0011 * p + slip(p, S) if l["cp"] else .0003 * p + .0001 * S) * abs(l["q"]) for l, p in zip(L, px))
    for i, d in enumerate(dd):
        if i < 70: continue
        S = b.C[d]; lot = LOT.get(s) or max(1, round(7.5e5 / S)); j = i - 1; d1 = dd[j]; z = G.Z(D, j, rate=G.rate(d1), **(G.learned(ML[d.year], X[j]) if d.year in ML else dict(pd=np.nan, pm=np.nan, pv=np.nan, ps=np.nan))); near, mon, far, wk = b.exps(d)
        if d in brk: P = {}; continue
        for no, p in list(P.items()):
            r = p["r"]; ex = r["ex"]; px, ok = [], True; dte = (p["e"] - d).days; c, f = b.ch(d, p["e"]) if dte > 0 else None, b.ch(d, p["ef"]) if p["ef"] else None
            for l in p["L"]:
                if dte <= 0 and not l["f"]: px.append(S if not l["cp"] else max(0., (S - l["K"]) * l["cp"])); continue
                y = f if l["f"] else c
                if y is None: ok = False; break
                px.append(y.F if not l["cp"] else y.px(l["K"], l["cp"]))
            if not ok:
                if dte <= 0 or (d - p["d"]).days > 45: P.pop(no)
                continue
            Fh = c.F if c else S; p["hg"] += p["h"] * (Fh - p["Fh"]); p["Fh"] = Fh          # the future is marked every day, held or not
            v = sum(l["q"] * (x - l["p"]) for l, x in zip(p["L"], px)) + p["hg"]; p["n"] += 1; w = None; tp, sl = ex["tp"], ex["sl"]
            if dte <= ex["dte"] or dte <= 0: w = "e"
            elif tp and p["mg"] and v >= tp * p["mg"] or tp and not p["mg"] and v >= tp * p["prem"]: w = "p"
            elif sl and v <= -sl * p["ml"]: w = "s"
            elif p["n"] >= ex["t"]: w = "t"
            elif ex["flip"] and p["dir"] and z.tr != p["dir"]: w = "f"
            elif AR.against(p["dir"], p["vs"], math.log(S / p["S"]) / p["mv"], z) and p["n"] >= 1: w = "x"
            else:
                g = AR.G.book(p["L"], c, f) if c and (r["hedge"] or ex.get("gam") or ex.get("band") or ex.get("gstop")) else None
                if g:
                    if ex.get("gam") and abs(g["gamma"]) > ex["gam"] * p["g0"]: w = "g"
                    if ex.get("band") and not ex["band"][0] <= g["delta"] * p["dir"] <= ex["band"][1]: w = "g"
                    if ex.get("gstop") and v < -p["gs"]: w = "s"
                    if not w and r["hedge"]:
                        dl = g["delta"] + p["h"]; bd = 0. if r["hedge"] == "d" else (1.5 * 1.5e-4 * S * g["gamma"] ** 2 / (1e-3 / S * 10)) ** (1 / 3) if r["hedge"] == "w" else r["hedge"]
                        if abs(dl) > max(bd, .02): p["hc"] += abs(dl) * .0004 * S; p["h"] = -g["delta"]
            if w:
                net = v - p["c"] - cost(p["L"], px, S, lot) * (0.4 if dte <= 0 else 1) - p["hc"]; k = (Sl / p["S"] if ix else 1.) * lot; O.append((no, s, p["d"].isoformat(), d.isoformat(), round(net / p["ml"], 4), round(net * k), round(p["ml"] * k), p["lim"], w, p["dir"], p["reg"])); P.pop(no)
        if i >= len(dd) - 2: continue
        for r in RU:
            no = r["no"]
            if no in P: continue
            e = wk if r["ten"] == "w" else mon
            if not e or not ix and (e - d).days < 10: continue
            c = b.ch(d, e)
            if not c: continue
            c1 = b.ch(d1, e)          # what the rule saw: yesterday's close. It buys and sells at today's
            if not c1: continue
            dr = r["gate"](z, c1)
            if dr is None: continue
            L = r["st"](z, dr, c1)
            if not L: continue
            f = b.ch(d, far) if far else None; L = G.place(L, c, f)
            if not L: continue
            fr = any(l["f"] for l in L); al = all(l["f"] for l in L if l["cp"])
            if al and fr: c0, e0 = f, far; L = [dict(l, f=0) for l in L]; fr = False
            else: c0, e0 = c, e
            if CAP:
                L = G.narrow(L, c0, f if fr else None, CAP * S)
                if not L: continue
            ml, mg, be, gx, yy = G.limits(L, c0, f if fr else None)
            if ml is None: m = np.abs(np.log(gx / c0.F)) < 2.5 * c0.atm * c0.T ** .5; rk = -float(yy[m].min())
            else: rk = ml
            if rk <= (.0008 if CAP else .0005) * S: continue
            g = G.book(L, c0, f if fr else None); u = z.rv20 / 252 ** .5 * S * (r["ex"].get("gstop") or 1); P[no] = dict(r=r, L=L, e=e0, ef=far if fr else None, d=d, S=S, ml=rk, lim=ml is not None, mg=mg, prem=max(sum(l["q"] * l["p"] for l in L if l["cp"]), .3 * rk), dir=0 if r.get("neutral") else dr, n=0, h=0., hg=0., hc=0., Fh=c0.F, c=cost(L, [l["p"] for l in L], S, lot), g0=max(abs(g["gamma"]), 1e-9), gs=abs(g["delta"]) * u + .5 * abs(g["gamma"]) * u * u, vs=g["vega"], mv=c0.atm * c0.T ** .5, reg=(int(z.tr), int(z.ivr > .5), int(z.comp > 0)))
            if r["hedge"] == "d" or r["hedge"] and r["hedge"] != "w" and abs(g["delta"]) > r["hedge"]: P[no]["h"] = -g["delta"]; P[no]["hc"] = abs(g["delta"]) * .0004 * S
        if i % 20 == 0: b.c = {k: v for k, v in b.c.items() if (d - k[0]).days < 3}
    pickle.dump(O, open(W + f"{TAG}_{s}.pkl", "wb")); print(s, len(O), flush=True)
if __name__ == "__main__":
    a = sys.argv
    if a[1] == "measure": [measure(s) for s in a[2:]]
    elif a[1] == "learn": learn(a[3:], a[2])
    else: [sim(s, a[2]) for s in a[3:]]
