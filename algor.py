"""The 135 rows of the owner's list "Greeks-Based Algo Trading: Master Strategy List" (28 Dec 2026), in its own order and numbers. One row, one rule. Kinds: algo (a trade rule, tested), learn (chooses among the others from their record, tested), pair (needs many names at once), link (a team of this app already does it on minute prices), tool (a calculator or guard: it shows a number and cannot trade).
gate returns the side (1 up, -1 down, 0 none) or None for no trade today; z is the state of the day, c the chain."""
import math
import algog as G
SEC = {1: ("Delta", "दिशा"), 2: ("Gamma", "तेज़ी और मोड़"), 3: ("Theta", "समय का घटना"), 4: ("Vega", "Implied Volatility"), 5: ("Rho", "ब्याज दर"), 6: ("कई Greeks साथ", "Greeks का मेल"), 7: ("Greeks और option ढाँचे", "Multi-leg सौदे"), 8: ("Institutional और Quant", "बड़े खिलाड़ियों के तरीके"), 9: ("AI और Autonomous", "सीखने वाली algo")}
def X(t=10, tp=.5, sl=.5, dte=3, flip=False, **k): return dict(t=t, tp=tp, sl=sl, dte=dte, flip=flip, **k)
A = {}
def a(no, sec, n, w, when, gate, st, ex=None, hedge=0, ten="m", kind="algo", **k): A[no] = dict(no=no, sec=sec, n=n, w=w, when=when, gate=gate, st=st, ex=ex or X(), hedge=hedge, ten=ten, kind=kind, **k)
def tool(no, sec, n, w, f, kind="tool", **k): A[no] = dict(no=no, sec=sec, n=n, w=w, when=f, kind=kind, ten="m", **k)
T = lambda z: int(z.tr) or None                                   # with the trend, else nothing
S = lambda x: int(math.copysign(1, x)); on = lambda b: 0 if b else None; HOLD = X(15, None, None, 3); LONG = X(8, .6, .4, 3); DIR = X(10, .8, .5, 3, True); IC = X(20, .5, .6, 3)
TX = "ट्रेंड बदलते ही, "; tr = "भाव 20 और 50 दिन के औसत के एक ही तरफ़ हो"
# 1 Delta
a(1, 1, "Delta Directional Trading", "Delta के आधार पर bullish या bearish position", tr + "; Delta 0.6 वाला CALL या PUT ख़रीदें", lambda z, c: T(z), lambda z, d, c: G.opt(d, -.25), X(10, 1., .4, 3, True))
a(2, 1, "Delta Neutral Strategy", "Net Delta लगभग zero रखना", "हर महीने; Iron Condor बेचें और Delta रोज़ future से zero करें", lambda z, c: 0, lambda z, d, c: G.condor(), IC, "d")
a(3, 1, "Dynamic Delta Hedging", "Price बदलने पर hedge adjust करना", "IV असली हलचल से ऊपर हो; Iron Fly बेचें, रोज़ hedge", lambda z, c: on(z.vrp > 1), lambda z, d, c: G.fly(), IC, "d")
a(4, 1, "Delta Threshold Rebalancing", "Delta सीमा पार होने पर adjustment", "Iron Fly बेचें; Delta 0.15 से बाहर जाए तभी hedge", lambda z, c: on(z.vrp > 1), lambda z, d, c: G.fly(), IC, .15)
a(5, 1, "Delta Band Trading", "निर्धारित Delta range में position", tr + "; Debit spread, net Delta 0.15 से 0.45 के बीच रहे तब तक", lambda z, c: T(z), lambda z, d, c: G.debit(d), X(12, .8, .5, 3, True, band=(.15, .45)))
a(6, 1, "Delta Weighted Position Sizing", "Delta के अनुसार quantity तय करना", tr + "; Delta 0.3 वाला option, मात्रा 0.5 ÷ Delta", lambda z, c: T(z), lambda z, d, c: [(min(3., .5 / max(abs(c.g(c.at(.5 * d), d)["delta"]), .1)), d, .5 * d, 0)], X(8, 1., .4, 3, True))
a(7, 1, "Delta Spread Trading", "अलग-अलग strikes के Delta का उपयोग", tr + "; Delta 0.6 ख़रीदें, Delta 0.3 बेचें", lambda z, c: T(z), lambda z, d, c: G.debit(d, -.25, .52), DIR)
a(8, 1, "Delta Neutral Calendar", "Calendar spread को Delta-neutral बनाना", "हर महीने ATM calendar, Delta रोज़ zero", lambda z, c: 0, lambda z, d, c: G.cal(), IC, "d")
a(9, 1, "Delta Neutral Straddle", "Straddle का directional exposure कम करना", "ATM Straddle ख़रीदें, Delta रोज़ zero", lambda z, c: 0, lambda z, d, c: G.strad(), X(10, .5, .4, 4), "d")
a(10, 1, "Delta Neutral Strangle", "Strangle का directional exposure कम करना", "दोनों तरफ़ Delta 0.25 बेचें, दूर का hedge ख़रीदें", lambda z, c: 0, lambda z, d, c: G.condor(.67, 1.8), IC)
a(11, 1, "Delta Neutral Iron Condor", "सीमित range में neutral position", "ट्रेंड न हो; Delta 0.2 बेचें, Delta 0.08 ख़रीदें", lambda z, c: on(z.tr == 0), lambda z, d, c: G.condor(.84, 1.4), IC)
a(12, 1, "Delta Momentum Strategy", "Delta में बदलाव की गति से signal", "5 दिन में भाव आम से ज़्यादा चला हो (ATM option का Delta तेज़ी से बदला); उसी तरफ़ debit spread", lambda z, c: S(z.m5) if abs(z.m5) > 1 else None, lambda z, d, c: G.debit(d), X(7, .8, .5))
# 2 Gamma
a(13, 2, "Long Gamma Trading", "तेज़ी से बदलते market movement से लाभ की संभावना", "20 दिन का दायरा सिकुड़ा हो; पास की expiry का Straddle ख़रीदें", lambda z, c: on(z.comp > 0), lambda z, d, c: G.strad(), X(5, .6, .4, 1), ten="w")
a(14, 2, "Short Gamma Trading", "कम movement की अपेक्षा पर premium selling", "Net Gamma positive और ट्रेंड न हो; पास की expiry का Iron Fly", lambda z, c: on(z.gex > 0 and z.tr == 0), lambda z, d, c: G.fly(), X(5, .5, .5, 1), ten="w")
a(15, 2, "Gamma Scalping", "Delta hedge को बार-बार adjust करना", "Straddle ख़रीदें, रोज़ Delta zero कर चाल का फ़ायदा निकालें", lambda z, c: on(z.vrp < 1.1), lambda z, d, c: G.strad(), X(12, None, .5, 4), "d")
a(16, 2, "Gamma Neutral Strategy", "Net Gamma को neutral रखना", "पास का Straddle बेचें, दूर का उतना ख़रीदें कि Gamma zero हो", lambda z, c: 0, lambda z, d, c: G.match("gamma"), IC)
a(17, 2, "Gamma Threshold Rebalancing", "Gamma सीमा पार होने पर adjustment", "Iron Fly बेचें; Gamma शुरुआत से 1.6 गुना होते ही बाहर", lambda z, c: on(z.vrp > 1), lambda z, d, c: G.fly(), X(20, .5, .6, 3, gam=1.6))
a(18, 2, "Gamma Weighted Strike Selection", "Gamma के आधार पर strike चुनना", tr + " और दायरा सिकुड़ा हो; एक रुपये में सबसे ज़्यादा Gamma वाली strike", lambda z, c: T(z) if z.comp > 0 else None, lambda z, d, c: G.opt(d, max((0., .3, .6, .9), key=lambda x: c.g(c.at(x * d), d)["gamma"] / max(c.px(c.at(x * d), d), .5) ** .5)), LONG)
a(19, 2, "Gamma Exposure (GEX) Trading", "Aggregate Gamma exposure का विश्लेषण", "GEX positive: Iron Condor; negative: 5 दिन की चाल की तरफ़ debit spread", lambda z, c: 0 if z.gex > .1 else S(z.m5) if z.gex < -.1 and abs(z.m5) > .5 else None, lambda z, d, c: G.debit(d) if d else G.condor(), X(8, .5, .5))
a(20, 2, "Gamma Flip Strategy", "Positive या negative Gamma regime परिवर्तन", "भाव Gamma flip स्तर को पार करे, उसी तरफ़ debit spread", lambda z, c: int(z.cross) or None, lambda z, d, c: G.debit(d), X(6, .8, .5))
a(21, 2, "Gamma Squeeze Detection", "तेज़ Gamma-driven movement की पहचान", "GEX negative और एक दिन की चाल आम से 1.3 गुना; उसी तरफ़ option ख़रीदें", lambda z, c: S(z.m1) if z.gex < 0 and abs(z.m1) > 1.3 else None, lambda z, d, c: G.opt(d, .2), X(4, 1., .4, 1), ten="w")
a(22, 2, "Gamma Blast Strategy", "अचानक Gamma expansion पर signal", "दायरा सिकुड़ा हो और पास की expiry हो; Strangle ख़रीदें। Expiry के दिन का रूप NIFTY-SENSEX की Greeks टीम चलाती है", lambda z, c: on(z.comp > 0), lambda z, d, c: G.strang(.5), X(5, 1., .5, 0), ten="w")
a(23, 2, "Gamma Scalping with Futures", "Futures के जरिए Delta hedge", "Straddle ख़रीदें; Delta 0.2 से बाहर जाए तब future से hedge", lambda z, c: on(z.vrp < 1.1), lambda z, d, c: G.strad(), X(12, None, .5, 4), .2)
a(24, 2, "Gamma-Theta Optimization", "Gamma benefit और Theta cost का संतुलन", "5 दिन की असली हलचल IV से ऊपर: Straddle ख़रीदें; IV 25% ऊपर: Iron Fly बेचें", lambda z, c: 1 if z.rv5 > 1.1 * z.iv else 0 if z.iv > 1.25 * z.rv20 else None, lambda z, d, c: G.strad() if d else G.fly(), X(8, .5, .5), "d", neutral=True)
a(25, 2, "Expiry Gamma Strategy", "Expiry के नजदीक Gamma exposure control", "Iron Condor बेचें, पर expiry से 8 दिन पहले हर हाल में बाहर", lambda z, c: 0, lambda z, d, c: G.condor(), X(25, .5, .6, 8))
# 3 Theta
a(26, 3, "Theta Decay Trading", "Time decay का लाभ लेना", "हर महीने ATM Iron Fly बेचें", lambda z, c: 0, lambda z, d, c: G.fly(), IC)
a(27, 3, "Positive Theta Portfolio", "Net positive Theta बनाना", "Iron Condor और ATM calendar साथ", lambda z, c: 0, lambda z, d, c: G.condor(1., 1.8) + G.cal(), IC)
a(28, 3, "Theta Neutral Strategy", "Net Theta को neutral करना", tr + "; एक option ख़रीदें और उतने दूर वाले बेचें कि Theta zero के पास रहे", lambda z, c: T(z), lambda z, d, c: G.debit(d, 0, min((.3, .5, .8, 1.1), key=lambda x: abs(c.g(c.at(0), d)["theta"] - c.g(c.at(x * d), d)["theta"]))), DIR)
a(29, 3, "Theta Harvesting", "समय के साथ premium decay का उपयोग", "1 sigma बाहर Iron Condor; आधा premium मिलते ही बाहर", lambda z, c: 0, lambda z, d, c: G.condor(1., 1.8), X(25, .5, .7, 3))
a(30, 3, "Theta Acceleration Strategy", "Expiry के पास decay profile का विश्लेषण", "पास की expiry में Iron Condor, आख़िरी दिनों का तेज़ decay", lambda z, c: 0, lambda z, d, c: G.condor(.9, 1.7), X(7, .7, .6, 1), ten="w")
a(31, 3, "Theta-Delta Balanced Trading", "Theta income के साथ Delta risk नियंत्रित करना", tr + "; उसी तरफ़ credit spread", lambda z, c: T(z), lambda z, d, c: G.credit(d), X(15, .6, .6, 3, True))
a(32, 3, "Theta-Gamma Optimization", "Theta और Gamma का संतुलन", "वह Condor जिसमें Gamma के हर अंक पर Theta सबसे ज़्यादा", lambda z, c: on(z.vrp > 1), lambda z, d, c: G.condor(*max(((.6, 1.4), (.9, 1.7), (1.2, 2.)), key=lambda q: (lambda g: -g["theta"] / max(g["gamma"], 1e-9))(c.g(c.at(q[0]), 1)) * c.px(c.at(q[0]), 1))), IC)
a(33, 3, "Theta Spread Trading", "अलग expiries के Theta अंतर का उपयोग", "पास का महीना IV में महँगा; ATM calendar", lambda z, c: on(z.term > 1), lambda z, d, c: G.cal(), IC)
tool(34, 3, "Intraday Theta Strategy", "Intraday time decay का विश्लेषण", "मिनट के भाव पर NIFTY-SENSEX की Greeks टीम (Iron Condor, expiry के दिन) चलाती है", "link", link="theta_side")
a(35, 3, "Weekly Expiry Theta Strategy", "Weekly options में decay exposure", "Weekly Iron Condor, expiry तक", lambda z, c: 0, lambda z, d, c: G.condor(1., 1.6), X(9, None, None, 0), ten="w")
a(36, 3, "Calendar Theta Strategy", "Near और far expiry के decay का अंतर", "दोनों तरफ़ calendar (double calendar)", lambda z, c: 0, lambda z, d, c: G.dcal(), IC)
a(37, 3, "Iron Condor Theta Strategy", "Range-bound market में time decay", "ट्रेंड न हो और IV असली हलचल से ऊपर; Iron Condor", lambda z, c: on(z.tr == 0 and z.vrp > 1.05), lambda z, d, c: G.condor(), IC)
# 4 Vega
a(38, 4, "Long Vega Trading", "IV बढ़ने की अपेक्षा", "IV साल के निचले 20% में; दूर के महीने का Straddle ख़रीदें", lambda z, c: on(z.ivr < .2), lambda z, d, c: G.strad(1), X(15, .4, .25, 3))
a(39, 4, "Short Vega Trading", "IV घटने की अपेक्षा", "IV साल के ऊपरी 30% में; Iron Fly बेचें", lambda z, c: on(z.ivr > .7), lambda z, d, c: G.fly(), IC)
a(40, 4, "Vega Neutral Strategy", "Net Vega को neutral रखना", "पास का Straddle बेचें, दूर का उतना ख़रीदें कि Vega zero हो", lambda z, c: 0, lambda z, d, c: G.match("vega"), IC)
a(41, 4, "Vega Threshold Trading", "Vega सीमा के आधार पर position", "IV 90% दिनों से ऊपर: Condor; 10% से नीचे: Straddle", lambda z, c: 0 if z.ivp > .9 else 1 if z.ivp < .1 else None, lambda z, d, c: G.strad() if d else G.condor(), X(15, .5, .5), neutral=True)
a(42, 4, "Vega Weighted Strike Selection", "Vega के अनुसार strike चुनना", "IV नीचे हो; एक रुपये में सबसे ज़्यादा Vega वाला Strangle", lambda z, c: on(z.ivr < .25), lambda z, d, c: G.strang(max((.2, .5, .8, 1.1), key=lambda x: c.g(c.at(x), 1)["vega"] / max(c.px(c.at(x), 1), .5)), 1), X(15, .5, .3, 3))
a(43, 4, "IV Expansion Strategy", "Implied volatility expansion", "IV 5 दिन में 10% बढ़ी, पर साल के बीच से नीचे; Strangle ख़रीदें", lambda z, c: on(z.iv5 > .1 and z.ivr < .5), lambda z, d, c: G.strang(), LONG)
a(44, 4, "IV Contraction Strategy", "Implied volatility contraction", "IV ऊँची हो और 5 दिन में 5% घटी; Iron Condor", lambda z, c: on(z.iv5 < -.05 and z.ivr > .4), lambda z, d, c: G.condor(), IC)
a(45, 4, "IV Rank Strategy", "Historical IV rank का उपयोग", "IV Rank 50 से ऊपर: Condor; 20 से नीचे: calendar", lambda z, c: 0 if z.ivr > .5 else 1 if z.ivr < .2 else None, lambda z, d, c: G.cal() if d else G.condor(), IC, neutral=True)
a(46, 4, "IV Percentile Strategy", "IV percentile के आधार पर selection", "Percentile 70 से ऊपर: Iron Fly; 20 से नीचे: Straddle", lambda z, c: 0 if z.ivp > .7 else 1 if z.ivp < .2 else None, lambda z, d, c: G.strad() if d else G.fly(), X(12, .5, .5), neutral=True)
a(47, 4, "IV-RV Spread Strategy", "Implied और realized volatility का अंतर", "IV, 20 दिन की असली हलचल से 3 अंक ऊपर: Fly बेचें; नीचे: Straddle ख़रीदें; Delta zero", lambda z, c: 0 if z.iv - z.rv20 > .03 else 1 if z.iv < z.rv20 else None, lambda z, d, c: G.strad() if d else G.fly(), X(12, .5, .5), "d", neutral=True)
a(48, 4, "Volatility Risk Premium Strategy", "IV और realized volatility के risk premium का विश्लेषण", "IV अनुमानित हलचल से 15% ऊपर; चौड़ा Condor", lambda z, c: on(z.vrp > 1.15), lambda z, d, c: G.condor(1., 2.), IC)
a(49, 4, "Vega Calendar Spread", "अलग expiries के Vega का उपयोग", "IV Rank 30 से नीचे; calendar", lambda z, c: on(z.ivr < .3), lambda z, d, c: G.cal(), IC)
a(50, 4, "Volatility Skew Strategy", "Put-call IV skew का उपयोग", "PUT आम से बहुत महँगे: PUT spread बेचें और CALL ख़रीदें; बहुत सस्ते: उल्टा", lambda z, c: 1 if z.skz > 1.5 else -1 if z.skz < -1.5 else None, lambda z, d, c: G.riskrev(d), X(8, .8, .5))
a(51, 4, "Volatility Smile Strategy", "Strike-wise IV smile का उपयोग", "दूर की strikes बहुत महँगी: दूर बेचकर ATM ख़रीदें; सस्ती: Iron Fly", lambda z, c: 1 if z.cuz > 1.3 else 0 if z.cuz < -1.3 else None, lambda z, d, c: G.revfly() if d else G.fly(), X(8, .5, .5), neutral=True)
a(52, 4, "Event Volatility Strategy", "RBI, Budget, elections जैसे events का विश्लेषण", "पास के महीने की IV दूर से 10% ऊपर, यानी बाज़ार घटना का भाव लगा रहा है; calendar", lambda z, c: on(z.term > 1.1), lambda z, d, c: G.cal(), X(12, .5, .5))
# 5 Rho
a(53, 5, "Rho Directional Strategy", "Interest rate बदलाव का प्रभाव", "RBI ने 120 दिन में दर घटाई: ऊपर का debit spread; बढ़ाई: नीचे का", lambda z, c: -int(z.rate) or None, lambda z, d, c: G.debit(d), X(15, .8, .5))
a(54, 5, "Rho Neutral Strategy", "Net Rho neutral रखना", "पास और दूर की जोड़ी इतनी कि Rho zero हो", lambda z, c: 0, lambda z, d, c: G.match("rho"), IC)
tool(55, 5, "Rho Hedging", "Interest-rate exposure hedge करना", "खुले सौदों का Rho और उसे काटने वाले future", )
tool(56, 5, "Rho Threshold Monitoring", "Rho exposure सीमा नियंत्रित करना", "दर 0.25% बदले तो खुले सौदों पर कितना असर; सीमा खाते का 0.1%")
a(57, 5, "Rho-Delta Portfolio Strategy", "Directional और rate sensitivity साथ देखना", "ट्रेंड और RBI की दिशा एक तरफ़ हों; debit spread", lambda z, c: T(z) if z.rate and z.tr == -z.rate else None, lambda z, d, c: G.debit(d), DIR)
a(58, 5, "Long-Duration Options Rho Strategy", "Long-dated options में Rho उपयोग", tr + "; दूर के महीने का Delta 0.6 option", lambda z, c: T(z), lambda z, d, c: G.opt(d, -.25, 1), X(20, .8, .35, 3, True))
# 6 combinations
a(59, 6, "Delta-Gamma Neutral", "Delta + Gamma", "Gamma zero वाली जोड़ी, Delta रोज़ zero", lambda z, c: 0, lambda z, d, c: G.match("gamma"), IC, "d")
a(60, 6, "Delta-Theta Optimization", "Delta + Theta", tr + "; Delta 0.25 वाला credit spread", lambda z, c: T(z), lambda z, d, c: G.credit(d, .67, 1.4), X(15, .6, .6, 3, True))
a(61, 6, "Delta-Vega Neutral", "Delta + Vega", "Vega zero वाली जोड़ी, Delta रोज़ zero", lambda z, c: 0, lambda z, d, c: G.match("vega"), IC, "d")
a(62, 6, "Gamma-Theta Optimization (Portfolio)", "Gamma + Theta", "दिन की असली चाल Theta की भरपाई वाली चाल से बड़ी: Straddle; काफ़ी छोटी: चौड़ा Condor", lambda z, c: 1 if z.rv5 > 1.15 * z.iv else 0 if z.rv5 < .7 * z.iv else None, lambda z, d, c: G.strad() if d else G.condor(1., 1.8), X(8, .5, .5), neutral=True)
a(63, 6, "Gamma-Vega Strategy", "Gamma + Vega", "दायरा सिकुड़ा और IV नीचे; Straddle ख़रीदें", lambda z, c: on(z.comp > 0 and z.ivr < .35), lambda z, d, c: G.strad(), LONG)
a(64, 6, "Theta-Vega Strategy", "Theta + Vega", "IV ऊँची और घटना शुरू; Iron Fly", lambda z, c: on(z.ivr > .5 and z.iv5 < 0), lambda z, d, c: G.fly(), IC)
a(65, 6, "Delta-Gamma-Theta Strategy", "तीन Greeks", tr + " और दायरा सिकुड़ा; debit spread", lambda z, c: T(z) if z.comp > 0 else None, lambda z, d, c: G.debit(d), DIR)
a(66, 6, "Delta-Gamma-Vega Strategy", "तीन Greeks", tr + ", IV नीचे; ATM option ख़रीदें", lambda z, c: T(z) if z.ivr < .3 else None, lambda z, d, c: G.opt(d), X(10, 1., .4, 3, True))
a(67, 6, "Delta-Theta-Vega Strategy", "तीन Greeks", tr + ", IV ऊँची; उसी तरफ़ credit spread", lambda z, c: T(z) if z.ivr > .4 else None, lambda z, d, c: G.credit(d), X(15, .6, .6, 3, True))
a(68, 6, "Gamma-Theta-Vega Strategy", "तीन Greeks", "GEX positive और IV Rank 40 से ऊपर; Condor", lambda z, c: on(z.gex > 0 and z.ivr > .4), lambda z, d, c: G.condor(), IC)
a(69, 6, "Four-Greek Optimization", "Delta + Gamma + Theta + Vega", "11 ढाँचों में से वह जिसका अनुमानित फ़ायदा हर रुपये के जोखिम पर सबसे ज़्यादा", lambda z, c: 0, lambda z, d, c: (G.best(z, c) or (0, None))[1], X(12, .6, .5), free=True)
a(70, 6, "Five-Greek Portfolio Optimization", "Delta + Gamma + Theta + Vega + Rho", "फ़ायदे वाले ढाँचों में वह जिसमें पाँचों Greeks का कुल जोखिम सबसे कम", lambda z, c: 0, lambda z, d, c: _calm(z, c, True), X(12, .6, .5), free=True)
a(71, 6, "Multi-Greek Dynamic Hedging", "समय के अनुसार सभी Greeks adjust करना", "IV असली हलचल से ऊपर; Condor, रोज़ Delta hedge, Gamma 1.8 गुना होते ही बाहर", lambda z, c: on(z.vrp > 1.05), lambda z, d, c: G.condor(), X(20, .5, .6, 3, gam=1.8), "d")
a(72, 6, "Multi-Greek Risk Parity", "Greek risk का संतुलित allocation", "दिशा वाला spread और दूर का Strangle, दोनों का जोखिम बराबर", lambda z, c: T(z), lambda z, d, c: G.debit(d) + G.strang(1.1, 1), X(12, .6, .4))
a(73, 6, "Greek Sensitivity Optimization", "Portfolio sensitivity minimize करना", "फ़ायदे वाले ढाँचों में सबसे शांत (Delta, Gamma, Vega सबसे कम)", lambda z, c: 0, lambda z, d, c: _calm(z, c, False), X(12, .6, .5), free=True)
tool(74, 6, "Greek Exposure Forecasting", "भविष्य के Greek exposure का अनुमान", "भाव ±1% और ±2%, IV ±2 अंक, 1 और 5 दिन बाद के Greeks")
# 7 structures
a(75, 7, "Greek-Optimized Long Straddle", "सस्ते premium पर दोनों तरफ़ की ख़रीद", "IV Percentile 30 से नीचे", lambda z, c: on(z.ivp < .3), lambda z, d, c: G.strad(), LONG)
a(76, 7, "Greek-Optimized Short Straddle", "महँगे premium पर बिक्री, hedge के साथ", "IV Percentile 60 से ऊपर, ट्रेंड न हो; दूर का hedge", lambda z, c: on(z.ivp > .6 and z.tr == 0), lambda z, d, c: G.fly(1.8), IC)
a(77, 7, "Greek-Optimized Long Strangle", "सिकुड़े बाज़ार में दोनों तरफ़ की ख़रीद", "दायरा सिकुड़ा, IV Percentile 40 से नीचे", lambda z, c: on(z.comp > 0 and z.ivp < .4), lambda z, d, c: G.strang(), LONG)
a(78, 7, "Greek-Optimized Short Strangle", "दूर की strikes की बिक्री, hedge के साथ", "IV Percentile 60 से ऊपर; 1 sigma बेचें, 2.2 sigma ख़रीदें", lambda z, c: on(z.ivp > .6), lambda z, d, c: G.condor(1., 2.2), IC)
a(79, 7, "Delta-Neutral Iron Condor", "Delta 0.16 वाला Condor", "हर महीने; Delta 0.05 से बाहर जाए तो hedge", lambda z, c: 0, lambda z, d, c: G.condor(1., 1.7), IC, .05)
a(80, 7, "Gamma-Optimized Iron Butterfly", "Gamma का असर घटाकर Fly", "GEX positive; 1.5 sigma चौड़ा Fly, Gamma 1.5 गुना पर बाहर", lambda z, c: on(z.gex > 0), lambda z, d, c: G.fly(1.5), X(20, .4, .5, 3, gam=1.5))
a(81, 7, "Vega-Optimized Calendar Spread", "Vega पक्ष में calendar", "दूर का महीना पास से महँगा नहीं, IV Rank 40 से नीचे", lambda z, c: on(z.tz > 0 and z.ivr < .4), lambda z, d, c: G.cal(), IC)
a(82, 7, "Diagonal Spread Optimization", "दिशा और समय साथ", tr + "; दूर का ITM ख़रीदें, पास का OTM बेचें", lambda z, c: T(z), lambda z, d, c: G.diag(d), DIR)
a(83, 7, "Bull Call Spread Greek Optimization", "ऊपर की दिशा, debit", "ऊपर का ट्रेंड और IV Rank 50 से नीचे", lambda z, c: 1 if z.tr > 0 and z.ivr < .5 else None, lambda z, d, c: G.debit(1), DIR)
a(84, 7, "Bear Put Spread Greek Optimization", "नीचे की दिशा, debit", "नीचे का ट्रेंड", lambda z, c: -1 if z.tr < 0 else None, lambda z, d, c: G.debit(-1), DIR)
a(85, 7, "Bull Put Spread Greek Optimization", "ऊपर की दिशा, credit", "ऊपर का ट्रेंड और IV असली हलचल से ऊपर", lambda z, c: 1 if z.tr > 0 and z.vrp > 1 else None, lambda z, d, c: G.credit(1), X(15, .6, .6, 3, True))
a(86, 7, "Bear Call Spread Greek Optimization", "नीचे की दिशा, credit", "नीचे का ट्रेंड और IV असली हलचल से ऊपर", lambda z, c: -1 if z.tr < 0 and z.vrp > 1 else None, lambda z, d, c: G.credit(-1), X(15, .6, .6, 3, True))
a(87, 7, "Ratio Spread Greek Optimization", "1 ख़रीद, 2 बिक्री, hedge के साथ", tr + ", IV Rank 40 से ऊपर", lambda z, c: T(z) if z.ivr > .4 else None, lambda z, d, c: G.ratio(d), X(15, .5, .6, 3, True))
a(88, 7, "Backspread Gamma Optimization", "1 बिक्री, 2 ख़रीद", "IV Rank 30 से नीचे, 5 दिन की चाल की तरफ़", lambda z, c: S(z.m5) if z.ivr < .3 and abs(z.m5) > .5 else None, lambda z, d, c: G.back(d), X(10, 1., .5, 5))
a(89, 7, "Butterfly Greek Optimization", "एक भाव पर टिकने का सौदा", "GEX positive; सबसे ज़्यादा Gamma वाली strike पर Butterfly", lambda z, c: on(z.gex > 0), lambda z, d, c: G.lfly(z), X(6, .8, .5, 0), ten="w")
a(90, 7, "Broken Wing Butterfly Optimization", "एक तरफ़ जोखिम कम वाली Butterfly", tr, lambda z, c: T(z), lambda z, d, c: G.bwb(d), X(15, .6, .6, 3, True))
a(91, 7, "Synthetic Future Delta Optimization", "CALL और PUT से future", tr + "; synthetic future, 1.5 sigma पर hedge", lambda z, c: T(z), lambda z, d, c: G.synth(d) + [(1, -d, -1. * d, 0)], X(12, None, .5, 3, True))
a(92, 7, "Collar Greek Optimization", "Future, PUT का बीमा, CALL की बिक्री", tr, lambda z, c: T(z), lambda z, d, c: G.collar(d), X(15, .8, .6, 3, True))
a(93, 7, "Protective Put Greek Optimization", "Future और बीमा", tr + ", IV Rank 50 से नीचे", lambda z, c: T(z) if z.ivr < .5 else None, lambda z, d, c: G.prot(d), X(15, None, .6, 3, True))
a(94, 7, "Covered Call Greek Optimization", "Future के ऊपर CALL की बिक्री", tr + ", IV असली हलचल से ऊपर। नीचे का नुकसान असीमित, इसलिए सिर्फ़ जाँच", lambda z, c: T(z) if z.vrp > 1 else None, lambda z, d, c: G.cover(d), X(15, .8, .6, 3, True))
# 8 institutional
tool(95, 8, "Dynamic Portfolio Delta Hedging", "पूरे खाते का Delta", "खुले सौदों का कुल Delta और उसे काटने वाले पूरे lot")
tool(96, 8, "Gamma Exposure Mapping", "हर strike का Gamma", "OI और Gamma से strike का नक्शा")
tool(97, 8, "Dealer Gamma Positioning Analysis", "Dealers का अनुमानित Gamma", "माना कि dealers ने CALL ख़रीदे और PUT बेचे")
tool(98, 8, "Gamma Flip Level Detection", "Gamma का चिह्न बदलने वाला भाव", "24 भावों पर कुल Gamma की गिनती")
tool(99, 8, "Volatility Surface Arbitrage", "Surface में बिना जोखिम की ग़लती", "Butterfly और calendar की शर्तें असली bid-ask पर; खर्च के बाद बचे तभी दिखे")
a(100, 8, "IV Skew Relative Value", "महँगी तरफ़ बेचें, सस्ती ख़रीदें", "Skew 60 दिन के औसत से 1 गुना दूर; दोनों तरफ़ के spread, Delta zero", lambda z, c: 1 if z.skz > 1 else -1 if z.skz < -1 else None, lambda z, d, c: G.riskrev(d), X(8, .6, .5), "d")
a(101, 8, "Calendar Volatility Arbitrage", "दो महीनों की IV का अंतर", "पास की IV दूर के मुकाबले 60 दिन के औसत से 1.5 गुना महँगी; calendar, Delta zero", lambda z, c: on(z.tz > 1.5), lambda z, d, c: G.cal(), X(8, .5, .5), "d")
tool(102, 8, "Dispersion Trading", "Index की volatility बेचें, शेयरों की ख़रीदें", "Index का Iron Fly बेचें, 10 बड़े शेयरों के Straddle ख़रीदें", "pair")
tool(103, 8, "Correlation-Volatility Trading", "शेयरों का आपसी मेल", "Index IV से निकला मेल 60 दिन के औसत से 1 गुना ऊपर हो तभी dispersion", "pair")
a(104, 8, "Realized Volatility Forecasting", "आगे की हलचल का अनुमान", "5, 20 और 60 दिन से अनुमान; IV 20% ऊपर: Fly; 10% नीचे: Straddle", lambda z, c: 0 if z.vrp > 1.2 else 1 if z.vrp < .9 else None, lambda z, d, c: G.strad() if d else G.fly(), X(10, .5, .5), neutral=True)
a(105, 8, "Implied Volatility Mispricing Detection", "IV कब ग़लत है", "IV ÷ अनुमान, 120 दिन के औसत से 1.5 गुना ऊपर: Condor; 1 गुना नीचे: Straddle", lambda z, c: 0 if z.miz > 1.5 else 1 if z.miz < -1 else None, lambda z, d, c: G.strad() if d else G.condor(), X(10, .5, .5), neutral=True)
tool(106, 8, "Greek-Based Statistical Arbitrage", "दो index की IV का अंतर", "NIFTY और BANK NIFTY की IV का अंतर 60 दिन के औसत से 1.5 गुना दूर: महँगे का Fly बेचें, सस्ते का Straddle ख़रीदें", "pair")
a(107, 8, "Greek-Based Mean Reversion", "IV औसत पर लौटती है", "IV 20 दिन के औसत से 2 गुना ऊपर: Fly; नीचे: Straddle", lambda z, c: 0 if z.ivz > 2 else 1 if z.ivz < -2 else None, lambda z, d, c: G.strad() if d else G.fly(), X(7, .4, .5), neutral=True)
a(108, 8, "Greek-Based Momentum", "IV और भाव की चाल साथ", "10 दिन में भाव गिरा और IV 10% बढ़ी: नीचे का spread; भाव चढ़ा और IV घटी: ऊपर का", lambda z, c: -1 if z.m10 < -1 and z.iv10 > .1 else 1 if z.m10 > 1 and z.iv10 < 0 else None, lambda z, d, c: G.debit(d), X(8, .8, .5))
a(109, 8, "Greek-Based Regime Switching", "बाज़ार के हाल के अनुसार ढाँचा", "ट्रेंड: IV नीचे तो debit, ऊपर तो credit; सिकुड़ा: Straddle; बाकी: Condor", lambda z, c: int(z.tr) if z.tr else 0, lambda z, d, c: (G.debit(d) if z.ivr < .5 else G.credit(d)) if d else G.strad() if z.comp > 0 else G.condor(), X(10, .5, .5), free=True)
tool(110, 8, "Greek-Based Portfolio Rebalancing", "खाते को सीमा में वापस लाना", "Delta, Gamma, Vega की सीमा से बाहर सौदा कौन सा है और कितना घटाएँ")
a(111, 8, "Volatility Surface Dynamics", "तेज़ गिरावट के बाद surface का लौटना", "एक दिन में 1.5 गुना गिरावट और PUT महँगे; PUT spread बेचें", lambda z, c: 1 if z.m1 < -1.5 and z.skz > .5 else None, lambda z, d, c: G.credit(1, .7, 1.5), X(8, .6, .6))
tool(112, 8, "Gamma-Weighted Liquidity Analysis", "जहाँ Gamma है वहाँ सौदा होना आसान है या नहीं", "हर strike का Gamma × मात्रा ÷ bid-ask का फ़र्क")
tool(113, 8, "Greek Exposure Concentration Detection", "जोखिम एक जगह जमा तो नहीं", "एक नाम या एक strike पर कुल Gamma और Vega का हिस्सा")
a(114, 8, "Cross-Expiry Greek Arbitrage", "दो expiry के बीच की IV", "आगे की IV (forward) 60 दिन के औसत से 1.5 गुना सस्ती; दूर ख़रीदें, पास बेचें", lambda z, c: on(z.fz < -1.5), lambda z, d, c: G.match("vega"), X(8, .5, .5), "d")
a(115, 8, "Cross-Strike Greek Relative Value", "smile से हटी strike", "वह strike बेचें जो smile से सबसे महँगी हो, पास की सस्ती ख़रीदें, Delta zero", lambda z, c: 0, lambda z, d, c: _cross(c), X(5, .5, .5), "d")
# 9 learning
a(116, 9, "AI Delta Forecasting", "अगले 5 दिन की दिशा का अनुमान", "13 बातों से सीखा अनुमान; दम हो तो उसी तरफ़ debit spread", lambda z, c: S(z.pd) if abs(z.pd) > .12 else None, lambda z, d, c: G.debit(d), X(5, .8, .5))
a(117, 9, "AI Gamma Forecasting", "चाल premium से बड़ी होगी या नहीं", "अनुमानित चाल IV से 10% बड़ी; Straddle", lambda z, c: on(z.pm > 1.1), lambda z, d, c: G.strad(), X(5, .6, .4))
a(118, 9, "AI Theta Decay Prediction", "चाल premium से छोटी होगी या नहीं", "अनुमानित चाल IV की 80% से कम; Iron Fly", lambda z, c: on(z.pm < .8), lambda z, d, c: G.fly(), X(8, .5, .5))
a(119, 9, "AI Vega Forecasting", "IV बढ़ेगी या घटेगी", "IV 4% बढ़ने का अनुमान: calendar; 4% घटने का: Condor", lambda z, c: 1 if z.pv > .04 else 0 if z.pv < -.04 else None, lambda z, d, c: G.cal() if d else G.condor(), X(8, .5, .5), neutral=True)
a(120, 9, "AI IV Surface Prediction", "Skew किधर जाएगा", "Skew घटने का अनुमान: PUT तरफ़ बेचें; बढ़ने का: उल्टा", lambda z, c: 1 if z.ps < -.4 else -1 if z.ps > .4 else None, lambda z, d, c: G.riskrev(d), X(6, .6, .5), "d")
tool(121, 9, "ML Greek Regime Classification", "बाज़ार के 12 हाल, हर हाल का अपना ढाँचा", "ट्रेंड, IV और दायरे से हाल पहचानकर, उस हाल में अब तक सबसे अच्छा रहा ढाँचा", "learn")
tool(122, 9, "Reinforcement Learning Delta Hedging", "hedge कब करना है, यह सीखना", "रोज़, 0.05, 0.15 या बिना hedge: पिछले नतीजों से चुनाव", "learn", of=(3, 4, 26, 79))
a(123, 9, "Adaptive Gamma Scalping", "हलचल के अनुसार hedge की दूरी", "अनुमानित हलचल IV से ऊपर; Straddle, hedge की दूरी Gamma और खर्च से", lambda z, c: on(z.vrp < 1.05), lambda z, d, c: G.strad(), X(12, None, .5, 4), "w")
tool(124, 9, "AI Strike Selection", "strike की दूरी सीखना", "Condor की 5 दूरियों में से अब तक की सबसे अच्छी", "learn", of=(10, 11, 29, 48, 78))
tool(125, 9, "AI Expiry Selection", "expiry चुनना सीखना", "पास की और महीने की expiry में से अब तक की बेहतर", "learn", of=(29, 30, 35, 37))
tool(126, 9, "Greek-Based Strategy Ranking", "सबसे अच्छी एक algo", "हर महीने पिछले रिकॉर्ड की पहली algo", "learn", top=1)
tool(127, 9, "Greek-Based Portfolio Construction", "5 algo का मेल", "पिछले रिकॉर्ड की पहली 5, बराबर हिस्सा", "learn", top=5)
tool(128, 9, "Greek-Based Capital Allocation", "अच्छी algo को ज़्यादा पैसा", "पहली 10, रिकॉर्ड के भरोसे के हिसाब से हिस्सा", "learn", top=10, wt=True)
a(129, 9, "Greek-Based Dynamic Stop-Loss", "Greeks से stop", tr + "; credit spread, stop = एक दिन की 1.5 गुना चाल का Delta और Gamma नुकसान", lambda z, c: T(z), lambda z, d, c: G.credit(d), X(15, .6, None, 3, True, gstop=1.5))
tool(130, 9, "Greek-Based Risk Guardian", "सीमा से बाहर हर सौदे पर रोक", "हर नए सौदे पर 7 शर्तें; एक भी टूटे तो सौदा नहीं")
tool(131, 9, "Greek-Based Execution Optimization", "ख़रीद पहले, बिक्री बाद में, limit भाव", "हर हिस्से का bid-ask, क्रम और limit भाव")
a(132, 9, "Multi-Agent Greek Strategy Debate", "5 एजेंटों का मतदान", "ट्रेंड, IV, GEX, Skew और असली हलचल के एजेंट; 3 एक तरफ़ हों तभी सौदा", lambda z, c: _debate(z)[0], lambda z, d, c: G.debit(d) if d else G.condor() if _debate(z)[1] < 0 else G.strad(), X(8, .6, .5), free=True)
a(133, 9, "Greek-Based Probability Engine", "फ़ायदे की संभावना 65% से ऊपर", "अनुमानित हलचल से संभावना 65% और औसत फ़ायदे में", lambda z, c: 0, lambda z, d, c: (G.best(z, c, "prob", .65) or (0, None))[1], X(12, .6, .6), free=True)
tool(134, 9, "Greek-Based Strategy Self-Learning", "अपने नतीजों से सीखना", "हर algo के पिछले 12 महीने; जो घाटे में, उसका सौदा बंद", "learn", top=5, recent=True)
tool(135, 9, "Autonomous Multi-Greek Optimization", "सब कुछ अपने आप", "बाज़ार का हाल, सीखी हुई सूची और Risk Guardian मिलाकर एक सौदा", "learn", top=3, regime=True)
def _calm(z, c, rho): b = G.best(z, c, "rho" if rho else "calm"); return b and b[1]
def _debate(z):
    """(side or None, vote on size: + a large move, - a small one)."""
    v = [int(z.tr), -1 if z.m10 < -1 and z.iv5 > 0 else 1 if z.m10 > 1 and z.iv5 < 0 else 0, 0, 1 if z.skz > 1.5 else -1 if z.skz < -1.5 else 0, 0]; m = [0, 1 if z.ivr < .2 else -1 if z.ivr > .5 else 0, -1 if z.gex > .1 else 1 if z.gex < -.1 else 0, 0, -1 if z.vrp > 1.1 else 1 if z.vrp < .95 else 0]
    if z.m5 == z.m5 and abs(z.m5) > .7: v[2] = int(math.copysign(1, z.m5)) if z.gex < 0 else 0
    if abs(sum(v)) >= 3 or abs(sum(v)) == 2 and v.count(0) >= 3: return int(math.copysign(1, sum(v))), sum(m)
    return (0, sum(m)) if abs(sum(m)) >= 3 or abs(sum(m)) == 2 and not sum(v) else (None, sum(m))
def _cross(c):
    """The strike that is dearest against the fitted smile is sold, the cheapest of the same kind within three steps is bought beyond it."""
    import numpy as np
    r = c.iv - np.polyval(c.fit, c.x); m = np.abs(c.x) < 1.6 * c.atm
    if m.sum() < 6: return None
    k, r, x = c.k[m], r[m], c.x[m] / c.atm; i = int(r.argmax()); s = 1 if k[i] > c.F else -1; j = [q for q in range(len(k)) if (k[q] - k[i]) * s > 0]
    if r[i] < .004 or not j: return None
    b = min(j, key=lambda q: r[q]); return [(-1, s, float(x[i]), 0), (1, s, float(x[b]), 0)]
ENG = [("Greek Calculator", "Live Delta, Gamma, Theta, Vega, Rho", "calc"), ("Portfolio Greek Aggregator", "सभी legs का net Greek exposure", "agg"), ("Greek Forecast Engine", "अगले price, IV और time scenarios में Greeks", "fore"), ("IV Surface Engine", "Strike और expiry के अनुसार IV", "surf"), ("Volatility Forecast Engine", "Realized और implied volatility", "vol"), ("Hedge Calculator", "कितना Futures या Options hedge चाहिए", "hedge"), ("Strike Optimizer", "उपयुक्त strike और expiry चुनना", "strike"), ("Position Sizing Engine", "Risk budget और lot size", "size"), ("Execution Cost Engine", "Brokerage, taxes, slippage और spread", "cost"), ("Scenario Simulator", "Gap, spike, IV crush, expiry scenarios", "sim"), ("Greeks Risk Guardian", "Exposure limits और independent veto", "guard"), ("Backtesting Engine", "Historical Greeks-based simulation", "back"), ("Walk-Forward Engine", "Out-of-sample validation", "wf"), ("Paper Trading Engine", "Live data पर simulated orders", "paper"), ("Human Approval Engine", "प्रत्येक trade पर YES या NO confirmation", "ask")]
DEP = [("Delta Intelligence Engine", (1,)), ("Gamma Intelligence Engine", (2,)), ("Theta Intelligence Engine", (3,)), ("Vega और Volatility Intelligence Engine", (4,)), ("Rho और Interest Rate Engine", (5,)), ("Multi-Greek Portfolio Optimization Engine", (6, 7, 8)), ("AI Autonomous Greek Strategy Generation Engine", (9,))]
def against(d, vega, move, z):
    """Has the state on which the trade stands turned over? The reason to leave at once, or None. d: side of the trade, vega: sign of what it gains from a larger volatility, move: how far the price went since the entry, in the moves that the premium allowed until expiry."""
    if d: return "ट्रेंड पलट गया" if z.tr == -d else "एक दिन में उलटी तरफ़ बड़ी चाल" if z.m1 * d < -1.5 else None
    if vega < 0: return "भाव दायरे से बाहर निकल गया" if abs(move) > .8 else "एक दिन में बहुत बड़ी चाल" if abs(z.m1) > 1.8 else "असली हलचल IV से ऊपर" if z.vrp < .85 else None
    return "चाल ठंडी पड़ी और IV गिरी" if z.iv5 < -.08 and abs(z.m5) < .5 else None
