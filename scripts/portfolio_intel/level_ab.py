"""Level A (correlation), hedge-ratio and Level B (allocation) tests on real daily data."""

import json, warnings, numpy as np, pandas as pd
from akhand_arth.portfolio_intel import correlation as co, allocation as al, risk_measures as rm
from akhand_arth.portfolio_intel.data import build_panel, check_series

warnings.filterwarnings("ignore")
c = pd.read_csv("raw_close.csv", index_col=0, parse_dates=True)
c.loc["2019-12-19":"2019-12-20", "GOLDBEES"] *= 100  # unadjusted split rows
fx = pd.to_numeric(
    pd.read_csv("fred.csv", index_col=0, parse_dates=True).iloc[:, 0], errors="coerce"
).dropna()
END = pd.Timestamp("2026-12-18")
src = {
    "NIFTY": c.NIFTY,
    "BANKNIFTY": c.BANKNIFTY,
    "GOLD": c.GOLDBEES,
    "USDINR": fx,
    "SENSEX": c.SENSEX,
    "FINNIFTY": c.FINNIFTY,
    "SILVER_USD": c.SILVER_USD,
    "CRUDE_USD": c.CRUDE_USD.where(c.CRUDE_USD > 0),
    "SP500": c.SP500,
}
P = {k: {d.date(): float(v) for d, v in s.dropna().items() if d <= END} for k, s in src.items()}
out = {
    "quality": {
        k: vars(check_series(k, list(v), list(v.values())))
        | {"outliers": len(check_series(k, list(v), list(v.values())).outliers)}
        for k, v in P.items()
    }
}
cal = sorted(P["NIFTY"])
LATE = frozenset({"SP500", "CRUDE_USD", "SILVER_USD"})
four = ["NIFTY", "BANKNIFTY", "GOLD", "USDINR"]
full = build_panel(cal, P, LATE)
p4 = build_panel(cal, {k: P[k] for k in four})
R = p4.returns
D = pd.DatetimeIndex(p4.dates)
print("4-asset", D[0].date(), D[-1].date(), len(D))
wk = lambda pan: (
    np.prod(1 + pan.returns[: len(pan.returns) // 5 * 5].reshape(-1, 5, len(pan.names)), axis=1) - 1
)
out["span"] = [str(D[0].date()), str(D[-1].date()), len(D)]
# --- A
F = pd.DataFrame(co.pearson(wk(full)), full.names, full.names).round(3)
out["weekly_corr_all"] = F.to_dict()
print(F)
pairs = [
    ("NIFTY", "BANKNIFTY"),
    ("NIFTY", "GOLD"),
    ("NIFTY", "USDINR"),
    ("BANKNIFTY", "GOLD"),
    ("GOLD", "USDINR"),
]
A = {}
ix = four.index
dcc = None
for a, b in pairs:
    x, y = R[:, ix(a)], R[:, ix(b)]
    d = {
        "pearson": np.corrcoef(x, y)[0, 1],
        "spearman": co.spearman(np.c_[x, y])[0, 1],
        "tail5": co.lower_tail_dependence(x, y),
    }
    for w in co.WINDOWS:
        d[f"now{w}"] = co.rolling_pair(x, y, w)[-1]
    r60 = pd.Series(co.rolling_pair(x, y, 60), D)
    d["min60"], d["max60"] = r60.min(), r60.max()
    d["min60_date"], d["max60_date"] = str(r60.idxmin().date()), str(r60.idxmax().date())
    # alerts: one per event (20-day cool-off), and what happened next
    ev = []
    t = 140
    while t < len(R):
        q = co.breakdown_alert(x[:t], y[:t])
        if q.triggered:
            nxt = np.corrcoef(x[t : t + 20], y[t : t + 20])[0, 1] if t + 20 <= len(R) else np.nan
            ev.append(
                (
                    str(D[t - 1].date()),
                    round(q.baseline, 2),
                    round(q.recent, 2),
                    None if np.isnan(nxt) else round(float(nxt), 2),
                )
            )
            t += 20
        else:
            t += 1
    done = [e for e in ev if e[3] is not None]
    d["alerts"] = ev
    d["n_alerts"] = len(ev)
    d["reverted"] = sum(abs(e[3] - e[1]) < abs(e[3] - e[2]) for e in done)
    d["done"] = len(done)
    A[f"{a}–{b}"] = d
    print(
        a,
        b,
        {
            k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else v)
            for k, v in d.items()
            if k != "alerts"
        },
    )
# which estimator predicts the next 20 sessions best? DCC refitted yearly on past data only
T0 = 1000
est = {str(w): [] for w in co.WINDOWS} | {"ewma94": [], "ewma97": [], "dcc": [], "shrunk60_250": []}
act = []
L = np.log1p(R)
refit = None
for t in range(T0, len(R) - 20, 20):
    if refit is None or t - refit >= 250:
        fit = co.fit_dcc(L[max(0, t - 1500) : t])
        par = (fit.a, fit.b)
        refit = t
        print("dcc", D[t].date(), round(fit.a, 3), round(fit.b, 3))
    iu = np.triu_indices(4, 1)
    act.append(co.pearson(R[t : t + 20])[iu])
    for w in co.WINDOWS:
        est[str(w)].append(co.pearson(R[t - w : t])[iu])
    for k, l in (("ewma94", 0.94), ("ewma97", 0.97)):
        est[k].append(co.to_correlation(co.ewma_covariance(R[max(0, t - 400) : t], l))[iu])
    est["shrunk60_250"].append((est["60"][-1] + est["250"][-1]) / 2)
    # filter with the last fitted parameters
    h = L[max(0, t - 1500) : t] - L[max(0, t - 1500) : t].mean(0)
    if refit == t:
        gp = [co.fit_garch(k) for k in h.T]
    z = np.column_stack([k / np.sqrt(co.garch_variance(k, *g)) for k, g in zip(h.T, gp)])
    q = qb = z.T @ z / len(z)
    for zz in z[-600:]:
        q = (1 - par[0] - par[1]) * qb + par[0] * np.outer(zz, zz) + par[1] * q
    est["dcc"].append(co.to_correlation(q)[iu])
out["forecast_mae"] = {k: float(np.abs(np.array(v) - np.array(act)).mean()) for k, v in est.items()}
out["forecast_n"] = len(act)
print(sorted(out["forecast_mae"].items(), key=lambda k: k[1]))
# hedging engine: hold BANKNIFTY, short NIFTY at the estimated ratio
H = {}
n, b = R[:, 0], R[:, 1]
for nm in ("none", "one_to_one", "ols60", "ols250", "ewma97"):
    res = []
    for t in range(T0, len(R)):
        if (t - T0) % 20 == 0:
            if nm == "none":
                k = 0
            elif nm == "one_to_one":
                k = 1
            elif nm[:3] == "ols":
                w = int(nm[3:])
                k = co.beta(b[t - w - 1 : t - 1], n[t - w - 1 : t - 1])
            else:
                S = co.ewma_covariance(R[t - 401 : t - 1, :2], 0.97)
                k = S[0, 1] / S[0, 0]
        res.append(b[t] - k * n[t])
    res = np.array(res)
    H[nm] = {
        "vol": res.std(ddof=1) * 252**0.5,
        "es": rm.expected_shortfall(res),
        "worst": res.min(),
    }
for v in H.values():
    v["effectiveness"] = 1 - (v["vol"] / H["none"]["vol"]) ** 2
out["hedge_ratio"] = H
print(pd.DataFrame(H).T.round(4))
# --- B: walk-forward, monthly, weights known at t-1 close, traded at t close, earn from t+1
COST = 0.001
LIM = al.Constraints(max_weight=0.6, min_weight=0.05, max_correlated=0.6)


def run(mode, look=250, start=T0, lim=LIM, budget=None, cost=COST):
    w = np.zeros(4)
    res = []
    turn = 0
    tc = 0
    W = []
    months = D.month
    for t in range(start, len(R)):
        g = w * (1 + R[t])
        cash = 1 - w.sum()
        pr = (w * R[t]).sum()
        w = g / (1 + pr)
        if t == start or months[t] != months[t - 1]:
            h = R[t - look : t]
            if mode == "nifty":
                tgt = np.array([1.0, 0, 0, 0])
            else:
                cov, _ = al.ledoit_wolf(h)
                tgt = al.allocate(mode, four, cov, lim)
                if budget:
                    tgt = al.scale_to_risk_budget(tgt, h, budget)
            ch = np.abs(tgt - w).sum()
            turn += ch
            tc += ch * cost
            pr -= ch * cost
            w = tgt
            W.append((str(D[t].date()), *[float(q) for q in tgt]))
        res.append(pr)
    return np.array(res), turn, tc, W


B = {}
curves = {}
weights = {}
rets = {}
for nm, (m, bud) in {
    "NIFTY only": ("nifty", None),
    "Equal Weight": ("equal", None),
    "Minimum Variance": ("min_variance", None),
    "Risk Parity": ("risk_parity", None),
    "Max Diversification": ("max_diversification", None),
    "Risk Parity + 0.5% ES budget": ("risk_parity", 0.005),
}.items():
    r, tu, tc, W = run(m, budget=bud)
    rets[nm] = r
    s = rm.summary(r)
    s |= {"turnover_per_year": tu / (len(r) / 252), "cost_total": tc}
    mid = len(r) // 2
    s["first_half"] = rm.summary(r[:mid])
    s["second_half"] = rm.summary(r[mid:])
    B[nm] = s
    weights[nm] = W
    curves[nm] = np.cumprod(1 + r)
out["B"] = B
out["B_split"] = str(D[T0 + len(r) // 2].date())
out["B_start"] = str(D[T0].date())
print(
    pd.DataFrame({k: {a: b for a, b in v.items() if not isinstance(b, dict)} for k, v in B.items()})
    .T.round(4)
    .to_string()
)
print(
    pd.DataFrame(
        {
            k: {
                h + "_" + m: v[h][m]
                for h in ("first_half", "second_half")
                for m in ("annual_return", "sharpe", "max_drawdown")
            }
            for k, v in B.items()
        }
    )
    .T.round(3)
    .to_string()
)
# significance: paired block bootstrap of Sharpe difference vs equal weight
rng = np.random.default_rng(5)
N = len(rets["Equal Weight"])
bl = 20
idx = (rng.integers(0, N - bl, (3000, N // bl))[:, :, None] + np.arange(bl)).reshape(3000, -1)
sh = lambda r: r[idx].mean(1) / r[idx].std(1) * 252**0.5
out["sharpe_diff_vs_equal"] = {
    k: [float(q) for q in np.quantile(sh(v) - sh(rets["Equal Weight"]), (0.05, 0.5, 0.95))]
    for k, v in rets.items()
    if k != "Equal Weight"
}
print(out["sharpe_diff_vs_equal"])
out["sensitivity"] = {
    f"{m}|look{l}|cost{x}": rm.summary(run(m, look=l, cost=x)[0])["sharpe"]
    for m in ("min_variance", "risk_parity", "equal")
    for l in (120, 250, 500)
    for x in (0.001, 0.003)
}
print(out["sensitivity"])
mc = rm.block_bootstrap(rets["Risk Parity"], 252)
out["mc_rp"] = [float(q) for q in np.quantile(mc, (0.05, 0.25, 0.5, 0.75, 0.95))]
print("MC", out["mc_rp"], (mc < 0).mean())
out["mc_loss_prob"] = float((mc < 0).mean())
covid = (D >= "2020-02-20") & (D <= "2020-03-23")
out["covid"] = {k: float(np.prod(1 + R[covid][:, i]) - 1) for i, k in enumerate(four)} | {
    "port_" + k: float(np.prod(1 + v[(D[T0:] >= "2020-02-20") & (D[T0:] <= "2020-03-23")]) - 1)
    for k, v in rets.items()
}
print(out["covid"])
DD = D[T0:]
k = np.r_[np.arange(0, len(DD), 10), len(DD) - 1]
out["curves"] = {"dates": [str(DD[i].date()) for i in k]} | {
    n: [round(float(v[i]), 4) for i in k] for n, v in curves.items()
}
out["roll60"] = {"dates": [str(D[i].date()) for i in range(60, len(D), 10)]} | {
    f"{a}–{b}": [round(float(q), 3) for q in co.rolling_pair(R[:, ix(a)], R[:, ix(b)], 60)[60::10]]
    for a, b in pairs
}
out["A"] = A
out["weights_last"] = {k: v[-1] for k, v in weights.items()}
print(out["weights_last"])
json.dump(out, open("ab.json", "w"), default=float)
