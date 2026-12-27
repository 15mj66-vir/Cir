"""Candles of 5, 15 and 30 seconds (28 Dec 2026, on the owner's order). Dhan sells no candle shorter than one minute, live or old, so the app writes down every live index price that Dhan sends it and builds these candles itself. They begin on the day this file first ran with the market open; nobody has them for the time before. Kept for five sessions. Reads only."""
import collections, datetime as dt, glob, os, threading, time
import numpy as np
import data as D
NAMES = {"^NSEI": "NIFTY", "^BSESN": "SENSEX", "^NSEBANK": "BANKNIFTY", "NIFTY_FIN_SERVICE.NS": "FINNIFTY"}; GAP, KEEP = 2.2, 5
class Secs:
    def __init__(self, E, folder):
        self.E, self.f = E, folder; self.t = {y: collections.deque(maxlen=12000 * KEEP) for y in NAMES}; self.new = []; self.lock = threading.Lock(); self.err = None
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
    def save(self):
        with self.lock: L, self.new = self.new, []
        if not L: return
        with open(os.path.join(self.f, f"secs_{D.now().date()}.csv"), "a") as f: f.writelines(f"{y},{t:.1f},{p}\n" for y, t, p in L)
        for p in sorted(glob.glob(os.path.join(self.f, "secs_*.csv")))[:-KEEP]: os.remove(p)
    def run(self):
        n = 0
        while True:
            on = D.nse_open() and self.E.dn.on()
            try:
                if on: self.E.dn.quotes(list(NAMES)); self.err = None          # every price Dhan sends reaches add() through dhan.py
                n += 1
                if n % 20 == 0 or not on: self.save()
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:80]
            time.sleep(GAP if on else 20)
    def bars(self, y, k):
        """(times, open, high, low, close, volume) of k-second candles; seconds without a price make no candle. An index has no volume."""
        with self.lock: q = list(self.t.get(y) or ())
        if not q: return [], *(np.zeros(0) for _ in range(5))
        B = {}
        for t, p in q: B.setdefault(int(t // k) * k, []).append(p)
        T = list(B); V = list(B.values()); return T, *(np.array(x, float) for x in ([v[0] for v in V], [max(v) for v in V], [min(v) for v in V], [v[-1] for v in V], [0] * len(V)))
    def health(self): return dict(err=self.err, n={NAMES[y]: len(q) for y, q in self.t.items()})
