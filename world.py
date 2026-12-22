"""World markets, what they say about India's next session, and the news. Read-only information plus a Paper test book."""
import concurrent.futures as cf, datetime as dt, email.utils, html, json, math, os, re, time
import numpy as np, requests
import market as mk, scanner as sc
HERE = os.path.dirname(os.path.abspath(__file__)); WM = json.load(open(os.path.join(HERE, "world_model.json")))
G = dict(ind=("भारत", "^NSEI:NIFTY 50|^BSESN:SENSEX|^NSEBANK:BANK NIFTY|^INDIAVIX:India VIX|^CNXIT:NIFTY IT|^CNXAUTO:NIFTY Auto|^CNXPHARMA:NIFTY Pharma|^CNXMETAL:NIFTY Metal|^CNXFMCG:NIFTY FMCG|^CNXENERGY:NIFTY Energy|^CNXREALTY:NIFTY Realty|^CNXPSUBANK:NIFTY PSU Bank|^CNXINFRA:NIFTY Infra"),
    am=("अमेरिका", "^GSPC:S&P 500|^IXIC:Nasdaq|^DJI:Dow Jones|^RUT:Russell 2000|^VIX:US VIX|^TNX:US 10 साल ब्याज|^BVSP:Brazil|^GSPTSE:Canada"), eu=("यूरोप", "^FTSE:UK FTSE|^GDAXI:Germany DAX|^FCHI:France CAC|^STOXX50E:Euro Stoxx 50"),
    asia=("एशिया", "^N225:Japan Nikkei|^HSI:Hong Kong|000001.SS:China Shanghai|^KS11:Korea KOSPI|^TWII:Taiwan|^AXJO:Australia|^STI:Singapore|^JKSE:Indonesia"), com=("Commodity", "CL=F:Crude Oil|BZ=F:Brent|NG=F:Natural Gas|GC=F:Gold|SI=F:Silver|HG=F:Copper|PL=F:Platinum|ZC=F:Corn|ZW=F:Wheat|ZS=F:Soybean|KC=F:Coffee|CT=F:Cotton|SB=F:Sugar"),
    fx=("Forex", "USDINR=X:डॉलर / ₹|EURINR=X:यूरो / ₹|GBPINR=X:पाउंड / ₹|JPYINR=X:येन / ₹|EURUSD=X:EUR/USD|GBPUSD=X:GBP/USD|JPY=X:USD/JPY|AUDUSD=X:AUD/USD|DX-Y.NYB:Dollar Index"), cry=("Crypto", "BTC-USD:Bitcoin|ETH-USD:Ethereum"),
    us=("अमेरिकी शेयर", "AAPL:Apple|MSFT:Microsoft|NVDA:Nvidia|AMZN:Amazon|GOOGL:Google|META:Meta|TSLA:Tesla|AVGO:Broadcom|JPM:JPMorgan|V:Visa|LLY:Eli Lilly|WMT:Walmart|XOM:Exxon|UNH:UnitedHealth|MA:Mastercard|COST:Costco|NFLX:Netflix|AMD:AMD|ORCL:Oracle|JNJ:Johnson & Johnson"))
W = {}
for g, (_, t) in G.items():
    for x in t.split("|"): s, n = x.split(":", 1); W[s] = (n, g)
BR = {**WM["up"], "am": WM["up"]["idx"], "eu": WM["up"]["idx"], "asia": WM["up"]["idx"]}; TRADE = {"am", "eu", "asia", "com", "cry", "us"}; SKIP = {"^VIX", "^TNX", "^INDIAVIX"}
SECT = {"^NSEI": "NIFTY 50", "^NSEBANK": "BANK NIFTY", "^BSESN": "SENSEX", "^CNXIT": "IT", "^CNXMETAL": "Metal", "^CNXENERGY": "Energy", "^CNXAUTO": "Auto", "^CNXPHARMA": "Pharma", "^CNXPSUBANK": "PSU Bank", "^CNXFMCG": "FMCG", "^CNXREALTY": "Realty"}
def spark(syms, rng="1d", itv="5m"):
    out = {}
    def get(p):
        r = requests.get(mk.YB + "/v8/finance/spark", params=dict(symbols=",".join(p), range=rng, interval=itv), headers=mk.H, timeout=12); r.raise_for_status(); return r.json()
    with cf.ThreadPoolExecutor(4) as ex:
        for f in [ex.submit(get, syms[i:i+20]) for i in range(0, len(syms), 20)]:
            try: j = f.result()
            except Exception: continue
            for s, v in j.items():
                z = [(t, c) for t, c in zip(v.get("timestamp") or [], v.get("close") or []) if c]
                if z: out[s] = dict(px=z[-1][1], at=z[-1][0], prev=v.get("chartPreviousClose") or v.get("previousClose"), hi=max(c for _, c in z), lo=min(c for _, c in z))
    return out

# ---------- news ----------
FEEDS = [("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"), ("ET शेयर", "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146842.cms"), ("ET अर्थव्यवस्था", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms"), ("Mint", "https://www.livemint.com/rss/markets"), ("Mint कंपनी", "https://www.livemint.com/rss/companies"),
    ("BusinessLine", "https://www.thehindubusinessline.com/markets/feeder/default.rss"), ("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"), ("Google भारत", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-IN&gl=IN&ceid=IN:en"), ("Google दुनिया", "https://news.google.com/rss/search?q=%22Wall+Street%22+OR+%22Federal+Reserve%22+OR+%22crude+oil%22+OR+%22Asian+markets%22+OR+%22European+shares%22+when:1d&hl=en-US&gl=US&ceid=US:en"), ("Google Nifty", "https://news.google.com/rss/search?q=Nifty+OR+Sensex+when:1d&hl=en-IN&gl=IN&ceid=IN:en")]
POS = r"surge|soar|jump|rall(?:y|ies)|gain|rise|rises|rose|climb|record high|all-time high|beats?|upgrade|bags?|wins? |order (?:win|worth)|approval|profit (?:up|rises|jumps)|strong|rebound|recover|buyback|bonus|outperform|expands?|rate cut|eases|ceasefire|boost|optimis"
NEG = r"fall|fell|slump|crash|plunge|tumble|drop|declin|sink|slid|loss|downgrade|probe|fraud|raid|penalt|fine[ds]? |default|resign|ban |bans |sell-?off|weak|miss(?:es|ed)|lawsuit|recall|strike|war |attack|tariff|sanction|inflation (?:rises|jumps)|rate hike|bankrupt|layoff|concern|fear|warn|cuts? (?:target|forecast|guidance)|halt|scam|explosion|fire at"
BAD = r"fraud|probe|raid|default|resign|scam|bankrupt|ban |sebi (?:order|bars|action)|penalt|explosion|auditor"
SEC = {"IT": r"\bIT (?:stock|sector|services)|\bNifty IT\b|tech stocks|infosys|tcs|wipro|software", "Bank": r"\bbank|\bRBI\b|lender|nbfc", "Metal": r"metal|steel|copper|alumin|zinc", "Energy": r"crude|\boil\b|\bgas\b|petrol|opec|refin", "Auto": r"\bauto\b|automobile|carmaker|vehicle|\bEV\b", "Pharma": r"pharma|drug|usfda|hospital", "FMCG": r"fmcg|consumer goods", "Realty": r"realty|real estate|housing", "Defence": r"defen[cs]e|missile|warship", "Power": r"\bpower\b|renewable|solar|electricity"}
ALIAS = {"RELIANCE": "reliance", "SBIN": "SBI|state bank", "HDFCBANK": "HDFC bank", "ICICIBANK": "ICICI bank", "LT": "L&T|larsen", "M&M": "M&M|mahindra & mahindra", "TCS": "TCS|tata consultancy", "INFY": "infosys", "BHARTIARTL": "airtel", "MARUTI": "maruti", "TMPV": "tata motors", "HINDUNILVR": "HUL|hindustan unilever", "INDIGO": "indigo|interglobe", "ETERNAL": "eternal|zomato", "PAYTM": "paytm", "NYKAA": "nykaa", "POLICYBZR": "policybazaar", "DMART": "dmart", "ADANIENT": "adani enterprises", "LICI": r"\bLIC\b(?! housing)", "IDEA": "vodafone idea", "OIL": "oil india", "ITC": r"ITC", "HAL": r"HAL\b|hindustan aeronautics", "BEL": r"BEL\b|bharat electronics", "BSE": r"BSE (?:ltd|share|stock)", "MCX": r"MCX (?:ltd|share|stock)", "REC": "REC ltd"}
def _pat(s, u):
    if s in ALIAS: return ALIAS[s]
    a = u["name"]; n = re.sub(r"\s+(?:India|Company|Industries|Limited|Ltd|Corporation|Laboratories)$", "", a); n = n if " " in n or len(n) >= 7 else a; return re.escape(n) if len(n) > 3 else re.escape(u["name"]) + r" (?:ltd|share|stock)"
NAMES = {s: re.compile(r"(?<![A-Za-z])(?:" + _pat(s, u) + r")(?![A-Za-z])", 0 if len(_pat(s, u)) <= 5 else re.I) for s, u in sc.UNI.items()}; RP, RN, RB = (re.compile(r"\b(?:" + x + ")", re.I) for x in (POS, NEG, BAD)); RS = {k: re.compile(v, re.I if k != "IT" else 0) for k, v in SEC.items()}
PHARMA = [s for s in "ALKEM AUROPHARMA BIOCON CIPLA DIVISLAB DRREDDY GLENMARK LAURUSLABS LUPIN MANKIND PPLPHARMA SUNPHARMA SYNGENE TORNTPHARM ZYDUSLIFE".split() if s in sc.UNI]
_F, _N, _C = (re.compile(x, re.I) for x in (r"\bus ?fda|u\.s\. ?fda|food and drug|food & drug", r"form 483|observation|warning letter|import alert|official action indicated|\bOAI\b", r"(?:zero|no|nil|without any)\W+(?:form\W*)?(?:483\W*)?observation|no form 483|establishment inspection report|\bEIR\b|closure|closed|\bVAI\b|\bNAI\b|no action"))
def fda_bad(t): return bool(_F.search(t) and _N.search(t) and not _C.search(t))
def tone(t):
    """Words only: +1 good, -1 bad, 0 plain. A headline that has both is counted by the larger side."""
    p, n = len(RP.findall(t)), len(RN.findall(t)); return 1 if p > n else -1 if n > p else 0
def parse(x, src):
    out = []
    for i in re.findall(r"<item\b.*?</item>", x, re.S)[:80]:
        f = lambda k: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.search(rf"<{k}\b[^>]*>(.*?)</{k}>", i, re.S) or [0, ""])[1])).strip()
        t = re.sub(r"<[^>]+>|\s+", " ", f("title")).strip()[:220]; u = f("link")
        try: at = email.utils.parsedate_to_datetime(f("pubDate")).timestamp()
        except Exception: continue
        if t and u.startswith("https://") and at < time.time() + 900: out.append(dict(t=t, u=u[:600], at=at, src=src))
    return out
def score(I, now=None):
    """Newest first: a headline loses half its weight every six hours."""
    now = now or time.time(); S, C, tot, seen, out = {}, {}, [0., 0.], set(), []
    for x in sorted(I, key=lambda x: -x["at"]):
        k = " ".join(sorted(set(re.findall(r"[a-z]{4,}", x["t"].lower())))[:7])
        if k in seen or now - x["at"] > 172800: continue
        seen.add(k); w = .5 ** (max(0, now - x["at"]) / 21600); s = tone(x["t"]); hit = [n for n, r in NAMES.items() if r.search(x["t"])][:4]; sec = [n for n, r in RS.items() if r.search(x["t"])]; bad = bool(hit and RB.search(x["t"])); out.append(dict(x, s=s, w=round(w, 2), syms=hit, sec=sec, bad=bad)); tot[0] += w * s; tot[1] += w
        for n in hit: z = C.setdefault(n, [0., 0, 0, x["t"], x["u"]]); z[0] += w * s; z[1] += 1; z[2] |= bad and now - x["at"] < 86400
        for n in sec: z = S.setdefault(n, [0., 0]); z[0] += w * s; z[1] += 1
    return dict(items=out[:120], mood=round(100 * tot[0] / tot[1]) if tot[1] else 0, stocks=sorted((dict(s=k, n=sc.UNI[k]["name"], v=round(v[0], 2), c=v[1], bad=bool(v[2]), t=v[3], u=v[4]) for k, v in C.items()), key=lambda x: -abs(x["v"])), sectors=sorted((dict(n=k, v=round(v[0], 2), c=v[1]) for k, v in S.items()), key=lambda x: -x["v"]), at=now)

class World:
    def __init__(self, E): self.E = E; self.q, self.rows, self.D, self.gift, self.flow, self.part, self.news, self.fc, self.events = {}, {}, {}, None, None, None, None, None, None
    def quotes(self):
        q = spark(list(W))
        if len(q) < .5 * len(W): raise RuntimeError(f"दुनिया के {len(q)}/{len(W)} भाव आए")
        self.q.update(q)
    def daily(self):
        """Two years of daily bars for each market: trend, level, stop."""
        def one(s):
            try:
                j = mk._chart(s, "2y", "1d"); q = j["indicators"]["quote"][0]; off = j["meta"]["gmtoffset"]; R = [((t + off) // 86400, *(q[k][i] for k in ("open", "high", "low", "close", "volume"))) for i, t in enumerate(j["timestamp"])]; return s, [r for r in R if None not in r[1:5] and min(r[1:5]) > 0]
            except Exception: return s, None
        with cf.ThreadPoolExecutor(5) as ex: R = {s: x for s, x in ex.map(one, W) if x and len(x) > 60}
        if len(R) < .6 * len(W): raise RuntimeError(f"दुनिया के {len(R)}/{len(W)} chart आए")
        for s, x in R.items():   # Yahoo can leave out the newest Indian bar for some hours
            q, d = self.q.get(s), mk.last_done().toordinal() - 719163
            if W[s][1] == "ind" and x[-1][0] < d and q and dt.datetime.fromtimestamp(q["at"], mk.IST).date().toordinal() - 719163 == d: x.append((d, x[-1][4], max(q["hi"], q["px"]), min(q["lo"], q["px"]), q["px"], 0))
        self.D = R; rows = {}
        for s, x in R.items():
            a = np.array([[r[1], max(r[1:5]), min(r[1:5]), r[4], r[5] or 0] for r in x], float); o, h, l, c, v = a.T; p = np.r_[c[0], c[:-1]]; A = sc.ewm(np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))), 1 / 14)[-1]; e50, e200 = sc.span(c, 50)[-1], sc.span(c, 200)[-1]; n, g = W[s]; q = c[-1]; m = lambda k: round(100 * (q / c[-1-k] - 1), 1) if len(c) > k else None
            up = bool(q > e50 > e200 and len(c) > 253 and q > c[-253]); r = dict(s=s, n=n, g=g, close=q, m1=m(21), m3=m(63), m12=m(252), k=1 if q > e50 > e200 else -1 if q < e50 < e200 else 0, hi=float(h[-250:].max()), lo=float(l[-250:].min())); lv = float(h[-21:].max()); b = dict(o=o, h=h, l=l, c=c, A=A)
            if g in BR and s not in SKIP and lv - q <= 1.5 * A:
                st = sc.zone_stop(b, lv); w = sc.wall(b, lv); R_ = lv * 1.0005 - st
                if R_ > 0: r.update(lv=lv, stop=float(st), t2=lv * 1.0005 + 2 * R_, room=99. if w is None else round((w - lv) / R_, 1), odds=BR[g], take=bool(up and g in TRADE and R_ > 0 and (w is None or (w - lv) / R_ >= 2)))
            rows[s] = r
        self.rows = rows
    # ---------- India's next session ----------
    def forecast(self, n=None):
        """What last night's America and Europe, this morning's Asia, crude, dollar and VIX usually meant for India's open."""
        n = n or mk.now(); D = self.D
        if not all(s in D for s in ("^NSEI", "^GSPC")): return None
        d = n.date() if mk.trading_day(n.date()) and n.time() < dt.time(9, 15) else n.date() + dt.timedelta(days=1)
        while not mk.trading_day(d): d += dt.timedelta(days=1)
        k = d.toordinal() - 719163; x = {}; part = []; last = lambda s: [r for r in D.get(s, []) if r[0] < k]
        for f in WM["night"]:
            z = last("^NSEI" if f == "nif1" else f); q = self.q.get(f)
            if len(z) < 2 or k - z[-1][0] > 5: x[f] = 0.; part.append(f); continue
            a, b = z[-2][4], z[-1][4]
            if q and f != "nif1" and q["at"] // 86400 == z[-1][0]: b = q["px"]   # its session is still running: use the price of this minute
            x[f] = math.log(b / a)
        prev = d - dt.timedelta(days=1)
        while prev.weekday() > 4: prev -= dt.timedelta(days=1)
        ready = last("^GSPC") and last("^GSPC")[-1][0] >= prev.toordinal() - 719163; morn = False
        for f in WM["morn"][len(WM["night"]):]:
            s = f[5:]; z = D.get(s, []); t = [r for r in z if r[0] == k]; b = last(s); x[f] = max(-.08, min(.08, math.log(t[0][1] / b[-1][4]))) if t and b else 0.; morn |= bool(t)
        kind = "morn" if morn else "night"; V = np.array([1.] + [x[f] for f in WM[kind]]); out = []
        for s, nm in SECT.items():
            m = WM["gap"][s][kind]; p = float(V @ np.array(m["w"])); B = next((b for b in m["bins"] if b["lo"] < p <= b["hi"]), m["bins"][-1]); c = D[s][-1][4] if s in D else None
            out.append(dict(s=s, n=nm, p=round(100 * p, 2), up=B["up"], seen=B["n"], strong=abs(p) >= .003, lo=round(c * math.exp(p + m["q10"])) if c else None, hi=round(c * math.exp(p + m["q90"])) if c else None, mid=round(c * math.exp(p)) if c else None, hit=m["hit"], hit24=m["hit24"], n_hit=m["hit_n"]))
        w = WM["gap"]["^NSEI"][kind]["w"][1:]; nm = {"nif1": "NIFTY की पिछली चाल"}; why = sorted(((nm.get(f) or W.get(f.replace("open:", ""), (f,))[0] + (" (सुबह खुला)" if f.startswith("open:") else ""), round(100 * a * x[f], 2), round(100 * x[f], 2)) for f, a in zip(WM[kind], w)), key=lambda z: -abs(z[1]))[:6]; full = "^NSEI" in SECT and WM["gap"]["^NSEI"]["day"]; fp = float(np.array([1.] + [x[f] for f in WM["morn"]]) @ np.array(full["w"])); B = next((b for b in full["bins"] if b["lo"] < fp <= b["hi"]), full["bins"][-1])
        self.fc = dict(day=d.isoformat(), ready=bool(ready), us_open=time.time() - (self.q.get("^GSPC") or {}).get("at", 0) < 1200, morn=morn, rows=out, why=why, at=time.time(), full=dict(up=B["up"], p=round(100 * fp, 2), hit=full["all"])); g = self.gift
        if g and D["^NSEI"]: c = D["^NSEI"][-1][4]; g["gap"] = round(100 * (g["px"] / c - 1), 2)
        t = out[0]; T = self.E.s.get("fc_told")
        if ready and t["strong"] and (n.hour >= 23 or n.hour < 9) and T != [d.isoformat(), kind]:
            self.E.s.set("fc_told", [d.isoformat(), kind]); self.E.alert(f"दुनिया के बाज़ार देखकर: NIFTY {'ऊपर' if t['p'] > 0 else 'नीचे'} खुलने की संभावना {t['up'] if t['p'] > 0 else 100 - t['up']}%, करीब {abs(t['p'])}%। यह सिर्फ़ खुलने का अनुमान है, दिन भर का नहीं।", "scan")
        L = self.E.s.get("fc_log") or []
        if ready and dt.time(8, 45) <= n.time() < dt.time(9, 15) and d == n.date() and not any(z["d"] == d.isoformat() for z in L): L.append(dict(d=d.isoformat(), p=t["p"], up=t["up"], g=(g or {}).get("gap")))
        for z in L:
            if "r" not in z:
                i = next((i for i, r in enumerate(D["^NSEI"]) if r[0] == dt.date.fromisoformat(z["d"]).toordinal() - 719163), None)
                if i and n.date().isoformat() > z["d"]: z["r"] = round(100 * math.log(D["^NSEI"][i][1] / D["^NSEI"][i-1][4]), 2)
        self.E.s.set("fc_log", L[-250:]); return self.fc
    def giftnifty(self):
        q = self.E.feed.quote("IDX_I:5024", 60)
        j = nse("marketStatus"); g = j["giftnifty"]; v = j.get("indicativenifty50") or {}; self.gift = dict(px=float(q["ltp"]) if q else float(g["LASTPRICE"]), chg=float(g["PERCHANGE"]), t=g["TIMESTMP"], exp=g["EXPIRYDATE"], vol=g.get("CONTRACTSTRADED"), src="Dhan live" if q else "NSE")
        z = self.D.get("^NSEI")
        if z: self.gift["gap"] = round(100 * (self.gift["px"] / z[-1][4] - 1), 2)
    def flows(self):
        """Who bought and sold: cash market, and index futures positions by group."""
        try: self.flow = [dict(who=x["category"], buy=float(x["buyValue"]), sell=float(x["sellValue"]), net=float(x["netValue"]), d=x["date"]) for x in nse("fiidiiTradeReact")]
        except Exception: pass
        d = mk.last_done()
        for _ in range(3):
            r = requests.get(f"https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv", headers=mk.H, timeout=15)
            if r.ok and "Client" in r.text:
                P = []
                for l in r.text.splitlines()[2:]:
                    z = l.split(",")
                    if len(z) > 8 and z[0] in ("Client", "DII", "FII", "Pro"): a = [int(q) for q in z[1:9]]; P.append(dict(who={"Client": "आम निवेशक"}.get(z[0], z[0]), long=a[0], short=a[1], pct=round(100 * a[0] / max(a[0] + a[1], 1)), call=a[4] - a[6], put=a[5] - a[7]))
                self.part = dict(d=d.isoformat(), rows=P); return
            d -= dt.timedelta(days=1)
            while not mk.trading_day(d): d -= dt.timedelta(days=1)
        raise RuntimeError("FII/DII की file नहीं मिली")
    def calendar(self):
        out = []
        for x in nse("event-calendar"):
            try: d = dt.datetime.strptime(x["date"], "%d-%b-%Y").date()
            except Exception: continue
            if x["symbol"] in sc.UNI: out.append(dict(d=d.isoformat(), s=x["symbol"], n=sc.UNI[x["symbol"]]["name"], what=str(x["purpose"])[:80]))
        try:
            for x in nse("corporates-corporateActions", index="equities"):
                if x["symbol"] in sc.UNI: out.append(dict(d=dt.datetime.strptime(x["exDate"], "%d-%b-%Y").date().isoformat(), s=x["symbol"], n=sc.UNI[x["symbol"]]["name"], what="Ex-date: " + str(x["subject"])[:80]))
        except Exception: pass
        self.events = sorted(out, key=lambda x: x["d"])
    def read_news(self):
        def one(f):
            try: r = requests.get(f[1], headers={"User-Agent": "Mozilla/5.0"}, timeout=12); r.raise_for_status(); return parse(r.text[:900000], f[0])
            except Exception: return []
        with cf.ThreadPoolExecutor(5) as ex: L = list(ex.map(one, FEEDS))
        I = [x for l in L for x in l]
        if len(I) < 20: raise RuntimeError("ख़बरें नहीं आईं")
        self.news = dict(score(I), feeds=sum(bool(l) for l in L), of=len(FEEDS)); self.judge()
    def judge(self):
        """Was the news tone right? Yesterday's strongest names against the market the day after."""
        L = self.E.s.get("news_fc") or []; day = self.E.sc.day; B = self.E.sc.B
        if not day or "^NSEI" not in B: return
        for z in L:
            if "r" in z or z["s"] not in B: continue
            D = [d.isoformat() for d in B[z["s"]]["ser"].dates]; ND = [d.isoformat() for d in B["^NSEI"]["ser"].dates]; i = next((i for i, d in enumerate(D) if d > z["d"]), None); j = next((i for i, d in enumerate(ND) if d > z["d"]), None)
            if i and j: c, m = B[z["s"]]["ser"].close, B["^NSEI"]["ser"].close; z["r"] = round(100 * (c[i] / c[i-1] - m[j] / m[j-1]), 2)
        d = day.isoformat()
        if mk.now().time() > dt.time(16, 0) and day == mk.now().date() and not any(z["d"] == d for z in L): L += [dict(s=x["s"], d=d, v=x["v"]) for x in self.news["stocks"][:25] if abs(x["v"]) >= .4]
        self.E.s.set("news_fc", L[-3000:])
    def usfda(self):
        """Company filings of the F&O pharma shares: a USFDA observation, warning letter or import alert. Tested on 107 such filings, 2010-2026: 2.6% below NIFTY on the day and 3.7% more over the next 20 sessions."""
        t = mk.now().date(); L = {x["s"] + x["d"]: x for x in self.E.s.get("fda") or [] if x["d"] >= (t - dt.timedelta(days=45)).isoformat()}; ok = 0
        for s in PHARMA:
            try: A = nse("corporate-announcements", index="equities", symbol=s, from_date=f"{t - dt.timedelta(days=30):%d-%m-%Y}", to_date=f"{t:%d-%m-%Y}")
            except Exception: continue
            ok += 1
            for a in A if isinstance(A, list) else []:
                x = f"{a.get('desc') or ''} {a.get('attchmntText') or ''}"
                if not fda_bad(x): continue
                try: d = dt.datetime.strptime(a["an_dt"][:11], "%d-%b-%Y").date().isoformat()
                except Exception: continue
                if s + d not in L: self.E.s.log(f"{sc.UNI[s]['name']}: USFDA की आपत्ति, 20 सत्र नई खरीद बंद", "learn")
                L.setdefault(s + d, dict(s=s, n=sc.UNI[s]["name"], d=d, t=" ".join((a.get("attchmntText") or x).split())[-220:]))
        self.E.s.set("fda", sorted(L.values(), key=lambda x: x["d"], reverse=True))
        if ok < .6 * len(PHARMA): raise RuntimeError(f"USFDA की सूचना {ok}/{len(PHARMA)} कंपनियों की आई")
    def event(self, s, n=None):
        """Two dates that a stop cannot protect against. A result today or next session (gap over 3% after 19% of results, 2% on other days), and a USFDA objection in the last 20 sessions."""
        d = (n or mk.now()).date(); k = mk.next_day(d).isoformat()
        r = next((e for e in self.events or [] if e["s"] == s and d.isoformat() <= e["d"] <= k and "result" in e["what"].lower()), None)
        if r: return f"Result {'आज' if r['d'] == d.isoformat() else 'अगले सत्र में'} है, भाव stop को लाँघकर खुल सकता है"
        for x in self.E.s.get("fda") or []:
            if x["s"] != s: continue
            a, c = dt.date.fromisoformat(x["d"]), 0
            while a < d: a += dt.timedelta(days=1); c += mk.trading_day(a)
            if c <= 20: return f"USFDA की आपत्ति ({x['d'][8:]}-{x['d'][5:7]})"
    def bad(self, s):
        """A result due, a USFDA objection, or a serious negative headline in the last day blocks a new purchase of that share. Good news never buys anything by itself."""
        return self.event(s) or next((x["t"] for x in (self.news or {}).get("stocks", []) if x["s"] == s and x["bad"] and x["v"] < 0), None)
    def view(self):
        q = lambda s: self.q.get(s) or {}; P = lambda s: q(s).get("px") or self.rows[s]["close"]
        def chg(s):
            z = q(s); return round(100 * (z["px"] / z["prev"] - 1), 2) if z.get("prev") else None
        L = [dict(r, px=P(s), chg=chg(s), at=q(s).get("at")) for s, r in self.rows.items()]; F = [z for z in self.E.s.get("fc_log") or [] if "r" in z]; N = [z for z in self.E.s.get("news_fc") or [] if "r" in z]
        return dict(groups=[dict(k=k, n=v[0], rows=[r for r in L if r["g"] == k]) for k, v in G.items()], best=sorted((r for r in L if r.get("take")), key=lambda r: -r["odds"]["avg"]), odds=BR, down=WM["down"], fc=self.fc, gift=self.gift, flow=self.flow, part=self.part, fda=(self.E.s.get("fda") or [])[:12], events=(self.events or [])[:60], fc_n=len(F), fc_ok=sum((z["p"] > 0) == (z["r"] > 0) for z in F), news_n=len(N), news_ok=sum((z["v"] > 0) == (z["r"] > 0) for z in N), news=self.news)

_ns = None
def nse(path, **kw):
    """NSE's own public JSON. One polite session; a refusal is an error the doctor sees."""
    global _ns
    if _ns is None: _ns = requests.Session(); _ns.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36", "Referer": "https://www.nseindia.com/", "Accept": "*/*"})
    r = _ns.get("https://www.nseindia.com/api/" + path, params=kw or None, timeout=15); r.raise_for_status(); return r.json()
