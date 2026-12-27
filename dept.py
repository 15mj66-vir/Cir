"""Twenty departments, two hundred checks before a trade (27 Dec 2026, on the owner's order, from the ChatGPT chat he shared: "make every item a tool and put them all into the app as one tool").
Each of the 200 has its number, its value and its word. What the app measured already is taken from the tool that measures it (room, seven, regime, obook, optcheck, premarket, risk), so nothing is worked out twice in two ways; the rest is worked out here from finished candles.
RSI, MACD and Stochastic say much the same thing. So a check never counts by itself: the checks are sorted into families of one kind of information and each family has one word (`families`). Where a source is missing the check says so and stays out; nothing is guessed.
`chart` uses finished candles only and is the same code the test ran on (research/dept_2026-12-27, dept.json). It informs: the chart room decides. Nothing here can send an order."""
import datetime as dt, html, json, math, os, re, threading, time
import numpy as np, requests
import chartx as X, data as D, momo as MO, opt as OP, quant as Q, seven as V7
HERE = os.path.dirname(os.path.abspath(__file__)); _F = os.path.join(HERE, "dept.json"); EV = json.load(open(_F)) if os.path.exists(_F) else None
DEPT = [("Market Environment", "बाज़ार का माहौल सौदे के साथ है या नहीं"), ("Higher Timeframe", "बड़ी दिशा के ख़िलाफ़ सौदे से बचना"), ("Market Structure", "ट्रेंड चल रहा है या बदल रहा है"), ("Price Action", "ख़रीदार और बेचने वाले क्या कर रहे हैं"), ("Trend Analysis", "ट्रेंड की दिशा और ताक़त"), ("Support और Resistance", "भाव कहाँ रुक या पलट सकता है"), ("Supply और Demand", "ख़रीद और बिक्री के इलाके"), ("Liquidity", "stop और order कहाँ जमा हैं"), ("Smart Money Concepts", "बड़े खिलाड़ियों के संभावित इलाके; यह उनके order का सबूत नहीं"), ("Volume", "चाल के पीछे कितने लोग हैं"),
  ("Order Flow", "अभी कौन ज़ोर लगा रहा है; सिर्फ़ असली order book से"), ("Volatility", "चाल कितनी बड़ी है और फैल रही है या सिकुड़ रही है"), ("Technical Indicators", "momentum और entry की पुष्टि"), ("Derivatives और Option Chain", "F&O में कौन कहाँ बैठा है"), ("Sentiment और Positioning", "किस तरह के खिलाड़ी किस तरफ़ हैं"), ("Statistics और Probability", "संख्या में कितना भरोसा"), ("Fundamental और Macro", "अर्थव्यवस्था की बातें"), ("Time और Event", "किस समय और किस घटना से चाल बिगड़ सकती है"), ("Risk और Portfolio", "गलत निकले तो नुकसान कितना"), ("Execution और Trade Management", "सौदा सही तरीक़े से लेना और निकलना")]
NAMES = """Overall Market Direction|Market Regime|Risk-On / Risk-Off|Global Market Sentiment|GIFT NIFTY Direction|Asian Markets|US Markets|India VIX|Market Breadth|Sectoral Rotation
Monthly Trend|Weekly Trend|Daily Trend|4-Hour Trend|1-Hour Trend|Multi-Timeframe Alignment|HTF Swing High|HTF Swing Low|HTF Premium / Discount|HTF Major Supply / Demand
Higher High (HH)|Higher Low (HL)|Lower High (LH)|Lower Low (LL)|Break of Structure (BOS)|Change of Character (CHoCH)|Market Structure Shift (MSS)|Internal Structure|External Structure|Protected High / Low
Candlestick Pattern|Candle Body Strength|Upper / Lower Wick|Closing Price Location|Candle Range|Inside Bar|Outside Bar|Engulfing Pattern|Rejection Candle|Displacement Candle
20 EMA|50 EMA|100 EMA|200 EMA|SMA Alignment|Moving Average Slope|ADX|+DI / -DI|Trend Strength|Trend Exhaustion
Horizontal Support|Horizontal Resistance|Dynamic Support|Dynamic Resistance|Previous Day High (PDH)|Previous Day Low (PDL)|Previous Week High|Previous Week Low|Previous Month High / Low|Opening Range High / Low
Demand Zone|Supply Zone|Fresh Demand Zone|Fresh Supply Zone|Rally Base Rally|Drop Base Drop|Rally Base Drop|Drop Base Rally|Zone Strength|Zone Retest
Buy Side Liquidity (BSL)|Sell Side Liquidity (SSL)|Equal Highs|Equal Lows|Liquidity Sweep|Stop Hunt / Stop Run|Internal Liquidity|External Liquidity|Liquidity Pool|Liquidity Void
Order Block|Breaker Block|Mitigation Block|Fair Value Gap (FVG)|Inverse FVG|Balanced Price Range|Premium Zone|Discount Zone|Equilibrium|Optimal Trade Entry (OTE)
Total Volume|Relative Volume (RVOL)|Volume Spike|Volume Moving Average|Volume Expansion|Volume Contraction|Up / Down Volume|Volume Price Trend|On Balance Volume (OBV)|Volume Breakout Confirmation
Bid-Ask Spread|Bid Quantity|Ask Quantity|Order Book Depth|Market Depth Imbalance|Market Buy / Sell Volume|Aggressive Buyers|Aggressive Sellers|Absorption|Delta और CVD
ATR|Historical Volatility|Implied Volatility|IV Rank|IV Percentile|Bollinger Band Width|Keltner Channel Width|Volatility Expansion|Volatility Contraction|Volatility Skew
RSI|MACD|Stochastic RSI|Stochastic Oscillator|CCI|Williams %R|Supertrend|VWAP|Ichimoku Cloud|Parabolic SAR
Open Interest (OI)|Change in OI|Call OI Distribution|Put OI Distribution|Put-Call Ratio (PCR)|Max Pain|Option Chain Volume|Option Greeks|IV और IV Change|Futures Basis
Retail Sentiment|Institutional Sentiment|FII Index Futures|DII Activity|FII Cash Market|Client Long / Short Ratio|India VIX Sentiment|Put-Call Sentiment|Long Buildup|Short Buildup
Historical Win Rate|Expected Value (EV)|Risk-Reward Ratio|Probability of Profit|Standard Deviation|Correlation|Regression|Z-Score|Monte Carlo Simulation|Maximum Drawdown
Interest Rate|RBI Policy|Inflation / CPI|WPI Inflation|GDP Growth|USD/INR|US Dollar Index (DXY)|Crude Oil|Bond Yield|Corporate Earnings
Market Opening Behaviour|Opening Range Breakout (ORB)|First 15-Minute Range|First Hour High / Low|Previous Session Closing|Intraday Session Behaviour|Economic Calendar|RBI / Fed Schedule|Results और Expiry|Gann Time Cycles
Capital Allocation|Position Sizing|Stop Loss Calculation|Maximum Risk Per Trade|Daily Loss Limit|Portfolio Exposure|Sector Concentration|Correlation Risk|Hedge Effectiveness|Gap / Slippage Risk
Entry Price|Entry Confirmation|Order Type|Bid-Ask Execution Quality|Brokerage और Charges|Slippage Estimation|Initial Stop Loss|Trailing Stop Loss|Partial Profit Booking|Exit Confirmation और Journal"""
NAMES = [n for r in NAMES.split("\n") for n in r.split("|")]
# One kind of information, one word. A check that is in no family gives its value and has no side.
FAM = dict(mk=("पूरा बाज़ार", {1, 2, 8, 9, 10, 147}), gl=("दुनिया और रुपया", {3, 4, 5, 6, 7, 166, 167, 168, 169}), tr=("ट्रेंड और ढाँचा", {*range(11, 17), *range(21, 31), *range(41, 47), 48, 127, 129, 130, 157}), lo=("भाव की जगह", {17, 18, 20, *range(51, 71), 81, 82, 83, 84, 85, 86, 90}), lq=("Liquidity", {75, 76}), pa=("Candle", set(range(31, 41))), vo=("Volume", {97, 98, 99, 100}), of=("Order book", {105, 106, 107, 108, 109, 110}), mo=("Momentum", {121, 122, 123, 124, 125, 126, 128}), oi=("F&O", {132, 135, 149, 150}), wh=("बड़े खिलाड़ी", {142, 143, 144, 145}))
OF = {k: f for f, (_, S) in FAM.items() for k in S}
TIER1 = ((13, "बड़ा ट्रेंड", (11, 12, 13)), (21, "ढाँचा", (21, 22, 23, 24)), (25, "BOS / CHoCH", (25, 26)), (51, "Support / Resistance", (51, 52)), (71, "Liquidity", (71, 72)), (92, "Volume", (91, 92)), (111, "Volatility", (111, 112)), (192, "Entry की पुष्टि", (192,)), (183, "Stop loss", (183,)), (182, "कितनी मात्रा", (182,)), (153, "Risk-Reward", (153,)), (195, "सौदे का खर्च", (195,)))
sg = lambda x, a=0.: 1 if x > a else -1 if x < -a else 0
rs = lambda x: f"₹{x:,.2f}" if abs(x) < 1000 else f"₹{x:,.0f}"
class Sheet(dict):
    """{number: (word -1, 0, 1; what is seen; ok, na)}"""
    def put(self, k, w, v=0): self[k] = (int(v), w, "ok")
    def na(self, k, w): self[k] = (0, w, "na")
    def few(self, ks, w):
        for k in ks: self.setdefault(k, (0, w, "na"))
# ---------- what is worked out from candles ----------
def pack(o, h, l, c, v, key):
    """Candles put together where key changes."""
    a = np.r_[0, np.where(np.asarray(key[1:]) != np.asarray(key[:-1]))[0] + 1]; b = np.r_[a[1:], len(c)]; return o[a], np.array([h[i:j].max() for i, j in zip(a, b)]), np.array([l[i:j].min() for i, j in zip(a, b)]), c[b - 1], np.array([v[i:j].sum() for i, j in zip(a, b)])
def gaps(h, l, c, k=60):
    """Fair value gaps of the last k candles: [side, low, high, candle, state]; state 0 open, 1 filled, 2 closed through (inverse)."""
    R = []; n = len(c)
    for t in range(max(2, n - k), n):
        for s, a, b in ((1, h[t - 2], l[t]), (-1, h[t], l[t - 2])):
            if b > a: q = slice(t + 1, n); R.append([s, float(a), float(b), t, 2 if ((c[q] < a).any() if s > 0 else (c[q] > b).any()) else 1 if ((l[q] <= a).any() if s > 0 else (h[q] >= b).any()) else 0])
    return R
def bases(o, h, l, c, a, k=160):
    """Rally or drop, a rest of one to five small candles, rally or drop. [pattern, low, high, last candle of the base, strength of the way out in ATR, untouched since]; a base the price has closed through is dropped."""
    R = []; n = len(c); t = max(6, n - k)
    while t < n - 3:
        m = 0
        while m < 5 and t + m < n - 3 and abs(c[t + m] - o[t + m]) < .5 * a[t - 1] and h[t + m] - l[t + m] < 1.1 * a[t - 1]: m += 1
        if m:
            e = t + m - 1; i, x = c[t - 1] - c[t - 4], c[e + 3] - c[e]
            if abs(i) > 1.2 * a[t - 1] and abs(x) > 1.5 * a[t - 1]:
                lo, hi, s = float(l[t:e + 1].min()), float(h[t:e + 1].max()), 1 if x > 0 else -1; q = slice(e + 4, n)
                if not ((c[q] < lo).any() if s > 0 else (c[q] > hi).any()): R.append([("R" if i > 0 else "D") + "B" + ("R" if s > 0 else "D"), lo, hi, e, float(abs(x) / a[t - 1]), not ((l[q] <= hi).any() if s > 0 else (h[q] >= lo).any())])
            t = e + 1
        else: t += 1
    return R
def blocks(E, o, h, l, c):
    """Order blocks: the last candle against the move before a break. [side, low, high, candle, state]; 0 untouched, 1 touched and held (mitigation), 2 closed through (breaker)."""
    R = []; n = len(c)
    for e in E[-8:]:
        s, i = e["s"], e["i"]; j = next((j for j in range(i, max(e["f"], i - 30) - 1, -1) if (c[j] - o[j]) * s < 0), None)
        if j is None or any(r[3] == j for r in R): continue
        lo, hi = float(l[j]), float(h[j]); q = slice(i + 1, n); R.append([s, lo, hi, j, 2 if ((c[q] < lo).any() if s > 0 else (c[q] > hi).any()) else 1 if ((l[q] <= hi).any() if s > 0 else (h[q] >= lo).any()) else 0])
    return R
def candle(o, h, l, c, a):
    """The name of the last candle and its side."""
    O, H, L, C = (float(q[-1]) for q in (o, h, l, c)); r = max(H - L, 1e-9); b = abs(C - O); up, dn = H - max(O, C), min(O, C) - L
    if b < .1 * r: return "Doji: दोनों बराबर", 0
    if dn > 2 * b and up < .35 * r and b < .4 * r: return ("Hammer" if C > O else "Hammer जैसी") + ": नीचे से वापस उठी", 1
    if up > 2 * b and dn < .35 * r and b < .4 * r: return "Shooting star: ऊपर से वापस गिरी", -1
    if b > .85 * r and b > .8 * a: return ("Marubozu ऊपर" if C > O else "Marubozu नीचे") + ": पूरी candle एक तरफ़", 1 if C > O else -1
    if len(c) > 3:
        x = [float(c[-3] - o[-3]), float(c[-2] - o[-2]), C - O]
        if abs(x[0]) > .6 * a and abs(x[1]) < .3 * a and x[2] * x[0] < 0 and abs(x[2]) > .5 * abs(x[0]): return ("Morning star" if C > O else "Evening star") + ": तीन candle का पलटाव", 1 if C > O else -1
        if all(q > .3 * a for q in x): return "Three white soldiers: लगातार तीन मज़बूत", 1
        if all(q < -.3 * a for q in x): return "Three black crows: लगातार तीन कमज़ोर", -1
    return "कोई ख़ास आकृति नहीं", 0
def psar(h, l, a0=.02, top=.2):
    up, s, e, f = True, float(l[0]), float(h[0]), a0
    for i in range(1, len(h)):
        s += f * (e - s)
        if up:
            s = min(s, l[i - 1], l[max(0, i - 2)])
            if l[i] < s: up, s, e, f = False, e, float(l[i]), a0
            elif h[i] > e: e = float(h[i]); f = min(top, f + a0)
        else:
            s = max(s, h[i - 1], h[max(0, i - 2)])
            if h[i] > s: up, s, e, f = True, e, float(h[i]), a0
            elif l[i] < e: e = float(l[i]); f = min(top, f + a0)
    return s, 1 if up else -1
def trend(c):
    """1, 0, -1 of one time frame: price against its averages of 10 and 30 candles (fewer when there are fewer)."""
    if len(c) < 8: return None
    a, b = Q.ema(c, min(10, len(c) // 2))[-1], Q.ema(c, min(30, max(4, len(c) - 2)))[-1]; return 1 if c[-1] > a > b else -1 if c[-1] < a < b else 0
def paths(c, up, dn, days=20, n=3000, seed=7):
    """Monte Carlo: the last 250 daily moves of this very name drawn again and again. Share of runs that reach up first, dn first, and neither within `days`; moves are per cent of the price, up > 0 > dn."""
    r = np.diff(np.log(c[-251:])); r = r - r.mean(); g = np.random.default_rng(seed); P = np.exp(np.cumsum(g.choice(r, (n, days)), 1)) - 1; A, B = P >= up, P <= dn; i = np.where(A.any(1), A.argmax(1), days); j = np.where(B.any(1), B.argmax(1), days); return float((i < j).mean()), float((j < i).mean()), float((i == j).mean())
def chart(o, h, l, c, v, days, x, S=None):
    """Every check that finished daily candles alone can answer. x: the chart room's own values of the same candles (room.facts), so that no value has two versions."""
    S = Sheet() if S is None else S; n = len(c); f = Q.features(o, h, l, c, np.maximum(v, 1)); a = f["atr"]; at, px = float(a[-1]), float(c[-1]); W = X.swings(h, l, a); L, E, tr = X.structure(W, c); near = lambda z, k=.5: z[0] - k * at <= px <= z[1] + k * at; zn = lambda z: f"{rs(z[0])} से {rs(z[1])}"; up = lambda b: "ऊपर" if b > 0 else "नीचे"; vol = x["vol"]; ago = lambda i: f"{n - 1 - i} दिन पहले" if i < n - 1 else "आख़िरी candle में"
    # 2 larger time frames
    mk = [d.year * 12 + d.month for d in days]; wk = [d.toordinal() - d.weekday() for d in days]; M = pack(o, h, l, c, v, mk); K = pack(o, h, l, c, v, wk); w1 = {1: "ऊपर", -1: "नीचे", 0: "साफ़ नहीं"}; T = {}
    for k, b, nm in ((11, M, "महीने"), (12, K, "हफ़्ते"), (13, (o, h, l, c, v), "दिन")):
        t = trend(b[3])
        if t is None: S.na(k, f"{nm} की candle कम हैं")
        else: T[k] = t; S.put(k, f"{nm} के चार्ट पर ट्रेंड {w1[t]}", t)
    ka = Q.wilder(Q.true_range(*K[1:4]), 14); KW = X.swings(K[1], K[2], ka) if len(K[3]) > 25 else []; KH, KL = [q[1] for q in KW if q[2] > 0], [q[1] for q in KW if q[2] < 0]
    if KH: S.put(17, f"हफ़्ते का आख़िरी बड़ा शिखर {rs(KH[-1])}, भाव उसके {up(px - KH[-1])}", 1 if px > KH[-1] else 0)
    else: S.na(17, "हफ़्ते के चार्ट पर पक्का शिखर नहीं बना")
    if KL: S.put(18, f"हफ़्ते का आख़िरी बड़ा तला {rs(KL[-1])}, भाव उसके {up(px - KL[-1])}", -1 if px < KL[-1] else 0)
    else: S.na(18, "हफ़्ते के चार्ट पर पक्का तला नहीं बना")
    y = float(h[-130:].max()), float(l[-130:].min()); p = (px - y[1]) / max(y[0] - y[1], 1e-9); S.put(19, f"6 महीने के दायरे ({rs(y[1])} से {rs(y[0])}) में {100 * p:.0f}% ऊँचाई पर: " + ("महँगा आधा (premium)" if p > .5 else "सस्ता आधा (discount)"))
    if len(K[3]) > 30:
        Z = X.zones(*K[:4], ka); q = next((z for z in Z if near((z["lo"], z["hi"]))), None); S.put(20, "हफ़्ते के चार्ट पर " + (f"{'demand' if q['s'] > 0 else 'supply'} {zn((q['lo'], q['hi']))} के पास" if q else ("; ".join(f"{'demand' if z['s'] > 0 else 'supply'} {zn((z['lo'], z['hi']))}" for z in Z[:3]) or "कोई बचा हुआ इलाका नहीं")), q["s"] if q else 0)
    else: S.na(20, "हफ़्ते की candle कम हैं")
    # 3 structure
    HI, LO = [q for q in L if q["s"] > 0], [q for q in L if q["s"] < 0]
    for k, q, nm, s in ((21, HI, "HH", 1), (22, LO, "HL", 1), (23, HI, "LH", -1), (24, LO, "LL", -1)):
        if q: hit = q[-1]["n"] == nm; S.put(k, (f"हाँ, {rs(q[-1]['p'])}, {ago(q[-1]['i'])}" if hit else f"अभी नहीं; आख़िरी मोड़ {q[-1]['n']}"), s if hit else 0)
        else: S.na(k, "मोड़ अभी नहीं बने")
    for k, nm in ((25, "BOS"), (26, "CHoCH")):
        e = next((e for e in reversed(E) if e["n"] == nm), None); S.put(k, f"{up(e['s'])}, {rs(e['p'])}, {ago(e['i'])}" + ("" if e is E[-1] and n - 1 - e["i"] <= 20 else "; पुराना, गिना नहीं") if e else "इस चार्ट में नहीं", e["s"] if e and e is E[-1] and n - 1 - e["i"] <= 20 else 0)
    e = next((e for e in reversed(E) if e["n"] == "CHoCH" and abs(c[e["i"]] - o[e["i"]]) > a[e["i"] - 1]), None); S.put(27, f"बड़ी candle के साथ {up(e['s'])} पलटा, {ago(e['i'])}" if e else "तेज़ candle के साथ ढाँचा नहीं पलटा", e["s"] if e and n - 1 - e["i"] <= 20 and e["s"] == tr else 0)
    t1, t4 = X.structure(X.swings(h, l, a, 1.), c)[2], X.structure(X.swings(h, l, a, 4.), c)[2]; S.put(28, f"छोटे मोड़ों का ढाँचा {w1[t1]}", t1); S.put(29, f"बड़े मोड़ों का ढाँचा {w1[t4]}", t4)
    b = next((e for e in reversed(E) if e["s"] == tr), None); q = [z for z in W if z[2] == -tr and b and z[0] <= b["i"]]; prot = q[-1][1] if q and tr else None
    if prot: S.put(30, f"{rs(prot)}: इसके {'नीचे' if tr > 0 else 'ऊपर'} बंद हुआ तो ढाँचा टूटेगा", tr if (px - prot) * tr > 0 else -tr)
    else: S.na(30, "ढाँचा साफ़ नहीं")
    # 4 the last candles
    nm, s = candle(o, h, l, c, at); r = max(float(h[-1] - l[-1]), 1e-9); b = float(c[-1] - o[-1]); uw, lw = float(h[-1] - max(o[-1], c[-1])), float(min(o[-1], c[-1]) - l[-1]); S.put(31, nm, s); S.put(32, f"शरीर candle का {100 * abs(b) / r:.0f}%, {abs(b) / at:.1f} ATR, {up(b)}", sg(b / at, .5)); S.put(33, f"ऊपर की बत्ती {100 * uw / r:.0f}%, नीचे की {100 * lw / r:.0f}%", 1 if lw > .5 * r else -1 if uw > .5 * r else 0); S.put(34, f"बंद भाव candle के {100 * x['pos']:.0f}% पर", 1 if x["pos"] > .7 else -1 if x["pos"] < .3 else 0); S.put(35, f"{rs(r)}, आम candle की {r / a[-2]:.1f} गुना")
    ins, out = h[-1] <= h[-2] and l[-1] >= l[-2], h[-1] > h[-2] and l[-1] < l[-2]; S.put(36, f"हाँ: {rs(h[-2])} के ऊपर या {rs(l[-2])} के नीचे चाल खुलेगी" if ins else "नहीं"); S.put(37, f"हाँ, {up(b)} बंद हुई" if out else "नहीं", sg(b) if out else 0); pb = float(c[-2] - o[-2]); en = b * pb < 0 and abs(b) > abs(pb) and max(o[-1], c[-1]) >= max(o[-2], c[-2]) and min(o[-1], c[-1]) <= min(o[-2], c[-2]); S.put(38, f"हाँ, {up(b)} की" if en else "नहीं", sg(b) if en else 0)
    lv = [q["p"] for q in X.levels(W, at, px)[0]] + [q["p"] for q in X.levels(W, at, px)[1]]; at_ = lambda p: next((q for q in lv if abs(q - p) < .5 * at), None); j = 1 if lw > .55 * r and at_(l[-1]) else -1 if uw > .55 * r and at_(h[-1]) else 0; S.put(39, f"{rs(at_(l[-1] if j > 0 else h[-1]))} से भाव लौटाया गया" if j else "किसी जाँचे हुए स्तर से नहीं लौटी", j)
    d = x["sv"]["dp"]; S.put(40, f"{up(d['s'])}, शरीर {d['b']} ATR, {d['ago']} candle पहले" if d else "पिछली 5 candle में नहीं", d["s"] if d else 0)
    # 5 trend
    for k, m in ((41, 20), (42, 50), (43, 100), (44, 200)):
        if n < m: S.na(k, f"{m} candle का इतिहास नहीं"); continue
        e = float(Q.ema(c, m)[-1]); S.put(k, f"{rs(e)}, भाव {abs(px / e - 1) * 100:.1f}% {up(px - e)}", sg(px - e))
    if n >= 200: a1, a2, a3 = (float(c[-m:].mean()) for m in (20, 50, 200)); S.put(45, f"20: {rs(a1)}, 50: {rs(a2)}, 200: {rs(a3)}", 1 if a1 > a2 > a3 else -1 if a1 < a2 < a3 else 0)
    else: S.na(45, "200 दिन का इतिहास नहीं")
    e = f["e50"]; q = float((e[-1] - e[-11]) / at); S.put(46, f"50 का औसत 10 दिन में {q:+.1f} ATR {'चढ़ा' if q > 0 else 'गिरा'}", sg(q, .3)); g = x.get("rg"); S.put(47, f"{x['adx']:.0f}: " + ("मज़बूत ट्रेंड" if x["adx"] > 25 else "कमज़ोर या कोई ट्रेंड नहीं")); S.put(48, f"+DI {x['dip']:.0f}, -DI {x['dim']:.0f}", sg(x["dip"] - x["dim"], 3))
    S.put(49, f"100 में {g['ts']:.0f}") if g else S.na(49, "100 candle का इतिहास नहीं"); q = (px - x["e20"]) / at; S.put(50, f"भाव 20 के औसत से {q:+.1f} ATR दूर, RSI {x['rsi']:.0f}: " + ("ऊपर थकान" if x["ph"] == "exup" else "नीचे थकान" if x["ph"] == "exdn" else "थकान नहीं"))
    # 6 levels
    S.put(51, f"{rs(x['lo'][0])}, {x['dn']:.1f} ATR नीचे" if x["lo"] else "नीचे जाँचा हुआ सहारा नहीं", 1 if x["lo"] and x["dn"] < 1 else 0); S.put(52, f"{rs(x['hi'][0])}, {x['up']:.1f} ATR ऊपर" if x["hi"] else "ऊपर जाँची हुई रुकावट नहीं, रास्ता खुला", -1 if x["hi"] and x["up"] < 1 else 0)
    dy = [(x["e20"], "EMA 20"), (x["e50"], "EMA 50"), (x["e200"], "EMA 200"), (x["supl"], "Supertrend")]; b, t = max((q for q in dy if q[0] <= px), default=None), min((q for q in dy if q[0] > px), default=None); S.put(53, f"{b[1]} {rs(b[0])}" if b else "भाव सब औसतों से नीचे", 1 if b and px - b[0] < at else 0); S.put(54, f"{t[1]} {rs(t[0])}" if t else "भाव सब औसतों से ऊपर", -1 if t and t[0] - px < at else 0)
    S.put(55, f"{rs(h[-1])} (अगले सत्र के लिए)"); S.put(56, f"{rs(l[-1])} (अगले सत्र के लिए)")
    if len(K[3]) > 2: S.put(57, f"{rs(K[1][-2])}, भाव {up(px - K[1][-2])}", 1 if px > K[1][-2] else 0); S.put(58, f"{rs(K[2][-2])}, भाव {up(px - K[2][-2])}", -1 if px < K[2][-2] else 0)
    if len(M[3]) > 2: S.put(59, f"{rs(M[2][-2])} से {rs(M[1][-2])}", 1 if px > M[1][-2] else -1 if px < M[2][-2] else 0)
    # 7 supply and demand
    Z = X.zones(o[-260:], h[-260:], l[-260:], c[-260:], a[-260:])
    for k, k2, s, nm in ((61, 63, 1, "demand"), (62, 64, -1, "supply")):
        q = next((z for z in Z if z["s"] == s), None); S.put(k, zn((q["lo"], q["hi"])) + (": भाव इसके पास" if near((q["lo"], q["hi"])) else "") if q else f"पास में बचा हुआ {nm} नहीं", s if q and near((q["lo"], q["hi"])) else 0); q = next((z for z in Z if z["s"] == s and not z["hit"]), None); S.put(k2, zn((q["lo"], q["hi"])) + ", अभी तक छुआ नहीं गया" if q else f"बिना छुआ {nm} नहीं", s if q and near((q["lo"], q["hi"])) else 0)
    B = bases(o, h, l, c, a); last = B[-1] if B else None
    for k, nm in ((65, "RBR"), (66, "DBD"), (67, "RBD"), (68, "DBR")):
        q = next((b for b in reversed(B) if b[0] == nm), None); S.put(k, f"{zn(q[1:3])}, {ago(q[3])}" + (", ताज़ा" if q[5] else "") if q else "इन दिनों नहीं", (1 if nm[2] == "R" else -1) if q and near(q[1:3]) else 0)
    if last:
        q = min(B, key=lambda b: min(abs(px - b[1]), abs(px - b[2]))); pt = min(60, 20 * q[4]) + 25 * q[5] + 15 * (n - 1 - q[3] < 60); S.put(69, f"सबसे पास वाला {q[0]} {zn(q[1:3])}: 100 में {pt:.0f} (बाहर की चाल {q[4]:.1f} ATR)"); s = 1 if q[0][2] == "R" else -1; tch = int((l[q[3] + 4:] <= q[2]).sum() if s > 0 else (h[q[3] + 4:] >= q[1]).sum()); S.put(70, f"{q[0]} {zn(q[1:3])}: " + (f"{tch} बार छुआ और टिका" if tch else "दोबारा नहीं छुआ"), s if tch and near(q[1:3]) else 0)
    else: S.na(69, "रुककर निकलने वाला इलाका नहीं मिला"); S.na(70, "रुककर निकलने वाला इलाका नहीं मिला")
    # 8 liquidity
    A, G = x["sv"]["up"], x["sv"]["dn"]; pl = lambda g: rs(g[0]) + (f" ({g[1]} बराबर मोड़)" if g[1] > 1 else ""); S.put(71, "ऊपर stop जमा: " + ", ".join(map(pl, A[:2])) if A else "ऊपर अनछुआ शिखर नहीं"); S.put(72, "नीचे stop जमा: " + ", ".join(map(pl, G[:2])) if G else "नीचे अनछुआ तला नहीं")
    for k, q, nm in ((73, A, "शिखर"), (74, G, "तले")): e = next((g for g in q if g[1] > 1), None); S.put(k, f"{rs(e[0])} पर {e[1]} बराबर {nm}" if e else f"बराबर {nm} नहीं")
    q = x["sv"]["sweep"]; S.put(75, f"{rs(q['p'])} के {'नीचे' if q['s'] > 0 else 'ऊपर'} के stop उड़ाकर पलटा, {q['ago']} candle पहले" if q else "पिछली 5 candle में नहीं", q["s"] if q else 0); j = n - 1 - q["ago"] if q else 0; big = bool(q and vol and v[j] > 1.3 * v[max(0, j - 20):j].mean()); S.put(76, ("भारी volume के साथ: असली stop hunt जैसा" if big else "volume आम था, इसलिए पक्का नहीं") if q else "नहीं", q["s"] if big else 0)
    I1, I2 = V7.pools(X.swings(h[-60:], l[-60:], a[-60:], 1.), h[-60:], l[-60:], c[-60:], at); S.put(77, "अंदर के छोटे मोड़: ऊपर " + (rs(I1[0][0]) if I1 else "नहीं") + ", नीचे " + (rs(I2[0][0]) if I2 else "नहीं")); S.put(78, f"60 दिन का बाहरी किनारा: ऊपर {rs(h[-60:].max())}, नीचे {rs(l[-60:].min())}"); q = max(A + G, key=lambda g: g[1], default=None); S.put(79, "सबसे बड़ा जमाव " + pl(q) if q else "कोई जमाव नहीं")
    F = gaps(h, l, c); op = [g for g in F if g[4] == 0]; q = max(op, key=lambda g: g[2] - g[1], default=None); S.put(80, f"सबसे बड़ी ख़ाली जगह {zn(q[1:3])}, {(q[2] - q[1]) / at:.1f} ATR" if q else "60 दिन में कोई ख़ाली जगह बाकी नहीं")
    # 9 smart money concepts
    O = blocks(E, o, h, l, c)
    for k, st, nm in ((81, 0, "अनछुआ order block नहीं"), (82, 2, "टूटा हुआ block नहीं"), (83, 1, "छूकर टिका block नहीं")): q = next((b for b in reversed(O) if b[4] == st), None); s = (-q[0] if st == 2 else q[0]) if q else 0; S.put(k, f"{'ख़रीद' if s > 0 else 'बिक्री'} वाला {zn(q[1:3])}" if q else nm, s if q and near(q[1:3]) else 0)
    q = min(op, key=lambda g: min(abs(px - g[1]), abs(px - g[2])), default=None); S.put(84, f"{up(q[0])} वाला {zn(q[1:3])}, {ago(q[3])}" if q else "खुला FVG नहीं", q[0] if q and near(q[1:3]) else 0); q = next((g for g in reversed(F) if g[4] == 2), None); S.put(85, f"{up(-q[0])} की तरफ़ पलटा {zn(q[1:3])}" if q else "नहीं", -q[0] if q and near(q[1:3]) else 0)
    q = next(((max(g[1], b[1]), min(g[2], b[2]), max(g, b, key=lambda y: y[3])[0]) for g in reversed(F) for b in F if g[0] > 0 > b[0] and abs(g[3] - b[3]) < 15 and min(g[2], b[2]) > max(g[1], b[1])), None); S.put(86, zn(q[:2]) if q else "नहीं", q[2] if q and near(q[:2]) else 0)
    if len(W) > 1:
        A2, B2 = W[-2], W[-1]; hi, lo = max(A2[1], B2[1], px), min(A2[1], B2[1], px); s = 1 if B2[2] > 0 else -1; p = (px - lo) / max(hi - lo, 1e-9); S.put(87, ("हाँ" if p > .5 else "नहीं") + f": आख़िरी चाल {rs(lo)} से {rs(hi)} का ऊपरी आधा"); S.put(88, ("हाँ" if p < .5 else "नहीं") + f": निचला आधा, {rs((lo + hi) / 2)} से नीचे"); S.put(89, f"बीच का भाव {rs((lo + hi) / 2)}, भाव {100 * p:.0f}% पर")
        z = (hi - .79 * (hi - lo), hi - .62 * (hi - lo)) if s > 0 else (lo + .62 * (hi - lo), lo + .79 * (hi - lo)); S.put(90, f"62-79% वापसी का इलाका {zn(z)}" + (": भाव इसी में" if z[0] <= px <= z[1] else ""), s if z[0] <= px <= z[1] else 0)
    else: S.few(range(87, 91), "आख़िरी चाल के दो मोड़ नहीं बने")
    # 10 volume
    if vol:
        m20 = float(v[-20:].mean()); r5 = float(v[-5:].mean() / max(v[-25:-5].mean(), 1)); dl = np.diff(c, prepend=c[0]); ob = np.cumsum(np.sign(dl) * v); vp = np.cumsum(np.r_[0, np.diff(c) / c[:-1]] * v); sl = lambda q: float((q[-1] - q[-21]) / max(v[-20:].sum(), 1)); S.put(91, f"{v[-1]:,.0f} शेयर"); S.put(92, f"50 दिन के औसत का {x['vr']:.1f} गुना"); S.put(93, "हाँ, 2 गुना से ज़्यादा" if x["vr"] > 2 else "नहीं"); S.put(94, f"20 दिन का औसत {m20:,.0f}, आज {up(v[-1] - m20)}"); S.put(95, f"5 दिन की मात्रा पहले के 20 दिन की {r5:.1f} गुना: " + ("फैल रही है" if r5 > 1.2 else "फैल नहीं रही")); S.put(96, "मात्रा सूख रही है" if r5 < .8 else "नहीं"); S.put(97, f"20 दिन में चढ़ते दिनों की मात्रा गिरते दिनों की {x['ud']:.1f} गुना", 1 if x["ud"] > 1.3 else -1 if x["ud"] < .77 else 0); q = sl(vp) * 100; S.put(98, f"20 दिन में {up(q)}", sg(q, .15)); q = sl(ob); S.put(99, f"20 दिन में {up(q)}, मात्रा का {100 * abs(q):.0f}%", sg(q, .1))
        q = next(((s, t) for t in range(n - 1, n - 6, -1) for s in (1, -1) if (c[t] > h[t - 20:t].max() if s > 0 else c[t] < l[t - 20:t].min())), None); ok = q and v[q[1]] > 1.5 * v[q[1] - 50:q[1]].mean(); S.put(100, f"{up(q[0])} की 20 दिन वाली टूटन, volume {'के साथ' if ok else 'के बिना'}" if q else "5 दिन में कोई टूटन नहीं", q[0] if ok else 0)
    else: S.few(range(91, 101), "index की अपनी मात्रा नहीं होती")
    # 12 volatility
    S.put(111, f"{rs(at)}, भाव का {100 * at / px:.1f}%"); r1 = np.diff(np.log(c)); S.put(112, f"20 दिन की, सालाना {r1[-20:].std() * 252 ** .5 * 100:.0f}%" + (f"; अपने साल के {100 * g['pc']:.0f}% दिनों से ज़्यादा" if g else "")); bw = 100 * f["sq"]; q = bw[-250:]; q = q[np.isfinite(q)]; S.put(116, f"{bw[-1]:.1f}%, अपने साल में {100 * float((q < bw[-1]).mean()):.0f}वें स्थान पर (100 में)"); kw = 100 * 4 * at / x["e20"]; S.put(117, f"{kw:.1f}%; Bollinger {'इसके अंदर: सिकुड़न' if bw[-1] < kw * .75 else 'इससे बाहर या बराबर'}"); q = float(np.mean(Q.true_range(h, l, c)[-5:]) / a[-20]); S.put(118, f"5 दिन की चाल एक महीने पहले की {q:.1f} गुना: " + ("फैल रही है" if q > 1.2 else "फैल नहीं रही")); S.put(119, "हाँ, चाल सिकुड़ी हुई है" if x["sq"] else "नहीं")
    # 13 indicators
    S.put(121, f"{x['rsi']:.0f}", 1 if x["rsi"] > 55 else -1 if x["rsi"] < 45 else 0); S.put(122, f"histogram {x['macd']:+.2f}, {'बढ़ता' if x['macu'] else 'घटता'}", sg(x["macd"])); q = f["rsi"][-14:]; sr = 100 * (q[-1] - q.min()) / max(q.max() - q.min(), 1e-9); S.put(123, f"{sr:.0f}", 1 if sr > 60 else -1 if sr < 40 else 0); hh, ll = h[-14:].max(), l[-14:].min(); k_ = 100 * (px - ll) / max(hh - ll, 1e-9); S.put(124, f"{k_:.0f}" + (" (बहुत चढ़ा)" if k_ > 80 else " (बहुत गिरा)" if k_ < 20 else ""), 1 if k_ > 60 else -1 if k_ < 40 else 0); tp = (h + l + c) / 3; m = tp[-20:].mean(); cc = float((tp[-1] - m) / max(.015 * abs(tp[-20:] - m).mean(), 1e-9)); S.put(125, f"{cc:+.0f}", sg(cc, 50)); S.put(126, f"{k_ - 100:.0f}", 1 if k_ > 60 else -1 if k_ < 40 else 0); S.put(127, f"{rs(x['supl'])}, भाव {up(x['sup'])}", x["sup"])
    if vol: vw = float((tp[-20:] * v[-20:]).sum() / max(v[-20:].sum(), 1)); S.put(128, f"20 दिन का VWAP {rs(vw)}, भाव {up(px - vw)}", sg(px - vw))
    else: S.na(128, "index की अपनी मात्रा नहीं, इसलिए VWAP नहीं")
    if n >= 80: md = lambda k, e=n: (h[e - k:e].max() + l[e - k:e].min()) / 2; e = n - 26; s1, s2 = (md(9, e) + md(26, e)) / 2, md(52, e); hi, lo = max(s1, s2), min(s1, s2); S.put(129, f"बादल {rs(lo)} से {rs(hi)}, भाव " + ("ऊपर" if px > hi else "नीचे" if px < lo else "अंदर"), 1 if px > hi else -1 if px < lo else 0)
    else: S.na(129, "80 candle का इतिहास नहीं")
    q, s = psar(h, l); S.put(130, f"{rs(q)}, भाव {up(s)}", s)
    # 16 statistics
    R = c[1:] / c[:-1] - 1; sd = float(R[-60:].std()); S.put(155, f"रोज़ की आम चाल {100 * sd:.1f}%, यानी {rs(px * sd)}"); t = np.arange(50.); y = np.log(c[-50:]); b, a0 = np.polyfit(t, y, 1); r2 = float(np.corrcoef(t, y)[0, 1] ** 2); S.put(157, f"50 दिन की सीधी रेखा रोज़ {100 * b:+.2f}%, सफ़ाई (R²) {r2:.2f}", sg(b) if r2 > .4 else 0); z = float((px - c[-20:].mean()) / max(c[-20:].std(), 1e-9)); S.put(158, f"{z:+.1f}: 20 दिन के औसत से इतने मानक विचलन दूर"); y = c[-250:]; S.put(160, f"एक साल में ऊपर से नीचे तक सबसे बड़ी गिरावट {100 * float((1 - y / np.maximum.accumulate(y)).max()):.0f}%, अभी {100 * float(1 - px / y.max()):.0f}% नीचे")
    if W: q = [n - 1 - w[0] for w in W[-6:]]; e = next(((k, d) for d in q for k in (30, 45, 60, 90, 120, 144, 180, 270, 360) if abs(d - k) <= 1), None); S.put(180, (f"एक बड़े मोड़ को आज {e[1]} सत्र हुए (Gann का {e[0]})" if e else "आज कोई Gann गिनती नहीं बैठती") + "। इसका कोई प्रमाण नहीं है, इसलिए गिना नहीं जाता")
    return S, dict(T=T, prot=prot, tr=tr)
# ---------- one word for each kind of information ----------
def families(S, d=1):
    """[{k, n, v, a, b, m}]: v the family's word for side d, a and b its checks for and against, m how many could be read. A side needs more than a third of the speaking checks' surplus."""
    R = []
    for k, (n, K) in FAM.items():
        L = [S[i][0] * d for i in K if i in S and S[i][2] == "ok"]; a, b = sum(q > 0 for q in L), sum(q < 0 for q in L); R.append(dict(k=k, n=n, a=a, b=b, m=len(L), v=0 if a + b == 0 else 1 if (a - b) / (a + b) > .33 else -1 if (b - a) / (a + b) > .33 else 0))
    return R
# ---------- slow official numbers ----------
class Macro:
    """RBI's own front page, the statistics ministry's service and the World Bank; read twice a day, the last good answer is kept with its date."""
    URL = "https://api.mospi.gov.in/api/"
    def __init__(self, s): self.s = s; self.v = s.get("dept_macro") or {}; self.at = 0; self.err = {}
    @staticmethod
    def rbi(t):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", t, flags=re.S))); g = lambda p: (lambda m: float(m[1]) if m else None)(re.search(p + r"\s*:?\s*([\d.]+)\s*%", t)); y = dt.date.today().year; B = [(int(b), float(q)) for b, q in re.findall(r"[\d.]+% GS (\d{4}) ?: ?([\d.]+)%", t)]; ten = min(B, key=lambda z: abs(z[0] - y - 10), default=None)
        r = dict(repo=g("Repo Rate"), sdf=g("Standing Deposit Facility Rate"), msf=g("Marginal Standing Facility Rate"), crr=g("CRR"), gs=ten and ten[1], gsy=ten and ten[0])
        if not r["repo"] or not 2 < r["repo"] < 15: raise ValueError("RBI का पन्ना पढ़ा नहीं गया")
        return r
    def get(self, u, **k): r = requests.get(u, params=k, headers=D.H, timeout=20); r.raise_for_status(); return r
    def pull(self):
        n = D.now()
        def cpi(): q = self.get(self.URL + "cpi/getCPIData", base_year=2024, level="Group", series="Current", state_code=1, sector_code=3, division_code=0, limit=12).json()["data"]; q = [z for z in q if z.get("inflation")]; return dict(v=float(q[0]["inflation"]), p=float(q[1]["inflation"]), m=f"{q[0]['month']} {q[0]['year']}")
        def wpi():
            f = lambda y, m: (lambda z: float(z[0]["index_value"]) if z and "wholesale" in str(z[0].get("major_group")).lower() else None)(self.get(self.URL + "wpi/getWpiRecords", base_year="2022-23", year=y, month_code=m, limit=1).json().get("data"))
            for k in range(1, 5):
                y, m = (n.year, n.month - k) if n.month > k else (n.year - 1, n.month - k + 12); a = f(y, m)
                if a: b = f(y - 1, m); return dict(v=round(100 * (a / b - 1), 2), m=f"{dt.date(y, m, 1):%B} {y}")
            raise ValueError("WPI नहीं मिला")
        def gdp(): q = next(z for z in self.get("https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG", format="json", per_page=5).json()[1] if z["value"] is not None); return dict(v=round(float(q["value"]), 1), m=q["date"])
        def rbi():
            r = self.rbi(self.get("https://www.rbi.org.in/").text); o = self.v.get("rbi") or {}; r["was"] = o.get("repo") if o.get("repo") and o["repo"] != r["repo"] else o.get("was"); return r
        for k, f in (("rbi", rbi), ("cpi", cpi), ("wpi", wpi), ("gdp", gdp)):
            try: self.v[k] = dict(f(), at=time.time()); self.err.pop(k, None)
            except Exception as e: self.err[k] = type(e).__name__
        self.at = time.time(); self.s.set("dept_macro", self.v)
# Decision days: RBI press release 2025-2026/2306 (23 Mar 2026), Federal Reserve press release of 12 Nov 2026. RBI writes its next year's list in March.
MEET = [(dt.date(2027, 2, 5), "RBI")] + [(dt.date(2027, m, d), "Fed") for m, d in ((1, 27), (3, 17), (4, 28), (6, 9), (7, 28), (9, 15), (11, 17))]
PIPE = ("बाज़ार का माहौल", "बड़ी दिशा", "ढाँचा", "Liquidity और Order Flow", "Setup", "Probability", "Risk", "Execution", "आख़िरी मंज़ूरी")
class Grand:
    """All two hundred for one name and one side."""
    def __init__(self, E): self.E = E; self.mac = Macro(E.s); self.c, self.ix = {}, {}; self.lock = threading.Lock(); self.err = None
    def run(self):
        """Twice a day the official numbers; the candles of the four indices are laid ready, so that a trade never waits for them."""
        time.sleep(90)
        while True:
            try:
                if time.time() - self.mac.at > (1800 if self.mac.err else 43200): self.mac.pull()
                for s in X.IDX: self.daily(s); self.E.room.read(s)
            except Exception as e: self.err = f"run: {type(e).__name__}: {e}"[:160]
            time.sleep(1200)
    def daily(self, s, quick=False):
        """Finished daily candles with their dates, from the same source as the chart room. None: not at hand and not to be fetched now."""
        E = self.E
        if s in E.H.names: k, *b = E.H.bars(s); return [E.H.days[i] for i in k][-430:], [q[-430:] for q in b]
        u = D.last_done(); k = self.ix.get(s)
        if k and k[0] == u: return k[1]
        if quick or s not in X.IDX: return None
        z = D.daily(X.IDX[s], "2y"); i = [j for j, q in enumerate(z[0]) if q <= u][-430:]; r = [z[0][j] for j in i], [np.asarray(q, float)[i] for q in z[1:6]]; self.ix[s] = (u, r); return r
    def report(self, s, d=1, quick=False, m=None):
        """quick: nothing is fetched from outside, for the moment of a trade. m: the chart room's meeting, when it has just been held."""
        E = self.E; d = d or 1; z = self.daily(s, quick)
        if not z: return None
        days, B = z; x = m["x"] if m and m.get("k") != "day" else (E.room.c.get((s, "D")) or (0, 0, None))[2] if quick and s in X.IDX else E.room.read(s)
        if not x or len(B[3]) < 60: return None
        S, k = chart(*B, days, x); m = m or (None if quick else E.room.meet(s, d, None, "200 जाँच"))
        for f in (self.market, self.inside, self.larger, self.book, self.option, self.crowd, self.stats, self.macro, self.when, self.money, self.deal):
            try: f(S, s, d, x, m, B, days, k, quick)
            except Exception as e: self.err = f"{f.__name__}: {type(e).__name__}: {e}"[:160]
        S.few(range(1, 201), "स्रोत से जवाब नहीं आया")
        return self.sum(S, s, d, m, x)
    # ---------- the departments that need more than the chart ----------
    def market(self, S, s, d, x, m, B, days, k, quick):
        """Department 01 is envir.py's: its ten agents have read the market already, here their words are only laid out."""
        v = getattr(self.E, "env", None); r = v and v.r
        if not r or time.time() - r["at"] > 5 * 3600: return S.few(range(1, 11), "बाज़ार के वातावरण का विभाग अभी पढ़ रहा है")
        for i, a in enumerate(("di", "rg", "ro", "gl", "gf", "az", "us", "vx", "bw", "se"), 1):
            z = r["R"].get(a)
            if not z: S.na(i, "वातावरण विभाग को यह नहीं मिला"); continue
            q = z["x"]["dir"] if a == "rg" and z["x"]["st"] == "T" else 0 if z["sc"] is None else sg(z["sc"], .2); S.put(i, "; ".join(z["w"][:2]), q)
    def inside(self, S, s, d, x, m, B, days, k, quick):
        """What needs candles inside the day: 1 and 4 hours, the opening range, the first hour, the parts of the session."""
        E = self.E; px = float(B[3][-1]); q = E.Q.c.get(X.IDX.get(s) or s + ".NS"); lv = q["p"] if q and D.nse_open() and time.time() - q["at"] < 900 else None; dy = float(B[1][-1]), float(B[2][-1]); w = "live भाव"
        S.put(175, f"पिछला बंद {rs(px)}" + (f", अभी {rs(lv)} ({100 * (lv / px - 1):+.2f}%)" if lv else ""))
        if lv: S.put(55, f"{rs(dy[0])}, {w} {'ऊपर' if lv > dy[0] else 'नीचे'}", 1 if lv > dy[0] else 0); S.put(56, f"{rs(dy[1])}, {w} {'ऊपर' if lv > dy[1] else 'नीचे'}", -1 if lv < dy[1] else 0)
        ks = (14, 15, 60, 171, 172, 173, 174, 176)
        def get(tf): c = E.chartx.c.get((s, tf)); return c[1] if quick and c and time.time() - c[0] < 900 else None if quick else E.chartx.get(s, tf)
        try: h1, m5 = get("60"), get("5")
        except Exception: h1 = m5 = None
        if h1:
            b = h1["bars"]; b = b[:-1] if D.nse_open() else b; A = [np.array([r[i] for r in b], float) for i in range(1, 6)]; T = [r[0] for r in b]; t = trend(A[3]); S.put(15, f"1 घंटे के चार्ट पर ट्रेंड {dict([(1, 'ऊपर'), (-1, 'नीचे'), (0, 'साफ़ नहीं')])[t]}", t); k["T"][15] = t; F = pack(*A, [(q + 19800) // 86400 * 10 + (((q + 19800) % 86400) // 60 - 555) // 240 for q in T]); t = trend(F[3])
            if t is not None: S.put(14, f"4 घंटे के चार्ट पर ट्रेंड {dict([(1, 'ऊपर'), (-1, 'नीचे'), (0, 'साफ़ नहीं')])[t]}", t); k["T"][14] = t
        T = k["T"]; a, b = sum(v > 0 for v in T.values()), sum(v < 0 for v in T.values()); S.put(16, f"{len(T)} समय-सीमा में {a} ऊपर, {b} नीचे", 1 if a >= .8 * len(T) else -1 if b >= .8 * len(T) else 0)
        if m5:
            D5 = {}
            for r in m5["bars"]: D5.setdefault((r[0] + 19800) // 86400, []).append(r)
            L = D5[max(D5)]; mn = lambda r: ((r[0] + 19800) % 86400) // 60 - 555; day = dt.date.fromordinal(int(max(D5)) + 719163); tg = "आज" if day == D.now().date() else f"{day:%d-%m} को"; pv = float(B[3][-2]) if day == days[-1] else px; f15, f30, f60 = ([r for r in L if mn(r) < z] for z in (15, 30, 60)); hl = lambda q: (max(r[2] for r in q), min(r[3] for r in q)); cl = L[-1][4]
            if f15: g = 100 * (L[0][1] / pv - 1); z = 100 * (f15[-1][4] / L[0][1] - 1); S.put(171, f"{tg} {g:+.2f}% के फ़र्क से खुला, पहले 15 मिनट {z:+.2f}%: " + ("gap की तरफ़ बढ़ा" if g * z > 0 else "gap भरने लगा")); y = hl(f15); S.put(173, f"{tg} {rs(y[1])} से {rs(y[0])}, भाव का {100 * (y[0] - y[1]) / L[0][1]:.2f}%")
            if mn(L[-1]) >= 30: y = hl(f30); S.put(60, f"{tg} पहले 30 मिनट: {rs(y[1])} से {rs(y[0])}", 1 if cl > y[0] else -1 if cl < y[1] else 0); e = next((r for r in L if mn(r) >= 30 and (r[4] > y[0] or r[4] < y[1])), None); S.put(172, f"{tg} {'ऊपर' if e[4] > y[0] else 'नीचे'} टूटा, {(mn(e) + 555) // 60}:{(mn(e) + 555) % 60:02d} पर" + ("; टिका हुआ है" if (e[4] > y[0] and cl > y[0]) or (e[4] < y[1] and cl < y[1]) else "; वापस अंदर आ गया") if e else f"{tg} नहीं टूटा")
            if mn(L[-1]) >= 60: y = hl(f60); S.put(174, f"{tg} {rs(y[1])} से {rs(y[0])}, भाव " + ("ऊपर" if cl > y[0] else "नीचे" if cl < y[1] else "अंदर"))
            P = [(n, [r for r in L if a <= mn(r) < b]) for n, a, b in (("सुबह", 0, 135), ("दोपहर", 135, 285), ("आख़िरी घंटे", 285, 376))]; S.put(176, f"{tg}: " + ", ".join(f"{n} {100 * (q[-1][4] / q[0][1] - 1):+.2f}%" for n, q in P if q))
            v = np.array([r[5] for r in L], float)
            if v.sum() > 0 and s in E.H.names: tp = np.array([(r[2] + r[3] + r[4]) / 3 for r in L]); vw = float((tp * v).sum() / v.sum()); S.put(128, f"{'आज' if tg == 'आज' else day.strftime('%d-%m')} का VWAP {rs(vw)}, भाव {'ऊपर' if cl > vw else 'नीचे'}", sg(cl - vw))
        if s not in E.H.names and S.get(91, (0, "", "na"))[2] == "ok": S.put(91, f"{B[4][-1]:,.0f} (index के शेयरों की मिली-जुली मात्रा, Yahoo की गिनती)")
        S.few(ks, "दिन के अंदर की candle अभी नहीं मँगाई गई" if quick else "दिन के अंदर की candle नहीं मिली")
    def larger(self, S, s, d, x, m, B, days, k, quick):
        """Department 02 is htf.py's, which reads ten years. Its words take the place of the short reading above, which stays only for the test and for the moment before htf has read a name."""
        import htf as HT
        t = getattr(self.E, "htf", None); z = (t.c.get(s) or (0, 0, None))[2] if t and quick else t and t.read(s)
        if not z: return
        v, w = HT.votes(z), HT.words(z)
        for i, a in enumerate(("mo", "wk", "dy", "h4", "h1", "al", "sh", "sl", "pd", "zs"), 11):
            if w.get(a): S.put(i, "; ".join(w[a].split("; ")[:3]), sg(v.get(a) or 0))
    def book(self, S, s, d, x, m, B, days, k, quick):
        import micromath as MM
        E = self.E; r = E.ob.look(s, ask=not quick); st = r["st"]; ks = range(101, 111)
        if st in ("shut", "none", "one"): return S.few(ks, dict(shut="बाज़ार बंद है; असली order book के बिना अंदाज़ा नहीं लगाया जाता", none="order book नहीं मिली", one="सिर्फ़ एक तरफ़ के order हैं (circuit)")[st])
        cr = lambda q: f"₹{q / 1e7:,.2f} करोड़"; S.put(101, f"{r['sp'] / 100:.3f}% ({rs(r['bid'])} / {rs(r['ask'])})"); S.put(102, f"पहले 5 भाव पर {cr(r['b5'])}"); S.put(103, f"पहले 5 भाव पर {cr(r['a5'])}"); S.put(104, f"दोनों तरफ़ मिलाकर {cr(r['b5'] + r['a5'])}")
        if st != "ok": return S.few(ks, "तीन झलक पूरी नहीं हुईं")
        L = [z for z in E.ob.T.looks(E.ob.name(s)[0]) if z["bq"][0] > 0 and z["aq"][0] > 0]; F = MM.flow(L, 3); ab = MM.absorb(F) if F else 0.; S.put(105, f"{100 * r['imb']:+.0f}% {'ख़रीद' if r['imb'] > 0 else 'बिक्री'} की तरफ़", sg(r["imb"], .15)); S.put(106, f"सौदों में {'ख़रीद' if r['delta'] > 0 else 'बिक्री'} का ज़ोर {100 * abs(r['delta']):.0f}%", sg(r["delta"], .15)); S.put(107, "हाँ" if r["delta"] > .2 and r["ofi"] > 0 else "ख़ास नहीं", 1 if r["delta"] > .2 and r["ofi"] > 0 else 0); S.put(108, "हाँ" if r["delta"] < -.2 and r["ofi"] < 0 else "ख़ास नहीं", -1 if r["delta"] < -.2 and r["ofi"] < 0 else 0); S.put(109, "बिक्री सोखी जा रही है" if ab > .2 else "ख़रीद सोखी जा रही है" if ab < -.2 else "नहीं दिखा", sg(ab, .2)); S.put(110, f"पिछली {r['n']} झलक में delta {r['delta']:+.2f}, नए order {r['ofi']:+.2f}", sg(r["delta"] + r["ofi"], .3))
    def option(self, S, s, d, x, m, B, days, k, quick):
        E = self.E; oc = E.oc; f = (oc.F.get("R") or {}).get(s); U = next((z for z in (E.arena.fo or {}).get("F") or [] if z["s"] == s), None); idx = next((q for q in ((E.s.get("pm") or {}).get("options") or {}).get("idx") or [] if q["s"] == s), None); ks = (113, 114, 115, 120, *range(131, 141), 149, 150)
        if U: n = ("नई ख़रीद (long buildup)" if U["oi"] > 0 else "पुरानी बिक्री कटी (short covering)") if U["p"] > 0 else ("नई बिक्री (short buildup)" if U["oi"] > 0 else "पुरानी ख़रीद कटी (long unwinding)"); S.put(132, f"future OI {U['oi']:+.1f}%, भाव {U['p']:+.1f}%: {n}", 0 if abs(U["oi"]) < 1 else sg(U["p"]) if U["oi"] > 0 else 0); S.put(149, f"हाँ, OI {U['oi']:+.1f}%" if U["p"] > 0 and U["oi"] > 1 else "नहीं", 1 if U["p"] > 0 and U["oi"] > 1 else 0); S.put(150, f"हाँ, OI {U['oi']:+.1f}%" if U["p"] < 0 and U["oi"] > 1 else "नहीं", -1 if U["p"] < 0 and U["oi"] > 1 else 0)
        if f:
            v = f["iv"]; n = max((dt.date.fromisoformat(f["e"]) - D.now().date()).days, 1); g = OP.greeks(f["S"], f["S"], n / 365, max(v, .05), d); S.put(113, f"{100 * v:.0f}% सालाना, expiry {dt.date.fromisoformat(f['e']):%d-%m}"); y = oc.V[oc.N.index(s)] if s in oc.N else np.zeros(0); y = y[y > 0]
            if len(y) >= 60: S.put(114, f"100 में {100 * (v - y.min()) / max(float(y.max() - y.min()), 1e-6):.0f} (साल का निचला {100 * y.min():.0f}%, ऊँचा {100 * y.max():.0f}%)"); S.put(115, f"साल के {100 * (oc.rank(s) or 0):.0f}% दिनों से महँगा")
            if len(y) > 1: S.put(139, f"{100 * y[-1]:.1f}%, एक दिन में {100 * (y[-1] - y[-2]):+.1f}")
            S.put(131, f"ATM के 5% के अंदर {f['oi']:,.0f} लॉट"); S.put(133, f"सबसे ज़्यादा {f['cw']:,g} पर" + (f"; कुल CALL OI {f['co'] / f['lot']:,.0f} लॉट" if f.get("co") else "")); S.put(134, f"सबसे ज़्यादा {f['pw']:,g} पर" + (f"; कुल PUT OI {f['po'] / f['lot']:,.0f} लॉट" if f.get("po") else "")); S.put(135, f"{f['pcr']:.2f}", 1 if f["pcr"] > 1.2 else -1 if f["pcr"] < .6 else 0); S.put(136, f"{f['pain']:,g}, भाव से {100 * (f['pain'] / f['S'] - 1):+.1f}%"); S.put(137, f"आसपास के strike में {f['vol']:,.0f} सौदे"); S.put(138, f"ATM {'CALL' if d > 0 else 'PUT'}: Delta {g['delta']:+.2f}, Gamma {g['gamma']:.4f}, Theta {g['theta']:+.2f}, Vega {g['vega']:.2f}, Rho {self.rho(f['S'], n / 365, max(v, .05), d):+.2f}")
            if f.get("sk") is not None: S.put(120, f"5% दूर का PUT, CALL से {100 * f['sk']:+.1f} महँगा" + (": गिरावट का डर" if f["sk"] > .03 else ""))
            if f.get("bs") is not None: S.put(140, f"future भाव से {f['bs']:+.2f}%" + (" (discount)" if f["bs"] < 0 else ""))
        elif idx: S.put(133, f"सबसे ज़्यादा {idx['cw']:,g} पर"); S.put(134, f"सबसे ज़्यादा {idx['pw']:,g} पर"); S.put(135, f"{idx['pcr']:.2f}", 1 if idx["pcr"] > 1.2 else -1 if idx["pcr"] < .6 else 0); S.put(136, f"{idx['pain']:,g}"); S.put(131, f"{idx['oi']:,.0f}"); S.put(113, f"{idx['iv']}%") if idx.get("iv") else None
        S.few(ks, "इसका F&O नहीं है" if not f and not U and not idx and oc.F.get("R") else "SENSEX की F&O BSE पर है; यह बात उसकी मुफ़्त फ़ाइल से नहीं निकाली गई" if s == "SENSEX" else "NSE की शाम वाली F&O फ़ाइल में यह बात नहीं मिली")
    @staticmethod
    def rho(Sp, T, v, cp, r=.06):
        """For one point of the interest rate, at the money."""
        e = ((r - v * v / 2) * T) / (v * T ** .5); N = .5 * (1 + math.erf(cp * e / 2 ** .5)); return cp * Sp * T * math.exp(-r * T) * N / 100
    def crowd(self, S, s, d, x, m, B, days, k, quick):
        E = self.E; P = E.ml.feed.part or []; Z = {}
        if P:
            for w in ("Client", "FII", "Pro", "DII"): a = P[0][1].get(w) or {}; l, q = a.get("Future Index Long", 0), a.get("Future Index Short", 0); Z[w] = (100 * l / (l + q) if l + q else None, l - q)
            t = f"{P[0][0]:%d-%m}"
            if Z["Client"][0] is not None: S.put(141, f"छोटे निवेशक index future में {Z['Client'][0]:.0f}% ख़रीद पर ({t})"); S.put(146, f"{Z['Client'][0] / max(100 - Z['Client'][0], 1):.2f} : 1")
            if Z["FII"][0] is not None: n = Z["FII"][1] + Z["Pro"][1]; S.put(142, f"FII और Pro मिलाकर index future {n:+,.0f} contract ({t})", sg(n, 20000)); S.put(143, f"{Z['FII'][0]:.0f}% ख़रीद पर, net {Z['FII'][1]:+,.0f} ({t})", 1 if Z["FII"][0] > 60 else -1 if Z["FII"][0] < 30 else 0)
        for q in E.desk.fii or []: v = float(str(q.get("netValue") or 0).replace(",", "")); S.put(144 if q["category"].startswith("DII") else 145, f"{v:+,.0f} करोड़ ({q['date']})", sg(v, 1000))
        M = m and m.get("M")
        if M and M["vix"]: v = M["vix"][0]; S.put(147, f"{v:.1f}: " + ("बहुत शांत, लापरवाही का ख़तरा" if v < 11 else "सामान्य" if v < 16 else "बेचैनी" if v < 22 else "डर"), -1 if v >= 22 else 0)
        f = (E.oc.F.get("R") or {}).get("NIFTY")
        if f: S.put(148, f"NIFTY का PCR {f['pcr']:.2f}: " + ("PUT बेचने वाले ज़्यादा, भरोसा" if f["pcr"] > 1.2 else "CALL बेचने वाले ज़्यादा, कमज़ोरी" if f["pcr"] < .7 else "बराबरी"))
        S.few(range(141, 149), "NSE की फ़ाइल अभी नहीं आई")
    def plan(self, x, d):
        r = x["sv"]["rr"]["1" if d > 0 else "-1"]; R = abs(r["e"] - r["st"]); return r, R, r["to"] if r["to"] is not None else r["e"] + 2 * d * R
    def stats(self, S, s, d, x, m, B, days, k, quick):
        import room as RM
        E = self.E; c = B[3]; r, R, to = self.plan(x, d); J = RM.EV["move"]["judge"]["yes" if m and m["ok"] else "no"]
        if d > 0 and s in E.H.names: S.put(151, f"बैठक की ऐसी {'हाँ' if m and m['ok'] else 'ना'} वाले {J['n']:,} पुराने सौदों में {J['win']}% जीते ({RM.EV['years'][1]})"); S.put(152, f"उन सौदों का औसत जोखिम का {J['avg']:+.2f} गुना, खर्च काटकर")
        else: S.na(151, "इस तरह के सौदे का परखा हुआ रिकॉर्ड नहीं"); S.na(152, "इस तरह के सौदे का परखा हुआ रिकॉर्ड नहीं")
        S.put(153, f"1 : {r['r']}" + ("" if r["r"] >= V7.RR else ", आपके 1:2 से कम") if r["r"] is not None else "सामने रुकावट नहीं, रास्ता खुला"); a, b, z = paths(c, (to / r["e"] - 1), (r["st"] / r["e"] - 1)) if d > 0 else (lambda q: (q[1], q[0], q[2]))(paths(c, (r["st"] / r["e"] - 1), (to / r["e"] - 1))); w = "रुकावट" if r["to"] is not None else "2 गुना लक्ष्य"
        S.put(154, f"{w} {rs(to)} पहले {100 * a:.0f}%, stop {rs(r['st'])} पहले {100 * b:.0f}% (बिना किसी बढ़त के, 20 दिन)"); S.put(159, f"3,000 बार इसी की पुरानी चालें फेंटकर: औसत नतीजा जोखिम का {(a * abs(to - r['e']) / R - b) if R else 0:+.2f} गुना (लक्ष्य या stop तक, खर्च से पहले)")
        nf = getattr(E, "nf", None); N = dict(zip(nf["d"], nf["c"])) if nf is not None else {}; import dates as DT; y = [(q, N.get(DT.num(t))) for t, q in zip(days, c)]; y = np.array([q for q in y if q[1]][-121:], float)
        if len(y) > 60 and s != "NIFTY": p = np.diff(np.log(y), axis=0); co = float(np.corrcoef(p.T)[0, 1]); be = float(np.cov(p.T)[0, 1] / p[:, 1].var(ddof=1)); S.put(156, f"NIFTY के साथ 120 दिन में {co:+.2f}, beta {be:.1f}"); S.put(189, f"NIFTY का hedge इसकी रोज़ की चाल का {100 * co * co:.0f}% ही ढकेगा")
        else: S.na(156, "यह ख़ुद NIFTY है" if s == "NIFTY" else "साझा दिन कम हैं"); S.na(189, "यह ख़ुद NIFTY है: hedge पूरा ढकता है" if s == "NIFTY" else "साझा दिन कम हैं")
        g = abs(B[0][1:] / B[3][:-1] - 1)[-250:]; q = float(np.quantile(g, .95)); S.put(190, f"साल के 95% दिनों में gap {100 * q:.1f}% के अंदर, सबसे बड़ा {100 * g.max():.1f}%; stop {100 * R / r['e']:.1f}% दूर" + (": gap stop को लाँघ सकता है" if g.max() > R / r["e"] else ""))
    def macro(self, S, s, d, x, m, B, days, k, quick):
        V = self.mac.v; r, c, w, g = (V.get(q) for q in ("rbi", "cpi", "wpi", "gdp")); W = {q["y"]: q for q in (self.E.s.get("pm") or {}).get("world") or []}; f = lambda y: W.get(y)
        if r: S.put(161, f"RBI का repo {r['repo']:.2f}%" + (f", पहले {r['was']:.2f}% था" if r.get("was") else "")); S.put(162, f"SDF {r['sdf']}%, MSF {r['msf']}%, CRR {r['crr']}%" + (f"; {'सख़्ती' if r['repo'] > r['was'] else 'ढील'} की तरफ़" if r.get("was") else ""))
        if c: S.put(163, f"{c['v']:.2f}% ({c['m']}), उससे पहले {c['p']:.2f}%" + (": RBI की 6% की ऊपरी सीमा से ज़्यादा" if c["v"] > 6 else ""))
        if w: S.put(164, f"{w['v']:.1f}% ({w['m']})")
        if g: S.put(165, f"{g['v']}% (पूरा साल {g['m']}, World Bank)")
        for k_, y, a, n in ((166, "INR=X", .25, "₹{:.2f}"), (167, "DX-Y.NYB", .3, "{:.1f}"), (168, "BZ=F", 1.5, "Brent ${:.1f}")):
            q = f(y)
            if q: S.put(k_, n.format(q["p"]) + f", {q['ch']:+.2f}%" + (" (पुराना भाव)" if q.get("old") else ""), 0 if q.get("old") else -sg(q["ch"], a))
        q = f("^TNX"); t = ([f"भारत {r['gsy']} वाला {r['gs']:.2f}%"] if r and r.get("gs") else []) + ([f"अमेरिका 10 साल {q['p']:.2f}% ({q['ch']:+.1f}%)"] if q else [])
        if t: S.put(169, ", ".join(t), -sg(q["ch"], 1) if q and not q.get("old") else 0)
        E = self.E; ev = E.event(s) if s in E.H.names else None; n = sum("result" in z[1].lower() or "financial" in z[1].lower() for L in (E.ev or {}).values() for z in L); S.put(170, ev or ("पास में नतीजों की तारीख़ नहीं" if s in E.H.names else f"आने वाले दिनों में {n} कंपनियों के नतीजे")); S.few(range(161, 171), "सरकारी स्रोत से अभी नहीं आया")
    def when(self, S, s, d, x, m, B, days, k, quick):
        t = D.now().date(); L = sorted(q for q in MEET if q[0] >= t)[:2]; S.put(178, ", ".join(f"{w} का फ़ैसला {q:%d-%m-%Y} ({(q - t).days} दिन)" for q, w in L) + (": फ़ैसले के दिन पास हैं" if L and (L[0][0] - t).days <= 2 else "")) if L else S.na(178, "अगली तारीख़ें अभी घोषित नहीं हुईं")
        f = (self.E.oc.F.get("R") or {}).get(s); ev = next((q for q in sorted((self.E.ev or {}).get(s, [])) if q[0] >= t), None); h = next((q for q in (t + dt.timedelta(i) for i in range(1, 15)) if q.weekday() < 5 and not D.tday(q)), None); S.put(179, "; ".join(([f"option expiry {dt.date.fromisoformat(f['e']):%d-%m}"] if f else []) + ([f"{ev[0]:%d-%m} को {ev[1][:40]}"] if ev else [])) or "पास में कोई तारीख़ नहीं"); P = (self.E.s.get("pm") or {}).get("events") or {}; q = P.get("res") or []; S.put(177, (f"F&O में नतीजे: {', '.join(q[:5])}" if q else "F&O की किसी कंपनी के नतीजे नहीं") + (f"; बाज़ार की छुट्टी {h:%d-%m}" if h else "") + (f"; {L[0][1]} {L[0][0]:%d-%m}" if L else ""))
    def money(self, S, s, d, x, m, B, days, k, quick):
        import arena as AR, risk as RK, room as RM
        E = self.E; r, R, to = self.plan(x, d); A = E.account(); one = min(AR.ONE, .005 * A["eq"]); n = int(one // max(R * 1.0, 1e-9)); idx = s not in E.H.names; n = min(n, int(RK.PERPOS // r["e"])) if not idx else n; O = [p for b in ("MAIN", "ARENA", "TEN", "TRIO", "WAVE", "MOMO") for p in E.s.pos(b, "OPEN")]; sec = RM.SEC.get(s); same = [p for p in O if sec and RM.SEC.get(p["sym"]) == sec]
        S.put(181, f"मुख्य Paper खाता ₹{A['eq']:,.0f}, लगा हुआ ₹{A['used']:,.0f} ({100 * A['used'] / A['eq']:.0f}%)"); S.put(182, f"{n:,} शेयर तक (₹{n * r['e']:,.0f}); stop लगा तो करीब ₹{n * R:,.0f}" if not idx else f"index का सौदा future या option में: ₹{one:,.0f} के जोखिम पर {n:,} unit"); S.put(183, f"{rs(r['st'])}: ताज़े {'demand के नीचे' if d > 0 else 'supply के ऊपर'}, {R / x['atr']:.1f} ATR, {100 * R / r['e']:.1f}% दूर"); S.put(184, f"₹{one:,.0f} (0.5% और ₹{AR.ONE:,.0f} में जो कम हो)"); S.put(185, f"₹{RK.DAY:,.0f}; आज {A['day']:+,.0f}" + (": सीमा लग चुकी" if A["day"] <= -RK.DAY else "")); S.put(186, f"खुला जोखिम ₹{RK.open_risk(E.open()) + A['optrisk']:,.0f}, सीमा ₹{RK.OPEN:,.0f}; सब टीमों के {len(O)} खुले सौदे")
        S.put(187, f"{sec}: सब टीमों के {len(same)} सौदे इसी समूह में" if sec else "index है" if idx else "समूह पता नहीं"); q = []
        for t in {p["sym"] for p in O if p["sym"] != s and p["sym"] in E.H.names} if s in E.H.names else ():
            i, j = E.H.names.index(s), E.H.names.index(t); z = E.H.X[3][[i, j]][:, -121:]; z = np.diff(np.log(z[:, np.isfinite(z).all(0)]), axis=1)
            if z.shape[1] > 60: q.append((float(np.corrcoef(z)[0, 1]), t))
        S.put(188, f"खुले सौदों में सबसे ज़्यादा मेल {max(q)[1]} से {max(q)[0]:.2f}" if q else "मिलान के लिए खुला सौदा नहीं"); k["n"] = n
    def deal(self, S, s, d, x, m, B, days, k, quick):
        E = self.E; r, R, to = self.plan(x, d); e = r["e"]; f = self.fresh(x, d); idx = s not in E.H.names; tv = float((B[3][-20:] * B[4][-20:]).mean()); q = S.get(101); sp = float(q[1].split("%")[0]) if q and q[2] == "ok" else None
        S.put(191, f"{rs(e)} (आख़िरी पक्का भाव)"); S.put(192, f[1], f[0] * d); S.put(193, "Limit order: भाव तय रहता है" + ("; अभी फ़र्क बड़ा है, Market order न लगाएँ" if sp and sp > .1 else "")); S.put(194, f"फ़र्क {sp:.3f}%: " + ("अच्छा" if sp < .05 else "ठीक" if sp <= .2 else "महँगा") ) if sp is not None else S.na(194, "बाज़ार खुलने पर order book से"); S.put(195, f"आने-जाने में करीब 0.26%, यानी {rs(e * .0026)} प्रति शेयर; जोखिम का {100 * e * .0026 / R:.0f}%" if not idx else "future या option के हिसाब से, सौदा बनाते समय")
        S.put(196, f"रोज़ का कारोबार ₹{tv / 1e7:,.0f} करोड़: " + ("फिसलन कम" if tv > 5e8 else "थोड़ी फिसलन" if tv > 1e8 else "फिसलन ज़्यादा, सावधान") + "; जाँच में हर तरफ़ 0.1% मानी गई") if not idx else S.put(196, "NIFTY, BANKNIFTY और SENSEX में आम तौर पर कम; दूर के strike में ज़्यादा"); S.put(197, rs(r["st"])); S.put(198, f"चलता stop अभी {rs(x['supl'])} (Supertrend); फ़ायदे के साथ खिसकता है, पीछे नहीं लौटता" if x["sup"] == d else f"सौदे की तरफ़ चाल बनने पर Supertrend ({rs(x['supl'])}) पलटेगा, तब तक पहला stop"); S.put(199, f"1 गुना {rs(e + d * R)}, 2 गुना {rs(e + 2 * d * R)}" + (f"; पहली रुकावट {rs(r['to'])}" if r["to"] is not None else "")); S.put(200, (f"निकलें अगर भाव {rs(k['prot'])} के {'नीचे' if d > 0 else 'ऊपर'} बंद हो (ढाँचा टूटना)" if k["prot"] and k["tr"] == d else "निकलें अगर भाव stop पर आए या उलटा CHoCH बने") + "; हर सौदा रिकॉर्ड में अपने आप लिखा जाता है")
    @staticmethod
    def fresh(x, d):
        """Is there a reason to enter now: a new break on this side, a broken squeeze, a raid turned back, or a strong last candle."""
        L = [w for ok, w in ((x["ev"] and x["ev"]["s"] == d and x["ev"]["ago"] <= 3, f"ताज़ा {x['ev']['n'] if x['ev'] else ''}"), (x["brk"] == d, "सिकुड़न टूटी"), (x["sv"]["sweep"] and x["sv"]["sweep"]["s"] == d, "stop उड़ाकर पलटा"), (x["sv"]["dp"] and x["sv"]["dp"]["s"] == d, "तेज़ candle"), ((x["pos"] - .5) * d > .25 and x["body"] * d > .5, "आख़िरी candle मज़बूत")) if ok]; return (1, "हाँ: " + ", ".join(L)) if L else (0, "अभी entry का ताज़ा इशारा नहीं")
    # ---------- the master engine ----------
    def sum(self, S, s, d, m, x):
        F = families(S, d); a, b = sum(f["v"] > 0 for f in F), sum(f["v"] < 0 for f in F); f = {q["k"]: q for q in F}; T = []; big = ", ".join(f"{n} {dict([(1, 'ऊपर'), (-1, 'नीचे'), (0, 'साफ़ नहीं')])[S[i][0]] if S[i][2] == 'ok' else 'नहीं मिला'}" for i, n in ((11, "महीना"), (12, "हफ़्ता"), (13, "दिन"))); sw = " → ".join(x["sw"]) or "मोड़ नहीं बने"; W = {13: big, 21: sw, 25: f"BOS: {S[25][1]}. CHoCH: {S[26][1]}", 51: f"नीचे {S[51][1]}; ऊपर {S[52][1]}", 71: f"{S[71][1]}; {S[72][1]}"}
        for no, n, K in TIER1:
            L = [S[i] for i in K if S[i][2] == "ok"]; T.append(dict(no=no, n=n, ok=bool(L), v=sg(sum(q[0] for q in L)) * d, w=W.get(no, S[no][1])))
        r, R, to = self.plan(x, d); rr = r["r"] is None or r["r"] >= V7.RR; st = lambda v: 1 if v > 0 else -1 if v < 0 else 0; q = lambda k: S[k][2] == "ok"; ob = f["of"]["v"] if f["of"]["m"] else f["lq"]["v"]; fr = self.fresh(x, d); w = lambda k: f"{k['a']} साथ, {k['b']} ख़िलाफ़"; ev = EV and s in self.E.H.names and d > 0
        P = [(f["mk"]["v"], "बाज़ार: " + w(f["mk"])), (st(sum(S[i][0] * d for i in (11, 12, 13))), big + (f"; {S[16][1]}" if q(16) else "")), (x["tr"] * d, sw), (ob, ("Order book: " + w(f["of"])) if f["of"]["m"] else ("हाल में stop नहीं उड़ाए गए" if x["sv"]["sweep"] is None else S[75][1]) + "; order book अभी नहीं"), (fr[0], fr[1]), ((1 if m["ok"] else -1) if m and s in self.E.H.names and d > 0 else 0, S[152][1]), (1 if rr else -1, f"Stop {rs(r['st'])}, Risk-Reward {S[153][1]}"), (0 if not q(194) else -1 if "महँगा" in S[194][1] else 1, S[194][1] if q(194) else "फ़र्क बाज़ार खुलने पर दिखेगा; खर्च " + S[195][1])]
        ok = bool(m and m["ok"]); P.append((1 if ok else -1, ("हाँ" if ok else "ना") + ": " + (m["why"] if m else "चार्ट की बैठक नहीं हो पाई"))); n = sum(z[2] == "ok" for z in S.values())
        return dict(s=s, d=d, at=time.time(), px=x["px"], day=x.get("day"), n=n, na=200 - n, ok=ok, a=a, b=b, F=F, T=T, P=[dict(n=n_, v=int(v), w=w_) for n_, (v, w_) in zip(PIPE, P)], D=[dict(n=n_, g=g, r=[[i, NAMES[i - 1], S[i][1], S[i][0] * d, S[i][2] == "ok", FAM[OF[i]][0] if i in OF else None] for i in range(10 * j + 1, 10 * j + 11)]) for j, (n_, g) in enumerate(DEPT)])
    def stamp(self, p, m=None):
        """A short copy for the trade itself, from what is already at hand. Never holds a trade up."""
        try:
            d = p.get("side") or p.get("dir") or (0 if p.get("legs") else 1)
            if not d: return p
            s = p["sym"]; k = (s, d, str(D.last_done())); c = self.c.get(k)
            if not c or time.time() - c[0] > 900:
                r = self.report(s, d, True, m); c = (time.time(), r and dict(n=r["n"], a=r["a"], b=r["b"], F=[[f["n"], f["v"], f["a"], f["b"]] for f in r["F"] if f["m"]]))
                with self.lock: self.c[k] = c; self.c = dict(list(self.c.items())[-300:])
            a = getattr(self.E, "anl", None); a = a and a.small(s); return dict(p, dept=dict(c[1], anl=a) if a else c[1]) if c[1] else p
        except Exception as e: self.err = f"stamp: {type(e).__name__}: {e}"[:160]; return p
    def view(self, s, d=1): return dict(r=self.report(s, d), ev=EV)
    def health(self): return dict(err=self.err, macro={k: round((time.time() - v["at"]) / 3600, 1) for k, v in self.mac.v.items()}, miss=self.mac.err)
