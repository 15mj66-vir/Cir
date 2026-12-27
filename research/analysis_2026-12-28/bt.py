"""What the analysis department's words were worth: every tool that needs finished daily candles alone, on 40 liquid NSE shares and NIFTY, every tenth session of ten years, with nothing later than that day in its hands.
Worth: the move of the next 5 and 10 sessions in ATR, in the direction the word gave, less what the same names did on average (so that a rising market does not pay every "up"). The setup is also traded: next open, the department's own stop, 1:2 target, 20 sessions at most, 0.26% cost.
The shares are today's large ones, so the past looks better than it was for "up" words; that is why the average is taken off. Usage: bt.py PART OF"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); warnings.simplefilter("ignore")
import numpy as np
import analysis as A, data as D, dept as G, room as R
from analctx import Ctx
L = "NIFTY RELIANCE HDFCBANK ICICIBANK SBIN AXISBANK KOTAKBANK INFY TCS WIPRO HCLTECH TECHM ITC HINDUNILVR LT MARUTI BAJAJ-AUTO EICHERMOT M&M SUNPHARMA CIPLA DRREDDY DIVISLAB TATASTEEL HINDALCO JSWSTEEL ONGC BPCL NTPC POWERGRID COALINDIA BHARTIARTL ASIANPAINT TITAN ULTRACEMCO GRASIM BAJFINANCE INDUSINDBK ADANIPORTS VEDL DLF".split(); C = "/home/claude/dev/bt"; os.makedirs(C, exist_ok=True)
def one(s):
    f = f"{C}/{s}.pkl"
    if os.path.exists(f): return
    z = D.daily("^NSEI" if s == "NIFTY" else s + ".NS", "10y"); ok = np.isfinite(np.array(z[1:6], float)).all(0) & (np.array(z[4], float) > 0); days = [d for d, k in zip(z[0], ok) if k]; B = [np.asarray(q, float)[ok] for q in z[1:6]]; o, h, l, c, v = B; out = []
    for t in range(430, len(c) - 21, 10):
        b = [q[t - 429:t + 1] for q in B]; d = days[t - 429:t + 1]
        try:
            x = R.facts(*b); S, k = G.chart(*b, d, x); q = Ctx(s, d, b, x, S, k); r, bad = A.read(q); a, st, w = A.chief(q, r)
        except Exception as e: print("XX", s, days[t], type(e).__name__, e); continue
        if bad: print(s, days[t], bad[0])
        e = o[t + 1]; sd = st["dd"]; sl = st["stop"]; rk = (e - sl) * sd; tr = None
        if rk > .2 * q.at:
            tg = e + 2 * sd * rk; tr = None
            for j in range(t + 1, t + 21):
                if (l[j] <= sl if sd > 0 else h[j] >= sl): p = min(o[j], sl) if sd > 0 else max(o[j], sl); tr = (p - e) * sd / rk; break
                if (h[j] >= tg if sd > 0 else l[j] <= tg): tr = 2.; break
            else: tr = (c[t + 20] - e) * sd / rk
            tr -= .0026 * e / rk
        out.append(dict(d=days[t].toordinal(), W=np.array([w[i][0] for i in range(1, 31)], np.int8), T=np.array([z[0] for i in range(1, 31) for z in r[i]], np.int8), side=st["d"], yes=st["yes"], no=st["no"], C=[z[1] for z in st["C"]], f5=(c[t + 5] - c[t]) / q.at, f10=(c[t + 10] - c[t]) / q.at, tr=tr, sd=sd))
    pickle.dump(out, open(f, "wb")); print(s, len(out), flush=True)
if __name__ == "__main__":
    a, n = int(sys.argv[1]), int(sys.argv[2])
    for s in L[a::n]: one(s)
