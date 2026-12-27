"""The order book in the assessment (27 Dec 2026)."""
import json, time
import numpy as np, pytest
import obook as B, data as D, room as R, seven as V, test_room as TR
from test_iat import E, Clock
from test_dhan import H, TOK
def raw(b=1000, a=1000, bid=100., gap=.05, vol=1e5, px=None, lv=5): return dict(depth=dict(buy=[dict(price=round(bid - .05 * i, 2), quantity=b, orders=3) for i in range(lv)], sell=[dict(price=round(bid + gap + .05 * i, 2), quantity=a, orders=3) for i in range(lv)]), buy_quantity=b * 20, sell_quantity=a * 20, last_price=px or bid, volume=vol, average_price=bid)
class O: pass
def book(monkeypatch, looks=(), on=True, open_=True):
    monkeypatch.setattr(D, "nse_open", lambda n=None: open_); monkeypatch.setattr(D, "mcx_open", lambda n=None: open_); monkeypatch.setattr(D, "nse", lambda *a, **k: (_ for _ in ()).throw(OSError())); e = O(); e.s = O(); e.s.kv = {}; e.s.get = e.s.kv.get; e.s.set = e.s.kv.__setitem__; e.H = O(); e.H.names = ["AAA"]; e.dn = O(); e.dn.on = lambda: on; e.asked = []; e.k = 0
    def quotes(ys): e.asked.append(ys); x = looks[min(e.k, len(looks) - 1)]; e.k += 1; bk.T.add(ys[0], x)
    e.dn.quotes = quotes; bk = B.Book(e); return bk
def fill(bk, L, y="AAA.NS", gap=30, now=None): n = now or time.time(); [bk.T.add(y, x, n - gap * (len(L) - 1 - i)) for i, x in enumerate(L)]
def test_heavy_buying_speaks_for_a_buy_and_against_a_fall(monkeypatch):
    bk = book(monkeypatch); fill(bk, [raw(4000 + 300 * i, 700, 100 + .05 * i, vol=1e5 + 2000 * i, px=100.05 + .05 * i) for i in range(8)]); r = bk.report("AAA", 1); assert r["ok"] and r["v"] == 1 and r["sc"] > .2 and bk.report("AAA", -1)["v"] == -1 and bk.report("AAA", 0)["v"] == 0 and not bk.E.asked; json.dumps(r)
    bk = book(monkeypatch); fill(bk, [raw(700, 4000 + 300 * i, 100 - .05 * i, vol=1e5 + 2000 * i, px=99.95 - .05 * i) for i in range(8)]); assert bk.report("AAA", 1)["v"] == -1 and bk.report("AAA", 1)["ok"]          # direction only informs
def test_three_looks_before_a_word_and_no_more_asking_than_needed(monkeypatch):
    bk = book(monkeypatch, [raw(5000, 500, vol=1e5 + 900 * i, px=100.05) for i in range(9)]); r = bk.report("AAA", 1); assert len(bk.E.asked) == 3 and r["st"] == "ok" and r["v"] == 1
    bk = book(monkeypatch, [raw(5000, 500)]); fill(bk, [raw(5000, 500)]); assert B.Book.look(bk, "AAA", ask=False)["st"] == "few" and "v" not in bk.look("AAA", ask=False)
def test_cost_can_stop_a_share_and_never_an_index(monkeypatch):
    bk = book(monkeypatch); fill(bk, [raw(gap=.5)] * 4); r = bk.report("AAA", 1); assert not r["ok"] and "0.50%" in r["why"] and bk.report("AAA", 1, False)["ok"]
    bk = book(monkeypatch); x = raw(); x["depth"]["sell"] = []; fill(bk, [x] * 4); r = bk.report("AAA", 1); assert not r["ok"] and "circuit" in r["w"] and r["v"] == 1 and bk.report("AAA", -1)["v"] == -1
def test_closed_or_missing_book_stops_nothing(monkeypatch):
    r = book(monkeypatch, open_=False).report("AAA", 1); assert r["ok"] and r["v"] == 0 and "बंद" in r["w"]; r = book(monkeypatch, on=False).report("AAA", 1); assert r["ok"] and r["v"] == 0 and r["st"] == "none"
    bk = book(monkeypatch); fill(bk, [raw()] * 5, now=time.time() - 400); bk.E.dn.quotes = lambda y: None; assert bk.report("AAA", 1)["st"] == "none"          # an old book is no book
def test_names_and_new_day(monkeypatch):
    bk = book(monkeypatch); assert bk.name("NIFTY")[0] == "FUT:NIFTY" and bk.name("SENSEX")[0] == "FUT:SENSEX" and bk.name("GOLDM")[0] == "GC=F" and bk.name("CL=F")[0] == "CL=F" and bk.name("AAA")[0] == "AAA.NS"
    fill(bk, [raw(vol=9e5)] * 4); bk.T.add("AAA.NS", raw(vol=10.)); assert len(bk.T.looks("AAA.NS")) == 1 and not bk.T.add("^NSEI", dict(last_price=5)); [bk.T.add("AAA.NS", raw(vol=11.)) for _ in range(99)]; assert len(bk.T.b["AAA.NS"]) == B.KEEP
    assert bk.T.add("BBB.NS", raw(lv=2)) and np.isfinite(bk.fused(B.X.flow([bk.T.looks("BBB.NS")[0]] * 3, 3)))          # fewer than five levels
def test_its_record_is_against_the_other_shares(monkeypatch):
    bk = book(monkeypatch); n = time.time(); N = 60
    for i in range(N): fill(bk, [raw(*((5000, 500) if i < 20 else (1000, 1000)), vol=1e5 + 900 * k * (i < 20), px=100.05) for k in range(6)], f"S{i}.NS", now=n)
    bk.judge(n); assert len(bk.wait) == 1
    for i in range(N): bk.T.add(f"S{i}.NS", raw(bid=102. if i < 20 else 101., vol=2e5), n + 1800)
    bk.judge(n + 1801); r = bk.record(); assert r["days"] == 1 and r["n"] == 20 and r["hit"] == 100 and 90 < r["bp"] < 110 and bk.s.kv["ob_rec"]
def test_the_book_that_comes_with_a_quote_is_kept(H, monkeypatch):
    H.put("1100000000", TOK); H.tape = B.Tape(); old = H._send
    def send(m, path, body=None, head=None):
        j = old(m, path, body, head)
        if path == "marketfeed/quote":
            for s in j["data"].values():
                for x in s.values(): x.update({k: v for k, v in raw().items() if k in ("depth", "buy_quantity", "sell_quantity")})
        return j
    monkeypatch.setattr(H, "_send", send); q = H.quotes(["SBIN.NS", "GC=F", "^BSESN"]); assert q["SBIN.NS"]["p"] == 101 and set(H.tape.b) == {"SBIN.NS", "GC=F"} and H.tape.looks("SBIN.NS")[0]["bp"][0] == 100
def test_engine_joins_the_tape(E): assert E.dn.tape is E.ob.T and E.ob.health()["names"] == 0
def test_the_meeting_hears_the_book_and_the_index_engines_carry_it(tmp_path, monkeypatch):
    monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); monkeypatch.setattr(R.Room, "fear", lambda s: [12., 15.]); e = TR.eng(tmp_path, dict(UP=TR.rise())); e.ob = book(monkeypatch); fill(e.ob, [raw(4000, 700, vol=1e5 + 900 * i, px=100.05) for i in range(5)], "UP.NS"); e.ob.E.H.names = ["UP"]
    m = e.room.meet("UP", 1, "momentum"); assert m["ok"] and m["ob"]["v"] == 1 and any(t[0] == "Order Book एजेंट" for t in m["talk"]); json.dumps(e.room.view("UP")); e.s.addpos(dict(sym="UP", side=1), "TEN", "OPEN"); assert e.s.pos("TEN", "OPEN")[0]["room"]["ob"][0] == 1
    e.ob = book(monkeypatch); fill(e.ob, [raw(gap=.6)] * 4, "UP.NS"); m = e.room.meet("UP", 1, "momentum"); assert not m["ok"] and "order book" in m["why"]
    x = dict(R.facts(*TR.rise()), src="x"); e.room.read = lambda s, tf="D": x; fill(e.ob, [raw(gap=2.)] * 4, "FUT:NIFTY"); e.s.addpos(dict(sym="NIFTY", side=1, room=dict(ok=True)), "DEC5", "OPEN"); p = e.s.pos("DEC5", "OPEN")[0]; assert len(p["seven"]["L"]) == 8 and "future" in p["seven"]["L"][7][1]
def test_resting_orders_against_real_trades_say_nothing(monkeypatch):
    """Large orders to buy while the trades are sales: the usual look of a bluff."""
    bk = book(monkeypatch); fill(bk, [raw(5000, 500, vol=1e5 + 900 * i, px=100.) for i in range(6)]); r = bk.report("AAA", 1); assert r["st"] == "ok" and r["v"] == 0
