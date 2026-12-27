"""BSE's own futures and options file, free every evening: real closing premiums, open interest, lots and expiries of SENSEX and BANKEX. BSE gives no free live chain, so during the day these closes are carried by the live index."""
import collections, csv, datetime as dt, io, math
import requests
import data as D, opt as OP
URL = "https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{:%Y%m%d}_F_0000.CSV"; f = lambda x: float(x or 0)
def iv(p, S, K, T, cp):
    """Volatility that gives this price; None when the price is only intrinsic value."""
    if T <= 0 or p <= max(0, (S - K) * cp) + .05: return None
    a, b = .02, 2.
    for _ in range(40):
        m = (a + b) / 2
        if OP.price(S, K, T, m, cp) > p: b = m
        else: a = m
    return m if .03 < m < 1.8 else None
def read(text, day):
    """{share: S, exp: {expiry: lot, C: {(strike, side): close, OI, OI change, volume}, smile}} for the names that really trade."""
    Z = {}
    for r in csv.DictReader(io.StringIO(text)):
        if r["FinInstrmTp"] not in ("IDO", "IDF"): continue
        z = Z.setdefault(r["TckrSymb"].strip(), dict(S=f(r["UndrlygPric"]), exp={}, F={})); e = r["XpryDt"]
        if r["FinInstrmTp"] == "IDF": z["F"][e] = (f(r["ClsPric"]), f(r["OpnIntrst"]), f(r["TtlTradgVol"]), f(r["ChngInOpnIntrst"])); continue
        q = z["exp"].setdefault(e, dict(lot=int(f(r["NewBrdLotQty"])), C={})); q["C"][f(r["StrkPric"]), 1 if r["OptnTp"] == "CE" else -1] = (f(r["ClsPric"]), f(r["OpnIntrst"]), f(r["ChngInOpnIntrst"]), f(r["TtlTradgVol"]))
    for z in Z.values():
        for e, q in z["exp"].items():
            T = (dt.date.fromisoformat(e) - day).days / 365; S = z["S"]; q["smile"] = sorted((round(math.log(K / S) / T ** .5, 4), v) for (K, cp), (p, oi, _, vol) in q["C"].items() if T > 0 and vol > 0 and (K - S) * cp >= 0 and abs(K / S - 1) < .1 for v in [iv(p, S, K, T, cp)] if v)
    return Z
MEM = {}
def day(d, back=5):
    """The latest file up to day d. None when the site does not answer; asked again after ten minutes."""
    import time
    k = d.isoformat()
    if k in MEM and (MEM[k][1] or time.time() - MEM[k][0] < 600): return MEM[k][1]
    out = None
    for _ in range(back):
        try:
            if d.weekday() < 5:
                r = requests.get(URL.format(d), headers=D.H, timeout=25)
                if r.ok and "TckrSymb" in r.text[:600]: out = (d, read(r.text, d)); break
        except requests.RequestException: break
        d -= dt.timedelta(1)
    MEM.clear(); MEM[k] = (time.time(), out); return out
def vol(q, K, S, T):
    """Volatility for a strike from the smile of that expiry, at the same distance from the price."""
    L = q["smile"]; x = math.log(K / S) / max(T, 1e-4) ** .5
    if len(L) < 5: return None
    if x <= L[0][0]: return L[0][1]
    for (a, u), (b, v) in zip(L, L[1:]):
        if a <= x <= b: return u + (v - u) * (x - a) / max(b - a, 1e-9)
    return L[-1][1]
def pain(C):
    """Strike at which option buyers together get the least."""
    K = sorted({k for k, _ in C}); return min(K, key=lambda s: sum(v[1] * max(0, (s - k) * cp) for (k, cp), v in C.items())) if K else None
