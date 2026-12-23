"""Whole-market scanner: maths, gates, priority, sizing and the automatic exit. No network, no real money."""
import os, sys, math, random, datetime as dt, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_app import A, E, S, F, clock, clean, T0, tick, mk, st   # same fake broker
import pytest, scanner as sc
from features import Series
from fastapi.testclient import TestClient
S_ = E.sc
def series(sym="TITAN", n=320, seed=1, drift=.0):
    r = random.Random(seed); c = 100.; s = Series(sym, [], [], [], [], [], []); d = dt.date(2026, 12, 21); D = []
    while len(D) < n:
        if d.weekday() < 5: D.append(d)
        d -= dt.timedelta(days=1)
    for x in reversed(D):
        o = c * (1 + r.gauss(0, .004)); c = o * (1 + r.gauss(drift, .012)); s.dates.append(x); s.open.append(o); s.high.append(max(o, c) * 1.004); s.low.append(min(o, c) * .996); s.close.append(c); s.volume.append(1e6)
    return s
def ready(sym="TITAN", p=.47, level=100., stop=95., wall=None, px=101., room=99.):
    z = series(sym); b = sc.base(z); b["ser"] = z; S_.B[sym] = b
    x = dict(sym=sym, d=1, k=21, range="महीने", level=level, stop=stop, wall=wall, risk=5., room=room, gap=.2, atr=3., T=[110., 115., 125.], p=p, hit={2: 42, 3: 31, 4: 22, 5: 16}, lose=49, ev=.32, take=p >= sc.GATE and room >= 2, tier=sc.tier(p) if room >= 2 else 0, why=None)
    S_.rows[sym] = dict(sym=sym, name=sym, kind="S", close=99., day="2026-12-21", st=sc.structure(b), rs=50, vol=1.2, r80=[95, 105], r90=[92, 108], pats=b["pats"], sets=[x]); S_.day = mk.last_done(); return x
@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    S_.rows, S_.B, S_.live, S_.day, S_.breadth = {}, {}, {}, None, .5; S_.missing = []; S_.hold = None; S_._it = {}; S.set('scan_trust', dict(f=1, n=0)); S.set("mode", "paper"); S.set("auto_paper", True)
    monkeypatch.setattr(S_, "quotes", lambda syms: {s: [(clock[0].timestamp() - 60 * k, F.px) for k in (3, 2, 1, 0)] for s in syms})
def break_(px=101.):
    F.px = px; S_.step(clock[0]); S.x("UPDATE proposals SET expires=?", time.time() + 900)   # the test clock is not the real clock
    return S.q("SELECT * FROM proposals WHERE strategy='scan_break' ORDER BY id")

def test_probability_is_a_probability():
    b = sc.base(series()); X = dict(rs63=.5, rs250=.5, breadth=.5, m50=0., m200=0., mr=0., mv=.01)
    for x in sc.setups("TITAN", b, X):
        assert 0 < x["p"] < 1 and (x["d"] < 0 or x["hit"][2] >= x["hit"][3] >= x["hit"][5]) and x["d"] * (x["level"] - x["stop"]) > 0
def test_check_tool_moves_the_right_way():
    b = sc.base(series()); q = b["c"][-1]; near, far = sc.check(b, q, q * .96, q * 1.01, 10), sc.check(b, q, q * .96, q * 1.12, 10); short = sc.check(b, q, q * 1.04, q * .92, 10)
    assert near["win"] > 70 > 30 > far["win"] and near["ev"] < .1 and short["side"] == "बिकवाली" and all(abs(x["win"] + x["lose"] + x["none"] - 100) < .3 for x in (near, far, short))
    with pytest.raises(ValueError): sc.check(b, q, q * 1.02, q * 1.05, 10)
def test_break_becomes_a_paper_trade_by_itself():
    ready(); P = break_(); assert len(P) == 1 and P[0]["risk"] <= .005 * E.capital() * 1.01; tick(); t = S.q("SELECT * FROM trades")[0]; assert t["status"] == "open" and t["mode"] == "paper" and t["init_stop"] == 95
def test_no_trade_below_the_level_or_far_above():
    ready(); assert not break_(99.8); ready(); assert not break_(102.)
def test_no_room_means_no_trade():
    ready(room=1.4, wall=107.); assert not break_(); ready(wall=108., room=2.0); assert not break_(100.9)   # after charges and a higher fill the room is under 1:2
def test_weak_probability_means_no_trade(): ready(p=.33); assert not break_()
def test_best_probability_first_and_most_money():
    ready("TITAN", .39); ready("TCS", .47); ready("INFY", .43); P = break_(); assert [p["symbol"] for p in P] == ["TCS", "INFY", "TITAN"] and P[0]["qty"] > P[1]["qty"] > P[2]["qty"]
def test_at_most_five_a_day():
    for s in list(sc.UNI)[:8]: ready(s)
    assert len(break_()) == 5
def test_manager_holds_entries_on_bad_data():
    ready(); S_.missing = list(sc.UNI)[:60]; assert not break_() and "छूटे" in S_.hold; S_.missing = []; assert len(break_()) == 1 and S_.hold is None
def test_manager_drops_a_suspicious_price():
    ready(level=100.); S_.rows["TITAN"]["close"] = 200.; assert not break_() and S_.rows["TITAN"]["sets"] == []
def test_manager_cuts_money_when_forecasts_fail():
    ready(); S.set("scan_fc", []); S.set("scan_done", [dict(d="2026-12-01", p=.4, r=int(k % 5 == 0)) for k in range(50)]); S_.learn(); assert S_.trust() == .5; a = break_()[0]["qty"]; S.x("DELETE FROM proposals"); S.set("scan_trust", dict(f=1, n=0)); assert break_()[0]["qty"] > 1.8 * a
    S.set("scan_done", [dict(d="2026-12-01", p=.4, r=0) for k in range(50)]); S_.learn(); S.x("DELETE FROM proposals"); assert S_.trust() == 0 and not break_() and S_.hold
def test_forecasts_are_scored_from_real_bars():
    x = ready(); b = S_.B["TITAN"]["ser"]; i = len(b) - 3; L = b.high[i] - .01; S.set("scan_done", []); S.set("scan_fc", [dict(s="TITAN", d=b.dates[i-1].isoformat(), L=L, x=L - 1e-3 * L, A=99., p=.4)]); S_.learn(); assert len(S.get("scan_done")) == 1
def test_index_warns_before_the_break():
    ready(); b = sc.base(series()); b["A"] = 87.; S_.B["^NSEI"] = b; n = clock[0].replace(hour=11); u = 87 / 75 ** .5; z = [(0, 100 + (k % 2) * u) for k in range(14)] + [(0, 100.), (0, 100 + .3 * u), (0, 100 + .7 * u)]; S_._iq = {"^NSEI": z}; S_.index_talk(n); assert "बनने जा रहा है" in S.q("SELECT text FROM audit ORDER BY id DESC LIMIT 1")[0]["text"]
def test_plan_names_a_strategy_for_each_phase():
    for ph in st.PHASE: S.set("market", dict(phase=ph, vix_rank=.7, side="mid", squeeze=ph == "still", rsi=50, vix=14)); p = S_.plan(); assert p["phase"] and p["opts"] and p["say"]
def test_newest_candle_weighs_most():
    f = [[100, 101, 99, 100]] * 40; up, old = sc.newest(f[:-1] + [[100, 103, 100, 103]]), sc.newest(f[:-6] + [[100, 103, 100, 103]] + f[-5:]); assert up["score"] > 5 * abs(old["score"]) and up["push"] == "ऊपर" and up["size"] >= old["size"] and up["lo"] < up["px"] < up["hi"]
def test_candles_are_built_from_ticks(monkeypatch):
    import livefeed as lf; f = lf.LiveFeed({}); f.tape["IDX_I:13"] = [(100.0 + k, 50. + k) for k in range(20)]; c = f.candles("IDX_I:13", 5); assert c[0] == [50, 54, 50, 54] and c[-1] == [65, 69, 65, 69] and len(c) == 4 and len(f.candles("IDX_I:13", 15)) == 2
def test_all_time_frames(monkeypatch):
    def ch(s, rng, itv):
        step = {"1m": 60, "5m": 300, "1h": 3600, "1d": 86400, "1mo": 86400 * 31}[itv]; base_ = dt.datetime(2026, 12, 1, 9, 15, tzinfo=mk.IST).timestamp(); T = [base_ - step * k for k in range(400)][::-1] if step >= 86400 else [base_ + 86400 * d + step * k for d in range(20) for k in range(int(22500 // step))]; v = [100 + k * .1 for k in range(len(T))]; return dict(timestamp=T, indicators=dict(quote=[dict(open=v, high=[x + 1 for x in v], low=[x - 1 for x in v], close=[x + .5 for x in v])]))
    monkeypatch.setattr(mk, "_chart", ch); S_.load_frames(); r = S_.frames(); n = [x["tf"] for x in r["rows"]]; assert n == [f"{k} सेकंड" for k in (5, 10, 15, 30, 45)] + [f"{k} मिनट" for k in (1, 2, 3, 5, 10, 15, 30, 45)] + [f"{k} घंटा" for k in (1, 2, 3, 6, 12)] + ["1 दिन", "1 हफ़्ता", "1 महीना", "1 साल"]
    assert not r["rows"][0]["ok"] and all(x["ok"] and x["trend"] == 1 for x in r["rows"][5:]) and all(p["k"] == 1 for p in r["parts"])
def test_never_live():
    ready(); p = break_()[0]
    with pytest.raises(Exception, match="परीक्षण"): E.guard(p, "live")
def test_failed_breakout_is_cut_the_same_day():
    ready(); break_(); tick(); clock[0] = T0.replace(hour=15, minute=11); F.px = 98.8; F.age = 0; E.quotes = {}; E.dhan._q = 0; E.tick(); t = S.q("SELECT * FROM trades")[0]; assert t["status"] == "closed" and t["exit_reason"] == "नुकसान शुरू होते ही काटा"
def test_stop_cuts_at_once():
    ready(); break_(); tick(); F.px = 94.; tick(); t = S.q("SELECT * FROM trades")[0]; assert t["status"] == "closed" and t["exit_reason"] == "नुकसान शुरू होते ही काटा"
def test_stop_only_rises_with_new_daily_zones():
    ready(); break_(); tick(); s = series(); i = len(s) - 8
    for j in range(8): s.dates[i + j] = dt.datetime.now(mk.IST).date() + dt.timedelta(days=j)   # eight sessions after entry, a swing low in the middle
    s.low[-8:] = [101, 100.5, 101, 99, 101.5, 102, 103, 104]; s.close[-1] = 105.; s.ind["atr"] = [3.] * len(s); E.bars["TITAN"] = s; o = mk.last_done; mk.last_done = lambda *a: s.dates[-1]
    try: E.trail()
    finally: mk.last_done = o
    assert S.q("SELECT stop FROM trades")[0]["stop"] == pytest.approx(98.25, abs=.11)
def client():
    c = TestClient(A.app); S.x("INSERT INTO sessions VALUES(?,?)", A.sha("k" * 40), time.time() + 99); c.cookies.set("mm", "k" * 40); return c
def test_pages_and_ai_key_is_hidden():
    ready(); break_(); c = client(); j = c.get("/api/scan").json(); assert j["n"] == 1 and j["up"][0]["sym"] == "TITAN" and c.get("/api/state").status_code == 200; h = {"X-MM": "1"}
    assert TestClient(A.app).get("/api/scan").status_code == 401 and c.post("/api/ai", json=dict(q="x"), headers=h).status_code == 409
    assert c.post("/api/ai", json=dict(key="K" * 39), headers=h).status_code == 200 and "K" * 39 not in json.dumps(S.get("ai_key")) + c.get("/api/scan").text
    q = S_.B["TITAN"]["c"][-1]; assert c.post("/api/check", json=dict(sym="TITAN", price=q, stop=q * .97, target=q * 1.06), headers=h).json()["rr"] == pytest.approx(2, abs=.01) and c.post("/api/check", json=dict(sym="TITAN", price=q, stop=q * 1.5, target="x"), headers=h).status_code == 400
def test_every_named_setup_has_a_measured_result():
    import patterns, numpy as np
    assert set(sc.PN) == set(sc.PT) and all(v["n"] > 1000 for v in sc.PT.values()); n = 300; c = np.full(n, 100.); o = c + .2; h, l = c + 1, c - 1
    o[-2], c[-2], o[-1], c[-1], h[-1] = 101, 100, 99.9, 102.5, 102.6; f = patterns.find(patterns.ctx(o, h, l, c, np.full(n, 2.), c, c, c), n - 1); assert ("engulf", 1) in f and ("engulf", -1) not in f
def test_option_chain_reading():
    E._oc = {k: {t: dict(oi=1000 + (5000 if (k == 25200 and t == "ce") or (k == 24800 and t == "pe") else 0), previous_oi=900, implied_volatility=12, last_price=80, greeks=dict(delta=.5 if t == "ce" else -.5, gamma=.001, theta=-9, vega=8)) for t in ("ce", "pe")} for k in range(24500, 25550, 50)}; E.radar = dict(spot=25010.)
    c = S_.chain(); E._oc = E.radar = None; assert c["call_wall"] == 25200 and c["put_wall"] == 24800 and c["pcr"] == 1 and c["atm"] == 25000

# ---- faults found in the full check of 22 Dec 2026
def test_capital_change_is_not_a_loss():
    E.day_pnl("paper"); assert client().post("/api/set", json=dict(k="capital", v=500000), headers={"X-MM": "1"}).status_code == 200 and abs(E.day_pnl("paper")) < 1 and not E.limit_hit("paper")
def test_sensex_lot(): assert [st.lot("SENSEX", "2026-12-31"), st.lot("SENSEX", "2027-01-07"), st.lot("NIFTY", "2027-01-05")] == [20, 25, 65]
def test_bad_json_is_refused(): assert client().post("/api/set", content="", headers={"X-MM": "1"}).status_code == 400
