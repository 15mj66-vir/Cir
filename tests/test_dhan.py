import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, json, time, pytest, requests
from test_iat import E
import data as D, dhan as DH
TOK = "t" * 200
class R:
    def __init__(s, j, c=200): s.j, s.status_code = j, c
    def json(s): return s.j
class Http:
    """Dhan's answers in the form of its own documentation."""
    def __init__(s): s.seen = []; s.bad = None; s.now = D.now
    def request(s, m, u, json=None, headers=None, timeout=None):
        s.seen.append((m, u.replace(DH.BASE, ""), json, headers)); p = s.seen[-1][1]
        if s.bad: return R(*s.bad)
        if p == "profile": return R(dict(dhanClientId="1100000000", tokenValidity="x", dataPlan="Active", dataValidity="2027-01-25"))
        if p == "RenewToken": return R(dict(dhanClientId="1100000000", accessToken="n" * 200))
        at = s.now().strftime("%d/%m/%Y %H:%M:%S")
        if p == "marketfeed/quote": return R(dict(status="success", data={k: {str(i): dict(last_price=101., net_change=1., volume=500, last_trade_time=at, ohlc=dict(open=100., high=102., low=99., close=100.)) for i in v} for k, v in json.items()}))
        if p == "optionchain/expirylist": return R(dict(status="success", data=["2027-01-07", "2027-01-28"]))
        return R(dict(status="success", data=dict(last_price=100., oc={f"{k}.000000": {t: dict(last_price=3., top_bid_price=2.9, top_ask_price=3.1, oi=50, previous_oi=40, volume=9, implied_volatility=12.) for t in ("ce", "pe")} for k in range(90, 111)})))
@pytest.fixture
def H(tmp_path, monkeypatch):
    h = DH.Dhan(str(tmp_path), http=Http()); h._wait = lambda *a: None; h.master = lambda: None; h.ids = {"SBIN": 3045, "TCS": 11536}; h.com = {"GC=F": ("GOLD", dt.date(2027, 2, 5), 559933)}; return h
def test_only_reading_is_possible(H):
    H.put("1100000000", TOK); src = open(DH.__file__).read()
    for p in ("orders", "super/orders", "positions", "killswitch", "RenewToken"):
        with pytest.raises(DH.Bad): H.call(p, {})
    assert "/orders" not in src and "positions" not in src and len(DH.READ) == 6
def test_the_key_is_checked_kept_apart_and_never_shown(H, tmp_path):
    with pytest.raises(ValueError): H.put("abc", TOK)
    with pytest.raises(ValueError): H.put("1100000000", "short")
    H.h.bad = (dict(errorCode="DH-901"), 401)
    with pytest.raises(ValueError): H.put("1100000000", TOK)
    assert not H.on() and not os.path.exists(H.p); H.h.bad = None; H.stop = 0; assert "जुड़ गया" in H.put(" 1100000000 ", TOK) and H.on() and oct(os.stat(H.p).st_mode)[-3:] == "600" and TOK not in json.dumps(H.view(), default=str) and "11000" not in H.view()["cid"]
    assert DH.Dhan(str(tmp_path)).k["tok"] == TOK; H.drop(); assert not H.on() and not os.path.exists(H.p)
def test_quotes_carry_their_own_time(H):
    H.put("1100000000", TOK); q = H.quotes(["SBIN.NS", "GC=F", "^BSESN", "UNKNOWN.NS"]); assert set(q) >= {"SBIN.NS", "GC=F"} and "UNKNOWN.NS" not in q and q["SBIN.NS"]["p"] == 101 and q["SBIN.NS"]["prev"] == 100 and q["GC=F"]["rs"] and not q["SBIN.NS"]["rs"] and abs(q["SBIN.NS"]["at"] - H.h.now().timestamp()) < 2
def test_token_is_renewed_before_it_ends(H):
    H.put("1100000000", TOK); H.renew(); assert H.k["tok"] == TOK; H.k["exp"] = time.time() + 3600; H.renew(); assert H.k["tok"] == "n" * 200 and H.k["exp"] > time.time() + 80000
def test_the_fresh_key_is_found_under_every_name(H, monkeypatch):
    for J in (dict(token="m" * 200, expiryTime="x"), dict(data=dict(token="m" * 200)), dict(accessToken="m" * 200)):
        H.put("1100000000", TOK); H.k["exp"] = time.time() + 3600; f = H._send; monkeypatch.setattr(H, "_send", lambda *a, **k: J); H.renew(); assert H.k["tok"] == "m" * 200; monkeypatch.setattr(H, "_send", f)
    said = []; H.log = lambda k, t: said.append(t); H.put("1100000000", TOK); H.k["exp"] = time.time() + 3600; monkeypatch.setattr(H, "_send", lambda *a, **k: dict(status="x")); H.renew(); assert H.k["tok"] == TOK and "status" in said[-1]
def test_a_failed_answer_falls_back(H, monkeypatch):
    H.put("1100000000", TOK); Q = D.Quotes(); Q.dh = H; got = []; monkeypatch.setattr(Q, "_one", got.append); Q.pull(["SBIN.NS", "XYZ.NS"]); assert got == ["XYZ.NS"]; H.h.bad = (dict(), 500); got.clear(); Q.pull(["SBIN.NS"]); assert got == ["SBIN.NS"] and "live भाव" in Q.err
def test_mcx_rupee_price_is_not_converted_again():
    Q = D.Quotes(); n = time.time(); Q.c = {"GC=F": dict(p=140000., prev=139000., at=n, got=n, hi=1, lo=1, rs=True), "INR=X": dict(p=90., at=n)}; q, bad = Q.get("COM", "GC=F"); assert not bad and q["p"] == 140000 and Q.real("GC=F")
    Q.c["GC=F"] = dict(p=4000., prev=4000., at=n, got=n, hi=1, lo=1); a = Q.get("COM", "GC=F")[0]["p"]; Q.fac["GC=F"] = 1.1; assert abs(Q.get("COM", "GC=F")[0]["p"] / a - 1.1) < 1e-9 and not Q.real("GC=F")
def test_chain_of_bse_comes_from_dhan(E, H):
    H.put("1100000000", TOK); H.h.now = lambda: E.clock.t; E.dh = H; A = E.arena; E.clock.t = E.clock.t.replace(hour=11, minute=0)
    if not D.nse_open(): pytest.skip("clock")
    c = type(A).chain(A, "SENSEX", None, 5); assert c["S"] == 100 and c["C"][100., 1] == dict(bid=2.9, ask=3.1) and (0., 0) in c["C"]
def test_screen_door(monkeypatch):
    import test_api as T; from fastapi.testclient import TestClient
    c = TestClient(T.app.app); assert c.get("/api/dhan").status_code == 401 and c.post("/api/dhan", json=dict(cid="1", tok="x"), headers=T.H).status_code == 401
SEC = "JBSWY3DPEHPK3PXPJBSWY3DP"
class Auth(Http):
    """Dhan's own sign-in beside the data door."""
    def __init__(s): super().__init__(); s.ans = (dict(accessToken="d" * 200), 200); s.made = []
    def request(s, m, u, params=None, **k):
        if u == DH.AUTH: s.made.append(params); return R(*s.ans)
        return super().request(m, u, **k)
@pytest.fixture
def J(H): H.h = Auth(); H.said = []; H.log = lambda k, t: H.said.append(t); return H
def test_the_day_key_is_made_by_the_app_itself(J):
    assert "ख़ुद बनाएगा" in J.auto("1100000000", "1234", SEC) and J.on() and J.k["tok"] == "d" * 200 and J.view()["auto"] and J.h.made[0]["pin"] == "1234" and len(J.h.made[0]["totp"]) == 6
    shown = json.dumps(J.view(), default=str) + " ".join(J.said); assert SEC not in shown and "1234" not in shown and "d" * 50 not in shown and oct(os.stat(J.p).st_mode)[-3:] == "600"
    J.renew(); assert len(J.h.made) == 1          # still good for hours
    J.h.ans = (dict(accessToken="e" * 200), 200); J.k["exp"] = time.time() - 9; J.renew(); assert J.k["tok"] == "e" * 200 and J.on(); J.renew(); assert len(J.h.made) == 2
    J.err = "token पुराना हो गया या गलत है"; J.stop = time.time() + 300; J.k["try"] = 0; J.renew(); assert J.on() and len(J.h.made) == 3          # refused in the middle of the day: made anew
def test_a_refused_pin_is_not_tried_for_ever(J):
    J.auto("1100000000", "1234", SEC); J.h.ans = (dict(status="error"), 200); J.k["exp"] = 0
    for _ in range(4): J.k["try"] = 0; J.renew()
    assert len(J.h.made) == 3 and "sec" not in J.k and "pin" not in J.k
    J.h.ans = (dict(status="error"), 401)
    with pytest.raises(ValueError) as e: J.auto("1100000000", "9999", SEC)
    assert "9999" not in str(e.value)
    with pytest.raises(ValueError): J.auto("1100000000", "12", SEC)
    with pytest.raises(ValueError): J.auto("1100000000", "1234", "123456")
def test_a_busy_server_costs_nothing(J):
    J.auto("1100000000", "1234", SEC); J.h.ans = (dict(), 503); J.k["exp"] = 0
    for _ in range(4): J.k["try"] = 0; J.renew()
    assert J.k["sec"] == SEC and "no" not in J.k
def test_health_keeps_mcx_and_the_saved_chain(E, monkeypatch):
    h = lambda: {r["n"]: r for r in E.state()["health"]}; E.optv = None; E.s.set("optv", dict(at=time.time())); r = h(); assert r["NSE option chain"]["ok"] and "MCX भाव" in r
    monkeypatch.setattr(E.dn, "dead", lambda: True); r = h(); assert not r["MCX भाव"]["ok"] and r["MCX भाव"]["go"] == "dhan"
