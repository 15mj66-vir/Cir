"""Whole-market probability scanner: about 210 F&O stocks, NIFTY / BANK NIFTY and five commodities.

Evening: reads every chart (structure, phase, speed, compression, exhaustion, strength against the market, volatility forecast),
finds stocks sitting just under a daily / weekly / monthly / yearly high, and gives each a measured probability.
Market hours: watches prices every minute, warns when a break is near, and hands the engine a trade when it happens.
Only rule that may trade: probability >= GATE and at least 2 x risk of free room above. Everything else is information.
Numbers come from scan_model.json (NSE 2010-2026, trained only on earlier years, measured on later ones)."""
import concurrent.futures as cf, datetime as dt, json, math, os, time
import numpy as np, requests
import market as mk, patterns, strategies as st
from features import Series

HERE = os.path.dirname(os.path.abspath(__file__))
M = json.load(open(os.path.join(HERE, "scan_model.json"))); UNI = json.load(open(os.path.join(HERE, "fno.json")))
COMM = {"CL=F": "Crude Oil", "NG=F": "Natural Gas", "GC=F": "Gold", "SI=F": "Silver", "HG=F": "Copper"}; IDX = {"^NSEI": "NIFTY 50", "^NSEBANK": "BANK NIFTY", "^BSESN": "SENSEX"}
PT = json.load(open(os.path.join(HERE, "pattern_test.json")))
PN = {"bos+": "Break of Structure (HH-HL)", "bos-": "Break of Structure (LH-LL)", "choch+": "Reversal ऊपर (CHoCH)", "choch-": "Reversal नीचे (CHoCH)", "break+": "Breakout", "break-": "Breakdown", "pull+": "Uptrend में Pullback (HH-HL)", "pull-": "Downtrend में Pullback (LH-LL)", "tri+": "Triangle ऊपर टूटा", "tri-": "Triangle नीचे टूटा", "double+": "Double Bottom", "double-": "Double Top",
      "flag+": "Bull Flag", "flag-": "Bear Flag", "sweep+": "Liquidity Sweep, ऊपर वापसी", "sweep-": "Liquidity Sweep, नीचे वापसी", "engulf+": "Bullish Engulfing", "engulf-": "Bearish Engulfing", "hammer+": "Hammer", "hammer-": "Shooting Star", "star+": "Morning Star", "star-": "Evening Star", "three+": "तीन हरी candle", "three-": "तीन लाल candle", "big+": "बहुत बड़ी हरी candle", "big-": "बहुत बड़ी लाल candle", "inside+": "Inside Bar ऊपर टूटा", "inside-": "Inside Bar नीचे टूटा", "gap+": "Gap ऊपर", "gap-": "Gap नीचे"}
RANGE = {250: "साल", 21: "महीने", 5: "हफ़्ते", 1: "दिन"}; GATE, ROOM, PER_DAY = M["gate"], M["room"], 5
_w, _med, _lo, _hi, _m, _s = (np.array(M[k]) for k in ("w", "med", "lo", "hi", "m", "s"))
_X = [.201, .237, .266] + [(b["lo"] + min(b["hi"], .504)) / 2 for b in M["bands"]]   # model score -> what really happened
HIT = {2: [.245, .274, .296, .313, .324, .344, .372, .421], 3: [.131, .156, .176, .193, .211, .226, .266, .307], 4: [.073, .092, .105, .120, .135, .150, .174, .221], 5: [.041, .056, .067, .076, .087, .101, .117, .159]}
AVG, STOP = [-.008, .001, .027, .028, .024, .061, .135, .318], [.533, .557, .564, .576, .584, .576, .557, .492]
def calib(p, t): return float(np.interp(p, _X, t))
def tier(p): return 1.0 if p >= .46 else .75 if p >= .42 else .5 if p >= GATE else 0   # share of the 0.5% risk limit
def prob(x):
    x = np.array(x, float); x = np.where(np.isfinite(x), x, _med); z = (np.clip(x, _lo, _hi) - _m) / _s; return float(1 / (1 + math.exp(-(z @ _w + M["b"]))))

def ewm(x, a):
    """Same as pandas ewm(adjust=True).mean()."""
    r, n, d = np.empty(len(x)), 0., 0.
    for i, v in enumerate(x): n = v + (1 - a) * n; d = 1 + (1 - a) * d; r[i] = n / d
    return r
def span(x, n): return ewm(x, 2 / (n + 1))

def chart(sym, upto, least=260):
    """Two years of closed daily bars."""
    y = sym if sym in COMM or sym.startswith("^") else sym + ".NS"; j = mk._chart(y, "2y", "1d"); q = j["indicators"]["quote"][0]; s = Series(sym, [], [], [], [], [], [])
    for i, t in enumerate(j["timestamp"]):
        d = dt.datetime.fromtimestamp(t, mk.IST).date(); o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0 or d > upto or (s.dates and d <= s.dates[-1]): continue
        s.dates.append(d); s.open.append(o); s.high.append(max(o, h, c)); s.low.append(min(o, l, c)); s.close.append(c); s.volume.append(float(v or 0))
    if sym not in COMM and s.dates and s.dates[-1] < upto: mk._fill(s, sym, upto)
    if len(s) < least or sym not in COMM and s.dates[-1] != upto: raise ValueError(sym)
    return s

def base(s):
    """Everything about one chart at its last bar."""
    o, h, l, c, v = (np.array(getattr(s, k), float) for k in ("open", "high", "low", "close", "volume")); p = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))); atr = ewm(tr, 1 / 14); s.ind["atr"] = atr.tolist(); A = atr[-1]; r = np.diff(np.log(c))
    e20, e50, e200 = span(c, 20), span(c, 50), span(c, 200); w = np.lib.stride_tricks.sliding_window_view(c[-140:], 20); bw = w.std(1, ddof=1) / w.mean(1); bw = bw[-120:]
    d = np.diff(c, prepend=np.nan)[1:]; u, dn = ewm(np.maximum(d, 0), 1 / 14)[-1], ewm(np.maximum(-d, 0), 1 / 14)[-1]; r5 = np.log(c[5:] / c[:-5])[-60:]
    sd = lambda k: max(float(np.std(r[-k:], ddof=1)), .002); a, b, g, k = M["har"]; vol = math.exp(a * math.log(sd(5)) + b * math.log(sd(22)) + g * math.log(sd(66)) + k)
    f = dict(comp=(np.sum(bw < bw[-1]) + (np.sum(bw == bw[-1]) + 1) / 2) / len(bw), atrR=A / tr[-50:].mean(), nr7=float(h[-1] - l[-1] <= (h - l)[-7:].min()), v5=v[-5:].mean() / max(v[-50:].mean(), 1), v1=v[-1] / max(v[-50:].mean(), 1),
             rsi=100 * u / max(u + dn, 1e-12), vratio=np.var(r5, ddof=1) / max(5 * np.var(r[-60:], ddof=1), 1e-12), er=abs(c[-1] - c[-21]) / max(abs(np.diff(c[-21:])).sum(), 1e-12), rv=np.std(r[-5:], ddof=1) / max(np.std(r[-100:], ddof=1), 1e-12),
             csize=(h[-1] - l[-1]) / A, speed=tr[-5:].mean() / tr[-50:].mean(), atrP=A / c[-1], r63=c[-1] / c[-64] - 1, r250=c[-22] / c[-251] - 1, above50=c[-1] > e50[-1])
    pats = sorted({k + ("+" if d > 0 else "-") for k, d in patterns.find(patterns.ctx(o, h, l, c, atr, e20, e50, e200), len(c) - 1)}, key=lambda k: -PT[k]["avg"])
    return dict(pats=pats, o=o, h=h, l=l, c=c, A=A, e20=e20, e50=e50, e200=e200, f=f, vol=vol, r=r)

def zone_stop(b, L, d=1):
    """Newest swing 1 to 3 ATR beyond the entry level; 1.5 ATR when there is none."""
    x, A, n = b["l"] if d > 0 else -b["h"], b["A"], len(b["c"]); e = d * L * (1 + d * .0005)
    for j in range(n - 3, max(3, n - 61), -1):
        if x[j] <= min(x[j-1], x[j-2], x[j+1], x[min(j+2, n-1)]):
            z = x[j] - .25 * A
            if A <= e - z <= 3 * A: return d * z
    return d * (e - 1.5 * A)
def wall(b, L, d=1):
    """Nearest older swing beyond the level in the last 250 bars; None = open sky."""
    x, n = b["h"] if d > 0 else -b["l"], len(b["c"]); e = d * L + abs(L) * .0005; out = None
    for j in range(max(3, n - 251), n - 3):
        if x[j] > e and x[j] >= x[j-3:j+4].max() and (out is None or x[j] < out): out = x[j]
    return None if out is None else d * out

def structure(b):
    """What the chart is doing, in words."""
    f, c, A = b["f"], b["c"][-1], b["A"]; e20, e50, e200 = b["e20"][-1], b["e50"][-1], b["e200"][-1]
    H = [b["h"][j] for j in range(len(b["c"]) - 60, len(b["c"]) - 3) if b["h"][j] >= b["h"][j-3:j+4].max()][-2:]; Lo = [b["l"][j] for j in range(len(b["c"]) - 60, len(b["c"]) - 3) if b["l"][j] <= b["l"][j-3:j+4].min()][-2:]
    hh = len(H) == 2 and H[1] > H[0]; hl = len(Lo) == 2 and Lo[1] > Lo[0]; k = 1 if c > e50 and e20 > e50 else -1 if c < e50 and e20 < e50 else 0
    brk = "नीचे टूटा (CHoCH)" if Lo and c < Lo[-1] else "ऊपर टूटा (BOS)" if H and c > H[-1] else "ऊँचे top, ऊँचे bottom" if hh and hl else "नीचे top, नीचे bottom" if len(H) == 2 and len(Lo) == 2 and not hh and not hl else "मिला-जुला"
    ex = (c - e20) / A; tight = f["comp"] < .25 and f["atrR"] < .95
    ph = "थकान: बहुत दूर निकल चुका" if abs(ex) > 3 and (f["rsi"] > 72 or f["rsi"] < 28) else "सिकुड़न: बड़ी चाल की तैयारी" if tight else "चाल जारी" if k and f["er"] > .3 else "ठहराव (observation)" if f["er"] < .15 else "धीमी चाल" if k else "बिना दिशा"
    return dict(k=k, trend={1: "Bullish", -1: "Bearish", 0: "Sideways"}[k], shape=brk, phase=ph, tight=bool(tight), candle="बड़ी" if f["csize"] > 1.5 else "छोटी" if f["csize"] < .6 else "सामान्य", speed="तेज़" if f["speed"] > 1.25 else "धीमी" if f["speed"] < .75 else "सामान्य", exh=round(ex, 1), rsi=round(f["rsi"]), long=bool(c > e200),
                regime="उथल-पुथल बढ़ रही है" if f["rv"] > 1.3 else "शांत" if f["rv"] < .7 else "सामान्य")

def setups(sym, b, X):
    """Levels within 0.75 ATR of the close, largest range first. X: cross-section and market values."""
    out, f, c, A = [], b["f"], b["c"], b["A"]; q = c[-1]; last = None
    for d in (1, -1):
        last = None
        for k in (250, 21, 5, 1):
            L = float(b["h"][-k:].max() if d > 0 else b["l"][-k:].min()); g = d * (L - q) / A
            if g > .75 or L == last: continue
            last = L; stop = zone_stop(b, L, d); e = L * (1 + d * .0005); R = d * (e - stop); W = wall(b, L, d); room = 99. if W is None else d * (W - e) / R
            row = dict(sym=sym, d=d, k=k, range=RANGE[k], level=round(L, 2), stop=round(stop, 2), risk=round(100 * R / e, 2), wall=None if W is None else round(W, 2), room=round(min(room, 99), 1), gap=round(g, 2), atr=round(A, 2), T=[round(e + d * j * R, 2) for j in (2, 3, 5)])
            if d > 0 and X:
                cp = (q - b["l"][-1]) / max(b["h"][-1] - b["l"][-1], 1e-9); v = dict(f, gap=g, rs63=X["rs63"], rs250=X["rs250"], e50=(q / b["e50"][-1] - 1) * q / A, e200=(q / b["e200"][-1] - 1) * q / A, stack=(b["e20"][-1] - b["e50"][-1]) / A, exh=(q - b["e20"][-1]) / A, breadth=X["breadth"], m50=X["m50"], m200=X["m200"], mr=X["mr"], mv=X["mv"], cpos=cp, m5=(q - c[-6]) / A, lk=math.log(k)); v["rsi"] = f["rsi"] - 50
                p = prob([v[n] for n in M["fe"]]); row.update(p=round(p, 4), hit={j: round(100 * calib(p, HIT[j])) for j in HIT}, lose=round(100 * calib(p, STOP)), ev=round(calib(p, AVG), 2), take=bool(p >= GATE and room >= ROOM), tier=tier(p) if room >= ROOM else 0,
                    why=None if p >= GATE and room >= ROOM else "रास्ता खाली नहीं: 1:2 से पहले रुकावट" if room < ROOM and p >= GATE else "संभावना कम" if room >= ROOM else "संभावना कम और रास्ते में रुकावट")
            else:
                h = M["comm"][sym][0 if d > 0 else 1] if sym in COMM else M["down"][str(k)][:2] if d < 0 else [.30, .18]; row.update(p=h[0], hit={2: round(100 * h[0]), 3: round(100 * h[1])}, lose=None, ev=round(3 * h[0] - 1, 2) if d < 0 or sym in COMM else None, take=False, tier=0, why="सिर्फ़ सूचना")
            out.append(row)
    return out

def paths(b, days, n=4000):
    """Possible next days: the stock's own past days, shuffled and scaled to the volatility forecast. No direction is assumed."""
    rng = np.random.default_rng(7); o, h, l, c = (np.log(b[k][-242:]) for k in "ohlc"); pc = c[:-1]; z = np.c_[h[1:] - pc, l[1:] - pc, c[1:] - pc]; z = (z - z[:, 2].mean()) / max(np.std(b["r"][-241:]), 1e-6) * b["vol"] * 1.12
    g = z[rng.integers(0, len(z), (n, days))]; C = np.cumsum(g[:, :, 2], 1); B = np.c_[np.zeros(n), C[:, :-1]]; return B + g[:, :, 0], B + g[:, :, 1], C
def check(b, price, stop, target, days, cost=.0025):
    """Probability that any trade reaches its target before its stop. Checked on 3,030 past cases: said 85%, happened 88%; said 35%, happened 37%."""
    d = 1 if target > price else -1; up, dn = d * math.log(target / price), -d * math.log(stop / price)
    if up <= 0 or dn <= 0: raise ValueError("Stop और target भाव के दोनों तरफ़ होने चाहिए")
    H, L, C = paths(b, days); H, L, C = (H, L, C) if d > 0 else (-L, -H, -C); a, s = H >= up, L <= -dn; ta, ts = np.where(a.any(1), a.argmax(1), 9999), np.where(s.any(1), s.argmax(1), 9999)
    win, lose = ta < ts, (ts <= ta) & (ts < 9999); rest = ~(win | lose); R = abs(price - stop) / price; rr = abs(target - price) / abs(price - stop); mid = float(np.mean(np.expm1(C[rest, -1]))) / R if rest.any() else 0
    pw, pl, pr = float(win.mean()), float(lose.mean()), float(rest.mean()); ev = pw * rr - pl + pr * mid - cost / R
    return dict(side="खरीद" if d > 0 else "बिकवाली", win=round(100 * pw, 1), lose=round(100 * pl, 1), none=round(100 * pr, 1), rr=round(rr, 2), ev=round(ev, 2), need=round(100 / (1 + rr), 1))

# Newest candle first: weight halves with every older 5-minute candle. NIFTY 2017-2026, 171,000 candles.
_UP = ([-1.2, -.7, -.35, -.1, .1, .35, .7, 1.2], [49.6, 51.5, 52.2, 52.0, 51.3, 50.0, 50.5, 52.8, 54.2]); _SZ = ([.5, .7, .9, 1.2, 1.6, 2.2], [.59, .76, .88, 1.02, 1.19, 1.41, 1.71]); K80 = 1.943
def frame(bars, name):
    """One time frame, newest candle weighing most: push, candle and size."""
    if len(bars) < 12: return dict(tf=name, ok=False)
    A = float(np.mean([b[1] - b[2] for b in bars[-60:]])) or 1e-9; w = bars[-12:]; k = .5 ** np.arange(len(w))[::-1]; s = float(np.dot(k, [(b[3] - b[0]) / A for b in w]) / k.sum()); c = [b[3] for b in bars]; e = sum(c[-10:]) / 10; far = sum(c[-30:]) / len(c[-30:]); z = (w[-1][1] - w[-1][2]) / A
    return dict(tf=name, ok=True, k=1 if s > .15 else -1 if s < -.15 else 0, trend=1 if c[-1] > e > far else -1 if c[-1] < e < far else 0, candle="बड़ी" if z > 1.5 else "छोटी" if z < .5 else "सामान्य", score=round(s, 2))
def group(bars, n): return [[g[0][0], max(b[1] for b in g), min(b[2] for b in g), g[-1][3]] for g in (bars[max(0, i - n):i] for i in range(len(bars), 0, -n))][::-1]
def by_key(bars, keys):
    out, last = [], None
    for b, k in zip(bars, keys):
        if k != last: out.append(list(b)); last = k
        else: c = out[-1]; c[1] = max(c[1], b[1]); c[2] = min(c[2], b[2]); c[3] = b[3]
    return out
def newest(bars, px=None):
    """bars: 5-minute [open, high, low, close], oldest first; px: price now. What the latest candles say about the next 30 minutes."""
    if len(bars) < 30: return None
    A = float(np.mean([b[1] - b[2] for b in bars[-75:]])) or 1e-9; w = [list(b) for b in bars[-12:]]
    if px: w[-1][3] = px; w[-1][1] = max(w[-1][1], px); w[-1][2] = min(w[-1][2], px)
    k = .5 ** np.arange(len(w))[::-1]; s = float(np.dot(k, [(b[3] - b[0]) / A for b in w]) / k.sum()); k2 = .5 ** (np.arange(len(w))[::-1] / 2); z = float(np.dot(k2, [(b[1] - b[2]) / A for b in w]) / k2.sum())
    up = _UP[1][int(np.searchsorted(_UP[0], s, side="right"))]; f = _SZ[1][int(np.searchsorted(_SZ[0], z, side="right"))]; q = w[-1][3]; rg = K80 * f * A; o, h, l, c = w[-1]; body = (c - o) / A
    name = ("बड़ी " if abs(body) > 1.2 else "छोटी " if abs(body) < .3 else "") + ("हरी" if body > 0 else "लाल" if body < 0 else "बिना दिशा की"); side = "ऊपर" if s > .1 else "नीचे" if s < -.1 else "किसी तरफ़ नहीं"
    return dict(candle=name, body=round(body, 2), push=side, score=round(s, 2), up=up, size=f, lo=round(q - rg, 1), hi=round(q + rg, 1), px=round(q, 1),
                say=f"अभी की candle {name} है, ताज़ा ज़ोर {side}। अगले 30 मिनट में चाल " + ("सामान्य से बड़ी" if f > 1.1 else "सामान्य से छोटी" if f < .85 else "सामान्य") + f" रहने की संभावना है, {q - rg:,.0f} से {q + rg:,.0f} के बीच।")

class Scanner:
    def __init__(self, E):
        self.E, self.B, self.rows, self.live, self.names = E, {}, {}, {}, {**{k: v["name"] for k, v in UNI.items()}, **IDX, **COMM}
        self.hold = None; self.checks = []; self.cover = None; self.day = self.at = self.live_at = None; self.breadth = None; self.busy = False; self.missing = []; self.err = None; self._cb = {}

    # ---------- evening ----------
    def build(self):
        """Read every chart after the close. About a minute; runs in its own thread."""
        if self.busy: return
        self.busy = True
        try:
            day = mk.last_done(); mk.bhavcopy(day)
            def one(s):
                for a in range(3):
                    try: x = chart(s, day); return s, (x, base(x))
                    except ValueError: return s, None
                    except Exception: time.sleep(1.5 * (a + 1))
                return s, None
            with cf.ThreadPoolExecutor(6) as ex: G = dict(ex.map(one, [*IDX, *COMM, *UNI]))
            ok = {k: v for k, v in G.items() if v}; S = {k: v for k, v in ok.items() if k in UNI}
            if "^NSEI" not in ok or len(S) < .6 * len(UNI): self.err = f"{day:%d-%m} के भाव अभी पूरे नहीं आए ({len(S)}/{len(UNI)})"; return
            rank = lambda k: {s: (i + 1) / len(S) for i, s in enumerate(sorted(S, key=lambda s: S[s][1]["f"][k]))}; a, b_ = rank("r63"), rank("r250"); br = sum(v[1]["f"]["above50"] for v in S.values()) / len(S)
            n = ok["^NSEI"][1]; nc = n["c"]; mx = dict(breadth=br, m50=nc[-1] / n["e50"][-1] - 1, m200=nc[-1] / n["e200"][-1] - 1, mr=nc[-1] / nc[-21] - 1, mv=float(np.std(np.diff(nc[-21:]) / nc[-21:-1], ddof=1))); rows = {}
            for s, (x, b) in ok.items():
                b["ser"] = x; X = dict(mx, rs63=a[s], rs250=b_[s]) if s in UNI else None; q = b["c"][-1]; v = b["vol"]
                rows[s] = dict(sym=s, name=self.names[s], kind="C" if s in COMM else "I" if s in IDX else "S", pats=b["pats"], close=round(q, 2), day=x.dates[-1].isoformat(), st=structure(b), rs=round(100 * a[s]) if s in UNI else None, vol=round(100 * v, 2),
                    r80=[round(q * math.exp(-M["k80"] * v), 1), round(q * math.exp(M["k80"] * v), 1)], r90=[round(q * math.exp(-M["k90"] * v), 1), round(q * math.exp(M["k90"] * v), 1)], sets=setups(s, b, X))
            self.B, self.rows, self.breadth, self.day, self.at, self.err, self.missing, self.live = {k: v[1] for k, v in ok.items()}, rows, br, day, time.time(), None, sorted(set(UNI) - set(S)), {}
            self.learn(); self.manage(); self.merge(); T = self.takes(); self.E.s.log(f"पूरा बाज़ार scan: {len(S)} शेयर, {len(T)} पर मज़बूत setup")
            if T and self.E.s.get("scan_told") != day.isoformat():
                self.E.s.set("scan_told", day.isoformat()); self.E.alert("अगले सत्र के मज़बूत setup: " + ", ".join(f"{r['sym']} ₹{r['level']:,.1f} के ऊपर" for r in T[:4]) + "। इनके टूटने पर ही सौदा बनेगा।", "scan")
        except Exception as e: import traceback; traceback.print_exc(); self.err = f"Scan रुका: {type(e).__name__}"
        finally: self.busy = False
    def merge(self):
        """The engine trails stops from its own daily bars; add the scanner's stocks to them."""
        for t in self.E.open_trades():
            if t["strategy"] not in ("scan_break", "vcp_five"): continue
            x = self.B[t["symbol"]]["ser"] if t["symbol"] in self.B else self.series(t["symbol"])
            if x: self.E.bars[t["symbol"]] = x
    def series(self, s):
        """Daily bars of a share outside F&O that was bought from the all-NSE list."""
        C = self.__dict__.setdefault("_sr", {}); k = (s, mk.last_done())
        if k not in C:
            try: x = chart(s, k[1], 200); base(x); C[k] = x   # shares listed about a year ago trade too
            except Exception: return None
        return C[k]
    def wide(self, n):
        """Every NSE share outside F&O that passed the evening check and is breaking its level now: [(setup, price)]."""
        V = self.E.hub.every
        if V.day != mk.last_done(n).isoformat(): return []
        T = {r["s"][:-3]: r for r in V.takes() if r["s"].endswith(".NS") and r["s"][:-3] not in UNI}; T = dict(list({s: r for s, r in T.items() if r["odds"]["new"] >= .05}.items())[:80]); out = []   # only groups that still earned since 2023
        for s, z in (self.quotes(list(T)) if T else {}).items():
            r, px = T[s], z[-1][1]; V.live[r["s"]] = round(px, 2)
            if n.timestamp() - z[-1][0] > 1500 or dt.datetime.fromtimestamp(z[-1][0], mk.IST).date() != n.date() or abs(px / r["px"] - 1) > .2: continue
            if not 0 < (px - r["lv"]) / r["atr"] <= .5: continue   # not broken yet, or already too far away
            o, e = r["odds"], r["lv"] * 1.0005; import every
            out.append((dict(sym=s, d=1, level=r["lv"], stop=r["stop"], atr=r["atr"], room=r["room"], wall=None if r["room"] >= 99 else round(e + r["room"] * (e - r["stop"]), 2), p=o["p2"] / 100, hit={2: o["p2"], 3: o["p3"]}, lose=None, ev=o["new"], new=o["new"], tier=.5, range="All-time" if r["g"].startswith("ath") else "महीने", u=dict(name=r["n"], id=every.ALL[r["s"]][2], tick=.05)), px))
        return out
    def takes(self):
        """Strong setups, best probability first, one per stock."""
        out = {}
        for r in sorted((r for x in self.rows.values() for r in x["sets"] if r["take"]), key=lambda r: -r["p"]): out.setdefault(r["sym"], r)
        return list(out.values())

    # ---------- market hours ----------
    def quotes(self, syms):
        """Today's 5-minute closes for many symbols in few requests."""
        y = {s if s in COMM or s.startswith("^") else s + ".NS": s for s in syms}; out = {}
        def get(part):
            r = requests.get(mk.YB + "/v8/finance/spark", params=dict(symbols=",".join(part), range="1d", interval="5m"), headers=mk.H, timeout=12); r.raise_for_status(); return r.json()
        k = list(y)
        with cf.ThreadPoolExecutor(4) as ex:
            for f in [ex.submit(get, k[i:i+20]) for i in range(0, len(k), 20)]:
                try: j = f.result()
                except Exception: continue
                for a, v in j.items():
                    z = [(t, c) for t, c in zip(v.get("timestamp") or [], v.get("close") or []) if c]
                    if z and a in y: out[y[a]] = z
        return out
    def step(self, n=None):
        """One pass over live prices: update every row, warn, and pass real breaks to the engine, best probability first."""
        n = n or mk.now(); op = mk.is_open(n)
        if not self.rows or self.busy: return
        Q = self.quotes([s for s in self.rows if s in COMM or op]); hot, go = [], []
        self._iq = {s: Q[s] for s in IDX if s in Q}
        for s, z in Q.items():
            r, b = self.rows[s], self.B[s]
            if s not in COMM and dt.datetime.fromtimestamp(z[-1][0], mk.IST).date() != n.date() or n.timestamp() - z[-1][0] > 1500: continue
            c = [x[1] for x in z]; u = b["A"] / 75 ** .5; m = [abs(q - p) for p, q in zip(c, c[1:])][-6:]; sp = sum(m) / len(m) / u if m else 0; k = self.E.feed.quote(self.key(s)) if s in UNI else None; px = k["ltp"] if k else c[-1]
            v = dict(px=round(px, 2), at=z[-1][0], hi=max(max(c), px), lo=min(min(c), px), open=c[0], chg=round(100 * (px / r["close"] - 1), 2), speed="बहुत तेज़" if sp > 1.6 else "तेज़" if sp > .9 else "धीमी" if sp < .35 else "सामान्य", push=1 if len(c) > 3 and px - c[-4] > .5 * u else -1 if len(c) > 3 and c[-4] - px > .5 * u else 0); self.live[s] = v
            for x in r["sets"]:
                d, L, A = x["d"], x["level"], x["atr"]; far = d * (L - px) / A; before = x.get("state")
                x["state"] = "दूर निकल गया" if far < -.5 else "टूट गया" if far < 0 else "टूटकर लौटा" if d * ((v["hi"] if d > 0 else v["lo"]) - L) > 0 else "अभी बन सकता है" if far < .25 and v["push"] == d else "पास" if far < .4 else "इंतज़ार"; x["far"] = round(100 * d * (L - px) / px, 2)
                if x["state"] in ("टूट गया", "अभी बन सकता है") and x["state"] != before: hot.append((x, v))
                if x["take"] and x["state"] == "टूट गया" and mk.entry_ok(n): go.append((x, px))
        want = [s for s in self.rows if s in UNI]; self.cover = sum(s in self.live and n.timestamp() - self.live[s]["at"] < 1500 for s in want) / max(len(want), 1) if op else None; self.manage(n); self.index_talk(n)
        go = [g for g in go if g[0] in self.rows[g[0]["sym"]]["sets"]]   # the manager may just have dropped a stock
        if op and mk.entry_ok(n) and not self.hold and time.time() - getattr(self, "_wd", 0) > 110:
            self._wd = time.time()
            try: go += self.wide(n)
            except Exception as e: self.E.s.log(f"पूरे NSE की जाँच इस बार नहीं हुई ({type(e).__name__})", "warn")
        for x, px in () if self.hold else sorted(go, key=lambda g: (-g[0]["ev"], -g[0]["p"])): self.propose(x, px, n)   # best measured result per rupee risked first: it gets the first slot
        self.live_at = time.time(); self.speak(sorted(hot, key=lambda h: (not h[0]["take"], -h[0]["p"])), n)
    def key(self, s): return "NSE_EQ:" + UNI[s]["id"]
    def speak(self, hot, n):
        day = n.date().isoformat(); T = self.E.s.get("scan_said") or {}; T = T if T.get("d") == day else dict(d=day, k=[])
        for x, v in hot:
            c = x["sym"] in COMM; g = f"{x['sym']}{x['d']}{x['state'] == 'टूट गया'}"
            if g in T["k"] or not (x["take"] or c and x["k"] >= 5) or len(T["k"]) >= 24: continue
            T["k"].append(g); nm = self.names[x["sym"]]; side = "ऊपर" if x["d"] > 0 else "नीचे"
            if x["take"]: self.E.alert(f"{nm}: " + (f"{x['range']} की ऊँचाई ₹{x['level']:,.1f} टूटी।" if x["state"] == "टूट गया" else f"थोड़ी देर में setup बन सकता है, ₹{x['level']:,.1f} के ऊपर।") + f" 1:2 की संभावना {x['hit'][2]}%, stop ₹{x['stop']:,.1f}, लक्ष्य ₹{x['T'][0]:,.1f}।", "scan")
            else: self.E.alert(f"{nm} (दुनिया का भाव): {x['range']} की range {side} " + ("टूटी।" if x["state"] == "टूट गया" else "टूटने के पास।") + f" 1:2 की संभावना {x['hit'][2]}%। सिर्फ़ सूचना, सौदा नहीं।", "scan")
        self.E.s.set("scan_said", T)
    def propose(self, x, px, n):
        """A real break of a level that passed both conditions becomes a trade card. Stronger probability gets more of the 0.5% risk."""
        E = self.E; s = x["sym"]; u = x.get("u") or UNI[s]; day = n.date().isoformat(); V = E.hub.vcp
        if V.strict() and not V.has(s): x["why"] = "VCP नहीं बना, इसलिए खरीद नहीं"; return   # owner's rule, 23 Dec 2026: shares only from a strict VCP
        bad = E.hub.world.bad(s)
        if bad:
            if x.get("bad") != bad: x["bad"] = bad; ev = E.hub.world.event(s); x["why"] = ev or "ताज़ी बुरी ख़बर: " + bad[:90]; E.s.log(f"{u['name']}: शर्तें पास थीं, पर खरीद रोकी: {ev or 'बुरी ख़बर'}", "learn")
            return
        if E.s.one("SELECT 1 FROM proposals WHERE strategy='scan_break' AND symbol=? AND signal_date=?", s, day) or E.s.one("SELECT COUNT(*) c FROM proposals WHERE strategy='scan_break' AND signal_date=? AND status<>'blocked'", day)["c"] >= PER_DAY: return
        inst = dict(kind="EQ", key="NSE_EQ:" + u["id"], tick=u["tick"], lot=1, name=u["name"], scan=dict(all="u" in x, new=x.get("new"), level=x["level"], wall=x["wall"], p=x["p"], hit=x["hit"], lose=x["lose"], ev=x["ev"], tier=x["tier"] * self.trust(), range=x["range"], atr=x["atr"]), **({"wide": 1} if V.has(s) else {})); stop = math.floor(x["stop"] / u["tick"]) * u["tick"]
        f = E.forecast("scan_break", inst)
        if not f["ok"] and E.s.get("forecast_gate", True): x["why"] = "नुकसान का अनुमान: " + f["why"]; return
        q = E.size(inst, px, stop, .005 * E.capital() * x["tier"] * self.trust() * (E.factor("scan_break") or 0)); rr = E.rr(inst, "scan_break", px, stop, max(q, 1))
        if q < 1 or rr < max(2.0, st.MIN_RR): return
        exp = min(time.time() + 1200, dt.datetime.combine(n.date(), dt.time(15, 14), mk.IST).timestamp())
        E.s.x("""INSERT OR IGNORE INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst) VALUES(?,?,?,?,?,?,?,?,?,'new',?,?,?)""", s, "scan_break", day, px, x["atr"], round(stop, 2), q, E.loss(inst, px, stop, q),
              f"{x['range']} की ऊँचाई ₹{x['level']:,.2f} टूटी। 1:2 तक रास्ता खाली है। ऐसे मौकों में {x['hit'][2]}% बार 1:2, {x['hit'][3]}% बार 1:3 मिला। पैसा: सीमा का {round(100 * x['tier'])}%।", time.time(), exp, json.dumps(inst))
        b = self.B[s]["ser"] if s in self.B else self.series(s)
        if b: E.bars[s] = b

    # ---------- the manager: watches the watcher ----------
    def trust(self): return (self.E.s.get("scan_trust") or {}).get("f", 1)   # 1, 0.5 or 0: learning can only lower the risk
    def learn(self):
        """Keep score of the forecasts themselves, traded or not: did 1:2 come as often as promised? Falls short -> half money; far short -> stop."""
        S = self.E.s; L = S.get("scan_fc") or []; done = S.get("scan_done") or []; keep = []; have = {(f["s"], f["d"]) for f in L}
        for f in L:
            b = self.B.get(f["s"])
            if not b: keep.append(f); continue
            s = b["ser"]; I = [i for i, d in enumerate(s.dates) if d.isoformat() > f["d"]]
            if not I: keep.append(f); continue
            i = I[0]
            if s.high[i] <= f["L"] or s.open[i] > f["L"] + .5 * f["A"]: continue   # never broke, or opened too far away: no forecast to judge
            e = max(s.open[i], f["L"]) * 1.0005; R = e - f["x"]; r = None
            for j in I[:40]:
                if s.low[j] <= f["x"]: r = 0; break
                if s.high[j] >= e + 2 * R: r = 1; break
            if r is None and len(I) < 40: keep.append(f)
            else: done.append(dict(d=f["d"], p=f["p"], r=r or 0))
        day = self.day.isoformat() if self.day else None; best = {}
        for x in sorted((x for r in self.rows.values() for x in r["sets"] if x["d"] > 0 and x["sym"] in UNI and x["p"] >= .34 and x["room"] >= ROOM), key=lambda x: -x["p"]): best.setdefault(x["sym"], x)
        keep += [dict(s=s, d=day, L=x["level"], x=x["stop"], A=x["atr"], p=x["hit"][2] / 100) for s, x in best.items() if (s, day) not in have]; done = done[-400:]; S.set("scan_fc", keep[-3000:]); S.set("scan_done", done)
        n = len(done); old = S.get("scan_trust") or dict(f=1)
        if n >= 40:
            say, got = sum(x["p"] for x in done) / n, sum(x["r"] for x in done) / n; se = (say * (1 - say) / n) ** .5; f = 0 if got < say - 3 * se else .5 if got < say - 1.6 * se else 1; new = dict(f=f, n=n, say=round(100 * say), got=round(100 * got))
            if f != old["f"]: self.E.alert(f"AI मैनेजर: scanner ने औसतन {new['say']}% कहा था, असल में {new['got']}% सही निकले। " + {0: "नई खरीद रोकी।", .5: "पैसा आधा किया।", 1: "फिर पूरा पैसा।"}[f], "learn")
            S.set("scan_trust", new)
        else: S.set("scan_trust", dict(old, n=n))
    def manage(self, n=None):
        """Before any new trade: is what we are looking at true and fresh? One failed check holds new entries; stops keep running."""
        n = n or mk.now(); op = mk.is_open(n); T = self.E.s.get("scan_trust") or dict(f=1, n=0); miss = len(self.missing) / len(UNI); C = []
        add = lambda what, ok, fix: C.append(dict(what=what, ok=bool(ok), fix="" if ok else fix))
        add("Scan ताज़ा है (पिछले सत्र तक)", self.day == mk.last_done(n), "पुराना scan; नया आने तक नई खरीद बंद")
        add("ज़्यादातर शेयरों का data आया", miss <= .15, f"{len(self.missing)} शेयर छूटे")
        if op and n.time() >= dt.time(9, 25): add("Live भाव आ रहे हैं", (self.cover or 0) >= .7, f"सिर्फ़ {round(100 * (self.cover or 0))}% शेयरों के ताज़ा भाव")
        off = [s for s, v in self.live.items() if s in UNI and abs(v["chg"]) > 20]; add("भाव असामान्य नहीं", not off, "Split/bonus या गलत भाव: " + ", ".join(off[:4]))
        for s in off: self.rows[s]["sets"] = []   # never trade a price that may be wrong
        C[-1]["ok"] = True if off else C[-1]["ok"]   # handled: those stocks are out, the rest may go on
        add("अनुमान असल में सही निकल रहे हैं", T["f"] > 0, f"कहा {T.get('say')}%, निकला {T.get('got')}%"); add("ऐप की अपनी जाँच साफ़", not self.E.s.get("safe"), "ऐप ने गड़बड़ पकड़ी है"); add("नुकसान की सीमा बाकी", not self.E.limit_hit(self.E.mode()), "आज का 1.5% पूरा"); add("Kill switch बंद", not self.E.s.get("kill"), "आपने नई खरीद रोकी है")
        bad = [c for c in C if not c["ok"]]; self.checks = C; was, self.hold = self.hold, "; ".join(c["what"] + ": " + c["fix"] for c in bad) or None
        if op and self.hold and not was: self.E.alert("AI मैनेजर ने scanner की नई खरीद रोकी। " + bad[0]["fix"], "warn")
        elif op and was and not self.hold: self.E.s.log("AI मैनेजर: सब ठीक, scanner की खरीद फिर चालू", "learn")
    def index_talk(self, n):
        """Speak before NIFTY, BANK NIFTY or SENSEX leaves its last-hour range, and say when it is only moving sideways."""
        if not mk.is_open(n) or n.time() < dt.time(10, 0): return
        T = getattr(self, "_it", {}); self._it = T
        for s in IDX:
            z = getattr(self, "_iq", {}).get(s) or []; b = self.B.get(s)
            if len(z) < 14 or not b: continue
            w = [c for _, c in z[-13:-1]]; hi, lo, px, u = max(w), min(w), z[-1][1], b["A"] / 75 ** .5; tight = hi - lo < 4.5 * u; push = px - z[-3][1]
            k = "up" if px > hi else "down" if px < lo else "near_up" if tight and hi - px < .6 * u and push > 0 else "near_down" if tight and px - lo < .6 * u and push < 0 else "side" if tight else None
            if not k or T.get(s, (None, 0))[0] == k or n.timestamp() - T.get(s, (None, 0))[1] < (900 if k in ("up", "down") else 1800): continue
            T[s] = (k, n.timestamp()); g = f"{hi:,.0f}" if "up" in k else f"{lo:,.0f}"
            self.E.alert(f"{IDX[s]}: " + {"up": f"एक घंटे की range ऊपर टूटी, {g} के ऊपर।", "down": f"एक घंटे की range नीचे टूटी, {g} के नीचे।", "near_up": f"ऊपर की तरफ़ breakout बनने जा रहा है, {g} के ऊपर।", "near_down": f"नीचे की तरफ़ breakdown बनने जा रहा है, {g} के नीचे।", "side": f"Sideways है, {lo:,.0f} से {hi:,.0f} के बीच।"}[k] + (" " + self.plan()["side"] if k == "side" else ""), "scan")
    def now(self):
        r = self.E.radar; v = self.live.get("^NSEI")
        return newest(r["bars"], v["px"] if v and r.get("live") else None) if r and r.get("bars") else None
    def load_frames(self, s="^NSEI"):
        """Minutes to years, read in the scanner's own thread. Yahoo closes and opens; a few minutes late without Dhan."""
        def get(rng, itv):
            j = mk._chart(s, rng, itv); q = j["indicators"]["quote"][0]; out = []
            for i, t in enumerate(j["timestamp"]):
                v = [q[k][i] for k in ("open", "high", "low", "close")]
                if None not in v: out.append((dt.datetime.fromtimestamp(t, mk.IST), v))
            return [x for x in out if itv in ("1d", "1mo") or dt.time(9, 15) <= x[0].time() < dt.time(15, 30)]
        def cut(X, n): return by_key([v for _, v in X], [(d.date(), (d.hour * 60 + d.minute - 555) // n) for d, _ in X])
        m1, m5, h, day, mon = get("5d", "1m"), get("1mo", "5m"), get("6mo", "1h"), get("2y", "1d"), get("max", "1mo"); R = [frame(cut(m1, n), f"{n} मिनट") for n in (1, 2, 3)] + [frame(cut(m5, n), f"{n} मिनट") for n in (5, 10, 15, 30, 45)] + [frame(cut(h, 60 * n), f"{n} घंटा") for n in (1, 2, 3)]
        D = [v for _, v in day]; R += [dict(frame(D, "6 घंटा"), same=True), dict(frame(D, "12 घंटा"), same=True), frame(D, "1 दिन"), frame(by_key(D, [d.isocalendar()[:2] for d, _ in day]), "1 हफ़्ता"), frame([v for _, v in mon], "1 महीना"), frame(by_key([v for _, v in mon], [d.year for d, _ in mon]), "1 साल")]
        self._fr = {**getattr(self, "_fr", {}), s: R}
    def frames(self, s="^NSEI"):
        """Every time frame from 5 seconds to a year. Under a minute only Dhan's own ticks will do."""
        key = {"^NSEI": "IDX_I:13", "^NSEBANK": "IDX_I:25", "^BSESN": "IDX_I:51"}[s]; F = self.E.feed; out = [frame(F.candles(key, n), f"{n} सेकंड") for n in (5, 10, 15, 30, 45)] + getattr(self, "_fr", {}).get(s, [])
        g = [x for x in out if x["ok"] and not x.get("same")]
        if not g: return None
        name = lambda a: next((x for x in a if x["ok"]), None); grp = [("अभी (मिनट)", [x for x in g if "सेकंड" in x["tf"] or "मिनट" in x["tf"]]), ("आज-कल (घंटे)", [x for x in g if "घंटा" in x["tf"]]), ("बड़ी तस्वीर", [x for x in g if x["tf"].split()[1] in ("दिन", "हफ़्ता", "महीना", "साल")])]
        S = [dict(name=k, k=1 if sum(x["trend"] for x in v) > .4 * len(v) else -1 if sum(x["trend"] for x in v) < -.4 * len(v) else 0) for k, v in grp if v]; d = {1: "ऊपर", -1: "नीचे", 0: "बग़ल"}
        return dict(rows=out, parts=S, say=", ".join(f"{x['name']}: {d[x['k']]}" for x in S) + ("। तीनों एक तरफ़ हैं।" if len({x["k"] for x in S}) == 1 and S[0]["k"] else "। आपस में सहमत नहीं, सावधानी रखें।"))
    def plan(self, best=None):
        """What to do now: buy, sell with a hedge, or wait; which tested strategy, and when it acts."""
        m = self.E.s.get("market") or {}; ph = m.get("phase"); W = [k for k in st.wanted(m) if self.E.factor(k)] if m.get("vix_rank") is not None else []; n = mk.now(); T = self.takes()
        KIND = dict(iron_fly="Selling + Hedge", vix_high_condor="Selling + Hedge", expiry_fly="Selling + Hedge", put_calendar="Selling + Hedge", vix_low_spread="Hedge वाली Buying", squeeze_put="Hedge वाली Buying", month_put_spread="Hedge वाली Buying", breakdown_put="Hedge वाली Buying", call_backspread="Hedge वाली Buying", put_butterfly="Hedge वाली Buying", call_butterfly="Hedge वाली Buying")
        L = [dict(name=st.OPTIONS[k]["name"], kind=KIND.get(k, "Buying"), rr=st.OPTIONS[k]["test"].get("rr"), win=st.OPTIONS[k]["test"].get("win"), when="9:30 के बाद", why=st.OPTIONS[k]["why"]) for k in W]
        ex = mk.expiry("NIFTY", 0, self.E.exp_dates("NIFTY")) == n.date(); WHEN = dict(expiry_pullback="सुबह, औसत भाव पर लौटने पर", expiry_open_break="9:20 के बाद", noise_break="असामान्य चाल बनते ही, दिन में कभी भी", expiry_fly="10:15", day_pullback="औसत भाव पर लौटने पर", scalp_thrust="तेज़ candle बनते ही")
        L += [dict(name=v["name"], kind=KIND.get(k, "Buying"), rr=v["test"]["rr"], win=v["test"]["win"], when=WHEN[k], why=v["why"]) for k, v in st.INTRA.items() if (ex or "expiry" not in k) and st.rr_ok(k) and self.E.factor(k)]
        for x in L: x["exp"] = round(x["win"] / 100 * x["rr"] - 1 + x["win"] / 100, 2) if x["rr"] and x["win"] else None
        L.sort(key=lambda x: -(x["exp"] or -9)); mood = "Sideways" if ph in ("still", "choppy") else "ऊपर" if ph in ("up_fast", "up_slow") else "नीचे" if ph else "पता नहीं"
        short = f"इस हालत की रणनीति: {L[0]['name']} ({L[0]['kind']})।" if L else "इस हालत में कोई जाँची हुई रणनीति नहीं, इसलिए रुकना।"
        sell = next((x for x in L if x["kind"].startswith("Selling") or "Butterfly" in x["name"]), None); side = f"इसमें {sell['name']} ({sell['kind']}) की शर्त देखी जा रही है।" if sell else "आज sideways की कोई जाँची हुई selling रणनीति चालू नहीं; range टूटने का इंतज़ार।"
        return dict(side=side, mood=mood, phase=st.PHASE.get(ph), expiry=ex, opts=L[:6], stocks=[dict(name=self.names[x["sym"]], level=x["level"], p=x["hit"][2]) for x in T[:5]], short=short, say=f"बाज़ार की हालत: {st.PHASE.get(ph, 'पता नहीं')}। {short} " + (f"शेयरों में {len(T)} मज़बूत setup, सबसे ऊपर {self.names[T[0]['sym']]}, {T[0]['level']:,.1f} के ऊपर।" if T else "शेयरों में अभी कोई setup शर्तें पास नहीं करता।"))

    # ---------- screen ----------
    def caution(self, t):
        """Early signs that an open stock trade is weakening."""
        b, v = self.B.get(t["symbol"]), self.live.get(t["symbol"])
        if not b or not v or not t["bought"]: return None
        w = []
        if v["px"] < b["e20"][-1]: w.append("20 दिन के औसत से नीचे")
        if b["c"][-1] - v["px"] > 1.5 * b["A"]: w.append("आज बहुत बड़ी लाल candle")
        sc = json.loads(t["inst"]).get("scan")
        if sc and v["px"] < sc["level"]: w.append("टूटे स्तर के अंदर लौट आया")
        ev = self.E.hub.world.event(t["symbol"])
        if ev: w.append(ev)
        return "सावधान: " + ", ".join(w) if w else None
    def chain(self):
        """Option chain read as one picture: walls, PCR, max pain, gamma, Greeks at the money. Needs Dhan data."""
        oc, ex = getattr(self.E, "_oc", None), getattr(self.E, "_ex", None); R = self.E.radar
        if not oc or not R: return None
        S = R["spot"]; K = sorted(k for k in oc if abs(k / S - 1) < .06 and oc[k].get("ce") and oc[k].get("pe"))
        if len(K) < 7: return None
        g = lambda k, t, n: float((oc[k][t].get("greeks") or {}).get(n) or 0); oi = lambda k, t: float(oc[k][t].get("oi") or 0); ch = lambda k, t: oi(k, t) - float(oc[k][t].get("previous_oi") or 0); a = min(K, key=lambda k: abs(k - S))
        ce, pe = sum(oi(k, "ce") for k in K), sum(oi(k, "pe") for k in K); pain = min(K, key=lambda z: sum(oi(k, "ce") * max(0, z - k) + oi(k, "pe") * max(0, k - z) for k in K)); net = sum(g(k, "ce", "gamma") * oi(k, "ce") - g(k, "pe", "gamma") * oi(k, "pe") for k in K) * S * S * .01 / 1e7
        iv = (float(oc[a]["ce"].get("implied_volatility") or 0) + float(oc[a]["pe"].get("implied_volatility") or 0)) / 2; cc, pc = sum(ch(k, "ce") for k in K), sum(ch(k, "pe") for k in K)
        return dict(expiry=ex[1] if ex else None, spot=S, pcr=round(pe / ce, 2) if ce else None, pain=pain, call_wall=max(K, key=lambda k: oi(k, "ce")), put_wall=max(K, key=lambda k: oi(k, "pe")), gex=round(net), iv=round(iv, 1), straddle=round(sum(float(oc[a][t].get("last_price") or 0) for t in ("ce", "pe")), 1), atm=a, greeks={t: {n: round(g(a, t, n), 5 if n == "gamma" else 2) for n in ("delta", "gamma", "theta", "vega")} for t in ("ce", "pe")},
            say=("PUT ज़्यादा लिखे जा रहे हैं: नीचे सहारा" if pc > 1.3 * cc > 0 else "CALL ज़्यादा लिखे जा रहे हैं: ऊपर रुकावट" if cc > 1.3 * pc > 0 else "दोनों तरफ़ बराबर") + "। " + ("Gamma positive: भाव के दायरे में रहने का झुकाव" if net > 0 else "Gamma negative: चाल तेज़ हो सकती है") + "। यह अनुमान है; कौन बेच रहा है, यह OI से पक्का नहीं दिखता।")
    def view(self):
        L = [x for r in self.rows.values() for x in r["sets"]]; S = [r for r in self.rows.values() if r["kind"] == "S"]; nm = lambda x: dict(x, name=self.names[x["sym"]], live=self.live.get(x["sym"]))
        up = [x for x in L if x["d"] > 0 and x["sym"] in UNI]; best = {}
        for x in sorted(up, key=lambda x: (not x["take"], -x["p"])): best.setdefault(x["sym"], x)
        dn = {}
        for x in sorted((x for x in L if x["d"] < 0 and x["sym"] in UNI and self.rows[x["sym"]]["st"]["k"] < 0), key=lambda x: (-x["k"], x["gap"])): dn.setdefault(x["sym"], x)
        cnt = lambda k: sum(r["st"]["k"] == k for r in S)
        P = {}
        for r in self.rows.values():
            for k in r["pats"]: P.setdefault(k, []).append(r["name"])
        T = self.E.s.get("scan_trust") or dict(f=1, n=0)
        return dict(newest=self.now(), frames=self.frames(), fresh=bool((self.E.radar or {}).get("live")), plan=self.plan(), checks=self.checks, hold=self.hold, trust=T, waiting=len(self.E.s.get("scan_fc") or []), pats=[dict(PT[k], key=k, name=PN[k], who=w) for k, w in sorted(P.items(), key=lambda x: -PT[x[0]]["avg"])], pn=PN, day=self.day.isoformat() if self.day else None, at=self.at, live_at=self.live_at, busy=self.busy, err=self.err, n=len(S), missing=len(self.missing), breadth=round(100 * self.breadth) if self.breadth is not None else None, bull=cnt(1), bear=cnt(-1), side=cnt(0), tight=sum(r["st"]["tight"] for r in S), tired=sum(r["st"]["phase"].startswith("थकान") for r in S),
            up=[nm(x) for x in list(best.values())[:40]], down=[nm(x) for x in list(dn.values())[:12]], other=[dict({k: r[k] for k in ("sym", "name", "kind", "close", "st", "r80", "r90", "pats")}, live=self.live.get(r["sym"]), sets=r["sets"]) for r in self.rows.values() if r["kind"] != "S"],
            all=[dict(s=r["sym"], n=r["name"]) for r in sorted(self.rows.values(), key=lambda r: r["name"])], test=M["test"], bands=[dict(lo=b["lo"], hi=b["hi"], p=b["p"], avg=b["avg"]) for b in M["bands"]], T=M["T"], gate=GATE, chain=self.chain())
    def one(self, s):
        r = self.rows.get(s)
        if not r: raise ValueError("यह नाम scan में नहीं है")
        b = self.B[s]; q = (self.live.get(s) or {}).get("px") or r["close"]; A = b["A"]
        lad = [dict(m=m, up=check(b, q, q - A * 1.5, q + A * 1.5 * m, 20)["win"], down=check(b, q, q + A * 1.5, q - A * 1.5 * m, 20)["win"]) for m in (.25, .5, 1, 2, 3, 5)]
        return dict({k: v for k, v in r.items()}, px=q, atr=round(A, 2), ladder=lad, live=self.live.get(s), tested=None)
