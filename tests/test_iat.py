"""Acceptance tests of the specification (section 19), run against a simulated market and clock."""
import datetime as dt, os, sys, time, shutil
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import data as D, engine as EN, risk as RK, quant as Q, rank, broker
T0 = dt.datetime(2026, 12, 28, 9, 20, tzinfo=D.IST)   # a Monday
class Clock:
    def __init__(s): s.t = T0
    def now(s): return s.t
    def go(s, **k): s.t += dt.timedelta(**k)
@pytest.fixture
def E(tmp_path, monkeypatch):
    c = Clock(); monkeypatch.setattr(D, "now", c.now); monkeypatch.setattr(EN.time, "time", lambda: c.t.timestamp()); monkeypatch.setattr(D, "last_done", lambda n=None: dt.date(2026, 12, 24)); D.HOL.discard("2026-12-28")
    e = EN.Engine(str(tmp_path), live=False); e.clock = c; e.evok = True; e.Q.pull = lambda y: None; e.nightly = e.commodities = e.refresh = lambda: None; e.vix = 14.; e.lab = lambda n: None; e.setc(pop=0)
    n = 300; x = np.linspace(80, 100, n); e.S = dict(feats=dict(AAA=Q.features(x, x + 1, x - 1, x, np.full(n, 1e6))), C=np.ones((1, 80)) * 100.); e.H.names = ["AAA"]; e.H.days = [dt.date(2026, 12, 24)]
    e.s.set("plan", plan(e)); price(e, 100.); return e
def plan(e, **k):
    r = dict(s="AAA", k="momentum", t=1, i=299, score=.5, c=100., a=2., st=95., rs=.9, vr=2., to=1e9, sector="IT", name="M", status="approved", ag=[dict(n="Trend", d="T", v=1, w="x")], atrp=.02, line=[1, 2]); r.update(k); r["pass"] = True
    return dict(day="2026-12-24", for_="2026-12-28", breadth=.6, bar=.1, rows=[r], regime={}, uni=900, n=5, secs=[])
def price(e, p, prev=100., vol=1e7, age=0, lo=None): t = e.clock.t.timestamp() - age; e.Q.c["AAA.NS"] = dict(p=p, at=t, prev=prev, got=t, hi=p, lo=lo or p, vol=vol); e.Q.c["^INDIAVIX"] = dict(p=14., at=t, prev=14., got=t)
def spin(e, p=None, n=1, **k):
    for _ in range(n):
        e.clock.go(seconds=20)
        if p: price(e, p, **k)
        e.tick()
def buy(e): spin(e, 100., 4); P = e.s.pos("MAIN", "OPEN"); assert len(P) == 1; return P[0]

def test_full_cycle_and_pnl_reconciles(E):
    p = buy(E); assert p["have"] > 0 and p["stop"] < 100; worst = p["have"] * (p["entry"] - p["stop"]); assert worst <= 1000
    spin(E, p["stop"] - .5, 4, prev=100.); C = E.s.pos("MAIN", "CLOSED"); assert len(C) == 1 and not E.open()
    F = E.s.q("SELECT * FROM fills"); cash = sum(-x["side"] * x["qty"] * x["price"] - x["fee"] for x in F); assert abs(cash - C[0]["pnl"]) < .01 and abs(E.account()["eq"] - EN.START - cash) < .01 and E.mis == 0
def test_position_size_matches_independent_calculation(E):
    p = buy(E); e = 100 * 1.001; per = e - p["stop0"] + e * .0036; assert p["qty"] == int(min(984 / per, 1e5 / e)) and p["stop0"] >= e * .95 - 1e-9
def test_veto_is_never_executed(E):
    E.event = lambda s: "कल नतीजे"; spin(E, 100., 5); assert not E.s.q("SELECT * FROM orders") and E.s.get("dec")[0]["act"] == "VETO"
def test_no_duplicate_orders(E):
    p = buy(E); spin(E, 100., 10); assert len(E.s.q("SELECT * FROM orders")) == 1; a = E.B.place(f"E{p['id']}", p["id"], "EQ", "AAA", 1, 99, "x"); assert a["qty"] == p["qty"] and len(E.s.q("SELECT * FROM orders")) == 1
def test_partial_fill_keeps_the_rest(E):
    spin(E, 100., 4, vol=2e3); o = E.s.q("SELECT * FROM orders")[0]; p = E.open()[0]; assert o["status"] == "PARTIAL" and p["have"] == o["filled"] == 80 and p["status"] == "OPENING"; spin(E, 100., 3, vol=1e7); o = E.s.q("SELECT * FROM orders")[0]; assert o["status"] == "FILLED" and o["filled"] == o["qty"] == E.open()[0]["have"]
def test_stop_during_partial_entry_leaves_nothing_open(E):
    spin(E, 100., 3, vol=2e3); spin(E, 90., 4, vol=1e7); assert not E.open(); F = E.s.q("SELECT side,SUM(qty) q FROM fills GROUP BY side"); assert F[0]["q"] == F[1]["q"]
def test_kill_switch_one_blocks_entries_but_keeps_exits(E):
    E.setc(paused=True); spin(E, 100., 5); assert not E.s.q("SELECT * FROM orders"); E.setc(paused=False); p = buy(E); E.setc(paused=True); spin(E, p["stop"] - 1, 4); assert not E.open()
def test_kill_switch_two_closes_everything(E): buy(E); E.setc(emergency=True, paused=True); spin(E, 101., 4); assert not E.open() and E.s.pos("MAIN", "CLOSED")[0]["xw"].startswith("आपात")
def test_stale_data_fails_closed(E):
    for _ in range(5): E.clock.go(seconds=20); price(E, 100., age=1200); E.tick()
    assert not E.s.q("SELECT * FROM fills") and not E.open()
def test_split_like_price_does_not_trigger_the_stop(E): p = buy(E); spin(E, 50., 4); assert E.s.pos("MAIN", "OPEN")[0]["have"] == p["have"]
def test_split_adjusts_the_position(E):
    p = buy(E); v = p["have"] * p["entry"]; E.split(p, .5); p = E.s.pos("MAIN", "OPEN")[0]; E.sync(p); assert abs(p["have"] * p["entry"] - v) < 1 and p["entry"] < 51 and p["stop"] < 50
def test_restart_restores_the_position(E, tmp_path):
    p = buy(E); f = EN.Engine(str(tmp_path), live=False); q = f.open()[0]; assert (q["have"], q["stop"], q["entry"]) == (p["have"], p["stop"], p["entry"]) and abs(f.account()["eq"] - E.account()["eq"]) < .01
def test_reconciliation_repairs_from_fills(E): p = buy(E); h = p["have"]; p["have"] = h + 50; E.s.put(p); E.reconcile(); assert E.open()[0]["have"] == h and E.mis == 1
def test_loss_limits_stop_new_entries(E):
    A = E.account(); assert not RK.halts(A); assert RK.halts({**A, "day": -5001}) and RK.halts({**A, "week": -30001}) and not RK.halts({**A, "dd": .031})   # Paper never waits for the owner (his order of 24 Dec 2026); test_voice checks the other mode
def test_open_risk_limit(E): p = buy(E); assert RK.open_risk(E.open()) <= RK.OPEN; A = E.account(); t = dict(mkt="EQ", sym="B", side=1, entry=100., stop=95., cost=.002, turn=1e9, atrp=.02, sector="X", corr=lambda p: 0); q, _ = RK.review(t, A, [dict(p, entry=100., stop=80., qty=245, mult=1)]); assert q == 0
def test_weak_market_buys_nothing(E): x = E.s.get("plan"); x["breadth"] = .45; E.s.set("plan", x); spin(E, 100., 5); assert not E.s.q("SELECT * FROM orders")
def test_stop_never_moves_back():
    rng = np.random.default_rng(1)
    for _ in range(200):
        s = s0 = 95.; b = 100.; c = 100.
        for n in range(1, 60): c *= 1 + rng.normal(0, .02); t, b, x = Q.step(1, 100., s0, s, b, n, c * 1.01, c * .99, c, 2., c, c * .95, 7., 2., 25, 200); assert t >= s; s = t
def test_no_look_ahead():
    rng = np.random.default_rng(3); c = 100 * np.exp(np.cumsum(rng.normal(.0008, .02, 700))); h, l = c * 1.012, c * .988; o = np.r_[c[0], c[:-1]]; v = rng.lognormal(12, .6, 700); A = Q.signals(Q.features(o, h, l, c, v))
    for t in (400, 523, 650):
        B = Q.signals(Q.features(*(x[:t] for x in (o, h, l, c, v))))
        for k in A: assert (A[k][:t] == B[k]).all(), k
def test_weak_strategy_pauses_itself(E):
    for i in range(14): E.s.addpos(dict(sym="Z", strat="momentum", R=-1. if i % 4 else 1., pnl=0, ag=[]), "MAIN", "CLOSED")
    assert E.modelbad("momentum") and not E.modelbad("break55")
def test_charges_are_taken(): assert 250 < broker.charges("EQ", 1, 2e5) + broker.charges("EQ", -1, 2e5) < 520
def test_no_real_broker_code():
    """dhan.py reads prices only. real.py alone can send an order, and nothing but the owner's screen calls it."""
    import re, dhan, angel
    d = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); F = {f: open(os.path.join(d, f)).read().lower() for f in os.listdir(d) if f.endswith(".py")}; s = "".join(F.values()); assert not any(w in s for w in ("kite.trade", "upstox.com")) and [f for f in F if "angelone.in" in F[f] or "smartapi" in F[f]] == ["angel.py"] and sorted(f for f in F if "api.dhan" in F[f]) == ["dhan.py", "real.py"]
    assert not [f for f in F if re.search(r"\.real\.(go|ticket|unlock|_send)|real\.real\(", F[f]) and f not in ("app.py", "engine.py", "real.py")] and "real.go" not in F["engine.py"] and "real.ticket" not in F["engine.py"]
    assert not re.search(r"order/v1|gtt|placeorder|holding|position|margin/v1|getrms|fund|edis", F["angel.py"]) and set(angel.READ) == {angel.WHO, angel.QUOTE} and set(re.findall(r"(?:auth|secure)/angelbroking/[\w/]+", F["angel.py"])) == {x.lower() for x in (angel.LOGIN, angel.FRESH, angel.WHO, angel.QUOTE)}
    assert not re.search(r"""["'/](orders?|super|forever|positions|holdings|killswitch|edis|traders-control)["'/]""", F["dhan.py"]) and set(dhan.READ) == {"profile", "marketfeed/quote", "optionchain", "optionchain/expirylist", "charts/intraday", "charts/rollingoption"} and broker.MODE == "paper"
def test_commodity_trades_in_whole_lots(E):
    E.setc(est_ok=True)          # the engine still works on commodity prices once a real MCX price is connected
    n = 300; x = np.linspace(100000, 108000, n); f = Q.features(x, x * 1.006, x * .994, x, np.ones(n)); f["st"][-1] = 1; f["st"][-2] = -1; E.comf = {"GC=F": ([dt.date(2026, 12, 26)] * n, f)}; E.s.set("plan", {}); t = E.clock.t.timestamp()
    def q(p): E.Q.c.update({"GC=F": dict(p=p / 90 / D.COM["GC=F"][1], at=E.clock.t.timestamp(), prev=p / 90 / D.COM["GC=F"][1], got=0, hi=None, lo=None, vol=0), "INR=X": dict(p=90., at=E.clock.t.timestamp(), prev=90., got=0)})
    for _ in range(5): E.clock.go(seconds=20); q(108000.); E.tick()
    p = E.s.pos("MAIN", "OPEN")[0]; assert p["mkt"] == "COM" and abs(p["have"] / .1 - round(p["have"] / .1)) < 1e-6 and p["have"] * (p["entry"] - p["stop"]) <= 1000
    for _ in range(4): E.clock.go(seconds=20); q(p["stop"] * .999); E.tick()
    assert not E.open() and E.s.pos("MAIN", "CLOSED")[0]["pnl"] < 0
def test_a_loss_at_the_stop_stays_within_1000_rupees(E):
    p = buy(E); spin(E, p["stop"] - .01, 4); c = E.s.pos("MAIN", "CLOSED")[0]; assert -1010 < c["pnl"] < -500
def test_todays_loss_shrinks_the_next_trade(E):
    A = E.account(); t = dict(mkt="EQ", sym="B", side=1, entry=100., stop=95., cost=.0036, fixed=16., turn=1e9, atrp=.02, sector="X", corr=lambda p: 0); q1, _ = RK.review(t, A, []); q2, _ = RK.review(t, {**A, "day": -4500.}, []); q3, _ = RK.review(t, {**A, "day": -5000.}, []); assert q1 > q2 > 0 and q3 == 0 and q2 * 5 <= 500
def test_wide_stop_is_refused(E):
    t = dict(mkt="EQ", sym="B", side=1, entry=100., stop=93., cost=.0036, turn=1e9, atrp=.02, sector="X", corr=lambda p: 0); assert RK.review(t, E.account(), [])[0] == 0 and RK.cap_stop(100., 93.) == 95.

# ---------- agent arena ----------
import arena as AR, library as LB
def arena(E):
    A = E.arena; f = E.S["feats"]["AAA"]; f["hh250"][-1] = 90.; A.feats = dict(AAA=f); A.bar = .1; E.s.set("arena_plan", dict(day="2026-12-24", for_="2026-12-28", x={k: ([dict(s="AAA", c=100., a=2., why="t")] if k in ("momentum", "break55") else []) for k in A.R})); return A
def aq(A, p, lo=None, prev=100., age=0): A.q = dict(AAA=dict(p=p, at=EN.time.time() - age, prev=prev, hi=max(p, prev), lo=lo or p, vol=1e6, o=p))
def test_agents_trade_their_own_accounts_within_limits(E):
    A = arena(E); aq(A, 100.); n = D.now(); A.morning(n, A.books()); P = A.P(); assert {p["agent"] for p in P} == {"momentum", "break55"} and not E.open() and E.account()["eq"] == EN.START
    for p in P: assert 0 < p["q"] * (p["e"] - p["stop"]) <= AR.RISK * AR.START and p["q"] * p["e"] <= AR.CAP * AR.START
    A.morning(n, A.books()); assert len(A.P()) == 2; A.chief(n, A.books()); assert sum(p["agent"] == "chief" for p in A.P()) == 1
def test_arena_stop_climbs_and_books_reconcile(E):
    A = arena(E); aq(A, 100.); A.morning(D.now(), A.books()); s0 = A.P()[0]["stop"]; aq(A, 118.); A.protect(True, False); p = A.P()[0]; assert p["stop"] > p["e"] > s0; aq(A, 110.); A.protect(True, False); assert A.P()[0]["stop"] == p["stop"]
    aq(A, p["stop"] - 1); A.protect(True, False); C = A.P("CLOSED"); assert not A.P() and all(c["pnl"] > 0 for c in C); B = A.books(); assert all(abs(B[k]["eq"] - AR.START - sum(c["pnl"] for c in C if c["agent"] == k)) < .01 for k in B)
def test_arena_day_limit_and_old_price(E):
    A = arena(E); aq(A, 100., age=2000); A.morning(D.now(), A.books()); assert not A.P(); aq(A, 100.); B = A.books(); B["momentum"]["day"] = -30001.; A.morning(D.now(), B); assert {p["agent"] for p in A.P()} == {"break55"}
def test_trade_with_less_than_one_risk_of_room_is_refused(E):
    A = arena(E); w = A.buy("ml", "EQ", "AAA", "AAA", 100., 95., 2., "t", A.books(), top=103.); assert "1:2" in w and not A.P(); assert A.buy("ml", "EQ", "AAA", "AAA", 100., 95., 2., "t", A.books(), top=112.) is None
def test_spread_loss_is_bounded(E, monkeypatch):
    E.train.put(["opt", "fno"], dict(trial=True), "x")
    A = arena(E); A.fo = dict(L=dict(NIFTY=65)); e = dt.date(2027, 1, 5); S = 25500.; K = [S + 50 * i for i in range(-20, 21)]; px = lambda k: max(2., 180 * np.exp(-(k - S) / 260))
    monkeypatch.setattr(A, "chain", lambda s, x=None: dict(C={(k, c): dict(bid=px(k) * .99, ask=px(k) * 1.01) for k in K for c in (1, -1)}, S=S, e=e)); w = A.spread("opt", "NIFTY", 1, "t", A.books()); assert w is None; p = A.P()[0]; g = (p["legs"][1][2] - p["legs"][0][2] - p["e"]) * 65; assert p["ml"] <= 10000 and g >= 2 * p["ml"] * .95
def test_library_judges_and_never_runs(tmp_path):
    s = {}; b = LB.Library(str(tmp_path), s.get, s.__setitem__, lambda *a: None); assert len(b.A["verse"]) == 5080; r = LB.judge(dict(l="crew", n="x/y", d="trading agent, guaranteed profit", u="https://github.com/x/y", c="MIT", s=9999, t="2026-12-20")); assert r["q"] == 0 and not r["ok"]; g = LB.judge(dict(l="crew", n="x/z", d="stock backtest agent", u="https://github.com/x/z", c="MIT", s=900, t="2026-12-20"), dt.date(2026, 12, 24)); assert g["ok"] and "Backtesting" in g["p"]
    u = b.search("trading", ok=True)["rows"][0]["u"]; b.pick(u, True); assert u in s["lib_ok"]; src = open(LB.__file__).read(); assert not any(w in src for w in ("subprocess", "exec(", "eval(", "importlib", "os.system"))
def test_a2a_needs_agreement_and_respects_veto(E):
    A = arena(E); E.clock.go(minutes=20); aq(A, 100.); x = dict(s="AAA", k="momentum", n="M", all=["M"], px=100., st=95., a=2., vr=2., rs=90, sc=9., sp=5., room=None, line=[1, 2]); A.hot = [x]; A.a2a(D.now(), A.books()); T = E.s.get("arena_a2a"); assert T[0]["st"] == "completed" and [p["agent"] for p in A.P()] == ["a2a"]
    A.hot = [{**x, "k": "nr7", "room": .5}]; A.a2a(D.now(), A.books()); assert E.s.get("arena_a2a")[0]["st"] == "rejected" and len(A.P()) == 1

# ---------- agents from outside projects ----------
import guests as GU
def walkdata(seed, n=700): rng = np.random.default_rng(seed); c = 100 * np.exp(np.cumsum(rng.normal(.0008, .02, n))); return np.r_[c[0], c[:-1]], c * 1.012, c * .988, c, rng.lognormal(12, .6, n), rng.uniform(0, 1, n)
def test_outside_agents_never_see_the_future():
    hits = 0
    for seed in range(6):
        *x, rs = walkdata(seed); f = Q.features(*x); A = GU.debate(f, rs), GU.ichimoku(f); hits += sum(int((a > 0).sum()) for a in A)
        for t in (400, 523, 650): g = Q.features(*(a[:t] for a in x)); B = GU.debate(g, rs[:t]), GU.ichimoku(g); assert all((a[:t] == b).all() for a, b in zip(A, B))
    assert hits > 20
def test_outside_agents_match_the_tested_code():
    import importlib.util as iu; p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "agents_2026-12-24", "methods.py"); s = iu.spec_from_file_location("methods", p); m = iu.module_from_spec(s); s.loader.exec_module(m)
    for seed in range(6): *x, rs = walkdata(seed); f = Q.features(*x); assert (GU.debate(f, rs) == m.debate(f, rs)[0]).all() and (GU.ichimoku(f) == m.ichimoku(f)).all()
def test_outside_agents_plan_trade_and_stay_out_of_other_agents(E):
    A = E.arena; F = {}; n = 700
    for q in range(40): *x, rs = walkdata(q); f = Q.features(*x); f["ix"] = np.arange(n); F[f"S{q}"] = f
    class H: names = list(F); days = [dt.date(2024, 1, 1) + dt.timedelta(i) for i in range(n)]
    S = dict(feats=F, RS=np.stack([walkdata(q)[-1] for q in range(40)]), U=np.ones((40, n), bool), rows=[], bar=.1, q80=.05); R = GU.rows(S, H); assert {r["k"] for r in R} == set(GU.NAMES) and all(r["score"] < -80 and r["why"] for r in R)
    A.gu = R; A.replay(S, H); T = {x["k"]: x for x in E.s.get("arena_test")["rows"]}; assert set(T) == set(GU.NAMES) and all(x["n"] > 0 for x in T.values())
    A = arena(E); x = E.s.get("arena_plan"); x["x"] = {k: ([dict(s="AAA", c=100., a=2., why="t")] if k == "debate" else []) for k in A.R}; E.s.set("arena_plan", x); aq(A, 100.); A.morning(D.now(), A.books()); P = A.P(); assert [p["agent"] for p in P] == ["debate"] and P[0]["q"] * (P[0]["e"] - P[0]["stop"]) <= AR.RISK * AR.START; A.chief(D.now(), A.books()); assert not any(p["agent"] == "chief" for p in A.P())
def test_new_agents_are_not_followed_on_old_results(E): B = E.arena.books(); assert B["debate"]["rank"] < 0 and "debate" not in E.arena.best(B) and len(GU.AUDIT) == 18 and all(0 <= r[2] < 4 for r in GU.AUDIT)
