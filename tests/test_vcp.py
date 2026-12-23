import datetime as dt, json, os, sys, tempfile, time
os.environ.setdefault("MM_LOOP", "0"); os.environ.setdefault("MM_DATA", tempfile.mkdtemp())
import numpy as np, pytest
import app as A, engine, every as ev, market as mk, vcp, world as wd
STRICT = vcp.Vcp.__dict__["strict"]
@pytest.fixture(autouse=True)
def on(monkeypatch, vcp_off): monkeypatch.setattr(vcp.Vcp, "strict", lambda self: True)
def shape(depths=(.20, .10, .04), vol=.6):
    """Long rise, then pullbacks of the given depths, each back to just under the last high."""
    c = list(np.linspace(100, 300, 400)); top = 300.
    for d in depths: c += list(np.linspace(top, top * (1 - d), 9))[1:] + list(np.linspace(top * (1 - d), top * .995, 9))[1:]; top *= .995
    c = np.array(c); n = len(c); v = np.full(n, 1e6); v[400:] = np.linspace(1e6, vol * 1e6, n - 400); d0 = dt.date(2026, 12, 23).toordinal() - n + 1
    return np.c_[np.arange(d0, d0 + n), c, c * 1.004, c * .996, c, v]
def test_reads_only_shrinking_pullbacks():
    r = vcp.read(shape()); assert r and len(r["w"]) == 3 and r["w"][0] > 2 * r["w"][2] and r["lv"] > r["px"]
    assert vcp.read(shape((.10, .10, .10))) is None      # same size every time: no contraction
    assert vcp.read(shape((.20,))) is None               # one pullback only
    assert vcp.read(shape((.45, .20, .05))) is None      # base too deep
    assert vcp.read(shape(vol=1.6)) is None              # volume not drying up
    x = shape(); x[:, 1:5] = x[::-1, 1:5]; assert vcp.read(x) is None   # falling share
def test_buys_only_with_volume_and_room():
    r = dict(lv=100., low=95., atr=2., hi=100., v50=1e6); f = lambda px=101., v=1.5e6, **k: vcp.judge({**r, **k}, px, v)
    assert f()["ok"] and f()["stop"] == round(101 * 1.0005 - 4, 2); assert not f(99.9)["ok"] and not f(102.5)["ok"] and not f(v=1.2e6)["ok"]
    assert not f(hi=106.)["ok"] and f(hi=112.)["ok"]      # 1:2 needs an open road
def test_no_share_without_vcp():
    E = A.E; p = dict(id=1, symbol="TITAN", strategy="scan_break", inst=json.dumps(dict(kind="EQ", scan={}))); E.s.set("kill", False); E.hub.vcp.L = {}
    with pytest.raises(engine.Refuse, match="VCP"): E.guard(p, "paper")
    x = dict(sym="TITAN"); E.sc.propose(x, 100., mk.now()); assert "VCP" in x["why"]
    E.hub.vcp.L = {"TITAN.NS": {}}
    with pytest.raises(Exception) as z: E.guard({**p, "ref": 100., "stop": 95., "qty": 1}, "paper")
    assert "VCP" not in str(z.value); E.hub.vcp.L = {}
def test_book_waits_for_the_last_minutes(monkeypatch):
    H = A.E.hub; V = H.vcp; n = lambda h, m: dt.datetime(2026, 12, 24, h, m, tzinfo=mk.IST); s = "TITAN.NS"; monkeypatch.setattr(V, "L", {s: dict(s=s, t="TITAN", rs=95, lv=100., low=95., atr=2., hi=100., v50=1e6, w=[20., 9., 4.], dry=60, px=99.)}); monkeypatch.setattr(V, "day", "2026-12-23")
    monkeypatch.setattr(mk, "is_open", lambda n=None: True); monkeypatch.setattr(mk, "last_done", lambda n=None: dt.date(2026, 12, 23)); monkeypatch.setattr(wd, "spark", lambda L: {s: dict(px=101., at=time.time())}); monkeypatch.setattr(H.world, "bad", lambda s: None); A.S.set("mode", "paper"); A.S.set("kill", False)
    vol = [2e6]; monkeypatch.setattr(mk, "_chart", lambda *a: dict(timestamp=[int(n(15, 5).timestamp())], indicators=dict(quote=[dict(close=[101.], volume=[vol[0]])]))); B = dict(open=[], done=[])
    H.vcp_book(B, n(11, 0), {}); assert not B["open"] and "3:05" in V.now[s]["say"]
    vol[0] = 1e6; H.vcp_book(B, n(15, 6), {}); assert not B["open"] and "volume" in V.now[s]["say"]
    vol[0] = 2e6; H.vcp_book(B, n(15, 7), {}); p = B["open"][0]; assert p["kind"] == "VCP" and p["risk"] <= .0025 * A.E.capital() and abs(p["e"] - p["stop"] - 4) < .02
    H.vcp_book(B, n(15, 8), {}); assert len(B["open"]) == 1
    H.vcp_book(B, n(15, 9), {s: dict(px=110., at=time.time())}); assert p["stop"] == 106.; H.vcp_book(B, n(15, 10), {s: dict(px=107., at=time.time())}); assert p["stop"] == 106.
def test_ranks_and_keeps_the_strongest(monkeypatch):
    V = A.E.hub.vcp; day = "2026-12-23"; X = shape(); V.add("AAA.NS", X); V.add("BBB.BO", X); t = int(X[-1][0]); assert set(V.rs) == {"AAA.NS"} and "AAA.NS" in V.new
    for i in range(400): V.rs[f"X{i}.NS"] = (.5 + i / 1000, t)
    V.finish(day); assert V.has("AAA") and V.day == day and V.view()["list"][0]["rs"] >= 85
    V.add("AAA.NS", X)
    for i in range(400): V.rs[f"X{i}.NS"] = (9. + i, t)
    V.finish(day); assert not V.has("AAA")
def test_on_by_default(): assert STRICT(A.E.hub.vcp) is True
