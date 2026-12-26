import datetime as dt, json, os, sys, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import premarket as PM, data as D
from test_iat import E
def rss(*T, at="Mon, 28 Dec 2026 02:00:00 GMT"): return "".join(f"<item><title><![CDATA[{t}]]></title><link>{u}</link><pubDate>{at}</pubDate></item>" for t, u in T)
def test_news_is_sorted_by_theme_and_old_or_odd_items_are_left_out(monkeypatch):
    monkeypatch.setattr(PM.time, "time", lambda: dt.datetime(2026, 12, 28, 3, tzinfo=dt.timezone.utc).timestamp()); now = PM.time.time(); X = PM.read_feed(rss(("Missile strike near Hormuz lifts crude", "https://a.b/c"), ("Fed signals rate cut", "javascript:x"), ("Cat wins prize", "https://a.b/d"), ("Ignore this", "https://a.b")), "S", 1, now - 86400, lambda t: "x" if "Ignore" in t else None)
    assert [x["th"] for x in X] == [["war", "oil"], ["fed"], []] and X[1]["u"] is None and X[0]["u"] and not PM.read_feed(rss(("Fed", ""), at="Mon, 21 Dec 2026 02:00:00 GMT"), "S", 1, now - 86400)
    assert PM.when("2026-12-26 17:12:19") and PM.when("26 Dec 2026 22:00:04 +0530") and PM.when("Sat, 26 Dec 2026 12:06:37 -0600") and PM.when("junk") is None
def test_a_theme_counts_only_when_its_own_market_moves():
    N = [dict(t="x", at=1, src="s", w=1, u=None, th=["war"], s=0)] * 3; f = lambda c: PM.themes(N, {"BZ=F": c})[0]["st"]; assert f(3.) == -1 and f(.2) == 0 and f(-3.) == 1 and PM.themes(N, {})[0]["st"] == 0 and PM.themes(N[:1], {}) == []
def test_levels_and_option_book():
    p = PM.pivots(110, 100, 105); assert p["p"] == 105 and p["r1"] == 110 and p["s1"] == 100 and p["bc"] <= p["tc"]
    R = {(float(k), x): (max(.5, (100 - k) * x) + 2, 100 + (900 if (k, x) in ((105, 1), (95, -1)) else 0), 5 if (k, x) in ((104, 1), (96, -1)) else 0) for k in range(90, 111) for x in (1, -1)}; b = PM.book(R, dt.date(2026, 12, 24), (100., 5)); assert b["cw"] == 105 and b["pw"] == 95 and b["ca"] == 104 and b["pa"] == 96 and b["pcr"] == 1 and b["atm"] == 100 and b["iv"] and PM.book({}, None, (100., 5)) is None
def series(n=900, seed=0, link=.5):
    """World closes, and a NIFTY whose opening follows America's last close."""
    r = np.random.default_rng(seed); t = np.arange(739000, 739000 + n); X = {}
    for i, y in enumerate((*PM.Gap.Y, "^NSEI")): m = r.normal(0, .01, n); c = 100 * np.exp(np.cumsum(m)); o = np.r_[c[0], c[:-1]] * np.exp(r.normal(0, .003, n)); X[y] = [t, o, np.maximum(o, c), np.minimum(o, c), c]
    s = X["^GSPC"][4]; c = np.zeros(n); o = np.zeros(n); c[0] = o[0] = 100
    for i in range(1, n): o[i] = c[i - 1] * (1 + link * ((s[i - 1] / s[i - 2] - 1) if i > 1 else 0) + r.normal(0, .001)); c[i] = o[i] * (1 + r.normal(0, .008))
    X["^NSEI"] = [t, o, np.maximum(o, c), np.minimum(o, c), c]; return X
def test_the_opening_is_learned_only_from_what_was_known():
    m = PM.Gap.fit(series()); assert m["hit"] > 85 and 40 < m["day"] < 60
    with pytest.raises(ValueError): PM.Gap.fit(series(link=0.))          # no link, no estimate
    X = series(); t = 739800; a = PM.Gap.row(X, t, t - 1); X["^GSPC"][4][t - 739000:] *= 2; X["^N225"][4][t - 739000:] *= 2; assert PM.Gap.row(X, t, t - 1) == a
@pytest.fixture
def P(E, monkeypatch):
    m = E.pm; past = [dict(n="NIFTY 50", d="2026-12-24", c=25000., h=25100., l=24900., w5=[24800., 25300.], piv=dict(p=25000., r1=25080., r2=25200., s1=24950., s2=24850., tc=1, bc=1, narrow=False), rng=[24800, 25200], comp=True, last=[])]
    for k, v in dict(world=[dict(g="अमेरिका", y="^GSPC", n="S&P 500", p=1., ch=1.2, at=time.time(), old=False)], model=dict(hit=86, nh=9, day=50, g=.4, x=[], n=9, err=.3), past=past, options=dict(d="2026-12-24", idx=[dict(s="NIFTY", cw=26000., pw=24500.)], exp=["NIFTY"]), futures=dict(idx=[dict(s="NIFTY", fut=25050., exp="2026-12-29")]), equity=dict(long=[], short=[]), events=dict(res=["TCS"], n=1, other=[]), auction=None).items(): monkeypatch.setattr(m, k, (lambda v: lambda *a: v)(v))
    monkeypatch.setattr(m, "commodity", lambda: []); monkeypatch.setattr(PM, "gather", lambda s: ([dict(t="Fed", at=1., src="BBC", w=1, u=None, th=["fed"], s=0)] * 2, ["RBI"])); monkeypatch.setattr(m, "gift", lambda: dict(p=25300.5, ch=.1, at=E.clock.t.timestamp(), exp="2026-12-29")); E.vix = 22.; return m
def clock(E, h, m): E.clock.t = dt.datetime(2026, 12, 28, h, m, tzinfo=D.IST)
def test_one_page_with_the_opening_and_the_plan(E, P):
    clock(E, 8, 0); r = P.build(); v = r["sum"]; assert r["day"] == "2026-12-28" and v["gift"] == 1.0 and v["by"] == "GIFT Nifty" and v["open"] == 25250 and v["word"] == "ऊपर"; assert "25,200" in v["plan"][0]["w"] and "24,850" in v["plan"][1]["w"]; w = " ".join(v["warn"]); assert all(x in w for x in ("expiry", "VIX", "TCS", "gap", "compression", "छुट्टी")); json.dumps(P.view(), default=float); assert "NIFTY ऊपर" in P.words(r)
def test_a_missing_source_is_named_and_the_rest_stays(E, P, monkeypatch):
    clock(E, 8, 0); P.build(); monkeypatch.setattr(P, "gift", lambda: 1 / 0); monkeypatch.setattr(P, "world", lambda: 1 / 0); r = P.build(); assert set(r["err"]) == {"GIFT Nifty", "दुनिया के बाज़ार"} and r["world"] and r["sum"]["lead"] is not None
    E.s.set("pm", None); r = P.build(); assert r["world"] is None and r["sum"]["by"] == "दुनिया के बाज़ार" and r["sum"]["lead"] == .4; P.words(r)
def test_the_morning_clock(E, P, monkeypatch):
    N = []; E.note = lambda t, b: N.append(t); go = lambda h, m: (clock(E, h, m), P.tick(D.now()), E.s.get("pm"))[2]
    a = go(7, 1)["at"]; assert go(7, 10)["at"] == a and go(7, 17)["at"] > a and not N; go(8, 31); go(8, 50); assert len(N) == 1; r = go(9, 11); assert r["final"] and len(N) == 2 and go(9, 13)["at"] == r["at"]
    monkeypatch.setattr(D, "chart", lambda *a: dict(timestamp=[E.clock.t.timestamp()], indicators=dict(quote=[dict(open=[25200.])]))); assert go(9, 30)["at"] == r["at"]; go(9, 40); s = E.s.get("pm_score"); assert len(s) == 1 and s[0]["real"] == .8 and s[0]["gift"] == 1.0 and P.view()["sg"] == dict(n=1, hit=100)
def test_it_cannot_trade(E, P):
    clock(E, 9, 0); P.build(); src = open(PM.__file__).read(); assert not any(E.s.pos(b, "OPEN") for b in ("MAIN", "ARENA", "TEN", "DAY", "OPT")) and "addpos" not in src and "submit" not in src and ".buy(" not in src and "setc" not in src
