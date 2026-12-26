import datetime as dt, sys, os
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ten as TN, data as D, quant as Q, train as T
from test_iat import E, Clock
def bars(n=320, seed=1):
    r = np.random.default_rng(seed); c = 100 * np.exp(np.cumsum(r.normal(.002, .012, n))); o = np.r_[c[0], c[:-1]]; return o, np.maximum(o, c) * 1.004, np.minimum(o, c) * .996, c, np.full(n, 1e6), np.full(n, 1e8)
def load(E, X, days=None):
    n = len(X[0]); H = E.H; H.names = ["AAA"]; H.days = days or [dt.date(2026, 12, 24) - dt.timedelta(n - 1 - i) for i in range(n)]; H.X = np.array(X)[:, None, :].astype(np.float32); up = np.linspace(80, 100, 300); E.nf = Q.features(up, up + 1, up - 1, up, np.ones(300)); E.busy = None
def put(E, p, prev=None): t = E.clock.t.timestamp(); E.Q.c["AAA.NS"] = dict(p=p, at=t, prev=prev or p, got=t, hi=p, lo=p, vol=1e7)
def breakout():
    o, h, l, c, v, t = bars(); c[-1] = h[-251:-1].max() * 1.03; o[-1] = c[-2]; h[-1] = c[-1] * 1.001; l[-1] = o[-1] * .999; v[-1] = 4e6; return o, h, l, c, v, t
def test_a_new_high_with_volume_is_found_and_the_past_alone_decides():
    X = breakout(); r = TN.look(*X); assert r and {"B250", "B55"} <= set(r["k"]); Y = [np.r_[x, x[-1] * 9] for x in X]; assert TN.look(*[y[:-1] for y in Y]) == r
    q = [x.copy() for x in X]; q[4][-1] = 1e6; r = TN.look(*q); assert not r or "B250" not in r["k"]          # without volume it is no breakout
def test_four_states():
    f = lambda c, a, b: dict(c=[c], e50=[a], e200=[b]); assert [TN.stage(f(*x)) for x in ((3, 2, 1), (1.5, 2, 1), (1, 2, 3), (2.5, 2, 3))] == [0, 1, 2, 3]
def test_buys_with_2000_rupees_at_risk_and_leaves_at_the_stop(E):
    load(E, breakout()); E.ten.evening(); pl = E.s.get("ten_plan"); r = pl["rows"][0]; assert pl["g"] == 0 and pl["for_"] == D.now().date().isoformat(); put(E, r["c"], r["c"]); E.ten.tick(D.now()); p = E.ten.P()[0]
    assert p["q"] * (p["e"] - p["stop"]) <= 2000 and abs(p["e"] - p["stop"] - 3 * r["a"]) < 1e-6; E.ten.tick(D.now()); assert len(E.ten.P()) == 1
    put(E, p["stop"] - .01, r["c"]); E.ten.tick(D.now()); c = E.ten.P("CLOSED")[0]; assert -2150 < c["pnl"] < -1500 and not E.s.pos("MAIN", "OPEN"); E.ten.view()
def test_no_purchase_when_the_market_breaks_down_or_he_says_stop(E):
    load(E, breakout()); E.ten.evening(); pl = E.s.get("ten_plan"); put(E, pl["rows"][0]["c"])
    E.s.set("ten_plan", {**pl, "g": 1}); E.ten.tick(D.now()); assert not E.ten.P()
    E.s.set("ten_plan", pl); E.s.set("ten_off", True); E.ten.tick(D.now()); assert not E.ten.P()
def test_the_stop_only_rises_and_the_missed_days_are_made_up(E):
    X = [x.copy() for x in breakout()]; load(E, X); E.ten.evening(); r = E.s.get("ten_plan")["rows"][0]; put(E, r["c"]); E.ten.tick(D.now()); s0 = E.ten.P()[0]["stop"]; days = E.H.days
    up = [r["c"] * (1 + .03 * k) for k in range(1, 13)]; more = [[u, u * 1.01, u * .99, u, 1e6, 1e8] for u in up] + [[up[-1] * .5, up[-1] * .5, up[-1] * .49, up[-1] * .5, 1e6, 1e8]]
    load(E, [np.r_[x, [m[i] for m in more[:12]]] for i, x in enumerate(X)], days + [dt.date(2026, 12, 28) + dt.timedelta(k) for k in range(12)]); E.ten.evening(); p = E.ten.P()[0]; assert p["stop"] > s0 and abs(p["stop"] - (p["best"] - 5 * p["atr"])) < .01 and p["n"] == 12
    load(E, [np.r_[x, [m[i] for m in more]] for i, x in enumerate(X)], days + [dt.date(2026, 12, 28) + dt.timedelta(k) for k in range(13)]); E.ten.evening(); c = E.ten.P("CLOSED")[0]; assert c["px"] < up[-1] * .51          # opened far below the stop: sold at the open, not at the stop
def test_the_failed_option_rule_is_gone(): assert (T.BD, "itm") not in T.PROOF and len(T.PLAN) == 2
