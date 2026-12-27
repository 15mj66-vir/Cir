import datetime as dt, json, os, sys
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
    s.add("^NSEI", 5, t0); s.add("^NSEI", 5, t0 + 86400 * .5); s.add("AAA.NS", 5, t0 + 900); assert len(s.t["^NSEI"]) == 300          # old, outside the session, another name
    T, o, h, l, c, v = s.bars("^NSEI", 15); assert len(T) == 40 and T[1] - T[0] == 15 and (h >= np.maximum(o, c)).all() and (l <= np.minimum(o, c)).all() and o[0] == 100
    s.save(); assert SC.Secs(E, str(tmp_path)).bars("^NSEI", 5)[0] == s.bars("^NSEI", 5)[0]
    E.secs = s; monkeypatch.setattr(D, "nse_open", lambda n=None: True); r = E.chartx.get("NIFTY", "5s"); json.dumps(r); assert r["tf"] == "5s" and len(r["bars"]) > 100
    with pytest.raises(ValueError): E.chartx.get("SENSEX", "15s")
def test_new_minute_and_long_frames(E, monkeypatch):
    t0 = int(dt.datetime(2026, 12, 24, 9, 15, tzinfo=D.IST).timestamp()); asked = []
    def ch(y, rng="5d", itv="1d"): m = int(itv[:-1]); asked.append(m); n = 375 // m; T = [t0 - 86400 * d + 60 * m * i for d in (6, 3, 2, 1, 0) for i in range(n)]; c = list(100. + np.sin(np.arange(len(T)) / 9)); return dict(timestamp=T, indicators=dict(quote=[dict(open=c, high=[x + .1 for x in c], low=[x - .1 for x in c], close=c, volume=[1] * len(T))]))
    monkeypatch.setattr(D, "chart", ch); g = lambda tf: E.chartx.get("NIFTY", tf)["bars"]; a, b, c = g("1"), g("2"), g("30"); assert asked == [1, 1, 15] and b[1][0] - b[0][0] == 120 and c[1][0] - c[0][0] == 1800 and len(c) == 65
    monkeypatch.setattr(D, "daily", lambda y, r="2y": ([dt.date(2008, 1, 1) + dt.timedelta(i) for i in range(6900)], *[100 + np.arange(6900.)] * 4, np.ones(6900), {})); r = E.chartx.get("NIFTY", "12M"); assert len(r["bars"]) == 19 and "19 candle" in r["words"][0][1] and len(g("6M")) == 38 and len(g("3M")) == 76
