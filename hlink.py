"""What the hedging department (hdesk.py) gets from this app: NSE's chain, index bars, the store, the limits and switches."""
import datetime as dt, numpy as np
import market as mk, hdesk
from world import nse
class Link:
    def __init__(self, E): self.E, self.b = E, {}
    def nse(self, p, **q): return nse(p, **q)
    def bars(self, s):
        """Closed days only, two years; days that Yahoo has not sent yet come from NSE's own index file, without volume."""
        d = mk.last_done(); k = self.b.get(s)
        if k and k[0] == d: return k[1]
        import csv, io, requests
        j = mk._chart(dict(NIFTY="^NSEI", BANKNIFTY="^NSEBANK")[s], "2y", "1d"); q = j["indicators"]["quote"][0]; R = []
        for i, t in enumerate(j["timestamp"]):
            v = [q[x][i] for x in ("open", "high", "low", "close")]; x = dt.datetime.fromtimestamp(t, mk.IST).date()
            if None not in v and min(v) > 0 and x <= d and (not R or R[-1][0] != x): R.append((x, *v, float(q["volume"][i] or 0)))
        x = R[-1][0] + dt.timedelta(1)
        while x <= d:
            if mk.trading_day(x):
                r = requests.get(f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{x:%d%m%Y}.csv", headers=mk.H, timeout=20); r.raise_for_status(); y = next(z for z in csv.DictReader(io.StringIO(r.text)) if z["Index Name"].strip().upper() == dict(NIFTY="NIFTY 50", BANKNIFTY="NIFTY BANK")[s]); R.append((x, *(float(y[f"{k_} Index Value"]) for k_ in ("Open", "High", "Low", "Closing")), 0.))
            x += dt.timedelta(1)
        r = tuple(np.array([z[i] for z in R], float) for i in range(1, 6)); self.b[s] = (d, r); self.__dict__.setdefault("dd", {})[s] = [z[0].toordinal() for z in R]; return r
    def days(self, s): self.bars(s); return self.dd[s]
    def now(self): return mk.now()
    def is_open(self): return mk.is_open(mk.now())
    def get(self, k): return self.E.s.get(k)
    def put(self, k, v): self.E.s.set(k, v)
    def log(self, t): self.E.s.log(t, "trade"); self.E.notify("हेजिंग विभाग", t)
    def cap(self): return .005 * self.E.capital()
    def halted(self): return "Kill Switch चालू है" if self.E.s.get("kill") else None
    def others(self, d): return []
def make(E): return hdesk.Desk(Link(E))
