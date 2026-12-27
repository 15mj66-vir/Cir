import json
import numpy as np, pytest
import analysis as A, analctx as C, dept as G, engine, room as R
from test_dept import E, days          # noqa: F401 (the real engine without a network)
from test_room import rise
import test_room as TR
def test_every_topic_of_the_chat_has_its_tool_in_its_order():
    assert len(A.DEPS) == 30 and A.N == 619 and len(A.PARTS) == 8 and set(A.SKILL) == set(range(1, 31))
    for i, d in enumerate(A.DEPS): assert len(A.T[i + 1]) == len(d["t"]) and all(h.strip() and callable(f) for h, f in A.T[i + 1]), i + 1
    assert [k for q in A.Q12 for k in q[2]] == list(dict.fromkeys(k for q in A.Q12 for k in q[2])) and not {21, 22} & {k for q in A.Q12 for k in q[2]}          # no department answers two questions
def test_every_tool_answers_or_says_why_and_nothing_breaks(E):
    for s, side in (("UP", 1), ("DOWN", -1)):
        r = E.anl.report(s); L = [z for d in r["D"] for z in d["r"]]; assert not r["bad"], r["bad"]
        assert len(L) == 619 and all(z[0] in (-1, 0, 1) and z[1] and (z[2] or not z[0]) for z in L) and r["n"] > 330; q = {z["k"]: z["v"] for z in r["A"]}; assert q["Structure"] == side and q["HTF Bias"] != -side and len(r["A"]) == 13
    json.dumps(E.anl.view("UP"), default=float)
def test_the_setup_keeps_the_owners_limits(E):
    for s in ("UP", "DOWN"):
        S = E.anl.report(s)["S"]; assert (S["e"] - S["stop"]) * S["dd"] > 0 and (S["t1"] - S["e"]) * S["dd"] > 0 and S["n"] * S["R"] <= min(5000, .005 * E.account()["eq"]) + 1e-6
        assert S["st"] != "go" or S["rr"] >= 2 and S["yes"] >= 5 and all(c for _, c in S["C"])
def test_nothing_of_a_later_day_is_seen(monkeypatch):
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); B = [np.asarray(q, float) for q in rise()]; d = days(420); F = [q.copy() for q in B]
    for q in F: q[330:] *= 3
    def go(Z): b = [q[:330] for q in Z]; x = R.facts(*b); S, k = G.chart(*b, d[:330], x); return A.read(C.Ctx("X", d[:330], b, x, S, k))
    a, b = go(B), go(F); assert a == b and not a[1]
def test_the_same_saying_counts_once_and_a_side_needs_a_surplus():
    assert A.word([(1, "a")] * 9 + [(-1, "b")])[0] == 0 and A.word([(1, "a"), (1, "b"), (1, "c"), (-1, "d")])[0] == 1 and A.word([]) == (0, 0, 0)
def test_diary_is_judged_five_sessions_later(E):
    ds, B = E.g200.daily("UP"); i = len(ds) - 10; E.s.set("anal_pred", [dict(s="UP", day=ds[i].isoformat(), px=float(B[3][i]), a=2., d=1, st="no", y=5, n=1, W={"1": 1, "2": -1}), dict(s="UP", day=ds[-2].isoformat(), px=1., a=1., d=1, st="no", y=5, n=1, W={})])
    assert E.anl.judge() == 1; r = E.anl.record(); w = (B[3][i + 5] - B[3][i]) / 2; assert r["n"] == 1 and r["wait"] == 1 and abs(r["avg"] - w) < .01 and E.anl.live()[1][1] == -E.anl.live()[2][1]
def test_one_opinion_a_day_and_changes_are_written(E):
    r = E.anl.report("UP"); E.anl.c.clear(); E.anl.report("UP"); assert len(E.s.get("anal_pred")) == 1; r["S"]["d"] = -1; r["S"]["st"] = "no"; r["S"]["d"] *= 1; E.anl.note(r); assert E.anl.changes("UP")
def test_option_plans_know_their_worst_loss():
    import analt3 as T, algog as OG
    K = np.arange(80, 121, 2.); a = [(k, cp, OG.price(100, k, 30 / 365, .2, cp), 1000., 500.) for k in K for cp in (1, -1)]; c = OG.Chain(100., 30 / 365, *np.array(a, float).T, F=None)
    class Q: cn, lot, idx = (c, c, None), 100, False
    z = T.strat(Q, [(1, 1, 0, 0), (-1, 1, 1, 0)]); assert not z["naked"] and z["loss"] < 1000 and len(z["be"]) == 1 and .2 < z["pop"] < .6
    assert T.strat(Q, [(-1, 1, 1, 0)])["ml"] == "असीमित" and T.strat(Q, [(1, 1, 0, 0)])["mg"] == "असीमित" and T.strat(Q, [(1, 0, 0, 0), (-1, 1, 1, 0)])["naked"]
def test_models_do_not_find_what_is_not_there():
    import analt3 as T
    g = np.random.default_rng(2); X, y, Z = g.normal(size=(200, 8)), (g.random(200) > .5).astype(float), g.normal(size=(300, 8)); w = (g.random(300) > .5)
    for f in (T.logit, T.forest, T.boost, T.net): p = f(X, y, Z); assert np.all((p >= 0) & (p <= 1)) and abs(((p > .5) == w).mean() - .5) < .1
    y = (X[:, 0] > 0).astype(float)
    for f in (T.logit, T.forest, T.boost, T.net): assert ((f(X, y, Z) > .5) == (Z[:, 0] > 0)).mean() > .85
def test_a_closed_market_chart_is_fetched_the_first_time(E, monkeypatch):
    """28 Dec 2026: outside market hours a chart that was not in memory yet broke before it was asked for."""
    import chartx as X
    with pytest.raises(Exception) as e: E.chartx.get("UP", "5")
    assert not isinstance(e.value, TypeError)
def test_old_test_is_told_as_it_was():
    e = A.EV; assert e and e["names"] >= 40 and e["n"] > 7000 and len(e["dep"]) == 30 and e["trade"]["all"]["n"] > 5000
def test_a_stretch_without_volume_is_said_and_not_a_fault():
    import analt1 as T
    with pytest.raises(C.No): T.inva(None, None, "60 दिन")
def test_a_trade_carries_the_last_opinion_and_never_waits_for_one(E, monkeypatch):
    assert E.anl.small("UP") is None; r = E.anl.report("UP"); z = E.anl.small("UP"); assert z["d"] == r["S"]["d"] and z["n"] == r["n"] and set(r["g"]) == {"n", "a", "b"}
    monkeypatch.setattr(E.anl, "report", lambda *a: 1 / 0); p = E.g200.stamp(dict(sym="UP", side=1)); assert p["dept"]["anl"]["yes"] == z["yes"]
def test_the_team_list_names_the_department():
    import council; assert "analysis" in council.LOOPS
