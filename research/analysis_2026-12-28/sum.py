import glob, pickle, json, os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np, analysis as A
X = {os.path.basename(f)[:-4]: pickle.load(open(f, "rb")) for f in glob.glob("/home/claude/dev/bt/*.pkl")}; R = [dict(z, s=s) for s, L in X.items() for z in L]
D = np.array([z["d"] for z in R]); W = np.array([z["W"] for z in R]); T = np.array([z["T"] for z in R]); f5 = np.array([z["f5"] for z in R]); f10 = np.array([z["f10"] for z in R]); s = np.array([z["side"] for z in R]); y = np.array([z["yes"] for z in R]); n = np.array([z["no"] for z in R]); C = np.array([z["C"] for z in R]); tr = np.array([np.nan if z["tr"] is None else z["tr"] for z in R]); mid = np.median(D)
wk = D // 14          # names of one fortnight move together: the error is counted over fortnights, not over readings
def worth(v, f, m=None):
    m = np.ones(len(v), bool) if m is None else m; g = f - f[m].mean(); k = m & (v != 0)
    if k.sum() < 200: return [int(k.sum()), None, None, None, None]
    e = v[k] * g[k]; u, i = np.unique(wk[k], return_inverse=True); S = np.bincount(i, e); se = np.sqrt((S ** 2).sum()) / k.sum(); h = [e[(D[k] < mid)].mean(), e[(D[k] >= mid)].mean()]; return [int(k.sum()), round(float(e.mean()), 3), round(float(e.mean() / se), 1), round(float(h[0]), 3), round(float(h[1]), 3)]
o = dict(names=len(X), n=len(R), a=int(D.min()), b=int(D.max()), dep={}, chief={})
for i in range(30): r = worth(W[:, i], f10); o["dep"][i + 1] = r; print(i + 1, A.DEPS[i]["n"][:40], r, worth(W[:, i], f5)[1:3])
c = np.where((y >= 5) & (n <= 2), s, 0); o["chief"]["any"] = worth(s, f10); o["chief"]["near"] = worth(c, f10); print("chief any", o["chief"]["any"], worth(s, f5)); print("near", o["chief"]["near"], worth(c, f5)); go = np.where(C[:, :5].all(1) & (s != 0), s, 0); print("go", worth(go, f10))
for q, d in ((1, "up"), (-1, "down")): print(d, worth(np.where(c == q, c, 0), f10), worth(np.where(s == q, s, 0), f10))
for k in range(5, 9): print("yes>=", k, worth(np.where((y >= k), s, 0), f10))
def tr_(m): v = tr[m & np.isfinite(tr)]; w = wk[m & np.isfinite(tr)]; u, i = np.unique(w, return_inverse=True); S = np.bincount(i, v - v.mean()); d = D[m & np.isfinite(tr)]; return dict(n=len(v), avg=round(float(v.mean()), 3), se=round(float(np.sqrt((S ** 2).sum()) / len(v)), 3), win=round(100 * float((v > 0).mean())), h=[round(float(v[d < mid].mean()), 3), round(float(v[d >= mid].mean()), 3)]) if len(v) > 30 else dict(n=len(v))
o["trade"] = dict(all=tr_(s != 0), near=tr_(c != 0), go=tr_(go != 0), fresh=tr_((s != 0) & C[:, 4])); print(o["trade"]); print("up/down near", tr_(c > 0), tr_(c < 0))
names = [(i + 1, j + 1, t) for i, d in enumerate(A.DEPS) for j, t in enumerate(d["t"])]; Q = []
for k, (a, b, t) in enumerate(names):
    r = worth(T[:, k], f10)
    if r[1] is not None: Q.append((r[2], a, b, t, r))
Q.sort(reverse=True); print(len(Q), "tools spoke"); [print(*z) for z in Q[:14]]; print("..."); [print(*z) for z in Q[-14:]]; t = np.array([q[0] for q in Q]); print("|t|>2:", (abs(t) > 2).sum(), "expected by luck", round(.05 * len(t)), "|t|>3.5:", (abs(t) > 3.5).sum())
o["tools"] = dict(n=len(Q), up2=int((t > 2).sum()), dn2=int((t < -2).sum()), t={f"{a}.{b}": r[:3] for _, a, b, _, r in Q}); json.dump(o, open(os.path.join(A.HERE, "anal_ev.json"), "w"), ensure_ascii=False)
