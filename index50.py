"""NIFTY 50 and SENSEX options inside the day (27 Dec 2026, the owner's order: an engine of its own and a team of agents of its own for this alone, with special tools for both).
What was learned from (research/index50_2026-12-27): 1,232 sessions of NIFTY and 844 of SENSEX, Nov 2021 to Nov 2026, at real one-minute premiums of every strike near the money. 27 setups, 13 ways out, 5 kinds of option trade. No setup earned by itself. They earned, PUTs in all four samples, when three things held together: the index is a whole range of yesterday away from the middle of yesterday, the CALL and PUT at the money cost together less than 1% of the index, and the stop has room for two usual five-minute candles. A CALL needs a quiet opening besides. The rule was chosen after looking at all the years, so expect less.
Bought: one CALL or PUT two strikes in the money. Out: a stop six usual candles behind the best price, drawn along every minute; a loss of three quarters of the plan (the owner, 2 Jan 2027: a loss is cut early; until then it was a quarter above the plan); or 15:15. Paper only, in an account of its own of 10 lakh. It can send no order."""
import datetime as dt, gzip, json, math, os, threading, time, traceback
import numpy as np
import data as D, opt
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index50.json"))); RULE = EV["rule"]
IDX = dict(NIFTY=dict(n="NIFTY 50", y="^NSEI", step=50, lot=65), SENSEX=dict(n="SENSEX", y="^BSESN", step=100, lot=20)); W, B = 375, 75; LAST = 64; OUT = 360          # no new trade after 14:40, all out at 15:15
START, DAY, CAP = 1e6, .015, 5000.; FEE, TAX, SLIP, TICK = 47.2, .0035, .0025, .05
SETUP = dict(comp="Compression टूटा", orb3="पहले 15 मिनट का दायरा टूटा", orb6="पहले 30 मिनट का दायरा टूटा", orb12="पहले 1 घंटे का दायरा टूटा", pd="कल का High/Low टूटा", pull="EMA तक लौटकर फिर चला", mom="तेज़ momentum", noise="दिन की आम चाल से बाहर निकला", bos="High-Low का ढाँचा टूटा", gapgo="Gap की दिशा में चला")
TOOLS = dict(rng=("कल का दायरा एजेंट", "भाव कल के दायरे से काफ़ी बाहर है या अंदर फँसा है"), comp=("Compression एजेंट", "भाव कितनी देर से कितने छोटे दायरे में बंद है"), orb=("Opening Range एजेंट", "सुबह के 15, 30 और 60 मिनट का दायरा"), noise=("दिन की चाल एजेंट", "चाल असली है या रोज़ जैसी हलचल"), pull=("EMA Pullback एजेंट", "EMA 9 और 21, और उन तक वापसी"), bos=("ढाँचा एजेंट", "HH-HL या LH-LL, कहाँ टूटेगा"), mom=("Momentum एजेंट", "पिछले आधे घंटे की रफ़्तार"), gap=("Gap एजेंट", "बाज़ार कितना ऊपर या नीचे खुला"),
    prem=("Premium एजेंट", "CALL और PUT महँगे हैं या सस्ते, बाज़ार कितनी चाल मान रहा है"), strike=("Strike और Greeks एजेंट", "कौन सी strike, Delta, Theta, break-even"), oi=("OI की दीवार एजेंट", "सबसे बड़ा CALL OI, PUT OI और PCR"), liq=("Bid-Ask एजेंट", "लेने और बेचने के भाव का फ़र्क"), exp=("Expiry एजेंट", "expiry कितनी दूर"), twin=("NIFTY-SENSEX साथ एजेंट", "दोनों एक ही तरफ़ हैं या नहीं"), risk=("जोखिम एजेंट", "कितने lot, सबसे ज़्यादा नुकसान"), trail=("Trailing Stop एजेंट", "stop हर मिनट भाव के साथ"))
MUST = ("rng", "prem", "gap", "liq", "risk")          # a no of these stops a trade; the others only speak
# ---------- candles ----------
def bars(S):
    """Five-minute candles from the closes of the minutes; those not finished stay empty."""
    X = np.asarray(S, float).reshape(-1, B, 5); o, h, l, c = X[:, :, 0].copy(), X.max(2), X.min(2), X[:, :, 4]; o[:, 1:] = c[:, :-1]; return o, np.maximum(h, o), np.minimum(l, o), c
def ema(x, n):
    f = x.ravel(); y = np.full(len(f), np.nan); a = 2 / (n + 1); p = None
    for i, v in enumerate(f.tolist()):
        if v == v: p = v if p is None else p + a * (v - p); y[i] = p
    return y.reshape(x.shape)
class Book:
    """The candles of some thirty sessions and today, with everything the setups read. The last row is today."""
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c; n = len(c); pc = np.concatenate([c[:, :1], c[:, :-1]], 1); f = (np.maximum(h, pc) - np.minimum(l, pc)).ravel(); q = np.r_[0, np.cumsum(np.nan_to_num(f))]; i = np.arange(len(f)); a = np.maximum(i - 74, 0); self.A = np.where(np.isfinite(f), (q[i + 1] - q[a]) / (i + 1 - a), np.nan).reshape(n, B)
        self.e9, self.e21 = ema(c, 9), ema(c, 21); d = self.d = n - 1; self.b = int(np.isfinite(c[d]).sum()) - 1; r = h[:d].max(1) - l[:d].min(1); self.adr = float(r[-14:].mean()); self.PH, self.PL, self.PC = float(h[d - 1].max()), float(l[d - 1].min()), float(c[d - 1, -1]); self.PC2 = float(c[d - 2, -1]); self.na = np.abs(c[max(d - 14, 0):d] / o[max(d - 14, 0):d, :1] - 1).mean(0)
        t = (h[d] + l[d] + c[d]) / 3; self.vw = np.cumsum(t) / np.arange(1, B + 1)
    def tight(self, m, b):
        """Height of the last m candles before b in usual candles, a small number is a spring wound up; with the box itself."""
        d = self.d; H, L = float(self.h[d, b - m:b].max()), float(self.l[d, b - m:b].min()); return (H - L) / (self.A[d, b - 1] * m ** .5), H, L
    def out(self, x):
        """How far from the middle of yesterday, in whole ranges of yesterday."""
        return (x - (self.PH + self.PL) / 2) / max(self.PH - self.PL, 1e-9)
def fire(k, TH):
    """Every setup of today in order: [(candle, side, setup, stop, distance of the stop, usual candle)]. Each is known at the close of its candle; nothing later is read."""
    d = k.d; o, h, l, c, A, e9, e21 = (x[d] for x in (k.o, k.h, k.l, k.c, k.A, k.e9, k.e21)); R = []; n = min(k.b, LAST)
    def add(b, s, w, stop): R.append((b, s, w, stop, float(np.clip((c[b] - stop) * s, A[b], 3.5 * A[b])), float(A[b])))
    for m in (6, 12, 24, 36, 48):
        q = 0
        for b in range(m, n + 1):
            r, H, L = k.tight(m, b)
            if r <= TH[f"c{m}t"] and q < 3 and (c[b] > H or c[b] < L): s = 1 if c[b] > H else -1; add(b, s, "comp", L if s > 0 else H); q += 1
    for m in (3, 6, 12):
        if n < m: continue
        H, L, q = h[:m].max(), l[:m].min(), 0
        for b in range(m, n + 1):
            s = 1 if c[b] > H and c[b - 1] <= H else -1 if c[b] < L and c[b - 1] >= L else 0
            if s: add(b, s, f"orb{m}", L if s > 0 else H); q += 1
            if q > 1: break
    X = {}
    for w, m in (("mom6a", 6), ("mom6b", 6), ("mom12", 12), ("mom3", 3)): x = np.full(B, np.nan); x[m:] = (c[m:] - c[:-m]) / (A[m:] * m ** .5); X[w] = x
    hi, lo = [], []
    for b in range(3, n + 1):
        x, a = c[b], A[b]
        for s, E in ((1, k.PH), (-1, k.PL)):
            if (x - E) * s > 0 and (c[b - 1] - E) * s <= 0: add(b, s, "pd", x - 1.5 * a * s)
        if b > 5 and e9[b] > e21[b] and l[b - 3:b].min() <= e21[b - 1] and x > h[b - 1] and e21[b] > e21[b - 6]: add(b, 1, "pull", l[b - 3:b + 1].min() - .25 * a)
        if b > 5 and e9[b] <= e21[b] and h[b - 3:b].max() >= e21[b - 1] and x < l[b - 1] and e21[b] < e21[b - 6]: add(b, -1, "pull", h[b - 3:b + 1].max() + .25 * a)
        for w, z in X.items():
            if abs(z[b]) > TH[w] and not abs(z[b - 1]) > TH[w]: s = int(np.sign(z[b])); add(b, s, "mom", x - 1.5 * a * s)
        if b % 6 == 5:
            if x > max(o[0], k.PC) * (1 + k.na[b]): add(b, 1, "noise", max(k.vw[b], x - 3 * a))
            elif x < min(o[0], k.PC) * (1 - k.na[b]): add(b, -1, "noise", min(k.vw[b], x + 3 * a))
        j = b - 2
        if j >= 2:
            if h[j] == h[j - 2:j + 3].max(): hi.append(h[j])
            if l[j] == l[j - 2:j + 3].min(): lo.append(l[j])
        if len(hi) > 1 and len(lo) > 1:
            U, V = hi[-1] > hi[-2] and lo[-1] > lo[-2], hi[-1] < hi[-2] and lo[-1] < lo[-2]
            if x > hi[-1] and c[b - 1] <= hi[-1] and (U or lo[-1] > lo[-2]): add(b, 1, "bos", lo[-1])
            if x < lo[-1] and c[b - 1] >= lo[-1] and (V or hi[-1] < hi[-2]): add(b, -1, "bos", hi[-1])
    g = o[0] / k.PC - 1
    if n >= 3 and abs(g) > .003 and (c[2] - o[0]) * np.sign(g) > 0: s = int(np.sign(g)); add(3, s, "gapgo", l[:3].min() if s > 0 else h[:3].max())
    k.piv = (hi, lo); return sorted(R, key=lambda r: r[0])
def quiet(k, s):
    """What a CALL needs besides: neither the opening nor the day before has already run its way. (gap, yesterday), both in usual days."""
    return s * (float(k.o[k.d, 0]) - k.PC) / k.adr, s * (k.PC - k.PC2) / k.adr
def passes(k, x, s, dist, A, strad):
    """The learned rule alone, the premium of both sides in percent: None is yes, otherwise what is missing."""
    if k.out(x) * s <= RULE["ip"]: return "भाव अभी कल के दायरे से काफ़ी बाहर नहीं है"
    if s > 0 and (quiet(k, s)[0] >= RULE["gap"] or quiet(k, s)[1] >= RULE["pd"]): return "CALL के लिए बाज़ार पहले ही ऊपर भाग चुका है"
    if strad is None: return "premium का भाव नहीं मिला"
    if strad >= RULE["sd"]: return f"premium महँगा है: CALL और PUT मिलाकर {strad:.2f}%, सीमा {RULE['sd']:.0f}%"
    return "stop बहुत पास है, आम हलचल में कट जाएगा" if dist / A <= RULE["ds"] else None          # ds 0 since 2 Jan 2027: the trades it stopped were in gain (research/audit_2027-01-02)
def size(e, dist, lot, plan=RULE["plan"]):
    """(lots, planned loss of one unit) for a premium e and a stop that far away on the index; two strikes in the money move about 65 paise a rupee."""
    f = max(TICK, SLIP * e); per = min(.65 * dist, e) + 2 * f + TAX * e; return math.floor(plan / (per * lot + FEE / 3)), per
class Index50:
    BOOK, TITLE = "IDX50", "NIFTY-SENSEX इंजन"
    def __init__(self, E): self.E, self.s = E, E.s; self.lock = threading.RLock(); self.h = {}; self.k = {}; self.S = {}; self.ch = {}; self.look = {}; self.A = {}; self.at = {}; self.ex = {}; self.src = {}
    def off(self): return bool(self.s.get("idx50_off"))
    def P(self, st="OPEN"): return self.s.pos(self.BOOK, st)
    def eq(self): return START + sum(p["pnl"] for p in self.P("CLOSED")) + sum(self.gain(p) for p in self.P())
    def gain(self, p): return (p["px"] - p["e"]) * p["q"] - FEE - TAX * (p["e"] + p["px"]) / 2 * p["q"]
    def tell(self, a, b):
        """Every buy and every sale goes to his phone at once; a failed notice never touches the trade."""
        try: self.E.note(a, b)
        except Exception: pass
    def close(self, pid=None):
        """His word: one trade, or all of them, is closed at the next price."""
        with self.lock:
            L = [p for p in self.P() if pid is None or p["id"] == int(pid)]
            for p in L: p["flag"] = True; self.s.put(p)
        if L: self.s.log("owner", f"{self.TITLE}: " + ", ".join(p["label"] for p in L) + " बंद करने का आदेश")
        return (", ".join(p["label"] for p in L) + " बंद कर रहा हूँ।" + ("" if D.nse_open() else " बाज़ार बंद है, खुलते ही बिकेगा।")) if L else "इस इंजन का कोई सौदा खुला नहीं है।"
    def hear(self, t):
        """What he says about this engine: how it is, stop, start, sell."""
        g = lambda *w: any(x in t for x in w); no = g("मत", "नहीं", "नही")
        if g("क्या", "क्यों", "कब", "?"): pass          # a question changes nothing
        elif g("बेच", "निकल") or g("सौदा बंद", "सौदे बंद", "सौदों को बंद") and not g("नए", "नये"): return dict(say="ठीक है, कुछ नहीं बेचा।" if no else self.close(), go="n50", log=1)
        elif g("चालू", "शुरू") and not no: self.s.set("idx50_off", False); return dict(say="NIFTY और SENSEX वाले इंजन के नए सौदे चालू हैं। सिर्फ़ Paper में।", go="n50", log=1)
        elif g("रोक", "बंद", "रुक") and not no: self.s.set("idx50_off", True); return dict(say="NIFTY और SENSEX वाले इंजन के नए सौदे रोक दिए। खुले सौदे का stop चलता रहेगा।", go="n50", log=1)
        O = self.P(); T = [p for p in self.P("CLOSED") if p["day"] == D.now().date().isoformat()]; L = [f"{IDX[s]['n']} में {v['put']:,} के नीचे PUT, {v['call']:,} के ऊपर CALL" for s in IDX for v in [self.levels(s)] if v]
        return dict(say=("नए सौदे रुके हैं। " if self.off() else "") + (" ".join(f"{p['label']} खुला है, {'फ़ायदा' if self.gain(p) > 0 else 'नुकसान'} {abs(self.gain(p)):,.0f} रुपये।" for p in O) or "अभी कोई सौदा खुला नहीं।") + (f" आज {len(T)} सौदे बंद हुए, कुल {'फ़ायदा' if sum(p['pnl'] for p in T) > 0 else 'नुकसान'} {abs(sum(p['pnl'] for p in T)):,.0f} रुपये।" if T else "") + (" " + "। ".join(L) + "।" if L else ""), go="n50")
    # ---------- prices ----------
    @staticmethod
    def rows(T, V, now, step):
        """{day: values by place in the session} of closed candles."""
        R = {}
        for t, v in zip(T, V):
            z = dt.datetime.fromtimestamp(t, D.IST); i = z.hour * 60 + z.minute - 555
            if 0 <= i < W and v and t + 60 * step <= now: R.setdefault(z.date(), {})[i // step] = v
        return R
    def history(self, s, day):
        """At least twenty whole sessions before `day` as five-minute candles, read once a day."""
        if self.h.get(s, (None,))[0] == day: return self.h[s][1]
        y = IDX[s]["y"]; n = D.now().timestamp(); X = None
        try:
            if self.E.dn.on():
                C = self.E.dn.candles(y, day - dt.timedelta(50), day - dt.timedelta(1), 1); R = self.rows(C[0], C[4], n, 1) if C else {}; L = []
                for d in sorted(R):
                    if len(R[d]) >= 350: v = np.full(W, np.nan); v[list(R[d])] = list(R[d].values()); L.append(fill(v))
                if len(L) >= 20: X = bars(np.array(L)); self.src[s] = "Dhan"
        except Exception: X = None
        if X is None:
            j = D.chart(y, "60d", "5m"); q = j["indicators"]["quote"][0]; R = self.rows(j["timestamp"], list(zip(q["open"], q["high"], q["low"], q["close"])), n, 5); L = []
            for d in sorted(R):
                if d < day and len(R[d]) >= 70: v = np.full((B, 4), np.nan); v[[i for i, x in R[d].items() if None not in x]] = [x for x in R[d].values() if None not in x]; L.append(np.stack([fill(v[:, i]) for i in range(4)]))
            if len(L) < 20: raise ValueError(f"{s} के पुराने भाव काफ़ी नहीं")
            X = tuple(np.stack([x[i] for x in L]) for i in range(4)); self.src[s] = "Yahoo"
        self.h[s] = (day, X); return X
    def minutes(self, s, n):
        """The closes of today's finished minutes, or None. Old prices are refused by the caller through self.at."""
        y = IDX[s]["y"]; d = n.date(); R = None
        try:
            if self.E.dn.on(): C = self.E.dn.candles(y, d, d, 1); R = self.rows(C[0], C[4], n.timestamp(), 1).get(d) if C else None
        except Exception: R = None
        if not R: j = D.chart(y, "1d", "1m"); R = self.rows(j["timestamp"], j["indicators"]["quote"][0]["close"], n.timestamp(), 1).get(d)
        if not R: return None
        v = np.full(max(R) + 1, np.nan); v[list(R)] = list(R.values()); self.at[s] = max(R); return fill(v)
    def book(self, s, n, S=None):
        """Yesterday's sessions and today's finished candles. Before the opening the last session stands in for today."""
        X = self.history(s, n.date()); t = np.full(W, np.nan)
        if S is not None and len(S) >= 5: m = len(S) // 5 * 5; t[:m] = S[:m]; Y = bars(t[None]); return Book(*(np.concatenate([a, b]) for a, b in zip(X, Y)))
        return Book(*X)
    def expiry(self, s, d):
        if self.ex.get(s, (None,))[0] != d:
            if s == "NIFTY": self.E.O.expiries(True); L = self.E.O.known
            else: L = self.E.dh.expiries(s)
            self.ex[s] = (d, sorted(L))
        return next((x for x in self.ex[s][1] if x >= d), None)
    def chain(self, s, n, age=10):
        """(index, contracts, expiry, time) of the nearest expiry, live; SENSEX only from the owner's own broker, since BSE gives no free one."""
        k = self.ch.get(s)
        if k and time.time() - k[3] < age: return k
        e = self.expiry(s, n.date())
        if e is None: return None
        if s == "NIFTY": c = self.E.O.chain(e, age); k = (c["S"], c["C"], e, c["at"])
        else: S, C = self.E.dh.fullchain(s, e); k = (S, C, e, time.time())
        self.ch[s] = k; return k
    # ---------- the agents ----------
    def lot(self, s, e): return self.E.dh.lot(s, e) or IDX[s]["lot"]
    def read(self, s, n, k, ch):
        """What each agent of the team sees now: {agent: (vote, words)}, vote 1 up, -1 down, 0 nothing, None no; and what the chief may use."""
        d, b = k.d, k.b; x, a = float(k.c[d, b]), float(k.A[d, b]); u = k.out(x); R = {}; f = lambda v: f"{v:,.0f}"; mid, rg = (k.PH + k.PL) / 2, k.PH - k.PL; zone = [mid - RULE["ip"] * rg, mid + RULE["ip"] * rg]; side = 1 if x > zone[1] else -1 if x < zone[0] else 0
        R["rng"] = (side or None, f"भाव {f(x)}। PUT का इलाका {f(zone[0])} के नीचे, CALL का {f(zone[1])} के ऊपर" + ("" if side else "; अभी बीच में, इसलिए सौदा नहीं"))
        T = [(m, *k.tight(m, b + 1)) for m in (48, 36, 24, 12, 6) if b + 1 >= m]; TH = EV["th"][s]; t = next((q for q in T if q[1] <= TH[f"c{q[0]}t"]), None); R["comp"] = (0, f"{t[0] * 5} मिनट से {f(t[3])} और {f(t[2])} के बीच दबा हुआ; जिस तरफ़ टूटे उधर" if t else "अभी compression नहीं")
        w = [f"{m * 5} मिनट: {f(k.l[d, :m].min())} से {f(k.h[d, :m].max())}" for m in (3, 6, 12) if b + 1 >= m]; q = [1 if x > k.h[d, :m].max() else -1 if x < k.l[d, :m].min() else 0 for m in (3, 6, 12) if b + 1 >= m]; R["orb"] = (int(np.sign(sum(q))) if q and abs(sum(q)) == len(q) else 0, "; ".join(w) or "पहले 15 मिनट बाक़ी")
        up, dn = max(k.o[d, 0], k.PC) * (1 + k.na[b]), min(k.o[d, 0], k.PC) * (1 - k.na[b]); R["noise"] = (1 if x > up else -1 if x < dn else 0, f"इस समय तक आम हलचल {f(dn)} से {f(up)}")
        z = k.e9[d, b] - k.e21[d, b]; R["pull"] = (1 if z > 0 else -1, f"EMA 9 {'ऊपर' if z > 0 else 'नीचे'}, EMA 21 {f(k.e21[d, b])} पर")
        fire(k, TH); H, L = k.piv; v = 0 if len(H) < 2 or len(L) < 2 else 1 if H[-1] > H[-2] and L[-1] > L[-2] else -1 if H[-1] < H[-2] and L[-1] < L[-2] else 0; R["bos"] = (v, {1: "HH-HL, ऊपर का ढाँचा", -1: "LH-LL, नीचे का ढाँचा", 0: "साफ़ ढाँचा नहीं"}[v] + (f"; {f(L[-1])} के नीचे या {f(H[-1])} के ऊपर टूटेगा" if H and L else ""))
        z = (x - k.c[d, b - 6]) / (a * 6 ** .5) if b >= 6 else 0; R["mom"] = (int(np.sign(z)) if abs(z) > 1 else 0, f"आधे घंटे में {x - k.c[d, max(b - 6, 0)]:+,.0f} पॉइंट, आम से {abs(z):.1f} गुना")
        g, y = quiet(k, 1); late = side > 0 and (g >= RULE["gap"] or y >= RULE["pd"]); R["gap"] = (None if late else 0, f"{k.o[d, 0] - k.PC:+,.0f} पॉइंट पर खुला" + ("; CALL के लिए देर हो चुकी" if late else "")); X = dict(x=x, a=a, zone=[round(q) for q in zone], side=side, strad=None)
        if ch:
            S0, C, e, at = ch; st = IDX[s]["step"]; K = round(S0 / st) * st; M = lambda K, cp: (lambda z: (z["bid"] + z["ask"]) / 2 if z and z["bid"] and z["ask"] else z["p"] if z else 0)(C.get((float(K), cp))); ce, pe = M(K, 1), M(K, -1); days = (e - n.date()).days
            if ce and pe:
                X["strad"] = sd = 100 * (ce + pe) / S0; R["prem"] = (0 if sd < RULE["sd"] else None, f"ATM CALL और PUT मिलाकर ₹{ce + pe:,.0f}, index का {sd:.2f}%: {'सस्ता' if sd < RULE['sd'] else 'महँगा'}। बाज़ार expiry तक {ce + pe:,.0f} पॉइंट की चाल मान रहा है")
            j = side or -1; KK = K - j * 2 * st; z = C.get((float(KK), j)); X.update(K=KK, z=z)
            if z and z["bid"] and z["ask"]:
                m = (z["bid"] + z["ask"]) / 2; T_ = opt.years(e, n); v = opt.iv(m, S0, KK, T_, j); G = opt.greeks(S0, KK, T_, v, j) if v else None; X["gk"] = G and {q: round(float(G[q]), 4 if q == "gamma" else 2) for q in ("delta", "gamma", "theta", "vega")} | dict(iv=round(100 * v, 1)); R["strike"] = (0, f"{KK:,.0f} {'CALL' if j > 0 else 'PUT'} ₹{m:,.1f}, break-even {KK + j * m:,.0f}" + (f", Delta {G['delta']:.2f}, Theta {G['theta']:.1f} रोज़, IV {100 * v:.1f}%" if G else ""))
                w = z["ask"] - z["bid"]; ok = w <= max(.02 * z["ask"], .5); R["liq"] = (0 if ok else None, f"फ़र्क ₹{w:.2f}, {'ठीक' if ok else 'बहुत बड़ा'}"); N, per = size(z["ask"], max(2.5 * a, 1), self.lot(s, e)); R["risk"] = (0 if N else None, f"अभी के भाव पर {N} lot, योजना ₹{RULE['plan']:,.0f} तक के नुकसान की, सीमा ₹{CAP:,.0f}" if N else "एक lot में भी नुकसान योजना से ऊपर")
            near = {q: v for q, v in C.items() if abs(q[0] - S0) <= 12 * st}; c_, p_ = ({q[0]: v["oi"] for q, v in near.items() if q[1] == j} for j in (1, -1))
            if sum(c_.values()) and sum(p_.values()): A_, B_ = max(c_, key=c_.get), max(p_, key=p_.get); R["oi"] = (0, f"CALL की दीवार {A_:,.0f}, PUT की दीवार {B_:,.0f}, PCR {sum(p_.values()) / sum(c_.values()):.2f}")
            R["exp"] = (0, "आज expiry है: premium तेज़ी से घटेगा" if not days else f"expiry {e:%d-%m-%Y}, {days} दिन बाक़ी")
        R["trail"] = (0, f"stop सबसे अच्छे भाव से {RULE['trail'] * a:,.0f} पॉइंट पीछे चलेगा"); X["R"] = R; return X
    def twin(self):
        a, b = (self.A.get(s) for s in IDX)
        if a and b: v = a["side"] if a["side"] == b["side"] else 0; w = "दोनों एक ही तरफ़" if v else "दोनों अभी एक साथ नहीं"; [x["R"].__setitem__("twin", (v, w)) for x in (a, b)]
    # ---------- trades ----------
    def sell(self, p, x, why): p.update(px=x, status="CLOSED", xw=why, closed=time.time()); p["pnl"] = self.gain(p); p["R"] = round(p["pnl"] / p["r0"], 2); self.s.put(p); self.s.log("trade", f"{self.TITLE}: {p['label']} बेचा, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}। {why}"); self.tell(f"{p['label']} बेचा: {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f}", f"{why}। ₹{p['e']:,.2f} पर लिया, ₹{x:,.2f} पर बेचा। Paper सौदा।")
    def manage(self, p, S, n):
        s, d = p["sym"], p["side"]; over = p["day"] != n.date().isoformat() or n.hour * 60 + n.minute - 555 >= OUT; hit = False
        if S is not None and not over:
            for y in S[p["m"]:]:          # every finished minute since the last look, in order
                p["top"] = max(p["top"], float(y)) if d > 0 else min(p["top"], float(y))
                if (y - p["stop"]) * d <= 0: hit = True; break
                v = p["top"] - d * RULE["trail"] * p["a"]; p["stop"] = max(p["stop"], v) if d > 0 else min(p["stop"], v)
            p["m"] = len(S)
            if abs(p["path"][-1][1] - p["stop"]) > .05 and len(S) - p["path"][-1][0] >= 5: p["path"].append([len(S), round(p["stop"], 1)])
            p["day5"] = [[round(float(v), 1) for v in r] for r in zip(*(a[0][:len(S) // 5] for a in bars(np.r_[S, np.full(W - len(S), np.nan)][None])))]
        e = dt.date.fromisoformat(p["exp"])
        try: c = self.chain(s, n, 8) if e >= n.date() else None; z = c and c[2] == e and c[1].get((p["K"], d))
        except Exception: z = None
        b = z and z["bid"]
        if b: p["px"] = b; p["low"] = min(p.get("low", 0), self.gain(p))
        if hit: p["hit"] = True          # kept, so that a missing price now does not forget the stop
        if not b:
            self.s.put(p); self.look[s] = f"{p['label']}: भाव नहीं आ रहा" + (", stop लग चुका है, भाव आते ही बेचूँगा" if p.get("hit") else "")
            u = float(S[-1]) if S is not None and p["day"] == n.date().isoformat() else p.get("last", p["S"])
            if over and (p["day"] != n.date().isoformat() or n.hour * 60 + n.minute - 555 >= OUT + 5): self.sell(p, max(0., (u - p["K"]) * d), "दिन ख़त्म, option का भाव नहीं आया; index से निकली कम से कम क़ीमत पर हिसाब")          # never carried overnight, and never at a hoped-for price
            return
        if S is not None: p["last"] = float(S[-1])
        w = self.E.emergency() or ("आपने बंद किया" if p.get("flag") else "stop लगा" if p.get("hit") else "नुकसान की हद पूरी" if self.gain(p) <= -RULE["cut"] * p["r0"] else "3:15, दिन ख़त्म" if over else None)
        self.sell(p, b, w) if w else self.s.put(p)
    def tick(self, n):
        if not D.nse_open(n): return
        with self.lock:
            for s in IDX:
                try: self.one(s, n); self.E.err.pop(IDX[s]["n"] + " option", None)
                except Exception as e: self.E.err[IDX[s]["n"] + " option"] = f"{type(e).__name__}: {e}"[:120]; self.look[s] = "भाव नहीं मिल रहे, इसलिए नया सौदा नहीं"; [self.manage(p, None, n) for p in self.P() if p["sym"] == s]
            self.twin()
    def one(self, s, n):
        S = self.S[s] = self.minutes(s, n); O = [p for p in self.P() if p["sym"] == s]
        for p in O: self.manage(p, S, n)
        if S is None or len(S) < 5: self.look[s] = "पहली 5 मिनट की कैंडल का इंतज़ार"; return
        k = self.k[s] = self.book(s, n, S)
        try: ch = self.chain(s, n, 25)
        except Exception as e: ch = None; self.ch.pop(s, None)
        fresh = ch and time.time() - ch[3] < 240; self.A[s] = A = self.read(s, n, k, ch if fresh else None); today = n.date().isoformat(); m = n.hour * 60 + n.minute - 555
        if any(p["sym"] == s for p in self.P()): self.look[s] = "सौदा खुला है, हर मिनट stop देख रहा हूँ"; return
        if not fresh: self.look[s] = "live option chain नहीं मिली" + ("। SENSEX के लिए Dhan जुड़ा होना ज़रूरी है" if s == "SENSEX" else ""); return
        if self.off(): self.look[s] = "नए सौदे आपने बंद किए हैं"; return
        if self.E.halted(): self.look[s] = "नए सौदे अभी रुके हैं"; return
        if m - self.at[s] > 4: self.look[s] = f"{IDX[s]['n']} का भाव {m - self.at[s]} मिनट पुराना है, इसलिए सौदा नहीं"; return
        T = [p for p in self.P() + self.P("CLOSED") if p["day"] == today]
        if sum(p.get("pnl", self.gain(p)) for p in T) - CAP * (1 + len(self.P())) < -DAY * START: self.look[s] = "आज के नुकसान की हद पास है, अब कल"; return
        if sum(p["sym"] == s for p in T) >= RULE["most"]: self.look[s] = f"आज के {RULE['most']} सौदे हो चुके"; return
        F = [r for r in fire(k, EV["th"][s]) if r[0] == k.b]; key = f"{today}:{k.b}"
        if m - (k.b + 1) * 5 > 3 or k.b > LAST or not F: self.look[s] = "2:40 के बाद नया सौदा नहीं" if k.b >= LAST else "setup का इंतज़ार: " + (passes(k, A["x"], A["side"], 9, 1, A["strad"]) or "शर्तें पूरी, अब breakout चाहिए" if A["side"] else "भाव कल के दायरे के पास है"); return
        if self.s.get(f"idx50_{s}") == key: return          # this candle has been talked over
        self.s.set(f"idx50_{s}", key); why = None
        for b, d, w, stop, dist, a in F:
            bad = passes(k, A["x"], d, dist, a, A["strad"])
            if bad: why = why or f"{SETUP[w]} ({'CALL' if d > 0 else 'PUT'}), पर {bad}"; continue
            self.look[s] = self.buy(s, n, S, d, w, dist, a, A); return
        self.look[s] = why
    def buy(self, s, n, S, d, w, dist, a, A):
        z = A.get("z"); bad = next((A["R"][q][1] for q in MUST if q not in A["R"] or A["R"][q][0] is None), None) if z else "strike का भाव नहीं मिला"
        if bad: return f"{SETUP[w]}, पर एजेंट ने रोका: {bad}"
        t = next((t for t, y, v in __import__("council").held(self.E) if y == s and v * d < 0), None)
        if t: return f"{SETUP[w]}, पर {t} उलटी तरफ़ सौदा रखे है"
        _, C, e, _ = self.ch[s]; lot = self.lot(s, e); x = z["ask"]; N, per = size(x, dist, lot); N = min(N, math.floor(.2 * START / (x * lot)))
        if N < 1: return f"{SETUP[w]}, पर एक lot में भी नुकसान ₹{RULE['plan']:,.0f} से ऊपर जा सकता है"
        x0 = float(S[-1]); q = N * lot; talk = [[TOOLS[i][0], v[1], v[0]] for i, v in A["R"].items()]
        p = dict(sym=s, mkt="OPT", side=d, K=float(A["K"]), exp=e.isoformat(), label=f"{IDX[s]['n']} {A['K']:,.0f} {'CALL' if d > 0 else 'PUT'}", e=x, px=z["bid"], q=q, lots=N, S=x0, stop=x0 - d * dist, stop0=x0 - d * dist, top=x0, a=a, m=len(S), path=[[len(S), round(x0 - d * dist, 1)]], dist=dist, lv=[round(v, 1) for v in (self.k[s].PH, self.k[s].PL, *A["zone"])], r0=per * q + FEE, day=n.date().isoformat(), setup=w, gk=A.get("gk"), aim=x0 + 2 * d * dist, talk=talk, at=time.time()); r = self.E.room.meet(s, d, "day", self.TITLE) if getattr(self.E, "room", None) else None
        p["room"] = dict(rg=((r or {}).get("rg") or {}).get("g"), ok=bool(r and r["ok"]), f=r["f"] if r else 0, g=r["g"] if r else 0, why=r["why"] if r else "", kn=r["kn"] if r else "", at=time.time(), talk=[[t[0], t[1]] for t in talk]); self.s.addpos(p, self.BOOK, "OPEN")          # the big meeting is heard and written down; it reads the day's trend, which did not help this trade in the test, so it has no veto here
        self.s.log("trade", f"{self.TITLE}: {p['label']} ख़रीदा, ₹{x:,.2f}, {N} lot, index stop {p['stop']:,.0f}, योजना का नुकसान ₹{p['r0']:,.0f}। {SETUP[w]}"); self.tell(f"{p['label']} ख़रीदा, ₹{x:,.2f}, {N} lot", f"{SETUP[w]}। Index stop {p['stop']:,.0f}, योजना का नुकसान ₹{p['r0']:,.0f}। Paper सौदा।"); return p["label"] + " ख़रीदा"
    def run(self):
        while True:
            n = D.now()
            try: self.tick(n)
            except Exception as e: self.E.err[self.TITLE] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(12 if D.nse_open(n) else 60)
    # ---------- the screen ----------
    def levels(self, s):
        """The places where the engine wakes up, for today or the next session."""
        n = D.now(); live = self.k.get(s) if D.nse_open(n) else None
        try: X = (live.o[:-1], live.h[:-1], live.l[:-1], live.c[:-1]) if live else self.history(s, D.next_day(D.last_done(n)) if not D.tday(n.date()) or n.hour >= 16 else n.date())
        except Exception as e: return None
        H, L, C = float(X[1][-1].max()), float(X[2][-1].min()), float(X[3][-1, -1]); m, r = (H + L) / 2, H - L; return dict(ph=round(H), pl=round(L), pc=round(C), put=round(m - RULE["ip"] * r), call=round(m + RULE["ip"] * r), src=self.src.get(s))
    def view(self):
        O, C = self.P(), self.P("CLOSED"); f = lambda p: dict(id=p["id"], s=p["sym"], n=p["label"], w=SETUP[p["setup"]], e=round(p["e"], 2), px=round(p["px"], 2), lots=p["lots"], q=p["q"], S=round(p["S"]), stop=round(p["stop"]), stop0=round(p["stop0"]), top=round(p["top"]), aim=round(p["aim"]), ml=round(p["r0"]), d=p["day"], xw=p.get("xw"), gk=p.get("gk"), talk=p.get("talk"), seven=p.get("seven"), htf=p.get("htf"), pnl=round(p.get("pnl", self.gain(p)))); open_ = D.nse_open()
        T = {s: dict(n=v["n"], look=self.look.get(s) if open_ else "बाज़ार बंद है", lv=self.levels(s), x=(self.A.get(s) or {}).get("x") if open_ else None, side=(self.A.get(s) or {}).get("side") if open_ else None, tools=[dict(k=k, n=t[0], d=t[1], v=(r := ((self.A.get(s) or {}).get("R") or {}).get(k) if open_ else None) and r[0], w=r and r[1], no=bool(r and r[0] is None)) for k, t in TOOLS.items()]) for s, v in IDX.items()}
        return dict(off=self.off(), open=open_, eq=round(self.eq()), pos=[f(p) for p in O], closed=[f(p) for p in C[::-1][:30]], nc=len(C), win=round(100 * sum(p["pnl"] > 0 for p in C) / len(C)) if C else None, idx=T, ev=EV, setup=SETUP)
    def past(self):
        """The trades of the five-year test with their charts, read once."""
        if not hasattr(self, "T"): self.T = json.loads(gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index50_trades.json.gz")).read())
        return self.T
    def trades(self, i=None, live=None):
        """The list for the chart page, or one trade with its candles, stop and premium. live: a trade of the paper account by its number."""
        if live is not None:
            p = next((p for p in self.P() + self.P("CLOSED") if p["id"] == int(live)), None)
            if not p or "path" not in p: raise ValueError("इस सौदे का चार्ट नहीं है")
            f = lambda y: (y - p["S"]) * p["side"]; o = p["status"] == "OPEN"; z = p["m"]; C = p.get("day5") or []; H = [c[1] if p["side"] > 0 else c[2] for c in C[p["path"][0][0] // 5:]]
            return dict(d=p["day"], s=p["sym"], sd=p["side"], w=SETUP[p["setup"]], K=p["K"], n=p["lots"], q=p["q"], a=p["path"][0][0], z=None if o else z, e=p["e"], x=p["px"], pnl=round(p.get("pnl", self.gain(p))), out=p.get("xw"), x0=p["S"], y0=p.get("last", p["S"]), bp=max((f(h) for h in H), default=0), gp=f(p.get("last", p["S"])), dist=p["dist"], stop=p["path"] + [[z, round(p["stop"], 1)]], c=C, p=[], ph=p["lv"][0], pl=p["lv"][1], lo=p["lv"][2], hi=p["lv"][3], k=None)
        T = self.past()
        if i is not None:
            if not 0 <= int(i) < len(T): raise ValueError("यह सौदा नहीं मिला")
            t = T[int(i)]; return dict(t, w=self.named(t["w"]))
        return [[j, t["d"], t["s"], t["sd"], self.named(t["w"]), t["pnl"], t["k"], t["K"]] for j, t in enumerate(T)]
    @staticmethod
    def named(w): return SETUP["comp" if w.startswith("comp") else "mom" if w.startswith("mom") else w]
    def health(self): return dict(off=self.off(), open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()), look=self.look, src=self.src)
def fill(v):
    """Missing minutes take the price before them."""
    v = np.array(v, float); i = np.where(np.isfinite(v), np.arange(len(v)), 0); np.maximum.accumulate(i, out=i); v = v[i]; g = np.where(np.isfinite(v))[0]; v[:g[0]] = v[g[0]]; return v
