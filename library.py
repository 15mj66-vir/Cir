"""The agent library: five public catalogues, searched and judged here. Reading only: nothing from outside is installed or run, and no key, account or order can be reached from this file."""
import concurrent.futures as cf, datetime as dt, gzip, json, math, os, re, threading, time
import requests
HERE = os.path.dirname(os.path.abspath(__file__)); UA = {"User-Agent": "Mozilla/5.0 AgentLibrary/1.0"}; LIMIT = 40_000_000
LIB = dict(hf=("Hugging Face", "एजेंट, Spaces और smolagents", "https://huggingface.co/spaces"), verse=("AgentVerse 5K", "GitHub के 5,080 एजेंट प्रोजेक्ट", "https://github.com/mrahm65/AgentVerse-5K"), crew=("CrewAI", "मिलकर काम करने वाले एजेंट", "https://github.com/crewAIInc/crewAI-examples"), gid=("AgentGid", "एजेंट और MCP server की सूची", "https://agentgid.com/agents/"), mcp=("MCP Registry", "आधिकारिक MCP server", "https://registry.modelcontextprotocol.io"))
DEPT = {"Market Intelligence": r"market (?:research|data|intel)|sentiment|stock news", "Technical Analysis": r"technical analysis|candlestick|chart pattern|tradingview|indicator", "Quantitative Research": r"\bquant|statistic|probabilit|regression", "Options Intelligence": r"\boptions? (?:chain|trad|flow|pric)|greeks|implied vol", "Futures Intelligence": r"\bfutures\b|open interest|perpetual", "MCX Intelligence": r"commodit|crude|\bgold\b|silver|\bmcx\b", "Equity Research": r"equity|fundamental|valuation|10-k|\bsec (?:filing|edgar)|stock (?:research|analysis)|\bstocks?\b", "Institutional Analysis": r"order ?flow|institutional|liquidity|13f|insider", "Strategy Generation": r"strateg(?:y|ies).{0,30}(?:generat|trad|optimi)|trading strateg|alpha (?:generat|factor|mining)", "Backtesting": r"back-?test|walk-?forward", "Risk Guardian": r"risk (?:manage|guard|control|engine)|drawdown", "Capital Allocation": r"portfolio (?:optimi|alloc)|position siz|asset alloc", "Execution Intelligence": r"trade execution|order (?:rout|execution)|broker|zerodha|kite|alpaca|dhan|upstox|angel ?one", "Autonomous Exit": r"trailing stop|stop[- ]loss", "Fraud Detection": r"fraud|anomaly detect|scam detect", "AI Model Research": r"model (?:evaluat|select|benchmark)|llm eval", "Data Intelligence": r"data (?:quality|validation)|financial data|market data", "News Intelligence": r"\bnews\b|event detect", "Portfolio Intelligence": r"\bportfolio (?:track|analy|manage)|diversif", "Audit & Compliance": r"complian|audit (?:trail|log)|regulator|\bsebi\b"}
FIN = re.compile(r"\btrad(?:e|er|ers|ing)\b|\bstocks?\b|financ|invest|hedge fund|\bquant|market data|portfolio|backtest|\boptions? chain|crypto|forex|\bnse\b|\bbse\b|zerodha|equit", re.I); DR = {k: re.compile(v, re.I) for k, v in DEPT.items()}
BAD = re.compile(r"ignore (?:all |the )?(?:previous|above|prior) |disregard .{0,20}instructions|seed phrase|private key.{0,20}(?:send|enter|paste|share)|guaranteed (?:profit|return)|100% (?:win|profit|accura)|risk[- ]?free profit|drain(?:er|s) |wallet steal|keylog|credential (?:steal|harvest)|bypass (?:kyc|captcha|2fa)", re.I)
ORD = re.compile(r"plac(?:e|es|ing) (?:real |live )?(?:orders|trades)|execut(?:e|es|ing) (?:real |live )?trades|live trading|auto[- ]?trad|trading bot|broker(?:age)? (?:account|api)|withdraw", re.I)
OSI = re.compile(r"^(?:mit|apache|bsd|gpl|lgpl|agpl|mpl|isc|unlicense|epl|cc0|0bsd|artistic|eupl)", re.I)
def day(x): return str(x or "")[:10]
def judge(r, today=None):
    """Trust from facts anyone can check: licence, use by others, upkeep, an open source link, an official entry."""
    t = f"{r['n']} {r.get('d') or ''}"; bad = bool(BAD.search(t)); lic = bool(OSI.match(r.get("c") or "")); s = 0; today = today or dt.date.today()
    try: age = (today - dt.date.fromisoformat(r["t"])).days
    except Exception: age = None
    s += 30 if lic else 0; s += min(30, 8 * math.log10((r.get("s") or 0) + 1)); s += 20 if age is not None and age < 120 else 10 if age is not None and age < 400 else 0; s += 10 if "github.com" in (r.get("u") or "") or r["l"] == "hf" else 0; s += 10 if r.get("v") else 0
    r.update(q=0 if bad else round(s), x=[w for w, k in (("शक वाले शब्द", bad), ("license साफ़ नहीं", not lic), ("order भेज सकता है", bool(ORD.search(t))), ("एक साल से बदला नहीं", age is not None and age > 400)) if k], p=[k for k, z in DR.items() if z.search(t)] if FIN.search(t) else [], f=bool(FIN.search(t))); r["ok"] = bool(not bad and lic and r["q"] >= 60); return r
def get(u, **p):
    r = requests.get(u, params=p or None, headers=UA, timeout=45, stream=True); r.raise_for_status(); b = b""
    for c in r.iter_content(1 << 16):
        b += c
        if len(b) > LIMIT: raise ValueError("फ़ाइल बहुत बड़ी")
    return json.loads(b)
def verse():
    with gzip.open(os.path.join(HERE, "agents5k.json.gz"), "rt") as f: return [dict(l="verse", n=a, u="https://github.com/" + a, d=d, g=g, s=s, t=t, c=c) for a, d, g, s, t, c in json.load(f)]
def gid():
    A = [dict(l="gid", n=x["name"], u=x["url"], d=f"{x.get('maker') or ''}: {x.get('category', '').replace('-', ' ')}", g="", s=int(x.get("stars") or 0), t=day(x.get("latest_release_date")), c="") for x in get("https://agentgid.com/api/agents.json")["agents"]]
    return A + [dict(l="gid", n=x["t"] or x["n"], u=x.get("u") or "https://agentgid.com/" + x["p"], d=(x.get("d") or "")[:220], g="MCP", s=int(x.get("s") or 0), t="", c="") for x in get("https://agentgid.com/api/mcp.json")["servers"]]
def mcp():
    O = {}
    for q in ("trading", "stock", "market", "finance", "portfolio", "options", "backtest", "broker", "india", "nse", "news", "crypto", "commodity", "risk", "sentiment", "agent", "research", "database"):
        for x in get("https://registry.modelcontextprotocol.io/v0/servers", search=q, limit=100, version="latest")["servers"]:
            s = x["server"]; m = x["_meta"]["io.modelcontextprotocol.registry/official"]
            if m.get("status") == "active": O[s["name"]] = dict(l="mcp", n=s.get("title") or s["name"], u=(s.get("repository") or {}).get("url") or s.get("websiteUrl") or "https://registry.modelcontextprotocol.io", d=(s.get("description") or "")[:220], g="MCP", s=0, t=day(m.get("updatedAt")), c="", v=1)
    return list(O.values())
def hf():
    O = {}
    for p in (dict(filter="agent"), dict(filter="smolagents"), dict(filter="mcp-server"), dict(search="stock"), dict(search="trading"), dict(search="finance")):
        for x in get("https://huggingface.co/api/spaces", sort="likes", limit=1000 if "filter" in p else 300, full="true", **p):
            c = x.get("cardData") or {}; O[x["id"]] = dict(l="hf", n=x["id"], u="https://huggingface.co/spaces/" + x["id"], d=str(c.get("short_description") or c.get("title") or " ".join(t for t in x.get("tags", []) if ":" not in t))[:220], g=x.get("sdk") or "", s=x.get("likes") or 0, t=day(x.get("lastModified") or x.get("createdAt")), c=str(c.get("license") or ""))
    return list(O.values())
def crew():
    O = {}
    for q in ("topic:crewai", "topic:crewai-tools", "org:crewAIInc"):
        for x in get("https://api.github.com/search/repositories", q=q, sort="stars", per_page=100)["items"]: O[x["full_name"]] = dict(l="crew", n=x["full_name"], u=x["html_url"], d=(x.get("description") or "")[:220], g=x.get("language") or "", s=x["stargazers_count"], t=day(x.get("pushed_at")), c=(x.get("license") or {}).get("spdx_id") or "", v=int(x["owner"]["login"] == "crewAIInc"))
    return list(O.values())
class Library:
    """store: get, set and log only."""
    def __init__(self, folder, get_, set_, log): self.p = os.path.join(folder, "agents.json.gz"); self.get, self.set, self.log = get_, set_, log; self.A = {}; self.at = {}; self.err = {}; self.lock = threading.Lock(); self.load()
    def load(self):
        try:
            with gzip.open(self.p, "rt") as f: j = json.load(f); self.A, self.at = j["A"], j["at"]
        except Exception: pass
        if "verse" not in self.A: self.A["verse"] = [judge(r) for r in verse()]; self.at["verse"] = time.time()
    def refresh(self, old=86400):
        new = False
        for k, f in dict(gid=gid, mcp=mcp, hf=hf, crew=crew).items():
            if time.time() - self.at.get(k, 0) < old: continue
            try:
                R = [judge(r) for r in f() if r.get("n") and str(r.get("u", "")).startswith("https://")]
                if len(R) < .5 * len(self.A.get(k, [])): raise ValueError("सूची अधूरी")
                self.A[k] = R; self.at[k] = time.time(); self.err.pop(k, None); new = True
            except Exception as e: self.err[k] = type(e).__name__
        if new:
            t = self.p + ".tmp"
            with gzip.open(t, "wt") as f: json.dump(dict(A=self.A, at=self.at), f, ensure_ascii=False)
            os.replace(t, self.p); self.log("agents", f"एजेंट लाइब्रेरी अपडेट: {sum(map(len, self.A.values())):,} नाम")
    def off(self): return bool(self.get("lib_off"))
    def search(self, q="", lib="", dept="", ok=False, page=0, n=30):
        w = [x for x in re.findall(r"[\w+.-]+", q.lower()) if len(x) > 1][:6]; R = []
        for k in ([lib] if lib in LIB else LIB):
            for r in self.A.get(k, []):
                if ok and not r["ok"] or dept and dept not in r["p"]: continue
                t = f"{r['n']} {r['d'] or ''}".lower()
                if w and not all(x in t for x in w): continue
                R.append(r)
        R.sort(key=lambda r: (not r["f"], -r["q"], -(r["s"] or 0))); return dict(n=len(R), rows=[{k: r.get(k) for k in "l n u d g s t c q x p ok".split()} for r in R[page * n:page * n + n]])
    def pick(self, u, on):
        L = self.get("lib_ok") or {}
        if on:
            r = next((r for k in self.A for r in self.A[k] if r["u"] == u), None)
            if not r: raise ValueError("यह एजेंट सूची में नहीं है")
            if any("शक" in x for x in r["x"]): raise ValueError("यह एजेंट सुरक्षा जाँच में फेल है")
            if len(L) >= 60: raise ValueError("60 से ज़्यादा नहीं चुन सकते")
            L[u] = {k: r.get(k) for k in "l n u d q x p s c".split()} | dict(at=time.time())
        else: L.pop(u, None)
        self.set("lib_ok", L); self.log("agents", ("रिसर्च के लिए चुना: " if on else "हटाया: ") + u)
    def summary(self): return dict(off=self.off(), libs=[dict(k=k, n=v[0], w=v[1], u=v[2], count=len(self.A.get(k, [])), fin=sum(r["f"] for r in self.A.get(k, [])), ok=sum(r["ok"] for r in self.A.get(k, [])), bad=sum(any("शक" in x for x in r["x"]) for r in self.A.get(k, [])), at=self.at.get(k), err=self.err.get(k)) for k, v in LIB.items()], picked=list((self.get("lib_ok") or {}).values()), dept={k: sum(k in r["p"] for R in self.A.values() for r in R) for k in DEPT}, rules=RULES)
RULES = [["पहचान और भरोसे का स्कोर", 1, "license, इस्तेमाल, ताज़गी और स्रोत से 100 में अंक"], ["Source code और license की जाँच", 1, "license हर नाम की; code की जाँच किसी एजेंट को चलाने से पहले हाथ से"], ["अनुमति के हिसाब से पहुँच", 1, "बाहरी एजेंट सिर्फ़ सूची और रिसर्च में"], ["Sandbox", 1, "बाहर का कोई code इस ऐप में चलता ही नहीं"], ["API key की सुरक्षा", 1, "लाइब्रेरी वाले हिस्से को कोई key या token नहीं दिखता"], ["नतीजे की दोहरी जाँच", 1, "एजेंट की राय पर भी Risk की सीमाएँ अलग से लगती हैं"], ["प्रदर्शन की तुलना", 1, "अंदर के हर ट्रेडिंग एजेंट का अलग नकली खाता"], ["ख़र्च की सीमा", 1, "दिन में एक बार अपडेट; कोई पैसे वाली AI सेवा नहीं"], ["ख़तरनाक निर्देश पकड़ना", 1, "नाम और विवरण में ऐसे शब्द मिलें तो अंक शून्य और चुनना बंद"], ["Kill Switch", 1, "एक बटन से पूरी लाइब्रेरी बंद"]]
