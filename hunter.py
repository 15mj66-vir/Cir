"""The setup team (2 Jan 2027, the owner's order: every good setup is to be traded, breakout, breakdown, reversal, retest and compression; a losing trade is cut at once, a winning one is left to run).
Why: the older engines ask first that the index stands a whole range away from the middle of yesterday. In five years that rule let 1,279 of 1,925 big moves pass untouched. Here nothing is asked about yesterday's range.
Asked instead: a setup known at the close of a five-minute candle; a candle with strength; not against the day's own move (a reversal may be); CALL and PUT at the money together below 0.75% of the index. Dear premium is where these setups lost in every period. Since 2 Jan 2027 a very good setup (best) is taken at any premium; the others lost in both halves when taken dear.
Bought: one CALL or PUT at the money, planned loss 5,000, the owner's own limit (2,000 until 2 Jan 2027). Out: as soon as it is in loss, at a tenth of that plan, which is little more than the spread and the tax every trade begins with (the owner's order, 2 Jan 2027, 17:12; at half of the plan the five years gave 6.53 lakh, at a tenth 3.20; the other two teams keep their later cut, so that the two ways can be compared), at the stop behind the setup, when the move breaks (six usual candles back from the best price), or at 15:15. There is no target: a gain is never sold for being a gain. When the first candle after the entry closes back behind the broken level, the trade is let go at once as a false breakout (the owner; run through the app itself over the five years this took 87,000 off 4.77 lakh, for an average loss of 1,104 instead of 1,245). After four usual candles of gain the stop stands at the entry (research/audit2_2027-01-02).
Tested on real one-minute premiums (research/hunter_2027-01-02), Nov 2021 to Nov 2026, after costs. It wins one trade in five; the wins are four times the losses. The rule was chosen after looking at all the years, so expect less. Paper only, 10 lakh of its own; it can send no order."""
import datetime as dt, json, math, os, time
import numpy as np
import data as D, index50 as X, decide as Z
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hunter.json"))); TH = {s: {int(k): v for k, v in t.items()} for s, t in EV["th"].items()}
FAM = {0: "ब्रेकआउट / ब्रेकडाउन", 1: "कंप्रेशन टूटा", 2: "रीटेस्ट", 3: "रिवर्सल", 4: "EMA Pullback"}; RANK = (1, 0, 2, 3, 4); DEAR, CUT, PLAN, MOST, LAST, TRAIL, SAFE = .75, .1, 5000., 4, 64, 6., 4.; PATIENT = True          # the owner, 2 Jan 2027, 17:06: lie in wait like a hunter, take only the very good setup (best) and put the full limit there
PLAIN = "साधारण setup है, बड़ी चाल वाले का इंतज़ार"
def name(f, d): return ("ब्रेकआउट" if d > 0 else "ब्रेकडाउन") if f == 0 else FAM[f]
def setups(k, th):
    """Every setup of the last session in the book: [(candle, kind, side, distance of the stop, usual candle, strength, place in the day, level)]. Each is known at the close of its candle; nothing later is read."""
    d = k.d; o, h, l, c, A, e9, e21 = (x[d] for x in (k.o, k.h, k.l, k.c, k.A, k.e9, k.e21)); H1, L1 = k.PH, k.PL; br, hi, lo, R = [], [], [], []
    for b in range(3, min(k.b, LAST) + 1):
        j = b - 2
        if j >= 2:
            if h[j] == h[j - 2:j + 3].max(): hi.append(h[j])
            if l[j] == l[j - 2:j + 3].min(): lo.append(l[j])
        x, a, p = c[b], A[b], c[b - 1]; rg = max(h[b] - l[b], 1e-9); mv = c[b] - o[b]; S = []
        for m in (48, 24, 12, 6):          # a spring of half an hour to four hours, broken by the close
            if b >= m:
                u, w = h[b - m:b].max(), l[b - m:b].min()
                if (u - w) / (A[b - 1] * m ** .5) <= th[m] and (x > u or x < w): s = 1 if x > u else -1; S.append((1, s, w if s > 0 else u, u if s > 0 else w)); break
        if abs(mv) >= .5 * rg and rg >= .8 * a:          # a known level, by a candle with a body
            V = [(h[:b].max(), l[:b].min()), (H1, L1)] + ([(h[:6].max(), l[:6].min())] if b >= 6 else []) + ([(hi[-1], lo[-1])] if hi and lo else [])
            for u, w in V:
                if x > u and p <= u: S.append((0, 1, l[max(b - 5, 0):b + 1].min(), u)); break
                if x < w and p >= w: S.append((0, -1, h[max(b - 5, 0):b + 1].max(), w)); break
        for q in br[:]:          # a level broken in the last 90 minutes is touched again and holds
            b0, s, E = q
            if b - b0 > 18 or (x - E) * s < -.6 * a: br.remove(q); continue
            t = (l if s > 0 else h)[max(b - 2, b0 + 1):b + 1]
            if b >= b0 + 2 and len(t):
                y = t.min() if s > 0 else t.max()
                if (y - E) * s <= .35 * a and (x - E) * s > 0 and (x - (h[b - 1] if s > 0 else l[b - 1])) * s > 0 and mv * s > 0: S.append((2, s, y, E)); br.remove(q)
        if b >= 6:          # a level swept and refused, or the structure turned
            for E in (h[:b - 2].max(), H1):
                if h[b - 2:b + 1].max() > E and x < E and mv < 0 and x < l[b - 1]: S.append((3, -1, h[b - 2:b + 1].max(), E)); break
            for E in (l[:b - 2].min(), L1):
                if l[b - 2:b + 1].min() < E and x > E and mv > 0 and x > h[b - 1]: S.append((3, 1, l[b - 2:b + 1].min(), E)); break
            if len(hi) > 1 and len(lo) > 1:
                if hi[-1] < hi[-2] and lo[-1] < lo[-2] and x > hi[-1] and p <= hi[-1]: S.append((3, 1, lo[-1], hi[-1]))
                if hi[-1] > hi[-2] and lo[-1] > lo[-2] and x < lo[-1] and p >= lo[-1]: S.append((3, -1, hi[-1], lo[-1]))
        if b > 6:
            if e9[b] > e21[b] > e21[b - 6] and l[b - 3:b].min() <= e21[b - 1] and x > h[b - 1]: S.append((4, 1, l[b - 3:b + 1].min(), e21[b]))
            if e9[b] < e21[b] < e21[b - 6] and h[b - 3:b].max() >= e21[b - 1] and x < l[b - 1]: S.append((4, -1, h[b - 3:b + 1].max(), e21[b]))
        for f, s, st, E in S:
            if f in (0, 1) and not any(q[1] == s and abs(q[2] - E) < .3 * a for q in br): br.append((b, s, E))
        done = set()
        for f, s, st, E in S:
            if (f, s) not in done: done.add((f, s)); R.append((b, f, int(s), float(np.clip((x - st) * s + .1 * a, .6 * a, 3.5 * a)), float(a), float(rg / a), float((x - o[0]) * s / k.adr), float(E)))
    return sorted(R, key=lambda r: (r[0], RANK[r[1]]))
def weak(r):
    """What a setup lacks by itself, None for nothing."""
    return "कैंडल में दम नहीं" if r[5] < .84 else "दिन की चाल के ख़िलाफ़" if r[1] != 3 and not r[6] > -.08 else None
def best(k, r):
    """A very good setup, which is not left for its premium (the owner, 2 Jan 2027, 16:26): a level or a spring broken while the index stands a whole range of yesterday away from yesterday's middle, and for a CALL a quiet opening and a quiet day before."""
    if r[1] > 1 or not k.out(float(k.c[k.d, r[0]])) * r[2] > 1: return False
    g, y = X.quiet(k, 1); return r[2] < 0 or g < .3 and y < .6
def size(e, dist, lot, plan=PLAN):
    """(lots, planned loss of one unit) for a premium e at the money and a stop that far away on the index."""
    f = max(X.TICK, X.SLIP * e); per = min(.5 * dist, e) + 2 * f + X.TAX * e; return math.floor(plan / (per * lot + X.FEE / 3)), per
class Hunter(Z.Fast):
    BOOK, TITLE, KEY, TF, PLAN, LV, EV = "HUNT", "Setup शिकारी टीम", "hunt", 5, PLAN, FAM, EV
    def __init__(self, E): super().__init__(E); self.seen = {}; self.R = {}
    def lost(self, p): return p["px"] - p["e"] <= -CUT * p["per"]
    def follow(self, p, S, k):
        """Six usual candles behind the best price, as in Fast; and once the move has gone four of them our way the stop stands at the entry at the latest."""
        d = p["side"]
        for i, y in enumerate(S[p["m"]:], p["m"]):
            y = float(y); p["top"] = max(p["top"], y) if d > 0 else min(p["top"], y)
            if (y - p["stop"]) * d <= 0: p["hit"] = True; break
            if i == p["b"] * 5 + 9 and "E" in p and (y - p["E"]) * d < 0: p["hit"] = p["fake"] = True; break          # the owner, 2 Jan 2027, 16:28: a false breakout is left on the very next candle
            v = p["top"] - d * TRAIL * p["a"]
            if (p["top"] - p["S"]) * d >= SAFE * p["a"] and (p["S"] - v) * d > 0: v = p["S"]
            p["stop"] = max(p["stop"], v) if d > 0 else min(p["stop"], v)
    def one(self, s, n):
        I = self.E.i50; S = I.S.get(s); O = [p for p in self.P() if p["sym"] == s]; m = n.hour * 60 + n.minute - 555; say = lambda w: self.look.__setitem__(s, w)
        if S is not None and (I.at.get(s, -9) != len(S) - 1 or m - len(S) > 3): S = None          # yesterday's or old minutes
        for p in O: self.manage(p, S, n)
        if S is None or len(S) < 5: return say("पहली 5 मिनट की कैंडल का इंतज़ार" if m < 10 else "ताज़ा भाव का इंतज़ार")
        today = n.date().isoformat(); b = len(S) // 5 - 1; key = f"{today}:{b}"
        if self.R.get(s, (None,))[0] != key: k = self.k[s] = I.book(s, n, S); self.R[s] = (key, setups(k, TH[s]))
        L = self.R[s][1]; F = [r for r in L if r[0] == b]; self.note(s, today, L)
        if any(p["sym"] == s for p in self.P()): return say("सौदा खुला है: घाटा तुरंत कटेगा, फ़ायदा चाल टूटने तक चलेगा")
        if self.off(): return say("नए सौदे आपने बंद किए हैं")
        if self.E.halted(): return say("नए सौदे अभी रुके हैं")
        if b > LAST: return say("2:45 के बाद नया सौदा नहीं")
        if not F: return say("अगले setup का इंतज़ार" + (f"; आज अब तक {len(L)} बने" if L else ""))
        if self.s.get(f"{self.KEY}_{s}") == key: return          # this candle has been talked over
        if len(S) - (b + 1) * 5 > 3: return say("एंट्री का भाव निकल चुका, पीछा नहीं करूँगा")
        T = [p for p in self.P() + self.P("CLOSED") if p["day"] == today]
        if sum(p.get("pnl", self.gain(p)) for p in T) - X.CAP * (1 + len(self.P())) < -X.DAY * X.START: return say("आज के नुकसान की हद पास है, अब कल")
        if sum(p["sym"] == s for p in T) >= MOST: return say("आज के 4 सौदे हो चुके")
        N = [r for r in F if not weak(r)]; G = [r for r in N if not PATIENT or best(self.k[s], r)]; r = (G or N or F)[0]; w = name(r[1], r[2]); C = "CALL" if r[2] > 0 else "PUT"; done = lambda t: (self.s.set(f"{self.KEY}_{s}", key), self.mark(s, r, t), say(t))[-1]
        if not G: return done(f"{w} ({C}) छोड़ा: {weak(r) or PLAIN}")
        ch = self.chain(s, n, 8)
        if not ch or time.time() - ch[3] > 240: return say(f"{w} ({C}) बना, पर ऑप्शन का ताज़ा भाव नहीं मिला" + ("। SENSEX के लिए Dhan जुड़ा होना ज़रूरी है" if s == "SENSEX" else ""))
        u, Q, e, _ = ch; st = X.IDX[s]["step"]; x = float(S[-1]); d = r[2]; K = float(round(x / st) * st); M = lambda cp: (lambda z: (z["bid"] + z["ask"]) / 2 if z and z["bid"] and z["ask"] else 0)(Q.get((K, cp))); ce, pe = M(1), M(-1); z = Q.get((K, d))
        if not ce or not pe or z["ask"] < 3: return say(f"{w} ({C}) बना, पर ऑप्शन का भाव नहीं मिला")
        sd = 100 * (ce + pe) / u
        top = not sd < DEAR and best(self.k[s], r)
        if not sd < DEAR and not top: return done(f"{w} ({C}) छोड़ा: setup बहुत अच्छा नहीं और premium भी महँगा है, {sd:.2f}% (सीमा {DEAR}%)")
        if z["ask"] - z["bid"] > max(.02 * z["ask"], .5): return say("Bid-Ask का फ़र्क बहुत बड़ा")
        t = next((t for t, y, v in __import__("council").held(self.E) if y == s and v * d < 0), None) if hasattr(self.E, "arena") else None
        if t: return done(f"{w} ({C}) छोड़ा: {t} उलटी तरफ़ सौदा रखे है")
        dist, a = r[3], r[4]; lot = self.lot(s, e); nl, per = size(z["ask"], dist, lot)
        if nl < 1: return done(f"{w} ({C}) छोड़ा: एक lot में भी नुकसान योजना से ऊपर जाता")
        p = dict(sym=s, side=d, K=K, exp=e.isoformat(), label=f"{X.IDX[s]['n']} {K:.0f} {C}", e=z["ask"], px=z["bid"], q=nl * lot, lots=nl, stop=x - d * dist, dist=dist, S=x, last=x, top=x, a=a, per=per, b=b, m=len(S), lv=[r[1]], E=r[7], dear=bool(top), day=today, r0=per * nl * lot + X.FEE, at=time.time()); p["room"] = dict(ok=True, f=0, g=0, why=f"{w}: अपनी जाँच से", kn=None, at=time.time(), talk=[], rg=None)
        self.s.addpos(p, self.BOOK, "OPEN"); done(p["label"] + f" ख़रीदा: {w}"); t = f"{w}{', बहुत अच्छा setup, इसलिए महँगे premium पर भी' if top else ''}, {r[7]:,.0f} का level। entry {x:,.0f}, stop {p['stop']:,.0f}, घाटा ₹{CUT * per * nl * lot:,.0f} के पास कटेगा"; self.s.log("trade", f"{self.TITLE}: {p['label']} ख़रीदा, ₹{z['ask']:,.2f}, {p['q']} units। {t}"); self.tell(f"{p['label']} ख़रीदा (Paper)", t)
    # ---------- what formed today, taken or not ----------
    def note(self, s, day, L):
        V = self.seen.get(s)
        if not V or V["d"] != day: V = self.seen[s] = dict(d=day, r={})
        for r in L: V["r"].setdefault(f"{r[0]}:{r[1]}:{r[2]}", [r[0], r[1], r[2], round(r[7]), weak(r) and "छोड़ा: " + weak(r)])
    def mark(self, s, r, t):
        q = self.seen[s]["r"].get(f"{r[0]}:{r[1]}:{r[2]}")
        if q: q[4] = t
    def view(self):
        at = lambda b: f"{(560 + 5 * b) // 60}:{(560 + 5 * b) % 60:02d}"; day = D.now().date().isoformat(); W = [[X.IDX[s]["n"], at(b), name(f, d), d, E, t or "देखा"] for s, V in self.seen.items() if V["d"] == day for b, f, d, E, t in V["r"].values()]; W.sort(key=lambda r: (int(r[1].split(":")[0]), r[1]), reverse=True); C = self.P("CLOSED"); by = {}
        for p in C: g = by.setdefault(p["lv"][0], [0, 0, 0.]); g[0] += 1; g[1] += int(p["pnl"] > 0); g[2] += float(p["pnl"])
        return {**super().view(), "seen": W[:30], "by": [[FAM[f], n, w, round(v)] for f, (n, w, v) in sorted(by.items())]}
