import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, json, time, pytest, requests
from test_iat import E
import data as D, angel as AN
KEY, CID, PIN, SEC, JWT = "AbCd1234", "A123456", "4321", "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", "j" * 60
class R:
    def __init__(s, j, c=200): s.j, s.status_code = j, c
    def json(s): return s.j
class Http:
    """Angel One's answers in the form of its own documentation."""
    def __init__(s): s.seen = []; s.bad = {}; s.now = D.now; s.p = 100.
    def request(s, m, u, json=None, headers=None, timeout=None):
        p = u.replace(AN.BASE, ""); s.seen.append((m, p, json, headers)); ok = lambda d: R(dict(status=True, message="SUCCESS", errorcode="", data=d))
        if p in s.bad:
            if isinstance(s.bad[p], Exception): raise s.bad[p]
            return R(*s.bad[p])
        if p in (AN.LOGIN, AN.FRESH): return ok(dict(jwtToken=JWT, refreshToken="r" * 40, feedToken="f"))
        if p.endswith(AN.WHO): return ok(dict(clientcode=CID))
        at = s.now().strftime("%d-%b-%Y %H:%M:%S"); assert sum(map(len, json["exchangeTokens"].values())) <= 50
        return ok(dict(fetched=[dict(exchange=g, symbolToken=t, ltp=s.p + 1, open=100., high=102., low=99., close=100., netChange=1., tradeVolume=500, opnInterest=50, exchTradeTime="01-Jan-1970 05:30:00" if t.startswith("999") else at, exchFeedTime=at, depth=dict(buy=[dict(price=2.9)], sell=[dict(price=0), dict(price=3.1)])) for g, L in json["exchangeTokens"].items() for t in L], unfetched=[]))
@pytest.fixture
def A(tmp_path):
    a = AN.Angel(str(tmp_path), http=Http()); a.ip = "1.2.3.4"; a._wait = lambda *x: None; a.master = lambda: None; a.ids = {"SBIN": "3045", "TCS": "11536"}; a.com = {"GC=F": ("GOLD", dt.date(2027, 2, 5), "559933")}; d = D.now().date()
    a.op = {s: {d + dt.timedelta(n): [(float(k), cp, f"{k}{cp + 1}", g) for k in range(60, 145) for cp in (1, -1)] for n in (4, 11)} for s, g in (("SENSEX", "BFO"), ("SBIN", "NFO"))}; a.lots = {("SENSEX", d + dt.timedelta(11)): 25}; return a
def test_code_is_the_one_of_the_standard(): s = __import__("base64").b32encode(b"12345678901234567890").decode(); assert [AN.code(s, t) for t in (59, 1111111109, 2000000000)] == ["287082", "081804", "279037"]
def test_secret_out_of_the_qr_link(): assert AN.secret(f"otpauth://totp/x?secret={SEC}&issuer=y") == SEC == AN.secret(SEC.lower()[:8] + " " + SEC[8:]); pytest.raises(ValueError, AN.secret, "123456")
def test_only_reading_is_possible(A):
    A.put(KEY, CID, PIN, "123456")
    for p in ("secure/angelbroking/order/v1/placeOrder", "secure/angelbroking/order/v1/getPosition", AN.LOGIN, AN.FRESH):
        with pytest.raises(AN.Bad): A.call(p, {})
def test_by_hand_nothing_secret_is_kept(A, tmp_path):
    for z in (("a", CID, PIN, "123456"), (KEY, "?", PIN, "123456"), (KEY, CID, "x", "123456"), (KEY, CID, PIN, "12")):
        with pytest.raises(ValueError): A.put(*z)
    assert not A.h.seen and "जुड़ गया" in A.put(KEY, "a123456", PIN, "123 456") and A.on() and oct(os.stat(A.p).st_mode)[-3:] == "600"; t = open(A.p).read(); assert PIN not in json.loads(t).values() and "sec" not in t and "pin" not in t
    v = json.dumps(A.view(), ensure_ascii=False); assert KEY not in v and JWT not in v and "A1234" not in v and A.h.seen[0][2] == dict(clientcode=CID, password=PIN, totp="123456") and "Authorization" not in A.h.seen[0][3] and A.h.seen[1][3]["Authorization"] == "Bearer " + JWT
    assert AN.Angel(str(tmp_path)).on(); A.drop(); assert not A.on() and not os.path.exists(A.p)
def test_a_wrong_code_keeps_the_old_sign_in(A):
    A.put(KEY, CID, PIN, "123456"); A.h.bad[AN.LOGIN] = (dict(status=False, message="Invalid totp", errorcode="AB1050", data=None),)
    with pytest.raises(ValueError, match="कोड"): A.put(KEY, CID, PIN, "000000")
    assert A.on()
def test_ends_at_midnight_and_asks_only_pin_and_code(A):
    A.put(KEY, CID, PIN, "123456"); A.k["day"] = "2020-01-01"; n = len(A.h.seen); A.renew(); assert not A.on() and A.view()["on"] and not A.view()["live"] and "बाकी" in A.view()["err"] and len(A.h.seen) == n; pytest.raises(AN.Bad, A.quotes, ["SBIN.NS"]); A.put(pin=PIN, totp="654321"); assert A.on()
def test_by_itself_each_morning_and_stops_when_refused(A, monkeypatch):
    A.put(KEY, CID, PIN, SEC, True); assert A.view()["auto"] and SEC not in json.dumps(A.view()); real = D.now(); t = [real.replace(hour=6)]; monkeypatch.setattr(AN.D, "now", lambda: t[0]); A.k["day"] = "2020-01-01"; n = len(A.h.seen); A.renew(); assert len(A.h.seen) == n
    t[0] = real.replace(hour=8); A.renew(); assert A.on() and len(A.h.seen) == n + 1; A.h.bad[AN.LOGIN] = (dict(status=False, message="Invalid", errorcode="AB1000"),)
    for i in range(5): A.k["day"] = "2020-01-01"; A.k["try"] = 0; A.renew()
    assert len(A.h.seen) == n + 3 and "sec" not in A.k and "pin" not in A.k and not A.on()          # two refusals, then never again
def test_network_trouble_is_no_refusal(A):
    A.put(KEY, CID, PIN, SEC, True); A.h.bad[AN.FRESH] = requests.ConnectionError(); A.err = "login ख़त्म हो गया"; A.renew(); assert A.k["sec"] == SEC
def test_quotes_carry_their_own_time(A):
    A.put(KEY, CID, PIN, "123456"); q = A.quotes(["SBIN.NS", "GC=F", "^BSESN", "UNKNOWN.NS"]); assert set(q) == {"SBIN.NS", "GC=F", "^BSESN"} and q["SBIN.NS"]["p"] == 101 and q["SBIN.NS"]["prev"] == 100 and q["GC=F"]["rs"] and not q["SBIN.NS"]["rs"] and all(abs(x["at"] - time.time()) < 3 for x in q.values())
    A.ids = {f"S{i}": str(i) for i in range(120)}; n = len(A.h.seen); assert len(A.quotes([f"S{i}.NS" for i in range(120)])) == 120 and len(A.h.seen) == n + 3
def test_chain_around_the_price(A):
    A.put(KEY, CID, PIN, "123456"); X = A.expiries("SENSEX"); n = len(A.h.seen); S, C = A.chain("SENSEX", X[1]); assert S == 101 and len(C) == 2 * 48 and C[101., 1]["bid"] == 2.9 and C[101., -1]["ask"] == 3.1 and (60., 1) not in C and len(A.h.seen) == n + 3 and A.lot("SENSEX", X[1]) == 25
    n = len(A.h.seen); A.chain("SBIN", A.expiries("SBIN")[0]); A.chain("SBIN", A.expiries("SBIN")[0]); assert len(A.h.seen) == n + 3
def test_the_second_source_fills_in(A):
    class B:
        name = "Dhan"; full = True; seen = []
        def on(s): return True
        def quotes(s, y): s.seen.append(list(y)); return {k: 1 for k in y}
        def chain(s, a, e): return "dhan"
        def lot(s, a, e): return None
        def view(s): return dict(on=True, ok=True, err=None)
    b = B(); L = AN.Live(A, b); assert L.name == "Dhan"; A.put(KEY, CID, PIN, "123456"); assert L.name == "Angel One" and set(L.quotes(["SBIN.NS", "ZZZ.NS"])) == {"SBIN.NS", "ZZZ.NS"} and b.seen == [["ZZZ.NS"]] and L.fullchain("NIFTY", 0) == "dhan"
    A.h.bad[AN.QUOTE] = (dict(), 500); assert L.quotes(["SBIN.NS"]) == {"SBIN.NS": 1}; L = AN.Live(A); pytest.raises(AN.Bad, L.quotes, ["SBIN.NS"]); pytest.raises(AN.Bad, L.fullchain, "NIFTY", 0)
def test_the_list_is_read_in_pieces(tmp_path):
    d = D.now().date(); f = lambda n: (d + dt.timedelta(n)).strftime("%d%b%Y").upper(); r = lambda **k: dict(dict(token="1", symbol="", name="", expiry="", strike="-1.000000", lotsize="1", instrumenttype="", exch_seg="NSE"), **k)
    L = [r(symbol=f"X{i}-EQ", token=str(i)) for i in range(1100)] + [r(symbol="SBIN-BE", token="7"), r(symbol="X5-BE", token="8"), r(name="GOLD", instrumenttype="FUTCOM", exch_seg="MCX", expiry=f(2), token="a"), r(name="GOLD", instrumenttype="FUTCOM", exch_seg="MCX", expiry=f(40), token="b"), r(name="NIFTY", symbol="N100CE", instrumenttype="OPTIDX", exch_seg="NFO", expiry=f(9), strike="2810000.000000", lotsize="65", token="c"), r(name="NIFTY", symbol="N100PE", instrumenttype="OPTIDX", exch_seg="NFO", expiry=f(200), strike="1", token="z")]
    t = json.dumps(L); a = AN.Angel(str(tmp_path)); a.master(t[i:i + 777] for i in range(0, len(t), 777)); e = d + dt.timedelta(9); assert a.key("SBIN.NS") == ("NSE", "7") and a.key("X5.NS") == ("NSE", "5") and a.key("GC=F") == ("MCX", "b") and a.op["NIFTY"] == {e: [(28100., 1, "c", "NFO")]} and a.lot("NIFTY", e) == 65
def test_through_his_indian_address(A, tmp_path):
    x = "http://me:pw-1@13.1.2.3:8888"; assert AN.gate("13.1.2.3:8888:me:pw-1") == x == AN.gate(x); pytest.raises(ValueError, AN.gate, "13.1.2.3"); A.h.bad = {AN.WHO: requests.ConnectTimeout(), "https://apiconnect-v2.angelone.in/rest/" + AN.WHO: requests.ConnectTimeout()}
    A.renew(); assert A.view()["far"]
    with pytest.raises(ValueError, match="static IP"): A.put(KEY, CID, PIN, "123456", px=x)
    assert "px" not in A.k and A.h.proxies == {}; A.h.bad = {}; A.put(KEY, CID, PIN, "123456", px=x); assert A.h.proxies == {"https": x} and A.on() and A._head()["X-ClientPublicIP"] == "13.1.2.3" and "pw-1" not in json.dumps(A.view()) and A.view()["px"] and not A.view()["far"]
    A.put(pin=PIN, totp="111111"); assert A.k["px"] == x and AN.Angel(str(tmp_path)).h.proxies == {"https": x}; A.drop(); assert A.h.proxies == {}
def test_screen_door():
    import test_api as T; from fastapi.testclient import TestClient
    c = TestClient(T.app.app); assert c.get("/api/angel").status_code == 401 and c.post("/api/angel", json=dict(cid="1"), headers=T.H).status_code == 401
