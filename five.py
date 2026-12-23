"""Owner's order, 23 Dec 2026: the five best VCP shares go into the main Paper account free of every gate (market strength, forecast, NIFTY direction, 1:2, day limit, "cut at once"), to see what VCP earns by itself.
Never real money. Still kept: the kill switch and at most 0.5% of capital lost at the stop.
Exit: stop under the last contraction; at a gain of one risk it waits at the buying price; then it climbs under each new daily swing low; a close under the 20-day average (momentum gone) ends the trade."""
import datetime as dt, json, math, time
import market as mk
KIND, ORDER, N = "vcp_five", "2026-12-23", 5
# Best first by volatility, turnover, strength and nearness to the pivot, measured on the close of 23 Dec. The last two step in when one is missing. Left out: SHILPAMED (under NSE surveillance).
PICK = dict(MEESHO="Meesho", QPOWER="Quality Power", ASTRAMICRO="Astra Microwave", SYRMA="Syrma SGS", WOCKPHARMA="Wockhardt", LODHA="Lodha", BHEL="BHEL")
# The same choice of five made on past days (2010-2026), bought at the next open with this exit, after 0.35% charges.
TEST = dict(n=2135, win=42, avg=.07, strong=.22, weak=-.07, weak_new=-.25, atr=dict(rr=2., w=2., l=1.))
def place(E):
    """Once: writes the five orders. They are filled at the first fresh price after 9:16."""
    S = E.s; V = E.hub.pivot
    if S.get("five") == ORDER or E.mode() != "paper" or not V.R or V.day != mk.last_done().isoformat(): return 0
    import every, scanner
    n = 0; day = mk.last_done(); exp = dt.datetime.combine(mk.next_day(day), dt.time(15, 14), mk.IST).timestamp()
    for s, name in PICK.items():
        r = V.R.get(s + ".NS")
        if not r or n >= N: continue
        u = scanner.UNI.get(s) or mk.INST.get(s); a = every.ALL.get(s + ".NS"); key = u["id"] if u else a[2] if a else None
        if not key: continue
        tk = u["tick"] if u else .05; stop = round(math.floor(r["stop"] / tk + 1e-6) * tk, 2); inst = dict(kind="EQ", key=f"NSE_EQ:{key}", tick=tk, lot=1, name=name, free=1, wide=1); q = E.size(inst, r["px"], stop)
        if q < 1: continue
        n += S.x("INSERT OR IGNORE INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst) VALUES(?,?,?,?,?,?,?,?,?,'new',?,?,?)", s, KIND, day.isoformat(), r["px"], r["atr"], stop, q, E.loss(inst, r["px"], stop, q),
            f"VCP: सिकुड़न {' → '.join(f'{x:g}%' for x in r['depth'])}, pivot ₹{r['pivot']:,.2f}। आपके कहने पर सब रोक से छूट, सिर्फ़ Paper।", time.time(), exp, json.dumps(inst)).rowcount
    if n: S.set("five", ORDER); S.log(f"आपके कहने पर {n} VCP शेयर Paper खाते में डाले; बाज़ार खुलते ही खरीद होगी", "trade")
    return n
def even(stop, avg, first, peak, last):
    """At a gain of one full risk the stop waits at the buying price plus charges."""
    z = avg * 1.0035; return max(stop, z) if avg > first and peak - avg >= avg - first and z < last else stop
