"""Does the shared chat's portfolio engine hold on real prices? Sixteen markets in rupees on shared days only, monthly, each choice from the 250 days before it, 0.1% cost on what is moved. Usage: run.py bars-folder out.json"""
import json, os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import datetime as dt, multi as M, corrlab as K
F = types.SimpleNamespace(x=types.SimpleNamespace(once=lambda k, f: f()))
d, X, src, bad, out, days = M.panel(F, sys.argv[1]); print(len(d), "of", days, d[0], d[-1], "missing", bad, out); S = [s for s in M.REG if s in X and M.REG[s][3]]; Z = np.array([X[s] for s in S]).T; mo = [a[:7] for a in d]; e = np.eye(len(S)); n = len(S); ix = [i for i, s in enumerate(S) if s != "USDINR"]
yrs = lambda a, b: (dt.date.fromisoformat(d[b]) - dt.date.fromisoformat(d[a])).days / 365.25
def run(f):
    w = np.zeros(n); o = []
    for i in range(250, len(Z)):
        c = 0
        if i == 250 or mo[i] != mo[i - 1]: u = f(Z[i - 250:i]); c = .001 * np.abs(u - w).sum(); w = u
        g = np.expm1(Z[i]); o.append(w @ g - c); w = w * (1 + g); w /= w.sum()
    o = np.array(o); q = np.cumprod(1 + o); y = yrs(249, len(d) - 1); h = len(o) // 2; z = lambda a, i, j: round(100 * float(np.prod(1 + a) ** (1 / yrs(i, j)) - 1), 1); return dict(cagr=round(100 * float(q[-1] ** (1 / y) - 1), 1), vol=round(100 * float(o.std()) * (len(o) / y) ** .5, 1), dd=round(100 * float((1 - q / np.maximum.accumulate(np.r_[1, q])[1:]).max()), 1), years=round(y, 1), halves=[z(o[:h], 249, 249 + h), z(o[h:], 249 + h, len(d) - 1)]), f(Z[-250:])
def part(f):
    def g(Z): w = np.zeros(n); w[ix] = f(Z[:, ix]); return w
    return g
chat = lambda Z: K.minvar(M.shrink(np.cov(np.expm1(Z).T)), .5)
V = {"सिर्फ़ NIFTY": lambda Z: e[S.index("NIFTY")], f"सब {n} में बराबर": lambda Z: np.full(n, 1 / n), "ChatGPT का बँटवारा (50% सीमा)": chat, "इस ऐप का बँटवारा (20% सीमा)": lambda Z: M.split(Z)[0]}
O = dict(rows={}, w={}); O["from"] = d[250]; O["to"] = d[-1]
for k, f in V.items(): r, w = run(f); O["rows"][k] = r; O["w"][k] = {S[i]: round(100 * float(w[i])) for i in np.argsort(-w) if w[i] > .005}; print(k, r, O["w"][k])
O["nofx"] = {"बराबर": run(part(lambda Z: np.full(len(ix), 1 / len(ix))))[0], "Minimum Variance 20%": run(part(lambda Z: M.split(Z)[0]))[0]}; print(O["nofx"])
json.dump(O, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
