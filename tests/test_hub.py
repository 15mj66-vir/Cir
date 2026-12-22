"""World, news, all shares, options, technical analysis, repair and the Paper test book. No network."""
import os, sys, math, json, time, datetime as dt, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_app import A, E, S, clock, clean, mk
import numpy as np, pytest, ta, world as wd, every as ev, options as op, hub, quant as Q
from fastapi.testclient import TestClient
H = E.hub
def walk(n=400, seed=3, drift=.0005):
    r = np.random.default_rng(seed); c = 100 * np.exp(np.cumsum(r.normal(drift, .012, n))); o = np.r_[100, c[:-1]] * (1 + r.normal(0, .003, n)); return o, np.maximum(o, c) * 1.004, np.minimum(o, c) * .996, c, r.uniform(1e6, 2e6, n)
def test_indicators():
    o, h, l, c, v = walk(); T = ta.tools(o, h, l, c, v); assert len(T) >= 28 and all(len(x[2]) == 400 and set(np.unique(x[2][~np.isnan(x[2].astype(float))])) <= {-1, 0, 1} for x in T.values())
    assert T["sma20"][3][-1] == pytest.approx(c[-20:].mean()); d = np.diff(c); assert 0 <= T["rsi"][3][-1] <= 100
    up = np.linspace(100, 200, 400); r = ta.read(up, up + 1, up - 1, up + .5, np.ones(400)); assert r["score"] > .5 and "ऊपर" in r["word"]; r2 = ta.read(up[::-1], up[::-1] + 1, up[::-1] - 1, up[::-1] - .5, np.ones(400)); assert r2["score"] < -.5; json.dumps(r)
def test_no_future_in_indicators():
    """Cutting the later bars off must not change what an earlier bar said."""
    o, h, l, c, v = walk(); A_ = ta.tools(o, h, l, c, v); B = ta.tools(o[:350], h[:350], l[:350], c[:350], v[:350])
    for k in A_: assert np.array_equal(np.nan_to_num(A_[k][2][300:350]), np.nan_to_num(B[k][2][300:350])), k
def rows(c, first=20000): return np.array([(first + 719163 + i, x, x * 1.01, x * .99, x, 5e6) for i, x in enumerate(c)], float)
def test_lifetime_high_low(monkeypatch):
    up = np.linspace(100, 200, 300); X = rows(up); last = int(X[-1][0]) - 719163; monkeypatch.setitem(ev.ALL, "AAA.NS", ["Aaa", "EQ", "1", 150., 15000, 20., 10000, 9000, 199., last - 20]); r = ev.row("AAA.NS", X); assert r["g"].startswith("ath") and r["hi"] == pytest.approx(202, abs=.1) and r["lo"] == 20 and r["liquid"]; json.dumps(r)
    c = np.r_[np.linspace(200, 100, 260), np.linspace(100, 118, 40)]; monkeypatch.setitem(ev.ALL, "BBB.BO", ["Bbb", "B", "2", 400., 15000, 120., 16000, 9000, 110., last - 20]); r = ev.row("BBB.BO", rows(c)); assert r["g"].startswith("low") and r["lo"] == pytest.approx(99, abs=.1) and r["ex"] == "BSE"
    monkeypatch.setitem(ev.ALL, "CCC.NS", ["Ccc", "EQ", "3", 1510., 15000, 200., 10000, 9000, 1990., last - 20]); r = ev.row("CCC.NS", X); assert r["hi"] == pytest.approx(202, abs=1) and r["lo"] == pytest.approx(20, abs=.5)   # 10:1 split after the list was made
def test_official_bar_and_split():
    X = rows(np.linspace(100, 200, 50)); d = dt.date.fromordinal(int(X[-1][0]) + 1); Y = ev.fill(X, ((210, 215, 205, 212, 9e6), 200.), d); assert len(Y) == 51 and Y[-1][4] == 212 and Y[0][4] == 100
    Z = ev.fill(X, ((21, 21.5, 20.5, 21.2, 9e7), 20.), d); assert Z[-2][4] == pytest.approx(20) and ev.fill(X, None, d) is X
def test_news():
    x = '<rss><item><title><![CDATA[Infosys shares surge as profit jumps]]></title><link>https://a.b/c</link><pubDate>Tue, 22 Dec 2026 10:00:00 +0530</pubDate></item><item><title>SEBI probe into fraud at Titan &amp; Co</title><link>https://a.b/d</link><pubDate>Tue, 22 Dec 2026 09:00:00 +0530</pubDate></item><item><title>x</title><link>javascript:alert(1)</link><pubDate>Tue, 22 Dec 2026 09:00:00 +0530</pubDate></item></rss>'
    assert "javascript" not in str(wd.parse(x, "t")); t = time.time(); I = [dict(t="Infosys shares surge as profit jumps", u="https://a.b/c", at=t - 60, src="t"), dict(t="SEBI probe into fraud at Titan", u="https://a.b/d", at=t - 3600, src="t"), dict(t="Coforge falls on weak results", u="https://a.b/e", at=t - 90000, src="t")]
    n = wd.score(I, t); d = {s["s"]: s for s in n["stocks"]}; assert d["INFY"]["v"] > .9 and d["TITAN"]["bad"] and abs(d["COFORGE"]["v"]) < .1; H.world.news = n; assert H.world.bad("TITAN") and not H.world.bad("INFY"); H.world.news = None
    assert not wd.NAMES["BANKINDIA"].search("HDFC Bank shares slip") and wd.NAMES["BANKINDIA"].search("Bank of India raises rates") and not wd.NAMES["COALINDIA"].search("coal prices rise")
def fake_world(us=.02):
    k = dt.date(2026, 12, 22).toordinal() - 719163; W = {s: [(k - 1, 100., 101., 99., 100., 1), (k, 100., 101., 99., 100., 1)] for s in wd.W}
    for s in ("^GSPC", "^IXIC", "^GDAXI", "^FTSE", "^STOXX50E"): W[s][-1] = (k, 100, 103, 99, 100 * (1 + us), 1)
    return W
def test_forecast_uses_last_night():
    n = dt.datetime(2026, 12, 23, 7, 0, tzinfo=mk.IST); w = H.world; w.q = {}; w.D = fake_world(.02); a = w.forecast(n); assert a["day"] == "2026-12-23" and a["ready"] and not a["morn"] and a["rows"][0]["p"] > .3 and a["rows"][0]["up"] >= 80
    w.D = fake_world(-.02); b = w.forecast(n); assert b["rows"][0]["p"] < -.3 and b["rows"][0]["up"] <= 35; k = dt.date(2026, 12, 23).toordinal() - 719163
    w.D["^N225"].append((k, 97., 98., 96., 97., 1)); c = w.forecast(n); assert c["morn"]; w.D["^NSEI"].append((k, 500., 500., 500., 500., 1)); assert w.forecast(n)["rows"][0]["p"] == c["rows"][0]["p"]   # the day being predicted is never read
    assert w.forecast(dt.datetime(2026, 12, 23, 16, 0, tzinfo=mk.IST))["day"] == "2026-12-24"; w.D = {}
def desk(monkeypatch, S_=25000.):
    e = "2026-12-29"; C = {}; T = 7 / 365
    for k in range(23500, 26550, 50): C[float(k)] = {t: dict(p=round(max(.05, Q.price(S_, k, T, .12, t)), 2), oi=1000., ch=10., v=1.) for t in ("ce", "pe")}
    D = H.desk; D.cache = {}; D.day = dt.date(2026, 12, 22); D.F = {"NIFTY": [dict(e=e, px=25010, prev=24900, oi=100, ch=10, vol=1, lot=65, S=S_)]}; D.O = {"NIFTY": {e: C}}; monkeypatch.setattr(op, "nse", lambda *a, **k: 1 / 0); return D
def test_chain_from_closing_file(monkeypatch):
    c = desk(monkeypatch).chain("NIFTY"); assert c["atm"] == 25000 and c["pcr"] == 1 and c["iv"] == pytest.approx(12, abs=.3) and c["lo"] < 25000 < c["hi"] and "बंद भाव" in c["src"]; r = next(r for r in c["rows"] if r["k"] == 25000); assert .5 < r["ce"]["d"] < .6 and r["ce"]["th"] < 0; json.dumps(c)
    with pytest.raises(ValueError): H.desk.chain("NOPE")
def test_strategies_add_up(monkeypatch):
    D = desk(monkeypatch)
    for m in ("up", "down", "side", "big"):
        for x in D.build("NIFTY", None, m)["list"]:
            y = [p for _, p in x["curve"]]
            if x["loss"] is not None: assert min(y) >= -x["loss"] - 1 and x["loss"] > 0
            if x["gain"] is not None: assert max(y) <= x["gain"] + x["fee"] + 1
            if x["ok"]: assert x["gain"] is None or x["gain"] >= 1.99 * x["loss"]
            assert 0 <= x["pop"] <= 100
    x = D.build("NIFTY", None, "up", [(-1, 25000., "ce")])["list"][0]; assert x["loss"] is None and not x["ok"]   # a naked sale never passes
def test_futures_buildup(monkeypatch): D = desk(monkeypatch); f = D.futures(); assert f["n"]["lb"] == 1 and f["rows"]["lb"][0]["s"] == "NIFTY"
def test_doctor_retries_repairs_and_reports():
    k = dict(n=0)
    def f():
        k["n"] += 1
        if k["n"] <= 3: raise RuntimeError("x")
    H.H["T"] = dict(ok=None, bad=0, next=0, err=None, fixed=0, told=False); S.set("fixes", []); wd._ns = "old"
    for _ in range(3): H.run_one(("T", f, 60, 60, 0))
    assert H.H["T"]["bad"] == 3 and wd._ns is None and H.H["T"]["next"] > time.time() + 100; H.run_one(("T", f, 60, 60, 0)); assert H.H["T"]["bad"] == 0 and S.get("fixes")[-1]["what"] == "T"; del H.H["T"]; json.dumps(H.health())
def test_backup(): H.care(); assert H.db["ok"] and H.db["n"] >= 1
def test_paper_book(monkeypatch):
    S.set("lab", None); H.every.R = {}; r = dict(s="GC=F", n="Gold", g="com", lv=100., stop=95., t2=110.1, room=99., take=True, odds=wd.BR["com"]); H.world.rows = {"GC=F": r}; now = [clock[0]]; T = [time.time()]
    def px(p): H.world.q = {"GC=F": dict(px=p, at=time.time(), prev=99, hi=p, lo=p)}; H.book(); return S.get("lab")
    monkeypatch.setattr(H, "trail", lambda p: True); n0 = S.one("SELECT COUNT(*) c FROM trades")["c"]; assert not px(99.)["open"]; b = px(100.5)["open"]; assert len(b) == 1 and b[0]["risk"] <= .005 * E.capital() + 1; assert len(px(101.)["open"]) == 1
    b = px(94.); assert not b["open"] and b["done"][0]["r"] < -1 and b["done"][0]["pnl"] < 0; assert not px(101.)["open"]   # no re-entry for ten days
    assert S.one("SELECT COUNT(*) c FROM trades")["c"] == n0; S.set("lab", None); H.world.q = {}; H.world.rows = {}
def test_new_pages_need_login_and_answer(monkeypatch):
    c = TestClient(A.app)
    for u in ("hub/world", "hub/shares", "hub/futures", "hub/doctor", "find?q=tata", "ta?s=NIFTY", "chain?s=NIFTY"): assert c.get("/api/" + u).status_code == 401, u
    assert c.post("/api/strategy", json={}, headers={"X-MM": "1"}).status_code == 401; assert H.find("tata st")[0]["s"] == "TATASTEEL.NS"; json.dumps(H.world.view()); json.dumps(H.every.view())
def test_event_guard(monkeypatch):
    """A result due or a USFDA objection stops a new purchase; it never touches an open trade."""
    w = H.world; n = dt.datetime(2026, 12, 22, 10, 0, tzinfo=mk.IST); clock[0] = n
    try:
        w.events = [dict(s="TCS", d="2026-12-23", n="TCS", what="Financial Results"), dict(s="INFY", d="2026-12-28", n="Infosys", what="Financial Results"), dict(s="WIPRO", d="2026-12-23", n="Wipro", what="Ex-date: Dividend")]
        assert "अगले सत्र" in w.bad("TCS") and not w.bad("INFY") and not w.bad("WIPRO")
        assert wd.fda_bad("Dadra facility receives Warning Letter from US FDA") and wd.fda_bad("the USFDA issued seven observations through the form 483")
        assert not wd.fda_bad("US FDA audit completed with zero observations") and not wd.fda_bad("Closure of US FDA Inspection with Zero 483 Observations") and not wd.fda_bad("USFDA approval for tablets") and not wd.fda_bad("Form 483 closed; EIR received from USFDA")
        A_ = [dict(an_dt="21-Dec-2026 17:00:00", desc="Updates", attchmntText="Unit I received a Warning Letter from US FDA")]
        monkeypatch.setattr(wd, "nse", lambda p, **k: A_ if k["symbol"] == "LUPIN" else [])
        w.usfda(); assert "USFDA" in w.bad("LUPIN") and not w.bad("CIPLA") and len(S.get("fda")) == 1; w.usfda(); assert len(S.get("fda")) == 1
        assert w.event("LUPIN", dt.datetime(2027, 2, 10, 10, 0, tzinfo=mk.IST)) is None
        def down(*a, **k): raise OSError
        monkeypatch.setattr(wd, "nse", down)
        with pytest.raises(RuntimeError): w.usfda()
        assert "USFDA" in w.bad("LUPIN")   # an outage never clears a known objection
    finally: w.events = None; S.set("fda", [])
