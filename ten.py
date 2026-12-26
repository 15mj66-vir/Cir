"""The ten-year team. Its rules were chosen on every NSE share of June 2015 to 24 December 2026, the dead ones too (research/train10y_2026-12-26), and it trades them in a paper account of its own.
State of the market first (NIFTY against its 50- and 200-day averages), then the setups that paid in that state, at most two new shares a day, bought on the next session. Stop three ATR below, raised under the highest close by five ATR, out after 90 sessions.
It wins fewer than half of its trades: the few large gains pay for the many small losses. That is why it is kept apart from the main account, whose agents need a record above 50%."""
import datetime as dt, json, math, os, threading, time, traceback
import council as CO, panel as PN
import numpy as np
import data as D, quant as Q
from broker import charges, SLIP
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ten.json"))); START, RISK, NEW, MAXP, WT, STOP, TRAIL, HOLD = 2e6, 2000., 2, 60, .10, 3., 5., 90
STAGE = ("तेज़ी", "टूटना शुरू", "गिरावट", "नीचे से उठना"); SETUP = dict(CB="कंप्रेशन से ब्रेकआउट", VCP="सिकुड़ता कंप्रेशन, ऊपर ब्रेकआउट", NR7="7 दिन की सबसे छोटी रेंज के बाद ऊपर", MOM6="6 महीने की तेज़ी में नया ऊपरी स्तर", B250="साल का नया ऊपरी स्तर", B55="55 दिन का ब्रेकआउट", B20="20 दिन का ब्रेकआउट", RETEST="ब्रेकआउट के बाद रीटेस्ट, टिका")
def stage(f):
    """0 rising, 1 breaking down from a rise, 2 falling, 3 rising from a fall: the same four states as in the ten-year run."""
    c, a, b = (float(f[k][-1]) for k in ("c", "e50", "e200")); return (0 if a > b else 3) if c > a else (1 if a > b else 2)
def look(o, h, l, c, v, t):
    """The setups on the last bar, by the formulas of the ten-year run, or None. t: turnover in rupees."""
    n = len(c); j = n - 1
    if n < 300 or c[j] <= 20 or np.mean(t[-61:-1]) <= 5e7: return None
    a = Q.wilder(Q.true_range(h, l, c), 14); e20, e50, e200 = (Q.ema(c, k) for k in (20, 50, 200)); v50 = np.median(v[j - 50:j]); vr = v[j] / max(v50, 1); pos = (c[j] - l[j]) / max(h[j] - l[j], 1e-9); hi = lambda k, i=j: float(h[i - k:i].max()); lo = lambda k, i=j: float(l[i - k:i].min()); up = c[j] > e200[j] and e20[j] > e50[j]; mom = c[j] / c[j - 120] - 1
    comp, bh = min(((hi(w) - lo(w)) / (a[j - w - 1] * w ** .5), hi(w)) for w in (10, 20, 40, 80, 160)); K = []
    if mom > .2 and comp < .6 and c[j] > bh and c[j] > .85 * hi(250) and vr > 1.3: K.append("VCP")
    if comp < .75 and c[j] > bh and vr > 1.5 and pos > .6: K.append("CB")
    if c[j] > hi(250) and vr > 1.5 and pos > .6: K.append("B250")
    if mom > .4 and c[j] > hi(20) and pos > .6: K.append("MOM6")
    if any(c[j - q] > hi(20, j - q) and abs(l[j] - hi(20, j - q)) < .4 * a[j] and c[j] > hi(20, j - q) for q in range(2, 11)) and c[j] > o[j] and pos > .55: K.append("RETEST")
    if c[j] > hi(55) and vr > 1.5 and pos > .7: K.append("B55")
    if c[j] > hi(20) and vr > 1.5 and pos > .7 and up: K.append("B20")
    if h[j - 1] - l[j - 1] <= (h[j - 7:j] - l[j - 7:j]).min() + 1e-9 and c[j] > h[j - 1] and pos > .7 and up: K.append("NR7")
    return dict(k=K, c=float(c[j]), a=float(a[j]), mom=float(mom), rank=float(mom / (a[j] / c[j])), comp=float(comp), vr=float(vr)) if K else None
class Ten:
    BOOK, KEY, TITLE, NAMES = "TEN", "ten", "10 साल वाली टीम", SETUP; START, RISK, NEW, MAXP, WT, STOP, TRAIL, HOLD, MINF = START, RISK, NEW, MAXP, WT, STOP, TRAIL, HOLD, .5
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.at = 0
    def off(self): return bool(self.s.get(self.KEY + "_off"))
    def P(self, st="OPEN"): return self.s.pos(self.BOOK, st)
    def plan(self): return self.s.get(self.KEY + "_plan") or {}
    def closed(self, pl): return pl.get("g") == 1          # a market in which this team buys nothing
    def eq(self, O=None, C=None):
        O = self.P() if O is None else O; C = self.P("CLOSED") if C is None else C; real = sum(p["pnl"] for p in C); used = sum(p["e"] * p["q"] + p["fee"] for p in O); return self.START + real - used + sum(p["px"] * p["q"] for p in O), self.START + real - used
    def split(self, cuts):
        for p in self.P():
            f = cuts.get(p["sym"])
            if f:
                for a in ("e", "stop", "best", "atr", "px"): p[a] *= f
                p["q"] /= f; self.s.put(p)
    def sell(self, p, px, why):
        x = px * (1 - SLIP["EQ"]); p["fee"] += charges("EQ", -1, p["q"] * x); p.update(px=x, status="CLOSED", xw=why, closed=time.time()); p["pnl"] = (x - p["e"]) * p["q"] - p["fee"]; p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p); self.s.log("trade", f"{self.TITLE}: {p['sym']} बेचा, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}")
    def evening(self):
        """After the day's file is in: each open trade is taken through every bar it has not seen yet, then the names for the next session are chosen."""
        H = self.E.H; day = H.days[-1]
        with self.lock:
            for p in self.P():
                ix, o, h, l, c, v = H.bars(p["sym"])
                for k, t in enumerate(ix):
                    d = H.days[t].isoformat()
                    if d <= p["seen"]: continue
                    p["seen"] = d; p["n"] += 1
                    if p.get("out"): self.sell(p, float(o[k]), "momentum कमज़ोर पड़ा"); break
                    if d > p["day"] and l[k] <= p["stop"]: self.sell(p, min(float(o[k]), p["stop"]), "stop लगा"); break
                    p["px"] = float(c[k])
                    if p["n"] >= self.HOLD: self.sell(p, float(c[k]), f"{self.HOLD} दिन पूरे"); break
                    self.after(p, h, l, c, k)
                else:
                    if (day - dt.date.fromisoformat(p["seen"])).days > 25: self.sell(p, p["px"] * .95, "शेयर में सौदे बंद हैं")
                    else: self.s.put(p)
            self.choose(H, day)
    def range(self, p, h, l, c, k): return p["atr"]
    def after(self, p, h, l, c, k): p["best"] = max(p["best"], float(c[k])); p["atr"] = self.range(p, h, l, c, k); p["stop"] = max(p["stop"], p["best"] - self.TRAIL * p["atr"])
    def choose(self, H, day):
        g = stage(self.E.nf) if self.E.nf is not None else None; R = []; n = 0
        for i, s in enumerate(H.names):
            ix, o, h, l, c, v = H.bars(s)
            if not len(ix) or ix[-1] != len(H.days) - 1: continue
            n += 1; t = np.nan_to_num(H.X[5][i].astype(float))[ix]; r = look(*(np.asarray(x, float) for x in (o, h, l, c, v)), t)
            if r: R.append(dict(r, s=s))
        R.sort(key=lambda r: -r["rank"]); self.s.set("ten_plan", dict(day=day.isoformat(), for_=D.next_day(day).isoformat(), g=g, n=n, found=len(R), rows=R[:12]))
    def bars_ready(self): H = self.E.H; return bool(H.days) and len(H.days) >= 300 and self.E.nf is not None and self.E.busy is None
    def tick(self, n):
        pl = self.plan()
        if self.bars_ready() and pl.get("day") != self.E.H.days[-1].isoformat(): self.evening(); pl = self.plan()
        if not D.nse_open(n): return
        today = n.date().isoformat(); O = self.P(); got = {p["sym"] for p in O}; fresh = sum(p["day"] == today for p in O + self.P("CLOSED")); go = not self.off() and not self.E.killed() and pl.get("for_") == today and not self.closed(pl) and fresh < self.NEW and dt.time(9, 16) <= n.time() < dt.time(15, 0); want = [r for r in pl.get("rows", []) if r["s"] not in got] if go else []
        self.E.Q.pull([p["sym"] + ".NS" for p in O] + [r["s"] + ".NS" for r in want[:6]])
        with self.lock:
            for p in O:
                q, bad = self.E.Q.get("EQ", p["sym"])
                if bad: continue
                p["px"] = q["p"]; p["low"] = min(p.get("low", 0), (q["p"] - p["e"]) * p["q"] - p["fee"])
                if q["p"] <= p["stop"]: self.sell(p, q["p"], "stop लगा")
                elif p.get("out"): self.sell(p, q["p"], "momentum कमज़ोर पड़ा")
                elif self.E.emergency(): self.sell(p, q["p"], self.E.emergency())
                else: self.s.put(p)
            O = self.P(); done = {p["sym"] for p in self.P("CLOSED") if p["day"] == today}
            for r in want[:6]:
                if self.E.tight(r["s"]) or self.E.halted() or CO.why(self.E, r["s"], 1, r["k"][0] if isinstance(r["k"], (list, tuple)) else r["k"], self.TITLE): continue          # a share that can lock at 5%, or a day the exchange itself stops
                if fresh >= self.NEW or len(O) >= self.MAXP: break
                q, bad = self.E.Q.get("EQ", r["s"])
                if bad or r["s"] in done or abs(q["p"] - r["c"]) > r["a"]: continue          # too far from the evening's price: it is no longer the trade that was tested
                e = q["p"] * (1 + SLIP["EQ"]); per = self.STOP * r["a"]; E_, cash = self.eq(O); tl = PN.vote(self.E); k = math.floor(min(self.RISK * PN.size(tl, 1) / per, self.WT * E_ / e, cash / (e * 1.002)))
                if k < 1 or k * per < self.MINF * self.RISK * PN.size(tl, 1): continue
                p = dict(sym=r["s"], k=r["k"], g=pl["g"], e=e, q=k, stop=e - per, best=e, atr=r["a"], px=q["p"], fee=charges("EQ", 1, k * e), day=today, seen=pl["day"], n=0, r0=per * k, tl=tl, at=time.time()); self.s.addpos(p, self.BOOK, "OPEN"); O = self.P(); fresh += 1; self.s.log("trade", f"{self.TITLE}: {r['s']} ख़रीदा, ₹{e:,.1f}, stop ₹{p['stop']:,.1f}। {self.NAMES[r['k'][0]]}")
    def run(self):
        while True:
            try: self.tick(D.now()); self.E.err.pop(self.TITLE, None)
            except Exception as e: self.E.err[self.TITLE] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(60)
    def ev(self): return EV
    def view(self):
        O, C = self.P(), self.P("CLOSED"); pl = self.plan(); g = pl.get("g"); row = lambda p: dict(s=p["sym"], k=self.NAMES[p["k"][0]], e=round(p["e"], 2), px=round(p["px"], 2), stop=round(p["stop"], 2), q=p["q"], d=p["day"], n=p["n"], w=p.get("xw"), ml=round(p["r0"]), be=round(p["e"] + 2 * p["fee"] / p["q"], 1), low=round(p.get("low", 0)), pnl=round(p["pnl"] if "pnl" in p else (p["px"] - p["e"]) * p["q"] - p["fee"]))
        return dict(off=self.off(), g=g, stages=STAGE, day=pl.get("day"), for_=pl.get("for_"), n=pl.get("n"), found=pl.get("found"), rows=[dict(s=r["s"], k=self.NAMES[r["k"][0]], c=round(r["c"], 2), stop=round(r["c"] - self.STOP * r["a"], 2), mom=round(100 * r["mom"])) for r in pl.get("rows", [])[:6]], eq=round(self.eq(O, C)[0]), open=[row(p) for p in O[::-1]], closed=[row(p) for p in C[::-1][:20]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, ev=self.ev())
