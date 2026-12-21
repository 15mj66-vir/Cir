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
# One exit for every stock rule: 3 ATR stop, 4.5 ATR trailing, up to 120 sessions. Winners get room, so the average win is at least twice the average loss.
T = M = S = dict(stop=3.0, trail=4.5, hold=120)
MIN_RR = 2.0   # owner's rule: below 1:2 no trade is taken, in any mode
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
_n = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")))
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
INDEX = {"NIFTY": dict(und=13, seg="NSE_FNO", step=50, y="^NSEI", lot=65), "SENSEX": dict(und=51, seg="BSE_FNO", step=100, y="^BSESN", lot=20)}
OPT_RR = {"vix_low_put": 3.28, "vix_low_spread": 3.37, "vix_high_condor": 0.52, "put_butterfly": 2.98, "call_butterfly": 1.3, "straddle": 1.91, "strangle": 3.53, "breakdown_put": 1.81}   # NIFTY 2024-2026, average win / average loss after costs
for k, v in OPTIONS.items(): v["test"]["rr"] = OPT_RR.get(k)
def rr_ok(name): return name == "gamma_blast" or (OPT_RR[name] if name in OPTIONS else RULES[name]["test"]["atr"]["rr"]) >= MIN_RR   # gamma: untested, so its target itself is set at 1:2
def vix_rank(s): w = s.close[-250:]; return sum(x <= w[-1] for x in w) / len(w)

def condition(s):
    """Trend side and quietness of the index, as used in the option tests."""
    c, a, b = s.close[-1], s.ind["ema20"][-1], s.ind["ema50"][-1]; w = [x for x in s.ind["bb_width"][-250:] if x == x]
    return dict(side="up" if a > b and c > a else "down" if a < b and c < a else "mid", squeeze=sum(x <= w[-1] for x in w) / len(w) < .2, breakdown=c < min(s.close[-11:-1]) and c < min(s.low[-11:-1]))
def wanted(m):
    """Which option strategies fit today's market."""
    low, high, side = m["vix_rank"] < .4, m["vix_rank"] > .6, m["side"]
    on = dict(breakdown_put=bool(m.get("breakdown")), vix_low_put=low, vix_low_spread=low, vix_high_condor=high and 40 < m["rsi"] < 60, put_butterfly=m["squeeze"] or (side == "down" and high),
              call_butterfly=side == "mid" and high, straddle=low, strangle=low and side == "mid")
    return [k for k in OPTIONS if on.get(k) and rr_ok(k)]
def build(name, u, spot, em):
    """Legs [(sign, strike, type)] and wing width in points."""
    I = INDEX[u]; r = lambda x: round(x / I["step"]) * I["step"]; a = r(spot); W = 500 if u == "NIFTY" else 1500
    if name == "gamma_blast": return [(1, a, "ce" if em > 0 else "pe")], 0
    if name == "vix_low_put": return [(1, a, "pe")], 0
    if name == "vix_low_spread": return [(1, a, "pe"), (-1, a - W, "pe")], W
    if name == "breakdown_put": w = W * 2 // 5; return [(1, a, "pe"), (-1, a - w, "pe")], w
    if name == "put_butterfly": return [(1, a, "pe"), (-1, a - W, "pe"), (-1, a - W, "pe"), (1, a - 2 * W, "pe")], W
    if name == "call_butterfly": return [(1, a, "ce"), (-1, a + W, "ce"), (-1, a + W, "ce"), (1, a + 2 * W, "ce")], W
    if name == "straddle": return [(1, a, "ce"), (1, a, "pe")], 0
    if name == "strangle": return [(1, r(spot + .5 * em), "ce"), (1, r(spot - .5 * em), "pe")], 0
    h, l = r(spot + em), r(spot - em); return [(-1, h, "ce"), (1, h + 200, "ce"), (-1, l, "pe"), (1, l - 200, "pe")], 200
