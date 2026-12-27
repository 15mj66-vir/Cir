"""The order book in the assessment before an entry (27 Dec 2026, 16:44, on the owner's order: "include the order book too, where there is one").
Dhan sends five levels of the book with every price it is asked for; the app asks for every liquid share twice a minute and used to throw the book away. `Tape` keeps the last looks of each name. An index has no book of its own, so its nearest future stands for it; for a commodity it is the MCX future.
One look can be a bluff (orders are placed and taken back), so an answer needs at least three looks. The mathematics is micromath.py's and the weights are those the micro lab learns, nothing is entered twice.
What it may stop: a share whose book has only one side (circuit), or whose spread costs more than the tests of the app allowed for. Both are facts about cost, not forecasts. Its direction is told and not enforced: nobody sells old order books, so it has no past record. `Book.judge` writes one from now on: thirty minutes later, was the word right, against what the other shares did meanwhile. Reads only; nothing here can send an order."""
import collections, threading, time, traceback
import numpy as np
import data as D, micromath as X
KEEP, SPAN, FRESH, NEED, WORD = 24, 600, 25, 3, .2          # looks kept a name; seconds a look counts; age at which a new one is asked for; looks an answer needs; strength from which it takes a side
WIDE = 20.          # basis points of spread: half of it is the 0.1% a side that every share test of the app paid
AHEAD, EVERY = 1800, 600
FUT = {"NIFTY": "FUT:NIFTY", "BANKNIFTY": "FUT:BANKNIFTY", "FINNIFTY": "FUT:FINNIFTY", "SENSEX": "FUT:SENSEX"}
class Tape:
    """Looks at the book, kept small: 5 prices and quantities a side, totals, last price, volume, average price, time."""
    def __init__(self): self.b = {}; self.lock = threading.Lock(); self.n = 0
    def add(self, y, x, t=None):
        """x: one name of Dhan's quote. A name without a book (an index) adds nothing."""
        d = x.get("depth") or {}; s = lambda k: ([dict(z or {}) for z in d.get(k) or []] + [{}] * 5)[:5]; B, A = s("buy"), s("sell"); g = lambda L, k: [float(z.get(k) or 0) for z in L]; v = np.array(g(B, "price") + g(B, "quantity") + g(A, "price") + g(A, "quantity") + [float(x.get(k) or 0) for k in ("buy_quantity", "sell_quantity", "last_price", "volume", "average_price")] + [t or time.time()])
        if not (v[5] > 0 or v[15] > 0): return False
        with self.lock:
            q = self.b.setdefault(y, collections.deque(maxlen=KEEP))
            if q and (v[23] < q[-1][23] or v[25] - q[-1][25] > 3600): q.clear()          # a new session
            q.append(v); self.n += 1
        return True
    def looks(self, y, now=None):
        """The looks of the last ten minutes in the form micromath reads."""
        now = now or time.time()
        with self.lock: L = [v for v in self.b.get(y) or () if now - v[25] <= SPAN]
        R = []
        for v in L:
            p = np.unique(np.r_[v[0:5], v[10:15]]); p = np.diff(p[p > 0]); R.append(dict(t=float(v[25]), at=float(v[25]), bp=v[0:5].tolist(), bq=v[5:10].tolist(), ap=v[10:15].tolist(), aq=v[15:20].tolist(), tb=float(v[20]), ts=float(v[21]), px=float(v[22]), vol=float(v[23]), vwap=float(v[24]), tick=round(max(float(p.min()), .01), 2) if len(p) else .05, dlv=0., ic=0.))
        return R
def whole(x): return x["bp"][0] > 0 and x["bq"][0] > 0 and x["ap"][0] > x["bp"][0] and x["aq"][0] > 0
class Book:
    def __init__(self, E):
        self.E, self.s = E, E.s; self.T = Tape(); self.wait = collections.deque(); self.at = 0; self.err = None; self.rec = self.s.get("ob_rec") or {}
        if getattr(E, "dn", None): E.dn.tape = self.T
    # ---------- reading ----------
    def name(self, s):
        """(name in the tape, what is read for it)."""
        if s in FUT: return FUT[s], f"{s} future"
        import room
        y = s if s in room.MCX.values() else None if s in self.E.H.names else room.MCX.get(s) or room.MCX.get(s.rstrip("M")) or room.MCX.get(s.replace("MINI", "").replace("PETAL", "").replace("GUINEA", "").replace("MIC", ""))
        return (y, "MCX future") if y else (s + ".NS", "शेयर")
    def opened(self, y): return D.mcx_open() if y.endswith("=F") else D.nse_open()
    def fetch(self, y):
        """One look now: from Dhan, for a share otherwise from NSE's own page."""
        dn = self.E.dn
        if dn.on():
            try: dn.quotes([y]); self.err = None; return
            except Exception as e: self.err = type(e).__name__
        if y.endswith(".NS"):
            import microdata as MD
            try:
                z = MD.parse(D.nse(MD.QUOTE, functionName="getSymbolData", marketType="N", series="EQ", symbol=y[:-3]))
                if z: self.T.add(y, dict(depth=dict(buy=[dict(price=p, quantity=q) for p, q in zip(z["bp"], z["bq"])], sell=[dict(price=p, quantity=q) for p, q in zip(z["ap"], z["aq"])]), buy_quantity=z["tb"], sell_quantity=z["ts"], last_price=z["px"], volume=z["vol"], average_price=z["vwap"]))
            except Exception as e: self.err = type(e).__name__
    def look(self, s, ask=True):
        """The numbers of a name's book now. st: ok, one (one side only), few (not enough looks), none, shut."""
        y, of = self.name(s)
        if not self.opened(y): return dict(st="shut", of=of)
        L = self.T.looks(y)
        for k in range(NEED if ask else 0):          # what the tape already has is not asked again
            if len(L) >= NEED and time.time() - L[-1]["t"] <= FRESH: break
            n = len(L); self.fetch(y); L = self.T.looks(y)
            if len(L) == n and k: break
        if not L or time.time() - L[-1]["t"] > 90: return dict(st="none", of=of)
        x = L[-1]
        if not whole(x): return dict(st="one", of=of, s=1 if x["bq"][0] > 0 else -1)
        W = [z for z in L if whole(z)]; m = X.flow(W, NEED); r = dict(st="ok" if m else "few", of=of, n=len(W), span=W[-1]["t"] - W[0]["t"], sp=(x["ap"][0] - x["bp"][0]) / X.mid(x) * 1e4, bid=x["bp"][0], ask=x["ap"][0], b5=float(np.dot(x["bp"], x["bq"])), a5=float(np.dot(x["ap"], x["aq"])), tot=X.imbalance(x["tb"], x["ts"]))
        if m: r.update(v=float(np.clip(self.fused(m), -1, 1)), imb=m["imba"], ofi=m["ofi"], delta=m["delta"], bw=m["wallp"], bwx=m["wall"], aw=m["awallp"], awx=m["awall"], fr=X.fragile(m))
        return r
    def fused(self, m):
        ml = getattr(self.E, "ml", None)
        if ml: return ml.fused(m)
        e = X.engines(m); return float(np.mean(list(e.values())))
    def report(self, s, d, share=True):
        """The agent's word for side d and whether it stops the trade."""
        try: r = self.look(s)
        except Exception as e: self.err = type(e).__name__; traceback.print_exc(); r = dict(st="none", of="")
        k = r["st"]; ok, v = True, 0; cr = lambda x: f"₹{x / 1e7:,.1f} करोड़" if x >= 1e7 else f"₹{x / 1e5:,.1f} लाख"; p = lambda x: f"₹{x:,.2f}" if x < 1000 else f"₹{x:,.1f}"
        if k == "shut": w = "बाज़ार बंद है। Order book बाज़ार खुलने पर ही बनती है"
        elif k == "none": w = "इस नाम की order book अभी नहीं मिली, इसलिए इस पर राय नहीं"
        elif k == "one":
            v = r["s"] * d; w = "सिर्फ़ ख़रीदार हैं, बेचने वाला कोई नहीं (ऊपर का circuit)" if r["s"] > 0 else "सिर्फ़ बेचने वाले हैं, ख़रीदार कोई नहीं (नीचे का circuit)"
            if share: ok = False
        else:
            w = f"{r['of']}: ख़रीद के {cr(r['b5'])} और बिक्री के {cr(r['a5'])} के order पहले 5 भाव पर; bid {p(r['bid'])}, ask {p(r['ask'])}, फ़र्क {r['sp'] / 100:.2f}%"
            if k == "few": w += ". झलकें कम हैं, इसलिए दिशा पर चुप"
            else:
                v = (1 if r["v"] > WORD else -1 if r["v"] < -WORD else 0) * d; side = lambda x: "ख़रीद" if x > 0 else "बिक्री"; w += f". {r['n']} झलक में ज़ोर {side(r['v']) + ' की तरफ़' if abs(r['v']) > WORD else 'बराबर का'} ({r['v']:+.2f}); नए order {side(r['ofi'])} में ज़्यादा, सौदे {side(r['delta'])} की तरफ़ से" + (f"; {p(r['bw'])} पर बड़ा ख़रीद order" if r["bwx"] > 2.5 else "") + (f"; {p(r['aw'])} पर बड़ा बिक्री order" if r["awx"] > 2.5 else "")
            if share and r["sp"] > WIDE: ok = False; w += f". फ़र्क {WIDE / 100:.1f}% से ज़्यादा है, सौदा महँगा पड़ेगा"
        return dict(ok=ok, v=v if d else 0, w=w, st=k, n="Order Book एजेंट", j="अभी बाज़ार में लगे असली order", why=("order book: " + ("एक तरफ़ के order ही नहीं हैं" if k == "one" else f"ख़रीद-बिक्री का फ़र्क {r['sp'] / 100:.2f}% है, बहुत बड़ा")) if not ok else None, sc=round(r["v"], 2) if "v" in r else None)
    # ---------- its own record ----------
    def judge(self, now=None):
        """Every ten minutes the word of each liquid share is written down, half an hour later compared with what the share did beyond the others."""
        now = now or time.time()
        while self.wait and now - self.wait[0][0] >= AHEAD:
            t, C = self.wait.popleft()
            if now - t > AHEAD + 420: continue
            R = []
            for y, m, v in C:
                L = self.T.looks(y, now)
                if L and whole(L[-1]) and now - L[-1]["t"] < 120: R.append((v, (X.mid(L[-1]) / m - 1) * 1e4))
            if len(R) < 50: continue
            a = np.array(R); a[:, 1] -= np.median(a[:, 1]); a = a[abs(a[:, 0]) > WORD]
            if len(a): g = np.sign(a[:, 0]) * a[:, 1]; k = time.strftime("%Y-%m-%d", time.gmtime(t + 19800)); z = self.rec.setdefault(k, [0, 0, 0.]); z[0] += len(g); z[1] += int((g > 0).sum()); z[2] += float(np.clip(g, -300, 300).sum()); self.rec = dict(sorted(self.rec.items())[-120:]); self.s.set("ob_rec", self.rec)
        if now - self.at < EVERY: return
        self.at = now; C = []
        for y in [y for y in list(self.T.b) if y.endswith(".NS")]:
            L = [z for z in self.T.looks(y, now) if whole(z)]
            if len(L) >= 5 and now - L[-1]["t"] < 90: C.append((y, X.mid(L[-1]), self.fused(X.flow(L, NEED))))
        if C: self.wait.append((now, C))
    def record(self):
        n, h, b = (sum(z[i] for z in self.rec.values()) for i in range(3)); return dict(days=len(self.rec), n=n, hit=round(100 * h / n) if n else None, bp=round(b / n, 1) if n else None)
    def run(self):
        """The indices' futures and the commodities have no other asker, so their looks are taken here."""
        time.sleep(45)
        while True:
            try:
                L = (list(FUT.values()) if D.nse_open() else []) + (["GC=F", "SI=F", "CL=F", "NG=F"] if D.mcx_open() else [])
                if L and self.E.dn.on(): self.E.dn.quotes(L); self.err = None
                if D.nse_open(): self.judge()
                elif self.wait: self.wait.clear()
            except Exception as e: self.err = type(e).__name__
            time.sleep(20 if D.nse_open() or D.mcx_open() else 60)
    def health(self): return dict(names=len(self.T.b), looks=self.T.n, err=self.err, **self.record())
