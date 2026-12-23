import datetime as dt, os, sys, tempfile
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MM_DATA", tempfile.mkdtemp()); os.environ["MM_LOOP"] = "0"
import app as A, market as mk, pivot as vcp, world as wd, json, time
from engine import Refuse
E, S, V = A.E, A.S, A.E.hub.pivot
def path(*P):
    """Closes through the given points: (bars, price)."""
    c = [P[0][1]]
    for n, p in P[1:]: c += list(np.linspace(c[-1], p, n + 1)[1:])
    return np.array(c)
def share(tail, day=dt.date(2026, 12, 23)):
    c = np.r_[path((0, 50), (330, 200)), tail]; n = len(c); d0 = day.toordinal(); v = np.full(n, 1e6); v[-8:] = 3e5
    return np.c_[np.arange(d0 - n + 1, d0 + 1), c, c * 1.004, c * .996, c, v]
GOOD = share(path((0, 199), (8, 160), (8, 192), (6, 172), (6, 190), (5, 182), (4, 188.5)))
def test_contractions_and_pivot():
    r = vcp.judge(GOOD); b = r["b"]; assert b["n"] >= 3 and [round(x) for x in b["depth"][:3]] == [21, 11, 5] and abs(b["pivot"] - 190 * 1.004) < .01 and b["dry"] < .5
    T, P = vcp.verdict(r, .9); assert all(k for _, k in T + P); assert not all(k for _, k in vcp.verdict(r, .5)[0])   # weaker than the others: no
def test_falling_share_fails():
    r = vcp.judge(share(path((0, 199), (60, 120)))); assert not all(k for _, k in vcp.verdict(r, .9)[0])
def test_unadjusted_split_and_thin_share_skipped():
    X = GOOD.copy(); X[:200, 1:5] *= 2; assert not vcp.judge(X)["ok"]; X = GOOD.copy(); X[:, 5] = 100; assert not vcp.judge(X)["ok"]
def fill(up):
    """600 other shares, `up` of them above their 50-day average."""
    V.new = {}; V.add("GOOD.NS", GOOD)
    a, b = vcp.judge(share(path((0, 199), (40, 150), (30, 170)))), vcp.judge(share(path((0, 199), (60, 120)))); assert a["up"] and not b["up"]
    for i in range(600): V.new[f"X{i}.NS"] = dict((a if i < up else b), ok=False, st=a["st"] - .5)
    V.finish("2026-12-23")
def eq(): return dict(id=1, strategy="scan_break", symbol="X", qty=1, ref=100., stop=95., risk=5., atr=2., inst=json.dumps(dict(kind="EQ", key="NSE_EQ:1", tick=.05, lot=1, name="X", scan=dict(all=True, new=.2, hit={"2": 40}, wall=None, level=99, tier=1))))
def test_market_gate(monkeypatch):
    monkeypatch.setattr(mk, "last_done", lambda n=None: dt.date(2026, 12, 23)); S.set("kill", False); S.set("safe", False); S.set("mode", "paper")
    V.sum = None; assert "नापी नहीं" in V.why()
    fill(180); assert "GOOD.NS" in V.R and "30%" in V.why()
    with pytest.raises(Refuse, match="शेयर नहीं खरीदा"): E.guard(eq(), "paper")
    fill(400); assert V.why() is None
    try: E.guard(eq(), "paper")
    except Refuse as e: assert "शेयर नहीं खरीदा" not in str(e)
    monkeypatch.setattr(mk, "last_done", lambda n=None: dt.date(2026, 12, 30)); assert V.why()   # an old measurement does not count
def test_paper_trade(monkeypatch):
    n = dt.datetime(2026, 12, 24, 11, 0, tzinfo=mk.IST); monkeypatch.setattr(mk, "now", lambda: n); S.set("lab", None); S.set("kill", False); fill(400); p = V.R["GOOD.NS"]["pivot"]; q = dict(px=p - 1, hi=p - 1, lo=p - 2, at=n.timestamp())
    monkeypatch.setattr(wd, "spark", lambda s, *a: {"GOOD.NS": q}); monkeypatch.setattr(vcp, "daily", lambda s: [])
    V.live(n); assert not (S.get("lab") or dict(open=[]))["open"]
    q.update(px=p + 30, hi=p + 30); V.live(n); assert not (S.get("lab") or dict(open=[]))["open"]   # ran too far: never chased
    q.update(px=p + .3, hi=p + 30); V.live(n); L = S.get("lab")["open"]; assert len(L) == 1 and L[0]["kind"] == "VCP Pivot" and L[0]["stop"] == V.R["GOOD.NS"]["stop"] and L[0]["risk"] <= .005 * E.capital()
    V.live(n); assert len(S.get("lab")["open"]) == 1; S.set("lab", None); fill(100); V.live(n); assert not (S.get("lab") or dict(open=[]))["open"]   # weak market: nothing
def test_stop_climbs_as_tested(monkeypatch):
    monkeypatch.setattr(mk, "last_done", lambda n=None: dt.date(2026, 12, 30)); D = [dt.date(2026, 12, 1) + dt.timedelta(days=i) for i in range(30)]; lo = [100.] * 17 + [104, 106, 107, 103, 107, 109, 110, 112, 113, 114, 115, 116, 117]; S.set("lab", dict(done=[], open=[dict(s="G.NS", kind="VCP Pivot", d="2026-12-18", stop=98., e=101., R=3., risk=100, px=110.)]))
    monkeypatch.setattr(vcp, "daily", lambda s: [(d.isoformat(), l + 2, l, l + 1.5) for d, l in zip(D, lo)]); V.book(None); p = S.get("lab")["open"][0]; assert 101 < p["stop"] < 103; s = p["stop"]; V.book(None); assert S.get("lab")["open"][0]["stop"] == s; S.set("lab", None)
def test_page():
    assert set(V.view()) >= {"ready", "near", "why", "test", "book"} and len(vcp.TEST["rows"]) == 4
