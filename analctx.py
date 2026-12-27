"""What the analysis department (analysis.py) works with for one name: finished candles, their structure on three scales, sessions of 5 minutes, profiles, the option chain, the order book, world prices. Each part is worked out once, when a tool first asks for it, and what the app has already is asked from the tool that has it (dept, room, htf, foot, obook, algo). `hist` means candles only: the test on old prices uses that."""
import datetime as dt, math
from functools import cached_property as cp
import numpy as np
import chartx as X, data as D, dept as G, quant as Q
ASIA = ("^N225", "^HSI", "^KS11", "^NSEI", "^NSEBANK", "^INDIAVIX")
class No(Exception): """The value cannot be had now; the text says why."""
rs = G.rs; sg = G.sg; w1 = {1: "ऊपर", -1: "नीचे", 0: "साफ़ नहीं"}; up = lambda b: "ऊपर" if b > 0 else "नीचे"; pc = lambda x, k=1: f"{100 * x:.{k}f}%"; pp = lambda x, k=1: f"{100 * x:+.{k}f}%"; cr = lambda q: f"₹{q / 1e7:,.2f} करोड़"; yn = lambda b: "हाँ" if b else "नहीं"
Nc = lambda x: .5 * math.erfc(-x / 2 ** .5)
def corr(a, b): return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and np.std(a) > 0 and np.std(b) > 0 else 0.
def prof(h, l, w, bins=50):
    """Volume (or time) spread over each candle's range: centres, weights, busiest price, band of 70%."""
    a, b = float(np.min(l)), float(np.max(h))
    if not b > a or not np.sum(w) > 0: return None
    g = np.linspace(a, b, bins + 1); k = g[1] - g[0]; p = np.clip(np.minimum(h[:, None], g[1:]) - np.maximum(l[:, None], g[:-1]), 0, None); p = (p / np.maximum(h - l, 1e-9)[:, None] * w[:, None]).sum(0); i = j = int(p.argmax()); q = p[i]; T = .7 * p.sum()
    while q < T and (i > 0 or j < bins - 1):
        x, y = p[i - 1] if i else -1, p[j + 1] if j < bins - 1 else -1
        if x >= y: i -= 1; q += x
        else: j += 1; q += y
    return dict(g=(g[1:] + g[:-1]) / 2, p=p, poc=float((g[p.argmax()] + g[p.argmax() + 1]) / 2), val=float(g[i]), vah=float(g[j + 1]), k=float(k), lo=a, hi=b)
class Ctx:
    def __init__(self, s, days, B, x, S, k, E=None, m=None, d=None):
        self.s, self.D, self.x, self.G, self.k, self.E, self.m = s, days, x, S, k, E, m; self.hist = E is None; self.o, self.h, self.l, self.c, self.v = (np.asarray(q, float) for q in B); self.n = len(self.c); self.px = float(self.c[-1]); self.f = Q.features(self.o, self.h, self.l, self.c, np.maximum(self.v, 1)); self.a = np.maximum(self.f["atr"], 1e-9); self.at = float(self.a[-1]); self.vol = bool(x["vol"]); T = k["T"]; q = T.get(11, 0) + T.get(12, 0) + T.get(13, 0) + x["tr"]; self.d = d or (1 if q >= 0 else -1); self.idx = s in X.IDX
        self.W2 = X.swings(self.h, self.l, self.a); self.L, self.Ev, self.tr = X.structure(self.W2, self.c); self.W1 = X.swings(self.h, self.l, self.a, 1.); self.L1, self.E1, self.t1 = X.structure(self.W1, self.c); self.W4 = X.swings(self.h, self.l, self.a, 4.); self.L4, self.E4, self.t4 = X.structure(self.W4, self.c)
    # ---------- small helpers ----------
    def g(self, k, note=""):
        """The value of check k of the two hundred: nothing is worked out twice."""
        z = self.G.get(k)
        if not z or z[2] != "ok": raise No(z[1] if z else "अभी नहीं मिला")
        return z[0], z[1] + note
    def live(self):
        if self.hist: raise No("सिर्फ़ चलती ऐप में")
        return self.E
    def ago(self, i): k = self.n - 1 - int(i); return "आख़िरी candle में" if k <= 0 else f"{k} दिन पहले"
    def near(self, lo, hi, k=.5): return lo - k * self.at <= self.px <= hi + k * self.at
    def volume(self):
        if not self.vol: raise No("index की अपनी मात्रा नहीं होती; शेयर चुनें")
        return self.v
    def ev(self, E, n=None, s=None): return next((e for e in reversed(E) if (n is None or e["n"] == n) and (s is None or e["s"] == s)), None)
    def say(self, e, old=25):
        """(word, text) of a break."""
        if not e: return 0, "इस चार्ट में नहीं"
        k = self.n - 1 - e["i"]; return (e["s"] if k <= old else 0), f"{e['n']} {up(e['s'])}, {rs(e['p'])}, {self.ago(e['i'])}" + ("" if k <= old else "; पुराना, गिना नहीं")
    def after(self, m, k=10):
        """What came k days after every earlier day on which m was true: (cases, share that rose, share of all days that rose)."""
        m = np.asarray(m, bool)[:-k]; r = self.c[k:] / self.c[:-k] - 1; return int(m.sum()), float((r[m] > 0).mean()) if m.any() else 0., float((r[60:] > 0).mean())
    def ema(self, n):
        if self.n < n: raise No(f"{n} दिन का इतिहास नहीं")
        return Q.ema(self.c, n)
    @cp
    def r(self): return self.c[1:] / self.c[:-1] - 1
    @cp
    def lr(self): return np.diff(np.log(self.c))
    @cp
    def tp(self): return (self.h + self.l + self.c) / 3
    @cp
    def vr(self): m = np.r_[np.nan, np.cumsum(self.v)]; q = np.full(self.n, np.nan); q[50:] = self.v[50:] / np.maximum((np.cumsum(self.v)[49:-1] - np.r_[0, np.cumsum(self.v)[:-51]]) / 50, 1); return np.nan_to_num(q, nan=1.)
    @cp
    def rng(self): return np.maximum(self.h - self.l, 1e-9)
    @cp
    def pos(self): return (self.c - self.l) / self.rng
    @cp
    def body(self): return self.c - self.o
    @cp
    def macd(self): m = Q.ema(self.c, 12) - Q.ema(self.c, 26); return m, Q.ema(m, 9)
    @cp
    def wk(self): return G.pack(self.o, self.h, self.l, self.c, self.v, [d.toordinal() - d.weekday() for d in self.D])
    @cp
    def mo(self): return G.pack(self.o, self.h, self.l, self.c, self.v, [d.year * 12 + d.month for d in self.D])
    @cp
    def qt(self): return G.pack(self.o, self.h, self.l, self.c, self.v, [d.year * 4 + (d.month - 1) // 3 for d in self.D])
    @cp
    def zn(self): return X.zones(self.o[-260:], self.h[-260:], self.l[-260:], self.c[-260:], self.a[-260:])
    @cp
    def bs(self): return G.bases(self.o, self.h, self.l, self.c, self.a)
    @cp
    def fvg(self): return G.gaps(self.h, self.l, self.c)
    @cp
    def ob(self): return G.blocks(self.Ev, self.o, self.h, self.l, self.c)
    @cp
    def lines(self): return X.lines(self.W2, self.n, self.at)
    @cp
    def shp(self): return X.shapes(self.W2, self.c, self.at)
    @cp
    def pf(self):
        m = min(250, self.n); p = prof(self.h[-m:], self.l[-m:], self.v[-m:] if self.vol else np.ones(m));
        if not p: raise No("profile नहीं बना")
        return p
    @cp
    def brk(self):
        """The last close beyond the 20 days before it, within 30 days: day, side, level, volume, how it held."""
        for t in range(self.n - 1, max(21, self.n - 31), -1):
            for s, p in ((1, self.h[t - 20:t].max()), (-1, self.l[t - 20:t].min())):
                if (self.c[t] - p) * s > 0 and (self.c[t - 1] - p) * s <= 0: q = self.c[t + 1:]; b = ((q - p) * s <= 0); return dict(t=t, s=s, p=float(p), vr=float(self.vr[t]), pos=float(self.pos[t] if s > 0 else 1 - self.pos[t]), big=float(self.rng[t] / self.a[t - 1]), held=int(len(q)), back=int(b.argmax()) + 1 if b.any() else 0, ret=bool(((self.l[t + 1:] <= p + .3 * self.at) if s > 0 else (self.h[t + 1:] >= p - .3 * self.at)).any()), now=bool((self.px - p) * s > 0))
        return None
    def bq(self):
        """Quality of the last break in 100."""
        b = self.brk
        if not b: raise No("30 दिन में 20 दिन वाला कोई स्तर नहीं टूटा")
        t = b["t"]; w = (self.h[t - 10:t].max() - self.l[t - 10:t].min()) / max(self.h[t - 50:t].max() - self.l[t - 50:t].min(), 1e-9) if t > 50 else 1; e = Q.ema(self.c[:t + 1], 50)[-1]; L = [("volume", 25 if not self.vol else 25 * min(1, b["vr"] / 2), self.vol), ("बंद भाव", 20 * b["pos"], 1), ("candle का फैलाव", 15 * min(1, b["big"] / 1.5), 1), ("पहले सिकुड़न", 20 * (w < .5), 1), ("बड़ा ट्रेंड साथ", 20 * ((self.c[t] - e) * b["s"] > 0), 1)]; T = sum(x for _, x, k in L if k) / (1 if self.vol else .75); return b, float(T), [n for n, x, k in L if k and x >= 12]
    @cp
    def dv(self):
        """Divergence of RSI at the last two turns: [(name, side)] regular and hidden, within 30 days."""
        r = self.f["rsi"]; R = []
        for s in (1, -1):
            q = [z for z in self.W2 if z[2] == s][-2:]
            if len(q) == 2 and self.n - 1 - q[1][0] <= 30:
                a, b = q; dp, dr = b[1] - a[1], r[b[0]] - r[a[0]]
                if dp * s > 0 and dr * s < -2: R.append(("regular", -s, a[1], b[1]))
                elif dp * s < 0 and dr * s > 2: R.append(("hidden", s and -s, a[1], b[1]))
        return R
    @cp
    def rev(self):
        """Signs of a turn, for each side, in 100."""
        x = self.x; O = {1: [], -1: []}
        q = x["sv"]["sweep"]
        if q: O[q["s"]].append((20, "stop उड़ाकर पलटा"))
        e = self.ev(self.E1, "CHoCH")
        if e and self.n - 1 - e["i"] <= 8: O[e["s"]].append((25, "छोटा CHoCH"))
        for n, s, *_ in self.dv:
            if n == "regular": O[s].append((15, "RSI divergence"))
        if x["ph"] in ("exup", "exdn"): O[-1 if x["ph"] == "exup" else 1].append((15, "थकान"))
        if self.vol and self.vr[-3:].max() > 2.5: t = self.n - 3 + int(self.vr[-3:].argmax()); O[1 if self.c[t] < self.c[max(0, t - 10)] else -1].append((10, "climax volume"))
        n, s = G.candle(self.o, self.h, self.l, self.c, self.at)
        if s and s * (self.c[-2] - self.c[-8]) < 0: O[s].append((15, "पलटाव वाली candle"))
        for a, s in x["pat"]: O[s].append((15, a))
        return {s: (min(100, sum(p for p, _ in L)), [w for _, w in L]) for s, L in O.items()}
    # ---------- inside the day ----------
    @cp
    def m5(self):
        E = self.live()
        try: r = E.foot.get(self.s); B, oi, ex, of, src = E.foot.bars(self.s)
        except Exception: raise No("5 मिनट के भाव अभी नहीं मिले")
        B = [np.asarray(q, float) for q in B]; b = ((B[0] + 19800) % 86400 // 60 - 555) // 5; ok = (b >= 0) & (b < 75); B = [q[ok] for q in B]
        if self.idx and oi is None: B[5] = np.zeros(len(B[0]))
        d = ((B[0] + 19800) // 86400).astype(int); return dict(B=B, slot=b[ok].astype(int), d=d, vol=B[5][-300:].sum() > 0, of=of, src=src, r=r)
    @cp
    def ses(self):
        """Sessions of 5-minute candles, oldest first: day, slot, o, h, l, c, v."""
        m = self.m5; R = []
        for k in np.unique(m["d"]): i = m["d"] == k; R.append(dict(day=dt.date.fromordinal(int(k) + 719163), k=m["slot"][i], **dict(zip("ohlcv", [q[i] for q in m["B"][1:]]))))
        R = [r for r in R if len(r["c"]) >= 6]
        if not R: raise No("दिन के अंदर की candle नहीं मिली")
        return R
    @cp
    def last(self): return self.ses[-1]
    def tag(self, r=None): r = r or self.last; return "आज" if r["day"] == D.now().date() else f"{r['day']:%d-%m} को"
    def tpo(self, r=None):
        """Market profile of a session: half-hour letters over price, with its busiest price, value, lone letters and the two ends."""
        r = r or self.last; a, b = float(r["l"].min()), float(r["h"].max()); n = 30; g = np.linspace(a, b, n + 1); M = np.zeros((13, n), bool)
        for k, h, l in zip(r["k"], r["h"], r["l"]): i, j = np.clip(np.searchsorted(g, [l, h], "right") - 1, 0, n - 1); M[min(12, k // 6), i:j + 1] = True
        t = M.sum(0); q = prof(r["h"], r["l"], r["v"] if self.m5["vol"] else np.ones(len(r["h"])), 30); i = r["k"] < 12; c = (g[1:] + g[:-1]) / 2; e = lambda T: int((np.cumsum(T != 1) == 0).sum()); return dict(q or {}, t=t, c=c, tpoc=float(c[t.argmax()]), ib=(float(r["h"][i].max()), float(r["l"][i].min())) if i.any() else None, sp=[float(x) for x, z in zip(c[2:-2], t[2:-2]) if z == 1], top=e(t[::-1]), bot=e(t), hi=b, lo=a, done=len(r["c"]) >= 70)
    @cp
    def tps(self): return [self.tpo(r) for r in self.ses[-21:]]
    @cp
    def lee(self):
        """A guess of buying less selling from 5-minute candles alone: volume split by where each candle closed. Marked as a guess wherever it is shown."""
        m = self.m5
        if not m["vol"]: raise No("इसमें मात्रा का data नहीं; index के लिए Dhan का future चाहिए")
        r = self.last; k = np.maximum(r["h"] - r["l"], 1e-9); dl = r["v"] * (2 * r["c"] - r["h"] - r["l"]) / k; return dict(d=dl, cum=np.cumsum(dl), v=r["v"], c=r["c"], h=r["h"], l=r["l"], o=r["o"])
    # ---------- the order book ----------
    @cp
    def bk(self):
        E = self.live()
        try: r = E.ob.look(self.s)
        except Exception: raise No("order book नहीं मिली")
        if r["st"] in ("shut", "none", "one"): raise No(dict(shut="बाज़ार बंद है; order book चलते बाज़ार में ही मिलती है", none="order book नहीं मिली; Dhan या Angel One जुड़ा होना चाहिए", one="सिर्फ़ एक तरफ़ के order हैं (circuit)")[r["st"]])
        return r
    @cp
    def fl(self):
        import micromath as MM
        r = self.bk; E = self.E; F = MM.flow([z for z in E.ob.T.looks(E.ob.name(self.s)[0]) if z["bq"][0] > 0 and z["aq"][0] > 0], 3) if r["st"] == "ok" else None
        if not F: raise No("order book की तीन झलक पूरी नहीं हुईं")
        return F
    @cp
    def top(self): self.bk; return self.E.ob.T.looks(self.E.ob.name(self.s)[0])[-1]
    # ---------- futures and options ----------
    @cp
    def fo(self):
        E = self.live(); z = E.anl.file()
        if not z: raise No("NSE की F&O फ़ाइल अभी पढ़ी जा रही है")
        r = z.get(self.s)
        if not r: raise No("SENSEX के future की यह बात BSE की फ़ाइल से नहीं पढ़ी जाती" if self.s == "SENSEX" else "इसका F&O नहीं है")
        return r
    @cp
    def fut(self):
        f = [q for q in self.fo["fut"] if q[1] > 0]
        if not f: raise No("future का भाव नहीं मिला")
        return f
    @cp
    def cn(self):
        """(near, month, far) chains of the last closing file."""
        E = self.live(); C = E.algo.chain0(self.s); d = E.algo.day.get(self.s) or (E.algo.raw or (0, 0, 0, None))[3]
        if not C or not d: raise No("option chain अभी नहीं पढ़ी गई" if not E.algo.raw else "इसके option नहीं हैं")
        n, m, f, w = E.algo.exps(C, d); a = C.get(n) or C.get(m)
        if not a: raise No("option chain में काफ़ी भाव नहीं")
        return a, C.get(m) or a, C.get(f)
    @cp
    def z(self):
        E = self.live()
        try: return E.algo.zed(self.s)[0]
        except Exception: raise No("इसकी IV का एक साल का इतिहास नहीं रखा गया")
    @cp
    def oc(self):
        f = (self.live().oc.F.get("R") or {}).get(self.s)
        if f: return f
        a, m, _ = self.cn; k = a.strikes; O = {c: np.array([a.oi[a.ix[q, c]] if (q, c) in a.ix else 0. for q in k]) for c in (1, -1)}; ce, pe = O[1], O[-1]; return dict(S=a.S, iv=a.atm, pcr=float(pe.sum() / max(ce.sum(), 1)), cw=float(k[ce.argmax()]), pw=float(k[pe.argmax()]), pain=float(k[np.argmin([(ce * np.maximum(0, z - k)).sum() + (pe * np.maximum(0, k - z)).sum() for z in k])]), co=float(ce.sum()), po=float(pe.sum()), e=a.e.isoformat(), lot=self.lot, sk=None, bs=None)
    @cp
    def lot(self): E = self.live(); import algo as AL; return ((E.anl.file() or {}).get(self.s) or {}).get("lot") or E.algo.lots.get(self.s) or (E.algo.raw and E.algo.raw[2] and AL.LOT.get(self.s)) or AL.LOT.get(self.s, 1)
    @cp
    def hv(self): return float(self.lr[-20:].std() * 252 ** .5)
    # ---------- the world ----------
    def env(self, k):
        v = self.live().env; r = v.r and v.r["R"].get(k)
        if not r: raise No("वातावरण विभाग ने यह अभी नहीं पढ़ा")
        return r if r["sc"] is not None else {**r, "sc": 0}
    @cp
    def world(self):
        L = (self.live().s.get("pm") or {}).get("world") or []
        if not L: raise No("दुनिया के भाव अभी नहीं आए")
        return {q["y"]: q for q in L}
    def wd(self, y, name, inv=0, a=.3, k=2):
        q = self.world.get(y)
        if not q: raise No(f"{name} का भाव नहीं आया")
        t = f"{q['p']:,.{k}f}, {q['ch']:+.2f}%" + (" (पुराना भाव)" if q.get("old") else "")
        try: z = self.co(y); t += f"; NIFTY जैसी चाल 120 दिन में {z[0]:+.2f}" if self.s == "NIFTY" else f"; {self.s} से मेल {z[0]:+.2f}"
        except No: pass
        return 0 if q.get("old") or not inv else inv * sg(q["ch"], a), t
    @cp
    def base(self):
        nf = self.live().nf
        if nf is None: raise No("NIFTY के भाव अभी नहीं आए")
        import dates as DT
        return np.asarray(nf["d"]), np.asarray(nf["c"], float), DT.num
    def pair(self, y=None, lag=None):
        """Daily moves of this name and of another series on the same days. American and European prices are those known before the Indian day began."""
        if y is None: t, c, num = self.base; lag = 0
        else:
            w = self.live().anl.series(y)
            if not w: raise No("इस बाज़ार का इतिहास अभी नहीं आया")
            t, c = w; num = lambda d: d.toordinal(); lag = 1 if lag is None and y[0] == "^" and y not in ASIA else lag or 0
        k = np.array([num(d) for d in self.D]); i = np.searchsorted(t, k, "right") - 1 - lag; ok = i >= 0; a, b = self.c[ok], np.asarray(c, float)[i[ok]]; return np.diff(np.log(a))[-250:], np.diff(np.log(b))[-250:]
    def co(self, y=None): a, b = self.pair(y); return corr(a[-120:], b[-120:]), corr(a[-20:], b[-20:]), a, b
    @cp
    def secs(self): return self.env("se")["x"]["rows"]
    @cp
    def sec(self):
        import room as RM
        return RM.SEC.get(self.s)
    def sector(self, name):
        q = next((r for r in self.secs if any(n in r["n"] for n in name)), None)
        if not q: raise No("इस समूह की गिनती नहीं मिली")
        return sg(q["s20"], 1), f"{q['n']}: 20 दिन में {q['r20']:+.1f}%, NIFTY से {q['s20']:+.1f}%; {q['ph']}"
    @cp
    def plan(self):
        """Entry, stop, first target of the chart room for the side this department leans to."""
        r = self.x["sv"]["rr"]["1" if self.d > 0 else "-1"]; R = abs(r["e"] - r["st"]); return dict(e=r["e"], st=r["st"], R=R, t1=r["to"] if r["to"] is not None else r["e"] + 2 * self.d * R, wall=r["to"], rr=r["r"], d=self.d)
    @cp
    def acc(self): return self.live().account()
    @cp
    def qty(self): return int(self.live().anl.one() // max(self.plan["R"], 1e-9))
    @cp
    def odds(self): p = self.plan; e = p["e"]; a, b, z = G.paths(self.c, p["t1"] / e - 1, p["st"] / e - 1) if self.d > 0 else (lambda q: (q[1], q[0], q[2]))(G.paths(self.c, p["st"] / e - 1, p["t1"] / e - 1)); return a, b, z, abs(p["t1"] - e) / max(p["R"], 1e-9)
