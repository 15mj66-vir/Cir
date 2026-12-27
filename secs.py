"""Candles of single ticks and of 1, 5, 15 and 30 seconds (28 Dec 2026, on the owner's order). Dhan sells no candle shorter than one minute, live or old, so the app writes down every live index price that Dhan sends it and builds these candles itself. They begin on the day this file first ran with the market open; nobody has them for the time before. Kept for three sessions. Reads only.
The prices come from Dhan's live feed (a WebSocket; packets as in Dhan's own dhanhq 2.3.0, marketfeed.py). While the feed is silent the price is asked for every two seconds instead. An index is not traded: its tick is one new value sent by the exchange, not one trade."""
import collections, datetime as dt, glob, json, os, struct, threading, time, urllib.parse
import numpy as np
import data as D
NAMES = {"^NSEI": "NIFTY", "^BSESN": "SENSEX", "^NSEBANK": "BANKNIFTY", "NIFTY_FIN_SERVICE.NS": "FINNIFTY"}; GAP, KEEP, MOST, BARS = 2.2, 3, 90000, 900
FEED = "wss://api-feed.dhan.co"; BYE = {805: "Dhan पर एक साथ बहुत connection खुले हैं", 806: "Data API plan चालू नहीं है", 807: "token पुराना हो गया", 808: "Client ID गलत है", 809: "Dhan ने token नहीं माना"}
def packets(b):
    """[(kind, segment, id, price)] of one message; kind 2 is a tick, 50 a goodbye with its reason in place of the price. Little endian; the header is kind, length, segment, id."""
    R = []; i = 0
    while len(b) - i >= 8:
        k, n, s, d = struct.unpack_from("<BHBI", b, i); size = {2: 16, 6: 16, 50: 10}.get(k, n)
        if k == 2 and len(b) - i >= 16: R.append((2, s, d, round(struct.unpack_from("<f", b, i + 8)[0], 2)))
        if k == 50 and len(b) - i >= 10: R.append((50, s, d, struct.unpack_from("<H", b, i + 8)[0]))
        if size < 8: break
        i += size
    return R
class Secs:
    def __init__(self, E, folder):
        self.E, self.f = E, folder; self.t = {y: collections.deque(maxlen=MOST) for y in NAMES}; self.new = []; self.lock = threading.Lock(); self.err = None; self.live = 0; self.fe = None; self.nt = 0
        for p in sorted(glob.glob(os.path.join(folder, "secs_*.csv")))[-KEEP:]:
            for l in open(p):
                try: y, t, v = l.split(","); self.t[y].append((float(t), float(v)))
                except (ValueError, KeyError): pass          # a line cut short by a restart
    def add(self, y, p, t=None):
        """One price as it arrives; outside the session or older than the last one it is not kept."""
        t = t or time.time(); q = self.t.get(y)
        if q is None or p <= 0 or not D.nse_open(dt.datetime.fromtimestamp(t, D.IST)): return
        with self.lock:
            if q and t <= q[-1][0]: return
            q.append((t, p)); self.new.append((y, t, p))
    def fresh(self): return time.time() - self.live < 6
    def asked(self, y, p):
        """A price that was asked for: written down only while the live feed is silent, so that no price stands twice."""
        if not self.fresh(): self.add(y, p)
    def tick(self, y, p):
        self.live = time.time(); self.nt += 1; q = self.t.get(y); self.add(y, p, max(self.live, q[-1][0] + .001) if q else None)
    def save(self):
        with self.lock: L, self.new = self.new, []
        if not L: return
        with open(os.path.join(self.f, f"secs_{D.now().date()}.csv"), "a") as f: f.writelines(f"{y},{t:.3f},{p}\n" for y, t, p in L)
        for p in sorted(glob.glob(os.path.join(self.f, "secs_*.csv")))[:-KEEP]: os.remove(p)
    def run(self):
        n = 0
        while True:
            on = D.nse_open() and self.E.dn.on()
            try:
                if on and not self.fresh(): self.E.dn.quotes(list(NAMES)); self.err = None          # every price Dhan sends reaches add() through dhan.py
                n += 1
                if n % 20 == 0 or not on: self.save()
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:80]
            time.sleep(GAP if on else 20)
    def feed(self, connect=None):
        """One life of the live feed: joined, the four indices asked for, read until it ends or the market closes. The address holds the key, so no error text of the connection is ever kept."""
        from dhan import IDX
        if connect is None: from websockets.sync.client import connect
        k = self.E.dn.k; ids = {IDX[y]: y for y in NAMES}
        with connect(FEED + "?" + urllib.parse.urlencode(dict(version=2, token=k["tok"], clientId=k["cid"], authType=2)), open_timeout=15) as w:
            w.send(json.dumps(dict(RequestCode=15, InstrumentCount=len(ids), InstrumentList=[dict(ExchangeSegment="IDX_I", SecurityId=str(i)) for i in ids])))
            while D.nse_open():
                b = w.recv(timeout=30)
                if isinstance(b, str): continue
                for kind, seg, i, v in packets(b):
                    if kind == 50: raise ConnectionError(BYE.get(v, f"Dhan ने feed बंद की ({v})"))
                    if seg == 0 and i in ids and v > 0: self.tick(ids[i], v); self.fe = None
    def listen(self):
        n = 0
        while True:
            if not (D.nse_open() and self.E.dn.on()): n = 0; time.sleep(5); continue
            a = self.nt
            try: self.feed()
            except ConnectionError as e: self.fe = str(e) if type(e) is ConnectionError else "live feed टूटी"
            except Exception as e: self.fe = "live feed नहीं जुड़ी: " + type(e).__name__
            n = 0 if self.nt > a else n + 1; time.sleep(min(60, 3 * 2 ** min(n, 5)))
    def ticks(self, y):
        """Every tick as a candle from the price before it to its own."""
        with self.lock: q = self.t.get(y) or (); q = [q[i] for i in range(max(0, len(q) - BARS), len(q))]
        if not q: return [], *(np.zeros(0) for _ in range(5))
        T = [round(t, 3) for t, _ in q]; c = np.array([p for _, p in q]); o = np.r_[c[0], c[:-1]]; j = np.r_[False, np.diff(T) > 3600]; o[j] = c[j]; return T, o, np.maximum(o, c), np.minimum(o, c), c, np.zeros(len(c))
    def bars(self, y, k):
        """(times, open, high, low, close, volume) of k-second candles; seconds without a price make no candle. An index has no volume."""
        B = {}
        with self.lock:
            for t, p in reversed(self.t.get(y) or ()):
                a = int(t // k) * k
                if a not in B and len(B) == BARS: break
                B.setdefault(a, []).append(p)
        T = list(B)[::-1]; V = [B[a][::-1] for a in T]
        if not T: return [], *(np.zeros(0) for _ in range(5))
        if k == 1: V = [([V[i - 1][-1]] if i and T[i] - T[i - 1] <= 3 else []) + v for i, v in enumerate(V)]          # a second often holds one price only: its candle begins where the last one ended
        return T, *(np.array(x, float) for x in ([v[0] for v in V], [max(v) for v in V], [min(v) for v in V], [v[-1] for v in V], [0] * len(V)))
    def health(self): return dict(err=self.err, feed=self.fresh(), fe=self.fe, got=self.nt, n={NAMES[y]: len(q) for y, q in self.t.items()})
