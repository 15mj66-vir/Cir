"""What the micro engines read: five-level order books of a few shares, one-minute bars, the opening auction, deals, participants' open interest, filings and world markets.
Everything is public NSE or Yahoo data. NSE gives five levels and totals, not single orders, and no client names: anything said about hidden orders or big buyers is an estimate and is marked so."""
import datetime as dt, math, threading, time, collections, csv, io
import numpy as np, requests
import data as D
CORE = ("RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "BHARTIARTL", "LT", "TCS", "SBIN")            # heaviest NIFTY names: together they stand in for the index book, which NSE's site does not show
WORLD = {"ES=F": "S&P 500 futures", "^VIX": "अमेरिकी VIX", "^TNX": "अमेरिकी 10 साल की ब्याज दर", "DX-Y.NYB": "डॉलर index", "INR=X": "डॉलर-रुपया", "CL=F": "कच्चा तेल", "GC=F": "सोना", "HG=F": "ताँबा", "^N225": "जापान", "^HSI": "हांगकांग", "^NSEI": "NIFTY", "^INDIAVIX": "India VIX", "^NSEBANK": "BANKNIFTY"}
QUOTE = "NextApi/apiClient/GetQuoteApi"; GAP = 1.6
def parse(j):
    """One order-book look. None when the book is empty, as it is outside market hours."""
    r = j["equityResponse"][0]; b, m, t = r["orderBook"], r["metaData"], r["tradeInfo"]; f = lambda k: float(b.get(k) or 0); bp, bq, ap, aq = ([f(f"{s}{w}{i}") for i in range(1, 6)] for s, w in (("buy", "Price"), ("buy", "Quantity"), ("sell", "Price"), ("sell", "Quantity")))
    if not (bp[0] > 0 and ap[0] > bp[0] and bq[0] > 0 and aq[0] > 0): return None
    try: at = dt.datetime.strptime(r["lastUpdateTime"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=D.IST).timestamp()
    except Exception: at = None
    return dict(t=time.time(), at=at, bp=bp, bq=bq, ap=ap, aq=aq, tb=f("totalBuyQuantity"), ts=f("totalSellQuantity"), px=float(b.get("lastPrice") or 0), vol=float(t.get("totalTradedVolume") or 0), vwap=float(m.get("averagePrice") or 0), tick=float((r.get("priceInfo") or {}).get("tickSize") or .05), dlv=float(t.get("deliveryToTradedQuantity") or 0), ic=float(t.get("impactCost") or 0), iep=float(m.get("iep") or 0), ieq=float(m.get("ieq") or 0), close=float(m.get("indicativeClose") or 0))
class Feed:
    def __init__(self, E): self.E = E; self.b = {}; self.m1 = {}; self.oi = collections.deque(maxlen=90); self.world = {}; self.part = []; self.deals = None; self.fil = []; self.auc = None; self.err = {}; self.ok = {}; self.t = {}; self.stop = 0; self.bad = 0; self.lat = collections.deque(maxlen=200); self.dup = self.gap = self.seen = 0; self.lock = threading.RLock()
    def due(self, k, s):
        if time.time() - self.t.get(k, 0) < s: return False
        self.t[k] = time.time(); return True
    def take(self, k, f):
        """Run one source; a failure is noted by name and never stops the others."""
        try: r = f(); self.ok[k] = time.time(); self.err.pop(k, None); return r
        except Exception as e: self.err[k] = f"{type(e).__name__}"[:60]; return None
    def focus(self):
        A = self.E.arena; hot = [x["s"] for x in A.hot if x.get("ok")] + [x["s"] for x in A.hot] + [p["sym"] for p in A.P() if p["mkt"] == "EQ" and p["agent"] == "micro"]; return list(dict.fromkeys(list(CORE) + [s for s in hot if not s.endswith(".BO")]))[:14]
    def add(self, s, x):
        q = self.b.setdefault(s, collections.deque(maxlen=240)); self.seen += 1
        if q and q[-1]["at"] == x["at"] and q[-1]["vol"] == x["vol"] and q[-1]["bq"] == x["bq"] and q[-1]["aq"] == x["aq"]: self.dup += 1; return False
        if q and (x["vol"] < q[-1]["vol"] or x["at"] and q[-1]["at"] and x["at"] < q[-1]["at"]):
            if x["t"] - q[-1]["t"] < 3600: self.dup += 1; return False                    # out of order: refused
            q.clear()
        if q and x["t"] - q[-1]["t"] > 120: self.gap += 1
        if x["at"]: self.lat.append(max(0., x["t"] - x["at"]))
        q.append(x); return True
    def books(self):
        """One slow round over the focus shares. After refusals it rests, so the option desk's own NSE access is never put at risk."""
        if time.time() < self.stop: return
        for s in self.focus():
            t = time.time()
            try:
                x = parse(D.nse(QUOTE, functionName="getSymbolData", marketType="N", series="EQ", symbol=s)); self.bad = 0; self.ok["order book"] = time.time(); self.err.pop("order book", None)
                if x:
                    with self.lock: self.add(s, x)
            except Exception as e:
                self.bad += 1; self.err["order book"] = type(e).__name__
                if self.bad >= 3: self.stop = time.time() + 600; self.bad = 0; return
            time.sleep(max(0, GAP - (time.time() - t)))
    def minutes(self):
        for s, y in [("NIFTY", "^NSEI")] + [(s, s + ".NS") for s in self.focus()]:
            c = D.chart(y, "5d", "1m"); q = c["indicators"]["quote"][0]; R = [(t, h, l, x, v or 0) for t, h, l, x, v in zip(c["timestamp"], q["high"], q["low"], q["close"], q["volume"]) if None not in (h, l, x)]; self.m1[s] = np.array(R, float)
        return True
    def chainoi(self):
        for e, k in list(self.E.O.c.items())[:1]:
            if not self.oi or self.oi[-1][0] != k["at"]: self.oi.append((k["at"], e, k["S"], {z: (v["oi"], v["p"], v.get("v", 0)) for z, v in k["C"].items() if abs(z[0] / k["S"] - 1) < .04}))
    def participants(self, d):
        out = []
        for _ in range(12):
            r = requests.get(f"https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv", headers=D.H, timeout=20)
            if r.ok and "Client" in r.text: L = list(csv.reader(io.StringIO(r.text)))[1:]; h = [x.strip() for x in L[0]]; out.append((d, {x[0].strip(): {a: float(b or 0) for a, b in zip(h[1:], x[1:]) if a} for x in L[1:6]}))
            if len(out) == 2: break
            d -= dt.timedelta(1)
        return out
    def auction(self):
        j = D.nse("market-data-pre-open", key="ALL"); R = []
        for x in j["data"]:
            p = x["detail"]["preOpenMarket"]; m = x["metadata"]; b, s = float(p.get("totalBuyQuantity") or 0), float(p.get("totalSellQuantity") or 0)
            if not (p.get("IEP") and m.get("previousClose") and b + s): continue
            g = 100 * (float(p["IEP"]) / float(m["previousClose"]) - 1); R.append(dict(s=m["symbol"], g=g, un=(b - s) * float(p["IEP"]) / 1e7, i=(b - s) / (b + s), q=float(p.get("finalQuantity") or p.get("totalTradedVolume") or 0), to=float(m.get("totalTurnover") or 0))) if abs(g) < 20 else None
        return dict(at=j.get("timestamp"), up=int(j.get("advances") or 0), dn=int(j.get("declines") or 0), rows=sorted(R, key=lambda x: -x["to"])[:200])
    def slow(self):
        n = D.now(); d = D.last_done(n)
        if self.due("world", 1800 if len(self.world) > 8 else 300):
            for y in WORLD:
                r = self.take("दुनिया के बाज़ार", lambda: D.daily(y, "2y"))
                if r: self.world[y] = dict(zip(r[0], r[4]))
        if self.due("deals", 3600): self.deals = self.take("bulk/block deal", lambda: D.nse("snapshot-capital-market-largedeal")) or self.deals
        if (not self.part or self.part[0][0] < d) and self.due("part", 1800): self.part = self.take("किसके कितने सौदे (participant OI)", lambda: self.participants(d)) or self.part
        if self.due("fil", 900):
            r = self.take("कंपनियों की घोषणाएँ", lambda: D.nse("corporate-announcements", index="equities"))
            if r: S = {x["seq_id"] for x in self.fil}; self.fil = ([dict(seq_id=x.get("seq_id"), s=x.get("symbol"), d=str(x.get("desc") or "")[:90], w=str(x.get("voiceSummary") or x.get("attchmntText") or "")[:260], at=x.get("sort_date")) for x in r if x.get("seq_id") not in S] + self.fil)[:400]
        a = self.auc and str(self.auc.get("at")); t = n.time()
        if (not a or D.tday(n.date()) and dt.time(9, 8) <= t < dt.time(9, 40) and not a.startswith(f"{n:%d-%b-%Y}")) and self.due("auc", 120): self.auc = self.take("सुबह की auction", self.auction) or self.auc
        if D.nse_open(n) and self.due("m1", 420) or not self.m1 and self.due("m1b", 600): self.take("1 मिनट के भाव", self.minutes)
        self.chainoi()
