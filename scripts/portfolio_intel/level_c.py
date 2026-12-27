"""Level C: monthly short strangles on real NSE closing premiums, with and without hedges."""

import glob, json, sys, numpy as np, pandas as pd
from functools import lru_cache
from akhand_arth.options import black_scholes
from akhand_arth.portfolio_intel.greeks import Position, solve_vol, exposure, worst_case, revalue
from akhand_arth.portfolio_intel.hedge import HedgePolicy, futures_lots
from akhand_arth.portfolio_intel import risk_measures as rm

RATE = 0.06
try:
    X = pd.read_pickle("fo_all.pkl")
except FileNotFoundError:
    X = pd.concat([pd.read_pickle(f) for f in sorted(glob.glob("fo/*.pkl"))])
    X = X[X.sym.isin(["NIFTY", "BANKNIFTY"])]
    X.to_pickle("fo_all.pkl")
X["px"] = np.where(X.vol > 0, X.c, X.s)
FUT = {
    s: g.pivot_table(index="d", columns="exp", values="px")
    for s, g in X[X.t == "XX"].groupby("sym")
}
O = X[X.t != "XX"]
OPT = {(s, e): g for (s, e), g in O.groupby(["sym", "exp"])}
DAYS = sorted(X.d.unique())
LOT0 = {}
last = X[X.d == X.d.max()]
for s in FUT:
    LOT0[s] = float(last[(last.sym == s) & (last.t == "XX")].lot.iloc[0])
F0 = {s: float(FUT[s].iloc[-1].dropna().iloc[0]) for s in FUT}
print("today", X.d.max(), LOT0, F0)


def stt(d):
    d = pd.Timestamp(d)
    # (options sale on premium, futures sale)
    if d >= pd.Timestamp("2026-04-01"):
        return 0.0015, 0.0005
    if d >= pd.Timestamp("2024-10-01"):
        return 0.001, 0.0002
    if d >= pd.Timestamp("2023-04-01"):
        return 0.000625, 0.000125
    return 0.0005, 0.0001


SLIP_O, SLIP_F = 0.01, 0.0001  # each side: 1% of premium (min 0.5 point), 1 basis point on futures


def cost(d, kind, px, units, orders=1, slip=1.0):
    so, sf = stt(d)
    u = abs(units)
    val = px * u
    sell = units < 0
    if kind == "future":
        tx = 0.00002
        s = sf if sell else 0
        st = 0 if sell else 0.00002
        sl = val * SLIP_F
    else:
        tx = 0.0005 if pd.Timestamp(d) < pd.Timestamp("2024-10-01") else 0.00035
        s = so if sell else 0
        st = 0 if sell else 0.00003
        sl = max(0.01 * px, 0.5) * u if SLIP_O == 0.01 else max(SLIP_O * px, 0.5) * u
    return val * (s + st) + (val * tx + 20 * orders) * 1.18 + sl * slip


def monthly(sym):
    cols = [e for e in FUT[sym].columns]
    return sorted(cols)


def chain(sym, e):
    g = OPT[(sym, e)]
    return {d: x.set_index(["t", "k"])[["px", "vol"]] for d, x in g.groupby("d")}


def cycles(sym, delta=0.16, wing=0.05, narrow=None):
    exps = monthly(sym)
    out = []
    for a, b in zip(exps, exps[1:]):
        if b > DAYS[-1]:
            break
        ds = [
            d for d in DAYS if a < d < b
        ]  # enter the session after the last expiry, leave the session before this one
        if len(ds) < 12 or (sym, b) not in OPT:
            continue
        ch = chain(sym, b)
        d0 = ds[0]
        if d0 not in ch or d0 not in FUT[sym].index or not np.isfinite(FUT[sym].at[d0, b]):
            continue
        f = float(FUT[sym].at[d0, b])
        yr = (b - d0).days / 365
        c = ch[d0]
        legs = []
        for t, kind in (("CE", "call"), ("PE", "put")):
            if t not in c.index.get_level_values(0):
                break
            q = c.loc[t]
            q = q[(q.vol > 50) & (q.px > 0.5) & ((q.index > f) if t == "CE" else (q.index < f))]
            cand = []
            for k, r in q.iterrows():
                try:
                    v = solve_vol(kind, r.px, f, k, yr, RATE)
                    cand.append((abs(black_scholes(kind, f, k, yr, RATE, v, RATE).delta), k))
                except ValueError:
                    pass
            if len(cand) < 4:
                break
            s = min(cand, key=lambda z: abs(z[0] - delta))[1]
            far = [z for z in cand if (z[1] > s if t == "CE" else z[1] < s)]
            if not far:
                break
            w = (
                min(far, key=lambda z: abs(z[0] - wing))[1]
                if narrow is None
                else min(far, key=lambda z: abs(abs(z[1] - s) - narrow * f))[1]
            )
            legs += [(t, kind, s, -1), (t, kind, w, 1)]
        if len(legs) < 4:
            continue
        out.append((b, ds, ch, f, legs))
    return out


def simulate(sym, cyc, nlots, wings, hedge=None, lag=False, slip=1.0):
    """Daily P&L in rupees at today's contract size. hedge = (outer, inner) as % of one lot's 1% move."""
    rows = []
    cyc_rows = []
    for b, ds, ch, f0, legs in cyc:
        lot = LOT0[sym] * F0[sym] / f0
        L = [l for l in legs if wings or l[3] < 0]
        prev = {}
        fut = 0
        pf = None
        tot = 0
        tc = 0
        vols = {}
        pend = None
        nh = 0
        mxd = 0
        last_h = None
        bad = 0
        hold = []
        for i, d in enumerate(ds):
            if d not in FUT[sym].index or not np.isfinite(FUT[sym].at[d, b]) or d not in ch:
                bad += 1
                continue
            f = float(FUT[sym].at[d, b])
            yr = max((b - d).days, 1) / 365
            now = {}
            pnl = c = 0.0
            for l in L:
                try:
                    p = float(ch[d].at[(l[0], l[2]), "px"])
                except KeyError:
                    p = np.nan
                if not np.isfinite(p) or p <= 0:
                    p = black_scholes(l[1], f, l[2], yr, RATE, vols.get(l, 0.15), RATE).price
                    bad += 1
                now[l] = p
                try:
                    vols[l] = solve_vol(l[1], p, f, l[2], yr, RATE)
                except ValueError:
                    vols.setdefault(l, 0.15)
            if prev:
                pnl += sum(l[3] * nlots * lot * (now[l] - prev[l]) for l in L) + fut * (f - pf)
            else:
                c += sum(cost(d, l[1], now[l], l[3] * nlots * lot, slip=slip) for l in L)
            first = not prev
            if i == len(ds) - 1:
                c += sum(cost(d, l[1], now[l], -l[3] * nlots * lot, slip=slip) for l in L)
                if fut:
                    c += cost(d, "future", f, -fut)
            elif hedge:
                if pend is not None:
                    if pend:
                        c += cost(d, "future", f, pend * lot)
                        fut += pend * lot
                        nh += 1
                        last_h = i
                    pend = None
                book = [
                    Position(sym, l[1], l[3] * nlots * lot, f, now[l], l[2], yr, vols[l]) for l in L
                ]
                dl = sum(exposure(p, RATE).delta for p in book) + fut * f / 100
                unit = lot * f / 100
                mxd = max(mxd, abs(dl) / unit)
                pol = HedgePolicy(outer=hedge[0] * unit, inner=hedge[1] * unit, min_gap=1)
                if pol.due(dl, None if last_h is None else i - last_h):
                    n = futures_lots(dl, f, lot, pol.inner)
                    if n and lag:
                        pend = n
                    elif n:
                        c += cost(d, "future", f, n * lot)
                        fut += n * lot
                        nh += 1
                        last_h = i
            rows.append((d, pnl - c))
            tot += pnl - c
            tc += c
            prev = now
            pf = f
        credit = -sum(l[3] * float(ch[ds[0]].at[(l[0], l[2]), "px"]) for l in L) * nlots * lot
        cyc_rows.append(
            dict(
                sym=sym,
                exp=str(b.date()),
                pnl=tot,
                cost=tc,
                hedges=nh,
                bad=bad,
                credit=credit,
                move=float(pf / f0 - 1),
            )
        )
    return pd.DataFrame(rows, columns=["d", "pnl"]).groupby("d").pnl.sum(), pd.DataFrame(cyc_rows)


def stats(daily, cy, cap=2e6):
    r = (daily / cap).values
    eq = daily.cumsum()
    m = cy.groupby(cy.exp.str[:7]).pnl.sum()
    yrs = (daily.index[-1] - daily.index[0]).days / 365.25
    return dict(
        total=float(daily.sum()),
        per_year=float(daily.sum() / yrs),
        pct_year=float(daily.sum() / yrs / cap),
        win=float((m > 0).mean()),
        avg_win=float(m[m > 0].mean()),
        avg_loss=float(m[m <= 0].mean()),
        worst_month=float(m.min()),
        worst_day=float(daily.min()),
        worst_day_date=str(daily.idxmin().date()),
        max_dd=float((eq.cummax().clip(lower=0) - eq).max()),
        es=float(rm.expected_shortfall(r) * cap),
        var=float(rm.value_at_risk(r) * cap),
        sharpe=float(r.mean() / r.std() * 252**0.5),
        cost=float(cy.cost.sum()),
        hedges=int(cy.hedges.sum()),
        months=int(len(m)),
        bad=int(cy.bad.sum()),
    )


if __name__ == "__main__":
    C = {s: cycles(s) for s in ("NIFTY", "BANKNIFTY")}
    print({s: (len(v), str(v[0][0].date()), str(v[-1][0].date())) for s, v in C.items()})
    N = 3
    res = {}
    daily = {}
    cyc = {}
    V = {
        "बिना hedge": dict(wings=False),
        "Futures hedge": dict(wings=False, hedge=(0.5, 0.0)),
        "Options wings": dict(wings=True),
        "Wings + Futures": dict(wings=True, hedge=(0.5, 0.0)),
        "Futures hedge, अगले दिन": dict(wings=False, hedge=(0.5, 0.0), lag=True),
        "Futures tight": dict(wings=False, hedge=(0.51, 0.5)),
        "Futures wide": dict(wings=False, hedge=(1.0, 0.5)),
        "बिना hedge, 2x slippage": dict(wings=False, slip=2.0),
        "Futures hedge, 2x slippage": dict(wings=False, hedge=(0.5, 0.0), slip=2.0),
        "Options wings, 2x slippage": dict(wings=True, slip=2.0),
    }
    for nm, kw in V.items():
        q = [simulate(s, C[s], N, **kw) for s in C]
        d = pd.concat([a for a, _ in q]).groupby(level=0).sum().sort_index()
        cy = pd.concat([b for _, b in q])
        res[nm] = stats(d, cy)
        daily[nm] = d
        cyc[nm] = cy
        res[nm]["by_index"] = {s: float(cy[cy.sym == s].pnl.sum()) for s in C}
        h = d.index[len(d) // 2]
        res[nm]["halves"] = [float(d[:h].sum()), float(d[h:].sum())]
    # what fits his own 0.5% rule: one lot, narrow wings
    for w in (0.004, 0.006, 0.008):
        cc = cycles("NIFTY", narrow=w)
        d, cy = simulate("NIFTY", cc, 1, True)
        s = stats(d, cy)
        wid = [
            max(abs(l[1][2] - l[0][2]) for l in ((x[4][0], x[4][1]), (x[4][2], x[4][3]))) / x[3]
            for x in cc
        ]
        s["width"] = float(np.median(wid))
        s["breach"] = int((cy.pnl < -10000).sum())
        res[f"1 lot narrow {w}"] = s
        daily[f"narrow{w}"] = d
    T = pd.DataFrame(
        {k: {a: b for a, b in v.items() if not isinstance(b, (dict, list))} for k, v in res.items()}
    ).T
    pd.set_option("display.width", 250)
    print(
        T[
            [
                "total",
                "per_year",
                "win",
                "avg_win",
                "avg_loss",
                "worst_month",
                "worst_day",
                "worst_day_date",
                "max_dd",
                "es",
                "sharpe",
                "cost",
                "hedges",
                "months",
                "bad",
            ]
        ].to_string()
    )
    print({k: (v.get("halves"), v.get("by_index")) for k, v in res.items()})
    z = cyc["बिना hedge"].groupby("exp").pnl.sum().nsmallest(6)
    print(z)
    print(cyc["Options wings"].groupby("exp").pnl.sum().reindex(z.index))
    print(cyc["Futures hedge"].groupby("exp").pnl.sum().reindex(z.index))
    ix = daily["बिना hedge"].index
    k = list(range(0, len(ix), 8)) + [len(ix) - 1]
    json.dump(
        dict(
            res=res,
            span=[str(ix[0].date()), str(ix[-1].date())],
            lots=N,
            lot0=LOT0,
            f0=F0,
            curves={"dates": [str(ix[i].date()) for i in k]}
            | {
                n: [round(float(daily[n].reindex(ix).fillna(0).cumsum().iloc[i])) for i in k]
                for n in ("बिना hedge", "Futures hedge", "Options wings", "Wings + Futures")
            },
        ),
        open("c.json", "w"),
        default=float,
    )
