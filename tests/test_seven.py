"""The seven checks before a trade."""
import json
import numpy as np, pytest
import seven as V, room as R, test_room as TR, chartx as X, quant as Q, council
from test_room import rise, eng
rng = np.random.default_rng(8)
def flat(n=100, p=100.): c = p + rng.normal(0, .2, n); o = np.r_[c[0], c[:-1]]; return [o, np.maximum(o, c) + .4, np.minimum(o, c) - .4, c, np.full(n, 1e5)]
def add(B, *K): return [np.r_[b, [k[i] for k in K]] for i, b in enumerate(B)]
def test_displacement_and_its_gap():
    B = add(flat(), (100, 104.2, 99.9, 104, 3e5), (104, 105, 103.4, 104.6, 1e5)); z = V.look(*B)["dp"]; assert z["s"] == 1 and z["ago"] == 1 and z["b"] > 3 and z["gap"][1] == 103.4 and z["gap"][0] < 101.5
    assert V.look(*add(B, (104.6, 104.7, 101, 101.2, 1e5)))["dp"] is None or V.look(*add(B, (104.6, 104.7, 101, 101.2, 1e5)))["dp"]["s"] == -1          # given back: no longer upward
    assert V.look(*flat())["dp"] is None
def test_sweep_needs_a_turning_point_confirmed_before_it():
    S = [[50, 95., -1, 60]]; B = add(flat(), (99, 99.5, 94, 99.2, 2e5)); assert V.sweep(S, *B[1:4]) == dict(s=1, p=95., ago=0) and V.sweep([[50, 95., -1, 100]], *B[1:4]) is None
    assert V.sweep(S, *add(flat(), (99, 99.5, 94, 94.5, 2e5))[1:4]) is None          # closed below: a break, not a raid
    assert V.sweep([[50, 105., 1, 60]], *add(flat(), (101, 106, 100, 101, 2e5))[1:4])["s"] == -1
def test_equal_highs_are_one_pool_and_a_passed_one_is_gone():
    B = flat(); S = [[20, 103., 1, 25], [40, 103.1, 1, 45], [60, 108., 1, 65], [10, 100.1, 1, 12]]; up, dn = V.pools(S, *B[1:4], 1.); assert up == [[103.1, 2], [108., 1]] and dn == []
def test_order_flow_sides_and_no_volume():
    o, h, l, c, v = flat(); assert V.flow(h, l, h, v) == 1 and V.flow(h, l, l, v) == -1 and V.flow(h, l, c, v * 0) is None; w = V.words4(V.look(o, h, l, c, v * 0), 1)["of"]; assert w[0] == 0 and "नहीं आता" in w[1]
def test_reward_is_measured_from_the_teams_own_stop():
    B = flat(); f = Q.features(*B); r = V.plan(f, [], [[110., 1]], [[90., 1]], 1); e = B[3][-1]; assert r["st"] == pytest.approx(Q.first_stop(f, 99, e, 1)) and r["r"] == round((r["to"] - e) / (e - r["st"]), 1) and r["to"] <= 110
    z = dict(up=[[110., 1]], dn=[], rr={"1": dict(e=100., st=99., to=110., r=10.), "-1": dict(e=100., st=101., to=None, r=None)}); y = V.day_levels(z, 101.5, 97., 1.); assert y["rr"]["1"]["r"] == 1.5 and y["rr"]["-1"]["r"] == 3 and y["up"][0] == [101.5, 1] and z["rr"]["1"]["r"] == 10. and len(z["up"]) == 1
def test_nothing_from_later_candles():
    B = rise(); a = V.look(*[q[:300] for q in B]); assert a == V.look(*[q[:300].copy() for q in B]); json.dumps(a)
def test_only_a_tested_kind_can_be_refused(monkeypatch):
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5))
    x = R.facts(*rise()); w = R.words(x); v = R.votes(x); z = json.loads(json.dumps(x["sv"])); z["rr"]["1"].update(to=x["px"] * 1.01, r=.7)
    for k, d, ok in (("move", 1, False), ("dip", 1, True), ("day", 1, True), ("fall", -1, True), ("flat", 0, True), ("x", 1, True)): r = V.report(z, v, x, w, d, k); assert r["ok"] == ok and len(r["L"]) == 7 and all(q["w"] for q in r["L"]) and len(r["new"]) == 4
    z["rr"]["1"].update(to=None, r=None); assert V.report(z, v, x, w, 1, "move")["ok"]
def test_the_room_holds_all_seven_and_refuses_a_short_way(tmp_path, monkeypatch):
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); monkeypatch.setattr(R.Room, "fear", lambda s: [12., 15.]); E = eng(tmp_path, dict(UP=rise())); m = E.room.meet("UP", 1, "momentum"); assert m["ok"] and [q["k"] for q in m["sv"]["L"]] == [k for k, _ in V.ROWS] and {n for n, _ in V.TOOLS.values()} <= {t[0] for t in m["talk"]}; json.dumps(m); json.dumps(E.room.view("UP"))
    k = E.room.c[("UP", "D")]; k[2]["sv"]["rr"]["1"].update(to=k[2]["px"] * 1.02, r=1.1); assert "1.1 गुना" in council.why(E, "UP", 1, "momentum") and E.room.meet("UP", 1, "dip")["ok"]
def test_the_rule_stands_on_what_the_record_says():
    a, b = V.EV["move"]["rr"]["1"], V.EV["move"]["rr"]["-1"]; assert all(x["avg"] > y["avg"] + .1 for x, y in zip(a, b))
def test_index_engines_carry_the_seven_too(tmp_path, monkeypatch):
    """They write their own report and so used to pass the last door without the seven checks (27 Dec 2026)."""
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); E = eng(tmp_path, {}); B = rise(); x = dict(R.facts(*B), src="x"); E.room.read = lambda s, tf="D": x
    for b, d in (("DEC", 1), ("DEC5", -1), ("IDX50", 1)):
        E.s.addpos(dict(sym="NIFTY", side=d, room=dict(ok=True, why="own")), b, "OPEN"); p = E.s.pos(b, "OPEN")[0]; assert [q[0] for q in p["seven"]["L"]] == [n for _, n in V.ROWS] and p["room"]["why"] == "own" and p["seven"]["a"] + p["seven"]["b"] <= 7
    E.room.read = lambda s, tf="D": None
    with pytest.raises(ValueError, match="7 जाँच"): E.s.addpos(dict(sym="SENSEX", side=1, room=dict(ok=True)), "DEC5", "OPEN")
    assert len(E.s.pos("DEC5", "OPEN")) == 1
