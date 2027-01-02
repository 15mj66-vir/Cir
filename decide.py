"""The owner's own rule (27 Dec 2026, 05:03): a level breaks and a decision candle closes beyond it; the moment the next candle passes its high a CALL is bought, its low a PUT; the stop stands behind the newest demand or supply; out when the momentum is confirmed to be over.
Tested in 25,344 forms on five years of real option minutes (research/owner_2026-12-27). It lost wherever the index was still near yesterday's range, on any candle, after compression and after accumulation too. It earned in both periods where the index stood a whole range away from the middle of yesterday; on 15-minute candles no loss passed the owner's 5,000. Momentum was best called over when three candles in a row each failed to pass the high (low) of the one before: the first small candle sold too early.
Paper only, 10 lakh of its own. Prices come through the NIFTY-SENSEX engine.
Fast (his yes, 27 Dec 14:30): the same on 5-minute candles as studied in research/index50_2026-12-27/BREAKOUT.md: in as soon as the decision candle has closed, stop behind that candle, then six usual candles behind the best price; a planned loss of 2,000. An account of its own too.
The owner, 28 Dec 03:00: the decision candle is one of 5 minutes, not of 15. Fast is the team; the 15-minute form takes no new trade (engine.py sets `old`) and stays in this file for its record and because Fast is built on it."""
import datetime as dt, json, os, threading, time, traceback
import numpy as np
import data as D, index50 as X
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "decide.json"))); TF, N = 15, 25; LATE, OUT = 320, 360; START, DAY, PLAN, CAP, MOST = 1e6, .015, 3000., 5000., 4
LEVEL = dict(box6="पिछले डेढ़ घंटे का दायरा", box12="पिछले 3 घंटे का दायरा", box24="पूरे दिन का दायरा", orb15="पहले 15 मिनट का दायरा", orb30="पहले आधे घंटे का दायरा", pd="कल का High/Low", swing="ताज़ा सप्लाई या डिमांड"); LEVEL5 = dict(LEVEL, box6="पिछले आधे घंटे का दायरा", box12="पिछले 1 घंटे का दायरा", box24="पिछले 2 घंटे का दायरा")
def merge(X5):
    """Fifteen-minute candles from five-minute ones; an unfinished one stays empty."""
    o, h, l, c = (np.asarray(x, float).reshape(len(x), N, 3) for x in X5); return o[:, :, 0], h.max(2), l.min(2), c[:, :, 2]
class Day:
    """The sessions before and today, the last row; every value at a candle uses that candle and those before it."""
    def __init__(self, o, h, l, c, tf=TF):
        self.tf = tf; N = 375 // tf; self.o, self.h, self.l, self.c = o[-1], h[-1], l[-1], c[-1]; pc = np.concatenate([c[:, :1], c[:, :-1]], 1); tr = (np.maximum(h, pc) - np.minimum(l, pc)).ravel(); q = np.r_[0, np.cumsum(np.nan_to_num(tr))]; i = np.arange(len(tr)); a = np.maximum(i - N + 1, 0); self.A = np.where(np.isfinite(tr), (q[i + 1] - q[a]) / (i + 1 - a), np.nan)[-N:]
        self.b = int(np.isfinite(self.c).sum()) - 1; r = h[:-1].max(1) - l[:-1].min(1); self.adr = float(r[-14:].mean()); self.PH, self.PL, self.PC, self.PC2 = float(h[-2].max()), float(l[-2].min()), float(c[-2, -1]), float(c[-3, -1])
    def pivots(self, b, m=2):
        """The newest confirmed swing high and low, m candles on each side."""
        H = L = None
        for j in range(2, b - m + 1):
            if self.h[j] == self.h[j - 2:j + 3].max(): H = float(self.h[j])
            if self.l[j] == self.l[j - 2:j + 3].min(): L = float(self.l[j])
        return H, L
    def levels(self, b):
        """{name: (upper, lower)} that stood before candle b closed."""
        R = {f"box{m}": (float(self.h[b - m:b].max()), float(self.l[b - m:b].min())) for m in (6, 12, 24) if b >= m}
        for k, m in (("orb15", 15 // self.tf), ("orb30", 30 // self.tf)):
            if b >= m: R[k] = (float(self.h[:m].max()), float(self.l[:m].min()))
        H, L = self.pivots(b, 3) if b >= 4 else (None, None); R["pd"] = (self.PH, self.PL); R["swing"] = (H, L); return R
    def decision(self, b):
        """(side, levels broken) when candle b is a decision candle that closed beyond a level, else None."""
        o, h, l, c = self.o[b], self.h[b], self.l[b], self.c[b]; p = self.c[b - 1] if b else o; rg = max(h - l, 1e-9)
        if abs(c - o) < .6 * rg or rg < self.A[b]: return None
        V = self.levels(b); up = [k for k, (u, _) in V.items() if u is not None and c > u and p <= u]; dn = [k for k, (_, d) in V.items() if d is not None and c < d and p >= d]; return (1, up) if up else (-1, dn) if dn else None
    def far(self, x): return (x - (self.PH + self.PL) / 2) / max(self.PH - self.PL, 1e-9)
    def stop(self, b, s):
        """Just behind the decision candle or the newest demand (supply), whichever is nearer."""
        a = .05 * self.A[b]; q = (self.l[b] if s > 0 else self.h[b]) - s * a; H, L = self.pivots(b); z = L if s > 0 else H
        return q if z is None else max(q, z - a) if s > 0 else min(q, z + a)
    def tired(self, b, s):
        """Candles in a row up to b without a new high for a CALL, a new low for a PUT."""
        n = 0
        while b - n > 0 and not ((self.h[b - n] - self.h[b - n - 1]) if s > 0 else (self.l[b - n - 1] - self.l[b - n])) > 0: n += 1
        return n
def trigger(k, S, b, s):
    """The minute in which the next candle passed the decision candle, None when it has not or first broke the other side."""
    hi, lo = (k.h[b], k.l[b]) if s > 0 else (k.l[b], k.h[b])
    for m in range((b + 1) * TF, min((b + 2) * TF, len(S), 330)):
        if (S[m] - lo) * s < 0: return None
        if (S[m] - hi) * s > 0: return m
    return None
def missing(k, x, s, strad):
    """What the place still lacks, None for nothing."""
    if not k.far(x) * s > 1: return "भाव अभी कल के दायरे से काफ़ी बाहर नहीं है"
    if s > 0 and not ((k.o[0] - k.PC) / k.adr < .3 and (k.PC - k.PC2) / k.adr < .6): return "CALL के लिए बाज़ार पहले ही ऊपर भाग चुका है"
    return "premium का भाव नहीं मिला" if strad is None else "premium महँगा है" if not strad < 1 else None
class Decide(X.Index50):
    BOOK, TITLE, KEY, TF, PLAN, LV, EV = "DEC", "डिसीजन कैंडल टीम", "dec", TF, PLAN, LEVEL, EV
    def __init__(self, E): super().__init__(E); self.w = {}
    old = False          # True: no new trades for good; what is open is still looked after
    def off(self): return self.old or bool(self.s.get(self.KEY + "_off"))
    def chain(self, s, n, age=10): return self.E.i50.chain(s, n, age)
    def day(self, s, n, S):
        X5 = self.E.i50.history(s, n.date()); t = np.full(375, np.nan); m = len(S) // self.TF * self.TF; t[:m] = S[:m]; Y = X.bars(t[None]); Z = tuple(np.concatenate([a, b]) for a, b in zip(X5, Y)); return Day(*(merge(Z) if self.TF == 15 else Z), self.TF)
    # what differs between the two forms
    def enter(self, k, S, b, d): return trigger(k, S, b, d)
    def away(self, k, x, b, d): a = float(k.A[b]); return float(np.clip((x - k.stop(b, d)) * d, .3 * a, 4 * a))
    def follow(self, p, S, k):
        """The minutes and candles since the last look: has the stop been met, is the momentum over."""
        d = p["side"]
        if any((y - p["stop"]) * d <= 0 for y in S[p["m"]:]): p["hit"] = True
        if k is not None and k.b > p["b"] + 1:
            t = min(k.tired(k.b, d), k.b - p["b"] - 1); p["tired"] = t
            if t >= 3: p["tire"] = True          # kept, as the stop is, for the case that no price comes now
    def lost(self, p): return False
    def manage(self, p, S, n, k=None):
        s, d = p["sym"], p["side"]; m = n.hour * 60 + n.minute - 555; today = p["day"] == n.date().isoformat(); over = not today or m >= OUT; done = None
        if S is not None and today:
            self.follow(p, S, k); p["m"] = len(S); p["last"] = float(S[-1])
        e = dt.date.fromisoformat(p["exp"])
        try: c = self.chain(s, n, 8) if e >= n.date() else None; z = c and c[2] == e and c[1].get((p["K"], d))
        except Exception: z = None
        b = z and z["bid"]
        if b: p["px"] = b; p["low"] = min(p.get("low", 0), self.gain(p))
        else:
            self.s.put(p); self.look[s] = f"{p['label']}: भाव नहीं आ रहा"
            if over and (not today or m >= OUT + 5): self.sell(p, max(0., (p.get("last", p["S"]) - p["K"]) * d), "दिन ख़त्म, option का भाव नहीं आया; index से निकली कम से कम क़ीमत पर हिसाब")
            return
        w = self.E.emergency() or ("आपने बंद किया" if p.get("flag") else "झूठा ब्रेकआउट: अगली कैंडल level के पीछे बंद हुई" if p.get("fake") else "stop लगा" if p.get("hit") else "नुकसान की हद पूरी" if self.lost(p) else "मोमेंटम ख़त्म: लगातार 3 कैंडल आगे नहीं बढ़ीं" if p.get("tire") else "3:15, दिन ख़त्म" if over else None); self.sell(p, b, w) if w else self.s.put(p)
    def one(self, s, n):
        I = self.E.i50; S = I.S.get(s); O = [p for p in self.P() if p["sym"] == s]; m = n.hour * 60 + n.minute - 555
        if S is not None and (I.at.get(s, -9) != len(S) - 1 or m - len(S) > 3): S = None          # yesterday's or old minutes
        k = self.day(s, n, S) if S is not None and len(S) >= self.TF else None
        for p in O: self.manage(p, S, n, k)
        if k is None: self.look[s] = f"पहली {self.TF} मिनट की कैंडल का इंतज़ार" if m < self.TF + 5 else "ताज़ा भाव का इंतज़ार"; return
        self.k[s] = k; b = k.b; f = k.decision(b) if b >= 2 else None; x = float(S[-1]); say = lambda w: self.look.__setitem__(s, w)
        if any(p["sym"] == s for p in self.P()): return say("सौदा खुला है: stop और मोमेंटम, दोनों पर नज़र")
        if self.off(): return say("नए सौदे आपने बंद किए हैं")
        if self.E.halted(): return say("नए सौदे अभी रुके हैं")
        side = 1 if k.far(x) > 0 else -1
        if not f: return say("डिसीजन कैंडल का इंतज़ार" + ("" if abs(k.far(x)) > 1 else "; भाव भी अभी कल के दायरे के पास है"))
        d, L = f; key = f"{n.date()}:{b}"; C = "CALL" if d > 0 else "PUT"; lv = k.h[b] if d > 0 else k.l[b]
        if self.s.get(f"{self.KEY}_{s}") == key: return
        if (b + 1) * self.TF - 1 >= LATE: return say("आज के नए सौदों का समय पूरा")
        t = self.enter(k, S, b, d)
        if t is None: return say(f"डिसीजन कैंडल बनी ({', '.join(self.LV[q] for q in L)} टूटा)। {lv:,.0f} {'के ऊपर जाते' if d > 0 else 'के नीचे जाते'} ही {C}")
        if len(S) - 1 - t > 2: return say("एंट्री का भाव निकल चुका, पीछा नहीं करूँगा")
        T = [p for p in self.P() + self.P("CLOSED") if p["day"] == n.date().isoformat()]
        if sum(p.get("pnl", self.gain(p)) for p in T) - CAP * (1 + len(self.P())) < -DAY * START: return say("आज के नुकसान की हद पास है, अब कल")
        if sum(p["sym"] == s for p in T) >= MOST: return say("आज के 4 सौदे हो चुके")
        ch = self.chain(s, n, 8)
        if not ch or time.time() - ch[3] > 240: return say("ऑप्शन का ताज़ा भाव नहीं मिला")
        u, Q, e, _ = ch; st = X.IDX[s]["step"]; at = round(x / st) * st; M = lambda K, cp: (lambda z: (z["bid"] + z["ask"]) / 2 if z and z["bid"] and z["ask"] else 0)(Q.get((float(K), cp))); ce, pe = M(at, 1), M(at, -1); bad = missing(k, x, d, 100 * (ce + pe) / u if ce and pe else None)
        if bad: self.s.set(f"{self.KEY}_{s}", key); return say(f"{C} की एंट्री बनी, पर छोड़ी: {bad}")
        K = float(at - d * 2 * st); z = Q.get((K, d))
        if not z or not z["bid"] or not z["ask"] or z["ask"] < 3: return say("ऑप्शन का भाव नहीं मिला")
        if z["ask"] - z["bid"] > max(.02 * z["ask"], .5): return say("Bid-Ask का फ़र्क बहुत बड़ा")
        a = float(k.A[b]); dist = self.away(k, x, b, d); lot = self.lot(s, e); nl, per = X.size(z["ask"], dist, lot, self.PLAN)
        if nl < 1: self.s.set(f"{self.KEY}_{s}", key); return say("एक lot में भी नुकसान योजना से ऊपर जाता, छोड़ा")
        self.s.set(f"{self.KEY}_{s}", key)
        p = dict(sym=s, side=d, K=K, exp=e.isoformat(), label=f"{X.IDX[s]['n']} {K:.0f} {C}", e=z["ask"], px=z["bid"], q=nl * lot, lots=nl, stop=x - d * dist, dist=dist, S=x, last=x, top=x, a=a, per=per, b=b, m=len(S), lv=L, day=n.date().isoformat(), r0=per * nl * lot + X.FEE, at=time.time()); p["room"] = dict(ok=True, f=0, g=0, why="डिसीजन कैंडल, कल का दायरा और premium: अपनी जाँच से", kn=None, at=time.time(), talk=[], rg=None)
        self.s.addpos(p, self.BOOK, "OPEN"); w = f"{', '.join(self.LV[q] for q in L)} टूटा। entry {x:,.0f}, stop {p['stop']:,.0f}"; self.s.log("trade", f"{self.TITLE}: {p['label']} ख़रीदा, ₹{z['ask']:,.2f}, {p['q']} units। {w}"); self.tell(f"{p['label']} ख़रीदा (Paper)", w); say(p["label"] + " ख़रीदा")
    def tick(self, n):
        if not D.nse_open(n): return
        with self.lock:
            for s in X.IDX:
                w = X.IDX[s]["n"] + f" डिसीजन कैंडल {self.TF}"
                try: self.one(s, n); self.E.err.pop(w, None)
                except Exception as e: self.E.err[w] = f"{type(e).__name__}: {e}"[:120]; self.look[s] = "भाव नहीं मिल रहे, इसलिए नया सौदा नहीं"; traceback.print_exc()
    def run(self):
        while True:
            n = D.now()
            try: self.tick(n)
            except Exception: traceback.print_exc()
            time.sleep(15 if D.nse_open(n) else 60)
    def view(self):
        O, C = self.P(), self.P("CLOSED"); f = lambda p: dict(id=p["id"], n=p["label"], e=round(p["e"], 2), px=round(p["px"], 2), S=round(p["S"]), stop=round(p["stop"]), q=p["q"], d=p["day"], w=p.get("xw"), ml=round(p["r0"]), t=p.get("tired", 0), lv=[self.LV[q] for q in p["lv"]], seven=p.get("seven"), htf=p.get("htf"), pnl=round(p.get("pnl", self.gain(p))))
        return dict(off=self.off(), eq=round(self.eq()), open=[f(p) for p in O], closed=[f(p) for p in C[::-1][:20]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, look={X.IDX[s]["n"]: w for s, w in self.look.items()}, ev=self.EV)
    def health(self): return dict(off=self.off(), open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()), look=self.look)
class Fast(Decide):
    BOOK, TITLE, KEY, TF, PLAN, LV, EV = "DEC5", "डिसीजन कैंडल टीम, 5 मिनट", "dec5", 5, 5000., LEVEL5, EV["five"]
    def enter(self, k, S, b, d): return (b + 1) * 5 - 1          # the close of the decision candle itself
    def away(self, k, x, b, d): a = float(k.A[b]); return float(np.clip((x - (k.l[b] if d > 0 else k.h[b])) * d + .1 * a, .6 * a, 3.5 * a))
    def follow(self, p, S, k):
        d = p["side"]
        for y in S[p["m"]:]:
            p["top"] = max(p["top"], float(y)) if d > 0 else min(p["top"], float(y))
            if (y - p["stop"]) * d <= 0: p["hit"] = True; break
            v = p["top"] - d * 6 * p["a"]; p["stop"] = max(p["stop"], v) if d > 0 else min(p["stop"], v)
    def lost(self, p): return p["px"] - p["e"] <= -.75 * p["per"]          # the owner, 2 Jan 2027: a loss is cut early. In the five years it cost 7% of the gain and took a third off the deepest fall
