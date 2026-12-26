import sys, os
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import wave as W, ride as R, data as D
from test_iat import E, Clock
from test_ten import load, put
from test_trio import nifty
def burst(n=330, days=14, step=.02):
    """Quiet year, then a rise of two percent a day: a month-long momentum begins."""
    r = .0015 + .006 * np.sin(np.arange(n) * 1.7); r[-days:] = step; c = 100 * np.cumprod(1 + r); o = np.r_[c[0], c[:-1]]; return np.array([o, np.maximum(o, c) * 1.002, np.minimum(o, c) * .998, c, np.full(n, 4e6), c * 4e6])
def first():
    X = burst(); return next(X[:, :k] for k in range(310, 331) if W.look(*X[:, :k]))
def test_signal_is_the_tested_one_and_comes_once():
    X = burst(); c = X[3]; g = [k for k in range(300, 331) if W.look(*X[:, :k])]; assert len(g) == 1
    x = R.line(np.arange(len(c)) * 86400. + 1e9, *X[:4], day=1); r, u = R.change(x, 21); q = r / u; assert [k for k in range(300, 331) if q[k - 1] > 3 and q[k - 2] <= 3] == g
    Y = X[:, :g[0]].copy(); Y[5] = 1e6; assert W.look(*Y) is None
def ready(E, up=True): E.s.set("wave_off", False); X = first(); load(E, X); nifty(E, up); E.wave.evening(); return E.s.get("wave_plan")
def test_buys_and_holds_until_half_is_given_back(E):
    p = ready(E); assert p["up"] and p["rows"][0]["s"] == "AAA"; put(E, p["rows"][0]["c"]); E.wave.tick(D.now()); O = E.wave.P(); assert len(O) == 1 and O[0]["r0"] <= 5000 and O[0]["e"] * O[0]["q"] <= .101 * 1e6 and not E.trio.P()
    q = O[0]; s = q["stop"]; e = q["e"]; f = lambda x: E.wave.after(q, None, None, [x], 0); f(e * 1.5); assert not q["out"] and q["exit"] == pytest.approx(e * 1.25, rel=.01); f(e * 1.3); assert not q["out"]; f(e * 1.24); assert q["out"] and q["stop"] == s
    E.s.put(q); put(E, e * 1.24); E.wave.tick(D.now()); C = E.wave.P("CLOSED"); assert len(C) == 1 and C[0]["pnl"] > 0 and "momentum" in C[0]["xw"]; v = E.wave.view(); assert v["lesson"]["do"] and E.wave.health()["closed"] == 1
def test_first_limit_works_inside_the_day(E):
    p = ready(E); put(E, p["rows"][0]["c"]); E.wave.tick(D.now()); q = E.wave.P()[0]; put(E, q["stop"] - .5); E.wave.tick(D.now()); C = E.wave.P("CLOSED"); assert len(C) == 1 and -5500 < C[0]["pnl"] < 0
def test_waits_below_the_average_and_when_told(E):
    p = ready(E, False); assert not p["up"]; put(E, p["rows"][0]["c"]); E.wave.tick(D.now()); assert not E.wave.P()
    E.s.set("wave_plan", None); p = ready(E); put(E, p["rows"][0]["c"]); E.s.set("wave_off", True); E.wave.tick(D.now()); assert not E.wave.P(); E.s.set("wave_off", False); E.setc(paused=True); E.wave.tick(D.now()); assert not E.wave.P()
