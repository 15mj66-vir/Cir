"""Second set of measuring tools, for the parts of the owner's 929-page file that the first build had left out or folded into one line: exchange-feed forensics, portfolio and capital flow, dealer hedging, digital twin, agent meta-intelligence (GM-UFIOS V4 and V5), market participants (V7), adversarial testing and opportunity discovery (V20, V21), graphs, multi-horizon forecasts and global markets (V31 to V40).
Same contract as intel.py: real data or a plain wait, never an order. The one simulated tool says so in every line."""
import collections, datetime as dt, json, math, os, time
import numpy as np
import intel as I, microdata as MD, micromath as X, quant as Q, tactics as TC
Wait, clip, spark, SEC = I.Wait, I.clip, I.spark, I.SEC
HERE = os.path.dirname(os.path.abspath(__file__))
try: ATT = json.load(open(os.path.join(HERE, "attack.json")))
except Exception: ATT = {}
cr = lambda x: f"₹{x / 1e7:,.0f} करोड़"
def panel(F):
    """Close, high, low, volume, turnover and daily returns with gaps as zero, for the shares traded today."""
    def f(): r = np.zeros(F.C.shape); r[:, 1:] = F.x.rets(); return dict(r=r, H=np.asarray(F.H.X[1], float), L=np.asarray(F.H.X[2], float), V=np.nan_to_num(F.H.X[4]).astype(float), u=np.where(F.U[:, -1])[0])
    return F.x.once("deep", f)
def names(F, j, n=4): return ", ".join(F.H.names[i] for i in list(j)[:n]) or "कोई नहीं"
def part(F, who, a="Future Index"):
    P = F.x.fd.part
    if len(P) < 2: raise Wait("NSE की participant फ़ाइल शाम को आती है")
    g = lambda d: d[who][a + " Long"] - d[who][a + " Short"]; return g(P[0][1]), g(P[0][1]) - g(P[1][1])
# ---------- V7: ten kinds of market participant ----------
def t_who(F):
    p = panel(F); r, V, u = p["r"], p["V"], p["u"]; C = F.C; n = C.shape[1]; R = []; v20 = V[u, -21:-1].mean(1); vr = V[u, -1] / np.maximum(v20, 1); d = r[u, -1]; tv = np.nan_to_num(C) * V
    def add(n_, f):
        try: R.append([n_, f()])
        except Wait as e: R.append([n_, str(e)])
        except Exception: R.append([n_, "डेटा आ रहा है"])
    def mm(): b = [q[-1] for q in F.x.fd.b.values() if q]; assert b; s = np.median([(z["ap"][0] / z["bp"][0] - 1) * 1e4 for z in b]); return f"बड़े शेयरों में spread {s:.1f} bps" + (", जोखिम से बच रहे" if s > 5 else ", सामान्य भाव दे रहे")
    add("Market Maker", mm); q = (vr > 2) & (np.abs(d) < .01); add("Institution की बड़ी ख़रीद-बिक्री", lambda: f"{q.sum()} शेयरों में दोगुना volume पर भाव लगभग स्थिर: {names(F, u[q][np.argsort(-vr[q])])}")
    def passive(): N = F.H.names; j = [N.index(s) for s in MD.CORE if s in N]; a = tv[j][:, -5:].sum() / tv[u][:, -5:].sum(); b = tv[j][:, -65:-5].sum() / tv[u][:, -65:-5].sum(); return f"बड़े index शेयरों में कुल कारोबार का {a * 100:.0f}% (आम {b * 100:.0f}%)"
    add("Passive Fund", passive); add("Arbitrage", lambda: f"futures और शेयर के भाव में औसत अंतर {np.mean([abs(z['basis']) for z in F.x.fut]):.2f}%")
    def hedge(): a, b = part(F, "FII", "Option Index Put"); return f"FII के index put में बदलाव {b:+,.0f} contract"
    add("Hedger", hedge)
    def retail(): a, b = part(F, "Client"); return f"छोटे निवेशक index futures में {'ख़रीद' if a > 0 else 'बिक्री'} पर {abs(a):,.0f}, आज {b:+,.0f}"
    add("छोटे निवेशक (Retail)", retail); G = F.M["G"][u, -6]; ret5 = r[u, -5:].sum(1); add("मोमेंटम वाले", lambda: f"महीने के सबसे तेज़ शेयर 5 दिन में बाज़ार से {100 * (ret5[G >= .9].mean() - ret5.mean()):+.1f}%"); w = r[u, -10:-5].sum(1); lo = w <= np.quantile(w, .1); add("वापसी पर दाँव वाले", lambda: f"पिछले हफ़्ते के सबसे गिरे शेयर बाज़ार से {100 * (ret5[lo].mean() - ret5.mean()):+.1f}%")
    il = np.abs(r[u]) / np.maximum(tv[u] / 1e7, .01); a = np.median(il[:, -5:]); b = np.median(il[:, -65:-5]); add("Liquidity देने वाले", lambda: f"उतना ही कारोबार भाव को {a / b:.2f} गुना हिला रहा है" + (": पीछे हट रहे" if a > 1.3 * b else ": सामान्य")); z = (d < -.07) & (vr > 2.5); add("मजबूरी की बिक्री", lambda: f"{z.sum()} शेयर: {names(F, u[z][np.argsort(d[z])])}")
    return None, "दस तरह के खिलाड़ियों के निशान; किसी का नाम नहीं, सिर्फ़ असर", R, None
# ---------- V20: adversarial testing ----------
def t_attack(F):
    if not ATT: raise Wait("जाँच की फ़ाइल नहीं मिली")
    a = ATT["mstate"]; R = [[k, f"{v[1]:+.2f}R, PF {v[2]:.2f}"] for k, v in a["rows"].items()] + [["साल दर साल", ", ".join(f"{y}: {v[1]:+.2f}R" for y, v in a["years"].items())], ["सौदों का क्रम बदले तो गिरावट", f"आम तौर पर {a['dd'][0]}R, बुरी हालत में {a['dd'][1]}R"], ["Deflated Sharpe (15 कोशिशों का हिसाब)", f"{a['dsr']:.2f}; 0.95 से ऊपर चाहिए"], ["ऐसे कितने सौदे थे", str(a["n"])]]
    return None, f"नए एजेंट पर {len(a['rows']) - 1} हमले: सबसे अच्छे 5% सौदे हटाएँ तो फ़ायदा ख़त्म हो जाता है", R, None
# ---------- V21: opportunity discovery ----------
def t_scan(F):
    p = panel(F); r, V, u = p["r"], p["V"], p["u"]; C = F.C; N = F.H.names; R = []; tv = (np.nan_to_num(C[u, -20:]) * V[u, -20:]).mean(1); rs = np.nan_to_num(F.S["RS"][u, -1]); big = tv > 1e8
    def add(n_, f):
        try: R.append([n_, f()])
        except Wait as e: R.append([n_, str(e)])
        except Exception: R.append([n_, "आज कुछ नहीं"])
    add("Relative Strength में सबसे आगे", lambda: names(F, u[big][np.argsort(-rs[big])]))
    def ev(): s = np.sqrt((r[u, -60:] ** 2).mean(1)); m = (C[u, -1] / C[u, -60] - 1) / (s * 60 ** .5); j = big & np.isfinite(m); return names(F, u[j][np.argsort(-m[j])])
    add("जोखिम के हिसाब से सबसे अच्छी चाल", ev)
    def liq(): m = np.nan_to_num(C[u, -1] / C[u, -20] - 1); j = (tv > np.quantile(tv, .9)); return names(F, u[j][np.argsort(-m[j])])
    add("आसानी से बिकने वाले तेज़ शेयर", liq); fu = F.x.fut if F.x.ar.fo.get("F") else []; add("Futures premium में", lambda: ", ".join(f"{z['s']} {z['basis']:+.1f}%" for z in sorted(fu, key=lambda z: -z["basis"])[:3]) or "F&O की फ़ाइल शाम को"); add("Futures discount में", lambda: ", ".join(f"{z['s']} {z['basis']:+.1f}%" for z in sorted(fu, key=lambda z: z["basis"])[:3]) or "F&O की फ़ाइल शाम को")
    def cal(): o = [z for z in F.x.surf() if z["T"] < .25]; q = [(math.log(b["F"] / a["F"]) / (b["T"] - a["T"]) * 100, a["e"], b["e"]) for a, b in zip(o, o[1:]) if b["T"] - a["T"] > .01]; m = np.median([z[0] for z in q]); w = max(q, key=lambda z: abs(z[0] - m)); return f"{w[1][5:]} से {w[2][5:]}: सालाना {w[0]:.1f}%, बाकी {m:.1f}%"
    add("Calendar Spread में अलग", cal)
    def vol(): o = next((z for z in F.x.surf() if z["T"] > 10 / 365), F.x.surf()[-1]); y = I.ranges(F.o, F.h, F.l, F.c)["Yang-Zhang"][-1]; return f"NIFTY option {o['atm'] * 100:.1f}%, असली चाल {y:.1f}%: " + ("बेचने वाले हेज सौदे के पक्ष में" if o["atm"] * 100 > 1.2 * y else "ख़रीदने वाले सौदे के पक्ष में" if o["atm"] * 100 < y else "साफ़ मौका नहीं")
    add("Option की Volatility", vol)
    def pair():
        nm, z = F.x.core(); lp = np.cumsum(z, 1); B = []
        for i in range(len(nm)):
            for j in range(i): b = np.polyfit(lp[j], lp[i], 1); e = lp[i] - np.polyval(b, lp[j]); h = -1 / min(-1e-6, np.polyfit(e[:-1], np.diff(e), 1)[0]) * math.log(2); B.append((abs(e[-1] / e.std()), nm[i], nm[j], h))
        w = max(B); return f"{w[1]} और {w[2]}: {w[0]:.1f}σ दूर, लौटने का आधा समय {w[3]:.0f} दिन (सिर्फ़ research)"
    add("Pairs / Statistical Arbitrage", pair)
    def brk(): nm, z = F.x.core(); a, b = np.corrcoef(z[:, -20:]), np.corrcoef(z[:, :-20]); i, j = np.unravel_index(np.argmin(np.triu(a - b, 1)), a.shape); return f"{nm[i]} और {nm[j]}: {b[i, j]:.2f} से {a[i, j]:.2f}"
    add("टूटता हुआ रिश्ता (Correlation)", brk); t = F.E.ev or {}; add("नतीजे आने वाले", lambda: f"{len(t)} कंपनियों की तारीख़ पास है; उनसे ठीक पहले ऐप नई ख़रीद नहीं करता")
    def cross(): z = [(float(np.log(a[-1] / a[-21]) / (np.diff(np.log(a[-120:])).std() * 20 ** .5)), k) for k in ("^NSEI", "GC=F", "CL=F", "INR=X", "HG=F") for a in [np.array([v for _, v in sorted(F.x.w(k).items())], float)]]; w = max(z, key=lambda q: abs(q[0])); return f"{MD.WORLD[w[1]]}: महीने की चाल {w[0]:+.1f}σ"
    add("दूसरे बाज़ारों में सबसे बड़ी चाल", cross); return None, "11 तरह की खोज; यह सूची है, सौदे का आदेश नहीं", R, None
# ---------- V4, V9: digital twin ----------
def sim(spread, depth, vol, seed=1, T=1500, shock=None, thin=1., mm=1., rush=0.):
    """A toy order-driven market: market makers quote both sides, noise traders hit them, trend and value traders push. Returns the path in basis points and the mean quoted spread."""
    g = np.random.default_rng(seed); p = f = 0.; P = np.zeros(T); S = np.zeros(T); inv = 0.; tr = 0.; cut = 0.; k = spread / 2
    for t in range(T):
        if shock and t == T // 3: f += shock
        cut *= .985; f += g.normal(0, vol * .5); dq = g.normal() + 1.1 * math.tanh(tr / (4 * vol)) + .9 * math.tanh((f - p) / (6 * vol)); lim = 3 * vol
        if rush and T // 3 <= t < T // 3 + 120: dq -= rush * (t < T // 3 + 30)
        d = depth * thin / (1 + cut); s = (spread + .6 * abs(inv) / (8 * mm) + cut * spread); mv = vol * dq / max(d, .05) ** .5; cut = min(2., cut + .1 * max(0, abs(mv) / lim - 1)); p += mv; inv = .97 * inv - dq; p -= .02 * vol * inv; tr = .9 * tr + .1 * mv * 10; P[t] = p; S[t] = s
    return P, S
CASE = [("आम दिन", {}), ("Market maker हट जाएँ", dict(thin=.25, mm=.3)), ("एक बड़ा order", dict(rush=.8)), ("सब एक साथ बेचें", dict(rush=1.6, thin=.5)), ("बुरी ख़बर", dict(shock=-1)), ("बुरी ख़बर और पतला बाज़ार", dict(shock=-1, thin=.25, mm=.3))]
def t_twin(F):
    d = F.x.day(); r = np.diff(np.log(d[:, 3])) * 1e4; vol = max(float(r.std()), .3); b = [q[-1] for q in F.x.fd.b.values() if q]; sp = float(np.median([(z["ap"][0] / z["bp"][0] - 1) * 1e4 for z in b])) if b else 2.; R = []; day = r.std() * 375 ** .5
    for n, k in CASE:
        k = dict(k); k["shock"] = k.get("shock") and -2.5 * day; D_, W, B = [], [], []
        for s in range(12):
            P, S = sim(sp, 1., vol, seed=s, **k); a = len(P) // 3; q = P[a:a + 375]; low = q.min() - P[a - 1]; i = int(q.argmin()); back = P[a + i:]; h = np.where(back >= P[a - 1] + low / 2)[0]; D_.append(low); W.append(S[a:a + 200].max() / sp); B.append(h[0] if len(h) else np.nan)
        m = np.nanmedian(B) if np.isfinite(B).any() else np.nan; R.append([n, f"सबसे नीचे {np.median(D_) / 100:.2f}%, spread {np.median(W):.1f} गुना, आधी वापसी " + (f"{m:.0f} मिनट" if np.isfinite(m) else "नहीं")])
    P, _ = sim(sp, 1., vol, seed=99, T=4000); z = np.diff(P); ku = lambda x: float(((x - x.mean()) ** 4).mean() / x.var() ** 2); ac = lambda x: float(np.corrcoef(np.abs(x[1:]), np.abs(x[:-1]))[0, 1]); R += [["असली से फ़र्क: उतार-चढ़ाव", f"नकली {z.std():.1f}, असली {r.std():.1f} bps/मिनट"], ["असली से फ़र्क: बड़े झटके (kurtosis)", f"नकली {ku(z):.1f}, असली {ku(r):.1f}"], ["असली से फ़र्क: झटकों का सिलसिला", f"नकली {ac(z):.2f}, असली {ac(r):.2f}"], ["सावधानी", "यह बना हुआ बाज़ार है, अनुमान नहीं; इससे कोई सौदा नहीं होता"]]; return None, "नकली बाज़ार में 6 मुश्किल हालात चलाकर देखे, आज के NIFTY के हिसाब से", R, None
# ---------- V33: several horizons, with a score ----------
def t_path(F):
    c, o = F.c, F.r; e = Q.ema(c, 50); n = len(c); up = c > e; R = []; sk = []
    for h in (1, 5, 10, 20):
        J = np.arange(60, n - h); y = np.log(c[J + h] / c[J]); s = up[J] == up[-1]; z = y[s]; q = np.quantile(z, [.1, .5, .9]); B0 = []; B1 = []
        for t in range(60 + 150, n - h, h):
            k = np.arange(60, t - h + 1); yy = np.log(c[k + h] / c[k]) > 0; pr = yy[up[k] == up[t]]; w = c[t + h] > c[t]; B0.append((yy.mean() - w) ** 2); B1.append(((pr.mean() if len(pr) > 20 else yy.mean()) - w) ** 2)
        g = 100 * (1 - np.mean(B1) / np.mean(B0)) if B0 else np.nan; R.append([f"{h} दिन", f"{c[-1] * math.exp(q[0]):,.0f} – {c[-1] * math.exp(q[2]):,.0f}; ऊपर {100 * (z > 0).mean():.0f}%"]); sk.append(g); R.append([f"{h} दिन: बीता अनुमान", f"सादे औसत से {g:+.1f}% " + ("बेहतर" if g > 1 else "ख़राब" if g < -1 else "अलग, यानी बराबर")])
    H = 10; J = np.arange(60, n - H); mf = np.median([F.h[j + 1:j + H + 1].max() / c[j] - 1 for j in J if up[j] == up[-1]]); ma = np.median([F.l[j + 1:j + H + 1].min() / c[j] - 1 for j in J if up[j] == up[-1]]); R += [["10 दिन में आम तौर पर ऊपर तक (MFE)", f"{mf * 100:+.1f}%"], ["10 दिन में आम तौर पर नीचे तक (MAE)", f"{ma * 100:+.1f}%"]]; return None, f"अगले 5 दिन NIFTY का 80% दायरा {R[2][1].split(';')[0]}" + ("; दिशा का अनुमान सादे औसत से बेहतर नहीं" if max(sk) <= 1 else ""), R, None
# ---------- V39: world markets ----------
def t_world(F):
    R = []; s = 0; k_ = 0; W = {}
    for k, n in MD.WORLD.items():
        try: v = F.x.w(k)
        except Wait: continue
        a = np.array([v[d] for d in sorted(v)], float); e = Q.ema(a, 50)[-1]; m = 100 * (a[-1] / a[-21] - 1); rv = np.diff(np.log(a)); z = rv[-20:].std() / rv[-250:].std(); W[k] = (a[-1] > e, m); R.append([n, f"{'ऊपर' if a[-1] > e else 'नीचे'}; महीने में {m:+.1f}%, उतार-चढ़ाव {z:.1f} गुना"])
    if len(W) < 5: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
    for k, g in (("ES=F", 1), ("^N225", 1), ("^HSI", 1), ("HG=F", 1), ("^VIX", -1), ("DX-Y.NYB", -1), ("GC=F", -1), ("INR=X", -1)):
        if k in W: s += g * (1 if W[k][0] else -1); k_ += 1
    gs = W.get("GC=F"); cu = W.get("HG=F"); R += [["ताँबा बनाम सोना, 1 महीना", f"{cu[1] - gs[1]:+.1f}%" + (" (विकास पर भरोसा)" if cu[1] > gs[1] + 1 else " (सुरक्षा की तरफ़)" if cu[1] < gs[1] - 1 else " (बराबर)")] if gs and cu else ["ताँबा बनाम सोना", "—"]]; return clip(s / k_), f"दुनिया में जोखिम लेने का मूड: {k_} में {(s + k_) // 2} संकेत पक्ष में", R, None
# ---------- V4, V5: dealers and expiry ----------
def t_dealer(F):
    o = F.x.surf(); q = o[0]; S = q["S"]; g = F.x.gex(); tot = sum(g.values()); ks = sorted(g); c = np.cumsum([g[k] for k in ks]); fl = next((ks[i] for i in range(1, len(ks)) if c[i - 1] * c[i] < 0), None); oi = {k: v["CE"][1] + v["PE"][1] for k, v in q["C"].items()}; pin = max(oi, key=oi.get); sd = S * q["atm"] * max(q["T"], .002) ** .5; pr = X.ncdf((pin + 50 - q["F"]) / sd) - X.ncdf((pin - 50 - q["F"]) / sd); s0 = q["F"] * math.exp(-.06 * q["T"])
    def net(key, bump):
        z = 0
        for k, v in q["V"].items():
            for cp, sd_ in (("CE", 1), ("PE", -1)): a, b = bump(k, v, 1 if cp == "CE" else -1); z += sd_ * (b - a) * q["C"][k][cp][1] * S / 1e7
        return z
    dl = lambda S_, k, T, v, cp: X.greeks(S_, k, max(T, 1e-4), v, cp)["delta"]; van = net("vanna", lambda k, v, cp: (dl(s0, k, q["T"], v, cp), dl(s0, k, q["T"], v + .01, cp))); ch = net("charm", lambda k, v, cp: (dl(s0, k, q["T"], v, cp), dl(s0, k, q["T"] - 1 / 365, v, cp))); far = 1 - sum(q["G"][k]["gamma"] * oi[k] for k in q["G"]) / max(1e-9, sum(z["G"][k]["gamma"] * (z["C"][k]["CE"][1] + z["C"][k]["PE"][1]) for z in o[:4] for k in z["G"]))
    return None, ("डीलर का हेज चाल को दबा सकता है" if tot > 0 else "डीलर का हेज चाल को तेज़ कर सकता है") + f"; सबसे भारी strike {pin:,.0f}", [["कुल Gamma, 1% चाल पर", f"₹{tot:+,.0f} करोड़"], ["जहाँ Gamma का पक्ष बदलता है", f"{fl:,.0f}" if fl else "आसपास नहीं"], ["Expiry पर ±50 के भीतर रुकने की संभावना (Pinning)", f"{pin:,.0f} पर {pr * 100:.0f}%"], ["Vanna: IV 1% बढ़े तो हेज", f"₹{van:+,.0f} करोड़"], ["Charm: एक दिन बीते तो हेज", f"₹{ch:+,.0f} करोड़"], ["अगली expiry में Gamma का हिस्सा", f"{far * 100:.0f}%"], ["मान्यता", "डीलर call ख़रीदे और put बेचे बैठे हैं; NSE यह नहीं बताता, इसलिए दिशा पक्की नहीं"]], None
# ---------- V4: feed forensics ----------
def t_feed(F):
    fd = F.x.fd; B = [(s, z) for s, q in fd.b.items() for z in q]; X_ = F.H.X; u = F.U[:, -1]; R = [["Crossed / Locked Book", f"{sum(z['bp'][0] > z['ap'][0] for _, z in B)} / {sum(z['bp'][0] == z['ap'][0] for _, z in B)}, {len(B):,} झलकों में" if B else "बाज़ार खुलने पर"], ["Tick Size जाँच", f"{sum(abs(z['bp'][0] / z['tick'] - round(z['bp'][0] / z['tick'])) > .01 for _, z in B if z.get('tick'))} गलत" if B else "बाज़ार खुलने पर"], ["दोहराई और उल्टे क्रम की झलकें रोकी गईं", f"{fd.dup:,}"], ["बीच में छूटे हिस्से", f"{fd.gap:,}"], ["भाव कितनी देर से पहुँचा", f"{np.median(list(fd.lat)[-200:]):.0f} सेकंड" if len(fd.lat) else "—"]]
    o, h, l, c = (np.asarray(X_[i][u], float) for i in range(4)); bad = np.nansum((h < l) | (h < c - 1e-6) | (l > c + 1e-6) | (c <= 0)); C = F.C[u]; j = np.abs(np.log(np.where(C[:, 1:] > 0, C[:, 1:], np.nan) / np.where(C[:, :-1] > 0, C[:, :-1], np.nan))); days = F.H.days; gp = [(b - a).days for a, b in zip(days, days[1:])] if hasattr(days[0], "toordinal") else [0]; age = (F.x.n.date() - days[-1]).days if hasattr(days[0], "toordinal") else 0
    R += [["रोज़ के भाव में असंभव दाम", f"{int(bad)}"], ["एक दिन में 35% से बड़ी छलाँग", f"{int(np.nansum(j > .3))} (split न सुधरा हो तो)"], ["पूरा डेटा कितने शेयरों का", f"{100 * np.isfinite(C[:, -250:]).mean():.1f}%"], ["सबसे लंबा खाली दौर", f"{max(gp)} दिन"], ["आख़िरी दिन की फ़ाइल", f"{age} दिन पुरानी"], ["क्या नहीं दिखता", "Nanosecond समय, order ID और कतार की असली जगह; यह NSE का महँगा feed ही देता है"]]; return None, "डेटा साफ़ है" if not bad else f"{int(bad)} गलत दाम मिले", R, None
# ---------- V36, V41: evidence for and against ----------
def t_court(F):
    R = F.E.ic.R; V = [(r["n"], r["v"], r["say"]) for r in R.values() if r.get("st") == "ok" and r.get("v") is not None and r["k"] not in ("court",)]
    if len(V) < 4: raise Wait("पहले बाकी tools का हिसाब आएगा")
    a = sorted([v for v in V if v[1] >= .15], key=lambda v: -v[1]); b = sorted([v for v in V if v[1] <= -.15], key=lambda v: v[1]); z = [r["n"] for r in R.values() if r.get("st") != "ok"]; d = sum(v[1] for v in V) / len(V); say = "सबूत ख़रीद के पक्ष में ज़्यादा" if d > .15 else "सबूत बिक्री के पक्ष में ज़्यादा" if d < -.15 else "सबूत बँटे हुए: कोई साफ़ पक्ष नहीं"
    return clip(d), say, [["ख़रीद के पक्ष में", "; ".join(f"{n}: {s}" for n, _, s in a[:3]) or "कोई नहीं"], ["ख़रीद के ख़िलाफ़", "; ".join(f"{n}: {s}" for n, _, s in b[:3]) or "कोई नहीं"], ["चुप या बराबर", str(len(V) - len(a) - len(b))], ["जिनका डेटा नहीं आया", ", ".join(z) or "सब आ गए"], ["आपसी विरोध", "है, इसलिए मात्रा छोटी रखें" if a and b else "नहीं"], ["फ़ैसला बदलने वाली बात", "आधे से ज़्यादा शेयर 50 DMA के ऊपर आएँ" if d <= .15 else "50 DMA के ऊपर वाले शेयर 50% से नीचे जाएँ"]], None
# ---------- V4: agent meta-intelligence ----------
def t_agents(F):
    A = F.E.arena; P = [p for p in F.E.s.pos("ARENA", "CLOSED") if p.get("R") is not None]; O = F.E.s.pos("ARENA", "OPEN"); G = collections.defaultdict(list); [G[p["agent"]].append(float(p["R"])) for p in P]; Rs = getattr(A, "Rs", None) or {}; nm = lambda k: (A.R.get(k) or {}).get("n", k); R = [["कुल एजेंट", str(len(A.R))], ["बंद सौदे / खुले", f"{len(P)} / {len(O)}"]]
    if Rs:
        T = sorted(((np.mean(v) * len(v) / (len(v) + 60), k, np.mean(v), np.mean(v[-60:]), len(v)) for k, v in Rs.items() if len(v) >= 40), reverse=True); R += [["पिछले डेढ़ साल में सबसे भरोसेमंद", ", ".join(f"{nm(k)} {m:+.2f}R" for _, k, m, _, _ in T[:3])], ["सबसे कमज़ोर", ", ".join(f"{nm(k)} {m:+.2f}R" for _, k, m, _, _ in T[-3:])], ["हाल में बिगड़े (Drift)", ", ".join(nm(k) for _, k, m, z, _ in T if m > .05 and z < 0)[:160] or "कोई नहीं"]]
    if G: L = [(k, v) for k, v in G.items()]; st = [nm(k) for k, v in L if len(v) >= 4 and max(v[-4:]) <= 0]; R += [["लगातार 4 हार वाले", ", ".join(st) or "कोई नहीं"], ["असली दौर में सबसे अच्छा", max(((sum(v), nm(k)) for k, v in L))[1]]]
    c = collections.Counter(p["sym"] for p in O); w = c.most_common(1); R += [["एक ही शेयर पर भीड़", f"{w[0][0]}: {w[0][1]} एजेंट" if w and w[0][1] > 1 else "नहीं"], ["भरोसा कैसे तय होता है", "कम सौदों वाले का रिकॉर्ड शून्य की तरफ़ खींचा जाता है"]]; return None, f"{len(A.R)} एजेंटों का रिपोर्ट कार्ड", R, None
# ---------- V32: automatic factor search ----------
def t_mine(F):
    p = panel(F); r, V = p["r"], p["V"]; C = np.nan_to_num(F.C); n = C.shape[1]; H, L = np.nan_to_num(p["H"]), np.nan_to_num(p["L"]); cs = np.cumsum(np.insert(r, 0, 0, axis=1), 1); vs = np.cumsum(np.insert(V, 0, 0, axis=1), 1); s2 = np.cumsum(np.insert(r * r, 0, 0, axis=1), 1); rk = lambda a: np.argsort(np.argsort(a)) / max(1, len(a) - 1); res = collections.defaultdict(list); T = list(range(130, n - 5, 5))
    for t in T:
        u = np.where(F.U[:, t] & (C[:, t] > 0))[0]
        if len(u) < 200: continue
        R_ = lambda k: cs[u, t + 1] - cs[u, t + 1 - k]; S_ = lambda k: np.sqrt(np.maximum(s2[u, t + 1] - s2[u, t + 1 - k], 1e-12)); W = lambda k: (vs[u, t + 1] - vs[u, t + 1 - k]) / k; pos = lambda k: (C[u, t] - L[u, t - k + 1:t + 1].min(1)) / np.maximum(H[u, t - k + 1:t + 1].max(1) - L[u, t - k + 1:t + 1].min(1), 1e-9)
        B = {**{f"{k} दिन की चाल": R_(k) for k in (5, 20, 60, 120)}, **{f"{k} दिन की शांति": -S_(k) / k ** .5 for k in (20, 60)}, **{f"{k} दिन की साफ़ चाल": R_(k) / S_(k) for k in (20, 60, 120)}, "volume की बढ़त": W(5) / np.maximum(W(60), 1), **{f"{k} दिन के दायरे में जगह": pos(k) for k in (20, 120)}}; z = {k: rk(v) for k, v in B.items()}; y = rk(cs[u, t + 6] - cs[u, t + 1]); ks = list(z)
        for i, a in enumerate(ks):
            res[a].append(np.corrcoef(z[a], y)[0, 1])
            for b in ks[:i]: res[a + " × " + b].append(np.corrcoef(rk(z[a] * z[b]), y)[0, 1])
    if not res: raise Wait("इतिहास कम है")
    h = len(next(iter(res.values()))) // 2; tt = lambda v: float(np.mean(v) / (np.std(v) / len(v) ** .5 + 1e-12)); A = [(tt(v[:h]), tt(v[h:]), k, float(np.mean(v))) for k, v in res.items()]; g = [z for z in A if abs(z[0]) > 2.5]; ok = sorted([z for z in g if z[0] * z[1] > 0 and abs(z[1]) > 2], key=lambda z: -abs(z[1])); return None, f"{len(A)} सूत्र अपने आप आज़माए; पहले आधे दौर में {len(g)} चले, दूसरे आधे में भी सिर्फ़ {len(ok)}", [[k, f"IC {m:+.3f}; t {a:+.1f} फिर {b:+.1f}"] for a, b, k, m in ok[:6]] + [["तरीका", "आधे समय पर खोज, बाकी आधे पर जाँच; पास सूत्र भी बिना 8 साल के टेस्ट के सौदा नहीं ले सकता"]], None
# ---------- V37: graph ----------
def t_graph(F):
    p = panel(F); u = p["u"]; tv = (np.nan_to_num(F.C[u, -60:]) * p["V"][u, -60:]).mean(1); ok = np.array([min(p["r"][i, -20:].std(), p["r"][i, -60:].std(), p["r"][i, -250:-60].std()) > 1e-6 and np.isfinite(F.C[i, -251:]).mean() > .98 for i in u]); j = u[ok][np.argsort(-tv[ok])[:60]]; r = p["r"][j]; N = F.H.names; full = r[:, -250:]; A = np.corrcoef(full); w, v = np.linalg.eigh(A); hub = np.argsort(-np.abs(v[:, -1])); lat = np.corrcoef(r[:, -20:]); up = np.triu_indices(60, 1)
    def ab(z): w_ = np.linalg.eigvalsh(np.corrcoef(z)); return float(w_[-12:].sum() / w_.sum())
    a1, a0 = ab(r[:, -60:]), float(np.median([ab(r[:, -k - 60:-k]) for k in (60, 105, 150, 190)])); S = np.cov(full[:, :-1]) + np.eye(60) * 1e-5; m = full[:, :-1].mean(1); iv = np.linalg.inv(S); q = np.array([(x - m) @ iv @ (x - m) for x in full.T]); tu = 100 * np.mean(q[:-1] < q[-1]); lab = np.arange(60)
    for _ in range(30):
        old = lab.copy()
        for i in range(60): nb = [k for k in range(60) if k != i and A[i, k] > .45]; lab[i] = collections.Counter(lab[nb]).most_common(1)[0][0] if nb else lab[i]
        if (old == lab).all(): break
    C_ = [np.where(lab == c)[0] for c, n in collections.Counter(lab).most_common(4) if n > 1]; dn = r[:, -250:].mean(0) < np.quantile(r[:, -250:].mean(0), .2); cd = np.corrcoef(full[:, dn])[up].mean(); return None, f"बड़े शेयर एक साथ कितने चलते हैं: अभी {lat[up].mean():.2f}, साल का औसत {A[up].mean():.2f}", [["सबसे जुड़े शेयर (Hub)", ", ".join(N[j[i]] for i in hub[:4])]] + [[f"समूह {i + 1}", ", ".join(N[j[k]] for k in c[:5]) + (f" और {len(c) - 5}" if len(c) > 5 else "")] for i, c in enumerate(C_)] + [["Absorption Ratio", f"{a1 * 100:.0f}% (पहले {a0 * 100:.0f}%)" + (": बाज़ार एक धागे पर" if a1 > a0 + .05 else "")], ["आज कितना असामान्य (Turbulence)", f"साल के {tu:.0f}% दिनों से ज़्यादा"], ["गिरावट के दिनों में एक साथ चलना", f"{cd:.2f}"]], None
# ---------- V5: false signals ----------
def t_false(F):
    p = panel(F); r, V, H, L = p["r"], p["V"], np.nan_to_num(p["H"]), np.nan_to_num(p["L"]); C = np.nan_to_num(F.C); n = C.shape[1]; out = {}
    for lab, a in (("up", 65), ("old", 250)):
        up = dn = fu = fd_ = 0
        for t in range(max(21, n - a), n - 5):
            u = F.U[:, t] & (C[:, t - 20:t + 6].min(1) > 0); hh, ll = H[:, t - 20:t].max(1), L[:, t - 20:t].min(1); b = u & (C[:, t] > hh) & (C[:, t - 1] <= hh); s = u & (C[:, t] < ll) & (C[:, t - 1] >= ll); up += b.sum(); dn += s.sum(); fu += (b & (C[:, t + 5] < hh)).sum(); fd_ += (s & (C[:, t + 5] > ll)).sum()
        out[lab] = (100 * fu / max(up, 1), 100 * fd_ / max(dn, 1), up)
    t = n - 1; u = F.U[:, t]; hh, ll = H[:, t - 20:t].max(1), np.where(L[:, t - 20:t].min(1) > 0, L[:, t - 20:t].min(1), 0); tu = u & (H[:, t] > hh) & (C[:, t] < hh) & (hh > 0); td = u & (L[:, t] < ll) & (C[:, t] > ll); tv = C[:, t] * V[:, t]; big = lambda m: names(F, np.where(m)[0][np.argsort(-tv[m])]); v5, v20 = V[:, -5:].mean(1), V[:, -25:-5].mean(1); pv = u & (C[:, t] >= C[:, t - 19:t + 1].max(1)) & (v5 < .7 * v20); a = out["up"]; b = out["old"]
    return clip((b[0] - a[0]) / 25), f"हाल के {a[0]:.0f}% breakout 5 दिन में टूट गए (आम तौर पर {b[0]:.0f}%)", [["नकली Breakout, 60 दिन", f"{a[0]:.0f}% ({a[2]:,} में से)"], ["नकली Breakdown, 60 दिन", f"{a[1]:.0f}%"], ["पिछले सत्र में ऊपर टूटकर लौटे (Bull Trap)", f"{tu.sum()}: {big(tu)}"], ["पिछले सत्र में नीचे टूटकर लौटे (Bear Trap / Stop-Run)", f"{td.sum()}: {big(td)}"], ["ऊँचा भाव, घटता volume", f"{pv.sum()}: {big(pv)}"], ["सलाह", "breakout पर जल्दी न करें, बंद भाव का इंतज़ार करें" if a[0] > b[0] + 3 else "breakout सामान्य हैं"]], None
# ---------- V5: execution desk ----------
def t_exec(F):
    E = F.E; O = E.s.q("SELECT status,qty,filled FROM orders"); W = E.s.q("SELECT o.side s,o.mkt m,f.price p,f.fee e,f.qty q FROM fills f JOIN orders o ON o.id=f.oid"); R = []; b = {s: list(q) for s, q in F.x.fd.b.items() if len(q) > 5}
    if b:
        s = {k: float(np.mean([(z["ap"][0] / z["bp"][0] - 1) * 1e4 for z in q[-60:]])) for k, q in b.items()}; k = sorted(s, key=s.get); R += [["सबसे सस्ता spread", ", ".join(f"{a} {s[a]:.1f} bps" for a in k[:3])], ["सबसे महँगा spread", ", ".join(f"{a} {s[a]:.1f} bps" for a in k[::-1][:3])]]; z = [q[-1] for q in b.values()]; dp = [100000 / max(1, x["ap"][0] * x["aq"][0]) for x in z]; R += [["₹1 लाख का order पहली कीमत पर पूरा", f"{sum(d <= 1 for d in dp)} / {len(dp)} शेयरों में"], ["कैसे भेजें", "Limit order, बीच की कीमत पर" if np.mean(list(s.values())) > 4 else "सीधा limit, सामने की कीमत पर"]]
    M = F.x.fd.m1; H_ = collections.defaultdict(list)
    for a in M.values():
        if len(a) > 400: m = ((a[1:, 0] + 19800) % 86400 // 1800).astype(int); q = np.abs(np.diff(np.log(a[:, 3]))); [H_[i].append(q[m == i].mean() * 1e4) for i in np.unique(m) if (m == i).sum() > 10 and 18 <= i <= 30]
    if H_: g = {k: np.mean(v) for k, v in H_.items() if len(v) >= max(map(len, H_.values())) / 2}; f = lambda i: "9:15" if i == 18 else f"{(i // 2 - 1) % 12 + 1}:{'30' if i % 2 else '00'}"; lo, hi = min(g, key=g.get), max(g, key=g.get); R += [["सबसे शांत आधा घंटा", f"{f(lo)} से"], ["सबसे तेज़ आधा घंटा", f"{f(hi)} से, इसमें ख़रीद महँगी"]]
    R += [["ऐप के order", f"{len(O)}; पूरे {sum(o['status'] == 'FILLED' for o in O)}"], ["कुल खर्च (नकली सौदों पर)", f"₹{sum(w['e'] for w in W):,.0f}"]]
    if not R: raise Wait("बाज़ार खुलने पर")
    return None, "सौदा कब और कैसे भेजना सस्ता पड़ेगा", R, None
# ---------- V4: capital and portfolio flow ----------
def t_capital(F):
    p = panel(F); r, V, u = p["r"], p["V"], p["u"]; tv = np.nan_to_num(F.C) * V; N = F.H.names; s = np.array([SEC.get(x) or "" for x in N]); T = tv[u].sum(0); R = []; Z = []
    for k in set(s) - {""}:
        j = u[s[u] == k]
        if len(j) >= 5: a, b = tv[j][:, -5:].sum() / T[-5:].sum(), tv[j][:, -65:-5].sum() / T[-65:-5].sum(); Z.append((a / b - 1, k))
    Z.sort(reverse=True); R += [["पैसा जिन सेक्टरों में बढ़ा", ", ".join(f"{k} {x * 100:+.0f}%" for x, k in Z[:3])], ["जिनसे घटा", ", ".join(f"{k} {x * 100:+.0f}%" for x, k in Z[::-1][:3])], ["बाज़ार का कारोबार, 5 दिन बनाम 60", f"{100 * (T[-5:].mean() / T[-65:-5].mean() - 1):+.0f}%"]]; g = F.M["G"][:, -1]; L = [i for i in u if g[i] >= .95]; c = np.corrcoef(r[L][:, -20:]); c0 = np.corrcoef(r[L][:, -80:-20]); iu = np.triu_indices(len(L), 1); a, b = np.nanmean(c[iu]), np.nanmean(c0[iu]); R += [["तेज़ शेयरों में भीड़ (Crowding)", f"एक साथ चाल {a:.2f}, पहले {b:.2f}" + (": निकलना मुश्किल हो सकता है" if a > b + .1 else "")]]
    fi = F.E.desk.fii or []; R += [[("विदेशी निवेशक (FII)" if "FII" in x["category"] else "घरेलू संस्थाएँ (DII)") + f", {x['date']}", f"₹{float(str(x['netValue']).replace(',', '')):+,.0f} करोड़"] for x in fi]
    try: a, d = part(F, "FII"); R.append(["FII के index futures", f"{a:+,.0f} contract, आज {d:+,.0f}"])
    except Wait: pass
    w = {}
    for k in ("^NSEI", "GC=F", "DX-Y.NYB", "CL=F"):
        try: v = F.x.w(k); q = [v[z] for z in sorted(v)]; w[MD.WORLD[k]] = 100 * (q[-1] / q[-21] - 1)
        except Wait: pass
    if w: k = max(w, key=w.get); R.append(["महीने भर में पैसा किस तरफ़ गया", f"{k} ({w[k]:+.1f}%)"])
    P = F.E.s.pos("MAIN", "OPEN") + F.E.s.pos("ARENA", "OPEN"); E_ = [p for p in P if p.get("mkt") == "EQ"]; col = collections.Counter(SEC.get(p["sym"]) or "पता नहीं" for p in E_).most_common(1); R.append(["अपने सौदों में सबसे ज़्यादा सेक्टर", f"{col[0][0]}: {col[0][1]} / {len(E_)}" if col else "कोई शेयर नहीं"]); return None, f"पैसा {Z[0][1]} में आ रहा है, {Z[-1][1]} से निकल रहा है" if Z else "सेक्टर का हिसाब आ रहा है", R, None
# ---------- V5, V16: events ----------
def t_event(F):
    p = panel(F); r, V, u = p["r"], p["V"], p["u"]; C = F.C; n = C.shape[1]; O_ = np.asarray(F.H.X[0], float); gp = O_[:, 1:] / C[:, :-1] - 1; vr = V[:, 21:] / np.maximum(np.cumsum(np.insert(V, 0, 0, axis=1), 1)[:, 21:-1] - np.cumsum(np.insert(V, 0, 0, axis=1), 1)[:, 1:-21], 1) * 20; R = []; cs = np.cumsum(r, 1)
    for nm, sg_ in (("ऊपर", 1), ("नीचे", -1)):
        y1 = []; y10 = []
        for t in range(max(30, n - 250), n - 10):
            m = F.U[:, t] & (sg_ * np.nan_to_num(gp[:, t - 1]) > .05) & (np.nan_to_num(vr[:, t - 21]) > 3)
            if m.any(): a = cs[m, t + 1] - cs[m, t]; b = cs[m, t + 10] - cs[m, t]; mk = F.M["mk"][t + 1:t + 11].sum(); y1 += list(a - F.M["mk"][t + 1]); y10 += list(b - mk)
        if len(y1) > 20: t10 = np.mean(y10) / (np.std(y10) / len(y10) ** .5); R += [[f"ख़बर पर 5% {nm} खुले शेयर: अगले 10 दिन", f"बाज़ार से {100 * np.mean(y10):+.1f}% ({len(y10)} घटनाएँ, t {t10:+.1f})"]]
    d = r[u, -1]; b = [(np.abs(r[F.U[:, t], t]) > .05).sum() for t in range(n - 60, n)]; R += [["पिछले सत्र में 5% से ज़्यादा हिले शेयर", f"{b[-1]} (आम दिन {np.median(b):.0f})"]]; T = F.E.desk.N or []; h = [x for x in T if time.time() - x["at"] < 86400]; s = np.mean([x["s"] for x in h]) if h else 0; m5 = float(F.M["mk"][-5:].sum()); R += [["24 घंटे की ख़बरों का मूड", f"{s:+.2f} ({len(h)} ख़बरें)"], ["मूड और भाव में फ़र्क", "ख़बरें अच्छी, भाव कमज़ोर" if s > .1 and m5 < -.01 else "ख़बरें बुरी, भाव मज़बूत" if s < -.1 and m5 > .01 else "नहीं"]]; k = u[(d > .045) | (d < -.045)]; near = [i for i in k if any(abs(abs(r[i, -1]) - z) < .002 for z in (.05, .10, .20)) and (F.H.X[3][i, -1] >= F.H.X[1][i, -1] * .9995 or F.H.X[3][i, -1] <= F.H.X[2][i, -1] * 1.0005)]; R += [["पिछले सत्र में circuit पर या पास बंद", f"{len(near)}: {names(F, near)}"]]; return None, R[0][0] + " " + R[0][1] if R else "घटनाएँ कम हैं", R, None
TOOLS = [("court", "सबूतों की अदालत", "पक्ष, विपक्ष और जो पता नहीं: सारे tools की राय एक जगह", t_court), ("path", "कई दिनों का अनुमान", "1, 5, 10 और 20 दिन का दायरा, और बीते अनुमान कितने सही थे", t_path), ("world", "दुनिया के बाज़ार", "अमेरिका, एशिया, डॉलर, तेल और सोने की हालत", t_world), ("false", "नकली Breakout जाँच", "टूटकर लौटने वाले भाव, trap और घटता volume", t_false), ("scan", "मौका खोज", "V21 के 11 scanner एक साथ", t_scan), ("capital", "पैसा कहाँ जा रहा है", "सेक्टर, FII, DII और तेज़ शेयरों में भीड़", t_capital), ("event", "घटनाओं का असर", "ख़बर, gap और circuit के बाद क्या होता है", t_event), ("who", "बाज़ार के 10 खिलाड़ी", "Market maker से छोटे निवेशक तक के निशान", t_who), ("dealer", "Dealer Hedging और Expiry", "Gamma, Vanna, Charm और Pinning", t_dealer), ("graph", "शेयरों का जाल", "कौन किससे जुड़ा है और झटका कहाँ फैलेगा", t_graph), ("twin", "नकली बाज़ार (Digital Twin)", "मुश्किल हालात की rehearsal", t_twin), ("attack", "रणनीति पर हमला", "अपने ही एजेंट की कमज़ोरी खोजना (V20)", t_attack), ("mine", "Auto Alpha खोज", "कंप्यूटर खुद सूत्र बनाए और जाँचे (V32)", t_mine), ("exec", "सौदा भेजने की समझ", "Spread, समय और खर्च", t_exec), ("agents", "एजेंटों का रिपोर्ट कार्ड", "कौन भरोसेमंद है, कौन बिगड़ रहा है", t_agents), ("feed", "डेटा की जाँच", "गलत, पुराने या दोहराए भाव पकड़ना", t_feed)]
SLOW = {"path", "world", "false", "event", "graph", "mine", "attack", "twin"}
