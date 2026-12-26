"""Twenty departments and their specialists. Each one looks at one thing in real data and says what it sees; without data it says so. None of them can place an order."""
import datetime as dt, email.utils, html, math, re, threading, time
import numpy as np, requests
import data as D, risk as RK, quant as Q, library as LB
from cortex import injected
HELD = {}
FEEDS = (("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"), ("Mint", "https://www.livemint.com/rss/markets"), ("BusinessLine", "https://www.thehindubusinessline.com/markets/feeder/default.rss"), ("Google", "https://news.google.com/rss/search?q=Nifty+OR+Sensex+when:1d&hl=en-IN&gl=IN&ceid=IN:en"))
POS = re.compile(r"\b(?:surge|soar|jump|rall|gain|rise|rose|climb|record high|beat|upgrade|strong|rebound|recover|rate cut|eases|boost)", re.I); NEG = re.compile(r"\b(?:fall|fell|slump|crash|plunge|tumble|drop|declin|sink|slid|loss|downgrade|probe|fraud|default|sell-?off|weak|war |attack|tariff|rate hike|fear|warn)", re.I)
BIG = re.compile(r"\b(?:RBI|Fed|SEBI|GDP|inflation|CPI|rate (?:cut|hike)|crude|war|tariff|budget|FII|FPI)", re.I)
def tone(t): return (len(POS.findall(t)) > len(NEG.findall(t))) - (len(NEG.findall(t)) > len(POS.findall(t)))
def news():
    out, seen = [], set()
    for src, u in FEEDS:
        try: x = requests.get(u, headers=D.H, timeout=12).text
        except Exception: continue
        for i in re.findall(r"<item\b.*?</item>", x, re.S)[:50]:
            f = lambda k: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", (re.search(rf"<{k}\b[^>]*>(.*?)</{k}>", i, re.S) or [0, ""])[1])).strip()
            try: at = email.utils.parsedate_to_datetime(f("pubDate")).timestamp()
            except Exception: continue
            t = f("title")[:200]; k = " ".join(sorted(re.findall(r"[a-z]{4,}", t.lower()))[:7])
            if injected(t): HELD[t[:120]] = dict(at=time.time(), src=src, w=injected(t)); continue
            if t and k not in seen and time.time() - at < 129600: seen.add(k); out.append(dict(t=t, at=at, src=src, s=tone(t)))
    return sorted(out, key=lambda x: -x["at"])
def iv(p, S, K, T, cp):
    n = lambda x: .5 * (1 + math.erf(x / 2 ** .5)); a, b = .02, 2.
    def bs(v): d = (math.log(S / K) + (.06 + v * v / 2) * T) / (v * T ** .5); e = d - v * T ** .5; return S * n(d) - K * math.exp(-.06 * T) * n(e) if cp > 0 else K * math.exp(-.06 * T) * n(-e) - S * n(-d)
    if not bs(a) < p < bs(b): return None
    for _ in range(40):
        m = (a + b) / 2
        if bs(m) < p: a = m
        else: b = m
    return a
class Desk:
    def __init__(self, E, folder): self.E = E; self.N = []; self.V = None; self.at = 0; self.fii = None; self.lib = LB.Library(folder, E.s.get, E.s.set, E.s.log); self.err = {}
    def run(self):
        time.sleep(20)
        while True:
            try: self.step()
            except Exception as e: self.err["विभाग"] = f"{type(e).__name__}: {e}"[:120]
            time.sleep(300)
    def step(self):
        self.N = news() or self.N
        cx = getattr(self.E, "cx", None)
        for t in [t for t in HELD if cx]: x = HELD.pop(t); cx.bad.append(dict(t=t, **x)); self.E.s.log("security", f"ख़बर में आदेश जैसा text मिला, अलग रखा: {x['w']}")
        try: self.fii = D.nse("fiidiiTradeReact")
        except Exception: pass
        self.V = self.build(); self.at = time.time()
        if not self.lib.off(): self.lib.refresh()
    def brief(self):
        m = round(100 * np.mean([x["s"] for x in self.N])) if self.N else None; r = self.E.regime if getattr(self.E, "regime", None) else {}; return f"बाज़ार {r.get('name', '—')}, VIX {r.get('vix', '—')}" + (f", ख़बरों का रुख {m:+d}" if m is not None else "") + "।"
    def chainview(self):
        fo = self.E.arena.fo; nf = self.E.nf
        if not fo.get("N") or nf is None: return None
        d = dt.date.fromisoformat(fo["day"]); e = next((x for x in sorted(fo["N"]) if (dt.date.fromisoformat(x) - d).days >= 2), None)
        if not e: return None
        C = fo["N"][e]; S = float(nf["c"][-1]); K = sorted(k for k in C if len(C[k]) == 2 and abs(k / S - 1) < .08)
        if len(K) < 5: return None
        T = max((dt.date.fromisoformat(e) - d).days, 1) / 365; a = min(K, key=lambda k: abs(k - S)); V = [x for x in (iv(C[a]["CE"][0], S, a, T, 1), iv(C[a]["PE"][0], S, a, T, -1)) if x]; v = sum(V) / len(V) if V else None; ce, pe = (sum(C[k][t][1] for k in K) for t in ("CE", "PE")); g = None
        if v: x = (math.log(S / a) + (.06 + v * v / 2) * T) / (v * T ** .5); n = math.exp(-x * x / 2) / 2.5066; g = dict(delta=.5 * (1 + math.erf(x / 2 ** .5)), gamma=n / (S * v * T ** .5), theta=-(S * n * v / (2 * T ** .5)) / 365, vega=S * n * T ** .5 / 100)
        return dict(e=e, a=a, iv=v, g=g, pcr=pe / ce if ce else None, cw=max(K, key=lambda k: C[k]["CE"][1]), pw=max(K, key=lambda k: C[k]["PE"][1]), S=S, days=round(T * 365))
    def build(self):
        E = self.E; s = E.s; nf = E.nf; pl = s.get("plan") or {}; A = E.account(); P = E.open(); M = E.arena.M; ar = E.arena; AL = s.get("arena_all") or {}; r = pl.get("regime") or {}; ch = self.chainview(); no = (None, "डेटा अभी नहीं आया")
        def t(f):
            try: v, w = f(); return dict(ok=v is not None, v=round(float(max(-1, min(1, v or 0))), 2), w=w)
            except Exception: return dict(ok=False, v=0, w=no[1])
        c = nf["c"] if nf is not None else None; x = lambda k: float(nf[k][-1]); ret = np.diff(np.log(c[-251:])) if c is not None else None; N = self.N; mood = np.mean([z["s"] for z in N]) if N else None; F = ar.fo.get("F") or []; bt = M["bt"]; C = s.pos("MAIN", "CLOSED"); B = ar.books(); O = ar.P(); rows = pl.get("rows") or []; L = RK.limits()
        def com(y):
            if y not in E.comf: return no
            f = E.comf[y][1]; return f["st"][-1], f"Supertrend {'ऊपर' if f['st'][-1] > 0 else 'नीचे'}, 50 दिन के औसत से {100 * (f['c'][-1] / f['e50'][-1] - 1):+.1f}%, RSI {f['rsi'][-1]:.0f}"
        def reg():
            y = c[-60:]; k = np.arange(60); a, b = np.polyfit(k, y, 1); e = y - (a * k + b); r2 = 1 - e.var() / y.var(); return np.sign(a) * r2, f"60 दिन की रेखा: रोज़ {a:+.0f} अंक, R² {r2:.2f}, भाव रेखा से {e[-1] / e.std():+.1f}σ"
        def prob(): z = ret[-1]; k = [i for i in range(len(ret) - 1) if abs(ret[i] - z) < .003]; u = np.mean([ret[i + 1] > 0 for i in k]); return (u - .5) * 2, f"ऐसे {len(k)} दिनों के बाद अगला दिन {u * 100:.0f}% बार ऊपर"
        def oi(): lb, sb = sum(z["p"] > 0 and z["oi"] > 0 for z in F), sum(z["p"] < 0 and z["oi"] > 0 for z in F); return ((lb - sb) / max(1, lb + sb), f"Long buildup {lb} शेयर, Short buildup {sb} शेयर") if F else no
        def cor():
            if len(P) < 2: return 0, f"{len(P)} पोज़ीशन: मेल नापने के लिए दो चाहिए"
            m = max(E.corr(a["sym"])(b) for i, a in enumerate(P) for b in P[i + 1:]); return -m, f"खुली पोज़ीशनों में सबसे ज़्यादा मेल {m:.2f}"
        def fii():
            f = next(z for z in self.fii if z["category"].startswith("FII")); d = next(z for z in self.fii if z["category"].startswith("DII")); return float(f["netValue"]) / 3000, f"FII {float(f['netValue']):+,.0f} करोड़, DII {float(d['netValue']):+,.0f} करोड़ ({f['date']})"
        o, h, l = (x(k) for k in "ohl") if nf is not None else (0, 0, 0); an = [z for z in rows if z.get("ag")]
        D_ = [("Market Intelligence", "बाज़ार की समझ", [("Market Research", lambda: ((AL["up"] - AL["dn"]) / AL["all"], f"NSE और BSE के {AL['all']:,} शेयर: {AL['up']:,} चढ़े, {AL['dn']:,} गिरे")), ("News", lambda: (mood, N[0]["t"]) if N else no), ("Sentiment", lambda: (mood * 2, f"{len(N)} ख़बरें: {sum(z['s'] > 0 for z in N)} अच्छी, {sum(z['s'] < 0 for z in N)} बुरी") if N else no)]),
            ("Technical Analysis", "चार्ट", [("Candlestick", lambda: ((c[-1] - o) / max(h - l, 1), f"NIFTY की आख़िरी candle {'हरी' if c[-1] > o else 'लाल'}, बंद भाव रेंज के {100 * (c[-1] - l) / max(h - l, 1):.0f}% पर")), ("Chart", lambda: (1 if c[-1] > x("e20") > x("e50") else -1 if c[-1] < x("e20") < x("e50") else 0, f"20 दिन {x('e20'):,.0f}, 50 दिन {x('e50'):,.0f}, 200 दिन {x('e200'):,.0f}")), ("Price Action", lambda: (1 if c[-1] > x("hh20") else -1 if c[-1] < x("ll20") else 0, f"20 दिन का दायरा {x('ll20'):,.0f} से {x('hh20'):,.0f}, भाव {c[-1]:,.0f}"))]),
            ("Quantitative Research", "गणित", [("Statistics", lambda: (0, f"रोज़ की औसत चाल {ret.std() * 100:.2f}%, सालाना {ret.std() * 1587:.1f}%")), ("Probability", prob), ("Regression", reg)]),
            ("Options Intelligence", "ऑप्शन", [("Greeks", lambda: (0, f"NIFTY {ch['a']:.0f} CE: Delta {ch['g']['delta']:.2f}, Theta {ch['g']['theta']:.1f}, Vega {ch['g']['vega']:.1f}")), ("IV", lambda: (0, f"IV {ch['iv'] * 100:.1f}%, असली चाल {ret[-20:].std() * 1587:.1f}%: ऑप्शन {'महँगे' if ch['iv'] > ret[-20:].std() * 15.87 * 1.1 else 'सस्ते' if ch['iv'] < ret[-20:].std() * 15.87 * .9 else 'सामान्य'}")), ("Gamma", lambda: (0, f"Gamma {ch['g']['gamma']:.5f}, expiry {ch['days']} दिन दूर" + (": तेज़ झटके संभव" if ch["days"] <= 2 else ""))), ("OI", lambda: ((ch["pcr"] - 1), f"PCR {ch['pcr']:.2f}, रुकावट {ch['cw']:.0f}, सहारा {ch['pw']:.0f}"))]),
            ("Futures Intelligence", "फ्यूचर", [("Basis", lambda: (np.mean([z["basis"] for z in F]), f"NIFTY futures {next(z['basis'] for z in F if z['s'] == 'NIFTY'):+.2f}%, औसत {np.mean([z['basis'] for z in F]):+.2f}%")), ("OI Buildup", oi), ("Momentum", lambda: ((c[-1] / c[-21] - 1) * 15, f"NIFTY 20 दिन में {100 * (c[-1] / c[-21] - 1):+.1f}%, 3 महीने में {100 * (c[-1] / c[-64] - 1):+.1f}%"))]),
            ("MCX Intelligence", "कमोडिटी", [("Crude Oil", lambda: com("CL=F")), ("Gold", lambda: com("GC=F")), ("Silver", lambda: com("SI=F"))]),
            ("Equity Research", "शेयर रिसर्च", [("Fundamental", lambda: (0, f"आने वाले नतीजे और बैठकें: {len(E.ev)} कंपनियाँ; नतीजे से पहले नई ख़रीद नहीं") if E.ev else no), ("Valuation", lambda: next(((22 - z["pe"]) / 10, f"NIFTY 50 का P/E {z['pe']:.1f}, साल के ऊँचे से {z['hi']}%") for z in ar.ix["rows"] if z["n"] == "NIFTY 50"))]),
            ("Institutional Analysis", "बड़े ख़रीदार", [("Liquidity", lambda: (0, f"{pl['uni']:,} शेयरों में रोज़ ₹10 करोड़ से ज़्यादा कारोबार")), ("Order Flow", fii)]),
            ("Strategy Generation", "रणनीति", [("Strategy Creator", lambda: (0, f"{len(M['tour']) + len(M['com']) + len(M['opt'])} रणनीतियाँ बनीं और जाँची गईं")), ("Optimizer", lambda: (0, f"{sum(v['status'] in ('approved', 'conditional') for v in M['tour'].values())} शेयर रणनीतियाँ पास, बाकी को मुख्य पूँजी नहीं"))]),
            ("Backtesting", "पुराने डेटा पर जाँच", [("Historical Testing", lambda: (0, f"2013–26: {bt['n']} ट्रेड, जीत {bt['win']}%, Profit Factor {bt['pf']}")), ("Walk Forward", lambda: (0, f"हर साल सिर्फ़ पिछले सालों से सीखा; सालाना {bt['cagr']}%, सबसे बड़ी गिरावट {bt['dd']}%"))]),
            ("Risk Guardian", "जोखिम", [("Exposure", lambda: (0, f"खुला जोखिम ₹{RK.open_risk(P):,.0f} / ₹{L['open']:,.0f}")), ("Drawdown", lambda: (-A["dd"] * 20, f"{A['dd'] * 100:.1f}%, रोक {L['halt'] * 100:.0f}% पर")), ("Risk", lambda: (-1 if RK.halts(A) else 0, "; ".join(RK.halts(A)) or "सब सीमाएँ ठीक"))]),
            ("Capital Allocation", "पूँजी का बँटवारा", [("Position Sizing", lambda: (0, f"मुख्य खाता: हर शेयर में ₹{L['trade']:,.0f} तक जोखिम; एजेंट खाते: 0.5%")), ("Portfolio", lambda: (0, f"{len(P)} पोज़ीशन, नकद ₹{A['cash']:,.0f}"))]),
            ("Execution Intelligence", "ऑर्डर", [("Order Planning", lambda: (0, f"आज तक {s.one('SELECT COUNT(*) n FROM orders')['n']} नकली ऑर्डर; एक ऑर्डर दो बार नहीं लगता")), ("Slippage", lambda: (0, "हर सौदे में 0.1% slippage और पूरा टैक्स काटा जाता है"))]),
            ("Autonomous Exit", "अपने-आप निकास", [("Stop Loss", lambda: (0, f"मुख्य खाते की {len(P)} और एजेंटों की {len(O)} पोज़ीशन पर stop लगा है")), ("Trailing Exit", lambda: (0, f"{sum(p['stop'] > p['e'] for p in O if p['mkt'] != 'OPT')} पोज़ीशन में फ़ायदा सुरक्षित हो चुका"))]),
            ("Fraud Detection", "धोखा पकड़ना", [("Fake Breakout", lambda: (0, f"आज के {len(an)} संकेतों में {sum(any(a['n'] == 'Fake Breakout' and a['v'] < 0 for a in z['ag']) for z in an)} में नकली breakout के लक्षण")), ("Anomaly", lambda: (-1 if abs(ret[-1]) > 3 * ret.std() else 0, f"NIFTY की आख़िरी चाल {ret[-1] / ret.std():+.1f}σ; 5% से ज़्यादा हिले शेयर {AL.get('big', 0) + AL.get('fall', 0)}"))]),
            ("AI Model Research", "AI मॉडल", [("Model Selection", lambda: (0, f"{len(M['feat'])} बातों वाला ML ranker, {M['built']} को बना")), ("Evaluation", lambda: (0, f"सबसे आगे एजेंट: {ar.R[ar.best(B, 1)[0]]['n']}"))]),
            ("Data Intelligence", "डेटा", [("Data Quality", lambda: (0, f"NSE का डेटा {E.H.days[-1]:%d-%m-%Y} तक, {len(E.H.names):,} शेयर, {len(E.H.days)} दिन")), ("Validation", lambda: (-1 if E.err or ar.err else 0, "; ".join(list(E.err) + list(ar.err)) + " में रुकावट" if E.err or ar.err else "सब स्रोत चल रहे हैं"))]),
            ("News Intelligence", "ख़बरें", [("Event Detection", lambda: (0, next((z["t"] for z in N if BIG.search(z["t"])), "कोई बड़ी घटना नहीं")) if N else no), ("Impact", lambda: (np.mean([z["s"] for z in N if BIG.search(z["t"])] or [0]), f"बड़ी घटनाओं की {sum(bool(BIG.search(z['t'])) for z in N)} ख़बरें") if N else no)]),
            ("Portfolio Intelligence", "पोर्टफोलियो", [("Correlation", cor), ("Diversification", lambda: (0, f"{len({p.get('sector') for p in P})} सेक्टर में {len(P)} पोज़ीशन"))]),
            ("Audit & Compliance", "नियम और रिकॉर्ड", [("SEBI Rules", lambda: (0, "Paper ऐप; असली ऑर्डर से पहले broker की Algo-ID और static IP ज़रूरी")), ("Logs", lambda: (0, f"{s.one('SELECT COUNT(*) n FROM audit')['n']:,} घटनाएँ दर्ज")), ("Permissions", lambda: (0, "एजेंटों को सिर्फ़ नकली खाते का अधिकार; असली order भेजने का code इस ऐप में नहीं"))])]
        return [dict(k=k, n=n, a=[dict(n=a, **t(f)) for a, f in S]) for k, n, S in D_]
    def view(self): cx = getattr(self.E, "cx", None); H = {x["n"]: x["rev"] for x in (cx.X.get("dep") or [])} if cx else {}; V = [{**d, "rev": H.get(d["n"])} for d in self.V or []]; return dict(at=self.at, depts=V, total=sum(len(d["a"]) for d in V), live=sum(a["ok"] for d in V for a in d["a"]), err=self.err)
