"""Momentum of every length (27 Dec 2026, the owner: whatever is traded, share, swing, positional, future or option, on 30 seconds or on a month, the agents must know momentum). Two parts.
`Reader` measures the momentum of any name on sixteen lengths at once, each against that name's own usual move, and says beside it what that length earned in the test.
`Momo` trades the lengths that paid in both halves of ten years: 5 and 10 sessions, upward, in shares, and only in the best regime of regime.py. The month is wave.py's. Lengths of 1 minute to 2 days lost after costs, up and down, so they are read and shown, not traded blindly; options on minutes are omom.py's, by its own study.
Tests: research/regime_2026-12-27 (momo.c, momo_t.py: NIFTY minutes April 2017 to December 2025; momo_s.py, momo_p.py: every NSE share 2016-26, dead ones too)."""
import collections, json, os, threading, time
import numpy as np
import chartx as X, data as D, quant as Q, regime as G
from wave import Wave, FAR, BACK
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "momo.json"))); Z = 2.
LEN = [("30s", "30 सेकंड", .5), ("1", "1 मिनट", 1), ("2", "2 मिनट", 2), ("5", "5 मिनट", 5), ("10", "10 मिनट", 10), ("15", "15 मिनट", 15), ("20", "20 मिनट", 20), ("30", "30 मिनट", 30), ("60", "1 घंटा", 60), ("120", "2 घंटे", 120), ("360", "6 घंटे (पूरा दिन)", 375), ("1d", "1 दिन", 1), ("2d", "2 दिन", 2), ("5d", "5 दिन", 5), ("10d", "10 दिन", 10), ("21d", "1 महीना", 21)]
def pace(c, n, m=60):
    """The move of the last n bars in usual moves of that length (the m bars before them), and in percent. None without enough bars."""
    c = np.asarray(c, float)
    if len(c) < n + min(m, 30) + 2: return None
    r = np.diff(np.log(c)); w = r[max(0, len(r) - n - m):len(r) - n]; s = w.std() * n ** .5; mv = float(np.log(c[-1] / c[-1 - n])); return (mv / s if s > 0 else 0.), 100 * (np.exp(mv) - 1)
def signal(o, h, l, c, v, t):
    """5- or 10-session momentum on the last bar of a share, as in the test, or None."""
    j = len(c) - 1
    if j < 320 or c[j] < 20 or np.median(t[-60:]) <= 5e7 or c[j] <= Q.ema(c, 200)[-1]: return None
    K = []
    for n in (5, 10):
        a, b = pace(c, n), pace(c[:-1], n)
        if a[0] > Z and b[0] <= Z: K.append((n, a[0]))
    if not K: return None
    x = G.look(h[-430:], l[-430:], c[-430:])
    if G.grade(x) != "A": return None
    n, z = max(K, key=lambda k: k[1]); r = np.diff(np.log(c)); w = float(r[len(r) - n - 60:len(r) - n].std() * n ** .5); return dict(k=[f"M{n}"], c=float(c[j]), a=w * float(c[j]), w=w, z=float(z), mom=float(c[j] / c[j - n] - 1), ts=x["ts"])
def spring(o, h, l, c, v, t):
    """The owner's compression by time, broken upward: from yesterday back, twelve sessions or more inside three usual daily moves and flat, then a close above that box. No limit to its length. Downward breaks and those by size alone lost in the test, so they are not here."""
    i = len(c) - 1
    if i < 260 or c[i] < 20 or np.median(t[-60:]) < 5e7: return None
    A = float(Q.wilder(Q.true_range(h, l, c), 14)[i - 1]); hi, lo = float(h[i - 1]), float(l[i - 1]); k = i - 1
    while k > 0:
        x, y = max(hi, float(h[k - 1])), min(lo, float(l[k - 1]))
        if x - y > 3 * A: break
        hi, lo, k = x, y, k - 1
    n = i - k; r = min(float(c[i]) - lo, 3 * A)
    if A <= 0 or n < 12 or abs(c[i - 1] - c[k]) > .6 * (hi - lo) or c[i] <= hi or r < .3 * A: return None
    x = G.look(h[-430:], l[-430:], c[-430:])
    if G.grade(x) == "C": return None
    return dict(k=["CT"], c=float(c[i]), a=r / FAR, w=r / FAR / float(c[i]), z=1 + min(n, 60) / 30, mom=float(c[i] / c[k] - 1), ts=x["ts"], days=n, box=[lo, hi])
class Momo(Wave):
    """The owner's compression broken upward, and 5- and 10-session momentum, in shares, in a paper account of ten lakh of its own, managed as wave.py manages the month."""
    BOOK, KEY, TITLE, NAMES = "MOMO", "momo", "Compression और 5-10 दिन Momentum टीम", dict(CT="कंप्रेशन से ऊपर breakout", M5="5 दिन का momentum", M10="10 दिन का momentum")
    def choose(self, H, day):
        n = self.E.nf["c"] if self.E.nf is not None else []; up = len(n) >= 200 and bool(n[-1] > self.E.nf["e200"][-1]); R = []; m = 0
        for i, s in enumerate(H.names):
            ix, o, h, l, c, v = H.bars(s)
            if not len(ix) or ix[-1] != len(H.days) - 1: continue
            m += 1; B = [np.asarray(x, float) for x in (o, h, l, c, v)] + [np.nan_to_num(H.X[5][i].astype(float))[ix]]; r = spring(*B) or (signal(*B) if up else None)          # momentum only while NIFTY is above its 200-day average
            if r: R.append(dict(r, s=s))
        R.sort(key=lambda r: -r["z"]); self.s.set("momo_plan", dict(day=day.isoformat(), for_=D.next_day(day).isoformat(), g=None, up=up, n=m, found=len(R), rows=R[:12], eq=self.eq()[0]))
    def closed(self, pl): return bool(pl.get("eq")) and self.eq()[0] <= pl["eq"] * (1 - self.DAY)
    def ev(self): return EV["acc"]
    def view(self): return dict(super().view(), lesson=EV["lesson"])
class Reader:
    """Every length at once, for any name. Half-minute prices of NIFTY are gathered while a live feed is joined; nobody gives them for the past."""
    def __init__(self, E): self.E = E; self.c = {}; self.tick = collections.deque(maxlen=1500); self.lock = threading.Lock()
    def note(self):
        q = self.E.Q.c.get("^NSEI"); t = time.time()
        if q and D.nse_open() and t - q["at"] < 25 and (not self.tick or t - self.tick[-1][0] >= 29): self.tick.append((t, q["p"]))
    def run(self):
        while True:
            try: self.note()
            except Exception: pass
            time.sleep(5)
    def minutes(self, y):
        k = self.c.get(y)
        if k and time.time() - k[0] < (60 if D.nse_open() else 1800): return k[1]
        j = D.chart(y, "7d", "1m"); c = [x for x in j["indicators"]["quote"][0]["close"] if x]; c = np.array(c[:-1] if D.nse_open() else c, float)
        with self.lock:
            if len(self.c) > 40: self.c.clear()
            self.c[y] = (time.time(), c)
        return c
    def read(self, s):
        """[(length, usual moves, percent, up/down/none, traded or not, what the test said)]"""
        E = self.E; y = X.IDX.get(s) or s + ".NS"; R = []; bad = None
        try: m = self.minutes(y)
        except Exception: m = None; bad = "मिनट के भाव अभी नहीं मिले"
        try: d = np.asarray(E.room.bars(s)[0][3], float)
        except Exception: d = None
        for k, n, w in LEN:
            p = None
            if k == "30s":
                T = [x for x in self.tick if time.time() - x[0] < 3600] if s == "NIFTY" else []; p = pace([x[1] for x in T], 1) if len(T) > 32 else None
            elif k[-1] == "d": p = pace(d, w) if d is not None else None
            else: p = pace(m, int(w), max(60, 3 * int(w))) if m is not None else None
            e = EV["len"][k]; R.append(dict(k=k, n=n, z=p and round(p[0], 1), p=p and round(p[1], 2), v=0 if not p else 1 if p[0] > Z else -1 if p[0] < -Z else 0, on=e["on"], w=e["w"], a=e.get("a"), b=e.get("b")))
        g = [r["v"] for r in R if r["z"] is not None]; up, dn = sum(v > 0 for v in g), sum(v < 0 for v in g); T = [r["n"] for r in R if r["on"] and r["v"] > 0]
        return dict(s=s, R=R, up=up, dn=dn, n=len(g), bad=bad, say=(f"कमाई वाली लंबाइयों ({', '.join(T)}) में ऊपर का momentum है" if T else "जिन लंबाइयों का momentum जाँच में कमाया, उनमें अभी momentum नहीं है"), years=EV["years"], at=time.time())
