"""Agents that came from outside projects. Their published rules were read, rewritten here and tested; none of their code is copied, installed or run, and nothing here can reach a key, a broker or a paid AI service.
Test: 24 Dec 2026, NSE shares 2017-2026 (delisted ones included), next-open entry, the app's own stop, exit and costs, three new trades a day, ten open. Fixed before the test: join only with Profit Factor 1.2 or more, t 2 or more, and better than each of five random pickers. `research/agents_2026-12-24` repeats it.
`rk` is the average of the last three years only. The ranking uses it, so the chief does not follow a new agent on its old good years."""
import numpy as np, quant as Q
NAMES = dict(debate="Bull-Bear बहस", ichi="Ichimoku ट्रेंड")
WHAT = dict(debate="तेज़ी और मंदी वाले पक्ष अंक देते हैं; तेज़ी 5 अंक से जीते और मंदी के पास एक से ज़्यादा आपत्ति न हो तभी सौदा", ichi="9 दिन की रेखा 26 दिन वाली को ऊपर काटे और भाव Ichimoku बादल के ऊपर हो")
FROM = dict(debate="TradingAgents", ichi="Vibe-Trading")
TEST = dict(debate=dict(n=896, win=33, r=.28, pf=1.43, y="2017–26", rk=-.09), ichi=dict(n=697, win=35, r=.18, pf=1.30, y="2017–26", rk=.01))
def rmax(x, n):
    y = np.full(len(x), np.nan)
    if len(x) >= n: y[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).max(1)
    return y
def fresh(x): x = np.asarray(x, bool); y = x.copy(); y[1:] &= ~x[:-1]; y[:252] = False; return y
def ichimoku(f):
    h, l, c = f["h"], f["l"], f["c"]; mid = lambda n: (rmax(h, n) - rmax(-l, n)) / 2; t, k = mid(9), mid(26); a, b = Q.shift((t + k) / 2, 26), Q.shift(mid(52), 26)
    with np.errstate(invalid="ignore"): x = (t > k) & (Q.shift(t) <= Q.shift(k)) & (c > np.fmax(a, b)) & (a > b)
    x[:252] = False; return x
BULL = ("20 दिन का औसत 50 के ऊपर", "50 दिन का औसत 200 के ऊपर", "70% शेयरों से मज़बूत", "बड़े volume पर मज़बूत बंद", "साल के ऊँचे के पास", "6 महीने में 10% से ज़्यादा चढ़ा", "ख़रीद का volume ज़्यादा")
BEAR = ("बहुत तेज़ भाग चुका (RSI 75 से ऊपर)", "औसत से 20% दूर", "200 दिन के औसत से नीचे", "बिक्री का volume ज़्यादा", "रोज़ की चाल 5% से बड़ी", "20 दिन का निचला टूटा")
def sides(f, rs):
    o, c, v = f["o"], f["c"], f["v"]; up = Q.sma(np.where(c > o, v, 0.), 20); dn = Q.sma(np.where(c > o, 0., v), 20)
    with np.errstate(invalid="ignore"): return (f["e20"] > f["e50"], f["e50"] > f["e200"], rs >= .7, (f["vr"] >= 1.5) & (f["cpos"] > .6), c > .9 * f["hh250"], f["mom"] > .1, up > 1.2 * dn), (f["rsi"] > 75, c > 1.2 * f["e50"], c < f["e200"], dn > up, f["atr"] / c > .05, c < f["ll20"])
def debate(f, rs):
    """Bull and bear state their case from the same facts. Returns the margin on the day the case is newly won, else 0."""
    A, B = sides(f, rs); a, b = sum(x * 1 for x in A), sum(x * 1 for x in B); return np.where(fresh((a - b >= 5) & (b <= 1)), a - b, 0)
def rows(S, H):
    """Signals of the stored window in the ranker's own row form. Score is far below zero, so no ML rule can take them for its own."""
    N = {s: j for j, s in enumerate(H.names)}; out = []
    for s, f in S["feats"].items():
        j, ix = N[s], f["ix"]; rs = np.nan_to_num(S["RS"][j, ix], nan=.5); m = debate(f, rs)
        for k, x in (("debate", m + rs * (m > 0)), ("ichi", ichimoku(f) * (1 + rs))):
            for i in np.where(x > 0)[0]:
                if not S["U"][j, ix[i]]: continue
                why = NAMES[k]
                if k == "debate": A, B = sides(f, rs); no = [t for t, z in zip(BEAR, B) if z[i]]; why = f"तेज़ी {sum(int(z[i]) for z in A)} अंक, मंदी {len(no)}" + (f" ({no[0]})" if no else "")
                out.append(dict(s=s, k=k, t=int(ix[i]), i=int(i), score=float(x[i]) - 100, c=float(f["c"][i]), a=float(f["atr"][i]), why=why))
    return out
# ---------- what was looked at and what was decided: name, link, decision, reason ----------
G, V = "https://github.com/", ("जुड़ा", "टेस्ट में फ़ेल", "पहले से है", "नहीं जोड़ा")
AUDIT = [
    ["TradingAgents", G + "TauricResearch/TradingAgents", 0, "Bull-Bear बहस का तरीका जुड़ा। असली project पैसे वाली AI और अमेरिकी डेटा माँगता है, इसलिए उसका code नहीं चलाया"],
    ["Vibe-Trading: Ichimoku", G + "HKUDS/Vibe-Trading", 0, "10 साल के टेस्ट में पास: PF 1.30"],
    ["Vibe-Trading: तीन इंडिकेटर का वोट", G + "HKUDS/Vibe-Trading", 1, "PF 1.23, पर भरोसे का स्तर शर्त से कम; 2024 से घाटे में"],
    ["Vibe-Trading: Smart Money (BOS + FVG)", G + "HKUDS/Vibe-Trading", 1, "PF 1.12; 2024 से घाटे में"],
    ["Vibe-Trading: कम उतार-चढ़ाव", G + "HKUDS/Vibe-Trading", 1, "PF 1.13; 2024 से घाटे में"],
    ["Vibe-Trading: Multi-factor", G + "HKUDS/Vibe-Trading", 1, "पूरे 10 साल में घाटा, PF 0.87"],
    ["Qlib: Alpha158 जैसा ranker", G + "microsoft/qlib", 1, "PF 1.08, random चुनाव के बराबर"],
    ["QuantMind: जाँचो और चुनो", "https://agentgid.com/agents/quantmind/", 1, "सबसे अच्छी चल रही रणनीति चुनने वाला नियम: PF 1.21, पर भरोसे का स्तर कम"],
    ["AI Hedge Fund", G + "virattt/ai-hedge-fund", 3, "Buffett जैसे एजेंट सिर्फ़ पैसे वाली AI के prompt हैं और अमेरिकी डेटा माँगते हैं; उनका NSE पर ईमानदार टेस्ट संभव नहीं"],
    ["FinRobot", G + "AI4Finance-Foundation/FinRobot", 3, "कंपनी की रिपोर्ट लिखता है, सौदे का संकेत नहीं देता"],
    ["PanWatch", "https://agentgid.com/agents/panwatch/", 2, "निगरानी और alert: मौका शिकारी यह करता है"],
    ["AI-Trader", G + "HKUDS/AI-Trader", 2, "दूसरों के सौदे copy करना: मुख्य एजेंट यह करता है; code पर कोई license नहीं"],
    ["Indian-Option-MCP", G + "devag7/Indian-Option-MCP", 2, "NSE option chain, Greeks, max pain: Option विभाग में है"],
    ["TradingAgents-CN और astock", G + "hsliuping/TradingAgents-CN", 3, "चीन के बाज़ार के लिए; CN के कुछ हिस्सों का license खुला नहीं"],
    ["OpenAlice, LangAlpha", "https://agentgid.com/categories/trading-agents/", 3, "असली broker खाते तक पहुँच माँगते हैं"],
    ["Hummingbot, CloddsBot, Nofx, AIMM, Hyper Alpha Arena", "https://agentgid.com/categories/trading-agents/", 3, "क्रिप्टो या विदेशी बाज़ार के लिए"],
    ["LiteLLM, Langfuse, garak", "https://agentgid.com", 3, "AI model वाले ऐप के औज़ार; इस ऐप में कोई बाहरी AI model नहीं चलता"],
    ["Decepticon", "https://agentgid.com", 3, "hacking का औज़ार"]]
