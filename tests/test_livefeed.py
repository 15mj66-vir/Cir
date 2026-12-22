import json, struct, time, datetime as dt, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import livefeed as lf

def hdr(code, seg, sid, n): return struct.pack("<BHBI", code, n, seg, sid)
def tick(seg, sid, ltp, t=1797900000): return hdr(2, seg, sid, 16) + struct.pack("<fI", ltp, t)
def prev(seg, sid, pc): return hdr(6, seg, sid, 16) + struct.pack("<fI", pc, 0)
def quote(seg, sid, ltp): return hdr(4, seg, sid, 50) + struct.pack("<fhIfIIIffff", ltp, 10, 1797900000, ltp, 12345, 1, 2, ltp - 5, ltp - 10, ltp + 7, ltp - 9)
def bye(code): return hdr(50, 0, 0, 10) + struct.pack("<H", code)

def test_parse_packets():
    p = lf.parse(tick(0, 13, 25562.55)); assert p["key"] == "IDX_I:13" and abs(p["ltp"] - 25562.55) < .01
    q = lf.parse(quote(5, 4321, 6100.0)); assert q["key"] == "MCX_COMM:4321" and q["vol"] == 12345 and q["high"] == 6107.0
    assert lf.parse(prev(4, 500325, 1400.0))["prev"] == 1400.0
    assert lf.parse(bye(807)) == dict(kind="bye", code=807) and lf.parse(b"\x01") is None

def test_subscribe_chunks_of_100():
    m = lf.subscribe_msgs([("NSE_EQ", i) for i in range(230)], lf.QUOTE)
    assert len(m) == 3 and [json.loads(x)["InstrumentCount"] for x in m] == [100, 100, 30] and json.loads(m[0])["RequestCode"] == 17
    assert json.loads(m[0])["InstrumentList"][0] == {"ExchangeSegment": "NSE_EQ", "SecurityId": "0"}

ROWS = [dict(SEM_EXM_EXCH_ID="BSE", SEM_SEGMENT="E", SEM_SMST_SECURITY_ID="500325", SEM_INSTRUMENT_NAME="EQUITY", SEM_TRADING_SYMBOL="RELIANCE", SEM_EXPIRY_DATE=""),
        dict(SEM_EXM_EXCH_ID="MCX", SEM_SEGMENT="M", SEM_SMST_SECURITY_ID="111", SEM_INSTRUMENT_NAME="FUTCOM", SEM_TRADING_SYMBOL="CRUDEOIL-16Feb2027-FUT", SEM_EXPIRY_DATE="2027-02-16 23:30:00"),
        dict(SEM_EXM_EXCH_ID="MCX", SEM_SEGMENT="M", SEM_SMST_SECURITY_ID="110", SEM_INSTRUMENT_NAME="FUTCOM", SEM_TRADING_SYMBOL="CRUDEOIL-19Jan2027-FUT", SEM_EXPIRY_DATE="2027-01-19 23:30:00"),
        dict(SEM_EXM_EXCH_ID="MCX", SEM_SEGMENT="M", SEM_SMST_SECURITY_ID="109", SEM_INSTRUMENT_NAME="FUTCOM", SEM_TRADING_SYMBOL="CRUDEOIL-17Dec2026-FUT", SEM_EXPIRY_DATE="2026-12-17 23:30:00"),
        dict(SEM_EXM_EXCH_ID="MCX", SEM_SEGMENT="M", SEM_SMST_SECURITY_ID="200", SEM_INSTRUMENT_NAME="OPTFUT", SEM_TRADING_SYMBOL="GOLD-27Jan2027-120000-CE", SEM_EXPIRY_DATE="2027-01-27")]

def test_pick_nearest_mcx_and_bse():
    bse, mcx = lf.pick_instruments(ROWS, {"RELIANCE"}, dt.date(2026, 12, 22))
    assert bse == {"RELIANCE": "500325"} and mcx == {"CRUDEOIL": ("110", "2027-01-19")}

class FakeWS:
    def __init__(self, msgs): self.msgs, self.sent = list(msgs), []
    def send(self, m): self.sent.append(m)
    def recv(self):
        if not self.msgs: time.sleep(.05); return ""
        return self.msgs.pop(0)
    def close(self): pass

def csv_text():
    import csv, io; f = io.StringIO(); w = csv.DictWriter(f, list(ROWS[0])); w.writeheader(); w.writerows(ROWS); return f.getvalue()

def test_feed_end_to_end_and_stops_on_bad_token():
    ws = FakeWS([prev(0, 13, 25728.55), tick(0, 13, 25562.55), quote(4, 500325, 1410.0), quote(5, 110, 6100.0), bye(807)])
    f = lf.LiveFeed({"RELIANCE": "2885"}, connect=lambda url: ws, fetch=csv_text)
    f.start("1000000001", "tok"); t0 = time.time()
    while f.on and time.time() - t0 < 5: time.sleep(.05)
    assert not f.on and "token" in f.error
    subs = [json.loads(m) for m in ws.sent]; segs = {i["ExchangeSegment"] for s in subs for i in s["InstrumentList"]}
    assert segs == {"IDX_I", "NSE_EQ", "BSE_EQ", "MCX_COMM"}
    b = f.board(); nifty = next(r for r in b["सूचकांक"] if r["name"] == "NIFTY 50")
    assert abs(nifty["ltp"] - 25562.55) < .01 and nifty["chg"] == -0.65
    assert b["BSE"][0]["ltp"] == 1410.0 and b["MCX"][0]["name"] == "CRUDEOIL 19-01" and b["MCX"][0]["ltp"] == 6100.0
    assert f.quote("BSE_EQ:500325")["src"] == "Dhan live" and f.quote("NSE_EQ:2885") is None
    st = f.status(); assert st["total"] == {"सूचकांक": 8, "NSE": 1, "BSE": 1, "MCX": 1} and st["fresh"]["MCX"] == 1

def test_feed_survives_missing_scrip_list():
    ws = FakeWS([tick(1, 2885, 1405.0), bye(806)])
    def boom(): raise OSError("no net")
    f = lf.LiveFeed({"RELIANCE": "2885"}, connect=lambda url: ws, fetch=boom); f.start("c", "t"); t0 = time.time()
    while f.on and time.time() - t0 < 5: time.sleep(.05)
    assert "Data API" in f.error and f.ticks["NSE_EQ:2885"]["ltp"] == 1405.0

def test_advisor_picks_best_passing_strategy_and_speaks():
    import advisor, strategies as st
    m = dict(nifty=25562.55, vix=13.61, vix_rank=.46, regime="strong_bull", side="mid", squeeze=True, breakdown=False, phase="still", rsi=52.9, thrust=False)
    a = advisor.advise(m, ["noise_break", "day_pullback"], 25562.55, 1 / 252, 2.0)
    ok = [r for r in a["ranked"] if r["ok"]]
    assert a["best"] == ok[0] and all(r["rr"] >= 2.0 and r["exp"] > 0 for r in ok)
    assert all(ok[i]["exp"] >= ok[i + 1]["exp"] for i in range(len(ok) - 1))
    assert a["greeks"]["strike"] == 25550 and 0 < a["greeks"]["ce"]["delta"] < 1 and a["greeks"]["pe"]["delta"] < 0
    assert a["best"]["name"] in a["say"] and "पक्की भविष्यवाणी नहीं" in a["say"]
    assert advisor.advise(m, [], 25562.55, 1 / 252, 99)["best"] is None
