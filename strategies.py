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

# key: rule, stop ATR, trail ATR, max holding days (same numbers as in the test)
RULES = {
 "trend_ema_cross": dict(fn=ema_cross, stop=3.0, trail=3.5, hold=120, name="ट्रेंड शुरू (EMA 20/50)", why="20 दिन का औसत 50 दिन के औसत से ऊपर निकला और भाव 200 दिन के औसत से ऊपर है।"),
 "choch_reversal": dict(fn=choch, stop=2.5, trail=3.0, hold=40, name="गिरावट से पलटाव (CHoCH)", why="छोटी गिरावट के बाद शेयर ने 20 दिन की ऊँचाई तोड़ी।"),
 "pullback_ema20": dict(fn=pullback, stop=2.5, trail=3.0, hold=30, name="तेज़ी में गिरावट पर खरीद", why="तेज़ी वाला शेयर 20 दिन के औसत तक आकर वापस ऊपर बंद हुआ।"),
}
for k, v in RULES.items(): v["test"] = _t[k]
REJECTED = {k: v for k, v in _t.items() if k not in RULES}

def regime(s):
    i = len(s) - 1; c, e50, e200, adx = s.close[i], s.ind["ema50"][i], s.ind["ema200"][i], s.ind["adx"][i]
    if not _ok(e50, e200, adx): return "unknown"
    if c > e50 > e200: return "strong_bull" if adx >= 25 else "bull"
    if c < e50 < e200: return "strong_bear" if adx >= 25 else "bear"
    return "sideways"

# Index options: real NSE/BSE closing prices, chosen on Jan 2024-Jun 2025, checked on Jul 2025-Dec 2026 and on SENSEX.
OPTIONS = {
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
}
INDEX = {"NIFTY": dict(und=13, seg="NSE_FNO", step=50, y="^NSEI", lot=65), "SENSEX": dict(und=51, seg="BSE_FNO", step=100, y="^BSESN", lot=20)}
def vix_rank(s): w = s.close[-250:]; return sum(x <= w[-1] for x in w) / len(w)

def condition(s):
    """Trend side and quietness of the index, as used in the option tests."""
    c, a, b = s.close[-1], s.ind["ema20"][-1], s.ind["ema50"][-1]; w = [x for x in s.ind["bb_width"][-250:] if x == x]
    return dict(side="up" if a > b and c > a else "down" if a < b and c < a else "mid", squeeze=sum(x <= w[-1] for x in w) / len(w) < .2)
def wanted(m):
    """Which option strategies fit today's market."""
    low, high, side = m["vix_rank"] < .4, m["vix_rank"] > .6, m["side"]
    on = dict(vix_low_put=low, vix_low_spread=low, vix_high_condor=high and 40 < m["rsi"] < 60, put_butterfly=m["squeeze"] or (side == "down" and high),
              call_butterfly=side == "mid" and high, straddle=low, strangle=low and side == "mid")
    return [k for k in OPTIONS if on[k]]
def build(name, u, spot, em):
    """Legs [(sign, strike, type)] and wing width in points."""
    I = INDEX[u]; r = lambda x: round(x / I["step"]) * I["step"]; a = r(spot); W = 500 if u == "NIFTY" else 1500
    if name == "vix_low_put": return [(1, a, "pe")], 0
    if name == "vix_low_spread": return [(1, a, "pe"), (-1, a - W, "pe")], W
    if name == "put_butterfly": return [(1, a, "pe"), (-1, a - W, "pe"), (-1, a - W, "pe"), (1, a - 2 * W, "pe")], W
    if name == "call_butterfly": return [(1, a, "ce"), (-1, a + W, "ce"), (-1, a + W, "ce"), (1, a + 2 * W, "ce")], W
    if name == "straddle": return [(1, a, "ce"), (1, a, "pe")], 0
    if name == "strangle": return [(1, r(spot + .5 * em), "ce"), (1, r(spot - .5 * em), "pe")], 0
    h, l = r(spot + em), r(spot - em); return [(-1, h, "ce"), (1, h + 200, "ce"), (-1, l, "pe"), (1, l - 200, "pe")], 200
