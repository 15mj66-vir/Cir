"""Which hedged option strategy earned in which market condition, on NSE's real closing premiums of every F&O share and index, July 2024 to now.
Seen at the close of day t, bought at the closing premium of day t+1. Every leg loses 1.5% of its premium to the spread each way, plus 47 rupees. Only pairs whose largest gain is at least twice the largest loss are allowed (the owner's 1:2)."""
import os, sys, pickle, glob, json, datetime as dt, numpy as np, collections, warnings; warnings.filterwarnings("ignore")
h = os.path.dirname(os.path.abspath(__file__)); P = sorted(glob.glob(h + "/raw/*.pkl")); Z = [pickle.load(open(p, "rb")) for p in P]; DAY = [os.path.basename(p)[:10] for p in P]; T = len(DAY); print(T, DAY[0], DAY[-1])
z = np.load(h + "/../tactics_2026-12-24/panel.npz"); N = {s: i for i, s in enumerate(map(str, z["n"]))}; PD = list(map(str, z["d"])); X = z["x"]; at = {d: i for i, d in enumerate(PD)}
sys.path.insert(0, h + "/../.."); import data as D, quant as Q
def feats():
    out = {}
    for s in {s for F, _ in Z for s in F}:
        if s in N:
            x = X[:, N[s]]; k = np.where(~np.isnan(x[3]))[0]
            if len(k) < 260: continue
            o, hi, lo, c, _, v = [x[j, k].astype(float) for j in range(6)]; ds = [PD[i] for i in k]; v = x[4, k].astype(float)
        else:
            y = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "FINNIFTY": "NIFTY_FIN_SERVICE.NS", "NIFTYNXT50": "^NSMIDCP"}.get(s)
            if not y: continue
            try: a = D.daily(y, "5y")
            except Exception: continue
            ds = [d.isoformat() for d in a[0]]; o, hi, lo, c = a[1:5]; v = np.ones(len(c))
        f = Q.features(o, np.fmax(hi, np.fmax(o, c)), np.fmin(lo, np.fmin(o, c)), c, v); f["ix"] = {d: i for i, d in enumerate(ds)}; r = np.r_[0, np.diff(np.log(c))]; f["rv"] = np.array([np.std(r[max(0, i - 19):i + 1]) * 252 ** .5 for i in range(len(c))]); f["hh"] = np.array([np.max(hi[max(0, i - 20):i]) if i else hi[0] for i in range(len(c))]); f["ll"] = np.array([np.min(lo[max(0, i - 20):i]) if i else lo[0] for i in range(len(c))]); out[s] = f
    return out
cache = h + "/raw/f.npy"
F = feats(); print(len(F), "names", list(F["NIFTY"])[:40] if "NIFTY" in F else "")
br = {}
for d in DAY:
    a = [f["c"][f["ix"][d]] > f["e50"][f["ix"][d]] for f in F.values() if d in f["ix"]]; br[d] = np.mean(a) if a else .5
def state(f, i):
    c, a = f["c"][i], f["atr"][i]; u = f["e20"][i] > f["e50"][i] and c > f["e200"][i]; w = f["e20"][i] < f["e50"][i] and c < f["e200"][i]; S = []
    if c > f["hh"][i]: S.append("ऊपर टूटा" if u else "ऊपर टूटा, ट्रेंड बिना")
    if c < f["ll"][i]: S.append("नीचे टूटा" if w else "नीचे टूटा, ट्रेंड बिना")
    if u and f["l"][i - 1] <= f["e20"][i - 1] and c > f["h"][i - 1]: S.append("ऊपर के ट्रेंड में वापसी")
    if w and f["h"][i - 1] >= f["e20"][i - 1] and c < f["l"][i - 1]: S.append("नीचे के ट्रेंड में वापसी")
    if abs(f["e20"][i] - f["e50"][i]) < .5 * a and f["hh"][i] - f["ll"][i] < 5 * a: S.append("दायरा")
    return S
SL = .015; NEAR = len(sys.argv) > 1
def build(C, S, kind, di, lot):
    """(legs, net paid, largest loss, largest gain) with gain >= 2 x loss, or None."""
    V = lambda K, cp: C.get((K, cp)); fee = 47.2; best = None
    if kind == "spread":
        Ks = sorted(K for K, cp in C if cp == di and abs(K / S - 1) < .08 and C[K, cp][1] >= 20)
        for K in Ks:
            for K2 in Ks:
                w = (K2 - K) * di
                if not .003 * S <= w <= .06 * S: continue
                a, b = V(K, di)[0], V(K2, di)[0]; net = a * (1 + SL) - b * (1 - SL); ml = net * lot + 2 * fee; mg = (w - net) * lot - 2 * fee
                if net > 0 and mg >= 2 * ml:
                    q = (round(abs(K - S) / S, 3), (mg / ml if NEAR else -mg / ml), [(1, di, K), (-1, di, K2)], net, ml, mg)
                    if best is None or q[:2] < best[:2]: best = q
    else:
        Ks = sorted(K for K, cp in C if cp == 1 and C[K, cp][1] >= 20)
        if not Ks: return None
        m = min(Ks, key=lambda K: abs(K - S))
        for w in Ks:
            w -= m
            if not .015 * S <= w <= .08 * S or (m - w) not in Ks: continue
            net = V(m - w, 1)[0] * (1 + SL) + V(m + w, 1)[0] * (1 + SL) - 2 * V(m, 1)[0] * (1 - SL); ml = net * lot + 4 * fee; mg = (w - net) * lot - 4 * fee
            if net > 0 and mg >= 2 * ml:
                q = (-w, mg / ml, [(1, 1, m - w), (-2, 1, m), (1, 1, m + w)], net, ml, mg)
                if best is None or q[:2] < best[:2]: best = q
    return best and best[2:]
def val(C, L):
    v = 0
    for q, cp, K in L:
        x = C.get((K, cp))
        if not x: return None
        v += q * x[0] * (1 - SL if q > 0 else 1 + SL)
    return v
R = []
for t in range(1, T - 1):
    d, d1 = DAY[t], DAY[t + 1]; F1, O1 = Z[t + 1]
    for s, f in F.items():
        i = f["ix"].get(d)
        if i is None or i < 210 or s not in O1 or s not in F1: continue
        for st in state(f, i):
            if st in state(f, i - 1): continue
            es = [e for e in O1[s] if (dt.date.fromisoformat(e) - dt.date.fromisoformat(d1)).days >= 8]
            if not es: continue
            e = es[0]; C = O1[s][e]; S = F1[s][0][4] or F1[s][0][1]; lot = F1[s][0][3]; pl = [("spread", 1)] if st.startswith("ऊपर") else [("spread", -1)] if st.startswith("नीचे") else [("fly", 0), ("spread", 1), ("spread", -1)]
            if "ट्रेंड बिना" in st: pl = [("spread", 1), ("spread", -1)]
            for kind, di in pl:
                b = build(C, S, kind, di, lot)
                if not b: R.append(dict(st=st, k=kind, di=di, s=s, d=d1, none=1)); continue
                L, net, ml, mg = b; top = 0; res = None; fee = 47.2 * sum(abs(x[0]) for x in L); last = -.5
                for j in range(t + 2, T):
                    x = Z[j][1].get(s, {}).get(e); left = (dt.date.fromisoformat(e) - dt.date.fromisoformat(DAY[j])).days
                    if left < 0: res = -ml; why = "expiry"; break
                    v = val(x, L) if x else None
                    if v is None: continue
                    g = (v - net) * lot - fee * 2; top = max(top, g); last = g
                    if left <= 1 or g < -.5 * ml or top > .6 * ml and g < .6 * top or g >= .85 * mg: res = max(g, -ml - fee); break
                if res is None: continue
                R.append(dict(st=st, k=kind, di=di, s=s, d=d1, r=res / ml, rr=mg / ml, ml=ml, br=br[d], h=j - t - 1, ix=s not in N))
pickle.dump(R, open(h + ("/raw/near.pkl" if NEAR else "/raw/far.pkl"), "wb"))
def show(R, nm):
    r = np.array([x["r"] for x in R]); 
    if len(r) < 25: return None
    a, b = r[r > 0].sum(), -r[r < 0].sum(); m = {}; 
    for x in R: m.setdefault(x["d"][:7], []).append(x["r"])
    mm = np.array([np.mean(v) for v in m.values()]); y = [round(float(np.mean([x["r"] for x in R if lo <= x["d"] < hi])), 3) if any(lo <= x["d"] < hi for x in R) else None for lo, hi in (("2024", "2025-06"), ("2025-06", "2026-03"), ("2026-03", "2027"))]
    o = dict(n=len(r), win=round(100 * float((r > 0).mean())), avg=round(float(r.mean()), 3), pf=round(float(a / b), 2) if b else None, t=round(float(mm.mean() / mm.std() * len(mm) ** .5), 2), parts=y); print(f"{nm:60}", o); return o
G = collections.defaultdict(list)
for x in R:
    if "r" in x: G[x["st"], x["k"], x["di"]].append(x)
out = {}
for k, v in sorted(G.items()):
    show(v, "|".join(map(str, k)));
    for nm, c in (("  बाज़ार मज़बूत", lambda b: b > .5), ("  बाज़ार कमज़ोर", lambda b: b <= .5)): out["|".join(map(str, k)) + nm] = show([x for x in v if c(x["br"])], "|".join(map(str, k)) + nm)
print("कोई जोड़ी नहीं मिली", sum("none" in x for x in R), "में से", len(R)); json.dump(out, open(h + ("/res_near.json" if NEAR else "/res.json"), "w"), ensure_ascii=False)
