"""Do the ideas of the shared chat hold on real prices? Yahoo daily closes, Dec 2016 to 24 Dec 2026. Every choice uses earlier days only. Usage: run.py prices.csv out.json"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import corrlab as K
d = pd.read_csv(sys.argv[1], index_col=0, parse_dates=True); d = d[d.NIFTY.notna() & d.BANKNIFTY.notna()].ffill(limit=5)
for c in d: v = d[c].dropna(); d.loc[v.index, c] = K.clean(v.values)
r = np.log(d).diff(); O = dict(a=str(d.index[0].date()), b=str(d.index[-1].date()), days=len(d))
W = np.log(d.resample("W-FRI").last()).diff(); A = ["NIFTY", "BANKNIFTY", "NIFTYIT", "SP500", "GOLD_ETF", "LTGILT", "CRUDE", "USDINR"]; O["week"] = W[A].corr().round(2).values.tolist(); bad = W.NIFTY <= W.NIFTY.quantile(.1); O["bad"] = dict(n=int(bad.sum()), avg={a: round(100 * W[a][bad].mean(), 2) for a in A}, up={a: round(100 * (W[a][bad].dropna() > 0).mean()) for a in A})
# 1. which estimate comes closest to the correlation of the next 20 days
F = {}
for a, b in (("NIFTY", "BANKNIFTY"), ("NIFTY", "NIFTYIT"), ("NIFTY", "GOLD_ETF"), ("NIFTY", "SP500"), ("NIFTY", "USDINR")):
    q = r[[a, b]].dropna(); x, y = q[a].values, q[b].values; n = len(x); t = np.arange(270, n - 20, 20); nx = np.array([K.cor(x[i:i + 20], y[i:i + 20]) for i in t]); e = {}
    for w in (20, 60, 120, 250): e[f"{w}"] = np.array([K.cor(x[i - w:i], y[i - w:i]) for i in t])
    half = K.dcc(x[:270], y[:270])[1]; R, ab = K.dcc(x, y, (half,), 270); e["DCC"] = R[t]; F[f"{a}-{b}"] = dict(n=len(t), **{k: round(float(np.sqrt(np.mean((v - nx) ** 2))), 3) for k, v in e.items()})
O["forecast"] = F
# 2. does the breakdown alarm say anything about the 20 days after it
x, y = r.NIFTY.values[1:], r.BANKNIFTY.values[1:]; z = K.broke(x, y); n = len(x); t = np.arange(140, n - 20); past = np.array([x[i - 19:i + 1].std() for i in t]); fut = np.array([x[i + 1:i + 21].std() for i in t]); ret = np.array([x[i + 1:i + 21].sum() for i in t]); al = z[t] < -2; ep = [i for i in np.where(al)[0] if not al[max(0, i - 20):i].any()]
O["alarm"] = dict(days=round(100 * al.mean(), 1), episodes=len(ep), vol=round(float(np.mean(fut[ep] / past[ep])), 2), base=round(float(np.mean(fut / past)), 2), ret=round(100 * float(ret[ep].mean()), 2), rbase=round(100 * float(ret.mean()), 2), down=round(100 * float((ret[ep] < -.03).mean())), dbase=round(100 * float((ret < -.03).mean())))
# 3. hedging BANKNIFTY with NIFTY
H = {}
for w in (20, 60, 120, 250): b0, e, b = K.hedge(y, x, w); k = 250 - w; h = b[k:]; H[str(w)] = round(100 * float(1 - (y[250:] - h * x[250:]).var() / y[250:].var()), 1)
H["1:1"] = round(100 * float(1 - (y[250:] - x[250:]).var() / y[250:].var()), 1); O["hedge"] = H; O["beta60"] = [round(float(v), 2) for v in np.quantile(K.hedge(y, x, 60)[2], (0, .5, 1))]
# 4. minimum variance, chosen on the first session of each month from the 250 days before, 0.1% cost on what is moved
A = ["NIFTY", "BANKNIFTY", "NIFTYIT", "GOLD_ETF", "LTGILT"]; q = r[A].dropna(); X = q.values; m = q.index.to_period("M")
def run(f):
    w = np.zeros(len(A)); o = []
    for i in range(250, len(X)):
        c = 0
        if i == 250 or m[i] != m[i - 1]: u = f(X[i - 250:i]); c = .001 * np.abs(u - w).sum(); w = u
        g = np.expm1(X[i]); o.append(w @ g - c); w = w * (1 + g); w /= w.sum()
    o = np.array(o); e = np.cumprod(1 + o); yr = len(o) / 248; return dict(cagr=round(100 * (e[-1] ** (1 / yr) - 1), 1), vol=round(100 * o.std() * 248 ** .5, 1), dd=round(100 * float((1 - e / np.maximum.accumulate(np.r_[1, e])[1:]).max()), 1), years=round(yr, 1))
one = lambda k: (lambda Z: np.eye(len(A))[k]); O["split"] = {"NIFTY": run(one(0)), "सब में बराबर": run(lambda Z: np.full(len(A), 1 / len(A))), "NIFTY आधा, सोना आधा": run(lambda Z: np.array([.5, 0, 0, .5, 0])), "Minimum Variance": run(lambda Z: K.minvar(K.ledoit(Z)[0])), "Minimum Variance, 40% सीमा": run(lambda Z: K.minvar(K.ledoit(Z)[0], .4)), "बिना Ledoit-Wolf, 40% सीमा": run(lambda Z: K.minvar(np.cov(Z.T), .4))}; O["from"] = str(q.index[250].date())
json.dump(O, open(sys.argv[2], "w"), ensure_ascii=False, indent=1); print(json.dumps(O, ensure_ascii=False, indent=1))
