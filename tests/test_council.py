import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import council as CO, arena as AR, data as D
from test_iat import E
def put(E, book, **k): return E.s.addpos(dict(sym="AAA", e=100., q=1, px=100., fee=0, day="2026-12-28", at=0, r0=1, **k), book, "OPEN")
def test_no_team_goes_against_another(E):
    assert CO.why(E, "AAA", 1) is None; put(E, "DAY", side=-1); assert "दिन वाली टीम" in CO.why(E, "AAA", 1) and CO.why(E, "AAA", -1) is None and CO.why(E, "BBB", 1) is None
    k = next(k for k in E.arena.R if k not in ("both", "chief")); E.cx.may = lambda *a: None; E.train.may = lambda *a, **z: None; w = E.arena.buy(k, "EQ", "AAA", "AAA", 100., 95., 2., "x", E.arena.books()); assert "ख़िलाफ़" in w; assert E.arena.buy(k, "EQ", "BBB", "BBB", 100., 95., 2., "x", E.arena.books()) is None
def test_the_table_shows_clash_and_agreement(E):
    put(E, "TEN"); put(E, "DAY", side=1); put(E, "MAIN", side=1, mkt="EQ"); v = CO.view(E); assert v["open"] == 3 and not v["clash"] and v["agree"][0]["s"] == "AAA" and len(v["agree"][0]["t"]) == 3
    put(E, "ARENA", agent="both", mkt="OPT", dir=-1); assert CO.health(E)["clash"] == ["AAA"]
def test_a_trade_without_direction_disturbs_nobody(E): put(E, "ARENA", agent="both", mkt="OPT", dir=0); assert CO.why(E, "AAA", 1) is None and CO.why(E, "AAA", -1) is None
