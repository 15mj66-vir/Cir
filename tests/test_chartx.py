import datetime as dt, json, os, sys, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import chartx as X, data as D
from test_iat import E, Clock
def path(P, n=12, w=.3):
    """Straight legs through the given prices, as candles."""
    c = np.concatenate([np.linspace(a, b, n, endpoint=False) for a, b in zip(P, P[1:])] + [[P[-1]]]); o = np.r_[c[0], c[:-1]]; return o, np.maximum(o, c) + w, np.minimum(o, c) - w, c, np.full(len(c), 1e6)
def rd(P, **k): q = path(P, **k); T = [(dt.date(2023, 1, 2) + dt.timedelta(i)).isoformat() for i in range(len(q[0]))]; return X.read(T, *q, "D", "T")
def test_rising_structure_and_its_end():
    r = rd([100, 110, 105, 118, 112, 126, 120, 134]); assert r["trend"] == 1 and [s["n"] for s in r["sw"]][-3:] == ["HH", "HL", "HH"] or [s["n"] for s in r["sw"]][-2:] == ["HH", "HL"]; assert r["ev"][-1]["n"] == "BOS" and r["ev"][-1]["s"] == 1
    r = rd([100, 110, 105, 118, 112, 126, 120, 134, 116]); assert r["trend"] == -1 and r["ev"][-1]["n"] == "CHoCH" and r["ev"][-1]["s"] == -1 and r["ev"][-1]["p"] < 121; json.dumps(r)
def test_structure_uses_only_confirmed_turns():
    o, h, l, c, v = path([100, 110, 105, 118, 112, 126, 120, 134, 116]); a = np.full(len(c), .8); S = X.swings(h, l, a); assert all(t > i for i, _, _, t in S); L, E_, tr = X.structure(S, c)
    for m in (40, 60, 80): q = X.structure(X.swings(h[:m], l[:m], a[:m]), c[:m])[1]; assert q == [e for e in E_ if e["i"] < m]
def test_double_top_and_levels():
    r = rd([100, 120, 110, 120, 113, 116]); assert any(w[0] == "Double top" for w in r["words"]); assert any(abs(x["p"] - 120.3) < .5 and x["n"] == 2 for x in r["hi"])
def test_squeeze_has_its_box_and_what_followed():
    g = np.random.default_rng(0); c = np.r_[100 + np.cumsum(g.normal(0, 1, 260)), np.zeros(0)]; c = np.r_[c, c[-1] + np.tile([.1, -.1], 20), c[-1] + np.arange(1, 26) * 1.]; o = np.r_[c[0], c[:-1]]; h, l = np.maximum(o, c) + .1, np.minimum(o, c) - .1; a = np.full(len(c), 1.); m, k = X.squeeze(o, h, l, c, a); e = X.episodes(h, l, c, m, k)[-1]; assert 262 < e["a"] < 300 and e["s"] == 1 and e["high"] and e["d5"] > 0 and e["w"] < 4
def test_weeks_and_quarter_hours():
    T = [(dt.date(2026, 12, 21) + dt.timedelta(i)).isoformat() for i in range(5)] + ["2026-12-28"]; x = np.arange(6.) + 1; g = X.grow(T, x, x + 1, x - 1, x, x, "W"); assert g[0] == [T[0], T[5]] and g[2][0] == 6 and g[5][0] == 15
def test_only_known_names(E):
    with pytest.raises(ValueError): E.chartx.get("../etc", "D")
    with pytest.raises(ValueError): E.chartx.get("NOSUCH", "D")
import secs as SC
def test_half_years_and_years():
    T = ["2025-01-10", "2025-06-30", "2025-07-01", "2025-12-31", "2026-01-02"]; x = np.arange(5.) + 1; f = lambda k: X.grow(T, x, x + 1, x - 1, x, x, k); assert f("6M")[0] == [T[0], T[2], T[4]] and f("12M")[0] == [T[0], T[4]] and f("3M")[0] == [T[0], T[1], T[2], T[3], T[4]] and f("12M")[2][0] == 5 and f("12M")[4][0] == 4
def test_seconds_are_built_from_live_prices_and_survive_a_restart(tmp_path, E, monkeypatch):
    t0 = dt.datetime(2026, 12, 28, 10, 0, tzinfo=D.IST).timestamp(); s = SC.Secs(E, str(tmp_path)); [s.add("^NSEI", 100 + i % 7, t0 + 2 * i) for i in range(300)]
    s.add("^NSEI", 5, t0 + 86400 * .5); s.add("AAA.NS", 5, t0 + 900); assert len(s.series("^NSEI")[0]) == 300 and not len(s.series("AAA.NS")[0])          # outside the session, another name
    T, o, h, l, c, v = s.bars("^NSEI", 15); assert len(T) == 40 and T[1] - T[0] == 15 and (h >= np.maximum(o, c)).all() and (l <= np.minimum(o, c)).all() and o[0] == 100
    a = s.bars("^NSEI", 5); s.save(); s.add("^NSEI", 101, t0 + 600); assert len(s.bars("^NSEI", 5)[0]) == len(a[0]) + 1; b = SC.Secs(E, str(tmp_path)).bars("^NSEI", 5); assert b[0] == a[0] and all((x == y).all() for x, y in zip(a[1:], b[1:]))
    E.secs = s; monkeypatch.setattr(D, "nse_open", lambda n=None: True); r = E.chartx.get("NIFTY", "5s"); json.dumps(r); assert r["tf"] == "5s" and len(r["bars"]) > 100
    with pytest.raises(ValueError): E.chartx.get("SENSEX", "15s")
def test_the_store_stays_small(tmp_path, monkeypatch):
    now = [dt.datetime(2026, 12, 21, 10, 0, tzinfo=D.IST)]; monkeypatch.setattr(D, "now", lambda: now[0]); s = SC.Store(str(tmp_path / "a"), 1e6)
    for d in range(5): t = now[0].timestamp() + 86400 * d; [s.put("AAA.NS", t + i, 100. + d, 1) for i in range(50)]; s.flush()
    assert len(s.days()) == SC.DAYS + 1 and len(s.read("AAA.NS")[0]) == 200 and (np.diff(s.read("AAA.NS")[0]) > 0).all() and len(s.read("AAA.NS", 60)[0]) == 60
    c = SC.Store(str(tmp_path / "b"), 1000)
    for d in range(3): t = now[0].timestamp() + 86400 * d; [c.put("AAA.NS", t + i, 1., 1) for i in range(50)]; c.flush()
    assert len(c.days()) == 1 and c.mb() * 1e6 <= 1000; [c.put("AAA.NS", t + 60 + i, 1., 1) for i in range(50)]; c.flush(); assert c.full and sum(c.use.values()) == 600          # today alone at the ceiling: nothing more is written
    z = SC.Store(str(tmp_path / "c"), 1e9, 1e18); z.put("A", now[0].timestamp() + 1, 1.); z.flush(); assert z.full and not z.days()          # the room of the app's own records is not touched
def test_new_minute_and_long_frames(E, monkeypatch):
    t0 = int(dt.datetime(2026, 12, 24, 9, 15, tzinfo=D.IST).timestamp()); asked = []
    def ch(y, rng="5d", itv="1d"): m = int(itv[:-1]); asked.append(m); n = 375 // m; T = [t0 - 86400 * d + 60 * m * i for d in (6, 3, 2, 1, 0) for i in range(n)]; c = list(100. + np.sin(np.arange(len(T)) / 9)); return dict(timestamp=T, indicators=dict(quote=[dict(open=c, high=[x + .1 for x in c], low=[x - .1 for x in c], close=c, volume=[1] * len(T))]))
    monkeypatch.setattr(D, "chart", ch); g = lambda tf: E.chartx.get("NIFTY", tf)["bars"]; a, b, c = g("1"), g("2"), g("30"); assert asked == [1, 1, 15] and b[1][0] - b[0][0] == 120 and c[1][0] - c[0][0] == 1800 and len(c) == 65
    monkeypatch.setattr(D, "daily", lambda y, r="2y": ([dt.date(2008, 1, 1) + dt.timedelta(i) for i in range(6900)], *[100 + np.arange(6900.)] * 4, np.ones(6900), {})); r = E.chartx.get("NIFTY", "12M"); assert len(r["bars"]) == 19 and "19 candle" in r["words"][0][1] and len(g("6M")) == 38 and len(g("3M")) == 76
import struct, types
def pk(i, p, s=0): return struct.pack("<BHBIfI", 2, 16, s, i, p, 1)
class Wire:
    """Dhan's feed as its own library describes it."""
    def __init__(self, M): self.M = list(M); self.sent = []
    def __call__(self, url, **k): self.url = url; return self
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def send(self, x): self.sent.append(json.loads(x))
    def recv(self, timeout=None):
        if not self.M: raise TimeoutError
        return self.M.pop(0)
def test_the_live_feed_gives_every_tick(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "nse_open", lambda n=None: True); E = types.SimpleNamespace(dn=types.SimpleNamespace(k=dict(tok="a+b", cid="1"), on=lambda: True)); s = SC.Secs(E, str(tmp_path))
    w = Wire([pk(13, 24000.35), "x", pk(13, 24001.1) + pk(51, 80000.5), pk(13, 5., 1), struct.pack("<BHBIfI", 6, 16, 0, 13, 23000., 0), pk(13, 24000.9), b"\x02"])
    with pytest.raises(TimeoutError): s.feed(w)
    P = lambda y: list(s.series(y)[1]); assert P("^NSEI") == [24000.35, 24001.1, 24000.9] and P("^BSESN") == [80000.5] and w.sent[0]["RequestCode"] == 15 and {x["SecurityId"] for x in w.sent[0]["InstrumentList"]} == {"13", "51", "25", "27"} and "a%2Bb" in w.url
    s.asked("^NSEI", 1.); assert len(P("^NSEI")) == 3; s.live = 0; s.asked("^NSEI", 24002.); assert len(P("^NSEI")) == 4          # asked prices only while the feed is silent
    T, o, h, l, c, v = s.ticks("^NSEI"); assert len(set(T)) == 4 and list(c) == [24000.35, 24001.1, 24000.9, 24002.] and list(o[1:]) == list(c[:-1])
    with pytest.raises(ConnectionError, match="token"): s.feed(Wire([struct.pack("<BHBIH", 50, 10, 0, 0, 807)]))
    assert "a+b" not in json.dumps(s.health())
def qt(i, p, q, v, s=1): return struct.pack("<BHBIfHIfIIIffff", 4, 50, s, i, p, q, 1, p, v, 5, 5, p, p, p, p)
def test_every_share_has_its_ticks(tmp_path, E, monkeypatch):
    monkeypatch.setattr(D, "nse_open", lambda n=None: True); E.H.names = ["AAA", "BBB", "NOID"]; E.dn = types.SimpleNamespace(k=dict(tok="t", cid="1"), on=lambda: True, master=lambda: None, ids=dict(AAA=7, BBB=8, CCC=9)); E.arena.fo = dict(L=dict(BBB=100)); s = E.secs = SC.Secs(E, str(tmp_path))
    w = Wire([qt(7, 100.5, 10, 1000), qt(7, 100.5, 10, 1000) + qt(8, 50., 5, 5), qt(7, 101., 20, 1060), qt(9, 1., 1, 1), qt(7, 102., 1, 1061, 0)])
    with pytest.raises(TimeoutError): s.sfeed(w)
    assert w.sent[0]["RequestCode"] == 17 and [x["SecurityId"] for x in w.sent[0]["InstrumentList"]] == ["8", "7"] and w.sent[0]["InstrumentList"][0]["ExchangeSegment"] == "NSE_EQ"          # F&O first, only known names
    t, p, v = s.series("AAA.NS"); assert list(p) == [100.5, 101.] and list(v) == [10, 60] and len(s.series("BBB.NS")[0]) == 1; s.save(); assert os.path.exists(tmp_path / "ticks" / D.now().date().isoformat() / "BBB.NS") and not os.path.exists(tmp_path / "ticks" / D.now().date().isoformat() / "AAA.NS")
    with pytest.raises(ValueError, match="1 मिनट"): E.chartx.get("AAA", "T")
    [s.trade("AAA.NS", 100 + i % 5, 1, 2000 + 3 * i) for i in range(200)]; r = E.chartx.get("AAA", "T"); json.dumps(r, allow_nan=False); assert len(r["bars"]) == 202 and r["bars"][-1][5] == 3 and E.chartx.name("BBB") == "BBB"
def test_tick_and_one_second_charts(tmp_path, E, monkeypatch):
    t0 = dt.datetime(2026, 12, 28, 10, 0, tzinfo=D.IST).timestamp(); s = E.secs = SC.Secs(E, str(tmp_path)); g = np.random.default_rng(3); P = 24000 + np.cumsum(g.normal(0, .6, 6000)); [s.add("^NSEI", round(float(p), 2), t0 + .4 * i) for i, p in enumerate(P)]; monkeypatch.setattr(D, "nse_open", lambda n=None: True)
    r = E.chartx.get("NIFTY", "T"); b = r["bars"]; assert len(b) == 700 and all(y[0] > x[0] for x, y in zip(b, b[1:])) and b[-1][4] == round(float(P[-1]), 2); r = E.chartx.get("NIFTY", "1s")["bars"]; assert r[1][0] - r[0][0] == 1 and r[1][1] == r[0][4]
    [s.add("^BSESN", 80000., t0 + i) for i in range(200)]; json.dumps(E.chartx.get("SENSEX", "T"), allow_nan=False)          # a price that does not move

def test_a_chart_opens_while_the_market_is_closed(E, monkeypatch):
    """From iat-59 to iat-63 no chart opened outside market hours unless it had been read before (a condition without its brackets); every test had the market open."""
    n = [0]; g = np.random.default_rng(1); c = 25000 + np.cumsum(g.normal(0, 90, 400)); d = [dt.date(2025, 6, 2) + dt.timedelta(i) for i in range(400)]; o = np.r_[c[0], c[:-1]]
    monkeypatch.setattr(D, "nse_open", lambda n=None: False); monkeypatch.setattr(D, "daily", lambda *a: n.__setitem__(0, n[0] + 1) or (d, o, np.maximum(o, c) + 20, np.minimum(o, c) - 20, c, np.full(400, 1e6), {})); E.chartx.c.clear()
    r = E.chartx.get("NIFTY", "D"); assert len(r["bars"]) == 400 and E.chartx.get("NIFTY", "D") is r and n[0] == 1; E.chartx.c[("NIFTY", "D")] = (time.time() - 1000, r); assert E.chartx.get("NIFTY", "D") is not r and n[0] == 2
