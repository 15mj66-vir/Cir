"""Clock, holidays, daily bars and backup quotes (Yahoo) for the Nifty 50 stocks."""
import csv, datetime as dt, io, json, os, zipfile, concurrent.futures as cf
import requests
from features import Series, compute
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
INST = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "instruments.json")))
HOLIDAYS = {"2026-12-25", "2027-01-26"}  # other 2027 holidays: no fresh quotes arrive, so nothing trades
YB = os.environ.get("MM_YAHOO", "https://query1.finance.yahoo.com")
H = {"User-Agent": "Mozilla/5.0"}

def now(): return dt.datetime.now(IST)
def trading_day(d): return d.weekday() < 5 and d.isoformat() not in HOLIDAYS
def is_open(n=None):
    n = n or now(); return trading_day(n.date()) and dt.time(9, 15) <= n.time() < dt.time(15, 30)
def entry_ok(n=None):
    n = n or now(); return trading_day(n.date()) and dt.time(9, 16) <= n.time() < dt.time(15, 15)
def last_done(n=None):
    """Latest trading day whose session has finished (with 20 minutes for the data to settle)."""
    n = n or now(); d = n.date()
    if not (trading_day(d) and n.time() >= dt.time(15, 50)): d -= dt.timedelta(days=1)
    while not trading_day(d): d -= dt.timedelta(days=1)
    return d
def next_day(d):
    d += dt.timedelta(days=1)
    while not trading_day(d): d += dt.timedelta(days=1)
    return d

def _chart(sym, rng, itv):
    r = requests.get(f"{YB}/v8/finance/chart/{requests.utils.quote(sym)}", params=dict(range=rng, interval=itv), headers=H, timeout=12)
    r.raise_for_status(); return r.json()["chart"]["result"][0]

_bhav = {}
def bhavcopy(day):
    """Official NSE end-of-day file: {symbol: (o,h,l,c,v)}. Empty if it cannot be fetched."""
    if day not in _bhav:
        try:
            u = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
            r = requests.get(u, headers=H, timeout=15); r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content)); f = io.TextIOWrapper(z.open(z.namelist()[0]))
            _bhav.clear()
            _bhav[day] = {x["TckrSymb"]: tuple(float(x[k]) for k in ("OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"))
                          for x in csv.DictReader(f) if x["SctySrs"] == "EQ" and x["TradDt"] == day.isoformat()}
        except Exception: return {}
    return _bhav[day]

def _fill(s, sym, upto):
    """Yahoo publishes the newest daily bar late; take it from NSE, else from Yahoo's 5-minute bars."""
    b = bhavcopy(upto).get(sym)
    if not b:
        j = _chart(sym if sym.startswith("^") else sym + ".NS", "5d", "5m"); q = j["indicators"]["quote"][0]
        r = [(q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i] or 0) for i, t in enumerate(j["timestamp"])
             if dt.datetime.fromtimestamp(t, IST).date() == upto and None not in (q["open"][i], q["high"][i], q["low"][i], q["close"][i])]
        if len(r) < 60: return
        b = (r[0][0], max(x[1] for x in r), min(x[2] for x in r), r[-1][3], sum(x[4] for x in r))
    # one missing day only; a longer hole means the history cannot be trusted
    if next_day(s.dates[-1]) != upto or abs(b[3] / s.close[-1] - 1) > .3: return
    s.dates.append(upto); s.open.append(b[0]); s.high.append(max(b[0], b[1], b[3])); s.low.append(min(b[0], b[2], b[3])); s.close.append(b[3]); s.volume.append(b[4])

def bars(sym, upto):
    """Daily bars up to and including `upto` (closed sessions only)."""
    j = _chart(sym if sym.startswith("^") else sym + ".NS", "10y" if sym == "^NSEI" else "5y", "1d"); q = j["indicators"]["quote"][0]
    s = Series(sym, [], [], [], [], [], [])
    for i, t in enumerate(j["timestamp"]):
        d = dt.datetime.fromtimestamp(t, IST).date()
        o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0 or d > upto or (s.dates and d <= s.dates[-1]): continue
        s.dates.append(d); s.open.append(o); s.high.append(max(o, h, c)); s.low.append(min(o, l, c)); s.close.append(c); s.volume.append(float(v or 0))
    if s.dates and s.dates[-1] < upto: _fill(s, sym, upto)
    if len(s) < 300: raise ValueError(f"{sym}: पूरा इतिहास नहीं")
    return compute(s)

def all_bars(upto):
    out, bad = {}, []; bhavcopy(upto)
    with cf.ThreadPoolExecutor(5) as ex:
        fs = {ex.submit(bars, s, upto): s for s in ["^NSEI", "^INDIAVIX", *INST]}
        for f in cf.as_completed(fs):
            try: out[fs[f]] = f.result()
            except Exception: bad.append(fs[f])
    return out, bad

def was_holiday(day):
    """A past weekday on which NIFTY did not trade at all, though the 5-minute feed works: remember it as a holiday."""
    if now().date() <= day: return False
    try: ds = {dt.datetime.fromtimestamp(t, IST).date() for t in _chart("^NSEI", "8d", "5m")["timestamp"]}
    except Exception: return False
    if day in ds or len(ds) < 3 or max(ds) < day - dt.timedelta(days=6): return False
    HOLIDAYS.add(day.isoformat()); return True

SEC = dict(NIFTY=(13, "^NSEI"), SENSEX=(51, "^BSESN"))
def _five(rows, n):
    out = []
    for t, *v in rows:
        d = dt.datetime.fromtimestamp(t, IST)
        if None not in v and dt.time(9, 15) <= d.time() < dt.time(15, 30) and t + 300 <= n.timestamp(): out.append((d, *v))
    return out
def _y5(u, rng):
    j = _chart(SEC[u][1], rng, "5m"); q = j["indicators"]["quote"][0]; return [(t, q["open"][i], q["high"][i], q["low"][i], q["close"][i]) for i, t in enumerate(j["timestamp"])]
def five_min(dhan=None, u="NIFTY"):
    """Closed 5-minute index candles of the last few sessions; Dhan when connected, else Yahoo."""
    n, rows = now(), None
    if dhan:
        try: rows = dhan.intraday(SEC[u][0], (n - dt.timedelta(days=8)).strftime("%Y-%m-%d 09:15:00"), n.strftime("%Y-%m-%d %H:%M:00"))
        except Exception: rows = None
    if not rows or n.timestamp() - rows[-1][0] > 660 and is_open(n): rows = _y5(u, "8d")
    return _five(rows, n)[-400:]
def five_min_history(u): return _five(_y5(u, "60d"), now())
def expiry(u, k=0, known=None):
    """The k-th coming weekly expiry (0 = nearest, today included): NIFTY Tuesday, SENSEX Thursday, one trading day earlier on a holiday."""
    d = now().date()
    if known:
        x = sorted(e for e in known if e >= d.isoformat())
        if len(x) > k: return dt.date.fromisoformat(x[k])
    w = 1 if u == "NIFTY" else 3; e = d + dt.timedelta(days=(w - d.weekday()) % 7); out = []
    while len(out) <= k + 1:
        x = e
        while not trading_day(x): x -= dt.timedelta(days=1)
        if x >= d: out.append(x)
        e += dt.timedelta(days=7)
    return out[k]
def trading_years(ex, n=None):
    """Market time left to an expiry, in years of 252 sessions."""
    n = n or now(); d = n.date(); t = 0
    if trading_day(d): t = max(0, min(375, 930 - n.hour * 60 - n.minute)) / 375
    while d < ex: d += dt.timedelta(days=1); t += trading_day(d)
    return t / 252

def hourly(y):
    """(closed hourly bars, latest price) for one Yahoo symbol, about three months."""
    j = _chart(y, "3mo", "1h"); q = j["indicators"]["quote"][0]; n = now(); out = []
    for i, t in enumerate(j["timestamp"]):
        d = dt.datetime.fromtimestamp(t, IST); v = [q[k][i] for k in ("open", "high", "low", "close")]
        if None not in v and dt.time(9, 15) <= d.time() < dt.time(15, 30) and min(t + 3600, dt.datetime.combine(d.date(), dt.time(15, 30), IST).timestamp()) <= n.timestamp(): out.append((d, *v))
    m = j["meta"]; fresh = n.timestamp() - float(m.get("regularMarketTime") or 0) < 1200
    return out, float(m["regularMarketPrice"]) if fresh else (out[-1][4] if out else None)

def yahoo_quotes(symbols):
    def one(s):
        try:
            m = _chart(s if s.startswith("^") else s + ".NS", "1d", "5m")["meta"]
            return s, dict(ltp=float(m["regularMarketPrice"]), bid=None, ask=None, at=float(m["regularMarketTime"]), src="Yahoo", prev=m.get("chartPreviousClose"))
        except Exception: return s, None
    with cf.ThreadPoolExecutor(5) as ex: return {s: q for s, q in ex.map(one, symbols) if q}
