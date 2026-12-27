"""Analysis tools, departments 12 to 20: candles, trend and momentum, volatility, statistics, indicators, breakouts, reversals, regimes, patterns. The form is analt1.py's."""
import math
import numpy as np
import algom as AM, chartx as X, dept as G, quant as Q
from analctx import No, rs, sg, w1, up, pc, pp, yn, corr, Nc
from analt1 import fail, box, comp, climax, vexh, disp, back, ad, z2, vdiv
T = {}
def dep(no, *L): T[no] = [(L[i], L[i + 1]) for i in range(0, len(L), 2)]
# ---------- 12 candles ----------
def eng(q): return q.g(38)
def hist(q, m, w, s):
    n, a, b = q.after(m, 5); return "" if n < 6 else f"; इस नाम में ऐसी {n} candle के 5 दिन बाद {100 * a:.0f}% बार ऊपर (आम दिन {100 * b:.0f}%)"
def pin(q): v, w = q.g(33); lo = np.minimum(q.o, q.c) - q.l; hi = q.h - np.maximum(q.o, q.c); m = (lo > .6 * q.rng) if v >= 0 else (hi > .6 * q.rng); return v, w + (hist(q, m, "", v) if v else ": pin bar नहीं")
def dojis(q):
    b = abs(q.body[-1]) / q.rng[-1]
    if b > .1: return 0, f"शरीर {100 * b:.0f}%: doji नहीं"
    u = (q.h[-1] - max(q.o[-1], q.c[-1])) / q.rng[-1]; return (1 if u < .15 else -1 if u > .75 else 0), "Dragonfly: नीचे से पूरा लौटा" if u < .15 else "Gravestone: ऊपर से पूरा लौटा" if u > .75 else "Long-legged: दोनों तरफ़ ज़ोर, कोई नहीं जीता"
def three(q): 
    a, b, c = q.body[-3:] / q.at; s = 1 if a < -.6 and abs(b) < .35 and c > .5 * -a else -1 if a > .6 and abs(b) < .35 and c < .5 * -a else 0; return s, "Morning star" if s > 0 else "Evening star" if s < 0 else "तीन candle का पलटाव नहीं"
def run_(q):
    d = np.sign(np.diff(q.c)); k = 1
    while k < len(d) and d[-k - 1] == d[-1]: k += 1
    m = np.zeros(q.n, bool)
    for i in range(k, q.n): m[i] = (np.sign(np.diff(q.c[i - k:i + 1])) == d[-1]).all()
    n, a, b = q.after(m, 3); return 0, f"लगातार {k} दिन {up(d[-1])} बंद; ऐसे {n} मौक़ों के 3 दिन बाद {100 * a:.0f}% बार ऊपर (आम {100 * b:.0f}%)" if n > 5 else f"लगातार {k} दिन {up(d[-1])} बंद"
def nar(q, k): r = q.rng; return bool(r[-1] <= r[-k:].min())
def multi(q): b = q.body[-5:] / q.a[-5:]; s = float(b.sum()); return sg(s, 1), f"5 candle का कुल शरीर {s:+.1f} ATR, {int((b > 0).sum())} हरी {int((b < 0).sum())} लाल: " + ("ख़रीदार हावी" if s > 1 else "बिकवाल हावी" if s < -1 else "बराबरी")
def cscore(q):
    b = q.body[-1] / q.at; s = 40 * np.clip(b, -1, 1) + 40 * (2 * q.pos[-1] - 1) + (20 * np.sign(b) * min(1, q.vr[-1] / 1.5) if q.vol else 0); return sg(s, 35), f"{s:+.0f} (−100 से +100): शरीर, बंद भाव" + (" और मात्रा" if q.vol else "")
def paconf(q): L = [cscore(q)[0], q.g(31)[0], q.g(39)[0], q.g(40)[0], eng(q)[0]]; a, b = sum(v > 0 for v in L), sum(v < 0 for v in L); return (1 if a >= 2 and not b else -1 if b >= 2 and not a else 0), f"5 बातों में {a} ऊपर, {b} नीचे: " + ("पुष्टि है" if (a >= 2) != (b >= 2) else "पुष्टि नहीं")
dep(12,
"खुला, ऊँचा, निचला, बंद: चारों मिलकर दिन की लड़ाई बताते हैं।", lambda q: (0, f"खुला {rs(q.o[-1])}, ऊँचा {rs(q.h[-1])}, निचला {rs(q.l[-1])}, बंद {rs(q.c[-1])}"), "शरीर = जीत, बत्ती = हार।", lambda q: (lambda a, b: (a[0], a[1] + "; " + b[1]))(q.g(32), q.g(33)), "आम candle से बड़ी या छोटी।", lambda q: q.g(35), "बड़ा शरीर, किनारे पर बंद।", disp, "किसी स्तर से लंबी बत्ती के साथ लौटी।", lambda q: q.g(39), "पिछली candle को पूरा ढक ले।", eng, "लंबी बत्ती, छोटा शरीर; अकेले काफ़ी नहीं।", pin, "पिछली candle के अंदर: रुकावट, फिर टूटन।", lambda q: q.g(36), "पिछली candle के दोनों किनारों के पार।", lambda q: q.g(37), "बिना बत्ती की पूरी candle: एक तरफ़ा दिन।", lambda q: (lambda b: (sg(q.body[-1]) if b > .85 and abs(q.body[-1]) > .8 * q.at else 0, f"शरीर {100 * b:.0f}%: " + ("Marubozu " + up(q.body[-1]) if b > .85 and abs(q.body[-1]) > .8 * q.at else "Marubozu नहीं")))(abs(q.body[-1]) / q.rng[-1]),
"खुला और बंद लगभग बराबर; बत्ती की जगह मतलब बदल देती है।", dojis, "बड़ी, छोटी, फिर उल्टी बड़ी।", three, "लगातार कितने दिन एक तरफ़, और उसके बाद क्या हुआ।", run_, "छोटी होती candle: चाल की तैयारी।", lambda q: (0, f"5 दिन की औसत candle 20 दिन की {q.rng[-5:].mean() / q.rng[-20:].mean():.2f} गुना: " + ("सिकुड़न" if q.rng[-5:].mean() < .7 * q.rng[-20:].mean() else "सिकुड़न नहीं") + ("; आज 7 दिन की सबसे छोटी (NR7)" if nar(q, 7) else "; आज 4 दिन की सबसे छोटी (NR4)" if nar(q, 4) else "")), "छोटी के बाद बड़ी candle: चाल शुरू।", lambda q: (lambda r: (sg(q.body[-1]) if r > 1.5 else 0, f"आज की candle पिछले 5 दिन के औसत की {r:.1f} गुना: " + ("दायरा खुला" if r > 1.5 else "दायरा नहीं खुला")))(float(q.rng[-1] / q.rng[-6:-1].mean())), "एक candle नहीं, पाँच की कहानी पढ़ें।", multi, "ऊपरी 30% में बंद: ख़रीदार जीते।", lambda q: q.g(34), "बत्ती शरीर से जितनी बड़ी, उतना संघर्ष।", lambda q: (0, f"बत्ती शरीर की {(q.rng[-1] - abs(q.body[-1])) / max(abs(q.body[-1]), .02 * q.at):.1f} गुना"), "सब मिलाकर candle का एक अंक।", cscore, "कम से कम दो बातें एक तरफ़, उल्टी कोई नहीं।", paconf)
# ---------- 13 trend and momentum ----------
def tq(q):
    y = np.log(q.c[-60:]); t = np.arange(60.); r2 = corr(t, y) ** 2; b = np.polyfit(t, y, 1)[0]; e = Q.ema(q.c, 20)[-60:]; k = float((q.c[-60:] > e).mean() if b > 0 else (q.c[-60:] < e).mean()); s = 40 * r2 + 30 * k + 30 * min(1, q.x["adx"] / 40); return b, r2, k, float(s)
def persist(q): r = q.lr[-120:]; a = corr(r[1:], r[:-1]); return 0, f"एक दिन की चाल अगले दिन की तरफ़ बढ़ने की आदत {a:+.2f}: " + ("ट्रेंड चलता है" if a > .1 else "चाल लौटती है" if a < -.1 else "कोई आदत नहीं")
def accel(q): e = q.ema(20); a, b = (e[-1] - e[-6]) / q.at, (e[-6] - e[-11]) / q.at; return a, b
def rsia(q): r = q.f["rsi"]; z = r[-60:]; t = "bull दायरा (40 से 80)" if z.min() > 38 and z.max() > 68 else "bear दायरा (20 से 60)" if z.max() < 62 and z.min() < 32 else "दोनों तरफ़"; return (1 if t[:4] == "bull" else -1 if t[:4] == "bear" else 0), f"RSI {r[-1]:.0f}; 60 दिन में {z.min():.0f} से {z.max():.0f}: {t}"
def macdm(q): m, s = q.macd; h = m - s; k = next((i for i in range(1, 60) if np.sign(h[-i - 1]) != np.sign(h[-1])), 60); return sg(h[-1]), f"MACD {m[-1]:+.2f} ({up(m[-1])} की तरफ़), signal के {up(h[-1])} {k} दिन से; ज़ोर {'बढ़ रहा' if abs(h[-1]) > abs(h[-2]) else 'घट रहा'}"
def roc(q): a = [q.c[-1] / q.c[-1 - k] - 1 for k in (5, 20, 60)]; return (1 if min(a) > 0 else -1 if max(a) < 0 else 0), f"5 दिन {pp(a[0])}, 20 दिन {pp(a[1])}, 60 दिन {pp(a[2])}"
def mas(q): L = [q.G.get(k) for k in (41, 42, 43, 44)]; L = [z for z in L if z and z[2] == "ok"]; a = sum(z[0] > 0 for z in L); return (1 if a == len(L) else -1 if a == 0 else 0), f"{len(L)} में से {a} औसत के ऊपर: " + "; ".join(f"{m} {z[1].split(',')[0] if ', भाव' not in z[1] else z[1].split(', भाव')[0]}" for m, z in zip((20, 50, 100, 200), L))
def avw(q):
    if not q.vol: raise No("मात्रा के बिना VWAP नहीं")
    i, j = q.n - 250 + int(q.l[-250:].argmin()) if q.n > 250 else int(q.l.argmin()), q.n - 250 + int(q.h[-250:].argmax()) if q.n > 250 else int(q.h.argmax()); f = lambda i: float((q.tp[i:] * q.v[i:]).sum() / max(q.v[i:].sum(), 1)); a, b = f(i), f(j); return (1 if q.px > max(a, b) else -1 if q.px < min(a, b) else 0), f"साल के तले से {rs(a)}, शिखर से {rs(b)}; भाव " + ("दोनों के ऊपर" if q.px > max(a, b) else "दोनों के नीचे" if q.px < min(a, b) else "बीच में")
def vband(q):
    if not q.vol: raise No("मात्रा के बिना VWAP नहीं")
    v, p = np.maximum(q.v[-20:], 1e-9), q.tp[-20:]; m = float((p * v).sum() / v.sum()); s = float(((p - m) ** 2 * v).sum() / v.sum()) ** .5; z = (q.px - m) / s; return 0, f"20 दिन का VWAP {rs(m)}, पट्टी {z2(m - 2 * s, m + 2 * s)}; भाव {z:+.1f} पट्टी दूर" + (": खिंचा हुआ" if abs(z) > 2 else "")
def divs(q, k): L = [d for d in q.dv if d[0] == k]; return (L[0][1], f"{rs(L[0][2])} → {rs(L[0][3])}: भाव और RSI अलग चले, इशारा {up(L[0][1])}") if L else (0, "30 दिन में नहीं")
def ttrans(q): e = q.ema(50); s = np.sign(q.c[-60:] - e[-60:]); k = int((np.diff(s) != 0).sum()); j = next((i for i in range(1, 60) if s[-i - 1] != s[-1]), 60); return (int(s[-1]) if j <= 10 and k <= 4 else 0), f"60 दिन में 50 के औसत को {k} बार काटा; {j} दिन से {up(s[-1])}: " + ("हाल का बदलाव" if j <= 10 else "ट्रेंड पुराना") + ("; बहुत आर-पार, साफ़ ट्रेंड नहीं" if k > 6 else "")
FAMS = (("ट्रेंड", (13, 45, 48)), ("Momentum", (121, 122, 126)), ("मात्रा", (97, 98, 99)), ("ढाँचा", (25, 26, 29)), ("जगह", (51, 52, 39)))
def conf(q):
    R = []
    for n, K in FAMS: L = [q.G[k][0] for k in K if k in q.G and q.G[k][2] == "ok"]; R.append((n, sg(sum(L)))) if L else None
    a, b = sum(v > 0 for _, v in R), sum(v < 0 for _, v in R); return (1 if a >= 3 and b <= 1 else -1 if b >= 3 and a <= 1 else 0), f"{len(R)} अलग तरह की जानकारी में {a} ऊपर, {b} नीचे: " + ", ".join(f"{n} {w1[v]}" for n, v in R)
dep(13,
"ट्रेंड की क़िस्म: मज़बूत, कमज़ोर या नहीं।", lambda q: (lambda t: (sg(t[0]) if t[3] > 55 else 0, ("ऊपर" if t[0] > 0 else "नीचे") + (" का मज़बूत ट्रेंड" if t[3] > 70 else " का कमज़ोर ट्रेंड" if t[3] > 50 else " का रुझान, ट्रेंड नहीं")))(tq(q)), "ADX 25 से ऊपर: ट्रेंड में दम।", lambda q: q.g(47), "क्या इस नाम में ट्रेंड चलता रहता है।", persist, "औसत की ढाल बढ़ रही है।", lambda q: (lambda a: (sg(a[0]) if abs(a[0]) > 1.2 * abs(a[1]) and a[0] * a[1] > 0 and abs(a[0]) > .3 else 0, f"20 के औसत की 5 दिन की चाल {a[0]:+.2f} ATR, उससे पहले {a[1]:+.2f}: " + ("तेज़ हो रहा" if abs(a[0]) > 1.2 * abs(a[1]) and a[0] * a[1] > 0 else "तेज़ नहीं हो रहा")))(accel(q)), "ढाल घटे: ट्रेंड थक रहा है।", lambda q: (lambda a: (0, "धीमा पड़ रहा: ढाल " + f"{a[1]:+.2f} से {a[0]:+.2f} ATR" if abs(a[0]) < .7 * abs(a[1]) else "धीमा नहीं पड़ रहा"))(accel(q)), "+DI और -DI में कौन ऊपर।", lambda q: q.g(48), "ट्रेंड में RSI का दायरा खिसकता है; 70 पर बेचना ज़रूरी नहीं।", rsia, "दो औसतों का फ़र्क: ज़ोर और उसका बदलना।", macdm, "अलग-अलग समय की चाल एक तरफ़ हो।", roc, "20, 50, 200 का क्रम।", lambda q: q.g(45), "भाव चारों औसत के किस तरफ़।", mas, "मात्रा से तौला औसत: बड़े लोग इससे तुलना करते हैं।", lambda q: q.g(128), "बड़े मोड़ से शुरू किया VWAP: तब से घुसे लोगों का औसत दाम।", avw, "VWAP से 2 पट्टी दूर: खिंचा हुआ भाव।", vband,
"भाव नया मोड़ बनाए, RSI नहीं: ज़ोर घटा।", lambda q: divs(q, "regular"), "ट्रेंड की वापसी में RSI नया मोड़ बनाए, भाव नहीं: ट्रेंड बचा।", lambda q: divs(q, "hidden"), "औसत से बहुत दूर और RSI किनारे पर।", lambda q: q.g(50), "ट्रेंड बदलने का दौर।", ttrans, "सीधापन, औसत के साथ समय और ADX: एक अंक।", lambda q: (lambda t: (sg(t[0]) if t[3] > 60 else 0, f"{t[3]:.0f}/100: सीधापन {t[1]:.2f}, {100 * t[2]:.0f}% दिन 20 के औसत के सही तरफ़, ADX {q.x['adx']:.0f}"))(tq(q)), "एक जैसे indicator को एक ही वोट; अलग जानकारी गिनें।", conf)
# ---------- 14 volatility ----------
yv = lambda x: x * 252 ** .5
def rvs(q): r = q.lr; return [float(yv(r[-k:].std())) for k in (10, 20, 60)]
def yz(q): o, c = np.log(q.o[1:] / q.c[:-1])[-30:], np.log(q.c / q.o)[-30:]; u, d = np.log(q.h / q.o)[-30:], np.log(q.l / q.o)[-30:]; k = .34 / 1.34; rs_ = (u * (u - c) + d * (d - c)).mean(); return float(yv((o.var() + k * c.var() + (1 - k) * rs_) ** .5))
def clus(q): r = abs(q.lr[-250:]); a = [corr(r[k:], r[:-k]) for k in (1, 5)]; return 0, f"बड़ी चाल के अगले दिन भी बड़ी चाल: मेल {a[0]:+.2f} (1 दिन), {a[1]:+.2f} (5 दिन): " + ("गुच्छे बनते हैं, बड़ी चाल के बाद stop चौड़ा रखें" if a[0] > .12 else "गुच्छे कमज़ोर")
def vreg(q): r = q.x["rg"]; return (0, f"अपने साल के {100 * r['pc']:.0f}% दिनों से ज़्यादा हलचल: " + ("तेज़ दौर" if r["pc"] > .75 else "शांत दौर" if r["pc"] < .25 else "आम दौर")) if r else (_ for _ in ()).throw(No("100 candle का इतिहास नहीं"))
def bb(q): m = float(q.c[-20:].mean()); s = float(q.c[-20:].std()); z = (q.px - m) / max(s, 1e-9); return (1 if z > 1 else -1 if z < -1 else 0), f"पट्टी {z2(m - 2 * s, m + 2 * s)}, भाव {z:+.1f} σ" + (": पट्टी के बाहर" if abs(z) > 2 else "")
def kc(q): e = float(q.ema(20)[-1]); return (1 if q.px > e + 2 * q.at else -1 if q.px < e - 2 * q.at else 0), f"{z2(e - 2 * q.at, e + 2 * q.at)}, भाव " + ("ऊपर निकला" if q.px > e + 2 * q.at else "नीचे निकला" if q.px < e - 2 * q.at else "अंदर")
def sqz(q):
    c = q.c; m = Q.sma(c, 20); s = Q.roll_std(c, 20); e = q.ema(20); on = np.nan_to_num(2 * s, nan=9e9) < 1.5 * q.a; k = 0
    while k < q.n - 21 and on[-1 - k]: k += 1
    if k: return 0, f"Bollinger {k} दिन से Keltner के अंदर: दबाव बन रहा है, दिशा टूटन बताएगी"
    j = next((i for i in range(1, 11) if on[-1 - i]), 0); d = q.c[-1] - q.c[-1 - j] if j else 0; return (sg(d) if j and abs(d) > .5 * q.at else 0), f"{j} दिन पहले सिकुड़न छूटी, भाव {up(d)}" if j else "अभी सिकुड़न नहीं"
def em(q):
    try: iv = q.oc["iv"]; w = "IV से"
    except No: iv = q.hv; w = "पुरानी हलचल से"
    f = lambda d: q.px * iv * (d / 252) ** .5; return 0, f"{w}: 1 दिन ±{rs(f(1))}, 5 दिन ±{rs(f(5))}, 20 दिन ±{rs(f(20))} (तीन में से दो बार इसी के अंदर)"
def vbrk(q): t = q.c[-2]; k = (q.c[-1] - t) / q.a[-2]; return (sg(k) if abs(k) > 1 else 0), f"आख़िरी दिन की चाल {k:+.1f} ATR: " + ("volatility breakout" if abs(k) > 1 else "ATR के अंदर")
def vrisk(q): r = q.r[-250:]; return 0, f"100 में 5 दिन {pc(-np.quantile(r, .05))} से ज़्यादा गिरावट; सबसे बुरा दिन {pc(-r.min())}; ₹1 लाख पर ₹{-np.quantile(r, .05) * 1e5:,.0f}"
def vsize(q): p = q.plan; one = q.E.anl.one() if q.E else 5000.; return 0, f"₹{one:,.0f} के जोखिम पर {int(one // p['R']):,} unit; हलचल दोगुनी हो तो {int(one // (2 * p['R'])):,}"
def skew(q): 
    try: return q.g(120)
    except No: a = q.cn[1]; d = a.atm * a.T ** .5; x, y = a.vol(a.F * math.exp(-d)), a.vol(a.F * math.exp(d)); return 0, f"नीचे का PUT {100 * x:.1f}%, ऊपर का CALL {100 * y:.1f}%: " + ("गिरावट का बीमा महँगा" if x > y + .01 else "ऊपर की माँग ज़्यादा" if y > x + .01 else "बराबर")
def smile(q): a = q.cn[0]; return 0, ", ".join(f"{100 * (x - 1):+.0f}%: {100 * a.vol(a.F * x):.1f}" for x in (.95, .97, 1, 1.03, 1.05)) + f" (expiry {a.e:%d-%m})"
def ivp(q, k):
    try: return q.g(k)
    except No: v = q.z.ivp if k == 115 else q.z.ivr; return 0, f"100 में {100 * v:.0f}: " + ("premium महँगा" if v > .7 else "premium सस्ता" if v < .3 else "आम")
dep(14,
"पिछले दिनों में भाव असल में कितना हिला।", lambda q: q.g(112), "option का भाव आगे कितनी हलचल मानता है।", lambda q: (0, f"{100 * q.oc['iv']:.1f}% सालाना; असली 20 दिन की {100 * q.hv:.1f}%: " + ("option महँगे" if q.oc["iv"] > 1.2 * q.hv else "option सस्ते" if q.oc["iv"] < .9 * q.hv else "ठीक दाम")), "gap और दिन की पूरी चाल जोड़कर (Yang-Zhang)।", lambda q: (0, f"30 दिन {100 * yz(q):.1f}% सालाना; सिर्फ़ close से 10/20/60 दिन: " + " / ".join(f"{100 * v:.1f}" for v in rvs(q))), "एक आम दिन की पूरी चाल; stop इसी से नापें।", lambda q: q.g(111), "आज की असली चाल, gap के साथ।", lambda q: (0, f"{rs(Q.true_range(q.h, q.l, q.c)[-1])}, ATR का {Q.true_range(q.h, q.l, q.c)[-1] / q.at:.1f} गुना"), "औसत से दो मानक विचलन की पट्टी।", bb, "औसत से दो ATR की पट्टी।", kc, "हलचल साल के निचले हिस्से में।", lambda q: q.g(119), "हलचल फैलना: चाल चल रही है।", lambda q: q.g(118), "Bollinger, Keltner के अंदर घुस जाए: दबाव।", sqz, "शांत, आम या तेज़ दौर; रणनीति इसी से बदले।", vreg, "बड़ी चाल के बाद बड़ी चाल आती है।", clus,
"नीचे का PUT ऊपर के CALL से कितना महँगा।", skew, "दूर के strike पर IV का मुस्कुराता आकार।", smile, "साल के कितने दिनों से IV ऊँची।", lambda q: ivp(q, 115), "साल के निचले और ऊँचे के बीच IV कहाँ।", lambda q: ivp(q, 114), "तीन में से दो बार भाव इसी दायरे में रहता है।", em, "एक दिन में एक ATR से ज़्यादा की चाल।", vbrk, "बुरे दिन में कितना जा सकता है।", vrisk, "हलचल ज़्यादा तो मात्रा कम; जोखिम वही।", vsize)
# ---------- 15 statistics ----------
def prob(q): p, s = tail(q); return 0, f"20 दिन बाद आज से ऊपर होने की संभावना, पुराने दिनों से {100 * p:.0f}% ({s} बार देखा)"
def tail(q): r = q.c[20:] / q.c[:-20] - 1; return float((r > 0).mean()), len(r)
def cond(q): e = q.ema(50); m = (q.c > e) == (q.px > e[-1]); n, a, b = q.after(m, 10); return (0), f"भाव 50 के औसत से {up(q.px - e[-1])} होने पर 10 दिन बाद {100 * a:.0f}% बार ऊपर; आम दिन {100 * b:.0f}% ({n} दिन): फ़र्क {100 * (a - b):+.0f}"
def bayes(q):
    L = [("50 के औसत", q.c > q.ema(50)), ("RSI 50", q.f["rsi"] > 50), ("20 दिन की चाल", np.r_[np.zeros(20, bool), q.c[20:] > q.c[:-20]])]; k = 10; y = q.c[k:] > q.c[:-k]; p = float(y[60:].mean()); o = p / (1 - p); W = []
    for n, m in L: z = m[-1]; a, b = ((m[60:-k] == z) & y[60:]).sum() + 5 * p, ((m[60:-k] == z) & ~y[60:]).sum() + 5 * (1 - p); f = (a / (y[60:].sum() + 5)) / (b / ((~y[60:]).sum() + 5)); o *= f ** .5; W.append(f"{n} {f:.2f}")
    z = o / (1 + o); return 0, f"शुरू {100 * p:.0f}%, सबूत जोड़कर {100 * z:.0f}% (10 दिन में ऊपर); हर सबूत का वज़न: " + ", ".join(W) + ". सबूत आपस में मिले-जुले हैं, इसलिए आधा वज़न"
def norm(q): r = q.lr[-250:]; z = (r - r.mean()) / r.std(); return 0, f"3σ से बड़ी चाल {int((abs(z) > 3).sum())} दिन (normal में {.0027 * len(z):.1f}), kurtosis {(z ** 4).mean():.1f} (normal में 3): " + ("मोटी पूँछ, normal मानना ख़तरनाक" if (z ** 4).mean() > 4 else "normal के पास")
def logn(q): s = q.hv * (20 / 252) ** .5; return 0, f"20 दिन बाद 95% दायरा {z2(q.px * math.exp(-1.96 * s - s * s / 2), q.px * math.exp(1.96 * s - s * s / 2))} (भाव शून्य से नीचे नहीं जाता, इसलिए lognormal)"
def covb(q): c, _, a, b = q.co(); s = np.cov(a[-120:], b[-120:]); return 0, f"NIFTY के साथ covariance {s[0, 1] * 1e4:.2f} (×10⁻⁴), beta {s[0, 1] / s[1, 1]:.2f}: NIFTY 1% चले तो यह औसतन {s[0, 1] / s[1, 1]:.1f}%"
def reg(q): t = np.arange(60.); y = np.log(q.c[-60:]); b, a = np.polyfit(t, y, 1); e = y - a - b * t; se = e.std() / (t.std() * 60 ** .5); return (sg(b) if abs(b / se) > 6 else 0), f"60 दिन में रोज़ {pp(b, 2)}, R² {corr(t, y) ** 2:.2f}; आज रेखा से {e[-1] / e.std():+.1f} σ"
def lrc(q): t = np.arange(100.); y = q.c[-100:]; b, a = np.polyfit(t, y, 1); e = (y - a - b * t).std(); m = a + b * 99; return 0, f"100 दिन का channel {z2(m - 2 * e, m + 2 * e)}, बीच {rs(m)}, ढाल {up(b)}; भाव {(q.px - m) / e:+.1f} σ"
def ttest(q, k=20): r = q.r[-250:]; t = float(r.mean() / r.std() * len(r) ** .5); p = 2 * Nc(-abs(t)); return t, p
def cint(q): r = q.r[-250:]; m, s = r.mean() * 250, r.std() / 250 ** .5 * 250; return 0, f"साल की औसत चाल {pp(m, 0)}, 95% भरोसे का दायरा {pp(m - 1.96 * s, 0)} से {pp(m + 1.96 * s, 0)}: इतना चौड़ा कि आगे का दावा कमज़ोर"
def rules(q):
    """The app's own setups on this very name's candles: trades in R after costs."""
    S = AM.signals(q.o, q.h, q.l, q.c, q.v if q.vol else None); return S
def rec(q):
    """A plain trend rule on this name (close over the 20 days before, 3 ATR trail): trades in units of risk, after 0.26% costs."""
    if hasattr(q, "_rec"): return q._rec
    R = []; D = []; i = 60; hh = Q.prior_max(q.h, 20); ll = Q.prior_min(q.l, 20)
    while i < q.n - 2:
        s = 1 if q.c[i] > hh[i] else -1 if q.c[i] < ll[i] else 0
        if not s: i += 1; continue
        e = q.o[i + 1]; r = 2 * q.a[i]; st = e - s * r; b = e; j = i + 1
        while j < q.n - 1:
            if ((q.l[j] if s > 0 else q.h[j]) - st) * s <= 0: break
            b = max(b, q.c[j]) if s > 0 else min(b, q.c[j]); v = b - s * 3 * q.a[j]; st = max(st, v) if s > 0 else min(st, v); j += 1
        x = st if ((q.l[j] if s > 0 else q.h[j]) - st) * s <= 0 else q.c[j]; R.append(((x - e) * s - .0026 * e) / r); D.append(i); i = max(j, i + 1)
    q._rec = np.array(R), np.array(D); return q._rec
def need(q, k=8):
    R = rec(q)[0]
    if len(R) < k: raise No(f"इस नाम पर आज़माने को सौदे कम ({len(R)})")
    return R
def dd(R): e = np.cumsum(R); return float((np.maximum.accumulate(np.r_[0, e])[1:] - e).max())
RW = "20 दिन की टूटन का नियम, इसी नाम पर"
def mc(q): R = need(q); g = np.random.default_rng(5).choice(R, (2000, 50)); e = g.sum(1); return 0, f"{RW}: 50 सौदे 2,000 बार फेंटे; {100 * (e > 0).mean():.0f}% बार फ़ायदा, बीच का नतीजा {np.median(e):+.1f} जोखिम, बुरा 5% {np.quantile(e, .05):+.1f}"
def sharp(q): r = q.r[-250:]; d = r[r < 0]; return 0, f"इसे साल भर रखने पर Sharpe {(r.mean() * 250 - .06) / (r.std() * 250 ** .5):+.2f}, Sortino {(r.mean() * 250 - .06) / max((np.minimum(r, 0) ** 2).mean() ** .5 * 250 ** .5, 1e-9):+.2f} (6% ब्याज घटाकर)"
def halves(q): R = need(q, 10); k = len(R) // 2; return R[:k], R[k:]
def valid(q): R = need(q); t = float(R.mean() / max(R.std(), 1e-9) * len(R) ** .5); return 0, f"{RW}: {len(R)} सौदे, औसत {R.mean():+.2f}, t = {t:+.1f}: " + ("मायने रखता है" if t > 2 else "संयोग हो सकता है" if t > 0 else "फ़ायदा नहीं")
def over(q):
    R = []
    for k in (10, 15, 20, 30, 40, 55):
        h, l = Q.prior_max(q.h, k), Q.prior_min(q.l, k); s = np.where(q.c > h, 1, np.where(q.c < l, -1, 0)); s = np.array([0] * q.n) + s
        p = 0; P = []
        for i in range(q.n - 1): p = s[i] or p; P.append(p * q.lr[i])
        P = np.array(P)[60:]; m = len(P) // 2; R.append((k, P[:m].sum(), P[m:].sum()))
    b = max(R, key=lambda z: z[1]); o = sorted(R, key=lambda z: -z[2]); return 0, f"पहले आधे में सबसे अच्छा {b[0]} दिन वाला नियम ({pp(b[1], 0)}); बाद के आधे में वह {[z[0] for z in o].index(b[0]) + 1}वें स्थान पर ({pp(b[2], 0)}): " + ("टिका" if o.index(b) < 2 else "चुनाव संयोग था, यही overfitting है")
def oos(q): a, b = halves(q); return 0, f"{RW}: पहला आधा {a.mean():+.2f} ({len(a)} सौदे), बिना देखा आधा {b.mean():+.2f} ({len(b)})"
dep(15,
"पुराने दिनों में कितनी बार क्या हुआ; भविष्य की गारंटी नहीं।", prob, "कोई शर्त पूरी हो तब की संभावना, आम दिनों से मिलाकर।", cond, "नया सबूत आए तो पुरानी संभावना बदलें।", bayes, "रोज़ की चाल घंटी के आकार में है या नहीं।", norm, "भाव का आगे का दायरा।", logn, "रोज़ की आम चाल।", lambda q: q.g(155), "मानक विचलन का वर्ग; जोड़ने-घटाने में काम आता है।", lambda q: (0, f"रोज़ {q.lr[-60:].var() * 1e4:.2f} (×10⁻⁴), सालाना {q.lr[-60:].var() * 252:.3f}"), "औसत से कितने σ दूर।", lambda q: q.g(158), "NIFTY के साथ चलता है या अलग।", lambda q: q.g(156), "साथ चलने की मात्रा; beta यहीं से।", covb, "सीधी रेखा में रोज़ की चाल।", reg, "रेखा के आसपास की पट्टी।", lrc,
"क्या औसत चाल शून्य से अलग है।", lambda q: (lambda t: (0, f"साल की औसत चाल शून्य है, यह मानें तो t = {t[0]:+.1f}: " + ("ख़ारिज" if t[1] < .05 else "ख़ारिज नहीं कर सकते")))(ttest(q)), "p 0.05 से कम हो तभी मायने रखता है; बहुत नियम आज़माएँ तो और सख़्ती।", lambda q: (0, f"p = {ttest(q)[1]:.2f}: " + ("मायने रखता है" if ttest(q)[1] < .05 else "संयोग भी हो सकता है")), "अंदाज़ा नहीं, दायरा बोलें।", cint, "औसतन हर सौदे से कितना, जोखिम के गुना में।", lambda q: (0, f"{RW}: हर सौदा औसतन {need(q).mean():+.2f} जोखिम, {len(need(q))} सौदे, खर्च काटकर"), "कितने सौदे जीते; अकेले इसका मतलब नहीं।", lambda q: (0, f"{RW}: {100 * (need(q) > 0).mean():.0f}% जीते; औसत जीत {need(q)[need(q) > 0].mean() if (need(q) > 0).any() else 0:.1f}, औसत हार {need(q)[need(q) <= 0].mean() if (need(q) <= 0).any() else 0:.1f}"), "कुल जीत ÷ कुल हार; 1 से ऊपर चाहिए।", lambda q: (0, f"{RW}: {need(q)[need(q) > 0].sum() / max(-need(q)[need(q) <= 0].sum(), 1e-9):.2f}"), "जीत कितनी बड़ी, हार कितनी छोटी।", lambda q: (0, f"{RW}: सबसे बड़े तीन {', '.join(f'{x:+.1f}' for x in sorted(need(q))[::-1][:3])}; सबसे बुरे तीन {', '.join(f'{x:+.1f}' for x in sorted(need(q))[:3])}"), "वही सौदे अलग क्रम में आएँ तो क्या हो।", mc, "सबसे ऊपर से सबसे नीचे तक की गिरावट।", lambda q: (0, q.g(160)[1] + f"; {RW} में {dd(need(q)):.1f} जोखिम"), "जोखिम के हिसाब से कमाई।", sharp, "सौदे कम हों तो नतीजा संयोग हो सकता है।", valid, "पुराने भाव पर सबसे अच्छा नियम आगे अक्सर नहीं टिकता।", over, "जिस हिस्से पर नियम नहीं बना, उस पर परखें।", oos)
# ---------- 16 indicators ----------
def fam(q, K, w): L = [(k, q.G[k]) for k in K if k in q.G and q.G[k][2] == "ok"]; a, b = sum(z[0] > 0 for _, z in L), sum(z[0] < 0 for _, z in L); return (sg(a - b, len(L) / 3) if L else 0), f"{len(L)} में {a} ऊपर, {b} नीचे ({w})"
def kama(q, n=10):
    c = q.c; ch = np.abs(c[n:] - c[:-n]); vo = np.convolve(np.abs(np.diff(c)), np.ones(n), "valid"); er = np.r_[np.zeros(n), ch / np.maximum(vo, 1e-9)]; k = (er * (2 / 3 - 2 / 31) + 2 / 31) ** 2; y = c.copy()
    for i in range(1, len(c)): y[i] = y[i - 1] + k[i] * (c[i] - y[i - 1])
    return y, er
def kamat(q): y, e = kama(q); s = (y[-1] - y[-4]) / q.at; return (sg(q.px - y[-1]) if abs(s) > .1 and s * (q.px - y[-1]) > 0 else 0), f"KAMA {rs(y[-1])}, भाव {up(q.px - y[-1])}; चाल का सीधापन {e[-1]:.2f}: " + ("औसत तेज़ चल रहा" if e[-1] > .5 else "उलझा बाज़ार, औसत लगभग रुका")
def fib(q):
    W = q.W4 if len(q.W4) > 1 else q.W2
    if len(W) < 2: raise No("दो बड़े मोड़ नहीं")
    a, b = W[-2][1], W[-1][1]; L = {f: b - f * (b - a) for f in (.382, .5, .618, .786)}; k = min(L, key=lambda f: abs(L[f] - q.px)); return 0, f"{rs(a)} → {rs(b)} की वापसी: " + ", ".join(f"{100 * f:.0f}% {rs(p)}" for f, p in L.items()) + (f"; भाव {100 * k:.0f}% के पास" if abs(L[k] - q.px) < .4 * q.at else "")
def piv(q): H, L, C = q.h[-1], q.l[-1], q.c[-1]; p = (H + L + C) / 3; return 0, f"अगले सत्र के लिए Pivot {rs(p)}, R1 {rs(2 * p - L)}, R2 {rs(p + H - L)}, S1 {rs(2 * p - H)}, S2 {rs(p - H + L)}"
def bread(q): r = q.env("bw"); return sg(r["sc"], .2), r["w"][0] + "; " + r["w"][2]
def custom(q): z = [(q.px - q.ema(50)[-1]) / q.at / 3, (q.f["rsi"][-1] - 50) / 25, (q.c[-1] / q.c[-21] - 1) / max(q.hv / 12 ** .5, 1e-9)] + ([(q.x["ud"] - 1)] if q.vol else []); s = 100 * float(np.tanh(np.mean(z))); return sg(s, 30), f"{s:+.0f}: ट्रेंड, RSI, चाल" + (", मात्रा" if q.vol else "") + " को एक पैमाने पर लाकर औसत"
def lagm(q): 
    e = q.ema(50); s = np.sign(q.c - e); X_ = [i for i in range(60, q.n - 1) if s[i] != s[i - 1]]; L = []
    for i in X_: j = i - 20 + int((q.l if s[i] > 0 else -q.h)[i - 20:i + 1].argmin()); L.append(abs(q.c[i] - (q.l[j] if s[i] > 0 else q.h[j])) / q.a[i])
    return 0, f"50 का औसत कटने तक भाव मोड़ से औसतन {np.mean(L):.1f} ATR चल चुका होता है ({len(L)} बार): indicator पीछे चलता है" if L else "औसत नहीं कटा"
def filt(q): e = q.ema(200) if q.n >= 200 else q.ema(100); h = Q.prior_max(q.h, 20); m = q.c > h; f = lambda k: q.after(k, 10); a, b = f(m & (q.c > e)), f(m & (q.c <= e)); return 0, f"20 दिन की ऊपरी टूटन: बड़े औसत के ऊपर {a[0]} दिन में {100 * a[1]:.0f}%, नीचे {b[0]} दिन में {100 * b[1]:.0f}% बार 10 दिन बाद ऊपर"
def optim(q):
    R = []
    for k in (7, 14, 21, 28): r = Q.rsi(q.c, k); n, a, b = q.after(r > 60, 10); R.append((a - b, k, n))
    b = max(R); return 0, "RSI 60 के ऊपर, 10 दिन बाद: " + ", ".join(f"{k} दिन {100 * d:+.0f}" for d, k, n in R) + " अंक आम से; सबसे अच्छी setting चुनना ही overfitting है, 14 पर टिके रहें"
dep(16,
"ट्रेंड वाले: औसत, ADX, Supertrend।", lambda q: fam(q, (41, 42, 43, 44, 45, 46, 48, 127, 130), "औसत, DI, Supertrend, SAR"), "ज़ोर वाले: RSI, MACD, Stochastic। ये आपस में एक ही बात कहते हैं।", lambda q: fam(q, (121, 122, 123, 124, 125, 126), "RSI, MACD, Stochastic, CCI, %R"), "मात्रा वाले: OBV, VPT, Up/Down।", lambda q: fam(q, (97, 98, 99, 100), "Up/Down, VPT, OBV, टूटन"), "हलचल वाले: दिशा नहीं, आकार बताते हैं।", lambda q: (0, "ATR: " + q.g(111)[1] + "; Bollinger: " + q.g(116)[1]), "कितने शेयर साथ चल रहे हैं।", bread, "बड़े order VWAP के आसपास टुकड़ों में डाले जाते हैं।", lambda q: q.g(128), "ATR से पीछे चलता stop; कटे तो ट्रेंड बदला।", lambda q: q.g(127), "बादल के ऊपर तेज़ी, नीचे मंदी, अंदर कुछ नहीं।", lambda q: q.g(129), "वापसी के आम स्तर; ये जादू नहीं, जगह हैं।", fib, "कल के भाव से आज के स्तर।", piv, "ATR से stop, लक्ष्य और मात्रा।", lambda q: (0, f"1.5 ATR का stop {rs(q.px - q.d * 1.5 * q.at)}, 3 ATR का लक्ष्य {rs(q.px + q.d * 3 * q.at)} ({up(q.d)} के लिए)"), "सीधे बाज़ार में तेज़, उलझे में धीमा।", kamat, "कई बातों को एक पैमाने पर लाकर अपना indicator।", custom,
"RSI और भाव का अलग चलना।", lambda q: (lambda L: (L[0][1] if L else 0, "; ".join(f"{'सीधा' if a == 'regular' else 'छिपा'}: {up(s)}" for a, s, *_ in L) or "30 दिन में नहीं"))(q.dv), "अलग परिवारों का कुल अंक।", conf, "इशारा आने तक कितनी चाल निकल चुकी होती है।", lagm, "बड़े ट्रेंड की छलनी लगाने से क्या बदला।", filt, "setting बदलकर पुराने पर अच्छा दिखाना आसान है।", optim)
# ---------- 17 breakouts ----------
def bstruct(q): hi, lo, w, e = box(q, 20); return 0, f"20 दिन का डिब्बा {z2(lo, hi)}; भाव ऊपरी किनारे से {(hi - q.px) / q.at:.1f} ATR, निचले से {(q.px - lo) / q.at:.1f} ATR"
def lvbrk(q, s):
    P = q.x["hi"] if s > 0 else q.x["lo"]; r = q.brk; t = f"अगली {'रुकावट' if s > 0 else 'सहारा'} {rs(P[0])}, {abs(P[0] - q.px) / q.at:.1f} ATR" if P else f"{up(s)} जाँचा हुआ स्तर नहीं"
    return (s if r and r["s"] == s and r["now"] and q.n - 1 - r["t"] <= 10 else 0), (f"{rs(r['p'])} {q.ago(r['t'])} टूटा, {'टिका है' if r['now'] else 'वापस आ गया'}; " if r and r["s"] == s else "") + t
def tline(q):
    L, sh = q.lines
    if not L: raise No("ट्रेंड रेखा के लिए मोड़ कम")
    a = [x["b"][1] for x in L]; v = 1 if q.px > a[0] and q.c[-6] <= a[0] + .5 * q.at else -1 if q.px < a[1] and q.c[-6] >= a[1] - .5 * q.at else 0; return v, f"ऊपरी रेखा आज {rs(a[0])}, निचली {rs(a[1])}; भाव " + ("ऊपरी के पार" if q.px > a[0] else "निचली के नीचे" if q.px < a[1] else "बीच में")
def pbrk_(q): d = [b for b in q.shp if b["done"]]; sh = q.lines[1]; return (d[-1]["s"] if d else 0), (f"{d[-1]['n']} पूरा, {rs(d[-1]['p'])} टूटा" if d else "कोई आकृति टूटकर पूरी नहीं हुई") + (f"; बन रही: {sh.split(':')[0]}" if sh else "")
def orb(q): return q.g(60)
def nr(q): k = 7 if nar(q, 7) else 4 if nar(q, 4) else 0; return 0, f"NR{k}: {rs(q.h[-1])} के ऊपर या {rs(q.l[-1])} के नीचे निकले तो चाल. अकेला NR पुरानी जाँच में शेयरों पर फ़ायदा नहीं दे पाया" if k else "आज NR4 या NR7 नहीं"
def vcp(q):
    p = float(q.f["pivot"][-1]) or float(q.f["pivot"][-2]); return (1 if p and q.px > p else 0), f"VCP बना है, pivot {rs(p)}" + (", टूट चुका" if q.px > p else "") if p else "VCP नहीं: तीन घटते दायरे, चढ़ते तले और सूखती मात्रा चाहिए"
def cbrk(q): b = q.brk; s = q.x["brk"]; return s, f"सिकुड़न {up(s)} टूटी" if s else "अभी सिकुड़ा हुआ, टूटन बाकी" if q.x["sq"] else "सिकुड़न वाली टूटन नहीं"
def ret(q): b = q.brk; return (0, "30 दिन में टूटन नहीं") if not b else ((b["s"] if b["ret"] and b["now"] else 0), f"{rs(b['p'])}: " + (("लौटकर छुआ और टिका: दूसरी entry" if b["now"] else "लौटा और टूट गया") if b["ret"] else "अभी दोबारा छूने नहीं आया"))
def fb(q, s): v, w = fail(q); b = q.brk; return (v if b and b["s"] == s else 0), w if b and b["s"] == s else f"{'ऊपर की' if s > 0 else 'नीचे की'} टूटन 30 दिन में नहीं"
def trap(q):
    k = n = 0; H = Q.prior_max(q.h, 20)
    for t in range(60, q.n - 6):
        if q.c[t] > H[t] and q.c[t - 1] <= H[t - 1]: n += 1; k += bool((q.c[t + 1:t + 6] < H[t]).any())
    return 0, f"इस नाम में ऊपर की {n} टूटन में {k} ({100 * k / n:.0f}%) पाँच दिन में वापस अंदर आ गईं" if n > 4 else (0, "टूटन कम हैं")[1]
def accp(q): b = q.brk; return (0, "30 दिन में टूटन नहीं") if not b else ((b["s"] if b["held"] >= 2 and not b["back"] else 0), f"{rs(b['p'])} के पार {b['held'] - (b['back'] and b['held'] - b['back'] + 1)} दिन बंद: " + ("माना गया" if b["held"] >= 2 and not b["back"] else "अभी दो दिन की पुष्टि नहीं" if not b["back"] else "नहीं माना गया"))
def fprob(q): b, p, w = q.bq(); return 0, f"इस टूटन का अंक {p:.0f}/100; " + trap(q)[1]
def bqs(q): b, p, w = q.bq(); return (b["s"] if p >= 60 and b["now"] else 0), f"{rs(b['p'])} {up(b['s'])}, {q.ago(b['t'])}: {p:.0f}/100" + (f" ({', '.join(w)} अच्छे)" if w else "")
def rsb(q): c, _, a, b = q.co(); r = np.cumsum(a - b); s = 1 if r[-1] >= r[-60:].max() - 1e-9 else -1 if r[-1] <= r[-60:].min() + 1e-9 else 0; return s, f"NIFTY से 60 दिन में {pp(r[-1] - r[-60])}: " + ("ताक़त का नया ऊँचा" if s > 0 else "ताक़त का नया निचला" if s < 0 else "बीच में")
dep(17,
"डिब्बा, किनारा, धक्का, टिकना: चारों चाहिए।", bstruct, "रुकावट के पार close।", lambda q: lvbrk(q, 1), "सहारे के नीचे close।", lambda q: lvbrk(q, -1), "दायरे से बाहर निकलना।", lambda q: (lambda b: (b["s"] if b and b["now"] and q.n - 1 - b["t"] <= 5 else 0, f"{rs(b['p'])} {up(b['s'])}, {q.ago(b['t'])}" if b else "30 दिन में नहीं"))(q.brk), "ट्रेंड रेखा के पार।", tline, "आकृति की गर्दन टूटे।", pbrk_, "मात्रा 1.5 गुना से ज़्यादा।", lambda q: q.g(100), "तेज़ candle के साथ टूटन।", lambda q: (lambda b: (b["s"] if b and b["big"] > 1.2 and b["pos"] > .7 and b["now"] else 0, f"टूटन की candle {b['big']:.1f} ATR, बंद किनारे से {100 - 100 * b['pos']:.0f}% दूर" if b else "30 दिन में टूटन नहीं"))(q.brk), "NIFTY के मुकाबले ताक़त नए ऊँचे पर।", rsb, "पहले 30 मिनट का दायरा टूटे।", orb, "4 या 7 दिन की सबसे छोटी candle।", nr, "घटते दायरे, सूखती मात्रा: VCP।", vcp, "सिकुड़न के बाद की टूटन।", cbrk, "टूटा स्तर लौटकर छुए और टिके।", ret,
"ऊपर टूटकर वापस अंदर।", lambda q: fb(q, 1), "नीचे टूटकर वापस अंदर।", lambda q: fb(q, -1), "इस नाम में टूटन कितनी बार फँसाती है।", trap, "पार दो दिन बंद हो।", accp, "टूटन के फेल होने का पुराना रिकॉर्ड।", fprob, "मात्रा, close, फैलाव, सिकुड़न, ट्रेंड: अंक।", bqs)
# ---------- 18 reversals ----------
def rv(q): a, b = q.rev[1], q.rev[-1]; return a, b
def trev(q): e = q.ema(50); k = int((np.diff(np.sign(q.c[-15:] - e[-15:])) != 0).sum()); s = sg(q.c[-1] - e[-1]); o = np.mean((q.c[-60:-15] - e[-60:-15]) * s < 0); return (s if o > .7 and k <= 2 and (q.c[-5:] - e[-5:]).min() * s > 0 or (o > .7 and k <= 2 and (q.c[-5:] - e[-5:]).max() * s > 0 and s < 0) else 0), f"60 में से पहले के {100 * o:.0f}% दिन भाव 50 के औसत के उल्टी तरफ़ था; अब {up(s)}: " + ("ट्रेंड पलटा" if o > .7 else "पलटा नहीं")
def srev(q): e = q.Ev[-2:]; ok = len(e) == 2 and e[0]["n"] == "CHoCH" and e[1]["n"] == "BOS" and q.n - 1 - e[1]["i"] < 30; return (e[1]["s"] if ok else 0), "CHoCH और फिर उसी तरफ़ BOS: ढाँचा पलटा" if ok else "ढाँचा पलटने के दोनों क़दम पूरे नहीं"
def mrev(q): m, s = q.macd; h = m - s; k = np.sign(h[-1]) != np.sign(h[-4]); return (sg(h[-1]) if k else 0), f"MACD {'तीन दिन में ' + up(h[-1]) + ' पलटा' if k else 'नहीं पलटा'}; RSI {q.f['rsi'][-4]:.0f} से {q.f['rsi'][-1]:.0f}"
def erev(q): z = q.x["ph"]; b = q.body[-1]; return ((-1 if z == "exup" and b < 0 else 1 if z == "exdn" and b > 0 else 0), q.g(50)[1] + ("; और candle उल्टी हुई" if (z == "exup" and b < 0) or (z == "exdn" and b > 0) else ""))
def dbl(q): L = [b for b in q.shp if b["n"].startswith("Double")]; return (L[-1]["s"] if L and L[-1]["done"] else 0), f"{L[-1]['n']}, गर्दन {rs(L[-1]['p'])}: " + ("टूटी, पक्का" if L[-1]["done"] else "अभी नहीं टूटी") if L else "नहीं"
def hs(q): L = [b for b in q.shp if "shoulders" in b["n"]]; return (L[-1]["s"] if L and L[-1]["done"] else 0), f"{L[-1]['n']}, गर्दन {rs(L[-1]['p'])}: " + ("टूटी" if L[-1]["done"] else "अभी नहीं टूटी") if L else "नहीं"
def fauc(q):
    H, L = q.h[-21:-1].max(), q.l[-21:-1].min(); a, b = q.h[-1] > H and q.c[-1] < H, q.l[-1] < L and q.c[-1] > L; return (-1 if a else 1 if b else 0), f"20 दिन के {'ऊँचे' if a else 'निचले'} के पार कोई नहीं मिला, वापस बंद" if a or b else "किनारे पर नीलामी फेल नहीं हुई"
def rconf(q): a, b = rv(q); s = 1 if a[0] > b[0] else -1; p, w = (a if s > 0 else b); return (s if len(w) >= 3 else 0), f"{len(w)} अलग निशान {up(s)}: " + (", ".join(w) or "कोई नहीं") + (": पुष्टि" if len(w) >= 3 else "; तीन चाहिए")
def rinv(q): a, b = rv(q); s = 1 if a[0] > b[0] else -1; return 0, f"{up(s)} पलटने की बात {rs(q.l[-10:].min() if s > 0 else q.h[-10:].max())} के {'नीचे' if s > 0 else 'ऊपर'} जाते ही ग़लत"
def early(q): e = q.ev(q.E1, "CHoCH"); k = q.n - 1 - e["i"] if e else 99; return (e["s"] if k <= 5 and e["s"] != q.t4 else 0), f"छोटा ढाँचा {k} दिन पहले {up(e['s'])} पलटा" + ("; बड़े के उल्टे: शुरुआती इशारा, ग़लत भी निकलता है" if e["s"] != q.t4 else "; बड़े की तरफ़ ही") if e else "नहीं"
def rvp(q):
    if not q.W4: raise No("बड़ा मोड़ नहीं")
    a = q.W4[-2][1] if len(q.W4) > 1 else q.o[0]; b = q.W4[-1][1]; r = abs(q.px - b) / max(abs(b - a), 1e-9); return 0, f"पिछली बड़ी चाल का {100 * r:.0f}% लौटा: " + ("आम वापसी" if r < .5 else "गहरी वापसी, ध्यान दें" if r < .79 else "वापसी से ज़्यादा, पलटाव जैसा")
def rprob(q): a, b = rv(q); return (1 if a[0] >= 50 and b[0] < 30 else -1 if b[0] >= 50 and a[0] < 30 else 0), f"ऊपर पलटने का अंक {a[0]}/100, नीचे का {b[0]}/100"
dep(18,
"बड़े औसत के दूसरी तरफ़ टिकना।", trev, "CHoCH और फिर BOS।", srev, "stop उड़ाकर पलटना।", lambda q: q.g(75), "बड़ी मात्रा का अंत।", climax, "MACD और RSI का मुड़ना।", mrev, "बहुत दूर भागकर उल्टी candle।", erev, "RSI divergence।", lambda q: divs(q, "regular"), "दो बराबर मोड़ और गर्दन।", dbl, "तीन मोड़, बीच वाला सबसे बाहर।", hs, "किनारे के पार कोई ख़रीदार-बिकवाल न मिले।", fauc, "तीन अलग निशान।", rconf, "कहाँ ग़लत साबित होंगे, पहले तय करें।", rinv, "सबसे छोटा ढाँचा सबसे पहले पलटता है।", early, "आधी से कम वापसी आम है।", rvp, "निशान जोड़कर दोनों तरफ़ का अंक; संभावना का दावा नहीं।", rprob)
# ---------- 19 regimes ----------
def cls(q):
    r = q.x["rg"]
    if not r: raise No("100 candle का इतिहास नहीं")
    return {"T": "ट्रेंड"}.get(r["st"], str(r["st"])), r
def td(q):
    """Side of a trend: strong ADX, and structure and DI agree on the side."""
    s = sg(q.x["dip"] - q.x["dim"]); return s if q.x["adx"] > 25 and s == q.tr else 0
def reacc(q, s):
    m = 40; hi, lo = q.h[-m:].max(), q.l[-m:].min(); b = q.c[-m] / q.c[max(0, q.n - m - 60)] - 1; w = (hi - lo) / q.at; ok = b * s > .1 and w < 9; return (s if ok else 0), f"40 दिन के दायरे से पहले {pp(b)} की चाल, दायरा {w:.1f} ATR: " + (("ऊपर" if s > 0 else "नीचे") + " के ट्रेंड के बीच का ठहराव" if ok else "ऐसा नहीं")
def mrk(q, s): e = [q.ema(k)[-1] for k in (20, 50)]; ok = (q.px - e[0]) * s > 0 and (e[0] - e[1]) * s > 0 and q.tr == s; return (s if ok else 0), "भाव, 20, 50 और ढाँचा सब " + (up(s) if ok else "एक तरफ़ नहीं")
def meanr(q): r = q.lr[-120:]; a = corr(r[1:], r[:-1]); x = np.log(q.c[-120:]); y = x - x.mean(); b = corr(y[1:], y[:-1]); hl = -math.log(2) / math.log(b) if 0 < b < 1 else 99; z = (q.px - q.c[-20:].mean()) / q.c[-20:].std(); return 0, f"औसत की तरफ़ आधा लौटने में करीब {hl:.0f} दिन; अभी {z:+.1f} σ दूर: " + ("लौटने वाला खेल ठीक" if hl < 12 and abs(z) > 1.5 else "लौटने वाला खेल नहीं")
def momr(q): a = q.c[-1] / q.c[-127] - 1 if q.n > 127 else q.c[-1] / q.c[0] - 1; b = q.c[-1] / q.c[-21] - 1; return (1 if a > .1 and b > 0 else -1 if a < -.1 and b < 0 else 0), f"6 महीने {pp(a)}, 1 महीना {pp(b)}: " + ("momentum का दौर" if a * b > 0 and abs(a) > .1 else "momentum नहीं")
def rtrans(q): f = lambda e: (np.std(q.lr[e - 20:e]), abs(q.c[e - 1] / q.c[e - 21] - 1)); a, b = f(q.n - 1), f(q.n - 21); r = a[0] / max(b[0], 1e-9); return 0, f"एक महीने में हलचल {r:.1f} गुना, चाल {pc(b[1])} से {pc(a[1])}: " + ("दौर बदल रहा है, मात्रा घटाएँ" if r > 1.5 or r < .6 else "दौर वही है")
def hmm(q):
    if q.hist: raise No("सिर्फ़ चलती ऐप में")
    r = q.lr[-250:] * 100; m = np.array([[r.mean() + .05, .7 * r.std()], [r.mean() - .05, 1.5 * r.std()]]); P = np.array([[.95, .05], [.05, .95]])
    for _ in range(25):          # two-state Gaussian hidden Markov model, Baum-Welch
        B = np.exp(-.5 * ((r[:, None] - m[:, 0]) / m[:, 1]) ** 2) / m[:, 1] + 1e-12; A = np.zeros_like(B); C = np.zeros(len(r)); A[0] = .5 * B[0]; C[0] = A[0].sum(); A[0] /= C[0]
        for t in range(1, len(r)): A[t] = (A[t - 1] @ P) * B[t]; C[t] = A[t].sum(); A[t] /= C[t]
        Z = np.ones_like(B)
        for t in range(len(r) - 2, -1, -1): Z[t] = P @ (B[t + 1] * Z[t + 1]) / C[t + 1]
        g = A * Z; g /= g.sum(1, keepdims=True); x = sum(np.outer(A[t], B[t + 1] * Z[t + 1]) * P / C[t + 1] for t in range(len(r) - 1)); P = x / x.sum(1, keepdims=True); m[:, 0] = (g * r[:, None]).sum(0) / g.sum(0); m[:, 1] = np.maximum(((g * (r[:, None] - m[:, 0]) ** 2).sum(0) / g.sum(0)) ** .5, .05)
    k = int(A[-1].argmax()); w = "शांत" if m[k, 1] == m[:, 1].min() else "उथल-पुथल"; return 0, f"Hidden Markov: {100 * A[-1, k]:.0f}% भरोसे से {w} दौर (रोज़ ±{m[k, 1]:.1f}%); यह दौर औसतन {1 / max(1 - P[k, k], 1e-3):.0f} दिन चलता है"
def adapt(q):
    x = q.x; r = x["rg"]; t = td(q); hi = bool(r and r["pc"] > .75); w = ("ट्रेंड के साथ: वापसी पर entry, ATR से trailing" if t else "सिकुड़न: दोनों किनारों की टूटन का इंतज़ार" if x["sq"] else "दायरा: किनारों पर काम; option में hedge वाली बिक्री" if x["adx"] < 18 else "इंतज़ार: न ट्रेंड, न साफ़ दायरा") + ("; हलचल तेज़ है, मात्रा आधी" if hi else ""); return t, w
dep(19,
"एक तरफ़ चलता बाज़ार: वापसी पर घुसें।", lambda q: (td(q), f"ADX {q.x['adx']:.0f}, ज़ोर {up(q.x['dip'] - q.x['dim'])}, ढाँचा {w1[q.tr]}: " + ("ट्रेंड है" if td(q) else "ट्रेंड नहीं माना")), "आगे-पीछे चलता बाज़ार: किनारों पर काम।", lambda q: (0, f"ADX {q.x['adx']:.0f}: " + yn(q.x["adx"] < 20) + ". " + box(q)[3].__format__(".2f") + " सीधापन"), "दिशा नहीं, सिर्फ़ झटके।", lambda q: (0, yn(bool(q.x["rg"] and q.x["rg"]["pc"] > .75 and q.x["adx"] < 25)) + ": तेज़ हलचल और बिना ट्रेंड"), "शांत बाज़ार: option सस्ते, चाल की तैयारी।", lambda q: (0, yn(bool(q.x["rg"] and q.x["rg"]["pc"] < .25)) + (f"; अपने साल के {100 * q.x['rg']['pc']:.0f}वें स्थान पर" if q.x["rg"] else "")), "तेज़ बाज़ार: मात्रा घटाएँ, stop चौड़ा।", lambda q: (0, yn(bool(q.x["rg"] and q.x["rg"]["pc"] > .75)) + (f"; अपने साल के {100 * q.x['rg']['pc']:.0f}वें स्थान पर" if q.x["rg"] else "")), "गिरावट के बाद चुपचाप ख़रीद।", lambda q: ad(q, 1), "ऊँचाई पर चुपचाप बिक्री।", lambda q: ad(q, -1), "चढ़ाई के बीच का ठहराव।", lambda q: reacc(q, 1), "गिरावट के बीच का ठहराव।", lambda q: reacc(q, -1), "चढ़ने का दौर।", lambda q: mrk(q, 1), "गिरने का दौर।", lambda q: mrk(q, -1),
"भाव औसत पर लौटता है या नहीं।", meanr, "जो चढ़ा वह और चढ़े, ऐसा दौर।", momr, "दुनिया जोखिम ले रही है या बच रही है।", lambda q: (lambda r: (sg(r["sc"], .2), "; ".join(r["w"][:2])))(q.env("ro")), "दौर बदलते समय सबसे ज़्यादा नुकसान होता है।", rtrans, "Hidden Markov: गणित से दौर की पहचान।", hmm, "दौर देखकर रणनीति चुनें।", adapt)
# ---------- 20 patterns ----------
def shape(q, *K): s = q.lines[1]; ok = s and any(k in s for k in K); return (1 if ok and ("Ascending" in s or "Falling" in s or "Channel ऊपर" in s) else -1 if ok and ("Descending" in s or "Rising" in s or "Channel नीचे" in s) else 0), s if ok else "नहीं; अभी " + (s.split(":")[0] if s else "कोई साफ़ आकृति नहीं")
def flag(q):
    for k in range(4, 16):
        i = q.n - 1 - k; 
        for m in (4, 6, 8, 10):
            p = q.c[i] - q.c[i - m]
            if abs(p) > 3 * q.a[i - m]:
                s = 1 if p > 0 else -1; b = (q.c[i] - q.l[i:].min()) if s > 0 else (q.h[i:].max() - q.c[i]); w = q.h[i + 1:].max() - q.l[i + 1:].min()
                if b < .5 * abs(p) and w < .6 * abs(p) and (q.c[i] - q.c[-1]) * s > -.3 * abs(p): return (s if (q.c[-1] - (q.h[i:-1].max() if s > 0 else q.l[i:-1].min())) * s > 0 else 0), f"{m} दिन में {abs(p) / q.at:.1f} ATR का डंडा {up(s)}, फिर {k} दिन का {'pennant' if q.rng[-3:].mean() < .7 * q.rng[i:i + 3].mean() else 'flag'}; {rs(q.h[i:].max() if s > 0 else q.l[i:].min())} टूटे तो आगे"
    return 0, "नहीं: पहले तेज़ डंडा, फिर छोटा ठहराव चाहिए"
def cup(q):
    for m in (50, 70, 90, 120):
        if q.n < m + 20: continue
        y = q.c[-m:]; a, z = y[:m // 6].max(), y[-m // 5:].max(); lo = y[m // 5:-m // 5].min(); d = 1 - lo / a
        if abs(z / a - 1) < .04 and .12 < d < .38 and m // 5 < int(y.argmin()) < m - m // 5: h = (z - q.l[-m // 6:].min()) / max(a - lo, 1e-9); return (1 if q.px > max(a, z) else 0), f"{m} दिन का कप, गहराई {pc(d)}, किनारा {rs(max(a, z))}; " + ("handle बना" if .05 < h < .4 else "handle नहीं बना") + ("; टूट चुका" if q.px > max(a, z) else "")
    return 0, "नहीं"
def xabcd(q):
    W = q.W2[-5:]
    if len(W) < 5: raise No("पाँच मोड़ नहीं")
    x, a, b, c, d = (w[1] for w in W); f = lambda u, v: abs(u) / max(abs(v), 1e-9); return dict(ab=f(b - a, a - x), bc=f(c - b, b - a), cd=f(d - c, c - b), ad=f(d - a, a - x)), W
HP = dict(Gartley=(.618, .786), Butterfly=(.786, 1.27), Bat=(.45, .886), Crab=(.5, 1.618))
def harm(q, n=None):
    r, W = xabcd(q); ok = [k for k, (u, v) in HP.items() if abs(r["ab"] / u - 1) < .1 and abs(r["ad"] / v - 1) < .08]; s = -W[-1][2]; t = f"AB {r['ab']:.2f}, BC {r['bc']:.2f}, CD {r['cd']:.2f}, AD {r['ad']:.2f}"
    if n: return (s if n in ok else 0), (f"बना, पलटने की जगह {rs(W[-1][1])}; " if n in ok else f"नहीं (चाहिए AB {HP[n][0]}, AD {HP[n][1]}); ") + t
    return (s if ok else 0), (", ".join(ok) if ok else "चारों में से कोई नहीं") + "; " + t
def abcd(q): r, W = xabcd(q); a, b, c, d = (w[1] for w in W[1:]); k = abs(d - c) / max(abs(b - a), 1e-9); ok = .9 < k < 1.12 and .5 < r["bc"] < .9; return (-W[-1][2] if ok else 0), f"CD, AB की {k:.2f} गुना, BC {r['bc']:.2f}: " + ("ABCD बना" if ok else "नहीं")
def ell(q):
    W = q.W2[-6:]
    if len(W) < 6: raise No("छह मोड़ नहीं")
    p = [w[1] for w in W]; s = 1 if p[1] > p[0] else -1; w1_, w3, w5 = ((p[i + 1] - p[i]) * s for i in (0, 2, 4)); ok = [(p[2] - p[0]) * s > 0, w3 >= min(w1_, w5) and w3 > 0, (p[4] - p[1]) * s > 0]; return s, ok, p
def ellt(q): s, ok, p = ell(q); return 0, f"आख़िरी पाँच चालें {up(s)}: तीन पक्के नियमों में {sum(ok)} पूरे" + (": पाँच लहर जैसी, अब उल्टी वापसी संभव" if all(ok) else ": impulse नहीं") + ". गिनती अलग लोग अलग करते हैं"
def corrw(q): s, ok, p = ell(q); a, b, c = abs(p[-4] - p[-3]), abs(p[-3] - p[-2]), abs(p[-2] - p[-1]); return 0, ("Impulse: पाँच चालें नियम पर" if all(ok) else f"Corrective: आख़िरी तीन चालें {a / q.at:.1f}, {b / q.at:.1f}, {c / q.at:.1f} ATR") + (", C और A बराबर" if .85 < c / max(a, 1e-9) < 1.15 and not all(ok) else "")
def wolfe(q):
    W = q.W2[-5:]
    if len(W) < 5: raise No("पाँच मोड़ नहीं")
    (i1, p1, s1, _), (i2, p2, *_), (i3, p3, *_), (i4, p4, *_), (i5, p5, *_) = W; s = -s1; ln = p1 + (p3 - p1) * (i5 - i1) / max(i3 - i1, 1); ok = (p3 - p1) * s < 0 and (p4 - p2) * s < 0 and (p4 - p1) * s > 0 and (p5 - ln) * s < 0 and abs(p4 - p3) < abs(p2 - p1); t = p1 + (p4 - p1) * (q.n - 1 - i1) / max(i4 - i1, 1); return (s if ok else 0), f"बना: बिंदु 5 {rs(p5)}, निशाना 1-4 रेखा {rs(t)}" if ok else "पाँच बिंदु नियम पर नहीं बैठते"
def wyck(q):
    m = 60; hi, lo = q.h[-m:-10].max(), q.l[-m:-10].min(); w = (hi - lo) / q.at
    if w > 12: return 0, f"60 दिन का दायरा {w:.0f} ATR: Wyckoff का दायरा नहीं"
    a = q.l[-10:].min() < lo and q.c[-1] > lo; b = q.h[-10:].max() > hi and q.c[-1] < hi; return (1 if a else -1 if b else 0), f"दायरा {z2(lo, hi)}: " + ("Spring: नीचे निकलकर लौटा" if a else "Upthrust: ऊपर निकलकर लौटा" if b else "ऊपर निकला, markup" if q.px > hi else "नीचे निकला, markdown" if q.px < lo else "अभी दायरे में")
def pfail(q): 
    n = k = 0
    for t in range(120, q.n - 10, 5):
        for b in X.shapes([w for w in q.W2 if w[3] <= t], q.c[:t + 1], q.a[t]):
            if b["done"]: n += 1; k += (q.c[t + 10] - q.c[t]) * b["s"] < 0
    return (n, k)
def pf1(q): n, k = pfail(q); return 0, f"इस नाम में पूरी हुई आकृतियों में {100 * k / n:.0f}% दस दिन बाद उल्टी तरफ़ थीं ({n} बार देखा)" if n > 5 else f"पूरी हुई आकृतियाँ कम ({n})"
def pval(q): n, k = pfail(q); p = 1 - k / n if n else 0; return 0, f"सही तरफ़ {100 * p:.0f}%, भरोसे का दायरा ±{196 * (p * (1 - p) / n) ** .5:.0f}: " + ("सिक्के से अलग" if n and abs(p - .5) > 1.96 * (.25 / n) ** .5 else "सिक्का उछालने से अलग साबित नहीं") if n > 5 else "जाँच के लिए आकृतियाँ कम"
dep(20,
"रेखाओं से बनी आकृति।", lambda q: (0, q.lines[1] or "कोई साफ़ आकृति नहीं"), "एक तरफ़ सिकुड़ता तिकोना।", lambda q: shape(q, "triangle"), "तेज़ चाल के बाद छोटा ठहराव।", flag, "दोनों रेखाएँ एक तरफ़, पर सिकुड़ती।", lambda q: shape(q, "wedge"), "दो समानांतर रेखाएँ।", lambda q: shape(q, "Channel"), "आमने-सामने के स्तर।", lambda q: shape(q, "Range"), "गोल तला और छोटा हत्था।", cup, "तीन शिखर, बीच वाला ऊँचा।", hs, "Fibonacci अनुपात पर बने पाँच मोड़।", harm, "AB 0.618, AD 0.786।", lambda q: harm(q, "Gartley"), "AB 0.786, AD 1.27।", lambda q: harm(q, "Butterfly"), "AB 0.45, AD 0.886।", lambda q: harm(q, "Bat"), "AB 0.5, AD 1.618।", lambda q: harm(q, "Crab"), "CD, AB के बराबर।", abcd,
"तीन पक्के नियम: 2 शुरू से नीचे नहीं, 3 सबसे छोटी नहीं, 4 और 1 नहीं मिलें।", ellt, "पाँच की चाल ट्रेंड, तीन की वापसी।", corrw, "पाँच बिंदु; निशाना 1-4 रेखा।", wolfe, "दायरा, फिर spring या upthrust।", wyck, "आकृति पूरी होकर भी कितनी बार फेल।", pf1, "संयोग से बेहतर है या नहीं।", pval)
