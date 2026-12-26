import datetime as dt, json, os, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import ride as P, gamma as G, school as SC
from test_school import bars
def walk(days=90, seed=1, drift=0.):
    """One-minute prices of ninety days; a run of 200 points in one minute on the last day but one, and a month that rises."""
    r = np.random.default_rng(seed).normal(drift, .0003, days * 375); k = (days - 2) * 375 + 100; r[k] = .008; r[-40 * 375:] += .00004; c = 25000 * np.cumprod(1 + r); o = np.r_[25000, c[:-1]]; T = []; d = dt.date(2024, 9, 2)
    while len(T) < len(c):
        if d.weekday() < 5: b = dt.datetime(d.year, d.month, d.day, 9, 15, tzinfo=P.IST).timestamp(); T += [b + 60 * m for m in range(375)]
        d += dt.timedelta(1)
    return T, o, np.maximum(o, c), np.minimum(o, c), c
def test_momentum_of_every_length_knows_only_the_past():
    X = walk(); x = P.line(*X); cut = 80 * 375 + 50; Y = [np.array(v, float) for v in X]
    for v in Y[1:]: v[cut:] = 1.
    y = P.line(*Y)
    for m in P.SPAN: a, b = P.change(x, m), P.change(y, m); assert all(np.allclose(p[:cut], q[:cut], equal_nan=True) for p, q in zip(a, b))
def test_a_jump_is_found_and_a_month_is_held_for_long():
    x = P.line(*walk()); j = P.jumps(x); assert j["n"] >= 1 and j["rows"][0][1] > 180 and "10:55" in j["rows"][0][0]; assert P.moves(x, 1, 5.) and P.moves(x, 7875, 1.)
    t = P.play(x, 1, 5., "gb35"); assert len(t) and (t[:, 1] > t[:, 0]).all() and (t[1:, 0] >= t[:-1, 1]).all(); u = P.play(x, 1875, 1., "gb50", 1); assert (u[:, 1] - u[:, 0]).max() > 1875          # held over nights and weeks
    e = t[0]; assert abs(e[5] - 100 * ((e[4] / e[3] - 1) * e[2] - P.COST)) < 1e-9
def test_ride_report(): r = SC.plain(P.report("NIFTY", P.line(*walk(120)), cut=dt.date(2025, 1, 15))); json.dumps(r); assert set(r["spans"]) == {str(m) for m in P.SPAN} and r["tried"] == 360 and sum(q[1] for q in r["runs"]["0.3"]["tally"]) == r["runs"]["0.3"]["n"]
def day(blast=True):
    """An index that stands still and then runs up in the last hour; its options at the value they have plus a little time."""
    S = np.full(375, 25000.); S[300:360] = 25000 + np.arange(60) * 5 * blast; S[360:] = S[359]; K = np.repeat(np.arange(24500., 25550, 50), 2); cp = np.tile([1, -1], len(K) // 2); tv = 40 * np.sqrt(np.linspace(1, 0, 375)); p = np.maximum((S - K[:, None]) * cp[:, None], 0) + tv * np.exp(-abs(S - K[:, None]) / 60) + .05; return K, cp, np.stack([p] * 4, 1).astype(np.float32), S.astype(np.float32)
def test_blast_is_measured_and_rules_do_not_look_ahead():
    X = day(); m, K, cp, i, a, j, b = G.peaks(*X); assert m > 5 and cp == 1 and i < j and a >= 2 and abs(b / a - m) < .1
    e = G.entry(X[3], "brk", 285); assert e[1] == 1 and 299 <= e[0] <= 302; Y = X[3].copy(); Y[e[0] + 1:] = 1; assert G.entry(Y, "brk", 285) == e and G.entry(day(False)[3], "brk", 285) is None
    C = G.fill(X[2]); r = G.buy(X[0], X[1], X[2], C, X[3], e[0], 1, 1, "end"); assert r[0] > 3; q = G.buy(X[0], X[1], X[2], C, X[3], 200, -1, 0, "half"); assert .4 < q[0] < .5
def test_the_report_is_plain_json():
    d0 = dt.date(2024, 3, 7); L = [(d0 + dt.timedelta(7 * i), *day(i % 3 == 0)) for i in range(40)]; r = SC.plain(G.report("NIFTY", L)); json.dumps(r); assert r["days"] == 40 and r["day"][0][1] > 5 and sum(v["n"] for v in r["years"].values()) == 40 and r["trades"]
def test_fetch_builds_fixed_strikes(tmp_path):
    d = dt.date(2026, 12, 22); t0 = dt.datetime(2026, 12, 22, 9, 15, tzinfo=dt.timezone(dt.timedelta(hours=5.5))).timestamp(); n = []
    class Dn:
        def past(s, i, k, cp, x): n.append(k); u = [25000 + (m > 200) * 50 for m in range(375)]; return [[t0 + 60 * m for m in range(375)]] + [[10. + k] * 375 for _ in range(4)] + [[1.] * 375, [v + 50. * k for v in u], u]
    K, cp, P_, S = G.fetch(Dn(), "NIFTY", d, str(tmp_path)); assert len(n) == 42 and P_.shape[1:] == (4, 375) and S[0] == 25000 and S[300] == 25050; a = np.where((K == 25050) & (cp == 1))[0][0]; assert P_[a, 3, 0] == 11 and P_[a, 3, 300] == 10; G.fetch(Dn(), "NIFTY", d, str(tmp_path)); assert len(n) == 42

def test_mock_saturdays_are_left_out():
    import datetime as dt; f = lambda *d: dt.datetime(*d, 10, 0, tzinfo=P.IST).timestamp(); X = np.array([[f(2022, 4, 8), f(2022, 4, 9), f(2024, 5, 18), f(2024, 5, 19), f(2024, 5, 20)], [1, 2, 3, 4, 5.]]); assert P.real(X)[1].tolist() == P.real(list(X))[1].tolist() == [1, 3, 5]
