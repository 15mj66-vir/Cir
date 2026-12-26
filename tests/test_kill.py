"""The owner's Kill Switch is one switch for every team: 26 Dec 2026."""
import datetime as dt
import numpy as np, pytest
from test_iat import E, Clock, arena, aq, buy, spin
from test_ten import load, put, breakout
import data as D, engine as EN
STOP, ALL = dict(paused=True), dict(paused=True, emergency=True)
def chain(A, monkeypatch):
    A.E.train.put(["opt", "fno"], dict(trial=True), "x"); A.fo = dict(L=dict(NIFTY=65)); S = 25500.; K = [S + 50 * i for i in range(-20, 21)]; px = lambda k: max(2., 180 * np.exp(-(k - S) / 260))
    monkeypatch.setattr(A, "chain", lambda s, x=None: dict(C={(k, c): dict(bid=px(k) * .99, ask=px(k) * 1.01) for k in K for c in (1, -1)}, S=S, e=dt.date(2027, 1, 5)))
@pytest.mark.parametrize("c", [STOP, ALL])
def test_ten_year_team_buys_nothing(E, c):
    load(E, breakout()); E.ten.evening(); put(E, E.s.get("ten_plan")["rows"][0]["c"]); E.setc(**c); E.ten.tick(D.now()); assert not E.ten.P()
    E.setc(paused=False, emergency=False); E.ten.tick(D.now()); assert len(E.ten.P()) == 1
def test_ten_year_team_is_closed_by_the_second_button_only(E):
    load(E, breakout()); E.ten.evening(); put(E, E.s.get("ten_plan")["rows"][0]["c"]); E.ten.tick(D.now()); E.setc(**STOP); E.ten.tick(D.now()); assert len(E.ten.P()) == 1
    E.setc(**ALL); E.ten.tick(D.now()); assert not E.ten.P() and E.ten.P("CLOSED")[0]["xw"].startswith("आपात")
@pytest.mark.parametrize("c", [STOP, ALL])
def test_no_agent_buys_in_any_market(E, monkeypatch, c):
    A = arena(E); chain(A, monkeypatch); aq(A, 100.); E.setc(**c, est_ok=True); A.morning(D.now(), A.books())
    for k in A.R:
        for m in ("EQ", "COM"): assert A.buy(k, m, "GC=F" if m == "COM" else "AAA", "x", 100., 95., 2., "t", A.books())
        assert "Kill Switch" in A.spread(k, "NIFTY", 1, "t", A.books())
    r = dict(s="GC=F", n="Gold", kind="M", a=2.); w = E.both.enter(r, dict(d=1, st="x", k="x", g="g")); assert not w[0]
    monkeypatch.setattr(E.Q, "real", lambda s: True); assert "Kill Switch" in E.both.enter(r, dict(d=1, st="x", k="x", g="g"))[1]
    assert "Kill Switch" in E.both.enter(dict(s="AAA", n="AAA", kind="F"), dict(d=1, st="x", k="x", g="g"))[1] and "Kill Switch" in E.shield.gate("AAA", 1, 2000., 2000., E.both.book()) and "Kill Switch" in E.deal.take("NIFTY", "cbh")[1] and "Kill Switch" in E.hedge.A.halted()
    assert not A.P() and not E.s.pos("MAIN", "OPEN")
def test_first_button_keeps_agents_trades_and_second_closes_them(E):
    A = arena(E); aq(A, 100.); A.morning(D.now(), A.books()); n = len(A.P()); assert n
    E.s.addpos(dict(agent="both", mkt="COM", sym="GC=F", label="Gold", side=-1, e=100., q=10., stop=104., s0=104., best=100., n=0, atr=2., px=100., fee=0., day="2026-12-28", last=None, at=1, why="", mar=.1, unit="g", src=None, r0=40.), "ARENA", "OPEN")
    A.quote = lambda p: dict(p=100., lo=100., hi=100., at=EN.time.time()); E.setc(**STOP); A.protect(True, True); assert len(A.P()) == n + 1
    E.setc(**ALL); A.protect(True, True); assert not A.P() and all(p["xw"].startswith("आपात") for p in A.P("CLOSED"))
def test_second_button_closes_option_trades_as_soon_as_a_price_comes(E, monkeypatch):
    A = arena(E); chain(A, monkeypatch); assert A.spread("opt", "NIFTY", 1, "t", A.books()) is None; E.setc(**ALL); good = A.chain
    monkeypatch.setattr(A, "chain", lambda s, x=None: 1 / 0); A.option(D.now(), A.books()); assert len(A.P()) == 1
    monkeypatch.setattr(A, "chain", good); A.option(D.now(), A.books()); assert A.P("CLOSED")[0]["xw"].startswith("आपात") and not A.P()
def test_the_switch_survives_a_restart(tmp_path):
    e = EN.Engine(str(tmp_path), live=False); e.setc(**ALL); f = EN.Engine(str(tmp_path), live=False); assert f.killed() and f.emergency() and f.halted()
def test_the_whole_loop_obeys(E, monkeypatch):
    A = arena(E); aq(A, 100.); E.setc(**ALL); monkeypatch.setattr(A, "hunt", lambda *a: 1 / 0); monkeypatch.setattr(A, "option", lambda *a: None); monkeypatch.setattr(A, "pull", lambda *a, **k: None, raising=False); A.tick(); assert not A.P()
