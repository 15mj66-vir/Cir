"""Analysis tools, departments 1 to 11: structure, larger timeframes, liquidity, smart money, supply and demand, order flow, order book, volume, volume profile, VSA. One row a topic of the owner's list (anal_names.json), in its order: how it is read, and the function that reads it. A function gives (word, text), a text alone (no word), or raises No."""
import numpy as np
import chartx as X, dept as G, quant as Q
from analctx import No, rs, sg, w1, up, pc, pp, cr, yn, corr, prof
T = {}
def dep(no, *L): T[no] = [(L[i], L[i + 1]) for i in range(0, len(L), 2)]
z2 = lambda a, b: f"{rs(a)} से {rs(b)}"
def none(v, t): raise No(t)
def turn(L, s, big=""): q = next((x for x in reversed(L) if x["s"] == s), None); return q or none(0, f"अभी {big}{'शिखर' if s > 0 else 'तला'} पक्का नहीं बना")
def name_(q, n, s):
    k = turn(q.L, 1 if n[1] == "H" else -1); hit = k["n"] == n; return (s if hit else 0), (f"हाँ: {rs(k['p'])}, {q.ago(k['i'])}" if hit else f"अभी नहीं; आख़िरी मोड़ {k['n']} {rs(k['p'])}")
def seq(L): return " → ".join(x["n"] for x in L[-4:]) or "मोड़ नहीं बने"
def strong(q, s):
    """Strong: the turn whose move broke the opposite turn. Weak: it did not."""
    R = []
    for x in [z for z in q.L if z["s"] == s][-3:]: R.append((x, any(e["s"] == -s and e["i"] > x["i"] and e["f"] < x["i"] for e in q.Ev)))
    return R
def strength(q, s, want):
    R = [x for x, k in strong(q, s) if k == want]; n = "शिखर" if s > 0 else "तला"
    if not R: return 0, f"हाल के तीन में ऐसा {n} नहीं"
    x = R[-1]; return 0, f"{rs(x['p'])}, {q.ago(x['i'])}: " + (f"इससे निकली चाल ने सामने का मोड़ तोड़ा, इसलिए यह {n} टिकने की उम्मीद ज़्यादा" if want else f"यह सामने का मोड़ नहीं तोड़ पाया, इसलिए इसके पार के stop निशाना बन सकते हैं")
def fail(q):
    b = q.brk
    if not b: return 0, "30 दिन में 20 दिन वाला स्तर नहीं टूटा"
    return (-b["s"] if b["back"] and not b["now"] else 0), f"{rs(b['p'])} की {up(b['s'])} टूटन {q.ago(b['t'])}: " + (f"{b['back']} दिन बाद भाव वापस अंदर आया, " + ("और अभी अंदर है: टूटन झूठी निकली" if not b["now"] else "फिर बाहर निकल गया") if b["back"] else "अब तक टिकी है")
def box(q, n=40):
    hi, lo = float(q.h[-n:].max()), float(q.l[-n:].min()); w = (hi - lo) / q.at; e = abs(q.c[-1] - q.c[-n]) / max(np.abs(np.diff(q.c[-n:])).sum(), 1e-9); return hi, lo, w, float(e)
def rangeS(q): hi, lo, w, e = box(q); return f"40 दिन: {z2(lo, hi)}, {w:.1f} ATR चौड़ा. " + ("दायरा है: भाव आगे-पीछे ज़्यादा, आगे कम बढ़ा" if e < .2 else "दायरा नहीं, चाल एक तरफ़ है") + f" (सीधापन {e:.2f})"
def expand(q):
    a = [abs(x[1] - y[1]) for x, y in zip(q.W2[-4:], q.W2[-3:])]
    if len(a) < 3: raise No("मोड़ कम हैं")
    return "पिछली तीन चालें " + ", ".join(f"{x / q.at:.1f}" for x in a) + " ATR: " + ("फैल रहा ढाँचा" if a[0] < a[1] < a[2] else "सिकुड़ रहा ढाँचा" if a[0] > a[1] > a[2] else "न फैलता, न सिकुड़ता")
def sync(q):
    T = q.k["T"]; L = [(n, T[k]) for k, n in ((11, "महीना"), (12, "हफ़्ता"), (13, "दिन"), (14, "4 घंटे"), (15, "1 घंटा")) if k in T]; a = sum(v > 0 for _, v in L); b = sum(v < 0 for _, v in L); return (1 if a == len(L) else -1 if b == len(L) else 0), ", ".join(f"{n} {w1[v]}" for n, v in L) + ": " + ("सब एक साथ" if max(a, b) == len(L) else "आपस में मेल नहीं")
def disp(q): d = q.x["sv"]["dp"]; return (d["s"], f"{up(d['s'])}, शरीर {d['b']} ATR, {d['ago']} candle पहले") if d else (0, "5 candle में कोई तेज़ धक्का नहीं")
def regime(q):
    if q.t4 == q.tr and q.tr: return q.tr, f"बड़ा और मुख्य ढाँचा दोनों {w1[q.tr]}: ट्रेंड"
    if q.t4 and q.tr == -q.t4: return 0, f"बड़ा ढाँचा {w1[q.t4]}, मुख्य {w1[q.tr]}: वापसी या पलटने की तैयारी"
    return 0, "साफ़ ट्रेंड नहीं: दायरा"
dep(1,
"बाज़ार ऊँचे-नीचे मोड़ों से चलता है; उनका क्रम ही ट्रेंड है। यही सबसे पहले पढ़ें।", regime,
"तीन पैमाने: बड़ा (4 ATR), मुख्य (2 ATR), छोटा (1 ATR)। छोटा हमेशा बड़े के अंदर पढ़ें।", lambda q: (q.t4, f"बड़ा {w1[q.t4]}, मुख्य {w1[q.tr]}, छोटा {w1[q.t1]}"),
"बाहर का ढाँचा: बड़े मोड़ों का दायरा। असली दिशा यही तय करता है।", lambda q: (q.t4, f"{w1[q.t4]}: {seq(q.L4)}"),
"अंदर का ढाँचा: बड़े दायरे के भीतर के छोटे मोड़। entry का समय बताता है, दिशा नहीं।", lambda q: (q.t1, f"{w1[q.t1]}: {seq(q.L1)}"),
"जिस मोड़ के बाद भाव कम से कम 4 ATR उल्टा चला, वह बड़ा मोड़ है।", lambda q: "बड़ा शिखर " + (rs(turn(q.L4, 1)["p"]) if any(x["s"] > 0 for x in q.L4) else "नहीं") + ", बड़ा तला " + (rs(turn(q.L4, -1)["p"]) if any(x["s"] < 0 for x in q.L4) else "नहीं"),
"जिस मोड़ के बाद भाव 1 ATR ही उल्टा चला, वह छोटा मोड़ है। अकेले इस पर सौदा नहीं।", lambda q: f"छोटा शिखर {rs(turn(q.L1, 1)['p'])}, छोटा तला {rs(turn(q.L1, -1)['p'])}",
"नया शिखर पिछले से ऊँचा: ख़रीदार आगे बढ़ रहे हैं।", lambda q: name_(q, "HH", 1),
"नया तला पिछले से ऊँचा: गिरावट में ख़रीद जल्दी आ रही है।", lambda q: name_(q, "HL", 1),
"नया शिखर पिछले से नीचा: चढ़ाई में बिक्री जल्दी आ रही है।", lambda q: name_(q, "LH", -1),
"नया तला पिछले से नीचा: बेचने वाले आगे बढ़ रहे हैं।", lambda q: name_(q, "LL", -1),
"ट्रेंड की तरफ़ का मोड़ close से टूटे तो BOS। सिर्फ़ बत्ती निकलना टूटना नहीं।", lambda q: q.say(q.ev(q.Ev, "BOS")),
"ट्रेंड के उल्टे तरफ़ का मोड़ टूटे तो CHoCH: बदलाव का पहला इशारा, पुष्टि नहीं।", lambda q: q.say(q.ev(q.Ev, "CHoCH")),
"CHoCH बड़ी candle के साथ हो और उसके बाद उसी तरफ़ BOS आए, तब MSS।", lambda q: (lambda e: (0, "पूरा MSS नहीं") if not e else (e["s"] if q.n - 1 - e["i"] < 40 else 0, f"{up(e['s'])} पलटा और उसी तरफ़ BOS से पक्का हुआ, {q.ago(e['i'])}"))(next((b for a, b in zip(q.Ev[-6:], q.Ev[-5:]) if a["n"] == "CHoCH" and b["n"] == "BOS" and a["s"] == b["s"] and abs(q.body[a["i"]]) > .7 * q.a[a["i"]]), None)),
"टूटन के साथ बड़ी, भरी हुई candle चाहिए; धीमी टूटन पर भरोसा कम।", disp,
"जिस मोड़ से ट्रेंड का आख़िरी BOS निकला, वह protected है। टूटा तो ट्रेंड टूटा।", lambda q: q.g(30),
"जो मोड़ सामने वाला मोड़ नहीं तोड़ पाया वह कमज़ोर है; भाव अक्सर वहीं लौटता है।", lambda q: (0, "शिखर: " + strength(q, 1, False)[1] + " | तला: " + strength(q, -1, False)[1]),
"जिस मोड़ ने सामने वाला मोड़ तोड़ा वह मज़बूत है; stop इसके पार रखें।", lambda q: (0, "शिखर: " + strength(q, 1, True)[1] + " | तला: " + strength(q, -1, True)[1]),
"एक ही तरफ़ लगातार BOS: ट्रेंड चल रहा है।", lambda q: (lambda k: (q.tr if k > 1 else 0, f"{w1[q.tr]} की तरफ़ लगातार {k} टूटन"))(next((i for i, e in enumerate(reversed(q.Ev)) if e["s"] != q.tr), len(q.Ev))),
"पलटना तब मानें जब CHoCH, उल्टा BOS और मोड़ों का क्रम, तीनों बदलें।", lambda q: (lambda e, s: (0, "पलटने का कोई इशारा नहीं") if not e or q.n - 1 - e["i"] > 25 else (e["s"], f"CHoCH {up(e['s'])}, {q.ago(e['i'])}; क्रम {s}: " + ("पक्का हो रहा है" if (e["s"] > 0) == (s.endswith(("HH", "HL"))) else "क्रम अभी नहीं बदला")))(q.ev(q.Ev, "CHoCH"), seq(q.L)),
"स्तर टूटकर भाव वापस अंदर बंद हो: फँसे लोग उल्टी चाल देते हैं।", fail,
"जब भाव आगे-पीछे ज़्यादा और आगे कम बढ़े: किनारों पर काम, बीच में नहीं।", rangeS,
"चालें बड़ी होती जाएँ तो फैलता ढाँचा (बेचैनी), छोटी होती जाएँ तो सिकुड़ता (तैयारी)।", expand,
"वही आकार हर पैमाने पर: तीनों पैमाने एक तरफ़ हों तो ढाँचा मज़बूत।", lambda q: (lambda t: (sg(sum(t), 2), f"तीन में से {sum(x > 0 for x in t)} पैमाने ऊपर, {sum(x < 0 for x in t)} नीचे"))((q.t4, q.tr, q.t1)),
"महीने से घंटे तक सब एक तरफ़ हों, तभी 'मेल' मानें।", sync,
"ढाँचा सही तब तक, जब तक protected स्तर के पार close न हो। वही सौदे का भी अंत है।", lambda q: (lambda p: (0, "ढाँचा साफ़ नहीं, इसलिए ग़लत साबित होने का स्तर भी नहीं") if not p else (0, f"{w1[q.tr]} वाला ढाँचा {rs(p)} के {'नीचे' if q.tr > 0 else 'ऊपर'} close होते ही ख़त्म; अभी {abs(q.px - p) / q.at:.1f} ATR दूर"))(q.k["prot"]))
def prev(b, nm):
    def f(q):
        B = getattr(q, b)
        if len(B[3]) < 3: raise No(f"{nm} की candle कम हैं")
        H, L = B[1][-2], B[2][-2]; return (1 if q.px > H else -1 if q.px < L else 0), f"{z2(L, H)}; भाव " + ("ऊपर निकला" if q.px > H else "नीचे निकला" if q.px < L else "अंदर")
    return f
def swmap(q):
    a = np.maximum(Q.wilder(Q.true_range(*q.wk[1:4]), 14), 1e-9); W = X.swings(q.wk[1], q.wk[2], a, 1.5)
    if len(W) < 3: raise No("हफ़्ते के मोड़ कम हैं")
    return "हफ़्ते के मोड़: " + " → ".join(f"{'शिखर' if z[2] > 0 else 'तला'} {rs(z[1])}" for z in W[-4:])
def multi(q):
    b = q.E and q.E.htf.read(q.s)
    if not b: b = dict(big=dict(hi=float(q.h.max()), lo=float(q.l.min()), years=q.n / 248))
    b = b["big"]; return (1 if q.px > .98 * b["hi"] else -1 if q.px < 1.02 * b["lo"] else 0), f"{b['years']:.0f} साल में ऊँचा {rs(b['hi'])} (भाव {pc(1 - q.px / b['hi'])} नीचे), निचला {rs(b['lo'])} (भाव {pc(q.px / b['lo'] - 1)} ऊपर)"
def hbrk(q):
    c, h, l = q.wk[3], q.wk[1], q.wk[2]
    if len(c) < 15: raise No("हफ़्ते कम हैं")
    for t in range(len(c) - 2, len(c) - 7, -1):
        for s, p in ((1, h[t - 10:t].max()), (-1, l[t - 10:t].min())):
            if (c[t] - p) * s > 0: ok = (c[t + 1:-1] - p) * s > 0; return (s if ok.all() else 0), f"10 हफ़्ते का {rs(p)} {up(s)} टूटा, {len(c) - 1 - t} हफ़्ते पहले; " + ("उसके बाद हर हफ़्ता पार बंद हुआ: टिकी" if ok.all() and len(ok) else "अगले हफ़्ते की पुष्टि बाकी" if not len(ok) else "वापस अंदर आ गया")
    return 0, "5 हफ़्तों में 10 हफ़्ते वाला स्तर नहीं टूटा"
def hrev(q):
    a = np.maximum(Q.wilder(Q.true_range(*q.wk[1:4]), 14), 1e-9); E = X.structure(X.swings(q.wk[1], q.wk[2], a, 1.5), q.wk[3])[1]; e = next((e for e in reversed(E) if e["n"] == "CHoCH"), None); k = len(q.wk[3]) - 1 - e["i"] if e else 99; return (e["s"] if k <= 6 else 0), f"हफ़्ते पर CHoCH {up(e['s'])}, {k} हफ़्ते पहले" + ("" if k <= 6 else "; पुराना") if e else "हफ़्ते पर पलटने का इशारा नहीं"
def conflict(q):
    T = q.k["T"]; b, s = [T[k] for k in (11, 12) if k in T], [T[k] for k in (13, 14, 15) if k in T]; B, S = sg(sum(b)), sg(sum(s)); return B if B == S else 0, "बड़ा " + w1[B] + ", छोटा " + w1[S] + ": " + ("टकराव नहीं" if B == S and B else "बड़े की दिशा मानें; छोटा उसी तरफ़ मुड़े तब entry" if B else "बड़ी दिशा साफ़ नहीं, इसलिए रुकें")
def ltf(q): p = q.plan; return 0, f"दिशा {up(q.d)}. पहले भाव {rs(q.px - q.d * .6 * q.at)} के पास लौटे या {rs(q.h[-1] if q.d > 0 else q.l[-1])} टूटे, फिर 5-15 मिनट पर उसी तरफ़ CHoCH आए, तब entry; stop {rs(p['st'])}"
dep(2,
"महीने का ट्रेंड सबसे भारी है; इसके उल्टे लंबे सौदे से बचें।", lambda q: q.g(11), "हफ़्ते का ढाँचा swing सौदों की दिशा तय करता है।", lambda q: q.g(12), "दिन का ट्रेंड: 10 और 30 दिन के औसत के साथ।", lambda q: q.g(13),
"4 घंटे और 1 घंटा: entry की तैयारी यहीं दिखती है।", lambda q: (lambda a, b: (a[0] if a[0] == b[0] else 0, a[1] + "; " + b[1]))(q.g(14), q.g(15)),
"बड़े timeframe की गिनती से एक ही रुझान; साफ़ न हो तो 'कोई रुझान नहीं' भी जवाब है।", lambda q: (lambda t: (sg(t, 1), f"महीना, हफ़्ता, दिन और ढाँचा मिलाकर {t:+d}: " + ("ऊपर का रुझान" if t > 1 else "नीचे का रुझान" if t < -1 else "कोई साफ़ रुझान नहीं")))(sum(q.k["T"].get(k, 0) for k in (11, 12, 13)) + q.tr),
"हफ़्ते के पक्के मोड़ नक्शे की तरह: लक्ष्य और stop इन्हीं से।", swmap, "हफ़्ते-महीने के demand/supply, दिन वाले से भारी होते हैं।", lambda q: q.g(20),
"जिन भावों से बाज़ार कई बार लौटा, वे बड़े सहारा और रुकावट हैं।", lambda q: (0, "नीचे " + (", ".join(map(rs, q.x["lo"][:2])) or "नहीं") + "; ऊपर " + (", ".join(map(rs, q.x["hi"][:2])) or "नहीं, रास्ता खुला")),
"कल का ऊँचा-नीचा: आज के सबसे ज़्यादा देखे जाने वाले स्तर।", lambda q: (lambda a, b: (a[0] or b[0], f"ऊँचा {a[1]}; निचला {b[1]}"))(q.g(55), q.g(56)),
"पिछले हफ़्ते के किनारे के पार टिकना ताक़त है, पार जाकर लौटना stop उड़ाना।", prev("wk", "हफ़्ते"), "पिछले महीने के किनारे: positional सौदों के लक्ष्य।", prev("mo", "महीने"), "पिछली तिमाही के किनारे: बड़े फंड का नक्शा।", prev("qt", "तिमाही"),
"कई साल का ऊँचा-नीचा: पार निकले तो ऊपर कोई फँसा हुआ नहीं।", multi, "बड़े दायरे का निचला आधा सस्ता, ऊपरी महँगा। यह जगह है, संकेत नहीं।", lambda q: q.g(19),
"इस हफ़्ते की चाल अगर आम हफ़्ते से बड़ी है तो दायरा फैल रहा है।", lambda q: (lambda r: f"इस हफ़्ते का दायरा आम हफ़्ते का {r:.1f} गुना: " + ("फैल चुका, पीछा न करें" if r > 1.3 else "अभी जगह बाकी" if r < .7 else "आम"))(float((q.wk[1][-1] - q.wk[2][-1]) / max(np.mean(q.wk[1][-11:-1] - q.wk[2][-11:-1]), 1e-9))),
"बड़े मोड़ों के पार stop जमा होते हैं; भाव उनकी तरफ़ खिंचता है।", lambda q: "ऊपर: " + q.g(17)[1] + "; नीचे: " + q.g(18)[1],
"बड़ी टूटन अगले हफ़्ते के close से पक्की होती है।", hbrk, "हफ़्ते पर CHoCH आए, तभी बड़े पलटाव की बात करें।", hrev, "टकराव हो तो बड़ा जीतता है; छोटा सिर्फ़ समय बताता है।", conflict, "दिशा बड़े से, entry छोटे से, stop छोटे के मोड़ के पार।", ltf)
def inext(q): return 0, f"60 दिन का बाहरी दायरा {z2(q.l[-60:].min(), q.h[-60:].max())}; अंदर का आख़िरी मोड़ {q.L1[-1]['n']} {rs(q.L1[-1]['p'])}" if q.L1 else "अंदर के मोड़ नहीं"
def pull(q): 
    if not q.t4: return 0, "बड़ी दिशा साफ़ नहीं, इसलिए वापसी या पलटाव कहना ठीक नहीं"
    return (q.t4, f"बड़ा ढाँचा {w1[q.t4]}, अंदर का भी वही: ट्रेंड की चाल") if q.t1 == q.t4 else (0, f"बड़ा {w1[q.t4]}, अंदर का {w1[q.t1]}: बड़ा मोड़ टूटने तक इसे वापसी ही मानें")
def ifail(q):
    E = [e for e in q.E1[-6:]]
    for a, b in zip(E, E[1:]):
        if a["s"] != b["s"] and b["i"] - a["i"] <= 6 and q.n - 1 - b["i"] <= 15: return b["s"], f"अंदर की {up(a['s'])} टूटन {b['i'] - a['i']} दिन में उलट गई, {q.ago(b['i'])}"
    return 0, "हाल में अंदर का ढाँचा फेल नहीं हुआ"
def comp(q): r = lambda m: float(q.h[-m:].max() - q.l[-m:].min()); k = r(10) / max(r(50), 1e-9); return f"10 दिन का दायरा 50 दिन के दायरे का {100 * k:.0f}%: " + ("ढाँचा सिकुड़ा हुआ" if k < .4 else "सिकुड़ा नहीं")
def micro(q): r = q.m5["r"] or none(0, "5 मिनट का ढाँचा नहीं"); s = r["st"]; return (s[1] if s[0] == s[1] else 0), r["W"]["io"].split(";")[0]
def trans(q):
    L = [e["s"] for e in q.Ev[-5:]]
    if len(L) < 3: raise No("टूटन कम हैं")
    k = sum(a != b for a, b in zip(L, L[1:])); return f"पिछली {len(L)} बड़ी टूटन में {k} बार दिशा बदली: " + ("ढाँचा बदलने के दौर में है" if k >= 2 else "ढाँचा एक तरफ़ टिका है")
def false_(q):
    k = b = 0
    for e, g in zip(q.E1, q.E1[1:]): k += 1; b += g["s"] != e["s"] and g["i"] - e["i"] <= 8
    if k < 5: raise No("छोटी टूटन कम हैं")
    return f"इस नाम में छोटी टूटन में से {100 * b / k:.0f}% आठ दिन में उलट गईं ({k} में {b}): " + ("छोटी टूटन पर भरोसा कम" if b / k > .35 else "छोटी टूटन अक्सर टिकती हैं")
dep(3,
"बड़े दायरे के अंदर 1 ATR के मोड़।", lambda q: (q.t1, f"{w1[q.t1]}: {seq(q.L1)}"), "4 ATR के मोड़: दायरे की बाहरी दीवार।", lambda q: (q.t4, f"{w1[q.t4]}: {seq(q.L4)}"),
"अंदर की टूटन ट्रेंड की तरफ़: entry का समय।", lambda q: q.say(q.ev(q.E1, "BOS"), 10), "बाहर की टूटन: असली दिशा की पुष्टि।", lambda q: q.say(q.ev(q.E4, "BOS"), 60), "अंदर का CHoCH: वापसी शुरू या ख़त्म।", lambda q: q.say(q.ev(q.E1, "CHoCH"), 10), "बाहर का CHoCH: बड़ा ट्रेंड बदलने का इशारा।", lambda q: q.say(q.ev(q.E4, "CHoCH"), 60),
"दायरे के अंदर के छोटे मोड़ों के stop; पहले यही उठते हैं।", lambda q: q.g(77), "दायरे के बाहर के stop; बड़ी चाल का निशाना।", lambda q: q.g(78),
"भाव अंदर की liquidity से बाहर की, फिर वापस अंदर की तरफ़ चलता है।", inext, "बाहर का मोड़ टूटे बिना, अंदर का बदलना सिर्फ़ वापसी है।", pull, "अंदर की टूटन तुरंत उलटे तो उल्टी तरफ़ की ताक़त दिखती है।", ifail,
"दायरा सिकुड़े तो बड़ी चाल की तैयारी; दिशा टूटन बताएगी।", comp, "5 मिनट का ढाँचा: सिर्फ़ उसी दिन के लिए।", micro, "छोटा ढाँचा मुख्य के अंदर, मुख्य बड़े के अंदर बैठे तो साफ़ नक्शा।", lambda q: (q.t4 if q.t4 == q.tr == q.t1 else 0, ("तीनों एक ही तरफ़ बैठे हैं" if q.t4 == q.tr == q.t1 else "एक-दूसरे के अंदर उल्टे चल रहे हैं") + f": बड़ा {w1[q.t4]}, मुख्य {w1[q.tr]}, छोटा {w1[q.t1]}"),
"हर परत का अपना स्तर: सबसे पास वाला पहले टूटेगा।", lambda q: (0, "; ".join(f"{n} {'तला' if t > 0 else 'शिखर'} {rs(turn(L, -1 if t > 0 else 1)['p'])}" for n, L, t in (("छोटा", q.L1, q.t1), ("मुख्य", q.L, q.tr), ("बड़ा", q.L4, q.t4)) if t and any(x["s"] == (-1 if t > 0 else 1) for x in L)) or "साफ़ परत नहीं"),
"टूटन बार-बार दिशा बदले तो बाज़ार बदलाव के दौर में है।", trans, "अंदर और बाहर एक तरफ़ हों तो सौदे की दिशा मज़बूत।", lambda q: (q.t4 if q.t4 == q.t1 else 0, "दोनों एक तरफ़: " + w1[q.t4] if q.t4 == q.t1 and q.t4 else "दोनों अलग तरफ़: मेल नहीं"), "इस नाम की छोटी टूटन कितनी बार झूठी निकली, यही उसकी पहचान है।", false_)
# ---------- 4 liquidity ----------
def sweeps(q, k=40):
    """Every raid of a 20-day edge in the last k days: day, side it turned to, level, what came in 3 days."""
    R = []
    for t in range(max(21, q.n - k), q.n):
        for s, p in ((1, q.l[t - 20:t].min()), (-1, q.h[t - 20:t].max())):
            if ((q.l[t] < p) if s > 0 else (q.h[t] > p)) and (q.c[t] - p) * s > 0: R.append((t, s, float(p), float((q.c[min(q.n - 1, t + 3)] - q.c[t]) * s / q.a[t])))
    return R
def grab(q):
    R = sweeps(q)
    if not R: return 0, "40 दिन में किसी 20 दिन वाले किनारे के stop नहीं उठे"
    t, s, p, x = R[-1]; w = (min(q.o[t], q.c[t]) - q.l[t] if s > 0 else q.h[t] - max(q.o[t], q.c[t])) / q.rng[t]; return (s if q.n - 1 - t <= 5 and w > .4 else 0), f"{rs(p)} के {'नीचे' if s > 0 else 'ऊपर'} से {q.ago(t)} लौटा, बत्ती candle की {100 * w:.0f}%: " + ("साफ़ grab" if w > .4 else "कमज़ोर")
def raid(q): R = sweeps(q, 120); n = len(R); return (0, "120 दिन में एक भी नहीं") if not n else (0, f"120 दिन में {n} बार किनारे के stop उड़े; उसके 3 दिन में {100 * sum(x > .5 for *_, x in R) / n:.0f}% बार आधा ATR से ज़्यादा पलटा")
def induce(q):
    b = q.k["prot"]
    if not b or not q.L1: raise No("ढाँचा साफ़ नहीं")
    s = -1 if q.d > 0 else 1; p = [x["p"] for x in q.L1[-5:] if x["s"] == s and (x["p"] - b) * q.d > 0 and (q.px - x["p"]) * q.d > 0]; return 0, f"{rs(p[-1])} का छोटा मोड़ असली स्तर {rs(b)} से पहले पड़ता है: जल्दी घुसने वालों के stop यहीं होंगे" if p else "असली स्तर से पहले कोई लुभाने वाला मोड़ नहीं"
def void(q): return q.g(80)
def ltrap(q): v, w = fail(q); return v, w
def reprice(q):
    F = [g for g in q.fvg if q.n - 1 - g[3] <= 10]; 
    if not F: return 0, "10 दिन में भाव छलाँग लगाकर नए दाम पर नहीं गया"
    g = F[-1]; return (g[0] if g[4] == 0 else 0), f"{q.ago(g[3])} भाव {up(g[0])} नए दाम पर गया, बीच की जगह {z2(g[1], g[2])} " + ("अब तक भरी नहीं" if g[4] == 0 else "भर चुकी")
def pools(q): A, B = q.x["sv"]["up"], q.x["sv"]["dn"]; return A, B
def target(q): A, B = pools(q); L = A if q.d > 0 else B; return 0, f"{up(q.d)} का अगला निशाना {rs(L[0][0])}, {abs(L[0][0] - q.px) / q.at:.1f} ATR दूर" + (f"; उसके बाद {rs(L[1][0])}" if len(L) > 1 else "") if L else f"{up(q.d)} कोई अनछुआ मोड़ नहीं"
def dol(q):
    A, B = pools(q)
    if not A and not B: raise No("दोनों तरफ़ कोई जमाव नहीं")
    f = lambda L: sum(g[1] / (1 + abs(g[0] - q.px) / q.at) for g in L[:4]); a, b = f(A), f(B); return sg(a - b, .25 * (a + b)), f"खिंचाव ऊपर {100 * a / (a + b):.0f}%, नीचे {100 * b / (a + b):.0f}% (पास और बड़ा जमाव ज़्यादा खींचता है)"
def engineer(q):
    A, B = pools(q); e = [g for g in A + B if g[1] > 1]; return 0, "बराबर मोड़ बन रहे हैं, " + ", ".join(f"{rs(g[0])} पर {g[1]}" for g in e[:3]) + ": वहाँ stop जमा होते जा रहे हैं. कोई जान-बूझकर कर रहा है, यह data से साबित नहीं होता" if e else "stop जमा करने वाला कोई बराबर स्तर नहीं बन रहा"
def absor(q):
    q.volume(); t = [i for i in range(q.n - 5, q.n) if q.vr[i] > 1.5 and q.rng[i] < .8 * q.a[i - 1]]
    if not t: return 0, "5 दिन में बड़ी मात्रा पर रुका हुआ भाव नहीं दिखा"
    i = t[-1]; s = 1 if q.pos[i] > .6 else -1 if q.pos[i] < .4 else 0; return s, f"{q.ago(i)} मात्रा {q.vr[i]:.1f} गुना पर candle सिर्फ़ {q.rng[i] / q.a[i - 1]:.1f} ATR: " + ("बिक्री सोखी गई" if s > 0 else "ख़रीद सोखी गई" if s < 0 else "किसी ने सोखी, तरफ़ साफ़ नहीं")
def lentry(q): p = q.plan; A, B = pools(q); L = B if q.d > 0 else A; return 0, (f"Entry: {rs(L[0][0])} के stop उड़कर भाव वापस {'ऊपर' if q.d > 0 else 'नीचे'} बंद हो तब" if L else "Entry: अगले stop उड़ने का इंतज़ार") + f"; exit: सामने का जमाव {rs(p['t1'])}"
dep(4,
"जहाँ बहुत order पड़े हों वहाँ भाव आसानी से बड़ा सौदा ले लेता है; stop भी liquidity हैं।", lambda q: q.g(79), "शिखरों के ऊपर: बेचने वालों के stop और breakout ख़रीदने वाले।", lambda q: q.g(71), "तलों के नीचे: ख़रीदने वालों के stop।", lambda q: q.g(72), "दो-तीन बराबर शिखर: ऊपर साफ़ निशाना।", lambda q: q.g(73), "दो-तीन बराबर तले: नीचे साफ़ निशाना।", lambda q: q.g(74),
"पिछले दिन-हफ़्ते के ऊँचे के पार stop होते हैं।", lambda q: q.g(57), "पिछले दिन-हफ़्ते के निचले के पार stop होते हैं।", lambda q: q.g(58), "दायरे के अंदर के छोटे मोड़।", lambda q: q.g(77), "दायरे के बाहर के किनारे।", lambda q: q.g(78),
"order book में रुके हुए order: दिखते हैं, पर हटाए भी जा सकते हैं।", lambda q: (0, f"पहले 5 भाव पर ख़रीद {cr(q.bk['b5'])}, बिक्री {cr(q.bk['a5'])}"), "असली स्तर से पहले का लुभावना मोड़; वहीं घुसने वाले फँसते हैं।", induce, "किनारे के पार जाकर उसी दिन लौटना।", lambda q: q.g(75), "sweep जिसमें लंबी बत्ती बने: तेज़ वापसी।", grab, "भारी मात्रा के साथ stop उड़ना।", lambda q: q.g(76), "किनारों पर बार-बार हमला: इस नाम की आदत।", raid, "जहाँ सबसे ज़्यादा मोड़ एक भाव पर हों।", lambda q: q.g(79),
"तेज़ चाल में छूटी जगह; भाव अक्सर भरने लौटता है, हमेशा नहीं।", void, "झूठी टूटन में फँसे लोगों के stop उल्टी चाल का ईंधन।", ltrap, "भाव रुके बिना नए दाम पर पहुँचे।", reprice, "लक्ष्य वहीं रखें जहाँ सामने वाले के stop हों।", target, "भाव किस तरफ़ के जमाव की तरफ़ खिंच रहा है।", dol,
"बराबर मोड़ बनना देखें; 'किसने बनाए' यह data से पता नहीं चलता।", engineer, "सौदा खाने के बाद order वापस आएँ तो स्तर मज़बूत।", lambda q: (sg(q.fl["bid_back"] - q.fl["ask_back"], .3), f"हटे order के मुकाबले लौटे: ख़रीद {q.fl['bid_back']:.1f} गुना, बिक्री {q.fl['ask_back']:.1f} गुना"), "बड़ी मात्रा पर भी भाव न हिले: कोई सामने से ले रहा है।", absor, "stop उड़ने के बाद घुसें, सामने के जमाव पर निकलें।", lentry)
# ---------- 5 smart money ----------
def part(q):
    q.volume()
    if q.idx: return f"20 दिन की मात्रा 6 महीने के औसत की {q.v[-20:].mean() / q.v[-120:].mean():.1f} गुना. किसने किया, यह इससे पता नहीं चलता"
    t = float((q.c[-20:] * q.v[-20:]).mean()); u = float((q.c[-120:] * q.v[-120:]).mean()); return f"रोज़ का कारोबार {cr(t)}, 6 महीने के औसत का {t / u:.1f} गुना: " + ("भागीदारी बढ़ी" if t > 1.3 * u else "भागीदारी घटी" if t < .7 * u else "आम") + ". किसने किया, यह इससे पता नहीं चलता"
def large(q): q.volume(); k = [i for i in range(q.n - 20, q.n) if q.vr[i] > 2]; s = sum(1 if q.pos[i] > .6 else -1 if q.pos[i] < .4 else 0 for i in k); return sg(s, 1), f"20 दिन में {len(k)} दिन मात्रा 2 गुना से ज़्यादा; उनमें ऊपर बंद {sum(q.pos[i] > .6 for i in k)}, नीचे बंद {sum(q.pos[i] < .4 for i in k)}"
def deals(q):
    d = q.live().ml.feed.deals
    if not d: raise No("NSE की bulk/block deal सूची अभी नहीं आई")
    L = [z for k in ("BLOCK_DEALS_DATA", "BULK_DEALS_DATA") for z in d.get(k) or [] if str(z.get("symbol")) == q.s]
    if not L: return 0, ("index में block deal नहीं होती" if q.idx else "आख़िरी सूची में इस शेयर का बड़ा सौदा नहीं")
    f = lambda z: float(str(z.get("qty") or 0).replace(",", "")); n = sum(f(z) * (1 if str(z.get("buySell", "")).upper().startswith("B") else -1) for z in L); return sg(n), f"{len(L)} बड़े सौदे; ख़रीद − बिक्री {n:+,.0f} शेयर; जैसे {str(L[0].get('clientName'))[:40]}"
def flow_(q): F = q.fl; return sg(F["delta"], .15), f"सौदों में ज़ोर {F['delta']:+.2f}, नए order {F['ofi']:+.2f}: " + ("आक्रामक ख़रीदार" if F["delta"] > .15 else "आक्रामक बिकवाल" if F["delta"] < -.15 else "बराबरी")
def ad(q, side):
    q.volume(); m = 60; hi, lo = q.h[-m:].max(), q.l[-m:].min(); y = q.v[-m:]; u = np.diff(q.c[-m - 1:]) > 0; r = float(y[u].sum() / max(y[~u].sum(), 1)); y1 = q.h[-250:].max(); w = (hi - lo) / q.px; low = q.px < .85 * y1; ok = w < .25 and ((side > 0 and low and r > 1.1) or (side < 0 and not low and r < .9)); return (side if ok else 0), f"60 दिन का दायरा {pc(w)}, चढ़ते दिनों की मात्रा गिरते दिनों की {r:.2f} गुना, साल के ऊँचे से {pc(1 - q.px / y1)} नीचे: " + ("ढाँचा " + ("accumulation" if side > 0 else "distribution") + " जैसा" if ok else "ऐसा नहीं दिखता")
def smc(q):
    L = [q.G.get(k) for k in (25, 26, 75, 81, 82, 83, 84, 85, 86)]; a = sum(z[0] > 0 for z in L if z); b = sum(z[0] < 0 for z in L if z); return sg(a - b, 1), f"SMC की 9 जाँचों में {a} ऊपर, {b} नीचे. पुरानी जाँच में FVG और order block अकेले संकेत के लायक नहीं निकले"
def rejb(q):
    for t in range(q.n - 2, q.n - 40, -1):
        for s in (1, -1):
            w = (min(q.o[t], q.c[t]) - q.l[t]) if s > 0 else (q.h[t] - max(q.o[t], q.c[t])); e = q.l[t] <= q.l[max(0, t - 10):t].min() if s > 0 else q.h[t] >= q.h[max(0, t - 10):t].max()
            if w > .55 * q.rng[t] and w > .6 * q.a[t] and e:
                a, b = (float(q.l[t]), float(min(q.o[t], q.c[t]))) if s > 0 else (float(max(q.o[t], q.c[t])), float(q.h[t]))
                if not ((q.c[t + 1:] < a).any() if s > 0 else (q.c[t + 1:] > b).any()): return (s if q.near(a, b) else 0), f"{'ख़रीद' if s > 0 else 'बिक्री'} वाली लंबी बत्ती {z2(a, b)}, {q.ago(t)}"
    return 0, "40 दिन में किनारे पर ऐसी बत्ती नहीं"
def vimb(q):
    for t in range(q.n - 1, q.n - 40, -1):
        a, b = sorted((q.o[t - 1], q.c[t - 1])), sorted((q.o[t], q.c[t]))
        for s, lo, hi in ((1, a[1], b[0]), (-1, b[1], a[0])):
            if hi - lo > .15 * q.a[t] and not ((q.l[t + 1:] <= lo).any() if s > 0 else (q.h[t + 1:] >= hi).any()): return (s if q.near(lo, hi) else 0), f"दो candle के शरीर के बीच ख़ाली जगह {z2(lo, hi)}, {q.ago(t)}, भरी नहीं"
    return 0, "40 दिन में बिना भरी ऐसी जगह नहीं"
def izone(q, s):
    Z = [z for z in q.zn if z["s"] == s]
    if not Z: return 0, "पास में बचा हुआ इलाका नहीं"
    z = Z[0]; o = [b for b in q.ob if b[0] == s and b[1] <= z["hi"] and b[2] >= z["lo"]]; g = [f for f in q.fvg if f[0] == s and f[4] == 0 and f[1] <= z["hi"] + q.at and f[2] >= z["lo"] - q.at]; k = 1 + bool(o) + bool(g); return (s if k > 1 and q.near(z["lo"], z["hi"]) else 0), f"{z2(z['lo'], z['hi'])}: {k} में से 3 बातें एक जगह (zone" + (", order block" if o else "") + (", FVG" if g else "") + ")"
def fvalid(q):
    L = [f(q) for f in (large, absor)]; L += [q.g(97)] if q.G.get(97, (0, "", ""))[2] == "ok" else []
    try: L.append(deals(q))
    except No: pass
    a, b = sum(v > 0 for v, *_ in L), sum(v < 0 for v, *_ in L); return (1 if a >= 2 and not b else -1 if b >= 2 and not a else 0), f"{len(L)} अलग सबूत में {a} ख़रीद, {b} बिक्री की तरफ़: " + ("एक जैसी गवाही" if (a >= 2) != (b >= 2) else "सबूत काफ़ी नहीं, संस्था का नाम न लें")
dep(5,
"कारोबार कितना बढ़ा; नाम नहीं बताता कि किसने किया।", part, "2 गुना से ज़्यादा मात्रा वाले दिन कहाँ बंद हुए।", large, "NSE की bulk और block deal सूची से, नाम के साथ।", deals, "बड़ी मात्रा, छोटी चाल: कोई सोख रहा है।", absor, "आक्रामक order भाव पर चढ़कर लेते हैं, passive इंतज़ार करते हैं।", flow_, "गिरावट के बाद दायरा, चढ़ते दिनों पर ज़्यादा मात्रा।", lambda q: ad(q, 1), "ऊँचाई पर दायरा, गिरते दिनों पर ज़्यादा मात्रा।", lambda q: ad(q, -1), "ऊपर की सब SMC बातों की एक गिनती।", smc,
"टूटन से पहले की आख़िरी उल्टी candle।", lambda q: q.g(81), "टूटा हुआ block अब उल्टा काम करता है।", lambda q: q.g(82), "block जो छूकर टिक गया।", lambda q: q.g(83), "किनारे पर लंबी बत्ती का इलाका।", rejb, "तीन candle में छूटी जगह।", lambda q: q.g(84), "FVG जो close से पार हो गया, अब उल्टी तरफ़।", lambda q: q.g(85), "ऊपर और नीचे के FVG जहाँ एक-दूसरे पर चढ़ें।", lambda q: q.g(86), "दो candle के शरीर के बीच की छूटी जगह।", vimb, "एक तरफ़ का तेज़ धक्का।", disp, "भाव रुके बिना नए दाम पर।", reprice,
"जहाँ zone, block और FVG एक साथ पड़ें।", lambda q: izone(q, q.d), "सामने का ऐसा ही इलाका: यहाँ मुनाफ़ा काटा जाता है।", lambda q: izone(q, -q.d), "एक भाव पर बार-बार बराबर मात्रा के सौदे: बड़े order के टुकड़े। सिर्फ़ संभावना।", lambda q: (0, f"बिना भाव हिले {q.fl['same']} बार सौदे हुए, दिखी मात्रा से ज़्यादा {100 * q.fl['hid']:.0f}%: बड़े order के टुकड़ों का इशारा {'है' if q.fl['hid'] > .3 else 'साफ़ नहीं'}"), "दो अलग सबूत मिलें तभी 'बड़े खिलाड़ी' कहें।", fvalid)
# ---------- 6 supply and demand ----------
def zone(q, s): return q.g(61 if s > 0 else 62)
def pat(q, k): return q.g(k)
def tested(q, used):
    R = []
    for b in q.bs:
        s = 1 if b[0][2] == "R" else -1; i = b[3] + 4; t = (q.l[i:] <= b[2]) if s > 0 else (q.h[i:] >= b[1]); n = int((np.diff(np.r_[0, t.astype(int)]) == 1).sum()); d = float(((b[2] - q.l[i:]).max() if s > 0 else (q.h[i:] - b[1]).max()) / max(b[2] - b[1], 1e-9)) if len(t) else 0; R.append((b, s, n, d))
    if used: R = [r for r in R if r[2] >= 3 or r[3] > .75]; w = "ख़त्म हो चुके"
    else: R = [r for r in R if 1 <= r[2] < 3 and r[3] <= .75]; w = "छुए पर टिके"
    if not R: return 0, f"{w} इलाके नहीं"
    b, s, n, d = min(R, key=lambda r: min(abs(q.px - r[0][1]), abs(q.px - r[0][2]))); return (s if not used and q.near(b[1], b[2]) else 0), f"{w}: {b[0]} {z2(b[1], b[2])}, {n} बार छुआ, {100 * min(1, max(0, d)):.0f}% अंदर तक गया" + ("; अब इस पर भरोसा कम" if used else "")
def nearb(q): return min(q.bs, key=lambda b: min(abs(q.px - b[1]), abs(q.px - b[2]))) if q.bs else none(0, "रुककर निकलने वाला इलाका नहीं मिला")
def score(q, b):
    s = 1 if b[0][2] == "R" else -1; i = b[3] + 4; n = int((np.diff(np.r_[0, ((q.l[i:] <= b[2]) if s > 0 else (q.h[i:] >= b[1])).astype(int)]) == 1).sum()); tr = q.k["T"].get(12, 0); P = [("बाहर की चाल", min(30, 10 * b[4]), 30), ("ताज़गी", max(0, 25 - 10 * n), 25), ("पतला base", 15 * max(0, 1 - (b[2] - b[1]) / (1.5 * q.at)), 15), ("बड़ा ट्रेंड", 20 * (tr == s), 20), ("नया", 10 * (q.n - b[3] < 80), 10)]; return sum(p for _, p, _ in P), s, P
def zstr(q, k):
    if not q.bs: raise No("रुककर निकलने वाला इलाका नहीं मिला")
    R = sorted(((score(q, b)[0], b) for b in q.bs), key=lambda z: -z[0]); a, w = R[0], R[-1]
    if k == 0: return 0, f"सबसे मज़बूत {a[1][0]} {z2(*a[1][1:3])} ({a[0]:.0f}/100); सबसे कमज़ोर {w[1][0]} {z2(*w[1][1:3])} ({w[0]:.0f}/100)"
    b = nearb(q); p, s, P = score(q, b); return (s if k == 2 and p >= 60 and q.near(b[1], b[2]) else 0), f"पास वाला {b[0]} {z2(b[1], b[2])}: {p:.0f}/100 (" + ", ".join(f"{n} {v:.0f}/{m}" for n, v, m in P) + ")"
def zprob(q):
    R = []
    for b in G.bases(q.o, q.h, q.l, q.c, q.a, 380): pass
    n = k = 0
    for t in range(60, q.n - 12, 1):          # every base as it stood then, its first touch and what followed
        if t % 5: continue
        for b in G.bases(q.o[:t], q.h[:t], q.l[:t], q.c[:t], q.a[:t], 40)[-1:]:
            s = 1 if b[0][2] == "R" else -1; hit = [i for i in range(t, min(t + 5, q.n - 6)) if (q.l[i] <= b[2] if s > 0 else q.h[i] >= b[1])]
            if hit and b[5]: i = hit[0]; n += 1; k += (q.c[i + 5] - (b[2] if s > 0 else b[1])) * s > .5 * q.a[i]
    if n < 6: raise No(f"इस नाम में ऐसे छूने कम हैं ({n})")
    return f"इस नाम में ताज़ा इलाका पहली बार छूने पर {n} में {k} बार ({100 * k / n:.0f}%) 5 दिन में आधा ATR आगे बढ़ा"
def flip(q):
    P = [x["p"] for x in q.L[:-1]][-8:]; R = []
    for x in q.L[-9:-1]:
        b = next((e for e in q.Ev if e["f"] == x["i"]), None)
        if b:
            t = b["i"] + 1; y = q.l[t:] if b["s"] > 0 else q.h[t:]; hit = (abs(y - x["p"]) < .35 * q.at)
            if hit.any() and (q.px - x["p"]) * b["s"] > 0: R.append((x["p"], b["s"], t + int(hit.argmax())))
    if not R: return 0, "टूटे स्तर पर लौटकर टिकना नहीं दिखा"
    p, s, t = R[-1]; return (s if q.near(p, p) else 0), f"{rs(p)}: पहले {'रुकावट' if s > 0 else 'सहारा'} था, अब {'सहारा' if s > 0 else 'रुकावट'} बना, {q.ago(t)} छूकर टिका"
def zinv(q): z = next((z for z in q.zn if z["s"] == q.d), None); return 0, f"{z2(z['lo'], z['hi'])} वाला इलाका {rs(z['lo'] if q.d > 0 else z['hi'])} के {'नीचे' if q.d > 0 else 'ऊपर'} close होते ही रद्द" if z else "सौदे की तरफ़ बचा हुआ इलाका नहीं"
def zfail(q):
    B = G.bases(q.o[:-15], q.h[:-15], q.l[:-15], q.c[:-15], q.a[:-15]); R = [(b, s) for b in B for s in [1 if b[0][2] == "R" else -1] if ((q.c[-15:] < b[1]).any() if s > 0 else (q.c[-15:] > b[2]).any())]
    if not R: return 0, "15 दिन में कोई इलाका close से नहीं टूटा"
    b, s = R[-1]; return -s, f"{b[0]} {z2(b[1], b[2])} 15 दिन के अंदर {'नीचे' if s > 0 else 'ऊपर'} टूटा: {len(R)} इलाके फेल"
def ref(q): b = nearb(q); s = 1 if b[0][2] == "R" else -1; m = (b[1] + b[2]) / 2; return 0, f"{b[0]} {z2(b[1], b[2])} को काटकर {z2(m, b[2]) if s > 0 else z2(b[1], m)}: stop छोटा, पर भरने की संभावना कम"
dep(6,
"जहाँ से भाव तेज़ी से गिरा था और बिक्री बाकी हो सकती है।", lambda q: zone(q, -1), "जहाँ से भाव तेज़ी से चढ़ा था और ख़रीद बाकी हो सकती है।", lambda q: zone(q, 1), "चढ़ा, रुका, फिर चढ़ा।", lambda q: pat(q, 65), "गिरा, रुका, फिर गिरा।", lambda q: pat(q, 66), "चढ़ा, रुका, फिर गिरा: supply।", lambda q: pat(q, 67), "गिरा, रुका, फिर चढ़ा: demand।", lambda q: pat(q, 68), "एक बार भी दोबारा नहीं छुआ गया।", lambda q: (lambda a, b: (a[0] or b[0], f"demand: {a[1]}; supply: {b[1]}"))(q.g(63), q.g(64)),
"छुआ गया और टिका: हर बार छूने से order घटते हैं।", lambda q: tested(q, 0), "तीन बार छुआ या अंदर तक खाया गया: ख़त्म मानें।", lambda q: tested(q, 1), "सब इलाकों में सबसे मज़बूत और सबसे कमज़ोर।", lambda q: zstr(q, 0), "अंक: बाहर की चाल, ताज़गी, पतला base, बड़ा ट्रेंड, उम्र।", lambda q: zstr(q, 1), "पतला इलाका मतलब छोटा stop।", lambda q: (lambda b: (0, f"{b[0]} की चौड़ाई {rs(b[2] - b[1])}, {(b[2] - b[1]) / q.at:.1f} ATR: " + ("सटीक" if b[2] - b[1] < .8 * q.at else "चौड़ा, stop बड़ा होगा")))(nearb(q)),
"base से निकलने की चाल जितनी तेज़, उतने order छूटे।", lambda q: (lambda b: (0, f"{b[0]} से निकलते ही 3 दिन में {b[4]:.1f} ATR: " + ("तेज़" if b[4] > 2.5 else "मध्यम")))(nearb(q)), "base में candle कम और छोटी हों।", lambda q: (lambda b: (0, f"base {z2(b[1], b[2])}, {(b[2] - b[1]) / q.at:.1f} ATR ऊँचा: " + ("कसा हुआ" if b[2] - b[1] < q.at else "ढीला")))(nearb(q)), "इलाके का वही आधा रखें जो पहले छुएगा नहीं।", ref, "दिन का इलाका हफ़्ते वाले के अंदर हो तो भारी।", lambda q: (lambda a, z: (a[0], f"हफ़्ता: {a[1]}; दिन: " + (z2(z["lo"], z["hi"]) if z else "पास में नहीं")))(q.g(20), next(iter(q.zn), None)),
"टूटी रुकावट सहारा बनती है, टूटा सहारा रुकावट।", flip, "इलाके के पार close: सौदा ग़लत।", zinv, "जो इलाका हाल में टूटा, वह अब उल्टी तरफ़ गिना जाता है।", zfail, "इसी नाम के पुराने इलाकों का असली रिकॉर्ड।", zprob)
# ---------- 7 order flow ----------
GU = " (candle से अनुमान, असली bid-ask सौदे नहीं)"
def cvd(q): e = q.lee; t = float(e["cum"][-1] / max(e["v"].sum(), 1)); return sg(t, .08), f"{q.tag()} ख़रीद − बिक्री {100 * t:+.0f}% मात्रा" + GU
def ddiv(q):
    e = q.lee; k = min(12, len(e["c"]) - 1); p, d = e["c"][-1] - e["c"][-1 - k], e["cum"][-1] - e["cum"][-1 - k]; return (sg(d) if p * d < 0 and abs(d) > .1 * e["v"][-k:].sum() else 0), f"एक घंटे में भाव {up(p)}, ज़ोर {up(d)}: " + ("उल्टी चाल, सावधान" if p * d < 0 else "साथ-साथ") + GU
def stack(q):
    e = q.lee; r = e["d"] / np.maximum(e["v"], 1); L = 0; s = 0
    for x in r[::-1]:
        if abs(x) < .3 or (s and np.sign(x) != s): break
        s = int(np.sign(x)); L += 1
    return (s if L >= 3 else 0), f"आख़िरी {L} candle लगातार {up(s)} की एकतरफ़ा: " + ("ज़ोर बना हुआ" if L >= 3 else "तीन लगातार नहीं") + GU if L else "अभी एकतरफ़ा candle नहीं" + GU
def absb(q):
    try: return q.g(109)
    except No: r = q.m5["r"]; return (r["V"].get("ef", 0) if r and r.get("ef") in ("soak", "stuck") else 0, r["W"]["ef"]) if r else none(0, "5 मिनट की पढ़ाई नहीं मिली")
def exh(q): e = q.lee; k = min(6, len(e["v"]) // 2); a, b = e["v"][-k:].mean(), e["v"][-2 * k:-k].mean(); p = e["c"][-1] - e["c"][-1 - k]; return (-sg(p) if a < .6 * b and abs(p) > 0 else 0), f"आख़िरी {5 * k} मिनट की मात्रा उससे पहले की {a / max(b, 1):.1f} गुना, भाव {up(p)}: " + ("चाल थक रही है" if a < .6 * b else "थकान नहीं")
def initi(q, s, resp=False):
    p = q.tpo(q.ses[-2]) if len(q.ses) > 1 else none(0, "पिछले दिन की candle नहीं"); e = q.last["c"]; vah, val = p["vah"], p["val"]; c = e[-1]
    if not resp: ok = (c > vah and (e[-6:] > vah).mean() > .6) if s > 0 else (c < val and (e[-6:] < val).mean() > .6); return (s if ok else 0), f"पिछले दिन का value {z2(val, vah)}: भाव " + (("ऊपर टिका, नए ख़रीदार आगे आए" if s > 0 else "नीचे टिका, नए बिकवाल आगे आए") if ok else "उसके पार नहीं टिका")
    x = (q.last["l"].min() < val and c > val) if s > 0 else (q.last["h"].max() > vah and c < vah); return (s if x else 0), f"value के {'नीचे सस्ते में ख़रीद लौटी' if s > 0 else 'ऊपर महँगे में बिक्री लौटी'}" if x else f"value के {'नीचे' if s > 0 else 'ऊपर'} से वापसी नहीं हुई"
def foot(q):
    e = q.lee; g = np.linspace(e["l"].min(), e["h"].max(), 13); i = np.clip(np.searchsorted(g, (e["h"] + e["l"]) / 2) - 1, 0, 11); d = np.array([e["d"][i == k].sum() for k in range(12)]); a, b = int(d.argmax()), int(d.argmin()); return 0, f"{q.tag()} सबसे ज़्यादा ख़रीद का ज़ोर {rs((g[a] + g[a + 1]) / 2)}, बिक्री का {rs((g[b] + g[b + 1]) / 2)} के पास" + GU
def oconf(q):
    L = []
    for f in (cvd, ddiv, stack, lambda q: flow_(q), absb):
        try: L.append(f(q)[0])
        except No: pass
    if not L: raise No("order flow का कोई data अभी नहीं")
    a, b = sum(v > 0 for v in L), sum(v < 0 for v in L); return (1 if a >= 2 and a > b else -1 if b >= 2 and b > a else 0), f"{len(L)} पढ़ाई में {a} ख़रीद, {b} बिक्री की तरफ़"
dep(7,
"कौन जल्दी में है: भाव पर चढ़कर लेने वाला या बेचने वाला।", cvd, "सबसे ऊँची ख़रीद और सबसे सस्ती बिक्री का भाव।", lambda q: (0, f"Bid {rs(q.bk['bid'])}, Ask {rs(q.bk['ask'])}, फ़र्क {q.bk['sp'] / 100:.3f}%"), "तुरंत सौदा; फिसलन देने वाले।", lambda q: q.g(106), "इंतज़ार करने वाले order; हटाए जा सकते हैं।", lambda q: (0, f"पहले 5 भाव पर ख़रीद {q.g(102)[1].split()[-2]} करोड़, बिक्री {q.g(103)[1].split()[-2]} करोड़"), "Ask पर चढ़कर ख़रीद।", lambda q: q.g(107), "Bid पर उतरकर बिक्री।", lambda q: q.g(108), "दिन भर की ख़रीद − बिक्री का जोड़।", cvd, "भाव बढ़े पर delta घटे: दम घट रहा है।", ddiv, "book के दोनों तरफ़ का असंतुलन।", lambda q: q.g(105), "लगातार तीन एकतरफ़ा candle।", stack,
"बड़ा दबाव, पर भाव न हिले।", absb, "चाल के अंत में मात्रा सूखना।", exh, "value के ऊपर भी ख़रीदें: नए ख़रीदार।", lambda q: initi(q, 1), "value के नीचे भी बेचें: नए बिकवाल।", lambda q: initi(q, -1), "सस्ता देखकर लौटी ख़रीद।", lambda q: initi(q, 1, True), "महँगा देखकर लौटी बिक्री।", lambda q: initi(q, -1, True), "हर भाव पर किसका ज़ोर रहा।", foot, "किस भाव पर सबसे ज़्यादा सौदे हुए।", lambda q: (0, f"{q.tag()} सबसे ज़्यादा काम {rs(q.tpo()['poc'])} पर" + ("" if q.m5["vol"] else " (समय से; मात्रा नहीं मिली)")), "सोखना और delta का पलटना एक साथ।", lambda q: (lambda a, b: (a[0] if a[0] and a[0] == b[0] else 0, "हाँ, दोनों इशारे एक तरफ़" if a[0] and a[0] == b[0] else "अभी नहीं: दोनों इशारे साथ नहीं"))(absb(q), ddiv(q)), "कम से कम दो पढ़ाई एक तरफ़ हों।", oconf)
# ---------- 8 microstructure ----------
def impact(q):
    q.volume()
    if q.idx: raise No("index का अपना कारोबार नहीं होता; शेयर चुनें")
    t = q.c * q.v; m = float(np.median(abs(q.r[-60:]) / np.maximum(t[-60:], 1))) * 1e9; return f"₹100 करोड़ का कारोबार भाव को औसतन {100 * m:.3f}% हिलाता है (Amihud, 60 दिन)"
def slip(q):
    q.volume()
    if q.idx: raise No("index का अपना कारोबार नहीं होता; शेयर चुनें")
    t = float((q.c[-20:] * q.v[-20:]).mean()); n = max(q.qty, 1) if not q.hist else 100; x = float(q.r[-60:].std() * (n * q.px / max(t, 1)) ** .5); return f"{n:,} शेयर पर अनुमानित फिसलन {100 * x:.3f}%, ₹{x * n * q.px:,.0f} (square-root नियम)"
def queue(q): b = q.top; return f"सबसे ऊँचे ख़रीद भाव पर {b['bq'][0]:,.0f} की लाइन; नया order इसके पीछे लगेगा. अपनी सही जगह broker नहीं बताता"
def eff(q): r = q.lr[-250:]; v = r.var(); k = 5; m = np.convolve(r, np.ones(k), "valid").var() / max(k * v, 1e-12); return f"Variance ratio {m:.2f}: " + ("चाल आगे बढ़ने की आदत" if m > 1.1 else "चाल लौटने की आदत" if m < .9 else "लगभग बेतरतीब; पुराने भाव से आगे का पता कम चलता है")
def quality(q):
    try: s = q.bk["sp"]; return f"फ़र्क {s / 100:.3f}%: एक बार में {rs(q.px * s / 2e4)} प्रति शेयर का छिपा खर्च. " + ("अच्छा" if s < 5 else "ठीक" if s < 20 else "महँगा")
    except No:
        L = [p for p in q.live().s.pos("MAIN", "CLOSED")[-60:] if p.get("ref") and p.get("entry")]
        if not L: raise No("बाज़ार खुलने पर order book से")
        return f"पिछले {len(L)} सौदों में सोचे भाव से औसत फ़र्क {100 * np.mean([abs(p['entry'] / p['ref'] - 1) for p in L]):.3f}%"
def disc(q): m = q.m5; r = q.ses[-20:]; a = np.mean([abs(np.log(z["c"][min(5, len(z["c"]) - 1)] / z["o"][0])) for z in r]); b = np.mean([z["h"].max() / z["l"].min() - 1 for z in r]); return f"20 दिन में पहले आधे घंटे ने दिन के दायरे का औसतन {100 * a / b:.0f}% तय किया"
def spoofs(q): F = q.fl; return f"आकर बिना सौदे हटे order {100 * F['flee']:.0f}%: " + ("दिखती मात्रा पर भरोसा न करें" if F["flee"] > .6 else "आम") + ". 5 भाव की झलक से spoofing साबित नहीं होती"
dep(8,
"हर भाव पर कितने order खड़े हैं।", lambda q: q.g(104), "Dhan 5 भाव की गहराई देता है; पूरी book नहीं।", lambda q: (0, "ख़रीद " + ", ".join(f"{rs(p)}×{n:,.0f}" for p, n in zip(q.top["bp"][:3], q.top["bq"][:3])) + "; बिक्री " + ", ".join(f"{rs(p)}×{n:,.0f}" for p, n in zip(q.top["ap"][:3], q.top["aq"][:3]))), "फ़र्क जितना छोटा, सौदा उतना सस्ता।", lambda q: q.g(101), "एक तरफ़ order ज़्यादा: छोटी चाल का इशारा, 1-2 मिनट का।", lambda q: q.g(105), "अपना सौदा भाव को कितना हिलाएगा।", impact, "सोचा भाव और मिला भाव का फ़र्क।", slip, "पहले 5 भाव पर कुल कितना माल।", lambda q: q.g(104), "लाइन में आगे वाला पहले भरता है।", queue,
"रुके order बढ़ रहे हैं या घट रहे।", lambda q: (sg(q.fl["ofi"], .2), f"नए order का झुकाव {q.fl['ofi']:+.2f}"), "तुरंत वाले सौदों का झुकाव।", lambda q: (sg(q.fl["delta"], .15), f"सौदों का झुकाव {q.fl['delta']:+.2f}"), "छिपे order दिखते नहीं; सिर्फ़ उनके निशान दिखते हैं।", lambda q: (0, f"दिखी मात्रा से ज़्यादा सौदे का निशान: {100 * q.fl['hid']:.0f}%. NSE छिपी मात्रा नहीं बताता, इसलिए यह अनुमान है"), "एक भाव पर बार-बार भरता order; पक्का सबूत नहीं।", lambda q: (0, "एक ही भाव पर बार-बार भरने का निशान " + ("है" if q.fl["hidn"] >= 2 else "नहीं") + "; 5 भाव की झलक से iceberg साबित नहीं होता"),
"order आकर हट जाएँ तो दीवार नक़ली हो सकती है।", lambda q: (0, f"आकर हटने वाले order {100 * q.fl['flee']:.0f}%"), "खाने के बाद order लौटें तो स्तर टिकेगा।", lambda q: (sg(q.fl["bid_back"] - q.fl["ask_back"], .3), f"ख़रीद {q.fl['bid_back']:.1f} गुना लौटी, बिक्री {q.fl['ask_back']:.1f} गुना"), "नक़ली दीवारें; साबित करने के लिए exchange का पूरा data चाहिए।", spoofs, "सौदा किसने शुरू किया।", lambda q: q.g(106), "असली दाम कब तय होता है।", disc,
"9:00 से 9:08 की नीलामी से खुलने का भाव बनता है।", lambda q: (lambda a: (0, f"पिछली नीलामी: {a}") if a else none(0, "आज की pre-open नीलामी 9:08 के बाद"))((lambda a: a and f"{a['up']} शेयर ऊपर, {a['dn']} नीचे खुलने को थे ({a['at']})")((q.live().s.get("pm") or {}).get("auction"))), "भाव कितना बेतरतीब है: ज़्यादा बेतरतीब, कम मौका।", eff, "सौदा कितना साफ़ भरा।", quality)
# ---------- 9 volume ----------
def rvt(q):
    r = q.m5["r"] or none(0, "5 मिनट की पढ़ाई नहीं"); return r["V"].get("rv", 0), r["W"]["rv"]
def climax(q):
    q.volume(); t = q.n - 10 + int(q.vr[-10:].argmax()); k = q.vr[t] > 2.5 and q.rng[t] > 1.5 * q.a[t - 1]; s = -1 if q.c[t] > q.c[t - 10] else 1; return (s if k else 0), f"10 दिन में सबसे बड़ी मात्रा {q.vr[t]:.1f} गुना, {q.ago(t)}, candle {q.rng[t] / q.a[t - 1]:.1f} ATR: " + ("climax जैसी" if k else "climax नहीं")
def vexh(q): q.volume(); k = q.c[-1] > q.c[-6]; r = q.v[-3:].mean() / max(q.v[-8:-3].mean(), 1); e = abs(q.c[-1] - q.c[-6]) > 1.5 * q.at; return ((-1 if k else 1) if e and r < .7 else 0), f"5 दिन की चाल {(q.c[-1] - q.c[-6]) / q.at:+.1f} ATR, आख़िरी 3 दिन की मात्रा {r:.1f} गुना: " + ("चाल थकी" if e and r < .7 else "थकान नहीं")
def onb(q, s): q.volume(); b = q.brk; return (0, "30 दिन में टूटन नहीं") if not b else (b["s"] if b["vr"] > 1.5 and b["now"] else 0, f"{rs(b['p'])} की टूटन पर मात्रा {b['vr']:.1f} गुना: " + ("साथ है" if b["vr"] > 1.5 else "कमज़ोर, भरोसा कम"))
def pullv(q):
    q.volume(); i = q.W2[-1][0] if q.W2 else 0; k = q.n - 1 - i
    if k < 2: return 0, "अभी वापसी नहीं चल रही"
    j = q.W2[-2][0] if len(q.W2) > 1 else max(0, i - 10); a, b = q.v[i + 1:].mean(), q.v[j + 1:i + 1].mean(); s = 1 if q.W2[-1][2] > 0 else -1; return (s if a < .8 * b and q.tr == s else 0), f"आख़िरी मोड़ के बाद की मात्रा उससे पहले की चाल की {a / max(b, 1):.1f} गुना: " + ("वापसी हल्की, ट्रेंड के लिए अच्छा" if a < .8 * b else "वापसी में दम है, सावधान")
def revv(q): q.volume(); n, s = G.candle(q.o, q.h, q.l, q.c, q.at); return (s if s and q.vr[-1] > 1.5 else 0), f"आख़िरी candle: {n}; मात्रा {q.vr[-1]:.1f} गुना" + (": पलटाव को मात्रा का साथ" if s and q.vr[-1] > 1.5 else "")
def vdiv(q):
    q.volume(); H = [z for z in q.W2 if z[2] == (1 if q.tr >= 0 else -1)][-2:]
    if len(H) < 2: raise No("दो मोड़ नहीं")
    a, b = (q.v[max(0, z[0] - 2):z[0] + 2].mean() for z in H); s = 1 if q.tr >= 0 else -1; k = (H[1][1] - H[0][1]) * s > 0 and b < .8 * a; return (-s if k else 0), f"नया मोड़ {rs(H[1][1])} पर मात्रा पिछले मोड़ की {b / max(a, 1):.1f} गुना: " + ("भाव आगे, मात्रा पीछे: divergence" if k else "divergence नहीं")
def vfail(q): q.volume(); t = [i for i in range(q.n - 6, q.n - 1) if q.vr[i] > 1.8 and abs(q.c[-1] - q.c[i]) and (q.c[-1] - q.c[i]) * (q.c[i] - q.c[i - 1]) < 0]; return (sg(q.c[-1] - q.c[t[-1]]) if t else 0), f"{q.ago(t[-1])} की बड़ी मात्रा वाली चाल मिट गई: उस तरफ़ वाले फँसे" if t else "बड़ी मात्रा वाली कोई चाल नहीं मिटी"
def vclu(q): p = q.pf; w = p["p"]; k = [i for i in range(2, len(w) - 2) if w[i] == w[max(0, i - 3):i + 4].max() and w[i] > 1.3 * w.mean()]; return "साल के बड़े जमाव: " + (", ".join(rs(p["g"][i]) for i in sorted(k, key=lambda i: -w[i])[:4]) or "साफ़ जमाव नहीं")
def vdist(q): p = q.pf; w = p["p"] / p["p"].sum(); a = float(w[p["g"] > q.px].sum()); return f"साल का {100 * a:.0f}% काम आज के भाव से ऊपर हुआ, {100 - 100 * a:.0f}% नीचे: " + ("ऊपर फँसे लोग ज़्यादा" if a > .6 else "ज़्यादातर लोग मुनाफ़े में" if a < .35 else "बराबर")
def vmtf(q): q.volume(); w = q.wk[4]; m = q.mo[4]; a, b = w[-2] / max(w[-12:-2].mean(), 1), m[-2] / max(m[-8:-2].mean(), 1) if len(m) > 8 else 1; return f"दिन {q.vr[-1]:.1f}, पिछला हफ़्ता {a:.1f}, पिछला महीना {b:.1f} गुना (अपने-अपने औसत का)"
def pbrk(q, fake):
    q.volume(); H = np.r_[[np.nan] * 20, [q.h[t - 20:t].max() for t in range(20, q.n)]]; T = [t for t in range(60, q.n - 10) if q.c[t] > H[t] and q.c[t - 1] <= H[t - 1]]; f = lambda L: (len(L), np.mean([(q.c[t + 1:t + 11] < H[t]).any() if fake else q.c[t + 10] > q.c[t] for t in L]) if L else 0); a, b = f([t for t in T if q.vr[t] > 1.5]), f([t for t in T if q.vr[t] <= 1.5])
    if a[0] + b[0] < 6: raise No("इस नाम में ऐसी टूटन कम हैं")
    return ("वापस अंदर लौटी" if fake else "10 दिन बाद ऊपर रही") + f": बड़ी मात्रा वाली {a[0]} में {100 * a[1]:.0f}%, छोटी मात्रा वाली {b[0]} में {100 * b[1]:.0f}%" + ("; गिनती कम, भरोसा कम" if min(a[0], b[0]) < 8 else "")
dep(9,
"कितने शेयर हाथ बदले। भागीदारी बताता है, दिशा नहीं।", lambda q: q.g(91), "भाव और मात्रा साथ बढ़ें तो चाल सच्ची।", lambda q: q.g(98), "आज की मात्रा ÷ 50 दिन का औसत।", lambda q: q.g(92), "20 दिन का औसत: आम दिन कैसा होता है।", lambda q: q.g(94), "मात्रा फैल रही है: नई दिलचस्पी।", lambda q: q.g(95), "मात्रा सिकुड़ रही है: इंतज़ार।", lambda q: q.g(96), "2 गुना से ज़्यादा: कुछ हुआ है, ख़बर देखें।", lambda q: q.g(93), "लंबी चाल के बाद सबसे बड़ी मात्रा: अंत हो सकता है।", climax, "चाल चलती रहे पर मात्रा घटे।", vexh, "बड़ी मात्रा, छोटी candle।", absor,
"60 दिन के दायरे में चढ़ते दिनों की मात्रा ज़्यादा।", lambda q: ad(q, 1), "60 दिन के दायरे में गिरते दिनों की मात्रा ज़्यादा।", lambda q: ad(q, -1), "टूटन पर मात्रा 1.5 गुना से ज़्यादा चाहिए।", lambda q: onb(q, 1), "वापसी में मात्रा घटे तो ट्रेंड बचा है।", pullv, "पलटने वाली candle पर बड़ी मात्रा।", revv, "नया मोड़ पर कम मात्रा।", vdiv, "टूटन और मात्रा एक साथ।", lambda q: q.g(100), "बड़ी मात्रा की चाल मिट जाए।", vfail, "मात्रा का सूखना: चाल से पहले की शांति।", lambda q: (0, f"5 दिन की मात्रा 50 दिन की {q.volume()[-5:].mean() / max(q.v[-50:].mean(), 1):.2f} गुना: " + ("सूखी हुई" if q.v[-5:].mean() < .6 * q.v[-50:].mean() else "सूखी नहीं")), "चढ़ती OBV: मात्रा भाव से पहले चल सकती है।", lambda q: q.g(99),
"किस भाव पर सबसे ज़्यादा काम।", lambda q: (0, f"साल भर में {rs(q.pf['poc'])} पर"), "जहाँ काम जमा है वहाँ भाव रुकता है।", vclu, "आज के भाव से ऊपर कितने फँसे हैं।", vdist, "दिन, हफ़्ता, महीना: तीनों की मात्रा।", vmtf, "सुबह की मात्रा हमेशा बड़ी होती है, इसलिए उसी समय से तुलना।", rvt, "इसी नाम की पुरानी टूटन का रिकॉर्ड, मात्रा के हिसाब से।", lambda q: pbrk(q, 0), "कम मात्रा वाली टूटन कितनी बार झूठी निकली।", lambda q: pbrk(q, 1))
# ---------- 10 profile ----------
def inva(q, p, w):
    if not p: raise No("इस हिस्से में मात्रा दर्ज नहीं")
    return (1 if q.px > p["vah"] else -1 if q.px < p["val"] else 0), f"{w}: POC {rs(p['poc'])}, value {z2(p['val'], p['vah'])}; भाव " + ("ऊपर" if q.px > p["vah"] else "नीचे" if q.px < p["val"] else "अंदर")
def frng(q):
    if len(q.W4) < 1: raise No("बड़ा मोड़ नहीं")
    i = q.W4[-1][0] if q.n - q.W4[-1][0] > 10 else q.W4[-2][0] if len(q.W4) > 1 else q.n - 60; p = prof(q.h[i:], q.l[i:], q.v[i:] if q.vol else np.ones(q.n - i)); return inva(q, p, f"आख़िरी बड़े मोड़ ({q.ago(i)}) से")
def nodes(q, hi): p = q.pf; w = p["p"]; k = [i for i in range(1, len(w) - 1) if ((w[i] >= w[i - 1] and w[i] >= w[i + 1] and w[i] > 1.2 * w.mean()) if hi else (w[i] <= w[i - 1] and w[i] <= w[i + 1] and w[i] < .6 * w.mean()))]; a = [rs(p["g"][i]) for i in sorted(k, key=lambda i: abs(p["g"][i] - q.px))[:3]]; return ("पास के भारी इलाके " if hi else "पास के ख़ाली इलाके ") + (", ".join(a) or "नहीं") + (": यहाँ भाव रुकता है" if hi else ": यहाँ से भाव तेज़ी से गुज़रता है")
def devpoc(q): r = q.last; n = len(r["c"]); w = r["v"] if q.m5["vol"] else np.ones(n); a, b = (prof(r["h"][:k], r["l"][:k], w[:k], 30) for k in (max(6, n // 2), n)); return sg(b["poc"] - a["poc"], .1 * q.at), f"{q.tag()} आधे दिन में POC {rs(a['poc'])}, अब {rs(b['poc'])}: " + ("ऊपर खिसका, ख़रीदार मान रहे हैं" if b["poc"] > a["poc"] + .1 * q.at else "नीचे खिसका" if b["poc"] < a["poc"] - .1 * q.at else "वहीं टिका")
def acceptv(q, rej):
    if len(q.ses) < 2: raise No("पिछले दिन की candle नहीं")
    p, e = q.tpo(q.ses[-2]), q.last; a, b = (e["c"] > p["vah"]).mean(), (e["c"] < p["val"]).mean(); c = e["c"][-1]
    if not rej: return (1 if a > .5 else -1 if b > .5 else 0), f"पिछले दिन के value {z2(p['val'], p['vah'])} के ऊपर {100 * a:.0f}% समय, नीचे {100 * b:.0f}%: " + ("ऊँचा भाव मान लिया गया" if a > .5 else "नीचा भाव मान लिया गया" if b > .5 else "नया भाव नहीं माना गया")
    x, y = e["h"].max() > p["vah"] and c < p["vah"], e["l"].min() < p["val"] and c > p["val"]; return (-1 if x and not y else 1 if y and not x else 0), "ऊपर से लौटाया गया" if x and not y else "नीचे से लौटाया गया" if y and not x else "दोनों तरफ़ से लौटा" if x else "value के बाहर से वापसी नहीं"
def bal(q): p = q.tpo(); w = (p["vah"] - p["val"]) / max(p["hi"] - p["lo"], 1e-9); return f"{q.tag()} value दिन के दायरे का {100 * w:.0f}%: " + ("संतुलन, किनारों से बीच की तरफ़ खेल" if w > .6 else "असंतुलन, एक तरफ़ा दिन")
def mprof(q): p = q.tpo(); t = p["t"]; k = int(t.argmax()); n = len(t); return f"{q.tag()} आकृति: " + ("P (ऊपर मोटा: बिकवाल कटे)" if k > .65 * n else "b (नीचे मोटा: ख़रीदार कटे)" if k < .35 * n else "D (बीच में मोटा: संतुलन)") + f", सबसे ज़्यादा समय {rs(p['tpoc'])} पर"
def exc(q): p = q.tpo(); return (1 if p["bot"] >= 2 and p["top"] < 2 else -1 if p["top"] >= 2 and p["bot"] < 2 else 0), f"{q.tag()} ऊपर {'पूँछ है: ऊपर से ठुकराया' if p['top'] >= 2 else 'पूँछ नहीं'}, नीचे {'पूँछ है: नीचे से ठुकराया' if p['bot'] >= 2 else 'पूँछ नहीं'}"
def poor(q): p = q.tpo(); return f"{q.tag()} ऊँचा {rs(p['hi'])} {'अधूरा (poor): फिर छूने की संभावना' if p['t'][-1] >= 2 else 'पूरा'}, निचला {rs(p['lo'])} {'अधूरा (poor)' if p['t'][0] >= 2 else 'पूरा'}"
def aufail(q):
    if len(q.ses) < 2: raise No("पिछले दिन की candle नहीं")
    e, y = q.last, q.ses[-2]; H, L = y["h"].max(), y["l"].min(); c = e["c"][-1]; a, b = e["h"].max() > H and c < H, e["l"].min() < L and c > L; return (-1 if a and not b else 1 if b and not a else 0), f"पिछले दिन के {'ऊँचे ' + rs(H) if a else 'निचले ' + rs(L)} के पार कोई सौदा करने वाला नहीं मिला, भाव लौटा" if a or b else "नीलामी फेल नहीं हुई"
def comp_(q): P = q.ses[-5:]; h, l, v = (np.concatenate([r[k] for r in P]) for k in "hlv"); return inva(q, prof(h, l, v if q.m5["vol"] else np.ones(len(h))), f"{len(P)} दिन मिलाकर")
def msess(q): P = q.tps[-5:]; a = [p["poc"] for p in P]; s = sum(np.sign(np.diff(a))); return sg(s, 1), "रोज़ का POC: " + " → ".join(rs(x) for x in a) + (": ऊपर खिसक रहा" if s > 1 else ": नीचे खिसक रहा" if s < -1 else ": एक जगह")
def naked(q):
    P = q.tps; R = []
    for i, p in enumerate(P[:-1]):
        if not any(z["lo"] <= p["poc"] <= z["hi"] for z in P[i + 1:]): R.append((p["poc"], len(P) - 1 - i))
    R.sort(key=lambda z: abs(z[0] - q.px)); return "अनछुए POC: " + ", ".join(f"{rs(p)} ({d} सत्र पुराना)" for p, d in R[:3]) if R else f"{len(P)} सत्र में सब POC दोबारा छुए जा चुके"
def ptarget(q):
    p = q.pf; L = sorted((x for x in (p["poc"], p["vah"], p["val"]) if (x - q.px) * q.d > .3 * q.at), key=lambda x: abs(x - q.px)); return f"{up(q.d)} का पहला profile लक्ष्य {rs(L[0])}, {abs(L[0] - q.px) / q.at:.1f} ATR" if L else f"{up(q.d)} साल के profile में कोई स्तर बाकी नहीं: खुला रास्ता"
def ib(q): p = q.tpo(); i = p["ib"] or none(0, "पहला घंटा नहीं मिला"); W = [z["ib"][0] - z["ib"][1] for z in q.tps[:-1] if z["ib"]]; c = q.last["c"][-1]; r = (i[0] - i[1]) / max(np.mean(W), 1e-9) if W else 1; return (1 if c > i[0] else -1 if c < i[1] else 0), f"{q.tag()} पहले घंटे का दायरा {z2(i[1], i[0])}, आम का {r:.1f} गुना ({'छोटा: ट्रेंड वाला दिन बन सकता है' if r < .75 else 'बड़ा: दायरे वाला दिन' if r > 1.3 else 'आम'}); बंद भाव " + ("ऊपर" if c > i[0] else "नीचे" if c < i[1] else "अंदर")
dep(10,
"भाव के हर स्तर पर कितना काम हुआ: समय नहीं, जगह।", lambda q: inva(q, q.pf, "साल भर"), "अपने चुने मोड़ से अब तक का profile।", frng, "एक दिन का profile।", lambda q: inva(q, q.tpo(), q.tag()), "चार्ट पर दिख रहे हिस्से का profile: यहाँ 60 दिन।", lambda q: inva(q, prof(q.h[-60:], q.l[-60:], q.v[-60:] if q.vol else np.ones(60)), "60 दिन"), "सबसे ज़्यादा काम वाला भाव; चुंबक की तरह।", lambda q: (0, f"साल {rs(q.pf['poc'])}, भाव से {pp(q.pf['poc'] / q.px - 1)}"), "दिन में POC किधर खिसक रहा है।", devpoc, "70% काम का ऊपरी किनारा।", lambda q: (1 if q.px > q.pf["vah"] else 0, f"{rs(q.pf['vah'])}, भाव {up(q.px - q.pf['vah'])}"), "70% काम का निचला किनारा।", lambda q: (-1 if q.px < q.pf["val"] else 0, f"{rs(q.pf['val'])}, भाव {up(q.px - q.pf['val'])}"),
"भारी इलाका: भाव यहाँ रुकता है।", lambda q: (0, nodes(q, 1)), "ख़ाली इलाका: भाव यहाँ से दौड़ता है।", lambda q: (0, nodes(q, 0)), "काम भाव के ऊपर ज़्यादा है या नीचे।", vdist, "पहले घंटे का दायरा दिन का साँचा देता है।", ib, "नए भाव पर आधे से ज़्यादा समय टिके।", lambda q: acceptv(q, 0), "नए भाव पर जाकर वापस आए।", lambda q: acceptv(q, 1), "चौड़ा value संतुलन, पतला value एकतरफ़ा।", bal, "दिन की आकृति: P, b या D।", mprof, "हर आधे घंटे का एक अक्षर; अक्षर जहाँ ज़्यादा, समय वहाँ ज़्यादा।", lambda q: (0, f"{q.tag()} सबसे ज़्यादा {int(q.tpo()['t'].max())} अक्षर {rs(q.tpo()['tpoc'])} पर"), "जहाँ सिर्फ़ एक आधा घंटा गुज़रा: तेज़ चाल का निशान।", lambda q: (lambda a: (0, f"{q.tag()} अकेले अक्षर {z2(min(a), max(a))} के बीच, {len(a)} खाने" if a else "नहीं"))(q.tpo()["sp"]),
"किनारे पर पूँछ: वहाँ से साफ़ ठुकराया गया।", exc, "पिछले दिन के किनारे के पार कोई सौदा करने वाला न मिले।", aufail, "किनारे पर पूँछ न हो तो काम अधूरा; भाव लौट सकता है।", poor, "कई दिन जोड़कर एक profile।", comp_, "रोज़ का POC किस तरफ़ चल रहा है।", msess, "पुराने दिनों का POC जो दोबारा नहीं छुआ गया।", naked, "लक्ष्य अगले भारी स्तर पर।", ptarget)
# ---------- 11 VSA ----------
def bars_(q, f, k=5):
    q.volume(); return next((i for i in range(q.n - 1, q.n - 1 - k, -1) if f(i)), None)
def vsa(q, f, s, yes, no, k=5): i = bars_(q, f, k); return (s, f"{q.ago(i)}: {yes} (मात्रा {q.vr[i]:.1f} गुना, candle {q.rng[i] / q.a[i - 1]:.1f} ATR)") if i is not None else (0, no)
U = lambda q, i: q.c[i] > q.c[i - 1]; low = lambda q, i: q.v[i] < min(q.v[i - 1], q.v[i - 2]); thin = lambda q, i: q.rng[i] < .8 * q.a[i - 1]; wide = lambda q, i: q.rng[i] > 1.3 * q.a[i - 1]
nod = lambda q: vsa(q, lambda i: U(q, i) and low(q, i) and thin(q, i) and q.vr[i] < .9, -1, "चढ़ती पतली candle पर कम मात्रा: ख़रीदार नहीं", "5 दिन में No Demand candle नहीं"); nos = lambda q: vsa(q, lambda i: not U(q, i) and low(q, i) and thin(q, i) and q.vr[i] < .9, 1, "गिरती पतली candle पर कम मात्रा: बिकवाल नहीं", "5 दिन में No Supply candle नहीं")
ut = lambda q, i: q.h[i] > q.h[i - 10:i].max() and q.pos[i] < .35 and q.rng[i] > q.a[i - 1]; so = lambda q, i: q.l[i] < q.l[i - 10:i].min() and q.pos[i] > .65 and q.rng[i] > q.a[i - 1]
def evr(q): q.volume(); i = q.n - 1; e, r = q.vr[i], abs(q.c[i] - q.c[i - 1]) / q.a[i - 1]; s = sg(q.c[i] - q.c[i - 1]); return (0 if e < 1.3 else s if r > .8 else 0), f"मेहनत (मात्रा) {e:.1f} गुना, नतीजा {r:.1f} ATR: " + ("मेहनत का पूरा फल" if e > 1.3 and r > .8 else "मेहनत बेकार गई: सामने कोई खड़ा है" if e > 1.5 and r < .4 else "बिना मेहनत के चाल: भरोसा कम" if e < .7 and r > .8 else "आम")
def fut(q):
    q.volume()
    for i in range(q.n - 2, q.n - 15, -1):
        if ut(q, i): k = (q.c[i + 1:] > q.h[i]).any(); return (1 if k else 0), f"{q.ago(i)} का upthrust {rs(q.h[i])} " + ("पार हो गया: बिकवाल हारे" if k else "अब तक टिका है")
    return 0, "15 दिन में upthrust नहीं"
def hidden(q, s): q.volume(); k = [i for i in range(q.n - 10, q.n) if (q.c[i] < q.c[i - 1]) == (s > 0) and q.vr[i] > 1.2 and (q.pos[i] > .6 if s > 0 else q.pos[i] < .4)]; return (s if len(k) >= 2 else 0), f"10 दिन में {len(k)} बार {'गिरे दिन में बड़ी मात्रा पर ऊपर बंद' if s > 0 else 'चढ़े दिन में बड़ी मात्रा पर नीचे बंद'}" + (": छिपी " + ("ख़रीद" if s > 0 else "बिक्री") + " जैसा" if len(k) >= 2 else "")
SIG = [(lambda q, i: q.vr[i] > 1.8 and not U(q, i) and q.pos[i] > .5, 1), (so, 1), (lambda q, i: not U(q, i) and low(q, i) and thin(q, i), 1), (lambda q, i: q.vr[i] > 1.8 and U(q, i) and q.pos[i] < .5, -1), (ut, -1), (lambda q, i: U(q, i) and low(q, i) and thin(q, i), -1)]
def back(q, s): q.volume(); n = sum(f(q, i) for i in range(q.n - 40, q.n) for f, k in SIG if k == s); m = sum(f(q, i) for i in range(q.n - 40, q.n) for f, k in SIG if k == -s); return (s if n > 1.4 * m and n >= 4 else 0), f"40 दिन में {'ताक़त' if s > 0 else 'कमज़ोरी'} के {n} निशान, उल्टे {m}"
def vset(q):
    L = [(n, f(q)) for n, f in (("No Supply", nos), ("No Demand", nod), ("Shakeout", lambda q: vsa(q, lambda i: so(q, i), 1, "", "")), ("Upthrust", lambda q: vsa(q, lambda i: ut(q, i), -1, "", "")))]; k = [(n, v[0]) for n, v in L if v[0]]; g = [(n, s) for n, s in k if s == q.tr]; return (g[0][1] if g else 0), (f"{g[0][0]} ट्रेंड की तरफ़: अगली candle इसके {'ऊपर' if g[0][1] > 0 else 'नीचे'} निकले तो setup" if g else "ट्रेंड की तरफ़ कोई VSA setup नहीं")
dep(11,
"मात्रा = मेहनत, candle का फैलाव = नतीजा, बंद भाव = किसकी जीत।", evr, "चौड़ी candle: एक तरफ़ हावी; पतली: बराबरी।", lambda q: q.g(35), "मेहनत बड़ी, नतीजा छोटा: सामने कोई बड़ा खड़ा है।", evr, "चढ़ाई में ख़रीदार ग़ायब।", nod, "गिरावट में बिकवाल ग़ायब।", nos, "गिरावट में बड़ी मात्रा पर ऊपर बंद: ब्रेक लगा।", lambda q: vsa(q, lambda i: q.c[i - 1] < q.c[i - 6] and q.vr[i] > 1.8 and q.pos[i] > .5, 1, "गिरावट को बड़ी मात्रा ने रोका", "5 दिन में नहीं"), "घबराहट की सबसे बड़ी बिक्री: अक्सर तले के पास।", lambda q: vsa(q, lambda i: not U(q, i) and q.vr[i] > 2.5 and wide(q, i) and q.c[i] < q.c[i - 15], 1, "घबराहट वाली बिक्री", "20 दिन में नहीं", 20), "लालच की सबसे बड़ी ख़रीद: अक्सर शिखर के पास।", lambda q: vsa(q, lambda i: U(q, i) and q.vr[i] > 2.5 and wide(q, i) and q.c[i] > q.c[i - 15] + 3 * q.a[i], -1, "लालच वाली ख़रीद", "20 दिन में नहीं", 20),
"नया ऊँचा बनाकर नीचे बंद: ऊपर फँसाया।", lambda q: vsa(q, lambda i: ut(q, i), -1, "ऊपर जाकर नीचे बंद", "5 दिन में नहीं"), "upthrust का ऊँचा पार हो तो बिकवाल ग़लत थे।", fut, "नया निचला बनाकर ऊपर बंद: नीचे डराया।", lambda q: vsa(q, lambda i: so(q, i), 1, "नीचे जाकर ऊपर बंद", "5 दिन में नहीं"), "पुराने तले के पास कम मात्रा वाली जाँच।", lambda q: vsa(q, lambda i: q.l[i] < q.l[i - 10:i].min() + .5 * q.a[i] and q.vr[i] < .7 and q.pos[i] > .5, 1, "कम मात्रा पर तला जाँचा और टिका", "5 दिन में नहीं"), "गिरे दिन, बड़ी मात्रा, पर ऊपर बंद।", lambda q: hidden(q, 1), "चढ़े दिन, बड़ी मात्रा, पर नीचे बंद।", lambda q: hidden(q, -1), "40 दिन के ताक़त वाले निशान।", lambda q: back(q, 1), "40 दिन के कमज़ोरी वाले निशान।", lambda q: back(q, -1), "मात्रा और candle एक ही बात कहें।", revv, "VSA का निशान ढाँचे की तरफ़ हो तभी काम का।", lambda q: (lambda v: (v[0] if v[0] == q.tr else 0, f"निशान: {v[1]}; ढाँचा {w1[q.tr]}"))(max((nos(q), nod(q)), key=lambda z: abs(z[0]))), "stop उड़ने वाली जगह पर VSA का निशान सबसे भारी।", lambda q: (lambda a: (a[0] if a[0] and q.vol and q.vr[-6:].max() > 1.5 else 0, a[1] + (f"; 6 दिन की सबसे बड़ी मात्रा {q.vr[-6:].max():.1f} गुना" if q.vol else "")))(q.g(75)), "ट्रेंड की तरफ़ का निशान और अगली candle की पुष्टि।", vset)
