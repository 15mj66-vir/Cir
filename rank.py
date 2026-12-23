"""The ML ranker: finds every signal in the stored history, scores it with the walk-forward tested model and sets the bar for a trade."""
import json, os
import numpy as np, quant as Q
M = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json"))); K = M["feat"][11:]; MU, SD, W = (np.array(M[k]) for k in ("mu", "sd", "w"))
def score(x, k): v = np.nan_to_num(np.array([*x, *(1.0 * (k == j) for j in K)], float), nan=.5); v[1] = min(v[1], 10); return float(((v - MU) / SD) @ W)
def cross(H):
    """Universe, breadth and relative strength for each stored day, as they stood on that day."""
    C = H.X[3].astype(float); m, n = C.shape; alive = ~np.isnan(C)
    for t in range(1, n): k = np.isnan(C[:, t]); C[k, t] = C[k, t - 1]
    to = np.nan_to_num(H.X[5]).astype(float); cs = np.cumsum(np.insert(to, 0, 0, axis=1), 1); T = np.zeros((m, n)); T[:, 60:] = (cs[:, 61:] - cs[:, 1:-60]) / 60
    U = (T > 1e8) & alive & (C > 20); cc = np.cumsum(np.insert(np.nan_to_num(C), 0, 0, axis=1), 1); s = np.full((m, n), np.nan); s[:, 50:] = (cc[:, 51:] - cc[:, 1:-50]) / 50
    B = np.array([np.mean(C[U[:, t], t] > s[U[:, t], t]) if U[:, t].sum() > 50 else np.nan for t in range(n)]); RS = np.full((m, n), np.nan)
    for t in range(130, n):
        u = np.where(U[:, t])[0]; r = C[u, t] / C[u, t - 126]; ok = ~np.isnan(r); q = np.full(len(u), np.nan); q[ok] = np.argsort(np.argsort(r[ok])) / max(1, ok.sum() - 1); RS[u, t] = q
    return C, T, U, B, RS
def scan(H, SL=.001):
    """All signals of the stored window. Each row: symbol, strategy, day index, score and the numbers the agents need."""
    C, T, U, B, RS = cross(H); n = len(H.days); out = []; feats = {}
    for j in np.where(U[:, 252:].any(1))[0]:
        s = H.names[j]; ix, o, h, l, c, v = H.bars(s)
        if len(ix) < 300: continue
        f = Q.features(o, h, l, c, v); f["ix"] = ix
        if U[j, -1]: feats[s] = f
        for k, x in Q.signals(f).items():
            for i in np.where(x)[0]:
                t = ix[i]
                if not U[j, t]: continue
                a = f["atr"][i]; e = c[i] * (1 + SL); st = Q.first_stop(f, i, e)
                z = [RS[j, t], f["vr"][i], a / c[i], (e - st) / e, f["rsi"][i], c[i] / f["e50"][i] - 1, c[i] / f["e200"][i] - 1, c[i] / f["hh250"][i], f["sq"][i], f["cpos"][i], np.log10(T[j, t])]
                out.append(dict(s=s, k=k, t=int(t), i=int(i), score=score(z, k), c=float(c[i]), a=float(a), st=float(st), rs=float(RS[j, t]), vr=float(f["vr"][i]), to=float(T[j, t])))
    past = [r["score"] for r in sorted(out, key=lambda r: r["t"]) if r["t"] < n - 1][-3000:]
    return dict(rows=out, bar=float(np.quantile(past, M["q"])) if len(past) > 300 else 9., q80=float(np.quantile(past, .8)) if len(past) > 300 else 9., breadth=B, feats=feats, day=H.days[-1], uni=int(U[:, -1].sum()), C=C, U=U, RS=RS)
