"""The pre-market department (the owner, 26 Dec 2026): everything that can be known before 9:15 is read, worked out and put on one page: world markets, GIFT Nifty, world and home news by theme, the last Indian sessions, options, futures, shares, commodities, the events of the day and the setups that are ready.
From 7:00 it is renewed every fifteen minutes, after 9:08 with NSE's opening auction, and at 9:14 it is closed for the day. Each morning's opening estimate is later held against the real opening.
It opens no trade and changes no limit. On ten years of data the overnight world tells the opening but not the rest of the day (`model`), and the page says so."""
import datetime as dt, email.utils, html, math, re, threading, time, traceback
import numpy as np, requests
import bsefo as BF, data as D, desk as DK, hmarket as HM
WORLD = [("अमेरिका", "^GSPC", "S&P 500"), ("अमेरिका", "^IXIC", "Nasdaq"), ("अमेरिका", "^DJI", "Dow Jones"), ("अमेरिका", "ES=F", "S&P 500 Future"), ("अमेरिका", "NQ=F", "Nasdaq Future"), ("अमेरिका", "^VIX", "अमेरिकी VIX"), ("एशिया", "^N225", "जापान, Nikkei"), ("एशिया", "^HSI", "हांगकांग, Hang Seng"), ("एशिया", "000001.SS", "चीन, Shanghai"), ("एशिया", "^KS11", "कोरिया, Kospi"), ("यूरोप", "^GDAXI", "जर्मनी, DAX"), ("यूरोप", "^FTSE", "ब्रिटेन, FTSE"), ("मुद्रा और ब्याज", "DX-Y.NYB", "डॉलर index"), ("मुद्रा और ब्याज", "INR=X", "डॉलर-रुपया"), ("मुद्रा और ब्याज", "^TNX", "अमेरिकी 10 साल का ब्याज"), ("कमोडिटी", "BZ=F", "Brent कच्चा तेल"), ("कमोडिटी", "GC=F", "सोना"), ("कमोडिटी", "SI=F", "चाँदी"), ("कमोडिटी", "HG=F", "ताँबा")]
FEEDS = (("BBC World", 1, "https://feeds.bbci.co.uk/news/world/rss.xml"), ("BBC Business", 1, "https://feeds.bbci.co.uk/news/business/rss.xml"), ("Al Jazeera", 1, "https://www.aljazeera.com/xml/rss/all.xml"), ("MarketWatch", 1, "https://feeds.content.dowjones.io/public/rss/mw_topstories"), ("Investing.com", 1, "https://www.investing.com/rss/news_11.rss"), ("OilPrice", 1, "https://oilprice.com/rss/main"), ("US Fed", 1, "https://www.federalreserve.gov/feeds/press_all.xml"), ("ET World", 1, "https://economictimes.indiatimes.com/news/international/rssfeeds/858478126.cms"),
  ("ET Economy", 0, "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms"), ("Mint Economy", 0, "https://www.livemint.com/rss/economy"), ("BusinessLine Economy", 0, "https://www.thehindubusinessline.com/economy/feeder/default.rss"), ("RBI", 0, "https://www.rbi.org.in/pressreleases_rss.xml"), ("SEBI", 0, "https://www.sebi.gov.in/sebirss.xml")) + tuple((n, 0, u) for n, u in DK.FEEDS)
# theme: words, where the market itself shows whether it matters (symbol, +1: a rise is the worry), what it touches in India
THEME = dict(
  war=("युद्ध और तनाव", r"\b(?:war|missile|air ?strikes?|drone (?:attack|strike)s?|ceasefire|invasion|troops|militia|military|nuclear|Israel|Iran|Gaza|Ukraine|Russian?|Houthi|Hormuz|Taiwan)\b", ("BZ=F", 1), "कच्चा तेल और सोना चढ़ सकते हैं; तेल कंपनियों, पेंट और एयरलाइन पर दबाव; रक्षा शेयरों पर नज़र"),
  fed=("अमेरिकी ब्याज दर", r"\b(?:Fed|Federal Reserve|FOMC|Powell|Treasury yields?|US inflation|payrolls?|rate (?:cut|hike)s?)\b", ("^TNX", 1), "ब्याज बढ़े तो विदेशी पैसा निकल सकता है; IT और बैंक पर असर"),
  rbi=("RBI और भारत का ब्याज", r"\b(?:RBI|Reserve Bank of India|repo rate|monetary policy|MPC|liquidity)\b", ("INR=X", 1), "बैंक, NBFC, ऑटो और रियल एस्टेट"),
  oil=("कच्चा तेल", r"\b(?:crude|oil prices?|OPEC\+?|Brent|petrol|diesel|LNG|natural gas)\b", ("BZ=F", 1), "सस्ता तेल भारत के लिए अच्छा; महँगा हो तो रुपया और तेल कंपनियाँ दबाव में"),
  trade=("टैरिफ और व्यापार", r"\b(?:tariffs?|trade (?:deal|war|talks|pact)|FTA|sanctions?|export (?:ban|curb)s?|H-?1B|import dut(?:y|ies))\b", ("^GSPC", -1), "IT, फ़ार्मा, कपड़ा और निर्यात वाले शेयर"),
  china=("चीन", r"\b(?:China|Chinese|Beijing|yuan)\b", ("HG=F", -1), "धातु शेयर और विदेशी पैसे का रुख"),
  gov=("भारत सरकार और नीति", r"\b(?:Budget|GST|Cabinet|fiscal|disinvestment|Parliament|Finance Minister|Sitharaman|PLI)\b", ("^NSEI", -1), "जिस क्षेत्र की नीति हो, उसके शेयर"),
  growth=("महँगाई और विकास", r"\b(?:inflation|CPI|WPI|GDP|IIP|PMI|recession|jobs data|unemployment|slowdown)\b", ("^TNX", 1), "ब्याज दर की उम्मीद और पूरा बाज़ार"),
  flow=("विदेशी और देसी पैसा", r"\b(?:FIIs?|FPIs?|foreign (?:investors?|portfolio)|DIIs?|outflows?|inflows?)\b", ("INR=X", 1), "बड़े बैंक और NIFTY के भारी शेयर"),
  rule=("SEBI और नियम", r"\b(?:SEBI|F&(?:amp;)?O (?:rule|curb|norm)s?|margin rules?|circular)\b", None, "ब्रोकर, एक्सचेंज और F&O"),
  tech=("AI और टेक", r"\b(?:Nvidia|artificial intelligence|\bAI\b|chipmakers?|semiconductors?|Big Tech)\b", ("^IXIC", -1), "IT शेयर"))
RX = {k: re.compile(v[1], re.I if k in ("oil", "trade", "growth", "rbi") else 0) for k, v in THEME.items()}
STALE = 4.5 * 86400
def when(s):
    s = s.strip()
    try: t = email.utils.parsedate_to_datetime(s); return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).timestamp()
    except Exception: pass
    for f, z in (("%Y-%m-%d %H:%M:%S", dt.timezone.utc), ("%d %b %Y %H:%M:%S %z", None)):
        try: t = dt.datetime.strptime(s, f); return (t.replace(tzinfo=z) if z else t).timestamp()
        except ValueError: pass
def read_feed(x, src, world, since, injected=lambda t: None):
    out = []
    for i in re.findall(r"<item\b.*?</item>", x, re.S)[:80]:
        f = lambda k: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", (re.search(rf"<{k}\b[^>]*>(.*?)</{k}>", i, re.S) or [0, ""])[1])).strip()
        at = when(f("pubDate")); t = f("title")[:180]; u = f("link")
        if not t or not at or at < since or at > time.time() + 3600 or injected(t): continue
        th = [k for k, r in RX.items() if r.search(t)]; out.append(dict(t=t, at=at, src=src, w=world, u=u if u.startswith("https://") else None, th=th, s=DK.tone(t)))
    return out
def gather(since):
    """(news, names of the sources that did not answer). Sources are read side by side; each has twelve seconds."""
    import concurrent.futures as cf, cortex
    def one(z):
        try: r = requests.get(z[2], headers=D.H, timeout=12); r.raise_for_status(); r.encoding = "utf-8"; return read_feed(r.text, z[0], z[1], since, cortex.injected)
        except Exception: return None
    with cf.ThreadPoolExecutor(6) as ex: R = list(ex.map(one, FEEDS))
    seen, out = set(), []
    for x in sorted((x for r in R if r for x in r), key=lambda x: -x["at"]):
        k = " ".join(sorted(re.findall(r"[a-z]{4,}", x["t"].lower()))[:6])
        if k not in seen: seen.add(k); out.append(x)
    return out, [z[0] for z, r in zip(FEEDS, R) if r is None]
def themes(N, W):
    """What the world is talking about, and whether the markets themselves react. W: {symbol: change in %}."""
    R = []
    for k, (n, _, g, eff) in THEME.items():
        X = [x for x in N if k in x["th"]]
        if len(X) < 2: continue
        ch = W.get(g[0]) if g else None; hit = None if ch is None else ch * g[1]; lim = dict([("BZ=F", 1.5), ("^TNX", 1.), ("INR=X", .3), ("HG=F", 1.)]).get(g[0], .7) if g else 0
        R.append(dict(k=k, n=n, c=len(X), eff=eff, g=next((z[2] for z in WORLD if g and z[1] == g[0]), "NIFTY" if g else None), ch=ch, st=0 if hit is None or abs(hit) < lim else -1 if hit > 0 else 1, top=[dict(t=x["t"], src=x["src"], u=x["u"], at=x["at"]) for x in X[:3]]))
    return sorted(R, key=lambda r: (-abs(r["st"]), -r["c"]))
def pivots(h, l, c):
    p = (h + l + c) / 3; bc = (h + l) / 2; a, b = sorted((bc, 2 * p - bc)); return dict(p=p, r1=2 * p - l, s1=2 * p - h, r2=p + h - l, s2=p - h + l, tc=b, bc=a, narrow=(b - a) / c < .001)
def book(R, day, need):
    """Options of one name from the closing file. R: {(strike, side): (close, OI, change)}; need: spot, days to expiry."""
    S, T = need[0], max(need[1], 1) / 365; K = sorted({k for k, _ in R if (k, 1) in R and (k, -1) in R and abs(k / S - 1) < .12})
    if len(K) < 5 or not S: return None
    a = min(K, key=lambda k: abs(k - S)); V = [x for x in (DK.iv(R[a, 1][0], S, a, T, 1), DK.iv(R[a, -1][0], S, a, T, -1)) if x]; ce, pe = (sum(R[k, x][1] for k in K) for x in (1, -1)); st = R[a, 1][0] + R[a, -1][0]
    if ce <= 0 or pe <= 0: return None
    cw, pw = (max(K, key=lambda k: R[k, x][1]) for x in (1, -1)); ca, pa = (max(K, key=lambda k: R[k, x][2]) for x in (1, -1))
    return dict(S=S, days=need[1], pcr=round(pe / ce, 2), pain=BF.pain({(k, x): (0, R[k, x][1]) for k in K for x in (1, -1)}), cw=cw, pw=pw, ca=ca if R[ca, 1][2] > 0 else None, pa=pa if R[pa, -1][2] > 0 else None, atm=a, st=round(st, 2), mv=round(100 * st / S, 2), iv=round(100 * sum(V) / len(V), 1) if V else None, oi=ce + pe)
class Gap:
    """NIFTY's opening from what the world did after its last close: five overnight moves, ten years, judged only on days after the ones it learned from."""
    K = ("S&P 500", "कच्चा तेल", "अमेरिकी VIX", "Nikkei का खुलना", "Hang Seng का खुलना"); Y = ("^GSPC", "CL=F", "^VIX", "^N225", "^HSI")
    @staticmethod
    def before(x, k, t): i = int(np.searchsorted(x[0], t)); return x[k][i - 1] if i else np.nan
    @classmethod
    def row(cls, X, t, p):
        """The five moves known at 8:45 of day t, when p was India's last session. A market that has not opened yet counts as unchanged."""
        r = [cls.before(X[y], 4, t) / cls.before(X[y], 4, p) - 1 for y in cls.Y[:3]]
        for y in cls.Y[3:]: i = int(np.searchsorted(X[y][0], t)); r.append(X[y][1][i] / X[y][4][i - 1] - 1 if i < len(X[y][0]) and X[y][0][i] == t and i else 0.)
        return r
    @classmethod
    def pull(cls, rng): return {y: (lambda z: (np.array([d.toordinal() for d in z[0]]), *z[1:5]))(D.daily(y, rng)) for y in (*cls.Y, "^NSEI")}
    @classmethod
    def fit(cls, X):
        N = X["^NSEI"]; R = np.array([[*cls.row(X, N[0][i], N[0][i - 1]), N[1][i] / N[4][i - 1] - 1, N[4][i] / N[1][i] - 1] for i in range(1, len(N[0]))]); R = R[np.isfinite(R).all(1)]; F, y, dc = np.c_[np.ones(len(R)), R[:, :5]], R[:, 5], R[:, 6]; P = np.full(len(R), np.nan); W = lambda a: np.linalg.solve(F[:a].T @ F[:a] + 1e-6 * np.eye(6), F[:a].T @ y[:a])
        if len(R) < 700: raise ValueError("इतिहास कम है")
        for a in range(500, len(R), 21): P[a:a + 21] = F[a:a + 21] @ W(a)
        q = np.isfinite(P); e, g, d = P[q], y[q], dc[q]; m = np.abs(e) > .002; s = np.sign(e[m])
        if m.sum() < 30: raise ValueError("दुनिया के बाज़ारों से कोई रिश्ता नहीं मिला")
        return dict(w=W(len(R)).tolist(), n=int(q.sum()), hit=round(100 * float((s * g[m] > 0).mean())), nh=int(m.sum()), err=round(100 * float(np.abs(e - g).mean()), 2), day=round(100 * float((s * d[m] > 0).mean())), at=time.time())
TIMES = (dt.time(7, 0), dt.time(9, 15))
class Premarket:
    def __init__(self, E): self.E, self.s = E, E.s; self.err = {}; self.fo = None; self.N = []; self.miss = []; self.nat = 0; self.lock = threading.RLock(); self.at = 0; self.busy = False
    def take(self, k, f, old=None):
        try: r = f(); self.err.pop(k, None); return r
        except Exception as e: self.err[k] = f"{type(e).__name__}: {e}"[:90]; return old
    def target(self, n):
        """The session this page is for: today until its close, afterwards the next one."""
        d = n.date(); return d if D.tday(d) and n.time() < dt.time(15, 30) else D.next_day(d)
    # ---------- the parts ----------
    def world(self):
        import concurrent.futures as cf
        def one(z):
            try:
                ds, o, h, l, c, v, m = D.daily(z[1], "1mo"); at = float(m["regularMarketTime"])          # a session that ends after midnight here can stand twice at the end
                return dict(g=z[0], y=z[1], n=z[2], p=round(float(c[-1]), 2), ch=round(100 * (c[-1] / (c[-2] if c[-2] != c[-1] else c[-3]) - 1), 2), at=at, old=time.time() - at > STALE)
            except Exception: return None
        with cf.ThreadPoolExecutor(6) as ex: R = [r for r in ex.map(one, WORLD) if r]
        if len(R) < 6: raise ValueError("दुनिया के भाव नहीं आए")
        return R
    def gift(self):
        g = D.nse("marketStatus").get("giftnifty") or {}; at = dt.datetime.strptime(g["TIMESTMP"], "%d-%b-%Y %H:%M").replace(tzinfo=D.IST); return dict(p=float(g["LASTPRICE"]), ch=float(g["PERCHANGE"]), at=at.timestamp(), exp=dt.datetime.strptime(g["EXPIRYDATE"], "%d-%b-%Y").date().isoformat())
    def flow(self):
        """What foreign and home institutions bought and sold in cash shares on the last session, crores, from NSE."""
        R = [dict(n="विदेशी (FII)" if "FII" in x["category"] else "देसी संस्थाएँ (DII)", d=dt.datetime.strptime(x["date"], "%d-%b-%Y").date().isoformat(), b=float(str(x["buyValue"]).replace(",", "")), s=float(str(x["sellValue"]).replace(",", "")), v=float(str(x["netValue"]).replace(",", ""))) for x in D.nse("fiidiiTradeReact")]
        if not R: raise ValueError("ख़ाली")
        return R
    def fear(self):
        """India VIX, its change, and its place among the past year's days."""
        z = D.daily("^INDIAVIX", "1y"); c = z[4]; return dict(p=round(float(c[-1]), 2), d=z[0][-1].isoformat(), ch=round(100 * (float(c[-1]) / float(c[-2]) - 1), 2), rank=round(100 * float((c < c[-1]).mean())), day=round(float(c[-1]) / 252 ** .5, 2))
    def model(self, day):
        m = self.s.get("pm_gap")
        if not m or time.time() - m["at"] > 7 * 86400: m = Gap.fit(Gap.pull("10y")); self.s.set("pm_gap", m)
        X = Gap.pull("3mo"); t = day.toordinal(); N = X["^NSEI"][0]; p = max(int(x) for x in N if x < t); H = self.E.H.days
        if H and H[-1] < day: p = max(p, H[-1].toordinal())
        r = Gap.row(X, t, p); return dict({k: v for k, v in m.items() if k != "w"}, g=round(100 * float(np.r_[1, r] @ np.array(m["w"])), 2), x=[dict(n=n, v=round(100 * float(v), 2)) for n, v in zip(Gap.K, r)])
    def past(self, day):
        """NIFTY, BANK NIFTY and SENSEX: the last five sessions, levels of the coming day, trend and stage."""
        up = self.E.H.days[-1]; R = []; vix = self.E.vix or 15
        for n, y, nm in (("NIFTY 50", "^NSEI", "NIFTY 50"), ("BANK NIFTY", "^NSEBANK", "NIFTY BANK"), ("SENSEX", "^BSESN", None)):
            try:
                if nm: ds, o, h, l, c = D.index(y, nm, up)
                else: z = D.daily(y, "2y"); k = [i for i, d in enumerate(z[0]) if d <= up]; ds = [z[0][i] for i in k]; o, h, l, c = (a[k] for a in z[1:5])
                m = HM.study(o, h, l, c); a = float(m["atr"]); C = float(c[-1]); mv = C * vix / 100 / 252 ** .5 if nm == "NIFTY 50" else a
                R.append(dict(n=n, d=ds[-1].isoformat(), c=round(C, 1), last=[dict(d=ds[i].isoformat(), ch=round(100 * (c[i] / c[i - 1] - 1), 2)) for i in range(-5, 0)], h=round(float(h[-1]), 1), l=round(float(l[-1]), 1), w5=[round(float(l[-5:].min()), 1), round(float(h[-5:].max()), 1)], piv={k: round(v, 1) if k != "narrow" else bool(v) for k, v in pivots(float(h[-1]), float(l[-1]), C).items()}, dir=m["dir"], dirn=m["dirn"], stage=m["stagen"], phase=m["phasen"], comp=m["comp"], pa=m["pa"][:3], mv=round(mv), rng=[round(C - mv), round(C + mv)]))
            except Exception as e: self.err[n] = type(e).__name__
        if not R: raise ValueError("सूचकांक का इतिहास नहीं आया")
        return R
    def file(self, day):
        """NSE's F&O closing file, once a day: options and futures of every name."""
        up = self.E.H.days[-1]
        if self.fo and self.fo["d"] == up.isoformat() and self.fo["for"] == day.isoformat(): return self.fo
        O, F = {}, {}
        for x in D.bhav(up, "FO") or []:
            g = lambda k: float(x[k] or 0); s = x["TckrSymb"]; e = x["XpryDt"]
            if x["FinInstrmTp"] in ("STO", "IDO"): O.setdefault(s, {}).setdefault(e, {})[g("StrkPric"), 1 if x["OptnTp"] == "CE" else -1] = (g("ClsPric"), g("OpnIntrst"), g("ChngInOpnIntrst")); F.setdefault(s, dict(S=0, f=[])).update(S=g("UndrlygPric"))
            else: F.setdefault(s, dict(S=0, f=[]))["f"].append((e, g("ClsPric"), g("PrvsClsgPric"), g("OpnIntrst"), g("ChngInOpnIntrst")))
        if len(O) < 50: raise ValueError("F&O की फ़ाइल नहीं आई")
        B, U = {}, []
        for s, X in O.items():
            e = next((e for e in sorted(X) if e >= day.isoformat()), None); b = e and book(X[e], up, (F[s]["S"], (dt.date.fromisoformat(e) - up).days))
            if b: B[s] = dict(b, s=s, e=e)
        for s, z in F.items():
            v = sorted(z["f"]); oi, ch = sum(a[3] for a in v[:3]), sum(a[4] for a in v[:3])
            if not v or not v[0][2] or oi - ch <= 0: continue
            p, q = 100 * (v[0][1] / v[0][2] - 1), 100 * ch / (oi - ch); U.append(dict(s=s, p=round(p, 2), oi=round(q, 1), k=("LB" if q > 0 else "SC") if p > 0 else ("SB" if q > 0 else "LU"), basis=round(100 * (v[0][1] / z["S"] - 1), 2) if z["S"] else None, roll=round(100 * sum(a[3] for a in v[1:3]) / oi) if oi and len(v) > 1 else None, fut=v[0][1], exp=v[0][0]))
        self.fo = dict(d=up.isoformat(), B=B, U=U); self.fo["for"] = day.isoformat(); return self.fo
    def options(self, day):
        z = self.file(day); B = dict(z["B"]); b = BF.day(self.E.H.days[-1], 1)
        for s in ("SENSEX", "BANKEX"):
            q = b and b[1].get(s); e = q and next((e for e in sorted(q["exp"]) if e >= day.isoformat()), None)
            if e:
                x = book({k: v[:3] for k, v in q["exp"][e]["C"].items()}, b[0], (q["S"], (dt.date.fromisoformat(e) - b[0]).days))
                if x: B[s] = dict(x, s=s, e=e)
        I = [B[s] for s in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX") if s in B]; S = [x for s, x in B.items() if s not in [y["s"] for y in I] and "NIFTY" not in s and x["iv"]]; big = sorted(S, key=lambda x: -x["oi"] * x["S"])[:80]
        return dict(d=z["d"], idx=I, n=len(B), exp=[x["s"] for x in I if x["e"] == day.isoformat()], hot=sorted(big, key=lambda x: -x["iv"])[:5], cheap=sorted(big, key=lambda x: x["iv"])[:5], high=sorted((x for x in big if x["pcr"] > 1), key=lambda x: -x["pcr"])[:5], low=sorted(big, key=lambda x: x["pcr"])[:5])
    def futures(self, day):
        z = self.file(day); U = [u for u in z["U"] if "NIFTY" not in u["s"]]; f = lambda k, sg: sorted((u for u in U if u["k"] == k), key=lambda u: -abs(u["oi"]) * min(abs(u["p"]), 5))[:6]; P = []
        for d, X in (self.E.ml.feed.part or [])[:2]:
            for w in ("FII", "DII", "Pro", "Client"):
                a = X.get(w) or {}; l, s = a.get("Future Index Long", 0), a.get("Future Index Short", 0)
                if l + s: P.append(dict(d=d.isoformat(), w=w, l=round(100 * l / (l + s)), net=round(l - s)))
        return dict(d=z["d"], n={k: sum(u["k"] == k for u in U) for k in ("LB", "SB", "SC", "LU")}, LB=f("LB", 1), SB=f("SB", -1), SC=f("SC", 1), LU=f("LU", -1), idx=[u for u in z["U"] if u["s"] in ("NIFTY", "BANKNIFTY")], part=P, cash=[dict(w=x.get("category"), net=float(str(x.get("netValue") or 0).replace(",", "")), d=x.get("date")) for x in (self.E.desk.fii or [])[:2]])
    def equity(self, day):
        """Breadth, sectors, and the names that several teams or setups point to."""
        s = self.s; al = s.get("arena_all") or {}; pl = s.get("plan") or {}; A = self.E.arena; K = {}
        def add(sym, side, who, c=None, stop=None): r = K.setdefault((sym, side), dict(s=sym, side=side, who=[], c=c, stop=stop)); r["who"] += [who] if who not in r["who"] else []; r["c"] = r["c"] or c; r["stop"] = r["stop"] or stop
        for r in (s.get("ten_plan") or {}).get("rows", [])[:12]: add(r["s"], 1, "10 साल वाली टीम", r["c"], r["c"] - 3 * r["a"])
        for r in pl.get("rows", []):
            if r.get("pass"): add(r["s"], 1, "ML चुनाव", r["c"], r.get("st"))
        for k, X in ((s.get("arena_plan") or {}).get("x") or {}).items():
            for x in X: add(x["s"], 1, A.R[k]["n"] if k in A.R else k, x["c"])
        lv = {r["s"]: r for r in self.E.both.X if not r.get("no") and r.get("kind") == "F"}
        for r in lv.values():
            if r.get("ev"): continue
            if r["t"] == -1 and 0 <= (r["p"] - r["dn"]) / r["a"] < .8: add(r["s"], -1, "20 दिन के निचले स्तर के पास, ट्रेंड नीचे", r["p"], r["dn"] + 1.5 * r["a"])
            if r["t"] == 1 and 0 <= (r["up"] - r["p"]) / r["a"] < .8: add(r["s"], 1, "20 दिन के ऊपरी स्तर के पास, ट्रेंड ऊपर", r["p"], r["up"] - 1.5 * r["a"])
        for (sym, side), r in K.items(): x = lv.get(sym); r.update(trig=(x["up"] if side > 0 else x["dn"]) if x else None, ev=self.E.event(sym) if not sym.endswith(".BO") else None)
        G = sorted((r for r in K.values() if not r["ev"]), key=lambda r: -len(r["who"])); rd = lambda r: {**r, "who": r["who"][:4], "nw": len(r["who"]), **{k: r[k] and round(float(r[k]), 2) for k in ("c", "stop", "trig")}}
        return dict(d=al.get("day"), up=al.get("up"), dn=al.get("dn"), big=al.get("big"), fall=al.get("fall"), breadth=pl.get("breadth") and round(100 * pl["breadth"]), secs=(pl.get("secs") or [])[:4], weak=(pl.get("secs") or [])[-4:][::-1], long=[rd(r) for r in G if r["side"] > 0][:8], short=[rd(r) for r in G if r["side"] < 0][:8], ev=sorted(r["s"] for r in K.values() if r["ev"])[:12])
    def commodity(self):
        R = []
        for y, (ds, f) in self.E.comf.items():
            c = float(f["c"][-1]); m = HM.study(f["o"], f["h"], f["l"], f["c"]); q, bad = self.E.Q.get("COM", y, 90000); p = float(q["p"]) if q else c; P = pivots(float(f["h"][-1]), float(f["l"][-1]), c); R.append(dict(n=D.COM[y][0], u=D.COM[y][2], d=ds[-1].isoformat(), c=round(c, 1), p=round(p, 1), ch=round(100 * (p / c - 1), 2), dir=m["dir"], dirn=m["dirn"], phase=m["phasen"], comp=m["comp"], atr=round(100 * m["atr"] / c, 1), piv={k: round(v, 1) for k, v in P.items() if k != "narrow"}, up=round(float(f["hh20"][-1]), 1), dn=round(float(f["ll20"][-1]), 1), real=self.E.Q.real(y)))
        if not R: raise ValueError("कमोडिटी के भाव अभी नहीं आए")
        return R
    def events(self, day):
        E = [dict(s=s, w=w) for s, L in (self.E.ev or {}).items() for d, w in L if d == day]; L = set(self.E.arena.fo.get("L") or {}); res = lambda w: "result" in w.lower() or "financial" in w.lower(); return dict(res=sorted(x["s"] for x in E if res(x["w"]) and x["s"] in L), n=sum(res(x["w"]) for x in E), other=[x for x in E if not res(x["w"]) and x["s"] in L][:6])
    def auction(self, day):
        a = self.E.ml.feed.auc
        if not a or not str(a.get("at")).startswith(f"{day:%d-%b-%Y}"): return None
        R = [r for r in a["rows"] if r["to"] > 0][:200]; return dict(at=a["at"], up=a["up"], dn=a["dn"], top=sorted(R, key=lambda r: -r["g"])[:6], low=sorted(R, key=lambda r: r["g"])[:6])
    # ---------- one page ----------
    def view_of(self, r):
        """The opening in words and numbers, the plan for each case, and the warnings."""
        I = next((x for x in r["past"] or [] if x["n"] == "NIFTY 50"), None); g, m = r["gift"], r["model"]; W = []; c = I and I["c"]; gg = None
        if g and I and g["at"] > dt.datetime.combine(dt.date.fromisoformat(I["d"]), dt.time(15, 45), D.IST).timestamp():
            f = next((u for u in (r["futures"] or {}).get("idx", []) if u["s"] == "NIFTY" and u["exp"] == g["exp"]), None); gg = round(100 * (g["p"] / f["fut"] - 1), 2) if f and f["fut"] else None          # future against the same future's own close, so that its premium does not look like a gap
        lead = gg if gg is not None else m and m["g"]; op = c and lead is not None and round(c * (1 + lead / 100)); word = None if lead is None else "ऊपर" if lead > .2 else "नीचे" if lead < -.2 else "लगभग पिछले बंद के पास"
        if gg is not None and m and gg * m["g"] < 0 and min(abs(gg), abs(m["g"])) > .15: W.append("GIFT Nifty और दुनिया वाला हिसाब उल्टी दिशा दिखा रहे हैं; खुलने का अनुमान कमज़ोर है")
        if lead is not None and abs(lead) > .8: W.append("बड़ा gap बन सकता है: पहले 15 मिनट में भाव तेज़ी से पलट सकता है, और रात का सौदा stop से दूर खुल सकता है")
        if (self.E.vix or 0) > 20: W.append(f"India VIX {self.E.vix:.1f} है, option महँगे और चाल बड़ी")
        if r["options"] and r["options"]["exp"]: W.append(f"आज expiry: {', '.join(r['options']['exp'])}")
        if I and (dt.date.fromisoformat(r["day"]) - dt.date.fromisoformat(I["d"])).days > 2: W.append("लंबी छुट्टी के बाद का दिन, इसलिए ख़बरों का असर एक साथ खुलने पर आएगा")
        if r["events"] and r["events"]["res"]: W.append("F&O में नतीजे: " + ", ".join(r["events"]["res"][:6]) + "; इनमें नया सौदा नहीं")
        if I and I["comp"]: W.append("NIFTY compression में है: दायरा टूटने पर चाल तेज़ हो सकती है")
        o = next((x for x in (r["options"] or {}).get("idx", []) if x["s"] == "NIFTY"), None); up = I and min((x for x in (I["piv"]["r1"], I["piv"]["r2"], I["w5"][1], o and o["cw"]) if x and x > I["h"] * 1.0005), default=None); dn = I and max((x for x in (I["piv"]["s1"], I["piv"]["s2"], I["w5"][0], o and o["pw"]) if x and x < I["l"] * .9995), default=None)          # the first level beyond the break, never one already passed
        Z = I and [dict(t=f"{I['h']:,.0f} के ऊपर टिके", w=f"तेज़ी वाले setup देखें; " + (f"अगला स्तर {up:,.0f}" if up else "ऊपर रास्ता खुला") + (f", सबसे बड़ा CALL OI {o['cw']:,.0f} पर" if o else "")), dict(t=f"{I['l']:,.0f} के नीचे टिके", w=f"गिरावट वाले setup देखें; " + (f"अगला स्तर {dn:,.0f}" if dn else "नीचे सहारा दूर") + (f", सबसे बड़ा PUT OI {o['pw']:,.0f} पर" if o else "")), dict(t="दोनों के बीच रहे", w="टूटने का इंतज़ार; दायरे में ख़रीदे option समय के साथ घटते हैं")]
        return dict(gift=gg, model=m and m["g"], lead=lead, by="GIFT Nifty" if gg is not None else "दुनिया के बाज़ार", open=op, word=word, rng=I and I["rng"], warn=W, plan=Z)
    def build(self, stage=None):
        with self.lock:
            n = D.now(); day = self.target(n); old = self.s.get("pm") or {}; old = old if old.get("day") == day.isoformat() else {}; H = self.E.H
            if not H.days: raise ValueError("NSE का इतिहास अभी आ रहा है")
            self.busy = True
            try:
                t = self.take; r = dict(day=day.isoformat(), at=time.time(), final=stage == "final"); r["world"] = t("दुनिया के बाज़ार", self.world, old.get("world")); r["gift"] = t("GIFT Nifty", self.gift, old.get("gift")); r["flow"] = t("FII और DII", self.flow, old.get("flow")); r["fear"] = t("India VIX", self.fear, old.get("fear")); r["model"] = t("खुलने का हिसाब", lambda: self.model(day), old.get("model")); r["past"] = t("पिछले दिन", lambda: self.past(day), old.get("past")); r["options"] = t("ऑप्शन", lambda: self.options(day), old.get("options")); r["futures"] = t("फ्यूचर", lambda: self.futures(day), old.get("futures")); r["equity"] = t("शेयर", lambda: self.equity(day), old.get("equity")); r["commodity"] = t("कमोडिटी", self.commodity, old.get("commodity")); r["events"] = t("आज की घटनाएँ", lambda: self.events(day)); r["auction"] = t("सुबह की auction", lambda: self.auction(day), old.get("auction"))
                since = dt.datetime.combine(H.days[-1], dt.time(15, 30), D.IST).timestamp(); since = max(min(since, time.time() - 86400), time.time() - 5 * 86400)
                if time.time() - self.nat > 780: x = t("ख़बरें", lambda: gather(since)); self.N, self.miss = x if x and x[0] else (self.N, self.miss); self.nat = time.time() if x and x[0] else 0
                W = {x["y"]: x["ch"] for x in r["world"] or [] if not x["old"]}; key = [x for x in self.N if x["th"]]; pk = lambda w: [{k: x[k] for k in ("t", "src", "u", "at", "th")} for x in sorted((x for x in key if x["w"] == w), key=lambda x: (-len(x["th"]) - 2 * (x["src"] in ("RBI", "SEBI", "US Fed")), -x["at"]))[:10]]
                r["news"] = dict(n=len(self.N), key=len(key), world=pk(1), home=pk(0), miss=self.miss, since=since); r["themes"] = themes(self.N, W); r["sum"] = self.view_of(r); r["err"] = dict(self.err); self.s.set("pm", r); self.at = time.time(); return r
            finally: self.busy = False
    def words(self, r):
        v = r["sum"]; W = {x["y"]: x["ch"] for x in r["world"] or []}; g = lambda y, n: f"{n} {W[y]:+.1f}%" if y in W else None; return f"NIFTY {v['word'] or 'का अनुमान नहीं'}" + (f" ({v['lead']:+.2f}%, करीब {v['open']:,})" if v["lead"] is not None and v["open"] else "") + "; " + ", ".join(x for x in (g("^GSPC", "S&P"), g("^N225", "Nikkei"), g("BZ=F", "Brent")) if x) + (f"। {r['themes'][0]['n']} पर नज़र" if r["themes"] else "") + "।"
    def score(self, n):
        """After the opening: how far was the estimate? Kept for every day, never rewritten."""
        r = self.s.get("pm") or {}; R = self.s.get("pm_score") or []; d = n.date().isoformat()
        if r.get("day") != d or not r.get("final") or any(x["d"] == d for x in R): return
        q = D.chart("^NSEI", "5d", "1d"); o = [(dt.datetime.fromtimestamp(t, D.IST).date().isoformat(), x) for t, x in zip(q["timestamp"], q["indicators"]["quote"][0]["open"]) if x]; I = next((x for x in r["past"] or [] if x["n"] == "NIFTY 50"), None)
        if not I or not o or o[-1][0] != d: return
        v = r["sum"]; self.s.set("pm_score", ([dict(d=d, real=round(100 * (o[-1][1] / I["c"] - 1), 2), gift=v["gift"], model=v["model"])] + R)[:250])
    def tick(self, n):
        t = n.time(); r = self.s.get("pm") or {}; live = D.tday(n.date()); age = time.time() - (r.get("at") or 0); mine = r.get("day") == self.target(n).isoformat()
        if live and TIMES[0] <= t < TIMES[1]:
            if t >= dt.time(9, 10) and not (mine and r.get("final")): r = self.build("final"); self.tell(r, "f")
            elif t < dt.time(9, 10) and (not mine or age > 900): r = self.build(); self.tell(r, "m") if t >= dt.time(8, 30) else None
        elif live and dt.time(9, 15) <= t < dt.time(15, 30):
            if not mine: self.build()
            elif t >= dt.time(9, 25): self.score(n)
        elif not mine or age > (3600 if r.get("err") else 10800): self.build()
    def tell(self, r, k):
        i = f"{r['day']}{k}"; T = self.s.get("pm_told") or []
        if i in T: return
        self.s.set("pm_told", ([i] + T)[:6]); w = self.words(r); self.E.note("प्री-मार्केट" + (", 9:10 का आख़िरी" if k == "f" else ""), w); self.E.arena.note("pre", "प्री-मार्केट विभाग: " + w)
    def run(self):
        time.sleep(200)
        while True:
            try: self.tick(D.now()); self.E.err.pop("प्री-मार्केट", None)
            except Exception as e: self.E.err["प्री-मार्केट"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(60)
    def health(self): r = self.s.get("pm") or {}; return dict(day=r.get("day"), age=round(time.time() - r["at"]) if r.get("at") else None, final=r.get("final"), err=self.err, lead=(r.get("sum") or {}).get("lead"), news=(r.get("news") or {}).get("n"), miss=self.miss)
    def view(self):
        R = self.s.get("pm_score") or []; ok = lambda k: [x for x in R if x.get(k) is not None and abs(x[k]) > .2]; f = lambda k: dict(n=len(ok(k)), hit=round(100 * sum(x[k] * x["real"] > 0 for x in ok(k)) / len(ok(k))) if ok(k) else None); return dict(r=self.s.get("pm"), busy=self.busy, score=R[:10], sg=f("gift"), sm=f("model"), th={k: v[0] for k, v in THEME.items()})
