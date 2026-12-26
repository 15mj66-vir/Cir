import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, numpy as np, pytest
from test_iat import E, spin, buy, price, plan
import both as B, broker, data as D, quant as Q
def bars(up): n = 300; x = np.linspace(100, 160, n) if up else np.linspace(160, 100, n); return Q.features(x, x + 1, x - 1, x, np.full(n, 1e6))
def setup(E, up, c):
    A = E.arena; A.fo = dict(L=dict(SBIN=750), F=[], N={}); f = bars(up); E.S["feats"]["SBIN"] = f; A.feats = E.S["feats"]; now = E.clock.t.timestamp(); A.q = dict(SBIN=dict(p=c, at=now, prev=float(f["c"][-1]), hi=c, lo=c, vol=1e6, o=c)); C = {}
    for i in range(-20, 21):
        K = round(c) + i
        for cp in (1, -1): p = max((c - K) * cp, 0) + 3 * np.exp(-abs(c - K) / 4); C[float(K), cp] = dict(bid=round(p * .985, 2), ask=round(p * 1.015, 2))
    A.chain = lambda s, e=None, lo=5: dict(C=C, S=c, e=dt.date(2027, 1, 7), got=now); E.idx = None; A.idx = lambda y, n: None; E.nf = None; E.comf = {}; E.s.set("plan", {**E.s.get("plan"), "breadth": .6}); E.event = lambda s: None; return C
def row(E): return next(r for r in E.both.scan(D.now()) if r["s"] == "SBIN")
def test_fall_gives_a_hedged_put_and_rise_a_hedged_call(E):
    for up, c, side in ((False, 95., -1), (True, 166., 1)):
        setup(E, up, c); r = row(E); assert r["C"][0]["d"] == side and r["new"]; pid, w = E.both.enter(r, r["C"][0]); p = next(p for p in E.s.pos("ARENA", "OPEN") if p["id"] == pid)
        assert [l[:2] for l in p["legs"]] == [[1, side], [-1, side]] and (p["legs"][1][2] - p["legs"][0][2]) * side > 0 and p["mg"] >= 2 * p["ml"] and p["ml"] <= 10000 and "हेज" in w; p["agent"] = "x"; E.s.put(p)
        if not up: assert "ख़िलाफ़" in E.both.enter(r, {**r["C"][0], "d": 1})[1]          # no team bets against another; the next case needs an empty table
        E.s.x("DELETE FROM pos")
def test_no_pair_below_one_to_two(E):
    C = setup(E, False, 95.)
    for k in C: C[k] = dict(bid=C[k]["bid"] * .82, ask=C[k]["ask"] * 1.0)
    p, why = E.both.plan("SBIN", -1, 10000); assert p is None or p["rr"] >= 2
def test_answer_no_closes_and_ask_first_waits(E):
    setup(E, False, 95.); r = row(E); ok, w = E.both.take(r, r["C"][0], "x"); assert ok; ev = E.s.get("arena_ev")[0]; assert ev["yn"] == 1 and ev["pid"]; E.undo(ev["pid"]); assert E.s.pos("ARENA", "OPEN")[0]["flag"] == "आपने नहीं कहा"
    E.s.x("DELETE FROM pos") if False else None; n0 = len(E.s.pos("ARENA", "OPEN")); i = E.propose("लूँ?", lambda: (True, "ok")); assert len(E.pending()) == 1 and len(E.s.pos("ARENA", "OPEN")) == n0; assert "नहीं लिया" in E.answer(i, False) and "पुराना" in E.answer(i, True)
def test_ask_first_holds_the_main_entry_until_yes(E):
    E.setc(ask_first=True); spin(E, 100., 4); assert not E.open() and len(E.pending()) == 1; E.answer(E.pending()[0]["id"], True); assert len(E.open()) == 1
def test_question_expires(E): i = E.propose("x", lambda: (True, "")); E.clock.go(minutes=6); assert not E.pending() and "पुराना" in E.answer(i, True)
def test_short_future_earns_when_it_falls(E):
    A = E.arena; p = dict(agent="both", mkt="COM", sym="GC=F", label="Gold", side=-1, e=100., q=10., stop=104., s0=104., best=100., n=0, atr=2., px=100., fee=0., day="2026-12-28", last=None, at=1, why="", mar=.1, unit="g", r0=40.); p["id"] = E.s.addpos(p, "ARENA", "OPEN"); p = E.s.pos("ARENA", "OPEN")[0]
    A.two(p, 90.); assert A.pnl(p) == 100 and p["stop"] == 94.; A.two(p, 95.); assert p["status"] == "CLOSED" and p["pnl"] > 0
def test_judge_moves_with_own_trades(E): k = "नीचे टूटा|PE|S"; a = E.both.judge("नीचे टूटा", "PE", True, {}); b = E.both.judge("नीचे टूटा", "PE", True, {k: [-1.] * 30}); assert a["g"] == "t" and b["avg"] < a["avg"] and b["g"] == "b"
def test_voice_sides(E):
    setup(E, False, 95.); row(E); E.voice.act = lambda c: dict(say=c); h = lambda t: E.voice.run(t)["say"]
    assert h("एसबीआई का पुट लो") == "#side:SBIN:-1" and h("निफ्टी का कॉल लो") == "#side:NIFTY:1" and h("बैंक निफ्टी का पुट ख़रीदो") == "#side:BANKNIFTY:-1" and h("सेंसेक्स का पुट लगाओ") == "#side:SENSEX:-1"; assert not h("निफ्टी का पुट मत लो").startswith("#side"); assert "PUT" in h("पुट साइड के शेयर दिखाओ"); h("मुझसे पहले पूछो"); assert E.cfg()["ask_first"]; h("बिना पूछे लो") ; h("अब पहले मत पूछो"); assert not E.cfg()["ask_first"]
def test_model_chain_for_sensex(E): E.vix = 14.; E.Q.c["^BSESN"] = dict(p=82000., at=E.clock.t.timestamp(), prev=81900.); p, w = E.both.plan("SENSEX", -1, 10000); assert p["est"] and p["rr"] >= 2 and p["K2"] < p["K"]
def test_assessment_matches_hand_sums(E):
    import assess as AS
    a = AS.assess([(1, 1, 100.), (-1, 1, 110.)], [4., 1.], 100., 50, 30 / 365, .25, 100.); assert a["ml"] == 250 and a["mg"] == 250 and not a["uL"] and not a["uG"] and abs(a["be"][0] - 105) < .2          # pays 3 x 50 + 100, gains (10 - 3) x 50 - 100
    c = AS.assess([(-1, 1, 110.)], [1.], 100., 50, 30 / 365, .25, 0.); assert c["uL"] and c["ml"] is None and c["mg"] == 50; b = AS.assess([(1, 1, 100.)], [4.], 100., 50, 30 / 365, .25, 0.); assert b["uG"] and b["ml"] == 200; f = AS.assess([(-1, 0, 100.)], [100.], 100., 50, 30 / 365, .25, 0.); assert f["uL"]
def test_assessment_screen(E):
    setup(E, False, 95.); row(E); v = E.pre.view("SBIN", -1); t = [r for r in v["rows"] if r["take"]]; assert len(t) == 1 and t[0]["k"] == "hedge" and t[0]["rr"] >= 2 and t[0]["ml"] <= 10000 and any(r["uL"] for r in v["rows"]); r = next(r for r in E.both.X if r["s"] == "SBIN"); pid, w = E.both.enter(r, r["C"][0]); p = next(p for p in E.s.pos("ARENA", "OPEN") if p["id"] == pid); assert abs(p["pre"]["ml"] - p["ml"]) < 2 and abs(p["pre"]["mg"] - p["mg"]) < 2 and "Break-even" in w
    assert E.pre.view("AAA", 1)["rows"][0]["ml"] <= 1001

def test_structure_break_ends_a_trade_and_the_opposite_side_is_looked_at(E):
    import train as T
    A = E.arena; assert T.BASE["brk"]; setup(E, False, 95.); row(E); p = dict(agent="both", mkt="OPT", sym="SBIN", label="x", dir=-1, lvl=95., a0=2., legs=[[1, -1, 95.], [-1, -1, 90.]]); E.both.quote = lambda s: dict(p=97.5); E.clock.t = E.clock.t.replace(hour=15, minute=5); assert A.broke(p)
    E.both.quote = lambda s: dict(p=96.5); assert not A.broke(p); n = len(E.s.pos("ARENA", "OPEN")); assert not E.both.flip(p) and len(E.s.pos("ARENA", "OPEN")) == n and "उल्टी तरफ़" in E.s.get("arena_log")[0]["t"]
def test_opposite_is_taken_when_it_passed_and_once_a_day(E):
    seen = []; E.both.X = [dict(s="SBIN", n="SBIN", live=True, C=[dict(d=-1, g="g", form="buy", side="PUT")])]; E.both.take = lambda r, c, tag, q=False: (seen.append(c["d"]) or True, ""); p = dict(sym="SBIN", dir=1, label="x"); assert E.both.flip(p) and not E.both.flip(p) and seen == [-1]
