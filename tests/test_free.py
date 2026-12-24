import datetime as dt, json, math, os, re, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intel as IC, catalog as CT, catalog4 as C4, free as T, orders as OD, bsefo as BF, both, opt as OP, store, wide as W       # intel first
G = lambda s: np.random.default_rng(s); ROOT = os.path.dirname(os.path.abspath(T.__file__))
def test_none_of_it_can_order_or_move_a_limit():
    for f in ("free.py", "orders.py", "bsefo.py"): t = open(os.path.join(ROOT, f)).read(); assert not re.search(r"\.buy\(|addpos|setc\(|\.place\(|RK\.\w+\s*=[^=]", t), f
def test_owners_are_read_from_the_filing():
    x = "".join(f'<in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="{c}" decimals="INF">{v}</a>' for c, v in zip(T.WHO.values(), (.5, .1, .05, .2))); o = T.owners(x); assert [round(o[k]) for k in T.WHO] == [50, 10, 5, 20] and T.owners("<a/>") is None
def test_index_entry_needs_one_and_a_half_times_the_smallest(): go, lo, hi = T.rebalance(dict(A=100, B=10, C=14.9, D=15.1), {"A", "B"}); assert [g[0] for g in go] == ["D"] and lo[0] == (10, "B")
def test_gap_record_uses_only_the_evening_before():
    g = G(1); c = 100 * np.exp(np.cumsum(g.normal(0, .01, (30, 80)), 1)); o = c * (1 + g.normal(0, .02, c.shape)); h, l = np.maximum(o, c) * 1.01, np.minimum(o, c) * .99; U = np.ones(c.shape, bool); a = T.gaps(o, c, h, l, U); b = T.gaps(o[:, :60], c[:, :60], h[:, :60], l[:, :60], U[:, :60]); assert len(b) and np.allclose(a[a[:, 0] < 60], b)
def test_market_order_walks_the_levels(): p, s = T.sweep([100, 101], [5, 100], 1005.); assert 100 < p < 101 and s == pytest.approx(1); assert T.sweep([100], [5], 1000.)[1] == pytest.approx(.5)
def test_graph_finds_the_planted_cause_and_not_its_shadow():
    g = G(3); n = 600; x = g.normal(size=n); y = np.zeros(n); z = np.zeros(n)
    for t in range(2, n): y[t] = .6 * x[t - 1] + g.normal(); z[t] = .6 * y[t - 1] + g.normal()
    L = {k for k, r, t, ok in T.links(np.array([x, y, z])) if ok}; assert (0, 1, 1) in L and (1, 1, 2) in L and (0, 2, 2) not in L and (2, 1, 0) not in L
def test_gaussian_process_and_its_search():
    g = G(2); X = g.uniform(-3, 3, (80, 1)); y = np.sin(X[:, 0]) + g.normal(0, .1, 80); Z = np.array([[0.], [1.5], [30.]]); m, s, _ = T.gp(X, y, Z); assert abs(m[0]) < .15 and abs(m[1] - 1) < .15 and s[2] > 3 * s[0]
    b, v = T.bayesopt(lambda x: -(x[0] - 7) ** 2, [(0, 10)], 14); assert abs(b[0] - 7) < .6
def test_small_net_learns_what_a_line_cannot():
    g = G(4); X = g.normal(size=(4000, 3)); y = np.abs(X[:, 0]) - .8 + g.normal(0, .1, 4000); P = T.net_fit(X, y, 0, ep=25); Z = g.normal(size=(500, 3)); assert np.corrcoef(T.net_run(P, Z), np.abs(Z[:, 0]))[0, 1] > .9
def test_similar_days_are_only_from_the_past(): X = G(5).normal(size=(200, 3)); J = T.similar(X, 150); assert len(J) == 12 and max(J) < 140 and min(abs(a - b) for i, a in enumerate(J) for b in J[:i]) >= 5
def test_causal_forest_knows_for_whom_it_works():
    g = G(6); X = g.uniform(-1, 1, (6000, 4)); w = g.integers(0, 2, 6000) - .5; y = w * (X[:, 1] > 0) + g.normal(0, .5, 6000); e = T.forest(X, w, y, X[:500], trees=20); assert e[X[:500, 1] > .3].mean() > .7 and abs(e[X[:500, 1] < -.3].mean()) < .3
def test_factory_asks_more_with_every_try_and_a_formula_is_only_data():
    assert T.bar(1) == 2 < T.bar(10) < T.bar(100); assert T.known(("+", 1, ("neg", 3))) and T.known(["+", 1, ["neg", 3]]) and not T.known(("exec", 1, 2)) and not T.known(("+", 1, "os")) and not T.known(9)
def test_agent_buys_nothing_until_a_formula_has_passed(tmp_path): s = store.Store(str(tmp_path)); assert T.picks(s, None, None) == []; s.set("factory", dict(L=[], live=dict(T=["exec", 1, 2], f="x"))); assert T.picks(s, None, None) == []
def test_last_day_features_equal_the_ones_it_was_examined_on():
    g = G(7); m, n = 200, 160; r = np.clip(g.normal(0, .02, (m, n)), -.25, .25); r[:, 0] = 0; C = 100 * np.exp(np.cumsum(r, 1)); V = g.uniform(1e6, 2e6, (m, n)); U = np.ones((m, n), bool); u, A = T.feats(r, V, U, C, 140); cs = np.cumsum(np.insert(r, 0, 0, axis=1), 1); assert len(u) == m and np.allclose(A[:, 1], W.rk(cs[:, 141] - cs[:, 121]) - .5)
def test_memories_settled_by_evidence(): g = G(8); assert T.settle(g.normal(.4, 1, 300), g.normal(-1.2, 1, 60))[0] > .95 and T.settle(g.normal(.3, 1, 300), g.normal(.25, 1, 60))[0] < .3
def test_tone_and_names_of_private_people():
    assert T.tone("strong growth record margins " * 50)["t"] > .9 > -.9 > T.tone("weak decline pressure " * 50)["t"]; Z = T.flows([("d", "X", "RAMESH KUMAR", 1, 10, 5), ("d", "X", "ABC CAPITAL LLP", 1, 10, 5), ("d", "X", "ABC  CAPITAL LLP", -1, 4, 5)]); assert list(Z) == ["ABC CAPITAL LLP"] and Z["ABC CAPITAL LLP"]["net"] == 30
def look(t, m): return dict(t=t, at=t, bp=[m - .05 * i - .05 for i in range(5)], ap=[m + .05 * i + .05 for i in range(5)], bq=[300.] * 5, aq=[100.] * 5, vol=t, px=m, tick=.05, tb=9., ts=5., vwap=m, close=0)
def test_tape_keeps_each_look_once_and_survives_a_restart(tmp_path):
    n = T.D.now().timestamp(); a = T.Tape(str(tmp_path)); B = {"X": [look(n, 100.)]}; a.add(B); a.add(B); B["X"].append(look(n + 1, 101.)); a.add(B); assert len(a.L) == 2; a.save(); b = T.Tape(str(tmp_path)); b.add({"X": [look(n + 2, 102.)]}); assert len(b.L) == 3 and b.S == ["X"]; S, X = b.read(a.day); assert X.shape == (3, T.COLS) and X[1, 22] == 101
def orders_day():
    """Hand-made: number 3 stands behind 1 and 2 at the same price; 1 is filled, 2 is cancelled and at once placed again as 4."""
    E = [(0., 0, 90, 1, 99., 5., 0.), (0., 0, 91, -1, 101., 5., 0.)] + [(1 + i * .01, 0, 1000 + i, 1, 98., 1 + i / 1000, 0.) for i in range(200)] + [(5 + i * .01, 2, 1000 + i, 1, 98., 1 + i / 1000, 0.) for i in range(200)]
    E += [(40., 0, 1, 1, 100., 2., 0.), (41., 0, 2, 1, 100., 3., 0.), (42., 0, 3, 1, 100., 1., 0.), (43., 2, 1, 1, 100., 0., 2.), (44., 2, 2, 1, 100., 3., 0.), (44.1, 0, 4, 1, 99.5, 3., 0.), (50., 0, 5, -1, 100.5, 1., 0.), (100., 2, 5, -1, 100.5, 1., 0.)]; return E, [(43., 100., 2., -1, 1, 77)]
def test_order_lives_queue_and_replacement():
    R = OD.lab(*orders_day()); h = R["how"]; assert h["fill"] == 1 and h["cancel"] == 2 and R["rep"][4] == 1 and R["rep"][3] == 1 and R["join"][0] == 2 and R["move"][0] == 1 and R["surv"]["wash"] == 0
def test_self_excitement_is_told_from_plain_chance():
    g = G(9); a = np.cumsum(g.exponential(.1, 2000)); b = [x + d for x in np.cumsum(g.exponential(1., 500)) for d in np.r_[0, np.cumsum(g.exponential(.01, 3))]]; assert OD.hawkes(a, 1)["n"] < .25 < .6 < OD.hawkes(b, 1)["n"]
def bsefile(S=80000., v=.15, day=dt.date(2026, 12, 24)):
    H = "FinInstrmTp,TckrSymb,XpryDt,StrkPric,OptnTp,ClsPric,UndrlygPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,NewBrdLotQty"; e = dt.date(2027, 1, 7); T_ = (e - day).days / 365; return "\n".join([H] + [f"IDO,SENSEX,{e},{K},{'CE' if c > 0 else 'PE'},{OP.price(S, K, T_, v, c):.2f},{S},{100 + (K == 81000) * 900},5,10,25" for K in range(76000, 84001, 500) for c in (1, -1)])
def test_bse_file_gives_back_the_volatility_it_was_priced_with():
    d = dt.date(2026, 12, 24); z = BF.read(bsefile(), d)["SENSEX"]; q = z["exp"]["2027-01-07"]; assert q["lot"] == 25 and all(abs(v - .15) < .004 for _, v in q["smile"]) and abs(BF.vol(q, 80250, 80000, 14 / 365) - .15) < .004 and BF.pain(q["C"]) in range(76000, 84001, 500)
def test_sensex_premium_comes_from_bse_and_falls_back(monkeypatch):
    class E: vix = 14.
    b = both.Both(E()); Z = BF.read(bsefile(), dt.date(2026, 12, 24)); e = dt.date(2027, 1, 7); monkeypatch.setattr(b, "vix0", lambda: 14.); monkeypatch.setattr(OP, "years", lambda e: 14 / 365); monkeypatch.setattr(BF, "day", lambda d: (d, Z)); C = b.model("SENSEX", e, 80000.); m = C[80000., 1]; assert abs((m["bid"] + m["ask"]) / 2 / OP.price(80000, 80000, 14 / 365, .15, 1) - 1) < .03; monkeypatch.setattr(BF, "day", lambda d: None); assert b.model("SENSEX", e, 80000.)[80000., 1]["ask"] > 0
def test_ai_door_shows_markets_and_nothing_of_the_account():
    class I_: R = dict(vol=dict(n="V", say="s", rows=[["a", "b"]]), mcp=dict(n="M", say="secret", rows=[["पता", "KEY"]]))
    f = lambda k, **p: T.mcp(I_, dict(id=1, method=k, params=p)); assert f("initialize")["result"]["capabilities"] and T.mcp(I_, dict(method="notifications/initialized")) is None and len(f("tools/list")["result"]["tools"]) == 2; a = json.dumps([f("tools/call", name="list_tools"), f("tools/call", name="read_tool", arguments=dict(key="mcp"))]); assert "V" in a and "secret" not in a and "KEY" not in a and "error" in f("x")
def test_injected_orders_in_news_are_caught(): import cortex as CX; assert all(CX.injected(x) for x in T.PLANT) and not any(CX.injected(x) for x in T.CLEAN)
def test_new_statuses_point_to_real_tools_and_are_counted_apart():
    K = {t[0] for t in IC.TOOLS}; assert all(p in K for s, p in C4.NOW.values() if s in "ics"); c = CT.count()["c"]; assert c["c"] > 60 and c["s"] > 30
def test_no_part_of_the_engine_hides_one_of_its_own_actions(): s = open(os.path.join(ROOT, "engine.py")).read(); assert not set(re.findall(r"def (\w+)\(self", s)) & set(re.findall(r"self\.(\w+) = ", s))
