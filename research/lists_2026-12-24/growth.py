"""Picking 10 shares for the coming year: each month end since 2018, hold one year. Every share that traded, the dead ones too."""
import os, json, numpy as np, warnings; warnings.filterwarnings("ignore")
here = os.path.dirname(os.path.abspath(__file__)); z = np.load(os.path.join(here, "../tactics_2026-12-24/panel.npz")); X, D = z["x"], list(map(str, z["d"])); H, C, V = X[1], X[3], X[5]; S, T = C.shape; F = C.copy()
for t in range(1, T): b = np.isnan(F[:, t]); F[b, t] = F[b, t - 1]
hi = np.fmax.accumulate(np.nan_to_num(H, nan=-1), 1); age = np.cumsum(~np.isnan(C), 1); cs = np.cumsum(np.nan_to_num(V), 1); L = np.log(F); r = np.diff(L, axis=1, prepend=L[:, :1]); r2 = np.cumsum(np.nan_to_num(r) ** 2, 1)
rk = lambda x: (np.argsort(np.argsort(np.where(np.isnan(x), -9e9, x))) / max(1, len(x) - 1)); O = {}
for t in range(504, T - 252, 21):
    c = C[:, t]; ok = np.where(~np.isnan(c) & (age[:, t] >= 480) & ((cs[:, t] - cs[:, t - 60]) / 60 > 5e7) & (c > 20))[0]; g = lambda n: F[ok, t] / F[ok, t - n] - 1; sma = np.nanmean(C[ok, t - 199:t + 1], 1); sma0 = np.nanmean(C[ok, t - 219:t - 19], 1); up = (F[ok, t] > sma) & (sma > sma0) & (F[ok, t] >= .85 * hi[ok, t]); vol = np.sqrt((r2[ok, t] - r2[ok, t - 252]) / 252); g12 = F[ok, t - 21] / F[ok, t - 252] - 1; f = F[ok, t + 252] / F[ok, t] - 1; dn = np.nanmin(F[ok, t + 1:t + 253], 1) / F[ok, t] - 1
    P = dict(सब=np.arange(len(ok)), साल_भर_में_सबसे_तेज़=np.argsort(-g(252))[:10], दो_साल_में_सबसे_तेज़=np.argsort(-g(504))[:10], स्थिर_तेज़ी=np.argsort(-np.where(up, rk(g12) + rk(g(504)) + rk(g12 / vol), -9))[:10], स्थिर_तेज़ी_6=np.argsort(-np.where(up, rk(g(126)) + rk(g12) + rk(g12 / vol), -9))[:10])
    for k, p in P.items(): O.setdefault(k, []).append((D[t], f[p], dn[p]))
out = {}
for k, v in O.items():
    a = np.concatenate([x[1] for x in v]); m = np.array([x[1].mean() for x in v]); b = np.array([x[1].mean() for x in O["सब"]]); w = np.concatenate([x[2] for x in v]); y = [round(100 * float(np.mean(np.concatenate([x[1] for x in v if lo <= x[0] < h]))), 1) for lo, h in (("2018", "2021"), ("2021", "2023-07"), ("2023-07", "2027"))]
    out[k] = dict(n=len(a), avg=round(100 * float(a.mean()), 1), med=round(100 * float(np.median(a)), 1), win=round(100 * float((a > 0).mean())), dbl=round(100 * float((a >= 1).mean()), 1), bad=round(100 * float((a <= -.3).mean()), 1), beat=round(100 * float((m > b).mean())), dip=round(100 * float(np.median(w))), parts=y); print(k, out[k])
json.dump(out, open(os.path.join(here, "growth.json"), "w"), ensure_ascii=False)
