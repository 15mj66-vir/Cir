"""What state the market is in, before any hedge is chosen: trend, stage, phase, price action, compression, breakout and follow-through, volume and money flow, volatility. Works on daily bars; every number uses only the bars given."""
import numpy as np
ema = lambda x, n: _ema(np.asarray(x, float), n)
def _ema(x, n):
    a = 2 / (n + 1); o = np.empty(len(x)); e = x[0]
    for i, v in enumerate(x): e += a * (v - e); o[i] = e
    return o
def sma(x, n): c = np.cumsum(np.insert(np.asarray(x, float), 0, 0)); o = np.full(len(x), np.nan); o[n - 1:] = (c[n:] - c[:-n]) / n; return o
def atr(h, l, c, n=14):
    p = np.r_[c[0], c[:-1]]; t = np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))); return _ema(t, 2 * n - 1)
def swings(h, l, k=5):
    """Confirmed swing highs and lows: k bars on both sides."""
    H, L = [], []
    for i in range(max(k, len(h) - 160), len(h) - k):
        if h[i] == h[i - k:i + k + 1].max(): H.append((i, float(h[i])))
        if l[i] == l[i - k:i + k + 1].min(): L.append((i, float(l[i])))
    return H, L
DIR = {1: "तेज़ी (Uptrend)", 0: "दायरा (Sideways)", -1: "मंदी (Downtrend)"}
STAGE = {1: "एक्युमुलेशन (नीचे जमा होना)", 2: "मार्कअप (चढ़ाई)", 3: "डिस्ट्रीब्यूशन (ऊपर बँटना)", 4: "मार्कडाउन (गिरावट)"}
PHASE = dict(comp="कंप्रेशन (दबाव बन रहा है)", brk="ब्रेकआउट", brkd="ब्रेकडाउन", fake="नकली ब्रेक, भाव लौट आया", trend="ट्रेंड जारी", pull="ट्रेंड के बीच वापसी (Pullback)", tired="थकान", turn="पलटाव", range="दायरे में घूमना")
def study(o, h, l, c, v=None, iv=None, ivs=None):
    """The whole reading of one instrument. iv: option volatility now (0.13), ivs: its past values, for the percentile."""
    o, h, l, c = (np.asarray(x, float)[-400:] for x in (o, h, l, c)); n = len(c); j = n - 1
    if n < 220: raise ValueError("इतिहास छोटा है")
    A = atr(h, l, c); a = A[j]; e20, e50, s200 = ema(c, 20), ema(c, 50), sma(c, 150); r = np.diff(np.log(c), prepend=np.log(c[0]))
    # trend: place, slope and structure, two of three
    H, L = swings(h, l); hh = len(H) > 1 and H[-1][1] > H[-2][1]; hl = len(L) > 1 and L[-1][1] > L[-2][1]; st = 1 if hh and hl else -1 if len(H) > 1 and len(L) > 1 and not hh and not hl else 0
    pl = 1 if c[j] > e20[j] > e50[j] else -1 if c[j] < e20[j] < e50[j] else 0; sl = np.sign(e50[j] - e50[j - 10]) if abs(e50[j] - e50[j - 10]) > .35 * a else 0; s = st + pl + sl; d = 1 if s >= 2 else -1 if s <= -2 else 0
    eff = abs(c[j] - c[j - 20]) / max(np.abs(np.diff(c[j - 20:])).sum(), 1e-9)
    # stage: price and slope of the 150-day average, and what came before
    ms = (s200[j] - s200[j - 20]) / a; ab = c[j] > s200[j]; pos = (c[j] - c[-250:].min()) / max(np.ptp(c[-250:]), 1e-9); g = 2 if ab and ms > .3 else 4 if not ab and ms < -.3 else 3 if pos > .5 else 1
    # compression by size and by time
    bw = 4 * np.array([c[i - 19:i + 1].std() / c[i] for i in range(20, n)]); bp = float((bw[-250:] < bw[-1]).mean() * 100); at = A / c; ap = float((at[-250:] < at[-1]).mean() * 100); box = 0
    for w in (10, 15, 20, 30, 40, 60):
        if (h[j - w:j].max() - l[j - w:j].min()) <= .62 * a * w ** .5 * 1.6: box = w
    comp = bool(bp < 20 or box >= 20 and bp < 40)
    # break of the 20-day range in the last six bars, and what followed
    B = None
    for k in range(5, -1, -1):
        i = j - k; up, dn = h[i - 20:i].max(), l[i - 20:i].min()
        if c[i] > up and c[i - 1] <= h[i - 21:i - 1].max(): B = (i, 1, up)
        elif c[i] < dn and c[i - 1] >= l[i - 21:i - 1].min(): B = (i, -1, dn)
    fol = None
    if B: i, s_, lv = B; mv = (c[j] - lv) * s_ / a; fol = dict(dir=s_, age=j - i, level=round(float(lv), 2), held=bool((c[j] - lv) * s_ > 0), move=round(float(mv), 2), ok=bool(j > i and mv > .5 and (c[i:] - lv).min() * s_ > 0 if s_ > 0 else j > i and mv > .5 and ((c[i:] - lv) * s_).min() > 0), retest=bool(j > i and np.min(np.abs((l if s_ > 0 else h)[i + 1:] - lv)) < .3 * a))
    # volume and flow: closing place in the bar times volume (money flow), up-day against down-day volume
    vol = dict(has=False)
    if v is not None:
        v = np.asarray(v, float)[-400:]
        if len(v) == n and v[j] > 0 and (v[-60:] > 0).mean() > .9:
            m = np.median(v[-51:-1]); mf = ((c - l) - (h - c)) / np.maximum(h - l, 1e-9) * v; u, w = v[-20:][r[-20:] > 0].sum(), v[-20:][r[-20:] < 0].sum(); cm = mf[-20:].sum() / max(v[-20:].sum(), 1); vol = dict(has=True, rel=round(float(v[j] / max(m, 1)), 2), cmf=round(float(cm), 2), ud=round(float(u / max(w, 1)), 2), dry=bool(v[-5:].mean() < .75 * m), flow=1 if cm > .05 and u > w else -1 if cm < -.05 and u < w else 0)
    # the last bar
    pa = []; rg = h - l
    if rg[j] <= rg[j - 6:j + 1].min() + 1e-9: pa.append("NR7: 7 दिन की सबसे छोटी रेंज")
    if h[j] <= h[j - 1] and l[j] >= l[j - 1]: pa.append("Inside Bar")
    if c[j] > o[j] and c[j - 1] < o[j - 1] and c[j] > o[j - 1] and o[j] < c[j - 1]: pa.append("Bullish Engulfing")
    if c[j] < o[j] and c[j - 1] > o[j - 1] and c[j] < o[j - 1] and o[j] > c[j - 1]: pa.append("Bearish Engulfing")
    if abs(o[j] - c[j - 1]) > .5 * a: pa.append(f"Gap {'ऊपर' if o[j] > c[j - 1] else 'नीचे'}")
    if min(o[j], c[j]) - l[j] > .6 * rg[j] > .5 * a: pa.append("नीचे से लौटा (Hammer)")
    if h[j] - max(o[j], c[j]) > .6 * rg[j] > .5 * a: pa.append("ऊपर से लौटा (Shooting Star)")
    if H and h[j] > H[-1][1] > c[j]: pa.append("ऊपर की Liquidity Sweep")
    if L and l[j] < L[-1][1] < c[j]: pa.append("नीचे की Liquidity Sweep")
    far = (c[j] - e20[j]) / a
    ph = "brk" if fol and fol["dir"] > 0 and fol["held"] else "brkd" if fol and fol["dir"] < 0 and fol["held"] else "fake" if fol else "comp" if comp else "tired" if d and far * d > 2.8 else "turn" if d and st == -d else "pull" if d and (c[j] - c[j - 5]) * d < -.8 * a else "trend" if d else "range"
    rv = float(r[-20:].std() * 252 ** .5); vp = None if ivs is None or len(ivs) < 60 else round(float((np.asarray(ivs[-252:]) < iv).mean() * 100)) if iv else None; hot = 2 if (vp if vp is not None else ap) > 70 else 0 if (vp if vp is not None else ap) < 30 else 1
    D_ = d * .45 + (fol["dir"] * (.35 if fol["ok"] else .15) if fol and fol["held"] else 0) + (vol.get("flow", 0) * .15) + ({2: .1, 4: -.1}.get(g, 0))
    return dict(dir=d, dirn=DIR[d], stage=g, stagen=STAGE[g], phase=ph, phasen=PHASE[ph], comp=comp, box=box, bp=round(bp), ap=round(ap), eff=round(float(eff), 2), fol=fol, vol=vol, pa=pa, atr=round(float(a), 2), rv=round(rv, 4), iv=iv, ivp=vp, rich=round(iv / rv, 2) if iv and rv > 0 else None, hot=hot, far=round(float(far), 1), score=round(float(np.clip(D_, -1, 1)), 2), swings=dict(h=[x[1] for x in H[-2:]], l=[x[1] for x in L[-2:]]), sup=round(float(l[j - 20:j].min()), 2), res=round(float(h[j - 20:j].max()), 2), c=float(c[j]))
def key(m): return f"{m['dir']}|{'c' if m['comp'] else 'o'}|{m['hot']}"                                   # the state under which a strategy's record is kept
