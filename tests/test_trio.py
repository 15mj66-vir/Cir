import datetime as dt, sys, os
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import trio as TR, data as D, quant as Q
from test_iat import E, Clock
from test_ten import load, put
def strong(n=330, fall=3):
    """A year of steady rise, then a few falling days: a dip in a strong share."""
    c = 100 * np.cumprod(1 + .004 + .012 * np.sin(np.arange(n) * 1.7)); 
    for i in range(1, fall + 1): c[-i] = c[-fall - 1] * (1 - .012 * (fall + 1 - i))
    o = np.r_[c[0], c[:-1]]; return np.array([o, np.maximum(o, c) * 1.004, np.minimum(o, c) * .996, c, np.full(n, 4e6), c * 4e6])
def nifty(E, up=True): c = 20000 * np.cumprod(np.full(330, 1.001 if up else .999)); E.nf = dict(Q.features(c, c * 1.002, c * .998, c, np.ones(330)))
def ready(E, up=True, **k): load(E, strong(**k)); nifty(E, up); E.trio.evening(); return E.s.get("trio_plan")
def test_a_dip_in_a_strong_share_is_found_once():
    X = strong(); r = TR.look(*X); assert "DIP" in r["k"] and r["mom"] > .5
    f = [bool(TR.look(*X[:, :len(X[0]) - i])["k"]) for i in range(3)]; assert sum(f) <= 1 or not f[0]          # not taken again within five sessions
    assert TR.look(*X[:, -200:]) is None; Y = X.copy(); Y[5] = 1e6; assert TR.look(*Y) is None
def test_market_doors():
    u = np.cumprod(np.full(300, 1.001)); assert TR.mood(u) == (True, True) and TR.mood(u[::-1]) == (False, False)
def test_buys_only_in_its_market_with_5000_at_risk(E):
    p = ready(E, False); assert not p["up"] and not [r for r in p["rows"] if "DIP" in r["k"]]
    E.s.set("trio_plan", None); p = ready(E); assert p["rows"][0]["s"] == "AAA" and p["for_"] == D.now().date().isoformat(); put(E, p["rows"][0]["c"]); E.trio.tick(D.now()); O = E.trio.P(); assert len(O) == 1 and not E.ten.P() and O[0]["r0"] <= 5000 and O[0]["e"] * O[0]["q"] <= .101 * 1e6
    put(E, O[0]["stop"] - 1); E.trio.tick(D.now()); C = E.trio.P("CLOSED"); assert len(C) == 1 and C[0]["pnl"] < 0; v = E.trio.view(); assert v["by"][0]["c"] == 1 and v["mood"][0]["ok"] and E.trio.health()["closed"] == 1
def test_stops_for_the_day_after_one_and_a_half_percent(E):
    p = ready(E); put(E, p["rows"][0]["c"]); E.s.set("trio_plan", dict(p, eq=1e6 * 1.02)); E.trio.tick(D.now()); assert not E.trio.P()
@pytest.mark.parametrize("c", [dict(paused=True), dict(paused=True, emergency=True)])
def test_kill_switch(E, c):
    p = ready(E); put(E, p["rows"][0]["c"]); E.setc(**c); E.trio.tick(D.now()); assert not E.trio.P(); E.setc(paused=False, emergency=False); E.s.set("trio_off", True); E.trio.tick(D.now()); assert not E.trio.P()
def test_colleagues_see_it(E):
    import council as CO
    p = ready(E); put(E, p["rows"][0]["c"]); E.trio.tick(D.now()); assert ("तीन जोड़ियों वाली टीम", "AAA", 1) in CO.held(E) and CO.why(E, "AAA", -1)
