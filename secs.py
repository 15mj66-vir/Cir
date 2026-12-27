"""Candles of single ticks and of 1, 5, 15 and 30 seconds (28 Dec 2026, on the owner's order): the four indices and every NSE share. Dhan sells no candle shorter than one minute, live or old, so the app writes down every live price that Dhan sends it and builds these candles itself. They begin when the feed first ran with the market open; nobody has them for the time before. Reads only.
The prices come from Dhan's live feed (WebSockets; packets as in Dhan's own dhanhq 2.3.0, marketfeed.py), one line for the indices and one for the shares, so that a flood in shares never holds up NIFTY. While the index line is silent its price is asked for every two seconds instead. An index is not traded: its tick is one new value sent by the exchange. A share's tick is one packet with new trades in it; Dhan may put several trades in one.
Where they are kept: the server has 1 GB of memory and a lasting disk of 500 MB, most of it in use, so memory holds one minute only and the rest is on disk, twelve bytes a tick, three sessions. Indices and F&O shares on the lasting disk, other shares on the machine's own, which is emptied at every new version of the app. Each has a ceiling: the oldest day goes first, and when today alone reaches it, writing stops. The app's own records always come first."""
import datetime as dt, json, os, shutil, struct, tempfile, threading, time, urllib.parse
from array import array
import numpy as np
import data as D
NAMES = {"^NSEI": "NIFTY", "^BSESN": "SENSEX", "^NSEBANK": "BANKNIFTY", "NIFTY_FIN_SERVICE.NS": "FINNIFTY"}; GAP, DAYS, BARS, READ, REC = 2.2, 3, 900, 60000, np.dtype([("t", "<u4"), ("p", "<f4"), ("v", "<f4")])
FEED = "wss://api-feed.dhan.co"; BYE = {805: "Dhan पर एक साथ बहुत connection खुले हैं", 806: "Data API plan चालू नहीं है", 807: "token पुराना हो गया", 808: "Client ID गलत है", 809: "Dhan ने token नहीं माना"}
SIZE = {2: 16, 4: 50, 5: 12, 6: 16, 7: 8, 8: 162, 50: 10}
def packets(b):
    """[(kind, segment, id, price, quantity of the last trade, volume of the day)] of one message; kind 2 is a tick, 4 a quote, 50 a goodbye with its reason in place of the price. Little endian; the header is kind, length, segment, id."""
    R = []; i = 0
    while len(b) - i >= 8:
        k, n, s, d = struct.unpack_from("<BHBI", b, i); z = SIZE.get(k, n)
        if z < 8 or len(b) - i < z: break
        if k == 2: R.append((2, s, d, struct.unpack_from("<f", b, i + 8)[0], 0, 0))
        elif k == 4: p, q, _, _, v = struct.unpack_from("<fHIfI", b, i + 8); R.append((4, s, d, p, q, v))
        elif k == 50: R.append((50, s, d, struct.unpack_from("<H", b, i + 8)[0], 0, 0))
        i += z
    return R
def midnight(d): return dt.datetime(d.year, d.month, d.day, tzinfo=D.IST).timestamp()
class Store:
    """Ticks on disk, a folder a day and a file a name, with the last minute in memory."""
    def __init__(self, root, cap, spare=0):
        self.r, self.cap, self.spare = root, cap, spare; self.b = {}; self.last = {}; self.lock = threading.Lock(); self.full = False; os.makedirs(root, exist_ok=True); self.turn(D.now().date()); self.use = {d: sum(f.stat().st_size for f in os.scandir(os.path.join(root, d))) for d in self.days()}
    def days(self): return sorted(d for d in os.listdir(self.r) if len(d) == 10 and d[4] == "-")
    def turn(self, d): self.d = d; self.t0 = midnight(d); self.last = {}
    def put(self, y, t, p, v=0.):
        """One tick at time t; a time not after the last one is moved just behind it, so every tick has its own place."""
        with self.lock:
            m = int(1000 * (t - self.t0))
            if m >= 86400000: self._flush(); self.turn(dt.datetime.fromtimestamp(t, D.IST).date()); m = int(1000 * (t - self.t0))
            m = max(m, self.last.get(y, -1) + 1); self.last[y] = m; b = self.b.get(y)
            if b is None: b = self.b[y] = (array("I"), array("f"), array("f"))
            b[0].append(m); b[1].append(p); b[2].append(v)
    def flush(self):
        with self.lock: self._flush()
    def _flush(self):
        L = [(y, b) for y, b in self.b.items() if b[0]]; self.b = {}
        if not L: return
        n = sum(len(b[0]) for _, b in L) * REC.itemsize; D_ = self.days(); k = self.d.isoformat()
        while D_ and D_[0] != k and (len([x for x in D_ if x != k]) > DAYS or sum(self.use.values()) + n > self.cap): x = D_.pop(0); shutil.rmtree(os.path.join(self.r, x), ignore_errors=True); self.use.pop(x, None)
        self.full = sum(self.use.values()) + n > self.cap or shutil.disk_usage(self.r).free - n < self.spare
        if self.full: return
        f = os.path.join(self.r, k); os.makedirs(f, exist_ok=True)
        for y, b in L:
            a = np.empty(len(b[0]), REC); a["t"], a["p"], a["v"] = b
            with open(os.path.join(f, y), "ab") as h: h.write(a.tobytes())
        self.use[k] = self.use.get(k, 0) + n
    def read(self, y, n=READ):
        """The last n ticks as (time, price, volume)."""
        with self.lock:
            b = self.b.get(y); R = []; z = REC.itemsize
            if b and b[0]: a = np.empty(len(b[0]), REC); a["t"], a["p"], a["v"] = b; R.append((self.t0, a))
            for d in reversed(self.days()):
                if sum(len(a) for _, a in R) >= n: break
                f = os.path.join(self.r, d, y)
                if not os.path.exists(f): continue
                with open(f, "rb") as h: s = os.path.getsize(f) // z; h.seek(max(0, s - n) * z); R.append((midnight(dt.date.fromisoformat(d)), np.frombuffer(h.read(min(s, n) * z), REC)))
        if not R: return (np.zeros(0),) * 3
        R = R[::-1]; return np.concatenate([m + a["t"] / 1000 for m, a in R])[-n:], np.round(np.concatenate([a["p"] for _, a in R]).astype(float), 2)[-n:], np.concatenate([a["v"] for _, a in R]).astype(float)[-n:]
    def mb(self): return round(sum(self.use.values()) / 1e6, 1)
class Secs:
    def __init__(self, E, folder, own=None):
        self.E = E; self.K = Store(os.path.join(folder, "ticks"), 90e6, 60e6); self.O = Store(own or tempfile.mkdtemp(prefix="ticks_"), 400e6, 300e6); self.err = None; self.live = 0; self.fe = None; self.nt = 0; self.sfe = None; self.sn = 0; self.sat = 0; self.names = 0; self.most = 4900; self.vol = {}; self.fo = set()
    def of(self, y): return self.K if y in NAMES or y in self.fo else self.O
    # ---------- indices ----------
    def add(self, y, p, t=None):
        """One index price as it arrives; outside the session it is not kept."""
        t = t or time.time()
        if y in NAMES and p > 0 and D.nse_open(dt.datetime.fromtimestamp(t, D.IST)): self.K.put(y, t, p)
    def fresh(self): return time.time() - self.live < 6
    def asked(self, y, p):
        """A price that was asked for: written down only while the live feed is silent, so that no price stands twice."""
        if not self.fresh(): self.add(y, p)
    def tick(self, y, p): self.live = time.time(); self.nt += 1; self.fe = None; self.add(y, p)
    # ---------- shares ----------
    def trade(self, y, p, q, v):
        """A packet of a share: a tick when its volume has grown; the rest is only the order book moving."""
        self.sat = time.time(); a = self.vol.get(y); self.vol[y] = v
        if a is None or v < a: a = v - q if a is None else 0
        if p > 0 and v > a: self.sn += 1; self.sfe = None; self.of(y).put(y, self.sat, p, v - a)
    def shares(self):
        """{Dhan's number: name} of every share the app knows, F&O first; the list is cut only when the machine cannot keep up."""
        dn = self.E.dn; dn.master(); L = (getattr(self.E, "arena", None) and self.E.arena.fo.get("L")) or {}
        if L: self.fo = {s + ".NS" for s in L if s in dn.ids}
        N = sorted((s for s in self.E.H.names if s in dn.ids), key=lambda s: s + ".NS" not in self.fo); return {dn.ids[s]: s + ".NS" for s in N[:self.most]}
    # ---------- the line ----------
    def line(self, seg, code, ids, got, connect=None):
        """One life of a live line: joined, the names asked for, read until it ends or the market closes. The address holds the key, so no error text of the connection is ever kept."""
        if connect is None: from websockets.sync.client import connect
        k = self.E.dn.k; I = [dict(ExchangeSegment="IDX_I" if seg == 0 else "NSE_EQ", SecurityId=str(i)) for i in ids]
        with connect(FEED + "?" + urllib.parse.urlencode(dict(version=2, token=k["tok"], clientId=k["cid"], authType=2)), open_timeout=15) as w:
            for i in range(0, len(I), 100): w.send(json.dumps(dict(RequestCode=code, InstrumentCount=len(I[i:i + 100]), InstrumentList=I[i:i + 100])))
            while D.nse_open():
                b = w.recv(timeout=30)
                if isinstance(b, str): continue
                for kind, s, i, p, q, v in packets(b):
                    if kind == 50: raise ConnectionError(BYE.get(p, f"Dhan ने feed बंद की ({p})"))
                    if s == seg and i in ids and p > 0: got(ids[i], round(p, 2), q, v) if kind == 4 else got(ids[i], round(p, 2)) if kind == 2 and seg == 0 else None
    def feed(self, connect=None):
        from dhan import IDX
        self.line(0, 15, {IDX[y]: y for y in NAMES}, self.tick, connect)
    def sfeed(self, connect=None): ids = self.shares(); self.names = len(ids); self.line(1, 17, ids, self.trade, connect)
    def keepup(self, go, count, say, cut=False):
        """The line is joined again whenever it ends, with longer and longer waits while nothing comes."""
        n = short = 0
        while True:
            if not (D.nse_open() and self.E.dn.on()): n = 0; time.sleep(5); continue
            a, t = count(), time.time(); w = None
            try: go()
            except ConnectionError as e: w = str(e) if type(e) is ConnectionError else "live feed टूटी"
            except Exception as e: w = "live feed नहीं जुड़ी: " + type(e).__name__
            if w: say(w)
            got = count() > a; n = 0 if got else n + 1; short = short + 1 if w and got and time.time() - t < 600 else 0
            if cut and short >= 3: self.most = max(250, min(self.most, self.names) // 2); short = 0          # thrown off three times running while prices came: too much for this machine
            time.sleep(min(60, 7 * 2 ** min(n, 4)))
    def listen(self): self.keepup(self.feed, lambda: self.nt, lambda w: setattr(self, "fe", w))
    def slisten(self): self.keepup(self.sfeed, lambda: self.sn, lambda w: setattr(self, "sfe", w), True)
    def save(self): self.K.flush(); self.O.flush()
    def run(self):
        at = 0; day = None
        while True:
            on = D.nse_open() and self.E.dn.on()
            try:
                if D.now().date() != day: day = D.now().date(); self.vol = {}
                if on and not self.fresh(): self.E.dn.quotes(list(NAMES)); self.err = None          # every price Dhan sends reaches asked() through dhan.py
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:80]
            try:
                if time.time() - at > 55: at = time.time(); self.save()
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:80]
            time.sleep(GAP if on else 20)
    # ---------- candles ----------
    def series(self, y, n=READ):
        a = self.of(y).read(y, n); b = (self.O if self.of(y) is self.K else self.K).read(y, n) if y not in NAMES else a
        return a if len(a[0]) >= len(b[0]) else b          # a share that has just entered or left F&O
    def ticks(self, y):
        """Every tick as a candle from the price before it to its own."""
        t, c, v = self.series(y, BARS)
        if not len(t): return [], *(np.zeros(0) for _ in range(5))
        T = np.round(t, 3); o = np.r_[c[0], c[:-1]]; j = np.r_[False, np.diff(T) > 3600]; o[j] = c[j]; return T.tolist(), o, np.maximum(o, c), np.minimum(o, c), c, v
    def bars(self, y, k):
        """(times, open, high, low, close, volume) of k-second candles; seconds without a price make no candle. An index has no volume."""
        t, p, v = self.series(y)
        if not len(t): return [], *(np.zeros(0) for _ in range(5))
        b = (t // k).astype(np.int64) * k; i = np.r_[0, np.flatnonzero(np.diff(b)) + 1]; z = np.r_[i[1:], len(b)] - 1; T, o, h, l, c, w = b[i], p[i], np.maximum.reduceat(p, i), np.minimum.reduceat(p, i), p[z], np.add.reduceat(v, i)
        if k == 1: q = np.r_[False, np.diff(T) <= 3]; o = np.where(q, np.r_[o[0], c[:-1]], o); h, l = np.maximum(h, o), np.minimum(l, o)          # a second often holds one price only: its candle begins where the last one ended
        return T[-BARS:].tolist(), *(x[-BARS:] for x in (o, h, l, c, w))
    def health(self): return dict(err=self.err, feed=self.fresh(), fe=self.fe, got=self.nt, shares=dict(on=time.time() - self.sat < 6, fe=self.sfe, names=self.names, got=self.sn, fo=len(self.fo)), disk=[self.K.mb(), self.O.mb()], full=[self.K.full, self.O.full])
