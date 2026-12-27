"""Clock, NSE end-of-day history, live quotes, option chain and events. Every source says when its number was made; stale or odd numbers are refused."""
import csv, datetime as dt, io, json, os, threading, time, zipfile, concurrent.futures as cf
import numpy as np, requests
import quant as Q
IST = dt.timezone(dt.timedelta(hours=5, minutes=30)); H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"}
HERE = os.path.dirname(os.path.abspath(__file__)); HOL = {"2026-12-25", "2027-01-26"}
def now(): return dt.datetime.now(IST)
def tday(d): return d.weekday() < 5 and d.isoformat() not in HOL
def nse_open(n=None): n = n or now(); return tday(n.date()) and dt.time(9, 15) <= n.time() < dt.time(15, 30)
def _us_dst(d):
    a = dt.date(d.year, 3, 8); a += dt.timedelta((6 - a.weekday()) % 7); b = dt.date(d.year, 11, 1); b += dt.timedelta((6 - b.weekday()) % 7); return a <= d < b
def mcx_open(n=None):
    n = n or now(); return n.weekday() < 5 and n.strftime("%m-%d") not in ("01-01", "12-25", "01-26", "10-02", "08-15") and dt.time(9, 0) <= n.time() < (dt.time(23, 30) if _us_dst(n.date()) else dt.time(23, 55))
def last_done(n=None):
    n = n or now(); d = n.date()
    if not (tday(d) and n.time() >= dt.time(16, 15)): d -= dt.timedelta(1)
    while not tday(d): d -= dt.timedelta(1)
    return d
def next_day(d):
    d += dt.timedelta(1)
    while not tday(d): d += dt.timedelta(1)
    return d

_s = None; _sl = threading.Lock()
def nse(path, **kw):
    global _s
    with _sl:
        if _s is None: _s = requests.Session(); _s.headers.update({**H, "Referer": "https://www.nseindia.com/", "Accept": "*/*"})
        try: r = _s.get("https://www.nseindia.com/api/" + path, params=kw or None, timeout=15); r.raise_for_status(); return r.json()
        except Exception: _s = None; raise

FR = sorted({a / b for b in range(2, 21) for a in range(1, b) if a / b <= .8 and (a == 1 or b <= 6)})
def split_factor(q):
    """1 unless the overnight ratio looks like a split or bonus."""
    if not q < .8: return 1.0
    b = min(FR, key=lambda a: abs(q / a - 1)); return b if abs(q / b - 1) < .07 else 1.0

def bhav(d, seg="CM"):
    r = requests.get(f"https://nsearchives.nseindia.com/content/{seg.lower()}/BhavCopy_NSE_{seg}_0_0_0_{d:%Y%m%d}_F_0000.csv.zip", headers=H, timeout=30)
    if r.status_code == 404: return None
    r.raise_for_status(); z = zipfile.ZipFile(io.BytesIO(r.content)); return list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), errors="replace")))

class History:
    """About 420 sessions of every liquid NSE share, from NSE's own daily files."""
    KEEP, NEED = 430, 330
    def __init__(self, folder): self.p = os.path.join(folder, "hist.npz"); self.lock = threading.RLock(); self.names, self.days, self.X = [], [], np.zeros((6, 0, 0), np.float32); self.load()
    def load(self):
        try: z = np.load(self.p, allow_pickle=False); self.names, self.days, self.X = list(map(str, z["n"])), [dt.date.fromisoformat(str(x)) for x in z["d"]], z["x"]
        except Exception: pass
    def save(self): t = self.p + ".tmp.npz"; np.savez_compressed(t, n=np.array(self.names), d=np.array([d.isoformat() for d in self.days]), x=self.X); os.replace(t, self.p)
    def day(self, d):
        R = bhav(d)
        if R is None: return None
        out = {}
        for r in R:
            if r["SctySrs"].strip() in ("EQ", "BE") and r["ISIN"].startswith(("INE", "IN9")) and r["TradDt"] == d.isoformat():
                v = [float(r[k]) for k in ("OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol", "TtlTrfVal")]
                if v[5] > 1e6 and v[3] > 0: out[r["TckrSymb"].strip()] = v
        if len(out) < 500: raise RuntimeError("NSE की फ़ाइल अधूरी")
        return out
    def update(self, upto, log=print):
        """Bring the store up to `upto`. Returns {symbol: factor} for splits found in the new days."""
        with self.lock:
            have = set(self.days); want = []; d = upto
            while len(want) + len([x for x in self.days if x > d]) < 1 and False: pass
            span = 0
            while span < int(self.KEEP * 1.5) and len(want) < self.KEEP + 25:
                if d.weekday() < 5 and d not in have: want.append(d)
                if self.days and d <= self.days[-1]: break
                d -= dt.timedelta(1); span += 1
            if not want: return {}
            with cf.ThreadPoolExecutor(6) as ex: got = dict(zip(want, ex.map(self._try, want)))
            new = [(d, got[d]) for d in sorted(want) if got[d]]
            if any(got[d] is False for d in want if d != upto): raise RuntimeError("कुछ दिनों की NSE फ़ाइल नहीं आई")
            if not new: return {}
            allS = sorted(set(self.names) | {s for _, o in new for s in o}); ix = {s: i for i, s in enumerate(allS)}; n0 = len(self.days)
            Y = np.full((6, len(allS), n0 + len(new)), np.nan, np.float32); cuts = {}
            if n0: Y[:, [ix[s] for s in self.names], :n0] = self.X
            for k, (d, o) in enumerate(new):
                t = n0 + k
                for s, v in o.items():
                    i = ix[s]; p = Y[3, i, max(0, t - 15):t]; p = p[~np.isnan(p)]
                    if len(p):
                        f = split_factor(v[0] / float(p[-1]))
                        if f != 1: Y[:4, i, :t] *= f; Y[4, i, :t] /= f; cuts[s] = cuts.get(s, 1.0) * f
                    Y[:, i, t] = v
            days = self.days + [d for d, _ in new]; Y, days = Y[:, :, -self.KEEP:], days[-self.KEEP:]
            ok = (~np.isnan(Y[3, :, -30:])).any(1) & (np.nanmax(np.nan_to_num(Y[5]), 1) > 3e7); self.names = [s for s, k in zip(allS, ok) if k]; self.X, self.days = Y[:, ok], days; self.save(); return cuts if n0 else {}
    def _try(self, d):
        for k in range(3):
            try: return self.day(d)
            except Exception: time.sleep(1 + k)
        return False
    def bars(self, s):
        i = self.names.index(s); x = self.X[:, i]; k = np.where(~np.isnan(x[3]))[0]; o, h, l, c, v = [x[j, k].astype(float) for j in range(5)]
        return k, o, np.maximum(h, np.maximum(o, c)), np.minimum(l, np.minimum(o, c)), c, v

def chart(sym, rng="5d", itv="1d"):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}", params=dict(range=rng, interval=itv), headers=H, timeout=12); r.raise_for_status(); return r.json()["chart"]["result"][0]
def daily(sym, rng="2y"):
    j = chart(sym, rng); q = j["indicators"]["quote"][0]; R = []
    for i, t in enumerate(j["timestamp"]):
        v = [q[k][i] for k in ("open", "high", "low", "close")]
        if None in v or min(v) <= 0: continue
        d = dt.datetime.fromtimestamp(t, IST).date()
        if R and R[-1][0] == d: R.pop()          # Yahoo sends today's running price as a second row
        R.append((d, v[0], max(v), min(v), v[3], float(q["volume"][i] or 0)))
    return [r[0] for r in R], *[np.array([r[k] for r in R], float) for k in range(1, 6)], j["meta"]

def index_day(d):
    """NSE's own closing file of all indices for one day: {name: (open, high, low, close)}."""
    r = requests.get(f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{d:%d%m%Y}.csv", headers=H, timeout=20); r.raise_for_status(); out = {}
    for x in csv.DictReader(io.StringIO(r.text)):
        try: out[x["Index Name"].strip().upper()] = tuple(float(x[k]) for k in ("Open Index Value", "High Index Value", "Low Index Value", "Closing Index Value"))
        except (ValueError, KeyError, AttributeError): pass
    return out
def index(sym, name, upto, rng="2y"):
    """Daily bars of an index. Yahoo is sometimes days late, so missing last days are filled from NSE's file; a gap that cannot be filled is an error, not old data."""
    ds, o, h, l, c, v, _ = daily(sym, rng); k = [i for i, d in enumerate(ds) if d <= upto]; R = [(ds[i], o[i], h[i], l[i], c[i]) for i in k]; d = R[-1][0]
    while (d := next_day(d)) <= upto: R.append((d, *index_day(d)[name]))
    return [r[0] for r in R], *[np.array([r[i] for r in R], float) for i in range(1, 5)]

COM = {  # Yahoo symbol: name, rupee unit factor from the world contract, unit text, MCX lot in those units, round-trip cost, margin
    "GC=F": ("Gold", 10 / 31.1034768, "₹/10 ग्राम", .1, .0008, .10, "Gold Petal (1 ग्राम)"), "SI=F": ("Silver", 1000 / 31.1034768, "₹/किलो", 1.0, .0012, .18, "Silver Micro (1 किलो)"),
    "CL=F": ("Crude Oil", 1.0, "₹/बैरल", 10.0, .0014, .35, "Crude Mini (10 बैरल)"), "HG=F": ("Copper", 2.20462, "₹/किलो", 2500.0, .0012, .10, "Copper (2,500 किलो)"), "NG=F": ("Natural Gas", 1.0, "₹/mmBtu", 250.0, .003, .25, "NatGas Mini (250)")}

class Quotes:
    """Latest prices with their own time stamp. A price that is old, zero or far from the last close is not usable for a new order."""
    def __init__(self): self.c = {}; self.fx = None; self.err = {}; self.ok_at = 0; self.dh = None; self.fac = {}          # dh: the owner's own live prices (Angel One, Dhan), when he has joined them; fac: MCX price over the price worked out from the world market
    def _one(self, y):
        try:
            m = chart(y, "1d", "5m")["meta"]; p = float(m["regularMarketPrice"]); q = dict(p=p, at=float(m["regularMarketTime"]), prev=float(m.get("chartPreviousClose") or p), got=time.time(), hi=m.get("regularMarketDayHigh"), lo=m.get("regularMarketDayLow"), vol=m.get("regularMarketVolume") or 0); self.c[y] = q; self.err.pop(y, None); self.ok_at = time.time(); return q
        except Exception as e: self.err[y] = type(e).__name__; return None
    def pull(self, ys):
        ys = list(dict.fromkeys(ys))
        if self.dh and self.dh.on():
            try: q = self.dh.quotes(ys); self.c.update(q); self.err.pop("live भाव", None); ys = [y for y in ys if y not in q]
            except Exception as e: self.err["live भाव"] = type(e).__name__
        with cf.ThreadPoolExecutor(6) as ex: list(ex.map(self._one, ys))
    def real(self, y): q = self.c.get(y); return bool(q and q.get("rs") and time.time() - q["at"] < 900)
    @staticmethod
    def key(mkt, s): return s if mkt == "COM" or s.startswith("^") else s + ".NS"
    def get(self, mkt, s, age=600):
        q = self.c.get(self.key(mkt, s))
        if not q: return None, "भाव नहीं मिला"
        old = time.time() - q["at"] > age
        if not q["p"] > 0: return q, "भाव गलत है"
        if mkt == "EQ" and not old and not .78 < q["p"] / q["prev"] < 1.25: return q, "भाव असामान्य: split/bonus हो सकता है"
        if mkt == "COM" and not q.get("rs"):
            f = self.c.get("INR=X")
            if not f: return q, "डॉलर का भाव नहीं"
            k = COM[s][1] * f["p"] * self.fac.get(s, 1.); q = {**q, "p": q["p"] * k, "prev": q["prev"] * k, "hi": (q["hi"] or q["p"]) * k, "lo": (q["lo"] or q["p"]) * k}          # turned into rupees first: an old price must never be shown or marked in dollars
            if time.time() - f["at"] > 90000: return q, "डॉलर का भाव पुराना है"
        return q, "भाव पुराना है" if old else None

class Options:
    """NIFTY chain: NSE's live chain, else the official closing file."""
    def __init__(self): self.c = {}; self.eod = None; self.dh = None
    def expiries(self, today=False):
        X = [dt.datetime.strptime(x, "%d-%b-%Y").date() for x in nse("option-chain-contract-info", symbol="NIFTY")["expiryDates"]]; self.known = X; return [x for x in X if x > now().date() or today and x == now().date()]
    def chain(self, e, age=60):
        k = self.c.get(e)
        if k and time.time() - k["got"] < age: return k
        if self.dh and self.dh.on() and nse_open():
            try: S, C = self.dh.fullchain("NIFTY", e); self.c[e] = dict(C=C, S=S, at=time.time(), got=time.time(), src="dhan"); return self.c[e]
            except Exception: pass
        j = nse("option-chain-v3", type="Indices", symbol="NIFTY", expiry=f"{e:%d-%b-%Y}")["records"]; C = {}
        for r in j["data"]:
            for t, cp in (("CE", 1), ("PE", -1)):
                y = r.get(t)
                if y and y.get("strikePrice"): C[(float(y["strikePrice"]), cp)] = dict(p=float(y["lastPrice"] or 0), bid=float(y.get("buyPrice1") or 0), ask=float(y.get("sellPrice1") or 0), oi=float(y["openInterest"] or 0), ch=float(y["changeinOpenInterest"] or 0), v=float(y["totalTradedVolume"] or 0), iv=float(y.get("impliedVolatility") or 0))
        if len(C) < 20: raise RuntimeError("option chain ख़ाली")
        at = dt.datetime.strptime(j["timestamp"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=IST).timestamp(); self.c = {k: v for k, v in self.c.items() if k >= now().date()}; self.c[e] = dict(C=C, S=float(j["underlyingValue"]), at=at, got=time.time()); return self.c[e]

def fresh_chain(j, sec=600):
    """The owner's rule: Paper trades only on real, running prices. NSE's chain carries its own time; while the market is open one that stands still is not used."""
    try: at = dt.datetime.strptime(j["timestamp"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=IST)
    except (KeyError, TypeError, ValueError): at = None          # no time on it: the bid and ask checks have the word
    if at and nse_open() and (now() - at).total_seconds() > sec: raise ValueError(f"NSE का option भाव {at:%d-%m %H:%M} का है, पुराना है")
    return j

def candles():
    """Closed 5-minute NIFTY candles of about 35 sessions, oldest first: (time, open, high, low, close)."""
    j = chart("^NSEI", "60d", "5m"); q = j["indicators"]["quote"][0]; n = now().timestamp(); R = []
    for i, t in enumerate(j["timestamp"]):
        v = [q[k][i] for k in ("open", "high", "low", "close")]; d = dt.datetime.fromtimestamp(t, IST)
        if None not in v and dt.time(9, 15) <= d.time() < dt.time(15, 30) and t + 300 <= n: R.append((d, *v))
    return R

def events():
    """{symbol: [(date, purpose)]} of results and board meetings in the coming days."""
    out = {}
    for x in nse("event-calendar"):
        try: out.setdefault(x["symbol"], []).append((dt.datetime.strptime(x["date"], "%d-%b-%Y").date(), x.get("purpose") or ""))
        except Exception: pass
    return out
def bands():
    """{share: its daily price limit in %, only where it is 10 or less}, from NSE's own list. In a share locked at its limit a stop cannot be filled."""
    r = requests.get("https://nsearchives.nseindia.com/content/equities/sec_list.csv", headers=H, timeout=30); r.raise_for_status(); out = {}
    for x in csv.DictReader(io.StringIO(r.text)):
        try: b = float(x["Band"])
        except (KeyError, TypeError, ValueError): continue          # "No Band": the F&O shares
        if b <= 10: out[x["Symbol"].strip()] = b
    if len(out) < 50: raise ValueError("सूची अधूरी")
    return out
def holidays(): return {dt.datetime.strptime(x["tradingDate"], "%d-%b-%Y").date().isoformat() for x in nse("holiday-master", type="trading")["CM"]}
