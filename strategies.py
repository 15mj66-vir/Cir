"""Only strategies that passed the 10-year test (Dec 2016 - Dec 2026, Nifty 50, delivery costs included).
Pass = profit factor >= 1.3, t >= 2, profitable in both 5-year halves, and better than most random-entry runs."""
import json, os
from features import NaN
_t = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ten_year.json")))
def _ok(*v): return all(x == x for x in v)

def ema_cross(s, i):
    a = s.ind; e20, e50, e200, p20, p50 = a["ema20"][i], a["ema50"][i], a["ema200"][i], a["ema20"][i-1], a["ema50"][i-1]
    return _ok(e20, e50, e200, p20, p50) and p20 <= p50 and e20 > e50 and s.close[i] > e200
def pullback(s, i):
    a = s.ind; e20, e50, e200, r = a["ema20"][i], a["ema50"][i], a["ema200"][i], a["rsi14"][i]
    return _ok(e20, e50, e200, r) and e50 > e200 and s.close[i] > e50 and s.low[i] <= e20 < s.close[i] and s.close[i] > s.open[i] and 40 <= r <= 60
def choch(s, i):
    a = s.ind; h, e20, e50 = a["hh20"][i], a["ema20"][i], a["ema50"][i]
    return _ok(h, e20, e50) and e20 < e50 and s.close[i] > h

def _hh(s, i, n, e=0): return max(s.high[i-n-e:i-e])
def _ll(s, i, n, e=0): return min(s.low[i-n-e:i-e])
def _up(s, i): return _ok(s.ind["ema200"][i]) and s.close[i] > s.ind["ema200"][i]
def pivots(s, i, k=3):
    """Last two confirmed swing highs and lows known at bar i, oldest first."""
    hs, ls = [], []
    for e in range(i, 2 * k - 1, -1):
        j = e - k; a, b = j - k, e + 1
        if len(hs) < 2 and s.high[j] == max(s.high[a:b]): hs.append(s.high[j])
        if len(ls) < 2 and s.low[j] == min(s.low[a:b]): ls.append(s.low[j])
        if len(hs) == 2 and len(ls) == 2: return hs[1], hs[0], ls[1], ls[0]
    return None
def ms_pull(s, i):
    if not (_up(s, i) and s.close[i] > s.open[i]): return False
    p = pivots(s, i)
    return bool(p) and p[1] > p[0] and p[3] > p[2] and s.low[i] < p[3] + .35 * (p[1] - p[3]) and s.close[i] > p[3]
def bos(s, i):
    if not _up(s, i): return False
    p = pivots(s, i); return bool(p) and s.close[i] > p[1] >= s.close[i-1] and p[3] > p[2]
def triangle(s, i): return _up(s, i) and s.close[i] > _hh(s, i, 10) < _hh(s, i, 10, 10) and _ll(s, i, 10) > _ll(s, i, 10, 10)
def breakout_100(s, i): return s.close[i] > _hh(s, i, 100) and s.ind["ema50"][i] > s.ind["ema200"][i]
def rs_leader(s, i):
    j = MARKET.index_on_or_before(s.dates[i]) if MARKET else None; a, b = s.ind["roc120"][i], MARKET.ind["roc120"][j] if j is not None else NaN
    return _ok(a, b) and a - b > .2 and s.close[i] > _hh(s, i, 100)
def momentum_dip(s, i): return _up(s, i) and s.close[i] > .95 * _hh(s, i, 250) and s.ind["rsi2"][i] < 15
def volume_dry(s, i): a = s.ind; return _up(s, i) and s.volume[i] < .6 * a["vol20"][i] and a["ema50"][i] < s.close[i] < a["ema20"][i]
def rsi40(s, i): a = s.ind; return _up(s, i) and a["ema50"][i] > a["ema200"][i] and a["rsi14"][i] > 40 >= a["rsi14"][i-1]
def hammer(s, i):
    o, h, l, c = s.open[i], s.high[i], s.low[i], s.close[i]
    return _up(s, i) and min(o, c) - l > 2 * abs(c - o) and h - max(o, c) < .3 * (h - l) and l < _ll(s, i, 10)
def mean_rev(s, i): return _up(s, i) and s.close[i] < .95 * s.close[i-1]
def sweep_bear(s, i): return s.low[i] < _ll(s, i, 55) < s.close[i] and s.close[i] > s.open[i]
def rsi_div(s, i): r = s.ind["rsi14"]; return s.low[i] < _ll(s, i, 20) and r[i] > min(r[i-20:i]) + 3 and s.close[i] > s.open[i]
def thrust(s, i): return s.close[i] - s.close[i-1] > 2 * s.ind["atr"][i-1]
# ---- well-known strategies from other markets that also passed on Indian data
def _sma(s, i, n): return sum(s.close[i-n+1:i+1]) / n
def minervini(s, i):
    c = s.close[i]; a, b, d = _sma(s, i, 50), _sma(s, i, 150), _sma(s, i, 200)
    return s.ind["rsi2"][i] < 10 and c > a > b > d > _sma(s, i - 21, 200) and c > 1.3 * _ll(s, i, 249, -1) and c > .75 * _hh(s, i, 249, -1)
def keltner(s, i): return _up(s, i) and s.close[i] > s.open[i] and s.low[i] < s.ind["ema20"][i] - 2 * s.ind["atr"][i]
def ichimoku(s, i):
    f = lambda j, n: (max(s.high[j-n+1:j+1]) + min(s.low[j-n+1:j+1])) / 2; top = lambda j: max((f(j-26, 9) + f(j-26, 26)) / 2, f(j-26, 52))
    return s.close[i] > top(i) and s.close[i-1] <= top(i-1) and f(i, 9) > f(i, 26)
def _super(s):
    """Supertrend side (+1/-1) for every bar, factor 3 on ATR14."""
    if "st" in s.ind: return s.ind["st"]
    n, A = len(s), s.ind["atr"]; m = [(h + l) / 2 for h, l in zip(s.high, s.low)]; u = [x + 3 * a for x, a in zip(m, A)]; d = [x - 3 * a for x, a in zip(m, A)]; r = [1] * n
    for i in range(20, n):
        c = s.close[i-1]; pu, pd = u[i-1], d[i-1]
        if not (u[i] < pu or c > pu or pu != pu): u[i] = pu
        if not (d[i] > pd or c < pd or pd != pd): d[i] = pd
        r[i] = 1 if s.close[i] > pu else -1 if s.close[i] < pd else r[i-1]
    s.ind["st"] = r; return r
def supertrend(s, i): r = _super(s); return _up(s, i) and r[i] == 1 and r[i-1] == -1
RANK, MONTH_END, WEEK_END = {}, False, False   # filled by the nightly scan: {(symbol, date): {...}}
def ranks(series, day):
    """Cross-section on one day. mo, vol: position (0 = strongest / calmest). wk, beta, mx: share of stocks ranked above (near 1 = weakest / lowest)."""
    import math
    q = []
    for s in series:
        i = s.index_on_or_before(day)
        if i is None or s.dates[i] != day or i < 250: continue
        r = [math.log(s.close[k] / s.close[k-1]) for k in range(i-119, i+1)]; v = r[-60:]; m = sum(v) / 60; beta = NaN
        if MARKET:
            x = [MARKET.close[MARKET.index_on_or_before(s.dates[k])] for k in range(i-120, i+1)]; x = [math.log(b / a) for a, b in zip(x, x[1:])]; mx, my = sum(x) / 120, sum(r) / 120
            beta = sum((a - mx) * (b - my) for a, b in zip(x, r)) / (sum((a - mx) ** 2 for a in x) or 1e-12)
        q.append((s.symbol, s.close[i-21] / s.close[i-250] - 1, (sum((x - m) ** 2 for x in v) / 60) ** .5, s.close[i] / s.close[i-5] - 1, beta, max(r[-21:])))
    if len(q) < 15: return {}
    pos = lambda k, rev: {x[0]: n for n, x in enumerate(sorted((x for x in q if x[k] == x[k]), key=lambda x: -x[k] if rev else x[k]))}
    a, b, c, d, e = pos(1, True), pos(2, False), pos(3, True), pos(4, True), pos(5, True)
    return {(x[0], day): dict(mo=a[x[0]], vol=b[x[0]], wk=c[x[0]] / len(q), beta=d.get(x[0], 0) / len(q), mx=e[x[0]] / len(q)) for x in q}
def _rank(s, i): return RANK.get((s.symbol, s.dates[i])) if _up(s, i) else None
def month_momentum(s, i): r = _rank(s, i); return bool(MONTH_END and r and r["mo"] < 10 and s.close[i] > s.ind["ema50"][i])
def month_lowvol(s, i): r = _rank(s, i); return bool(MONTH_END and r and r["vol"] < 10)
def low_beta(s, i): r = _rank(s, i); return bool(MONTH_END and r and r["beta"] > .8)
def low_max(s, i): r = _rank(s, i); return bool(MONTH_END and r and r["mx"] > .7 and r["mo"] < 20)
def mom_week_dip(s, i): r = _rank(s, i); return bool(WEEK_END and r and r["wk"] > .7 and r["mo"] < 20)
MARKET = None   # Nifty series, set by the nightly scan (for relative strength)

BULL, UP, DOWN, ANY = ("strong_bull",), ("strong_bull", "bull"), ("bear", "strong_bear"), ("strong_bull", "bull", "sideways", "bear")
WHEN = {BULL: "तेज़ बढ़त", UP: "बढ़त", DOWN: "गिरावट", ANY: "तेज़ गिरावट छोड़कर हर समय"}
# One exit for every stock rule (see trailing.py): stop under the recent demand zone, moving up with each new zone, up to 120 sessions.
T = M = S = dict(hold=120)
VERSION = 8   # raise when rules change: forces a fresh scan
MIN_RR = 2.0   # owner's rule: lower limit 1:2 (setting: 1:1.5 or 1:2); no upper limit, any bigger reward is welcome
# rule, base, market condition, exit profile: same numbers as in the tests
RULES = {
 "trend_ema_cross": dict(fn=ema_cross, base="Trend", when=ANY, **T, name="ट्रेंड शुरू (EMA 20/50)", why="20 दिन का औसत 50 दिन के औसत से ऊपर निकला और भाव 200 दिन के औसत से ऊपर है।"),
 "ms_pull": dict(fn=ms_pull, base="Market Structure", when=BULL, **T, name="Market Structure (HH-HL)", why="शेयर ऊँचे top और ऊँचे bottom बना रहा है और अभी पिछले bottom के पास से उठा है।"),
 "momentum_dip": dict(fn=momentum_dip, base="Momentum", when=BULL, **M, name="Momentum: ऊँचाई के पास छोटी गिरावट", why="शेयर साल की ऊँचाई के 5% के अंदर है और दो दिन में थोड़ा गिरा है।"),
 "triangle": dict(fn=triangle, base="Compression", when=BULL, **T, name="Compression (triangle)", why="भाव सिकुड़ता जा रहा था और अब ऊपर की ओर निकला है।"),
 "rs_leader": dict(fn=rs_leader, base="Relative Strength", when=BULL, **T, name="सबसे मज़बूत शेयर", why="6 महीने में Nifty से 20% ज़्यादा बढ़ा और 100 दिन की ऊँचाई तोड़ी।"),
 "breakout_100": dict(fn=breakout_100, base="Breakout", when=BULL, **T, name="100 दिन का Breakout", why="भाव ने 100 दिन की ऊँचाई तोड़ी।"),
 "rsi40": dict(fn=rsi40, base="Pullback", when=BULL, **M, name="Pullback: RSI 40 से वापसी", why="तेज़ी वाले शेयर में गिरावट रुकी और RSI फिर 40 के ऊपर आया।"),
 "volume_dry": dict(fn=volume_dry, base="Volume", when=UP, **M, name="Volume: बिकवाली सूखी", why="गिरावट में volume बहुत कम है, यानी बेचने वाले कम हैं।"),
 "bos": dict(fn=bos, base="Break of Structure", when=BULL, **T, name="Break of Structure (BOS)", why="भाव ने पिछला swing high तोड़ा और bottom ऊपर उठ रहे हैं।"),
 "hammer": dict(fn=hammer, base="Candle", when=BULL, **S, name="Hammer candle", why="10 दिन के निचले भाव से उसी दिन तेज़ वापसी हुई।"),
 "mean_rev": dict(fn=mean_rev, base="Mean Reversion", when=BULL, **T, name="Mean Reversion: अचानक गिरावट से वापसी", why="तेज़ी वाला शेयर एक दिन में 5% से ज़्यादा गिरा। अक्सर कुछ दिन में वापस आता है।"),
 "month_momentum": dict(fn=month_momentum, base="दुनिया: Momentum Factor", when=UP, **T, name="महीने के सबसे तेज़ 10 शेयर", why="पिछले 12 महीने के सबसे मज़बूत 10 शेयरों में है। महीने के आख़िरी दिन चुना जाता है।"),
 "minervini": dict(fn=minervini, base="दुनिया: Trend Template", when=UP, **M, name="Minervini Trend Template (dip पर)", why="सारे औसत सही क्रम में ऊपर हैं और दो दिन की छोटी गिरावट आई है।"),
 "supertrend": dict(fn=supertrend, base="दुनिया: Supertrend", when=BULL, **T, name="Supertrend पलटा", why="Supertrend गिरावट से बढ़त में बदला और भाव 200 दिन के औसत से ऊपर है।"),
 "month_lowvol": dict(fn=month_lowvol, base="दुनिया: Low Volatility", when=UP, **T, name="सबसे शांत 10 शेयर", why="सबसे कम उतार-चढ़ाव वाले 10 शेयरों में है। महीने के आख़िरी दिन चुना जाता है।"),
 "low_beta": dict(fn=low_beta, base="दुनिया: Betting Against Beta", when=UP, **T, name="Low Beta शेयर", why="बाज़ार से सबसे कम हिलने वाले शेयरों में है। महीने के आख़िरी दिन चुना जाता है।"),
 "low_max": dict(fn=low_max, base="दुनिया: MAX Effect", when=UP, **T, name="बिना उछल-कूद वाला मज़बूत शेयर", why="साल भर मज़बूत रहा है पर पिछले महीने कोई असामान्य उछाल नहीं आया।"),
 "mom_week_dip": dict(fn=mom_week_dip, base="दुनिया: Momentum + Reversal", when=UP, **M, name="मज़बूत शेयर की हफ़्ते वाली गिरावट", why="साल के मज़बूत शेयरों में है, पर इस हफ़्ते बाकी से ज़्यादा गिरा है।"),
 "keltner": dict(fn=keltner, base="दुनिया: Keltner Channel", when=UP, **M, name="Keltner Channel से वापसी", why="तेज़ी वाला शेयर channel के नीचे तक गिरा और उसी दिन ऊपर बंद हुआ।"),
 "ichimoku": dict(fn=ichimoku, base="दुनिया: Ichimoku", when=UP, **T, name="Ichimoku Cloud के ऊपर", why="भाव Ichimoku cloud के ऊपर निकला।"),
 "choch_reversal": dict(fn=choch, base="Reversal", when=ANY, **M, name="गिरावट से पलटाव (CHoCH)", why="छोटी गिरावट के बाद शेयर ने 20 दिन की ऊँचाई तोड़ी।"),
 "sweep_bear": dict(fn=sweep_bear, base="Liquidity Sweep", when=DOWN, **M, name="Liquidity Sweep (गिरते बाज़ार में)", why="भाव 55 दिन के निचले स्तर के नीचे जाकर उसी दिन वापस ऊपर बंद हुआ।"),
 "rsi_div": dict(fn=rsi_div, base="Divergence", when=DOWN, **M, name="RSI Divergence (गिरते बाज़ार में)", why="भाव नया निचला स्तर बना रहा है पर RSI नहीं, यानी गिरावट कमज़ोर हो रही है।"),
 "pullback_ema20": dict(fn=pullback, base="Pullback", when=ANY, **M, name="तेज़ी में गिरावट पर खरीद", why="तेज़ी वाला शेयर 20 दिन के औसत तक आकर वापस ऊपर बंद हुआ।"),
 "thrust": dict(fn=thrust, base="Volatility Expansion", when=UP, **M, trial=True, name="Volatility: बड़ी तेज़ candle", why="एक दिन में सामान्य से दोगुनी से ज़्यादा तेज़ी आई।"),
}
# Whole-market breakout rule used by scanner.py. The nightly rule loop never fires it (fn is always False).
RULES["scan_break"] = dict(fn=lambda s, i: False, base="AI संभावना + Breakout", when=ANY, hold=40, trial=True, name="AI Scanner: पूरे बाज़ार का Breakout", why="शेयर दिन, हफ़्ते, महीने या साल की ऊँचाई तोड़ता है, AI की नापी संभावना काफ़ी है और 1:2 तक रास्ता खाली है। तीन दिन में वापस अंदर लौटा तो तुरंत बाहर।")
_n = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")))
_s = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scan_model.json")))["test"]
_n["scan_break"] = dict(_s, over_random=.2, atr=dict(rr=_s["rr"], w=_s["w"], l=_s["l"]))
import five as _five
RULES[_five.KIND] = dict(fn=lambda s, i: False, base="VCP", when=ANY, hold=40, trial=True, name="VCP के 5 चुने शेयर (सब रोक से छूट)", why="आपके कहने पर: 5 सबसे अच्छे VCP शेयर बिना किसी रोक के, सिर्फ़ Paper में।")
_n[_five.KIND] = _five.TEST
for k, v in RULES.items(): v["test"] = _n[k]; v.setdefault("trial", False); v["when_text"] = WHEN[v["when"]]
REJECTED = {k: v for k, v in _t.items() if k not in RULES and k not in ("momentum_rsi", "swing_100d_breakout", "relative_strength")}

def regime(s):
    i = len(s) - 1; c, e50, e200, adx = s.close[i], s.ind["ema50"][i], s.ind["ema200"][i], s.ind["adx"][i]
    if not _ok(e50, e200, adx): return "unknown"
    if c > e50 > e200: return "strong_bull" if adx >= 25 else "bull"
    if c < e50 < e200: return "strong_bear" if adx >= 25 else "bear"
    return "sideways"

# Index options: real NSE/BSE closing prices, chosen on Jan 2024-Jun 2025, checked on Jul 2025-Dec 2026 and on SENSEX.
OPTIONS = {
 "gamma_blast": dict(name="Gamma Blast (expiry)", why="Expiry के आसपास दोपहर बाद दबा हुआ भाव तेज़ी से टूटा है। ATM option की क़ीमत बहुत तेज़ बदल सकती है, दोनों तरफ़।",
   und=("NIFTY",), days=(0, 1), trial=True, test=dict(n=0, years="")),
 "vix_low_put": dict(name="Option buying: सस्ता PUT", why="India VIX साल के निचले 40% में है, यानी options सस्ते हैं। बड़ी गिरावट आई तो PUT तेज़ी से बढ़ता है; नुकसान तय रहता है।",
   und=("NIFTY", "SENSEX"), days=(8, 15), trial=False, test=dict(n=53, win=39, first=dict(n=20, pf=2.78), second=dict(n=33, pf=1.95), sensex=dict(n=46, pf_first=2.54, pf_second=1.97), years="2024-2026")),
 "vix_low_spread": dict(name="PUT spread (500 अंक)", why="India VIX कम है। ATM PUT खरीदकर 500 अंक नीचे का PUT बेचा जाता है: लागत कम, फ़ायदा 500 अंक की गिरावट तक।",
   und=("NIFTY", "SENSEX"), days=(8, 15), trial=False, test=dict(n=45, win=42, first=dict(n=19, pf=2.01), second=dict(n=26, pf=2.12), sensex=dict(n=37, pf_first=3.97, pf_second=2.81), years="2024-2026")),
 "vix_high_condor": dict(name="Option selling: Iron Condor", why="India VIX ऊँचा है और बाज़ार बीच में है। दोनों तरफ़ दूर के option बेचकर बचाव के option खरीदे जाते हैं।",
   und=("NIFTY",), days=(2, 7), trial=True, test=dict(n=65, win=80, first=dict(n=43, pf=2.45), second=dict(n=22, pf=0.58), years="2024-2026")),
 "put_butterfly": dict(name="Put Butterfly", why="बाज़ार बहुत शांत है, या गिरावट में VIX ऊँचा है। कम लागत में 500 अंक के आसपास की गिरावट से कमाई।",
   und=("NIFTY", "SENSEX"), days=(8, 15), trial=True, test=dict(n=28, win=46, first=dict(n=9, pf=2.59), second=dict(n=19, pf=2.22), years="2024-2026")),
 "call_butterfly": dict(name="Call Butterfly", why="बाज़ार बीच में है और VIX ऊँचा है। कम लागत में 500 अंक के आसपास की बढ़त से कमाई।",
   und=("NIFTY",), days=(8, 15), trial=True, test=dict(n=31, win=61, first=dict(n=19, pf=2.42), second=dict(n=12, pf=1.75), years="2024-2026")),
 "straddle": dict(name="Long Straddle", why="VIX कम है, options सस्ते हैं। CALL और PUT दोनों खरीदकर किसी भी तरफ़ की बड़ी चाल से कमाई।",
   und=("NIFTY",), days=(2, 7), trial=True, test=dict(n=57, win=46, first=dict(n=20, pf=2.41), second=dict(n=37, pf=1.28), years="2024-2026")),
 "strangle": dict(name="Long Strangle", why="VIX कम है और बाज़ार बीच में है। दूर के CALL और PUT दोनों खरीदे जाते हैं। जाँच में बाद का समय घाटे का रहा, इसलिए सिर्फ़ परखने के लिए।",
   und=("NIFTY",), days=(2, 7), trial=True, test=dict(n=32, win=28, first=dict(n=9, pf=6.06), second=dict(n=23, pf=0.78), years="2024-2026")),
 "breakdown_put": dict(name="Breakdown: PUT spread (200 अंक)", why="NIFTY ने 10 दिन का निचला स्तर तोड़ा। PUT spread से गिरावट का फ़ायदा, नुकसान तय।",
   und=("NIFTY", "SENSEX"), days=(8, 15), trial=True, test=dict(n=40, win=45, first=dict(n=19, pf=1.65), second=dict(n=21, pf=1.45), sensex=dict(n=28, pf_first=1.66, pf_second=1.66), years="2024-2026")),
}

def _t(n, w, rr, a, b, sx): return dict(n=n, win=w, rr=rr, first=dict(n=a[0], pf=a[1]), second=dict(n=b[0], pf=b[1]), sensex_all=sx, years="2024-2026")
# Added 22 Dec 2026: chosen on NIFTY 2024-01..2025-06, then profitable on untouched NIFTY 2025-07..2026-12 and on SENSEX. Few trades, so paper first.
OPTIONS.update({
 "thrust_call": dict(name="तेज़ उछाल: ATM CALL", why="NIFTY एक दिन में सामान्य चाल से 1.2 गुना से ज़्यादा चढ़ा। ऐसी तेज़ी अक्सर कुछ दिन और चलती है। नुकसान आधे premium तक, मुनाफ़ा खुला।", days=(8, 15), test=_t(23, 48, 3.04, (15, 2.82), (8, 2.73), 2.12)),
 "slide_straddle": dict(name="धीमी गिरावट: Straddle", why="बाज़ार धीरे-धीरे गिर रहा है। ऐसी हालत के बाद बड़ी चाल अक्सर आती है, ऊपर या नीचे। CALL और PUT दोनों खरीदे जाते हैं।", days=(8, 15), stop=.3, take=2.0, test=_t(23, 52, 3.06, (10, 4.32), (13, 2.85), 1.96)),
 "fear_call": dict(name="डर के बाद वापसी: ATM CALL", why="बाज़ार बिना दिशा उछल-कूद कर रहा है और VIX ऊँचा है। डर घटते ही वापसी तेज़ होती है।", days=(8, 15), test=_t(20, 50, 2.74, (11, 2.87), (9, 2.6), 1.78)),
 "call_backspread": dict(name="Call Backspread", why="1 ATM CALL बेचकर 2 ऊपर के CALL खरीदे जाते हैं। बड़ी तेज़ी में मुनाफ़ा बढ़ता जाता है, नुकसान सीमित।", days=(8, 15), test=_t(18, 33, 4.15, (9, 1.51), (9, 2.54), 3.19)),
 "iron_fly": dict(name="Iron Butterfly (Theta)", why="बाज़ार धीरे चढ़ रहा है। ATM CALL और PUT बेचकर दोनों तरफ़ बचाव खरीदा जाता है। भाव आसपास रहे तो समय बीतने से कमाई।", days=(20, 40), test=_t(26, 46, 2.31, (16, 1.8), (10, 2.31), 1.27)),
 "put_calendar": dict(name="Put Calendar (Theta और Vega)", why="इस हफ़्ते का PUT बेचकर बाद की expiry का वही PUT खरीदा जाता है। पास वाले की time value जल्दी घटती है।", days=(2, 7), test=_t(27, 41, 2.02, (11, 1.33), (16, 1.42), 2.36)),
 "wide_strangle": dict(name="बड़ी चाल: दूर का Strangle", why="बाज़ार तेज़ भाग रहा है। दूर के सस्ते CALL और PUT दोनों खरीदे जाते हैं। 5 में से 4 सौदे नुकसान में जाते हैं, एक बड़ी चाल सब निकाल देती है।", days=(2, 7), take=1.5, test=_t(45, 20, 6.68, (30, 1.81), (15, 1.41), 1.55)),
 "squeeze_put": dict(name="सिकुड़न: PUT spread (200 अंक)", why="बाज़ार ठहरा हुआ है और range बहुत छोटी है। नीचे टूटने पर कमाई, नुकसान तय।", days=(8, 15), test=_t(34, 41, 2.39, (12, 1.35), (22, 1.84), 1.74)),
 "month_put_spread": dict(name="धीमी गिरावट: महीने का PUT spread", why="बाज़ार धीरे-धीरे गिर रहा है। महीने भर की expiry में 500 अंक तक की गिरावट से कमाई।", days=(20, 40), test=_t(19, 42, 2.9, (9, 2.36), (10, 1.96), 1.6)),
})
for v in OPTIONS.values(): v.setdefault("und", ("NIFTY", "SENSEX")); v.setdefault("trial", True); v.setdefault("stop", .5); v.setdefault("take", None)
# Live trailing for options. gap: how far the stop follows the best premium, in units of the most that can be lost; start: profit needed first.
# index=(k, up): also leave when NIFTY/SENSEX breaks its last hourly demand (CALL) or supply (PUT) zone; k = bars needed to confirm it.
for k, v in dict(thrust_call=(7, True), fear_call=(7, True), call_backspread=(7, True), vix_low_put=(7, False), vix_low_spread=(7, False), squeeze_put=(14, False), month_put_spread=(21, False)).items(): OPTIONS[k]["index"] = v
for k, v in OPTIONS.items(): v["trail"] = {"wide_strangle": (.5, .5), "strangle": (.5, .5), "slide_straddle": (1., .5), "month_put_spread": (.3, .3)}.get(k, (0., v["stop"])); v.setdefault("index", None)
FAR = "far"   # leg from the later expiry (calendar)
PHASE = dict(up_fast="तेज़ चढ़ता", up_slow="धीरे चढ़ता", still="ठहरा हुआ (accumulation)", choppy="बिना दिशा, उछल-कूद", down_slow="धीरे गिरता", down_fast="तेज़ गिरता")
# What each strategy earns from: phases it is meant for, directional or not, and the main Greeks.
_g = lambda ph, d, g: dict(phases=ph, dirn=d, greeks=g)
MAP = dict(gamma_blast=_g(("still",), "दोनों तरफ़", "Gamma, Delta"), vix_low_put=_g(("up_slow", "still"), "गिरावट", "Delta, Gamma, Vega"), vix_low_spread=_g(("up_slow", "still"), "गिरावट", "Delta"), put_butterfly=_g(("still", "down_fast"), "हल्की गिरावट", "Theta, Delta"),
    strangle=_g(("choppy", "still"), "बिना दिशा", "Gamma, Vega"), thrust_call=_g(("up_fast",), "तेज़ी", "Delta, Gamma"), slide_straddle=_g(("down_slow",), "बिना दिशा", "Gamma, Vega"), fear_call=_g(("choppy",), "तेज़ी", "Delta, Gamma"),
    call_backspread=_g(("choppy",), "तेज़ी", "Gamma, Vega"), iron_fly=_g(("up_slow",), "बिना दिशा", "Theta"), put_calendar=_g(("down_slow",), "बिना दिशा", "Theta, Vega"), wide_strangle=_g(("up_fast",), "बिना दिशा", "Gamma"),
    squeeze_put=_g(("still",), "गिरावट", "Delta, Gamma"), month_put_spread=_g(("down_slow",), "गिरावट", "Delta"), vix_high_condor=_g((), "बिना दिशा", "Theta"), call_butterfly=_g((), "हल्की तेज़ी", "Theta"), straddle=_g((), "बिना दिशा", "Gamma, Vega"), breakdown_put=_g((), "गिरावट", "Delta"))
INDEX = {"NIFTY": dict(und=13, seg="NSE_FNO", step=50, y="^NSEI", lot=65), "SENSEX": dict(und=51, seg="BSE_FNO", step=100, y="^BSESN", lot=20)}
def lot(u, ex): return 25 if u == "SENSEX" and ex >= "2027-01-01" else INDEX[u]["lot"]   # BSE notice 20260930-58
OPT_RR = {"vix_low_put": 3.28, "vix_low_spread": 3.37, "vix_high_condor": 0.52, "put_butterfly": 2.98, "call_butterfly": 1.3, "straddle": 1.91, "strangle": 3.53, "breakdown_put": 1.81}   # NIFTY 2024-2026, average win / average loss after costs
for k, v in OPTIONS.items(): v["test"].setdefault("rr", OPT_RR.get(k)); OPT_RR[k] = v["test"]["rr"]
def rr_ok(name): return name == "gamma_blast" or ((OPT_RR[name] or 0) if name in OPTIONS else RULES[name]["test"]["atr"]["rr"]) >= MIN_RR   # gamma: untested, so its target itself is set at 1:2
# ---- Same-day strategies (see intraday.py). Closed by 15:15. sf: stop, share of premium; zone: 5-minute candles used for the demand/supply trail; tgt: target in units of risk.
_i = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "intra_test.json")))
def _it(k): a, p, s = _i[k]["all"], _i[k]["parts"], _i[k]["sx"]; return dict(n=a["n"], win=a["win"], rr=round(a["rr"], 2), pf=round(a["pf"], 2), parts=[round(x["pf"], 2) for x in p], sensex_all=round(s["pf"], 2), first=dict(n=p[0]["n"], pf=round(p[0]["pf"], 2)), second=dict(n=p[1]["n"] + p[2]["n"], pf=round(p[2]["pf"], 2)), years="2021-2026")
INTRA = {
 "expiry_pullback": dict(name="Expiry सुबह का Pullback (Gamma)", why="आज expiry है। NIFTY दिन के औसत भाव तक लौटा और वहीं से उसी दिशा में मुड़ा। Expiry पर ATM option बहुत तेज़ बढ़ता है।", und=("NIFTY", "SENSEX"), stop=.35, zone=18, trial=False),
 "expiry_open_break": dict(name="Expiry: पहले 5 मिनट का Breakout (Gamma)", why="आज expiry है। पहले 5 मिनट की range बड़े trend की दिशा में टूटी। लक्ष्य जोखिम का 3 गुना।", und=("NIFTY",), stop=.2, tgt=3, trial=False),
 "noise_break": dict(name="असामान्य चाल का Breakout", why="भाव open से इतनी दूर निकल गया जितना इस समय तक आम तौर पर नहीं जाता। ऐसी चाल अक्सर दिन भर चलती है।", und=("NIFTY",), stop=.3, zone=12, trial=False),
 "expiry_fly": dict(name="Expiry Iron Butterfly (Theta)", why="आज expiry है। 10:15 पर ATM CALL और PUT बेचकर 200 अंक दूर बचाव खरीदा जाता है। समय बीतने से premium गलता है।", und=("NIFTY",), stop=.2, trial=False),
 "day_pullback": dict(name="औसत भाव पर Pullback", why="भाव दिन के औसत तक लौटा और वहीं से उसी दिशा में मुड़ा।", und=("NIFTY", "SENSEX"), stop=.35, zone=18, trial=True),
 "scalp_thrust": dict(name="Scalping: तेज़ candle", why="दिन की दिशा में सामान्य से लगभग दोगुनी बड़ी 5 मिनट की candle बनी। सौदा ज़्यादा से ज़्यादा 1 घंटा।", und=("NIFTY",), stop=.2, zone=4, mins=60, trial=True),
}
for k, v in INTRA.items(): v.update(intra=True, test=_it(k), days=(0, 7), take=None, index=None, trail=(9e9, 1)); v.setdefault("zone", None); v.setdefault("tgt", None); v.setdefault("mins", 400)
OPTIONS.update(INTRA)
OPT_RR.update({k: v["test"]["rr"] for k, v in INTRA.items()})
MAP.update(expiry_pullback=_g((), "दोनों तरफ़", "Gamma, Delta"), expiry_open_break=_g((), "दोनों तरफ़", "Gamma, Delta"), noise_break=_g((), "दोनों तरफ़", "Delta, Gamma"), expiry_fly=_g((), "बिना दिशा", "Theta"), day_pullback=_g((), "दोनों तरफ़", "Delta"), scalp_thrust=_g((), "दोनों तरफ़", "Delta"))
# ---- Short swing (up to 7 days): these option strategies were re-tested with a 7-day limit and keep it.
# 22 Dec 2026 (owner): the longer swing / positional strategies and the stock rules run again, each with its own tested exit.
MAX_DAYS = 7
SWING = dict(vix_low_put=(64, 47, 3.01, 3.39, 2.18, 2.27), vix_low_spread=(62, 55, 2.08, 2.83, 2.32, 2.49), thrust_call=(24, 46, 3.11, 2.3, 3.89, 3.11), fear_call=(23, 39, 3.14, 3.33, 1.19, 1.91), call_backspread=(21, 29, 4.11, 1.85, 1.5, 2.98), put_calendar=(27, 41, 2.12, 1.33, 1.53, 2.36), wide_strangle=(45, 20, 6.67, 1.81, 1.41, 1.55))
for k, (n, w, r, a, b, sx) in SWING.items(): OPTIONS[k]["test"] = dict(n=n, win=w, rr=r, first=dict(pf=a), second=dict(pf=b), sensex_all=sx, years="2024-2026"); OPT_RR[k] = r
ACTIVE = list(OPTIONS)
# 23 Dec 2026 (owner): "close whatever is making a loss". With the quick exits no share rule was profitable on hourly prices, Jan 2024 - Dec 2026
# (1,852 trades, average -0.39% each), so new share entries from these rules are paused. Open share trades keep their stops and exits.
STOCKS_ON = False
def group(k): return "INTRA" if k in INTRA else "SWING" if k in SWING else "POS"
def vix_rank(s): w = s.close[-250:]; return sum(x <= w[-1] for x in w) / len(w)

def condition(s):
    """Trend side and quietness of the index, as used in the option tests."""
    c, a, b = s.close[-1], s.ind["ema20"][-1], s.ind["ema50"][-1]; w = [x for x in s.ind["bb_width"][-250:] if x == x]; pr = sum(x <= w[-1] for x in w) / len(w); atr = s.ind["atr"][-1]
    side = "up" if a > b and c > a else "down" if a < b and c < a else "mid"; z = (c - s.close[-6]) / atr   # speed: 5-day move in ATRs
    ph = ("up_fast" if z > 1.5 else "up_slow") if side == "up" else ("down_fast" if z < -1.5 else "down_slow") if side == "down" else "still" if pr < .5 else "choppy"
    return dict(side=side, squeeze=pr < .2, breakdown=c < min(s.close[-11:-1]) and c < min(s.low[-11:-1]), phase=ph, speed=round(z, 1), thrust=c - s.close[-2] > 1.2 * atr)
def wanted(m):
    """Which option strategies fit today's market."""
    low, high, side = m["vix_rank"] < .4, m["vix_rank"] > .6, m["side"]; ph = m.get("phase")
    on = dict(breakdown_put=bool(m.get("breakdown")), vix_low_put=low, vix_low_spread=low, vix_high_condor=high and 40 < m["rsi"] < 60, put_butterfly=m["squeeze"] or (side == "down" and high),
              call_butterfly=side == "mid" and high, straddle=low, strangle=low and side == "mid",
              thrust_call=bool(m.get("thrust")), slide_straddle=ph == "down_slow", fear_call=ph == "choppy" and high, call_backspread=ph == "choppy" and high, iron_fly=ph == "up_slow",
              put_calendar=ph == "down_slow" and high, wide_strangle=ph == "up_fast", squeeze_put=m["squeeze"], month_put_spread=ph == "down_slow")
    return [k for k in OPTIONS if on.get(k) and rr_ok(k)]
def build(name, u, spot, em):
    """Legs [(sign, strike, type)] and wing width in points."""
    I = INDEX[u]; r = lambda x: round(x / I["step"]) * I["step"]; a = r(spot); W = 500 if u == "NIFTY" else 1500
    k = 1 if u == "NIFTY" else 3
    if name == "expiry_fly": return [(1, a - 200, "pe"), (-1, a, "pe"), (-1, a, "ce"), (1, a + 200, "ce")], 200
    if name in INTRA: return [(1, a, "ce" if em > 0 else "pe")], 0
    if name in ("thrust_call", "fear_call"): return [(1, a, "ce")], 0
    if name == "slide_straddle": return [(1, a, "ce"), (1, a, "pe")], 0
    if name == "wide_strangle": return [(1, a + 500 * k, "ce"), (1, a - 500 * k, "pe")], 0
    if name == "call_backspread": w = 200 * k; return [(-1, a, "ce"), (1, a + w, "ce"), (1, a + w, "ce")], w
    if name == "iron_fly": w = 500 * k; return [(1, a - w, "pe"), (-1, a, "pe"), (-1, a, "ce"), (1, a + w, "ce")], w
    if name == "put_calendar": x = a - 400 * k; return [(-1, x, "pe"), (1, x, "pe", FAR)], 0
    if name == "squeeze_put": w = 200 * k; return [(1, a, "pe"), (-1, a - w, "pe")], w
    if name == "month_put_spread": w = 500 * k; return [(1, a, "pe"), (-1, a - w, "pe")], w
    if name == "gamma_blast": return [(1, a, "ce" if em > 0 else "pe")], 0
    if name == "vix_low_put": return [(1, a, "pe")], 0
    if name == "vix_low_spread": return [(1, a, "pe"), (-1, a - W, "pe")], W
    if name == "breakdown_put": w = W * 2 // 5; return [(1, a, "pe"), (-1, a - w, "pe")], w
    if name == "put_butterfly": return [(1, a, "pe"), (-1, a - W, "pe"), (-1, a - W, "pe"), (1, a - 2 * W, "pe")], W
    if name == "call_butterfly": return [(1, a, "ce"), (-1, a + W, "ce"), (-1, a + W, "ce"), (1, a + 2 * W, "ce")], W
    if name == "straddle": return [(1, a, "ce"), (1, a, "pe")], 0
    if name == "strangle": return [(1, r(spot + .5 * em), "ce"), (1, r(spot - .5 * em), "pe")], 0
    h, l = r(spot + em), r(spot - em); return [(-1, h, "ce"), (1, h + 200, "ce"), (-1, l, "pe"), (1, l - 200, "pe")], 200
