import json, time
import numpy as np, pytest
import council, room as R, store
rng = np.random.default_rng(5)
def rise(n=420, g=.004, s=.008): c = 100 * np.cumprod(1 + g * .5 + rng.normal(0, s, n)); o = np.r_[c[0], c[:-1]]; return o, np.maximum(o, c) * 1.004, np.minimum(o, c) * .996, c, rng.uniform(1e5, 2e5, n)
class O: pass
def good(n=420):
    f = {k: np.full(n, v) for k, v in dict(c=130., e20=120., e50=110., e200=100.).items()}; C = np.tile(np.linspace(80, 120, n), (60, 1)); return f, dict(C=C, U=np.ones((60, n), bool), RS=np.full((60, n), .9), breadth=np.linspace(.4, .8, n))
def monkey(E): E.nf, E.S = good()
def eng(tmp, B):
    E = O(); E.s = store.Store(str(tmp)); E.H = O(); E.H.names = list(B); E.H.days = ["2026-12-24"]; E.H.bars = lambda s: (np.arange(len(B[s][0])), *B[s]); E.comf = {}; E.arena = O(); E.arena.R = {}; E.arena.fo = {}; E.event = lambda s: None; E.pm = O(); E.pm.health = lambda: dict(lead=.3); monkey(E); E.told = []; E.note = lambda a, b: E.told.append((a, b)); E.room = R.Room(E); E.s.room = E.room.stamp; return E
def test_every_agent_speaks_and_words_match_votes():
    x = R.facts(*rise()); v = R.votes(x); w = R.words(x); assert set(v) == set(w) == set(R.AG) == set(R.W) and all(z in (-1, 0, 1) for z in v.values()) and v["tr"] == 1 and v["wk"] == 1; json.dumps(x)
    o, h, l, c, _ = rise(g=-.004); y = R.votes(R.facts(o, h, l, c, np.zeros(420))); assert y["tr"] == -1 and y["wk"] == -1 and y["vo"] == 0
def test_only_finished_candles_count():
    B = rise(); a = R.facts(*[q[:300] for q in B]); b = R.facts(*[q[:300].copy() for q in B]); assert a == b and R.facts(*[q[:301] for q in B])["px"] != a["px"]
def test_decision_uses_learned_weights_for_buying_and_counts_for_falling():
    x = R.facts(*rise()); ok, w, A, p = R.judge(x, 1, "move"); assert p == pytest.approx(R.BASE + sum(R.W[k][1 - v] for k, v in R.votes(x).items()), abs=.001) and len(A) == 10; assert not R.judge(R.facts(*rise(g=-.004)), 1, "move")[0]
    ok, _, A, _ = R.judge(x, -1, "fall"); assert not ok and sum(a[1] < 0 for a in A) > sum(a[1] > 0 for a in A)
    assert R.judge(x, 1, "dip")[0] and not R.judge(dict(x, wk=[1., 2., 3.]), 1, "dip")[0] and R.judge(x, 0, "flat")[0]
def test_no_chart_no_trade(tmp_path, monkeypatch):
    monkeypatch.setattr(R.D, "daily", lambda *a: (_ for _ in ()).throw(OSError())); E = eng(tmp_path, dict(UP=rise(), DOWN=rise(g=-.004)))
    assert council.why(E, "UP", 1, "momentum") is None and "बैठक ने ना" in council.why(E, "UP", -1) and "रिपोर्ट के बिना" in council.why(E, "NOWHERE", 1)
    with pytest.raises(ValueError): E.s.addpos(dict(sym="NOWHERE"), "TEN", "OPEN")
    assert not E.s.pos("TEN", "OPEN")
    E.s.addpos(dict(sym="UP", side=1), "TEN", "OPEN"); p = E.s.pos("TEN", "OPEN")[0]; assert p["room"]["ok"] and len(p["room"]["talk"]) >= 19 and len(E.told) == 1
    E.s.addpos(dict(sym="UP", side=1), "TRIO", "OPEN"); assert len(E.told) == 1 and [r["ok"] for r in E.s.get("room_log")] == [False, False, True]
def test_a_colleague_against_still_comes_first(tmp_path):
    E = eng(tmp_path, dict(UP=rise())); E.s.addpos(dict(sym="UP", side=-1), "DAY", "OPEN") if False else E.s.x("INSERT INTO pos(book,status,sym,j) VALUES(?,?,?,?)", "DAY", "OPEN", "UP", json.dumps(dict(sym="UP", side=-1))); assert "एक-दूसरे के ख़िलाफ़" in council.why(E, "UP", 1)
def test_evidence_is_what_the_screen_says():
    m, d = R.EV["move"]["judge"], R.EV["dip"]["judge"]; assert m["yes"]["avg"] > .1 > m["no"]["avg"] + .1 and d["yes"]["avg"] > 0 > d["no"]["avg"]
def test_whole_market_must_agree_too(tmp_path, monkeypatch):
    monkeypatch.setattr(R.Room, "fear", lambda self: [12., 15.]); E = eng(tmp_path, dict(UP=rise())); m = E.room.meet("UP", 1, "momentum"); assert m["ok"] and len(m["A"]) == 17 and sum(a["mk"] for a in m["A"]) == 7 and any("OI" in a or "दुनिया" in a for a, _ in m["talk"]); json.dumps(m)
    f = E.nf; E.nf = {k: v[::-1].copy() if 0 else np.full(420, z) for (k, v), z in zip(f.items(), (90., 100., 110., 120.))}; E.S["breadth"] = np.linspace(.9, .05, 420) ** 1.; E.S["breadth"][-11:] = np.linspace(.3, .1, 11); E.S["C"] = E.S["C"][:, ::-1].copy(); m = E.room.meet("UP", 1, "momentum"); v = R.mvotes(m["M"]); assert v["nf"] == v["br"] == v["bd"] == v["hl"] == -1 and not m["ok"] and "बाज़ार साथ नहीं" in m["why"]
    E.S = None; assert E.room.meet("UP", 1) is None and "पढ़ा नहीं जा सका" in council.why(E, "UP", 1)
def test_a_commodity_is_not_led_by_nifty(tmp_path):
    E = eng(tmp_path, {}); E.S = None; E.comf = {"GC=F": (None, dict(zip("ohlcv", rise())))}; m = E.room.meet("GOLDM", 1); assert m and len(m["A"]) == 10 and m["M"] is None and E.room.meet("GC=F", 1)["ok"] == m["ok"]
