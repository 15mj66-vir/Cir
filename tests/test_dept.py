import datetime as dt, json, time
import numpy as np, pytest
import dept as G, engine, room as R, data as D
from test_room import rise, good
import test_room as TR
def days(n): d = [dt.date(2026, 12, 24) - dt.timedelta(i) for i in range(2 * n)]; return [q for q in d if q.weekday() < 5][:n][::-1]
@pytest.fixture
def E(tmp_path, monkeypatch):
    """The real engine, no network, two shares with invented candles."""
    def off(*a, **k): raise OSError("no network in tests")
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); monkeypatch.setattr(G.requests, "get", off); monkeypatch.setattr(D, "nse_open", lambda n=None: False); monkeypatch.setattr(D, "last_done", lambda n=None: dt.date(2026, 12, 24)); monkeypatch.setattr(R.Room, "fear", lambda s: [12., 15.])
    e = engine.Engine(str(tmp_path), live=False); B = dict(UP=rise(), DOWN=rise(g=-.004)); e.H.names = list(B); e.H.days = days(420); e.H.X = np.array([[np.asarray(B[s][k], float) for s in B] for k in range(5)] + [[np.zeros(420)] * 2]); e.nf, e.S = good(); e.nf["d"] = [q.toordinal() for q in e.H.days]; return e
def test_two_hundred_names_and_every_one_answered(E):
    assert len(G.NAMES) == len(set(G.NAMES)) == 200 and len(G.DEPT) == 20
    r = E.g200.report("UP", 1); assert E.g200.err is None, E.g200.err
    L = [q for x in r["D"] for q in x["r"]]; assert [q[0] for q in L] == list(range(1, 201)) and all(q[2] and q[3] in (-1, 0, 1) for q in L) and r["n"] + r["na"] == 200 and r["n"] > 130; json.dumps(r, default=float)
    assert all(not q[3] for q in L if not q[4]) and not any(q[4] for q in L[100:110])          # no order book: said, not guessed
def test_sides_turn_round_and_a_rise_is_a_rise(E):
    up, dn, f = E.g200.report("UP", 1), E.g200.report("UP", -1), E.g200.report("DOWN", 1); t = lambda r: {q["k"]: q["v"] for q in r["F"]}; assert t(up)["tr"] == 1 and t(f)["tr"] == -1 and t(dn) == {k: -v for k, v in t(up).items()} and up["ok"] == E.room.meet("UP", 1)["ok"]
def test_one_kind_of_information_has_one_word():
    S = G.Sheet(); [S.put(k, "x", 1) for k in (121, 122, 123, 124, 125, 126)]; S.put(97, "x", -1); F = {f["k"]: f["v"] for f in G.families(S)}; assert F["mo"] == 1 and F["vo"] == -1 and sum(F.values()) == 0          # six readings of momentum weigh as much as one of volume
    K = [k for _, q in G.FAM.values() for k in q]; assert len(K) == len(set(K)) and max(K) <= 200
def test_only_finished_candles_and_nothing_later(monkeypatch):
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); B = rise(); d = days(420); a = G.chart(*[q[:300] for q in B], d[:300], R.facts(*[q[:300] for q in B]))[0]; C = [q.copy() for q in B]
    for q in C: q[300:] *= 3
    assert a == G.chart(*[q[:300] for q in C], d[:300], R.facts(*[q[:300] for q in C]))[0]
def test_gaps_bases_and_blocks():
    h, l, c = np.array([10., 10.5, 13, 13.2, 13.1]), np.array([9., 10, 11, 12.5, 12.4]), np.array([9.8, 10.4, 12.8, 13, 12.6]); assert G.gaps(h, l, c)[0] == [1, 10., 11., 2, 0]; l[4], c[4] = 10.5, 10.8; assert G.gaps(h, l, c)[0][4] == 0; l[4] = 9.9; assert G.gaps(h, l, c)[0][4] == 1; c[4] = 9.95; assert G.gaps(h, l, c)[0][4] == 2
    c = np.r_[np.full(10, 100.), 97, 94, 91, 91.1, 91., 94, 97, 100, 101, 102]; o = np.r_[c[0], c[:-1]]; b = G.bases(o, np.maximum(o, c) + .1, np.minimum(o, c) - .1, c, np.full(20, 2.)); assert b[-1][0] == "DBR" and b[-1][5]
    E = [dict(s=1, i=17, f=5, p=99., n="BOS")]; q = G.blocks(E, o, np.maximum(o, c) + .1, np.minimum(o, c) - .1, c); assert q[0][0] == 1 and q[0][4] == 0 and q[0][3] == 14
def test_candle_names():
    a = lambda o, h, l, c: G.candle(*[np.r_[np.full(5, 100.), q] for q in (o, h, l, c)], 2.); assert "Hammer" in a(100, 100.6, 97, 100.5)[0] and a(100, 103, 99.9, 99.6)[1] == -1 and "Doji" in a(100, 101, 99, 100.05)[0] and a(100, 103, 100, 103)[1] == 1
def test_monte_carlo_has_no_edge_of_its_own():
    c = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, .02, 400))); a, b, z = G.paths(c, .06, -.03, 60); assert abs(a * .06 - b * .03) < .01 and 0 <= z < .2 and abs(a + b + z - 1) < 1e-9
def test_macro_reads_the_banks_page_and_keeps_the_old_answer(E):
    t = "<b>Policy Repo Rate</b> : 6.00% Standing Deposit Facility Rate : 5.75% Marginal Standing Facility Rate : 6.25% CRR : 3.00% 6.53% GS 2031 : 7.1257% # 6.94% GS 2036 : 7.2472% #"; r = G.Macro.rbi(t); assert r["repo"] == 6 and r["crr"] == 3 and r["gs"] in (7.1257, 7.2472)
    with pytest.raises(ValueError): G.Macro.rbi("<html>maintenance</html>")
    E.g200.mac.v = dict(rbi=dict(r, was=5.5, at=1.)); E.g200.mac.pull(); assert E.g200.mac.v["rbi"]["repo"] == 6 and set(E.g200.mac.err) == {"rbi", "cpi", "wpi", "gdp"}; q = {k[0]: k for x in E.g200.report("UP", 1)["D"] for k in x["r"]}; assert "5.50%" in q[161][2] and not q[163][4]
def test_a_trade_carries_the_short_copy_and_is_never_held_up(E, monkeypatch):
    p = E.g200.stamp(dict(sym="UP", side=1)); assert p["dept"]["n"] > 100 and len(p["dept"]["F"]) >= 6; json.dumps(p, default=float)
    monkeypatch.setattr(D, "daily", lambda *a: pytest.fail("nothing is fetched at the moment of a trade")); q = dict(sym="NIFTY", side=1); assert E.g200.stamp(q) == q and E.g200.stamp(dict(sym="GOLDM", side=1)) == dict(sym="GOLDM", side=1) and E.g200.err is None
    monkeypatch.setattr(G, "chart", lambda *a: 1 / 0); E.g200.c = {}; assert E.g200.stamp(dict(sym="UP", side=1)) == dict(sym="UP", side=1) and "ZeroDivision" in E.g200.err
def test_nobody_can_be_refused_by_it():
    import inspect; assert "council" not in inspect.getsource(G) and "def why" not in inspect.getsource(G)
def test_file_has_the_new_option_facts():
    import optcheck as OC; mk = lambda k, t, p: dict(TckrSymb="AA", OptnTp=t, FinInstrmTp="STO", XpryDt="2027-01-25", UndrlygPric="100", StrkPric=str(k), ClsPric=str(p), OpnIntrst="1000", TtlTradgVol="50", NewBrdLotQty="100"); import opt as OP
    rows = [mk(k, t, round(OP.price(100, k, 32 / 365, .3 + (.05 if t == "PE" and k < 100 else 0), 1 if t == "CE" else -1), 3)) for k in (90, 95, 100, 105, 110) for t in ("CE", "PE")] + [dict(TckrSymb="AA", OptnTp="", FinInstrmTp="STF", XpryDt="2027-01-25", ClsPric="100.5")]; f = OC.facts(rows, dt.date(2026, 12, 24))["AA"]; assert f["co"] == 5000 and f["bs"] == .5 and .04 < f["sk"] < .06
def test_page_is_served():
    a = open("app.py").read() if __import__("os").path.exists("app.py") else ""; assert not a or ('"dept.js"' in a and "/dept.js" in open("web/sw.js").read() and "/dept.js" in open("web/index.html").read())
def test_first_two_departments_are_read_from_their_own_tools(E, monkeypatch):
    """envir.py and htf.py answer 1 to 20; nothing is entered twice (the owner's rule of 24 Dec 2026)."""
    import htf as HT
    R0 = {k: dict(sc=.5, w=[f"env-{k}"], x={}) for k in ("di", "ro", "gl", "gf", "az", "us", "vx", "bw", "se")}; R0["rg"] = dict(sc=None, w=["env-rg"], x=dict(st="T", dir=1)); E.env.r = dict(at=time.time(), R=R0); K = ("mo", "wk", "dy", "h4", "h1", "al", "sh", "sl", "pd", "zs"); monkeypatch.setattr(E.htf, "read", lambda s: {"x": 1}); monkeypatch.setattr(HT, "votes", lambda x: dict.fromkeys(K, -1)); monkeypatch.setattr(HT, "words", lambda x: {k: f"htf-{k}" for k in K})
    monkeypatch.setattr(E.room, "meet", lambda *a, **k: None); q = [r for D_ in E.g200.report("UP", 1)["D"][:2] for r in D_["r"]]; assert all(r[2].startswith("env-") and r[3] == 1 for r in q[:10]) and [r[2] for r in q[10:]] == [f"htf-{k}" for k in K] and all(r[3] == -1 for r in q[10:]) and E.g200.err is None
