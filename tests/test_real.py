"""Real orders against an imitation of Dhan that keeps an order book, holdings and a bad line."""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, itertools, json, re, time, pytest, requests
from test_iat import E
import data as D, dhan as DH, real as RL
CSV = """SEM_EXM_EXCH_ID,SEM_SEGMENT,SEM_SMST_SECURITY_ID,SEM_INSTRUMENT_NAME,SEM_EXPIRY_CODE,SEM_TRADING_SYMBOL,SEM_LOT_UNITS,SEM_CUSTOM_SYMBOL,SEM_EXPIRY_DATE,SEM_STRIKE_PRICE,SEM_OPTION_TYPE,SEM_TICK_SIZE,SEM_EXPIRY_FLAG,SEM_EXCH_INSTRUMENT_TYPE,SEM_SERIES,SM_SYMBOL_NAME
NSE,E,14366,EQUITY,0,IDEA,1.0,Vodafone Idea,,,,1.0000,NA,ES,EQ,VODAFONE IDEA LIMITED
NSE,E,2885,EQUITY,0,RELIANCE,1.0,Reliance Industries,,,,10.0000,NA,ES,EQ,RELIANCE INDUSTRIES LTD
NSE,E,99,EQUITY,0,AAA,1.0,Aaa Ltd,,,,5.0000,NA,ES,EQ,AAA LTD
NSE,E,98,EQUITY,0,BEONE,1.0,Be One,,,,5.0000,NA,ES,BE,BEONE
NSE,D,71505,OPTIDX,0,NIFTY-Dec2026-26000-CE,65.0,NIFTY 29 DEC 26000 CALL,2026-12-29 14:30:00,26000.00000,CE,5.0000,M,OP,,
NSE,D,71000,OPTIDX,0,NIFTY-Nov2026-26000-CE,65.0,NIFTY 24 NOV 26000 CALL,2026-11-24 14:30:00,26000.00000,CE,5.0000,M,OP,,
NSE,D,54746,FUTSTK,0,BAJAJ-AUTO-Jan2027-FUT,75.0,BAJAJ-AUTO JAN FUT,2027-01-25 14:30:00,-0.01000,XX,10.0000,M,FUT,,
MCX,M,580378,FUTCOM,0,CRUDEOILM-19Jan2027-FUT,1.0,CRUDEOILM JAN FUT,2027-01-19 23:30:00,0.00000,XX,100.0000,M,FUTCOM,2,CRUDEOILM
MCX,M,552718,FUTCOM,0,KAPAS-26Feb2027-FUT,1.0,KAPAS FEB FUT,2027-02-26 23:30:00,0.00000,XX,50.0000,M,FUTCOM,3,KAPAS""".split("\n")
class R:
    def __init__(s, j, c=200): s.j, s.status_code = j, c
    def json(s):
        if s.j is None: raise ValueError
        return s.j
class Fake:
    """Dhan: super orders with their legs, plain orders, holdings. `lose` drops the answer after the order arrived; `cut` before."""
    def __init__(s, clock): s.c = clock; s.B, s.O, s.net, s.log = [], [], {}, []; s.i = itertools.count(1001); s.px = 100.; s.free = 1e6; s.fill = 1.; s.lose = s.cut = s.nolegs = s.lag = False; s.ip = {}; s.refuse = None; s.dead = False; s.hold = False; s.day = 0.
    def move(s, sec, q, px): s.net[str(sec)] = s.net.get(str(sec), 0) + q
    def tickle(s):
        for b in s.B:
            sg = 1 if b["transactionType"] == "BUY" else -1
            if b["orderStatus"] == "PENDING" and s.fill and (b["price"] - s.px) * sg >= 0:
                f = int(b["quantity"] * s.fill); b.update(filledQty=f, averageTradedPrice=b["price"], orderStatus="TRADED" if s.fill == 1 else "PART_TRADED"); s.move(b["securityId"], sg * f, b["price"])
                if not s.nolegs: b["legDetails"] = [dict(legName="TARGET_LEG", orderStatus="PENDING", price=b["tp"], triggerPrice=0.), dict(legName="STOP_LOSS_LEG", orderStatus="PENDING", price=0., triggerPrice=b["sp"])]
            if b["filledQty"]:
                L = {l["legName"]: l for l in b["legDetails"]}; a, z = L.get("TARGET_LEG"), L.get("STOP_LOSS_LEG")
                if z and z["orderStatus"] == "PENDING" and (z["triggerPrice"] - s.px) * sg >= 0: z["orderStatus"] = "TRADED"; a["orderStatus"] = "CANCELLED"; b["orderStatus"] = "CLOSED"; s.move(b["securityId"], -sg * b["filledQty"], s.px)
                elif a and a["orderStatus"] == "PENDING" and (s.px - a["price"]) * sg >= 0: a["orderStatus"] = "TRADED"; z["orderStatus"] = "CANCELLED"; b["orderStatus"] = "CLOSED"; s.move(b["securityId"], -sg * b["filledQty"], s.px)
        for o in s.O:
            sg = 1 if o["transactionType"] == "BUY" else -1
            if o["orderStatus"] == "PENDING" and not s.hold and (o["price"] - s.px) * sg >= 0: o.update(orderStatus="TRADED", filledQty=o["quantity"], averageTradedPrice=s.px); s.move(o["securityId"], sg * o["quantity"], s.px)
    def request(s, m, u, json=None, headers=None, timeout=None):
        p = u.replace(RL.BASE, ""); w = any(m == a and re.fullmatch(b, p) for a, b in RL.WRITE); s.log.append((m, p, json))
        if s.dead: raise requests.exceptions.ReadTimeout()
        if w and s.refuse: return R(dict(errorCode="DH-905", errorMessage=s.refuse), 400)
        if p == "marketfeed/quote": g, i = next((g, v[0]) for g, v in json.items()); return R(dict(status="success", data={g: {str(i): dict(last_price=s.px, net_change=1., last_trade_time=s.c.t.strftime("%d/%m/%Y %H:%M:%S"), lower_circuit_limit=s.px * (.8 if g != "NSE_FNO" else .1), upper_circuit_limit=s.px * (1.2 if g != "NSE_FNO" else 5), depth=dict(buy=[dict(price=s.px)], sell=[dict(price=s.px)]))}}))
        if p == "profile": return R(dict(errorCode="DH-901"), 401)
        if p == "fundlimit": return R(dict(availabelBalance=s.free, utilizedAmount=0.))
        if p == "positions": return R([dict(securityId=k, exchangeSegment=s.seg(k), productType="INTRADAY", netQty=v, realizedProfit=s.day, unrealizedProfit=0., buyAvg=100., sellAvg=s.px) for k, v in s.net.items()])
        if p == "margincalculator": v = json["quantity"] * json["price"] * (10 if json["exchangeSegment"] == "MCX_COMM" else 1); return R(dict(totalMargin=v * .2 if json["exchangeSegment"] != "NSE_FNO" else v * .2, availableBalance=s.free))
        if p == "ip/getIP": return R(s.ip)
        if p == "ip/setIP": s.ip["primaryIP" if json["ipFlag"] == "PRIMARY" else "secondaryIP"] = json["ip"]; return R(dict(status="SUCCESS"))
        if m == "POST" and p == "super/orders":
            if s.cut: raise requests.exceptions.ReadTimeout()
            o = dict(json, orderId=str(next(s.i)), orderStatus="PENDING", filledQty=0, averageTradedPrice=0., legDetails=[], tp=json["targetPrice"], sp=json["stopLossPrice"]); s.B.append(o)
            if s.lose: raise requests.exceptions.ReadTimeout()
            return R(dict(orderId=o["orderId"], orderStatus="PENDING"))
        if m == "GET" and p == "super/orders": s.tickle(); return R([dict(b, ltp=s.px) for b in s.B]) if s.B else R(dict(errorCode="DH-907"), 400)
        if m == "GET" and p == "orders": s.tickle(); return R(s.O)
        if m == "POST" and p == "orders":
            o = dict(json, orderId=str(next(s.i)), orderStatus="PENDING", filledQty=0); s.O.append(o)
            if s.lose: raise requests.exceptions.ReadTimeout()
            return R(dict(orderId=o["orderId"], orderStatus="PENDING"))
        if m == "DELETE" and p.startswith("super/"):
            _, _, i, leg = p.split("/"); b = next(b for b in s.B if b["orderId"] == i)
            if leg == "ENTRY_LEG": b["orderStatus"] = "CANCELLED"
            for l in b["legDetails"]:
                if l["legName"] == leg and l["orderStatus"] == "PENDING": l["orderStatus"] = "CANCELLED"
            return R(None, 202)
        if m == "DELETE": next(o for o in s.O if o["orderId"] == p.split("/")[1])["orderStatus"] = "CANCELLED"; return R(None, 202)
        if m == "PUT": b = next(b for b in s.B if b["orderId"] == p.split("/")[-1]); next(l for l in b["legDetails"] if l["legName"] == "STOP_LOSS_LEG")["triggerPrice"] = json["stopLossPrice"]; return R(dict(orderStatus="TRANSIT"))
        raise AssertionError((m, p))
    def seg(s, k): return "MCX_COMM" if k == "580378" else "NSE_FNO" if k in ("71505", "54746") else "NSE_EQ"
    def sent(s, p="super/orders"): return [x for x in s.log if x[0] == "POST" and x[1] == p]
@pytest.fixture
def X(E, monkeypatch):
    f = Fake(E.clock); E.clock.t = E.clock.t.replace(hour=10); E.dn.k = dict(cid="1100000000", tok="t" * 200); E.dn._wait = lambda *a: None; E.dn.h = f; r = E.real; r.h = r.w = f; monkeypatch.setattr(RL.time, "sleep", lambda s: None); r.home = lambda: "13.200.1.1"; r.n.load(iter(CSV)); E.note = lambda *a: r.__dict__.setdefault("notes", []).append(a); E.f = f; f.ip = dict(primaryIP="13.200.1.1"); r.unlock(True); return E
IDEA = dict(seg="NSE_EQ", id=14366, side=1, lots=1000, price=100., stop=98.)
def go(X, **k):
    v = X.real.ticket({**IDEA, **k}); assert v["ok"], [c for c in v["checks"] if not c["ok"]]; return X.real.go(v["t"]), v
def spin(X, n=1, sec=3):
    for _ in range(n): X.clock.go(seconds=sec); X.real.watch()
def bad(X, **k): return {c["n"] for c in X.real.ticket({**IDEA, **k})["checks"] if not c["ok"]}
def one(X, st): L = X.s.pos("REAL", st); assert len(L) == 1, (st, X.s.q("SELECT status,j FROM pos WHERE book='REAL'")); return L[0]

def test_order_goes_with_stop_and_target_and_target_closes_it(X):
    _, v = go(X); b = X.f.sent()[0][2]; assert b["orderType"] == "LIMIT" and b["productType"] == "INTRADAY" and b["stopLossPrice"] == 98 and b["targetPrice"] == 104 and b["quantity"] == 1000 and b["trailingJump"] == 1 and v["loss"] < 2500
    spin(X); p = one(X, "OPEN"); assert p["have"] == 1000 and p["entry"] == 100; X.f.px = 104.; spin(X); p = one(X, "CLOSED"); assert 3800 < p["pnl"] < 4000 and "Target" in p["xw"] and not X.f.net["14366"] and len(X.f.sent()) == 1 and not X.f.O
def test_stop_closes_it_and_the_day_stops(X):
    go(X); spin(X); X.f.px = 98.; spin(X); p = one(X, "CLOSED"); assert -2200 < p["pnl"] < -2000; X.f.px = 100.; go(X); spin(X); X.f.px = 98.; spin(X); X.f.px = 100.; assert "आज के सौदे" in bad(X)
def test_ticket_works_once_and_dies_in_a_minute(X):
    v = X.real.ticket(IDEA); X.real.go(v["t"])
    with pytest.raises(ValueError): X.real.go(v["t"])
    with pytest.raises(ValueError): X.real.go("x")
    spin(X); X.f.px = 104.; spin(X); X.f.px = 100.; v = X.real.ticket(IDEA); X.clock.go(seconds=61)
    with pytest.raises(ValueError): X.real.go(v["t"])
    assert len(X.f.sent()) == 1
def test_price_that_ran_away_is_not_chased(X):
    v = X.real.ticket(IDEA); X.f.px = 103.
    with pytest.raises(ValueError, match="Order का भाव"): X.real.go(v["t"])
    assert not X.f.sent() and not X.s.pos("REAL", "OPENING")
def test_lost_answer_is_looked_up_and_never_sent_again(X):
    X.f.lose = True; w, _ = go(X); assert "खोज" in w; spin(X, 3); assert one(X, "OPEN")["oid"] and len(X.f.sent()) == 1
def test_order_that_never_arrived_is_declared_so(X):
    X.f.cut = True; go(X); spin(X, 5); assert one(X, "OPENING"); spin(X, 25); assert "पहुँचा ही नहीं" in one(X, "CANCELLED")["xw"] and len(X.f.sent()) == 1
def test_late_arrival_is_picked_up(X):
    X.f.cut = True; go(X); b = X.f.sent()[0][2]; spin(X, 30); one(X, "CANCELLED"); X.f.cut = False; X.f.request("POST", RL.BASE + "super/orders", b); spin(X, 2); assert one(X, "OPEN")["have"] == 1000
def test_refusal_is_told(X):
    X.f.refuse = "Invalid IP"
    with pytest.raises(ValueError, match="IP"): go(X)
    assert one(X, "CANCELLED") and not X.s.pos("REAL", "OPENING")
def test_unfilled_order_is_taken_back(X):
    X.f.fill = 0; go(X); spin(X, 30); assert X.s.pos("REAL", "OPENING"); spin(X, 14); assert one(X, "CANCELLED")["have"] == 0 and not X.f.net
def test_leaving_by_hand_takes_legs_back_first_and_sells_once(X):
    go(X); spin(X); p = one(X, "OPEN"); X.real.close(p["id"]); spin(X, 6); L = [(m, q) for m, q, _ in X.f.log if m == "DELETE" or (m, q) == ("POST", "orders")]; assert [a for a, _ in L] == ["DELETE", "DELETE", "POST"]; p = one(X, "CLOSED"); assert p["xw"] == "आपने बंद किया" and X.f.net["14366"] == 0 and X.f.O[0]["orderType"] == "LIMIT"
def test_stop_hit_while_leaving_sells_nothing_more(X):
    go(X); spin(X); X.f.px = 98.; X.real.close(one(X, "OPEN")["id"]); spin(X, 6); assert one(X, "CLOSED") and X.f.net["14366"] == 0 and not X.f.O
def test_exit_not_filled_is_priced_again_never_doubled(X):
    go(X); spin(X); X.real.close(one(X, "OPEN")["id"]); X.f.hold = True; spin(X, 20); X.f.hold = False; spin(X, 10); assert one(X, "CLOSED") and X.f.net["14366"] == 0 and sum(o["orderStatus"] == "TRADED" for o in X.f.O) == 1 and len(X.f.O) > 1
def test_exit_with_lost_answer_is_not_doubled(X):
    go(X); spin(X); X.f.lose = True; X.real.close(one(X, "OPEN")["id"]); spin(X, 20); assert one(X, "CLOSED") and X.f.net["14366"] == 0 and len(X.f.O) == 1
def test_part_filled_then_left(X):
    X.f.fill = .4; go(X); spin(X); p = one(X, "OPEN"); assert p["have"] == 400; X.real.close(p["id"]); spin(X, 8); assert one(X, "CLOSED")["have"] == 400 and X.f.net["14366"] == 0 and X.f.B[0]["orderStatus"] == "CANCELLED"
def test_no_stop_at_dhan_means_out(X):
    X.f.nolegs = True; go(X); spin(X, 20); assert one(X, "CLOSED")["xw"] == "Dhan पर stop loss नहीं था" and X.f.net["14366"] == 0 and any("Stop loss Dhan" in b for _, b in X.real.notes)
def test_closed_in_dhans_own_app_leaves_no_resting_stop(X):
    go(X); spin(X, 8); X.f.net["14366"] = 0; spin(X, 40); assert one(X, "CLOSED") and all(l["orderStatus"] != "PENDING" for l in X.f.B[0]["legDetails"]) and not X.f.O
def test_out_before_the_day_ends_even_when_locked(X):
    go(X); spin(X); X.real.unlock(False); X.clock.t = X.clock.t.replace(hour=15, minute=10); spin(X, 6); assert one(X, "CLOSED") and X.f.net["14366"] == 0
def test_emergency_closes_and_kill_switch_blocks(X):
    go(X); spin(X); X.setc(emergency=True, paused=True); spin(X, 6); assert one(X, "CLOSED"); assert "रास्ता" in bad(X)
def test_dhan_silent_is_told_and_nothing_is_sent(X):
    go(X); spin(X); n = len(X.f.sent()); X.f.dead = True; spin(X, 6); assert one(X, "OPEN") and any("Dhan से हाल" in b for _, b in X.real.notes) and len(X.f.sent()) == n and not X.f.O
def test_stop_moves_only_forward(X):
    go(X); spin(X); p = one(X, "OPEN"); X.f.px = 102.; spin(X)
    for v in (97., 98., 103.):
        with pytest.raises(ValueError): X.real.tighten(p["id"], v)
    X.real.tighten(p["id"], 100.5); spin(X); assert one(X, "OPEN")["stop"] == 100.5 and X.f.B[0]["legDetails"][1]["triggerPrice"] == 100.5
def test_every_gate(X):
    assert "एक सौदे का नुकसान" in bad(X, lots=3000) and "जोखिम और फ़ायदा" in bad(X, target=103.) and "Order का भाव" in bad(X, price=97., stop=95.) and "Stop की दूरी" in bad(X, stop=94., lots=100)
    for k in (dict(stop=0), dict(stop=101.), dict(lots=0), dict(id=98), dict(id=71000, seg="NSE_FNO")):
        with pytest.raises(ValueError): X.real.ticket({**IDEA, **k})
    X.f.free = 100000.; assert {"एक सौदे का नुकसान", "आज का नुकसान"} <= bad(X); X.f.free = 0.; assert "पैसा" in bad(X); X.f.free = 1e6; X.f.net["14366"] = 5; assert "दोहरा सौदा" in bad(X); X.f.day = -4000.; assert "आज का नुकसान" in bad(X); X.f.net.clear(); X.f.day = 0.
    X.clock.t = X.clock.t.replace(hour=14, minute=50); assert "बाज़ार" in bad(X); X.clock.t = X.clock.t.replace(hour=10); X.real.unlock(False); assert "रास्ता" in bad(X)
def test_options_are_only_bought_and_short_shares_work(X):
    O = dict(seg="NSE_FNO", id=71505, lots=1, price=100., stop=70.); v = X.real.ticket({**O, "side": 1}); assert v["ok"], [c for c in v["checks"] if not c["ok"]]; assert v["qty"] == 65 and v["full"] == 6500; assert "सिर्फ़ ख़रीद" in {c["n"] for c in X.real.ticket({**O, "side": -1, "stop": 130.})["checks"] if not c["ok"]}
    go(X, side=-1, stop=102.); b = X.f.sent()[0][2]; assert b["transactionType"] == "SELL" and b["targetPrice"] == 96; spin(X); X.f.px = 96.; spin(X); assert one(X, "CLOSED")["pnl"] > 3700
def test_commodity_counts_the_lot_in_rupees(X):
    X.f.px = 6000.; v = X.real.ticket(dict(seg="MCX_COMM", id=580378, side=1, lots=1, price=6000., stop=5970.)); assert v["ok"] and 380 < v["loss"] < 480 and v["val"] == 60000 and v["price"] % 1 == 0
def test_lock_lasts_a_day_and_needs_a_registered_address(X):
    assert X.real.on(); X.clock.go(days=1); assert not X.real.on(); X.f.ip = {}; X.real.ips = None
    with pytest.raises(ValueError, match="दर्ज"): X.real.unlock(True)
    assert "दर्ज हो गया" in X.real.register() and X.f.ip["primaryIP"] == "13.200.1.1" and X.real.unlock(True)
def test_railway_address_never_counts(X, monkeypatch):
    del X.real.home; monkeypatch.setenv("RAILWAY_ENVIRONMENT", "x"); assert X.real.home() is None
    with pytest.raises(ValueError): X.real.register()
def test_fixed_address_line(X):
    r = X.real; del r.home
    with pytest.raises(ValueError): r.setpx("example.com:8888:a:b")
    r.setpx("13.200.9.9:8888:angel:secretpw"); assert r.home() == "13.200.9.9" and not r.on() and "secretpw" not in json.dumps(r.view(), default=str) and oct(os.stat(r.p).st_mode)[-3:] == "600"
def test_names(X):
    f = lambda q: [r["sym"] for r in X.real.n.find(q)]; assert f("reliance") == ["RELIANCE"] and f("nifty 26000 ce") == ["NIFTY-Dec2026-26000-CE"] and f("crudeoilm") == ["CRUDEOILM-19Jan2027-FUT"] and not f("kapas") and not f("beone") and not f("'; drop") and X.real.n.find("bajaj auto")[0]["und"] == "BAJAJ-AUTO"
def test_only_known_calls(X):
    for m, p in (("DELETE", "positions"), ("POST", "positions/convert"), ("POST", "killswitch"), ("POST", "orders/slicing"), ("PUT", "orders/1"), ("GET", "../x")):
        with pytest.raises(RL.No): X.real._send(m, p)
def test_door():
    import test_api as T; from fastapi.testclient import TestClient
    c = TestClient(T.app.app); assert c.get("/api/real").status_code == 401 and c.post("/api/real", json=dict(a="go", t="x"), headers=T.H).status_code == 401
    if not T.app.S.get("pw"): c.post("/api/setup", json=dict(key="k" * 24, pw="longenough"), headers=T.H)
    c.post("/api/login", json=dict(pw="longenough"), headers=T.H); T.app.FAIL.clear(); assert c.get("/api/real").json()["on"] is False and c.post("/api/real", json=dict(a="lock")).status_code == 403 and c.post("/api/real", json=dict(a="unlock", pw="wrong"), headers=T.H).status_code == 403 and c.post("/api/real", json=dict(a="unlock", pw="longenough"), headers=T.H).status_code == 400 and c.post("/api/real", json=dict(a="go", t="x"), headers=T.H).status_code == 400; T.app.FAIL.clear()
