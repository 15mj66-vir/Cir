"""What the hedging department (hdesk.py) gets from this app: NSE's chain, index bars, the store, the owner's limits and switches, and the index options other agents hold."""
import datetime as dt, numpy as np
import data as D, hedge as H, hdesk
YS = dict(NIFTY=("^NSEI", "NIFTY 50"), BANKNIFTY=("^NSEBANK", "NIFTY BANK"))
class Link:
    def __init__(self, E): self.E, self.b, self.dd = E, {}, {}
    def nse(self, p, **q): return D.nse(p, **q)
    def bars(self, s):
        """Closed days only. Days that Yahoo has not sent yet come from NSE's file, without volume."""
        d = D.last_done(); k = self.b.get(s)
        if k and k[0] == d: return k[1]
        y, n = YS[s]; ds, o, h, l, c = D.index(y, n, d); z = D.daily(y); V = dict(zip(z[0], z[5])); r = (o, h, l, c, np.array([V.get(x, 0.) for x in ds])); self.dd[s] = [x.toordinal() for x in ds]; self.b[s] = (d, r); return r
    def days(self, s): self.bars(s); return self.dd[s]
    def now(self): return D.now()
    def is_open(self): return D.nse_open()
    def get(self, k): return True if k == "hedge_kill" and self.E.cfg()["emergency"] else self.E.s.get(k)
    def put(self, k, v): self.E.s.set(k, v)
    def log(self, t): self.E.s.log("trade", t); self.E.note("हेजिंग विभाग", t)
    def cap(self): return float(self.E.train.rule("both")["cap"])
    def halted(self): return self.E.halted()
    def others(self, d):
        out = []
        for p in self.E.s.pos("ARENA", "OPEN") + self.E.s.pos("OPT", "OPEN"):
            s = p.get("sym"); e = p.get("exp")
            if s not in YS or not p.get("legs") or not e: continue
            try: z = d.chain(s, dt.date.fromisoformat(e))
            except Exception: continue
            L = [H.leg(q, cp, k, 0. if not cp else (z["C"].get((cp, float(k))) or {}).get("m") or 0., z["T"], d.vol(z, k) if cp else .15) for q, cp, k in p["legs"]]; L = [dict(l, p=l["p"] or z["F"]) if not l["cp"] else l for l in L]; out.append(dict(n=s, L=L, S=z["S"], lot=p.get("q") or 65, q=z["q"]))
        return out
def make(E):
    """The department's own trades pass the chart room too: a directional one needs its yes, every one needs a chart that could be read."""
    d = hdesk.Desk(Link(E)); take = d.take
    def door(s, code, auto=False):
        w = E.outside(s)
        if w: return False, w
        if getattr(E, "room", None): v = next((x["view"] for x in ((d.V.get(s) or {}).get("X") or []) if x["code"] == code), None); w = E.room.why(s, dict(up=1, down=-1).get(v, 0), None, "हेजिंग विभाग")
        if w and (auto or "रिपोर्ट के बिना" in w): return False, w
        return take(s, code, auto)
    d.take = door; return d
