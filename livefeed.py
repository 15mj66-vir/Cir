"""Live NSE, BSE and MCX prices from Dhan's market feed (WebSocket v2).

Read-only: this module never places or changes an order. It needs a Dhan client id, an access token
and an active Dhan Data API plan. Without them it stays off and the app keeps using delayed prices.
"""
import collections, csv, datetime as dt, io, json, struct, threading, time
import requests

WSS = "wss://api-feed.dhan.co?version=2&token={t}&clientId={c}&authType=2"
SCRIP = "https://images.dhan.co/api-data/api-scrip-master.csv"
SEG = {0: "IDX_I", 1: "NSE_EQ", 2: "NSE_FNO", 3: "NSE_CURRENCY", 4: "BSE_EQ", 5: "MCX_COMM", 7: "BSE_CURRENCY", 8: "BSE_FNO"}
EXCH = {"IDX_I": "सूचकांक", "NSE_EQ": "NSE", "NSE_FNO": "NSE", "BSE_EQ": "BSE", "BSE_FNO": "BSE", "MCX_COMM": "MCX"}
TICKER, QUOTE, UNSUB, DISCONNECT = 15, 17, 16, 12
WHY = {805: "Dhan पर एक साथ बहुत सारे live connection खुले हैं", 806: "Dhan में Data API का plan चालू नहीं है",
       807: "Dhan का token पुराना हो गया", 808: "Dhan Client ID गलत है", 809: "Dhan ने login नहीं माना (token जाँचें)"}
# Indices: Dhan security ids in segment IDX_I.
INDICES = [("NIFTY 50", "13"), ("BANK NIFTY", "25"), ("FIN NIFTY", "27"), ("MIDCAP NIFTY", "442"), ("SENSEX", "51"), ("BANKEX", "69"), ("INDIA VIX", "21"), ("GIFT NIFTY", "5024")]
TAPE = ("IDX_I:13", "IDX_I:25", "IDX_I:51")   # NIFTY, BANK NIFTY, SENSEX
MCX = ("CRUDEOIL", "NATURALGAS", "GOLD", "GOLDM", "SILVER", "SILVERM", "COPPER", "ZINC", "ALUMINIUM", "LEAD")

def parse(buf):
    """One binary packet -> dict, or None for packets the app does not use."""
    if len(buf) < 8: return None
    code, _len, seg, sid = struct.unpack("<BHBI", buf[:8]); key = f"{SEG.get(seg, seg)}:{sid}"
    if code == 2 and len(buf) >= 16:   # ticker: LTP, last trade time
        ltp, ltt = struct.unpack("<fI", buf[8:16]); return dict(kind="tick", key=key, ltp=round(ltp, 2), ltt=ltt)
    if code == 4 and len(buf) >= 50:   # quote: LTP, qty, time, avg, volume, sell qty, buy qty, open, close, high, low
        ltp, _q, ltt, avg, vol, _s, _b, o, c, h, l = struct.unpack("<fhIfIIIffff", buf[8:50])
        return dict(kind="tick", key=key, ltp=round(ltp, 2), ltt=ltt, avg=round(avg, 2), vol=vol, open=round(o, 2), high=round(h, 2), low=round(l, 2))
    if code == 6 and len(buf) >= 16:   # previous close
        pc, _oi = struct.unpack("<fI", buf[8:16]); return dict(kind="prev", key=key, prev=round(pc, 2))
    if code == 50 and len(buf) >= 10:
        return dict(kind="bye", code=struct.unpack("<H", buf[8:10])[0])
    return None

def subscribe_msgs(items, code):
    """Dhan takes at most 100 instruments per subscribe message."""
    out = []
    for i in range(0, len(items), 100):
        part = items[i:i + 100]
        out.append(json.dumps(dict(RequestCode=code, InstrumentCount=len(part), InstrumentList=[dict(ExchangeSegment=s, SecurityId=str(x)) for s, x in part])))
    return out

def pick_instruments(rows, stocks, today=None):
    """From Dhan's scrip master: the given NSE stocks on BSE too, and the nearest-month MCX futures.
    rows: dicts with SEM_EXM_EXCH_ID, SEM_SEGMENT, SEM_SMST_SECURITY_ID, SEM_INSTRUMENT_NAME, SEM_TRADING_SYMBOL, SEM_EXPIRY_DATE."""
    today = today or dt.date.today(); bse, mcx = {}, {}
    for r in rows:
        ex, seg, sid, ins, sym = (r.get(k, "").strip() for k in ("SEM_EXM_EXCH_ID", "SEM_SEGMENT", "SEM_SMST_SECURITY_ID", "SEM_INSTRUMENT_NAME", "SEM_TRADING_SYMBOL"))
        if ex == "BSE" and seg == "E" and sym in stocks: bse[sym] = sid
        elif ex == "MCX" and ins == "FUTCOM":
            u = sym.split("-")[0]
            if u not in MCX: continue
            try: e = dt.date.fromisoformat(r.get("SEM_EXPIRY_DATE", "")[:10])
            except ValueError: continue
            if e >= today and (u not in mcx or e < mcx[u][1]): mcx[u] = (sid, e)
    return bse, {u: (sid, e.isoformat()) for u, (sid, e) in mcx.items()}

class LiveFeed:
    def __init__(self, stocks, connect=None, fetch=None):
        """stocks: {symbol: NSE security id}. connect/fetch can be replaced in tests."""
        self.stocks = stocks; self._connect = connect; self._fetch = fetch or (lambda: requests.get(SCRIP, timeout=60).text)
        self.ticks, self.names, self.lock = {}, {}, threading.Lock(); self.tape = {}   # tape: every price of the watched keys, for candles as short as 5 seconds
        self.on = False; self.connected = False; self.error = None; self.since = None; self.last = 0; self.count = 0
        self.cid = self.token = None; self.ws = None; self.th = None; self.list_day = None; self.items = []

    # ---------- instruments ----------
    def build_list(self):
        items = [("IDX_I", x) for _, x in INDICES] + [("NSE_EQ", x) for x in self.stocks.values()]
        names = {f"IDX_I:{x}": (n, "सूचकांक") for n, x in INDICES}; names.update({f"NSE_EQ:{x}": (s, "NSE") for s, x in self.stocks.items()})
        try:
            rows = csv.DictReader(io.StringIO(self._fetch())); bse, mcx = pick_instruments(rows, set(self.stocks))
            items += [("BSE_EQ", x) for x in bse.values()] + [("MCX_COMM", x) for x, _ in mcx.values()]
            names.update({f"BSE_EQ:{x}": (s, "BSE") for s, x in bse.items()}); names.update({f"MCX_COMM:{x}": (f"{u} {e[8:10]}-{e[5:7]}", "MCX") for u, (x, e) in mcx.items()})
        except Exception as e: self.error = f"BSE/MCX की सूची नहीं मिली ({type(e).__name__}); NSE और सूचकांक चलेंगे"
        self.items, self.names, self.list_day = items, names, dt.date.today()

    # ---------- connection ----------
    def start(self, cid, token):
        if self.on and (cid, token) == (self.cid, self.token): return
        self.stop(); self.cid, self.token, self.on = cid, token, True
        self.th = threading.Thread(target=self._loop, daemon=True, name="livefeed"); self.th.start()
    def stop(self):
        self.on = False; ws = self.ws
        if ws:
            try: ws.send(json.dumps(dict(RequestCode=DISCONNECT))); ws.close()
            except Exception: pass
        self.connected = False

    def _open(self):
        if self._connect: return self._connect(WSS.format(t=self.token, c=self.cid))
        import websocket   # websocket-client
        return websocket.create_connection(WSS.format(t=self.token, c=self.cid), timeout=30)

    def _loop(self):
        wait = 2
        while self.on:
            try:
                if self.list_day != dt.date.today(): self.build_list()
                self.ws = ws = self._open(); self.connected, self.since = True, time.time()
                idx = [x for x in self.items if x[0] == "IDX_I"]; rest = [x for x in self.items if x[0] != "IDX_I"]
                for m in subscribe_msgs(idx, TICKER) + subscribe_msgs(rest, QUOTE): ws.send(m)
                wait = 2
                while self.on:
                    buf = ws.recv()
                    if isinstance(buf, str) or not buf: continue
                    if self.handle(buf) == "bye": break
            except Exception as e:
                if self.on: self.error = f"Live data टूटा ({type(e).__name__}); {wait} सेकंड में दोबारा जुड़ रहा है"
            self.connected = False
            try: self.ws and self.ws.close()
            except Exception: pass
            if self.on: time.sleep(wait); wait = min(wait * 2, 60)

    def handle(self, buf):
        p = parse(buf)
        if not p: return None
        if p["kind"] == "bye":
            self.error = WHY.get(p["code"], f"Dhan ने connection बंद किया (code {p['code']})")
            if p["code"] in (806, 807, 808, 809): self.on = False   # retrying will not help until the owner fixes it
            return "bye"
        with self.lock:
            t = self.ticks.setdefault(p["key"], {})
            if p["kind"] == "prev": t["prev"] = p["prev"]
            else: t.update({k: v for k, v in p.items() if k not in ("kind", "key")}, at=time.time())
            if p["kind"] == "tick" and p["key"] in TAPE: self.tape.setdefault(p["key"], collections.deque(maxlen=40000)).append((time.time(), p["ltp"]))
        self.last = time.time(); self.count += 1; self.error = None
        return None

    # ---------- reading ----------
    def candles(self, key, sec, n=80):
        """[open, high, low, close] of the last n candles of `sec` seconds, built from the ticks themselves; the last one is still forming."""
        with self.lock: T = list(self.tape.get(key) or [])
        out, last = [], None
        for t, p in T:
            k = int(t // sec)
            if k != last: out.append([p, p, p, p]); last = k
            else: c = out[-1]; c[1] = max(c[1], p); c[2] = min(c[2], p); c[3] = p
        return out[-n:]
    def quote(self, key, fresh=20):
        t = self.ticks.get(key)
        if t and t.get("ltp") and time.time() - t.get("at", 0) < fresh:
            return dict(ltp=t["ltp"], bid=None, ask=None, at=t.get("ltt") or t["at"], src="Dhan live")
        return None
    def board(self):
        """Rows for the screen, grouped by exchange."""
        out = {}
        with self.lock:
            for k, (name, ex) in self.names.items():
                t = self.ticks.get(k) or {}; ltp, pc = t.get("ltp"), t.get("prev")
                out.setdefault(ex, []).append(dict(name=name, ltp=ltp, chg=round(100 * (ltp - pc) / pc, 2) if ltp and pc else None, high=t.get("high"), low=t.get("low"), vol=t.get("vol"), age=round(time.time() - t["at"]) if t.get("at") else None))
        return out
    def status(self):
        live = self.connected and time.time() - self.last < 30
        by = {}
        for k in self.names:
            ex = self.names[k][1]; t = self.ticks.get(k) or {}
            if time.time() - t.get("at", 0) < 60: by[ex] = by.get(ex, 0) + 1
        return dict(on=self.on, connected=self.connected, live=live, error=self.error, since=self.since, last=self.last, count=self.count,
                    instruments=len(self.items), fresh=by, total={ex: sum(1 for v in self.names.values() if v[1] == ex) for ex in ("सूचकांक", "NSE", "BSE", "MCX")})
