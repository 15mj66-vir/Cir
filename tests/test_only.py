"""The owner, 27 Dec 2026: only NIFTY 50 and SENSEX. Every road to a new trade, one after another."""
import council as CO, data as D
from test_iat import E, arena, aq
from test_ten import load, put, breakout
from test_kill import chain
O = dict(only=["NIFTY", "SENSEX"])
def test_the_word_itself(E):
    assert E.outside("AAA") is None; E.setc(**O); assert E.outside("NIFTY") is None and E.outside("SENSEX") is None and all("सिर्फ़ NIFTY 50 और SENSEX" in E.outside(s) for s in ("AAA", "BANKNIFTY", "FINNIFTY", "GC=F")); assert "आदेश" in CO.why(E, "AAA", 1)
def test_share_team_buys_nothing_and_keeps_what_it_has(E):
    load(E, breakout()); E.ten.evening(); put(E, E.s.get("ten_plan")["rows"][0]["c"]); E.setc(**O); E.ten.tick(D.now()); assert not E.ten.P()
    E.setc(only=None); E.ten.tick(D.now()); assert len(E.ten.P()) == 1; E.setc(**O); E.ten.tick(D.now()); assert len(E.ten.P()) == 1
def test_agents_buy_no_share_and_no_commodity_but_the_index(E, monkeypatch):
    A = arena(E); chain(A, monkeypatch); aq(A, 100.); E.setc(**O, est_ok=True); A.morning(D.now(), A.books()); assert not A.P()
    monkeypatch.setattr(E.Q, "real", lambda s: True); c = dict(d=1, st="x", k="x", g="g"); assert E.both.enter(dict(s="GC=F", n="Gold", kind="M", a=2.), c)[0] is None and "आदेश" in E.both.enter(dict(s="AAA", n="AAA", kind="F"), c)[1]
    assert A.spread("opt", "NIFTY", 1, "t", A.books()) is None and [p["sym"] for p in A.P()] == ["NIFTY"]
def test_main_account_and_hedge_desk(E):
    E.setc(**O); assert not E.submit("k", dict(mkt="EQ", sym="AAA", side=1, entry=100., stop=97., cost=.0036), "AAA", "momentum", "x", 1, None, 2.) and not E.s.pos("MAIN", "OPENING")
    for a in (True, False): r = E.hedge.take("BANKNIFTY", "x", a); assert r[0] is False and "आदेश" in r[1]
