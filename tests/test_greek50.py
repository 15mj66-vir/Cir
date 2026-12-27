import datetime as dt, json, types
import numpy as np, pytest
import greek50 as G, index50 as X, data as D
from test_index50 import falling, sessions, engine as eng, Clock
def desk(monkeypatch, S, **k):
    I, now = eng(monkeypatch, S, **k); I.E.i50 = I; g = G.Greeks(I.E); I.expiry = lambda s, d: dt.date(2026, 12, 28)
    f = I.chain
    def chain(a, n, age=10): u, C, e, t = f(a, n, age); I.ch[a] = (u, C, dt.date(2026, 12, 28), t); return I.ch[a]
    I.chain = chain; return g, I, now
def run(g, I, now, a, b):
    for m in range(a, b): now.n = Clock(m).n; [I.S.__setitem__(s, I.minutes(s, now.n)) for s in X.IDX]; g.tick(now.n)
    return g.s.p
def test_theta_sells_with_the_move_and_knows_its_loss(monkeypatch):
    g, I, now = desk(monkeypatch, falling()); P = [p for p in run(g, I, now, 5, 375) if p["algo"] == "theta" and p["sym"] == "NIFTY"]; assert not g.E.err, g.E.err; assert len(P) == 1; p = P[0]; L = p["legs"]
    assert p["side"] < 0 and [l["cp"] for l in L] == [1, 1] and L[0]["b"] == -1 and L[1]["K"] - L[0]["K"] == 100 and p["status"] == "CLOSED" and p["xw"].startswith("3:15") and p["pnl"] > 0 and 0 < p["ml"] < 5000 and p["pnl"] >= -p["ml"] - 400
    assert abs(g.eq() - 1e6 - sum(q["pnl"] for q in g.real("CLOSED"))) < 1e-6; json.dumps(g.view(), default=float)
def test_watched_algos_touch_no_account(monkeypatch):
    S = sessions(seed=4); g, I, now = desk(monkeypatch, S, strad=.5); g.turn("theta", False); P = run(g, I, now, 35, 375); assert not g.E.err, g.E.err; assert P and all(p["watch"] for p in P) and g.eq() == 1e6 and all(p["status"] == "CLOSED" for p in P)
    assert len({(p["algo"], p["sym"]) for p in P}) == len(P)          # once a day in each index
    assert not [w for w in g.s.words if "लिया" in w or "बंद," in w]
def test_not_on_other_days_and_not_when_stopped(monkeypatch):
    g, I, now = desk(monkeypatch, falling()); I.expiry = lambda s, d: dt.date(2026, 12, 29); assert not [p for p in run(g, I, now, 5, 300) if p["algo"] in ("theta", "gamma", "theta_side")]
    g, I, now = desk(monkeypatch, falling()); g.s.set("greek_off", True); assert not [p for p in run(g, I, now, 5, 300) if p["algo"] == "theta"]
    g, I, now = desk(monkeypatch, falling()); I.chain = lambda *a, **k: (_ for _ in ()).throw(ValueError("x")); assert not run(g, I, now, 5, 300)
def test_ways_out_and_places(monkeypatch):
    assert G.done("trail", 5, 40, 100) and not G.done("trail", 30, 40, 100) and G.done("trail", -26, 0, 100) and G.done("s30t60", 61, 61, 100) and G.done("s30", -31, 0, 100) and not G.done("end", -90, 0, 100)
    k = X.Book(*X.bars(sessions())); r = dict(prem="dear", lim=.5, mk="any"); assert G.fits(k, r, .4 * k.adr) and G.fits(k, r, .6 * k.adr) is None and G.fits(k, dict(prem="cheap", lim=.5, mk="any"), .6 * k.adr)
def test_a_lost_price_ends_at_the_index(monkeypatch):
    g, I, now = desk(monkeypatch, falling()); m = 5
    while not g.P(): run(g, I, now, m, m + 1); m += 1
    I.chain = lambda *a, **k: (_ for _ in ()).throw(ValueError("x")); P = run(g, I, now, m, 370); assert P and all(p["status"] == "CLOSED" and "index से" in p["xw"] for p in P)
def test_his_switches():
    s = {}; g = object.__new__(G.Greeks); g.s = types.SimpleNamespace(get=s.get, set=s.__setitem__, log=lambda *a: None); assert g.on("theta") and not g.on("gamma"); g.turn("gamma", True); assert g.on("gamma") and g.on("theta")
    with pytest.raises(ValueError): g.turn("x", True)
def test_it_can_send_no_order(): t = open(G.__file__).read(); assert ".place" not in t and "import real" not in t
from test_iat import E          # noqa
def test_the_screen(E): v = E.greek.view(); json.dumps(v); assert [r["k"] for r in v["rows"] if r["on"]] == ["theta"] and E.greek.health()["on"] == ["theta"]
