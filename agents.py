"""The committee. Each agent looks at one thing, votes and gives its reason. The tested rule (ML score + market breadth) and the Risk Guardian decide;
the other votes are recorded with every trade and earn weight only when their record proves useful."""
import numpy as np, quant as Q
def A(n, d, v, w): return dict(n=n, d=d, v=round(float(max(-1, min(1, v))), 2), w=w)
def pct(x): return f"{x * 100:+.1f}%"
def equity(r, f, S, ctx, model):
    i = r["i"]; o, h, l, c, v = (f[k] for k in "ohlcv"); a = f["atr"][i]; x = c[i]; out = []; up = v[i - 19:i + 1][c[i - 19:i + 1] > o[i - 19:i + 1]].sum(); dn = v[i - 19:i + 1].sum() - up
    out.append(A("Trend", "Technical", 1 if f["e20"][i] > f["e50"][i] > f["e200"][i] else -.5, f"भाव 50 दिन के औसत से {pct(x / f['e50'][i] - 1)}, 200 दिन से {pct(x / f['e200'][i] - 1)}"))
    w = c[:i + 1][::-1][::5][::-1]; e = Q.ema(w, 10); m = c[:i + 1][::-1][::21][::-1]
    out.append(A("Multi-Timeframe", "Technical", (.5 if w[-1] > e[-1] else -.5) + (.5 if len(m) > 6 and m[-1] > m[-7] else -.5), f"साप्ताहिक ट्रेंड {'ऊपर' if w[-1] > e[-1] else 'नीचे'}, 6 महीने में {pct(m[-1] / m[-7] - 1) if len(m) > 6 else '—'}"))
    b = abs(x - o[i]) / max(h[i] - l[i], 1e-9); out.append(A("Candlestick", "Candlestick", (f["cpos"][i] - .5) * 2 * (.5 + b / 2), f"बंद भाव दिन की रेंज के {f['cpos'][i] * 100:.0f}% पर, body {b * 100:.0f}%"))
    out.append(A("Volume", "Volume & Order Flow", min(1, (f["vr"][i] - 1) / 1.5), f"वॉल्यूम 50 दिन के औसत का {f['vr'][i]:.1f} गुना"))
    out.append(A("Institutional Footprint", "Institutional", (up - dn) / max(up + dn, 1), f"20 दिन में {up / max(up + dn, 1) * 100:.0f}% वॉल्यूम चढ़ते दिनों पर (order-book डेटा नहीं)"))
    out.append(A("Market Structure", "Structure", 1 if x > f["hh55"][i] else .3 if x > f["hh20"][i] else -.2, "55 दिन का ऊँचा टूटा (BOS)" if x > f["hh55"][i] else "20 दिन का ऊँचा टूटा" if x > f["hh20"][i] else "अभी पुराने दायरे में"))
    out.append(A("Relative Strength", "Equity", (r["rs"] - .5) * 2, f"{r['rs'] * 100:.0f}% शेयरों से मज़बूत (6 महीने)"))
    sq = f["sq"][i]; vol = a / x; out.append(A("Volatility", "Volatility", .5 if vol < .035 else -.5 if vol > .06 else 0, f"रोज़ की चाल {vol * 100:.1f}%, दायरा {sq * 100:.0f}%"))
    ext = (x - f["e20"][i]) / a; fake = int(f["vr"][i] < 1.2) + int(f["cpos"][i] < .6) + int(ext > 4); out.append(A("Fake Breakout", "Structure", .6 - .6 * fake, ["नकली ब्रेकआउट के लक्षण नहीं", "एक लक्षण कमज़ोर", "नकली ब्रेकआउट का ख़तरा", "नकली ब्रेकआउट का बड़ा ख़तरा"][fake]))
    se = ctx["sector"].get(r["s"]); g = ctx["secrs"].get(se); out.append(A("Sector Rotation", "Market", 0 if g is None else (g - .5) * 3, f"{se}: औसत ताक़त {g * 100:.0f}/100" if g is not None else "सेक्टर की जानकारी नहीं"))
    out.append(A("Market Breadth", "Market", (ctx["breadth"] - .5) * 5, f"{ctx['breadth'] * 100:.0f}% शेयर 50 दिन के औसत के ऊपर"))
    out.append(A("News & Event", "Event", -1 if ctx["event"](r["s"]) else 0, ctx["event"](r["s"]) or "अगले सत्र तक नतीजे की तारीख़ नहीं"))
    t = model["tour"][r["k"]]["all"]; ev = t.get("r", 0); out.append(A("Probability & EV", "Statistics", ev * 2, f"जीत {t.get('win')}%, औसत जीत/हार {t.get('rr')}, हर ₹1 जोखिम पर औसत {ev:+.2f}"))
    out.append(A("ML Ranker", "Machine Learning", (r["score"] - S["bar"]) * 10, f"score {r['score'] * 100:.1f}, ज़रूरी {S['bar'] * 100:.1f}"))
    out.append(A("Liquidity", "Risk", 1 if r["to"] > 5e8 else .3, f"रोज़ का कारोबार ₹{r['to'] / 1e7:.0f} करोड़"))
    bull = sorted(out, key=lambda z: -z["v"])[:3]; bear = sorted(out, key=lambda z: z["v"])[:3]
    out.append(A("Bull Researcher", "Debate", sum(z["v"] for z in bull) / 3, "पक्ष में: " + "; ".join(z["w"] for z in bull if z["v"] > 0)))
    out.append(A("Bear Researcher", "Debate", sum(z["v"] for z in bear) / 3, "ख़िलाफ़: " + ("; ".join(z["w"] for z in bear if z["v"] < .2) or "कोई बड़ा तर्क नहीं")))
    return out
def commodity(s, f, i, px, model):
    c = f["c"]; a = f["atr"][i]; t = model["com"]["supertrend_long"]["all"]
    return [A("Commodity Trend", "Commodity", f["st"][i], "Supertrend ऊपर पलटा" if f["st"][i] > 0 else "Supertrend नीचे"), A("Trend", "Technical", 1 if c[i] > f["e200"][i] else -.5, f"200 दिन के औसत से {pct(c[i] / f['e200'][i] - 1)}"),
            A("Volatility", "Volatility", 0, f"रोज़ की चाल {a / c[i] * 100:.1f}%"), A("Probability & EV", "Statistics", t["r"] * 2, f"जीत {t['win']}%, औसत जीत/हार {t['rr']}, हर ₹1 जोखिम पर {t['r']:+.2f}")]
def regime(n, vix, breadth):
    """n: NIFTY features at the last close."""
    c, e20, e50, e200 = (n[k][-1] for k in ("c", "e20", "e50", "e200")); d = abs(c - n["c"][-21]) / max(np.abs(np.diff(n["c"][-21:])).sum(), 1e-9)
    name = "तेज़ी" if c > e50 > e200 and d > .25 else "मंदी" if c < e50 and e50 < e200 and d > .25 else "कमज़ोरी" if c < e50 else "सुस्त / दायरे में"
    return dict(name=name, eff=round(float(d), 2), n50=round(float(c / e50 - 1) * 100, 1), n200=round(float(c / e200 - 1) * 100, 1), vix=round(float(vix), 1), breadth=round(float(breadth) * 100, 1), close=round(float(c), 1), ok=bool(breadth > .5))
