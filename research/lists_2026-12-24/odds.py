"""What happened next, on every NSE share that traded, the dead ones too: (a) at a new high or low, (b) under the 'in the race' rule. Written to odds.json for the screen."""
import json, os, numpy as np
import warnings; warnings.filterwarnings("ignore")
here = os.path.dirname(os.path.abspath(__file__)); z = np.load(os.path.join(here, "../tactics_2026-12-24/panel.npz"), allow_pickle=False); X, D = z["x"], list(map(str, z["d"])); H, L, C, V = X[1], X[2], X[3], X[5]; S, T = C.shape
print(D[0], D[-1], S, T)
F = C.copy()
for t in range(1, T): b = np.isnan(F[:, t]); F[b, t] = F[b, t - 1]          # a delisted share keeps its last price
hi = np.fmax.accumulate(np.nan_to_num(H, nan=-1), 1); lo = np.fmin.accumulate(np.nan_to_num(L, nan=1e12), 1); age = np.cumsum(~np.isnan(C), 1)
tv = np.nan_to_num(V); cs = np.cumsum(tv, 1); R = {k: [] for k in ("ath", "atl", "all", "race")}; Y = []
def e200(t): return np.nanmean(C[:, t - 199:t + 1], 1)
for t in range(504, T - 63, 21):
    c = C[:, t]; m60 = (cs[:, t] - cs[:, t - 60]) / 60; ok = ~np.isnan(c) & (age[:, t] >= 480) & (m60 > 2e7) & (c > 10); f3 = np.fmax.reduce(H[:, t + 1:t + 64], axis=1); g3 = np.fmin.reduce(L[:, t + 1:t + 64], axis=1); r3 = F[:, t + 63] / c - 1; r12 = F[:, min(t + 252, T - 1)] / c - 1 if t + 252 < T else np.full(S, np.nan)
    m12 = c / F[:, t - 252] - 1; rk = np.full(S, np.nan); i = np.where(ok & ~np.isnan(m12))[0]; rk[i] = m12[i].argsort().argsort() / max(1, len(i) - 1)
    A = dict(ath=ok & (c >= .97 * hi[:, t]), atl=ok & (c <= 1.03 * lo[:, t]), all=ok, race=ok & (rk >= .9) & (c >= .85 * hi[:, t]) & (c > e200(t)))
    for k, w in A.items():
        for j in np.where(w)[0]: R[k].append((D[t][:4], r3[j], r12[j], f3[j] > hi[j, t], g3[j] < lo[j, t]))
o = {}
for k, v in R.items():
    y = np.array([x[0] for x in v]).astype(int); a = np.array([x[1:] for x in v], float); r3, r12 = a[:, 0], a[:, 1]; w = ~np.isnan(r12); p = lambda q: round(100 * float(np.mean(q)), 1)
    o[k] = dict(n=len(v), up3=p(r3 > 0), med3=round(100 * float(np.nanmedian(r3)), 1), newhi=p(a[:, 2]), newlo=p(a[:, 3]), n12=int(w.sum()), up12=p(r12[w] > 0), dbl=p(r12[w] >= 1), half=p(r12[w] <= -.3), med12=round(100 * float(np.median(r12[w])), 1), halves=[[p(r12[w & (y < 2022)] >= 1), p(r12[w & (y < 2022)] <= -.3)], [p(r12[w & (y >= 2022)] >= 1), p(r12[w & (y >= 2022)] <= -.3)]])
    print(k, o[k])
o["span"] = [D[504], D[-1]]; json.dump(o, open(os.path.join(here, "../../odds.json"), "w"))
