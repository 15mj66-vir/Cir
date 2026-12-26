"""Spoken and typed orders from the owner, in Hindi, English or a mix of both.
Fixed rules, no language model: the same words always give the same act, and words that do not fit do nothing. An unclear share name, or closing everything, is asked back before any act. Every order goes to the paper account through the Risk Guardian; a voice cannot raise a limit, lower a stop or reach a real broker."""
import difflib, json, os, re, threading, time, unicodedata
import broker, data as D, quant as Q, risk as RK
HERE = os.path.dirname(os.path.abspath(__file__)); NAMES = json.load(open(os.path.join(HERE, "names.json")))
try: SEC = json.load(open(os.path.join(HERE, "sector.json")))
except Exception: SEC = {}
ALIAS = {}
for z in """RELIANCE=रिलायंस,रिलायन्स,reliance,रिलायंस इंडस्ट्रीज|TCS=टीसीएस,टाटा कंसल्टेंसी,टी सी एस|HDFCBANK=एचडीएफसी बैंक,एचडीएफसी,hdfc,hdfc bank|HDFCLIFE=एचडीएफसी लाइफ,hdfc life|HDFCAMC=एचडीएफसी एएमसी,hdfc amc|ICICIBANK=आईसीआईसीआई बैंक,आईसीआईसीआई,icici,icici bank|SBIN=एसबीआई,स्टेट बैंक,sbi,state bank,भारतीय स्टेट बैंक,एसबीआई बैंक|SBILIFE=एसबीआई लाइफ,sbi life|SBICARD=एसबीआई कार्ड,sbi card|INFY=इन्फोसिस,इंफोसिस,infosys|ITC=आईटीसी,आई टी सी|LT=एलएंडटी,एल एंड टी,लार्सन,लार्सन एंड टुब्रो,l&t,larsen|BHARTIARTL=एयरटेल,भारती एयरटेल,airtel|KOTAKBANK=कोटक,कोटक बैंक,कोटक महिंद्रा,kotak|AXISBANK=एक्सिस बैंक,एक्सिस,axis bank,axis|M&M=महिंद्रा एंड महिंद्रा,महिंद्रा,mahindra|MARUTI=मारुति,मारुति सुजुकी,maruti|TITAN=टाइटन,titan|ASIANPAINT=एशियन पेंट्स,एशियन पेंट,asian paints|HINDUNILVR=हिंदुस्तान यूनिलीवर,एचयूएल,hul|SUNPHARMA=सन फार्मा,sun pharma|BAJFINANCE=बजाज फाइनेंस,बजाज फाइनैंस,bajaj finance|BAJAJFINSV=बजाज फिनसर्व,bajaj finserv|BAJAJ-AUTO=बजाज ऑटो,bajaj auto|WIPRO=विप्रो,wipro|HCLTECH=एचसीएल,एचसीएल टेक,hcl,hcl tech|TECHM=टेक महिंद्रा,tech mahindra|NTPC=एनटीपीसी|POWERGRID=पावर ग्रिड,power grid|ONGC=ओएनजीसी|COALINDIA=कोल इंडिया,coal india|TATASTEEL=टाटा स्टील,tata steel|TATAPOWER=टाटा पावर,tata power|TATACONSUM=टाटा कंज्यूमर,tata consumer|TATACHEM=टाटा केमिकल्स,tata chemicals|JSWSTEEL=जेएसडब्ल्यू स्टील,jsw steel|HINDALCO=हिंडाल्को,hindalco|VEDL=वेदांता,वेदांत,vedanta|ADANIENT=अडानी एंटरप्राइजेज,अडानी एंटरप्राइज,adani enterprises|ADANIPORTS=अडानी पोर्ट्स,अडानी पोर्ट,adani ports|ADANIPOWER=अडानी पावर,adani power|ADANIGREEN=अडानी ग्रीन,adani green|DIVISLAB=डिविस लैब,डिवीज लैब,divis lab|DRREDDY=डॉक्टर रेड्डी,डॉ रेड्डी,dr reddy|CIPLA=सिप्ला,cipla|EICHERMOT=आयशर मोटर्स,आयशर,eicher|HEROMOTOCO=हीरो मोटोकॉर्प,हीरो,hero motocorp|BRITANNIA=ब्रिटानिया,britannia|NESTLEIND=नेस्ले,nestle|ULTRACEMCO=अल्ट्राटेक,अल्ट्राटेक सीमेंट,ultratech|GRASIM=ग्रासिम,grasim|INDUSINDBK=इंडसइंड बैंक,इंडसइंड,indusind|BPCL=बीपीसीएल|IOC=आईओसी,इंडियन ऑयल,indian oil|HINDPETRO=एचपीसीएल,hpcl|GAIL=गेल|SAIL=सेल इंडिया,स्टील अथॉरिटी|BEL=बीईएल,भारत इलेक्ट्रॉनिक्स,bharat electronics|HAL=एचएएल,हिंदुस्तान एयरोनॉटिक्स|BHEL=भेल,बीएचईएल|IRCTC=आईआरसीटीसी|IRFC=आईआरएफसी|RVNL=आरवीएनएल|PNB=पीएनबी,पंजाब नेशनल बैंक|BANKBARODA=बैंक ऑफ बड़ौदा,bank of baroda|CANBK=केनरा बैंक,canara bank|YESBANK=यस बैंक,yes bank|IDFCFIRSTB=आईडीएफसी फर्स्ट,आईडीएफसी,idfc first|FEDERALBNK=फेडरल बैंक,federal bank|LICI=एलआईसी,lic|ETERNAL=जोमैटो,ज़ोमैटो,zomato,इटरनल|PAYTM=पेटीएम|NYKAA=नायका|SUZLON=सुजलॉन,suzlon|IDEA=वोडाफोन आइडिया,वोडाफोन,आइडिया,vodafone|DLF=डीएलएफ|TRENT=ट्रेंट,trent|DIXON=डिक्सन,dixon|PIDILITIND=पिडिलाइट,pidilite|HAVELLS=हैवेल्स,havells|DABUR=डाबर|MARICO=मैरिको|BIOCON=बायोकॉन|LUPIN=ल्यूपिन,lupin|AUROPHARMA=अरबिंदो फार्मा,aurobindo pharma|APOLLOHOSP=अपोलो हॉस्पिटल,अपोलो,apollo hospital|TVSMOTOR=टीवीएस मोटर,टीवीएस,tvs|ASHOKLEY=अशोक लेलैंड,अशोक लीलैंड,ashok leyland|MRF=एमआरएफ|JIOFIN=जिओ फाइनेंशियल,जियो फाइनेंशियल,जिओ,जियो,jio financial|BSE=बीएसई|CDSL=सीडीएसएल|MCX=एमसीएक्स|POLYCAB=पॉलीकैब|SIEMENS=सीमेंस|ABB=एबीबी|CUMMINSIND=कमिंस|INDIGO=इंडिगो,indigo|DMART=डी मार्ट,डीमार्ट,dmart|VBL=वरुण बेवरेजेस|SWIGGY=स्विगी|AMBUJACEM=अंबुजा,अंबुजा सीमेंट,अम्बुजा सीमेंट,ambuja|TATAELXSI=टाटा एलेक्सी,tata elxsi|RAYMOND=रेमंड|GODREJPROP=गोदरेज प्रॉपर्टीज,गोदरेज प्रॉपर्टी|WAAREEENER=वारी एनर्जीज,वारी,waaree|PFC=पीएफसी,पावर फाइनेंस|RECLTD=आरईसी,rec""".split("|"):
    s, a = z.split("=")
    for x in a.split(",") + [s.lower()]: ALIAS[x.strip()] = s
ALIAS["dmart"] = ALIAS["डीमार्ट"] = ALIAS["डी मार्ट"] = "DMART"
COM = {"सोना": "GC=F", "सोने": "GC=F", "गोल्ड": "GC=F", "gold": "GC=F", "चांदी": "SI=F", "चाँदी": "SI=F", "सिल्वर": "SI=F", "silver": "SI=F", "कच्चा तेल": "CL=F", "क्रूड ऑयल": "CL=F", "क्रूड": "CL=F", "crude": "CL=F", "नेचुरल गैस": "NG=F", "natural gas": "NG=F"}
NUM = dict(zip("एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस".split(), range(1, 21))) | {"पाँच": 5, "छः": 6, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90}
MUL = {"सौ": 100, "हजार": 1000, "लाख": 100000}
def norm(t):
    t = unicodedata.normalize("NFD", t.lower()).replace("\u093c", ""); t = unicodedata.normalize("NFC", t).replace("?", " ? ").translate(str.maketrans("०१२३४५६७८९", "0123456789")); t = re.sub(r"(?<=\d),(?=\d)", "", t); t = re.sub(r"[।!,;:\"'()\u200c\u200d]", " ", t); return re.sub(r"\s+", " ", re.sub(r"\.(?!\d)", " ", t)).strip()
ALIAS = {norm(k): v for k, v in ALIAS.items()}; COM = {norm(k): v for k, v in COM.items()}; NUM = {norm(k): v for k, v in NUM.items()}; MUL = {norm(k): v for k, v in MUL.items()}
_D = {**dict.fromkeys("कख", "k"), **dict.fromkeys("गघ", "g"), **dict.fromkeys("चछ", "c"), **dict.fromkeys("जझ", "j"), **dict.fromkeys("टठतथ", "t"), **dict.fromkeys("डढदध", "d"), **dict.fromkeys("नणङञंँम", "n"), "प": "p", "फ": "f", **dict.fromkeys("बभ", "b"), "र": "r", "ल": "l", "ळ": "l", "व": "v", **dict.fromkeys("शषस", "s")}
def bones(t):
    """The consonants of a name, so that रिलायंस and Reliance meet: rlns."""
    o = []
    for w in norm(t).split():
        if re.search("[\u0900-\u097f]", w): b = "".join(_D.get(c, "") for c in re.sub(r"([क-ह])्\1", r"\1", w))
        else:
            w = re.sub(r"([a-z])\1", r"\1", re.sub(r"[^a-z]", "", w)); w = re.sub(r"g(?=[eiy])", "j", w)
            for a, c in (("tion", "sn"), ("ph", "f"), ("sh", "s"), ("ch", "C"), ("ck", "k"), ("x", "ks"), ("q", "k"), ("w", "v"), ("z", "j")): w = w.replace(a, c)
            w = re.sub(r"c(?=[eiy])", "s", w).replace("c", "k").replace("C", "c").replace("m", "n"); b = re.sub(r"[aeiouyh]", "", w)
        o.append(b)
    return [x for x in o if x]
POP = set(ALIAS.values()); BONES = {s: bones(n) for s, n in NAMES.items()}
STOP = set(norm("शेयर शेयरों को का की के में से पर है हैं हूं हो था थी दो लो ले कर करो करें करना कीजिए दीजिए लीजिए दे देना लेना जल्दी अभी तुरंत मेरे मेरा मेरी मेरी मुझे भाई जी प्लीज ऐप सुनो खरीद खरीदो खरीदना खरीदें खरीदिए बेच बेचो बेचना बेचें बंद भाव दाम रेट कैसा कैसी कितना कितने क्या बताओ बताइए बता दिखाओ वाला वाली सौदा सौदे ट्रेड ऑर्डर लगाओ लगा रुपये रुपए लॉट स्टॉप लॉस stop loss buy sell share shares price please the of के लिए निकलो निकल जाओ exit एग्जिट पोजीशन स्टॉक stock करके डालो ना नहीं मत और भी एक चाल राय हाल विश्लेषण analysis ऊपर नीचे").split())
def rest(t): return [w for w in t.split() if w not in STOP and w not in NUM and w not in MUL and not re.fullmatch(r"[\d.]+", w)]
def find(t, known=None):
    """(symbol, []) when the name is certain, else (None, up to four guesses)."""
    pad = f" {t} "; hit = sorted((a for a in ALIAS if f" {a} " in pad), key=len, reverse=True)
    if hit:
        s = ALIAS[hit[0]]; left = [w for w in rest(t) if w not in hit[0].split()]
        if not left or not any(f" {hit[0]} {w} " in pad for w in left[:1]): return s, []
    W = rest(t)
    if not W: return None, []
    for w in W:
        if w.upper() in NAMES: return w.upper(), []
    j = "".join(W).upper()
    if j in NAMES: return j, []
    b = bones(" ".join(W))
    if not b or len("".join(b)) < 2: return (ALIAS[hit[0]], []) if hit else (None, [])
    key = "".join(b); L = []
    for s, z in BONES.items():
        if not z: continue
        c = max(difflib.SequenceMatcher(None, key, "".join(z[:k])).ratio() for k in {min(len(b), len(z)), min(len(b) + 1, len(z))}) if z[0][:1] == key[:1] or z[0][:1] in "aeiou" else 0
        if known and s in known: c += .08
        if c >= .72: L.append((c, s))
    L.sort(key=lambda x: (-x[0], x[1] not in POP, len(BONES[x[1]]), x[1])); ex = [s for c, s in L if "".join(BONES[s][:len(b)]) == key]
    if len(ex) == 1 and len(key) >= 4: return ex[0], []
    if not ex and L and L[0][0] >= .92 and (len(L) == 1 or L[0][0] - L[1][0] >= .1) and len(key) >= 5: return L[0][1], []
    G = ([ALIAS[hit[0]]] if hit else []) + ex + [s for _, s in L]; return None, list(dict.fromkeys(G))[:4]
def numbers(t):
    """Numbers with the word that follows each: (value, next word)."""
    W = t.split(); out = []; i = 0
    while i < len(W):
        v = float(W[i]) if re.fullmatch(r"\d+(\.\d+)?", W[i]) else NUM.get(W[i])
        if v is None and W[i] in MUL: v = 1
        elif v is None: i += 1; continue
        else: i += 1
        while i < len(W) and W[i] in MUL: v *= MUL[W[i]]; i += 1
        out.append((v, W[i] if i < len(W) else ""))
    return out
has = lambda t, *w: any(re.search(r"(?<!\S)" + re.escape(norm(x)), t) for x in w)
word = lambda t, *w: any(f" {norm(x)} " in f" {t} " for x in w)
def lakh(x):
    a = f"{abs(x):.0f}"; h, t = a[:-3], a[-3:]; return (re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", h) + "," if h else "") + t
rs = lambda x: lakh(x) + " रुपये"
BUY = r"खरीदो|खरीदें|खरीदिए|खरीदना है|खरीद (लो|दो|कर|ले|डालो|लीजिए|करो)|खरीदले|ले लो|लेलो|(?<!\S)buy(?!\S)|बाय कर|(ट्रेड|ऑर्डर|सौदा|पोजीशन) (लो|लगाओ|लगा दो|ले लो|बनाओ)"
SELL = r"बेचो|बेचें|बेचिए|बेच (दो|डालो|दे|दीजिए|कर|लो)|बेचना है|निकलो|निकल जाओ|निकाल दो|एग्जिट|(?<!\S)exit(?!\S)|(?<!\S)sell(?!\S)|सेल कर|काट दो|काटो|बंद (कर|करो|करें|कीजिए)"
ASKS = ("क्या", "क्यों", "कब", "कौन", "कैसा", "कैसी", "कितन", "चाहिए", "या नहीं", "सकते", "सकता", "ठीक रहेगा", "should", "why", "what")
HELP = [("शेयरों की सूची", [("सबसे ऊपर कौन से शेयर हैं", "आज सबसे ज़्यादा चढ़े"), ("सबसे नीचे कौन से शेयर हैं", "आज सबसे ज़्यादा गिरे"), ("ऑल टाइम हाई पर कौन से शेयर हैं", "अपने सबसे ऊँचे भाव पर"), ("ऑल टाइम लो पर कौन से शेयर हैं", "अपने सबसे निचले भाव पर"), ("टॉप 100 शेयर दिखाओ", "Nifty 100"), ("लार्ज कैप के मल्टीबैगर दिखाओ", "3 गुना हो चुके"), ("मिड कैप के मल्टीबैगर दिखाओ", "3 गुना हो चुके"), ("स्मॉल कैप के मल्टीबैगर दिखाओ", "3 गुना हो चुके"), ("मल्टीबैगर बनने की दौड़ में कौन से शेयर हैं", "गारंटी नहीं"), ("यूनिकॉर्न शेयर दिखाओ", "listed स्टार्टअप"), ("सबसे अच्छी ग्रोथ वाले शेयर बताओ", "बीते 2 साल और आगे")]),
    ("ऊपर और नीचे, दोनों तरफ़", [("कॉल साइड के शेयर दिखाओ", "ऊपर जाने वाले"), ("पुट साइड के शेयर दिखाओ", "नीचे जाने वाले"), ("निफ्टी का पुट लो", "हेज के साथ"), ("सेंसेक्स का कॉल लो", "हेज के साथ"), ("… का पुट लो", "कोई भी F&O शेयर"), ("मुझसे पहले पूछो", "हाँ पर ही सौदा"), ("निफ्टी के पुट का जोखिम दिखाओ", "सौदे से पहले पूरा हिसाब")]),
    ("एजेंटों को आदेश", [("एजेंट दिन में सिर्फ़ 1 सौदा लें", "नियम बनेगा और पुराने भाव पर जाँचेगा"), ("एजेंट ऑप्शन सेलिंग बंद करो", "या चालू करो"), ("एजेंटों को 20 दिन की ट्रेनिंग दो", "रोज़ की प्रगति दिखेगी"), ("एजेंट के नियम हटाओ", "शुरू वाले नियम")]),
    ("बाज़ार", [("बाज़ार कैसा है", "दिशा और हालत"), ("आज के मौके बताओ", "ऐप की जाँच में आगे")]),
    ("मेरा खाता", [("आज का हिसाब बताओ", "फ़ायदा, नुकसान, पूँजी"), ("क्या चल रहा है", "खुले सौदे"), ("आज ट्रेड क्यों नहीं लिया", "वजह"), ("ऑप्शन का हाल बताओ", "NIFTY का सौदा")]),
    ("किसी भी शेयर के लिए", [("… कैसा है", "शेयर की हालत"), ("… ख़रीदो", "नकली पैसे से"), ("… के 10 शेयर ख़रीदो", "मात्रा के साथ"), ("… बेच दो", "सौदा बंद"), ("… मत ख़रीदो", "आज के लिए छोड़ना")]),
    ("ऐप को चलाना", [("नई ख़रीद रोक दो", "नई एंट्री बंद"), ("फिर से चालू करो", "नई एंट्री चालू"), ("सब सौदे बंद करो", "पहले हाँ पूछेगा")])]
TOOL = dict(court="सबूत अदालत राय", lead="लीडिंग leading", move="फुल मूव चरण", breadth="ब्रेडथ breadth", vol="वोलैटिलिटी volatility", iv="आईवी", dealer="गामा gamma डीलर", world="दुनिया अमेरिका विदेश ग्लोबल global", capital="सेक्टर एफआईआई fii डीआईआई पैसा कहां", false="फेक नकली ब्रेकआउट", scan="स्कैनर scanner", who="खिलाड़ी", season="सीजन", port="वीएआर", twin="डिजिटल ट्विन twin", attack="हमला", agents="रिपोर्ट कार्ड", journal="जर्नल journal", conf="दायरा", path="अनुमान")
class Voice:
    def __init__(self, E): self.E = E; self.ask = None; self.done = {}; self.lock = threading.Lock()
    def run(self, text, cid=""):
        """One order. The same id twice gives the first answer again, so a repeated message cannot buy twice."""
        with self.lock: return self._run(text, cid)
    def _run(self, text, cid):
        if cid and cid in self.done: return self.done[cid]
        t = str(text)[:300].strip(); r = self.act(t) if t.startswith("#") else self.hear(norm(t)); r = dict(heard=t if not t.startswith("#") else "", **r)
        if r.pop("log", None): self.E.s.log("owner", f"आवाज़ या लिखा आदेश: {t[:80]} → {r['say'][:160]}")
        if cid: self.done[cid] = r; self.done = dict(list(self.done.items())[-60:])
        return r
    def opts(self, say, *o): self.ask = (time.time(), o[0][1]) if len(o) and o[-1][1] == "#no" and len(o) == 2 else None; return dict(say=say, opts=[dict(t=a, c=b) for a, b in o])
    def which(self, G, code): return self.opts("किस कंपनी की बात है? नीचे से चुनें।" if G else "कंपनी का नाम समझ नहीं आया। पूरा नाम बोलें या लिखें।", *[(f"{s}: {NAMES[s][:26]}", code.replace("SYM", s)) for s in G], *([("इनमें से कोई नहीं", "#no")] if len(G) != 1 else [("नहीं", "#no")])) if G else dict(say="कंपनी का नाम समझ नहीं आया। पूरा नाम बोलें या लिखें।")
    @staticmethod
    def name(s):
        from both import IDX
        return IDX[s][0] if s in IDX else D.COM[s][0] if s in D.COM else NAMES.get(s, s)
    def side(self, t, com):
        """CALL or PUT on any F&O name, index or MCX: ("NIFTY", -1), or None when the words are not about that."""
        d = 1 if re.search(r"(?<!\S)(कॉल|काल|call|ce|सीई)(?!\S)", t) else -1 if re.search(r"(?<!\S)(पुट|put|pe|पीई|शॉर्ट|short)(?!\S)", t) else 0
        if not d: return None
        ix = next((k for w, k in (("बैंक निफ्टी|bank ?nifty", "BANKNIFTY"), ("फिन ?निफ्टी|fin ?nifty", "FINNIFTY"), ("मिडकैप निफ्टी|मिड ?कैप|midcap", "MIDCPNIFTY"), ("नेक्स्ट 50|नेक्स्ट फिफ्टी|next 50", "NIFTYNXT50"), ("सेंसेक्स|sensex", "SENSEX"), ("बैंकेक्स|bankex", "BANKEX"), ("निफ्टी|nifty", "NIFTY")) if re.search(w, t)), None); z = re.sub(r"(?<!\S)(कॉल|काल|call|ce|सीई|पुट|put|pe|पीई|शॉर्ट|short|साइड|side|हेज|hedge|ऑप्शन|option)(?!\S)", " ", t); return ix or com, d, " ".join(z.split())
    def mine(self): return {p["sym"]: p for p in self.E.s.pos("MAIN", "OPENING") + self.E.s.pos("MAIN", "OPEN")}
    # ---------- understanding ----------
    def hear(self, t):
        E = self.E; q = "?" in t or has(t, *ASKS); no = bool(re.search(r"(?<!\S)(मत|ना|don't|not)(?!\S)|नहीं (खरीद|बेच|लेना)", t)); buy, sell = re.search(BUY, t), re.search(SELL, t); every = word(t, "सब", "सब कुछ", "सारे", "सारी", "सभी", "पूरे", "all")
        if not t: return dict(say="कुछ सुनाई नहीं दिया। दोबारा बोलें।")
        if re.fullmatch(r"(हां|हाँ|हा|yes|ok|ओके|ठीक है|कर दो|हां कर दो|हाँ कर दो|हां जी|जी)", t):
            pn = E.pending()
            if not self.ask and len(pn) == 1: return self.act(f"#ans:{pn[0]['id']}:1")
            a = self.ask; self.ask = None; return self.act(a[1]) if a and time.time() - a[0] < 60 else dict(say="अभी मैंने कुछ पूछा नहीं था। आदेश बोलें, जैसे: आज का हिसाब बताओ।")
        if re.fullmatch(r"(नहीं|नही|no|रहने दो|कैंसिल|cancel|मत करो|छोड़ो|छोडो)", t): 
            pn = E.pending()
            return self.act(f"#ans:{pn[0]['id']}:0") if not self.ask and len(pn) == 1 else self.act("#no")
        self.ask = None
        if has(t, "इंजन", "engine") and not has(t, "मुख्य"): return E.i50.hear(t)
        if (has(t, "असली पैस", "असली ट्रेड", "लाइव ट्रेड") or word(t, "रियल", "real", "मोड")) : return dict(say="यह ऐप अभी सिर्फ़ नकली पैसे से चलता है और किसी ब्रोकर से जुड़ा नहीं है। असली ट्रेडिंग जुड़ने पर हर सौदे से पहले आपकी हाँ ज़रूरी होगी।")
        if (buy or sell or has(t, "खरीद", "बेच")) and word(t, "अगर", "यदि", "जब", "तब", "कल", "परसों", "बाद में", "तक", "if", "when", "tomorrow"): return dict(say="शर्त वाला या बाद का आदेश मैं अभी नहीं ले सकता, इसलिए कुछ नहीं किया। जब लेना हो तब शेयर का नाम और ख़रीदो बोलें।")
        if not q and has(t, "एजेंट", "ट्रेनिंग", "शिकारी", "ऑप्शन सेलिंग", "ऑप्शन बाइंग"):
            z = E.train.hear(t)
            if z and not (z.get("say", "").startswith("समझ गया। सब एजेंट: नए सौदे")): return z
        if has(t, "एजेंट") and not q:
            if re.search(r"चालू|शुरू|start", t): E.s.set("arena_off", False); return dict(say="एजेंटों के नए सौदे चालू हैं।", log=1)
            if no or re.search(r"बंद|रोक|stop", t): E.s.set("arena_off", True); return dict(say="एजेंटों के नए सौदे रोक दिए। उनके खुले सौदों की रखवाली चलती रहेगी।", log=1)
        if every and sell and not no and not q: return self.opts(f"मुख्य खाते के {len(self.mine()) + len(E.s.pos('OPT', 'OPEN'))} सौदे बाज़ार भाव पर बंद करूँ और नई ख़रीद रोक दूँ?", ("हाँ, सब बंद करो", "#closeall"), ("नहीं", "#no"))
        if not q and not no and (re.search(r"(फिर|दोबारा|वापस)( से)? (चालू|शुरू)|(ट्रेडिंग|एंट्री|खरीद|खरीदारी|ऑटो|काम|ट्रेड|नई एंट्री) (फिर से |को )?(चालू|शुरू|start)", t) or re.fullmatch(r"(चालू|शुरू) (करो|कर दो|हो जाओ)|start|resume", t)): E.setc(paused=False, emergency=False); return dict(say="नई ख़रीद फिर चालू है। शर्त पूरी होते ही ऐप खुद सौदा लेगा और आपको बताएगा।", log=1)
        lvl = re.search(r"स्टॉप|(?<!\S)stop(?!\S)", t); N = numbers(t)
        if lvl and N and not q: return self.level(t, max(v for v, _ in N))
        generic = not rest(re.sub(r"(?<!\S)(नई|नए|नया|एंट्री|ट्रेडिंग|खरीदारी|रोक\S*|रुक\S*|स्टॉप|ऑटो|सारी|सब|entry|trading|pause)(?!\S)", " ", t))
        if not q and generic and (re.search(r"रोक|रुको|रुक जा|(?<!\S)pause|(?<!\S)stop(?!\S)", t) or no and has(t, "खरीद", "ट्रेड", "सौदा") or re.search(r"(ट्रेडिंग|एंट्री|खरीद|खरीदारी|खरीदना|ट्रेड लेना|सौदे लेना) (को )?बंद", t)): E.setc(paused=True); return dict(say="नई ख़रीद रोक दी। खुले सौदों की रखवाली और stop चलते रहेंगे। एजेंटों के लिए अलग से बोलें: एजेंट बंद करो।", log=1)
        com = next((y for a, y in COM.items() if f" {a} " in f" {t} "), None); z = self.side(t, com)
        if re.search(r"(पहले|मुझसे|बिना|हर सौदे).*पूछ", t) and not q: v = not (no or has(t, "बिना")); E.setc(ask_first=v); return dict(say="अब हर सौदे से पहले आपसे पूछूँगा और हाँ मिलने पर ही लूँगा।" if v else "अब Paper में सौदा तुरंत लूँगा और साथ में बताऊँगा।", log=1)
        if z and has(t, "जोखिम", "रिस्क", "रिवॉर्ड", "रिवार्ड", "ब्रेक", "हिसाब", "जांच", "अधिकतम", "मैक्सिमम"):
            s, G = (z[0], []) if z[0] else find(re.sub(r"(?<!\S)(जोखिम|रिस्क|रिवॉर्ड|रिवार्ड|ब्रेक ?ईवन|हिसाब|जांच\S*|अधिकतम|मैक्सिमम|फायदा|नुकसान)(?!\S)", " ", z[2]))
            return self.act(f"#pre:{s}:{z[1]}") if s else self.which(G, f"#pre:SYM:{z[1]}")
        if z and not q and not no and not has(t, "कौन", "बताओ", "दिखाओ") and (buy or has(t, "लगाओ", "बनाओ", "ले लो", "लो")):
            s, G = (z[0], []) if z[0] else find(z[2])
            return self.act(f"#side:{s}:{z[1]}") if s else self.which(G, f"#side:SYM:{z[1]}")
        if z and (q or has(t, "कौन", "बताओ", "दिखाओ", "शेयर")) and not z[0]: return self.sides(z[1])
        if (buy or sell) and has(t, "निफ्टी", "nifty", "बैंक निफ्टी", "ऑप्शन", "कॉल", "पुट") and not q: return dict(say="NIFTY और option के सौदे ऐप सिर्फ़ अपने हेज वाले जाँचे हुए नियम से लेता है, आवाज़ से नहीं। अभी का हाल: " + self.option())
        if no and (buy or sell or has(t, "खरीद", "बेच")) and not q:
            if re.search(SELL, t) or has(t, "बेच"): return dict(say="ठीक है, मैंने कुछ नहीं बेचा। पर stop लगने या ट्रेंड टूटने पर ऐप अपने नियम से निकलेगा।")
            s, G = find(t)
            return self.act("#skip:" + s) if s else self.which(G, "#skip:SYM")
        if sell and not q:
            m = self.mine()
            if com: return self.act("#sell:" + com)
            s, G = find(t, m); G = [x for x in G if x in m] or G
            if not s and not rest(t) and len(m) == 1: s = next(iter(m)); return self.opts(f"{m[s]['label']} बंद करूँ?", ("हाँ, बेच दो", "#sell:" + s), ("नहीं", "#no"))
            return self.act("#sell:" + s) if s else self.which(G, "#sell:SYM")
        if buy and not q:
            if com: return self.act(f"#buy:{com}:0")
            money = next((v for v, w in N if w.startswith(("रुप", "₹", "rs", "का", "के"))), 0) if has(t, "रुप", "rupee") else 0; k = next((v for v, w in N if w.startswith((norm("शेयर"), "share", "नग", "क्वांटिटी"))), N[0][0] if len(N) == 1 and not money and re.search(r"\d", t) else 0); s, G = find(t); c = f"#buy:SYM:{int(k)}:{int(money)}"
            return self.act(c.replace("SYM", s)) if s else self.which(G, c) if G or rest(t) else dict(say="कौन सा शेयर? शेयर का नाम और फिर ख़रीदो बोलें।")
        return self.info(t, com)
    # ---------- acts ----------
    def act(self, c):
        E = self.E; P = c[1:].split(":"); self.ask = None
        if P[0] == "no": return dict(say="ठीक है, कुछ नहीं किया।")
        if P[0] == "closeall": E.setc(emergency=True, paused=True); return dict(say="सब सौदे बंद करने का आदेश दे दिया और नई ख़रीद रोक दी।" + ("" if D.nse_open() else " बाज़ार बंद है, इसलिए खुलते ही बिकेंगे।") + " फिर शुरू करने के लिए बोलें: फिर से चालू करो।", log=1)
        s = P[1] if len(P) > 1 else ""; com = s in D.COM
        if P[0] == "pre":
            from assess import short
            try: v = E.pre.view(s, int(P[2]))
            except Exception as e: return dict(say=f"{self.name(s)} का हिसाब अभी नहीं बना, भाव नहीं मिला।")
            a = next((x for x in v["rows"] if x["take"]), None); return dict(say=f"{v['n']}: " + (f"{a['n']}। " + (f"stop पर नुकसान लगभग {a['ml']:,} रुपये, फ़ायदे की सीमा नहीं" if a.get("gap") else short(a)) + "।" if a else f"लेने लायक सौदा नहीं है। {v['bad'] or ''}"), pre=s, pd=int(P[2]))
        if P[0] == "train": return E.train.hear(c.split(":", 1)[1], True)
        if P[0] == "trainundo": return dict(say=E.train.undo(), go="control")
        if P[0] == "ans": return dict(say=E.answer(P[1], P[2] == "1"), go="both", log=1)
        if P[0] == "side": ok, w = E.both.order(s, int(P[2])); return dict(pre=None if ok else s, say=w if ok else f"{self.name(s)} का {'CALL' if P[2] == '1' else 'PUT'} नहीं लिया: {w}।", go="both", log=1)
        if not com and s not in NAMES: return dict(say="यह शेयर NSE की सूची में नहीं मिला।")
        if P[0] == "info": return dict(say=self.share(s), pre=s)
        if P[0] == "skip":
            with E.lock: k = f"in:{D.now().date().isoformat()}:{s}"; E.s.get(k) or E.s.set(k, -1)
            return dict(say=f"ठीक है, मुख्य खाता आज {s} नहीं ख़रीदेगा। एजेंट अपने अलग नकली खातों में फ़ैसला खुद लेते हैं।", log=1)
        if P[0] == "sell":
            with E.lock:
                p = self.mine().get(s); A = [x for x in E.s.pos("ARENA", "OPEN") if x["sym"] == s]
                if p: p["flag"] = 6; E.s.put(p); return dict(say=f"{p['label']} बेचने का आदेश दे दिया।" + ("" if (D.mcx_open() if com else D.nse_open()) else " बाज़ार बंद है, खुलते ही बिकेगा।"), log=1)
            return dict(say=f"मुख्य खाते में {D.COM[s][0] if com else s} का कोई सौदा खुला नहीं है।" + (f" {len(A)} एजेंटों के पास है; वे अपने नियम से निकलेंगे।" if A else ""))
        if P[0] == "buy": return self.buy(s, com, int(float(P[2])) if len(P) > 2 else 0, int(float(P[3])) if len(P) > 3 else 0)
        return dict(say="यह आदेश समझ नहीं आया।")
    def buy(self, s, com, k, money):
        E = self.E; n = D.now(); nm = D.COM[s][0] if com else s
        if not (D.mcx_open(n) if com else D.nse_open(n)): return dict(say=f"अभी बाज़ार बंद है, इसलिए {nm} नहीं ख़रीदा। " + ("कमोडिटी सुबह 9 बजे से रात तक चलती है।" if com else "NSE 9:15 से 3:30 तक खुलता है, तब बोलें।"))
        if s == "NG=F": return dict(say="Natural Gas की रणनीति टेस्ट में फ़ेल हुई थी, इसलिए ऐप इसे नहीं ख़रीदता।")
        E.Q.pull(["INR=X", s] if com else [s + ".NS"])
        with E.lock:
            if s in self.mine(): return dict(say=f"{nm} पहले से मुख्य खाते में है। एक शेयर में दोबारा नहीं जोड़ता।")
            q, bad = E.Q.get("COM" if com else "EQ", s, 1500 if com else 600)
            if not q: return dict(say=f"{nm} का भाव नहीं मिला, इसलिए सौदा नहीं लिया। थोड़ी देर बाद बोलें।")
            key = f"voice:{n:%Y-%m-%d:%H%M%S}:{s}"
            if com:
                c = E.comf.get(s)
                if not c: return dict(say=f"{nm} का इतिहास अभी आ रहा है।")
                f = c[1]; i = len(f["c"]) - 1; _, _, unit, lot, cost, mar, ct = D.COM[s]; a = float(f["atr"][i]); px = q["p"] * 1.0005; t = dict(mkt="COM", sym=s, side=1, entry=px, stop=RK.cap_stop(px, float(Q.first_stop(f, i, px, 1, 2., 4.))), cost=cost, lot=lot, margin=mar, unit=unit.split("/")[1], atrp=a / px, bad=bad, sector="Commodity", corr=lambda p: .75 if p["mkt"] == "COM" else 0)
            else:
                f = E.S["feats"].get(s) if E.S else None
                if f is None: return dict(say=f"{s} का कारोबार बहुत कम है या इतिहास पूरा नहीं है, इसलिए नहीं ख़रीदा।")
                px = q["p"] * 1.001; a = float(f["atr"][-1]); t = dict(mkt="EQ", sym=s, side=1, entry=px, stop=RK.cap_stop(px, float(Q.first_stop(f, len(f["c"]) - 1, px))), cost=.0036, fixed=16., turn=float((f["c"][-60:] * f["v"][-60:]).mean()), atrp=a / px, bad=bad, event=E.event(s), sector=SEC.get(s), corr=E.corr(s))
            t["want"] = k or (max(1, int(money / px)) if money else 0); ok = E.submit(key, t, s, "owner", "आपका आदेश", None, [], a, nm)
            if not ok: d = next((x for x in E.s.get("dec") or [] if x["key"] == key), {}); return dict(say=f"{nm} नहीं ख़रीदा। {d.get('why', 'जोखिम की जाँच पास नहीं हुई')}।", log=1)
            p = E.s.pos("MAIN", "OPENING")[-1]; w = f" आपने {rs(money) if money and not k else f"{t['want']:,}"} कहा था; जोखिम सीमा में इतना ही आता है।" if t["want"] and p["qty"] < t["want"] else ""; tr = "" if com or f["c"][-1] > f["e50"][-1] else " ध्यान दें, यह शेयर अभी अपने 50 दिन के औसत से नीचे है।"
            return dict(say=f"{nm} ख़रीदने का order लगा दिया: {f"{p['qty'] / t['lot']:g} लॉट" if com else f"{p['qty']:g} शेयर"}, लगभग {px:,.1f} पर, stop {p['stop']:,.1f}। सबसे ज़्यादा तय नुकसान {rs(p['risk'])}। नकली पैसा।{w}{tr}", log=1)
    def level(self, t, v):
        m = self.mine(); com = next((y for a, y in COM.items() if f" {a} " in f" {t} "), None); s, G = (com, []) if com else find(t, m)
        if not s and len(G := [x for x in G if x in m]) == 1: s = G[0]
        if s not in m: return dict(say="मुख्य खाते में वह सौदा नहीं मिला जिसका stop बदलना है। शेयर का नाम, का स्टॉप, और नया भाव बोलें।")
        with self.E.lock:
            p = self.mine()[s]; mk = p.get("mark", p["entry"])
            if v <= p["stop"]: return dict(say=f"stop नीचे नहीं किया जा सकता। अभी {p['stop']:,.1f} है, आपने {v:,.1f} कहा। stop सिर्फ़ ऊपर जाता है।")
            if v >= mk: return dict(say=f"{v:,.1f} अभी के भाव {mk:,.1f} से ऊपर है, इससे सौदा तुरंत कट जाएगा। निकलना हो तो बोलें: {p['label']} बेच दो।")
            o = p["stop"]; p["stop"] = float(v); p["log"].append([time.time(), "आपने stop ऊपर किया", p["stop"]]); self.E.s.put(p)
        return dict(say=f"{p['label']} का stop {o:,.1f} से {v:,.1f} कर दिया।", log=1)
    # ---------- answers ----------
    def option(self):
        O = self.E.s.pos("OPT", "OPEN"); return f"{len(O)} हेज वाला सौदा खुला है, {'फ़ायदा' if O[0]['pnl'] >= 0 else 'नुकसान'} {rs(O[0]['pnl'])}।" if O else "कोई option सौदा खुला नहीं है। ऐप सिर्फ़ expiry के दिन, शर्त पूरी होने पर हेज के साथ लेता है।"
    def share(self, s):
        E = self.E
        if D.nse_open(): E.Q.pull([s + ".NS"])
        q, bad = E.Q.get("EQ", s); f = E.S["feats"].get(s) if E.S else None
        if f is None: return f"{s} का पूरा हिसाब मेरे पास नहीं है, शायद कारोबार कम है।" + (f" भाव {q['p']:,.1f}।" if q else "")
        c = q["p"] if q and not bad else float(f["c"][-1]); up = [n for n, k in ((20, "e20"), (50, "e50"), (200, "e200")) if c > f[k][-1]]; j = E.H.names.index(s); r = float(E.S["RS"][j, -1]); m = self.mine().get(s); A = [E.arena.R[p["agent"]]["n"] for p in E.s.pos("ARENA", "OPEN") if p["sym"] == s]; ev = E.event(s); pl = next((x for x in (E.s.get("plan") or {}).get("rows", []) if x["s"] == s), None)
        return f"{s}: भाव {c:,.1f}" + (f", आज {100 * (c / q['prev'] - 1):+.1f}%" if q and q.get("prev") else "") + "। " + ("20, 50 और 200 दिन के औसत से ऊपर, ट्रेंड मज़बूत।" if len(up) == 3 else "तीनों बड़े औसत से नीचे, ट्रेंड कमज़ोर।" if not up else f"{' और '.join(map(str, up))} दिन के औसत से ऊपर, बाकी से नीचे।") + (f" ताक़त में {r * 100:.0f}% शेयरों से आगे।" if r == r else "") + (f" ऐप का score {pl['score'] * 100:.1f}, {'पास' if pl['pass'] else 'ज़रूरी से कम'}।" if pl else " आज ऐप की कोई रणनीति इसमें संकेत नहीं दे रही।") + (f" {ev}।" if ev else "") + (" मुख्य खाते में यह सौदा खुला है।" if m else "") + (f" {len(A)} एजेंटों के पास है।" if A else "")
    def sides(self, d):
        """Names whose condition now calls for a CALL or a PUT."""
        X = [(r, c) for r in self.E.both.X for c in r.get("C", [])[:1] if c["d"] == d and c["st"] != "दायरा"]; X.sort(key=lambda x: (x[1]["g"] != "g", not x[0].get("new"), -abs(x[0]["c"]))); w = "CALL" if d > 0 else "PUT"
        if not X: return dict(say=f"अभी किसी में {w} का setup नहीं बन रहा।", go="both")
        return dict(say=f"{len(X)} में {w} की हालत बनी है: " + ", ".join(r["n"] for r, _ in X[:4]) + "। ऐप इनमें से सिर्फ़ वही लेगा जिनमें हेज के साथ 1:2 मिले।", lists=[dict(h=f"{w} setup", rows=[dict(s=r["s"], n=r["n"], p=r["p"], c=r["c"], t=c["st"]) for r, c in X[:10]])], go="both")
    def growth(self):
        G = self.E.lists.growth(); Z = G["odds"]["rule"]
        if not G["next"]: return dict(say="ग्रोथ स्कैन के लिए पुराने भाव उतर रहे हैं। दो-तीन मिनट बाद पूछें।", go="growth")
        row = lambda r, t: dict(s=r["s"], n=r["n"], p=r["p"], c=r["c"], t=t); return dict(say="अभी तेज़ी वाले चुने हुए नाम: " + ", ".join(r["n"] for r in G["next"][:5]) + f"। पहले ऐसे चुने 100 शेयरों में {Z['dbl']:.0f} एक साल में दुगुने हुए और {Z['bad']:.0f} शेयर 30% या ज़्यादा गिरे। गारंटी नहीं है।", lists=[dict(h="आगे के लिए चुने हुए", rows=[row(r, f"1 साल में {r['g1']:+.0f}%") for r in G["next"]]), dict(h="2 साल में सबसे ज़्यादा बढ़े", rows=[row(r, f"2 साल में {r['g2']:+.0f}%") for r in G["best"][:10]])], go="growth")
    def listed(self, t):
        """Large, mid, small cap, unicorn, multibagger, all-time high and low: the same lists as the screen."""
        u = "L" if has(t, "लार्ज", "large", "बडे शेयर", "बडी कंपनि") or re.search(r"(टॉप|top) (100|सौ|हंड्रेड)|nifty 100|निफ्टी 100", t) else "M" if re.search(r"मिड ?कैप|mid ?cap", t) else "S" if re.search(r"स्मॉल ?कैप|स्माल ?कैप|small ?cap", t) else "U" if has(t, "यूनिकॉर्न", "यूनिकार्न", "unicorn") else ""
        m = bool(re.search(r"मल्टी ?बै[गक]र|मल्टी ?बेगर|multi ?bagger", t)); g = "" if not m else "race" if has(t, "दौड", "बनने", "होने", "बनेंगे", "बनेगा", "भविष्य", "next") else "mb"; at = bool(re.search(r"ऑल ?टाइम|आल ?टाइम|all ?time|लाइफ ?टाइम", t)); o = "atl" if at and re.search(r"(?<!\S)(लो|low|नीचे|निचले)(?!\S)", t) else "ath" if at else "dn" if has(t, "नीचे", "गिर") else "up"
        if not (u or m or at): return None
        R = self.E.lists.pick(u, g, "g" if g == "mb" and o == "up" else o); U = {"L": "टॉप 100", "M": "मिड कैप", "S": "स्मॉल कैप", "U": "यूनिकॉर्न", "": ""}[u]; h = " ".join(x for x in (U, {"mb": "मल्टीबैगर बन चुके", "race": "बनने की दौड़ में", "": ""}[g], {"ath": "ऑल टाइम हाई के पास", "atl": "ऑल टाइम लो के पास", "dn": "सबसे नीचे", "up": "" if g == "mb" else "सबसे ऊपर"}[o]) if x); from lists import ODDS as Z
        w = f" ऐसे शेयरों में 100 में से {Z['ath']['newhi']:.0f} ने अगले 3 महीने में नया हाई बनाया, पर फ़ायदे में सिर्फ़ {Z['ath']['up3']:.0f} रहे।" if o == "ath" else f" ऐसे शेयरों में 100 में से {Z['atl']['newlo']:.0f} अगले 3 महीने में और नीचे गए।" if o == "atl" else f" पहले ऐसे 100 में से {Z['race']['dbl']:.0f} शेयर एक साल में दुगुने हुए और {Z['race']['half']:.0f} शेयर 30% या ज़्यादा गिरे। गारंटी नहीं।" if g == "race" else " यह बीता हुआ नतीजा है, आगे की गारंटी नहीं।" if g == "mb" else ""
        if not R: return dict(say=f"{h}: अभी कोई शेयर नहीं मिला। पुराने भाव उतर रहे हों तो दो-तीन मिनट बाद पूछें।", go="stocks", sel=dict(u=u, g=g, o=o))
        return dict(say=f"{h}: " + ", ".join(r["n"] for r in R[:3]) + "।" + w, lists=[dict(h=h, rows=[dict(s=r["s"], n=r["n"], p=r["p"], c=r["c"], t=f"3 साल में {r['g']} गुना" if g == "mb" and r["y"] >= 3 else f"{r['y']} साल में {r['g']} गुना" if g == "mb" else f"हाई ₹{r['hi']:,.0f}, {abs(r['dh'])}% नीचे" if o == "ath" else f"लो ₹{r['lo']:,.0f}, {r['dl']}% ऊपर" if o == "atl" else "") for r in R])], go="stocks", sel=dict(u=u, g=g, o=o))
    def movers(self, up, dn, n=10):
        """Today's biggest rises and falls among the shares that trade well; the last closed day when today's prices are not there."""
        E = self.E; A = E.arena; F = (E.S or {}).get("feats") or {}; now = time.time(); L = [(q["p"] / q["prev"] - 1, s, q["p"]) for s, q in list(A.q.items()) if s in F and q.get("prev") and now - q["at"] < 900 and .75 < q["p"] / q["prev"] < 1.25]; w = "अभी"
        if len(L) < 200: L = [(float(f["c"][-1] / f["c"][-2] - 1), s, float(f["c"][-1])) for s, f in F.items() if len(f["c"]) > 1 and f["c"][-2] > 0]; w = f"{E.H.days[-1]:%d-%m-%Y} के बंद भाव पर" if E.H.days else "पिछले बंद भाव पर"
        if not L: return dict(say="शेयरों का भाव अभी आ रहा है। एक मिनट बाद पूछें।")
        L.sort(); G = []
        if up: G.append(("सबसे ऊपर", [x for x in L[::-1][:n] if x[0] > 0]))
        if dn: G.append(("सबसे नीचे", [x for x in L[:n] if x[0] < 0]))
        nm = lambda s: NAMES.get(s, s); return dict(say=f"{w} " + " ".join(f"{h}: " + ", ".join(f"{nm(s)} {abs(c) * 100:.1f}%" for c, s, _ in X[:3]) + "।" for h, X in G) + f" {len(L):,} अच्छे कारोबार वाले शेयरों में से।", lists=[dict(h=h, rows=[dict(s=s, n=nm(s), p=round(p, 2), c=round(c * 100, 2)) for c, s, p in X]) for h, X in G], go="stocks", sel=dict(u="", g="", o="up" if up else "dn"))
    def names(self, t):
        """Names for the search box while he types, and the words that are not the name."""
        z = norm(t); W = set(rest(z)); q = "".join(rest(z)).upper(); s, G = find(z); F = (self.E.S or {}).get("feats") or {}
        P = sorted((x for x in NAMES if len(q) > 1 and (x.startswith(q) or NAMES[x].upper().replace(" ", "").startswith(q))), key=lambda x: (x not in POP, x not in F, len(x)))
        return dict(rows=[dict(s=x, n=NAMES[x]) for x in dict.fromkeys(([s] if s else []) + (G if not P else []) + P)][:6] if W else [], rest=" ".join(w for w in t.replace("…", " ").split() if norm(w) not in W))
    def info(self, t, com):
        E = self.E; A = E.account(); P = self.mine(); O = E.s.pos("ARENA", "OPEN"); pl = E.s.get("plan") or {}; ic = E.ic.R; go = None
        if has(t, "क्या बोल", "मदद", "help", "कमांड", "आदेश", "क्या क्या", "क्या कर सकते", "कैसे बोलूं"): return dict(say="आप मुझसे हिसाब, खुले सौदे, मौके और बाज़ार का हाल पूछ सकते हैं। शेयर ख़रीदने, बेचने, stop ऊपर करने और नई ख़रीद रोकने का आदेश भी दे सकते हैं।", help=1)
        if has(t, "ग्रोथ", "growth", "राइजिंग", "दुगुन", "दोगुन", "डबल"): return self.growth()
        z = self.listed(t)
        if z: return z
        up = has(t, "ऊपर", "चढ", "बढे", "बढा", "गेनर", "gainer", "तेजी"); dn = has(t, "नीचे", "गिर", "टूटे", "लूजर", "loser", "मंदी")
        if (up or dn) and not has(t, "एजेंट", "क्यों") and (has(t, "सबसे", "कौन", "टॉप", "top", "gainer", "loser", "गेनर", "लूजर") or word(t, "शेयर") and not find(t)[0]): return self.movers(up, dn)
        if has(t, "क्यों"):
            h = E.headline(A); D_ = [d for d in E.s.get("dec") or [] if time.time() - d["at"] < 86400][:3]; return dict(say=f"{h[0]}। {h[1]}" + (" ताज़ा फ़ैसले: " + "; ".join(f"{d.get('label', d['sym'])}: {d['why']}" for d in D_) + "।" if D_ else ""), go="home")
        if com:
            q, bad = E.Q.get("COM", com, 90000); f = E.comf.get(com); return dict(say=f"{D.COM[com][0]}: {rs(q['p'])} {D.COM[com][2].replace('₹/', 'प्रति ')}, आज {100 * (q['p'] / q['prev'] - 1):+.1f}%। ट्रेंड {'ऊपर' if f and f[1]['st'][-1] > 0 else 'नीचे'} की तरफ़ है। यह विश्व भाव से निकला अनुमान है।" if q else "कमोडिटी का भाव आ रहा है।")
        if has(t, "ऑप्शन", "option"): return dict(say=self.option(), go="opt")
        if has(t, "हिसाब", "फायदा", "नुकसान", "मुनाफा", "कमाया", "कमाई", "प्रॉफिट", "profit", "loss", "पूंजी", "बैलेंस", "balance", "खाता"):
            tot = A["eq"] - A["start"]; z = lambda x: f"{'फ़ायदा' if x >= 0 else 'नुकसान'} {rs(x)}"; Z = sum(p["pnl"] if "pnl" in p else E.arena.pnl(p) for p in O + E.s.pos("ARENA", "CLOSED")); return dict(say=f"मुख्य खाते में {rs(A['eq'])} हैं। आज {z(A['day'])}, शुरू से {z(tot)}। एजेंटों के अलग नकली खातों का कुल {z(Z)}। सब नकली पैसा है।", go="home")
        if has(t, "मौके", "मौका", "क्या खरीद", "कौन सा शेयर", "कौनसा शेयर", "opportunit"):
            R = [r for r in pl.get("rows", []) if r["pass"]]; h = [x for x in E.arena.hot if x["ok"]][:3]; return dict(say=("आज की कमेटी में पास: " + ", ".join(r["s"] for r in R[:4]) + "।" if R else "आज की कमेटी में कोई शेयर पास नहीं हुआ।") + (" चलते बाज़ार में: " + ", ".join(f"{x['s']} ({x['n']})" for x in h) + "।" if h else "") + " यह ऐप की जाँच है, सलाह नहीं।", go="opp")
        if has(t, "एजेंट", "agent"): B = E.arena.books(); T = E.arena.best(B, 3); return dict(say=f"{len(E.arena.R)} एजेंट हैं, {len(O)} सौदे खुले हैं। सबसे ऊपर: " + ", ".join(E.arena.R[k]["n"] for k in T) + f"। नए सौदे {'बंद' if E.arena.off() else 'चालू'} हैं।", go="agents")
        if has(t, "सौदे", "सौदा", "पोजीशन", "position", "चल रहा", "क्या खरीदा", "खरीदा", "ट्रेड"): U = sorted(O, key=lambda p: -p["at"])[:3]; return dict(say=(f"मुख्य खाते में {len(P)} सौदे: " + ", ".join(f"{p['label']} {'फ़ायदा' if p.get('mark', p['entry']) >= p['entry'] else 'नुकसान'} {rs((p.get('mark', p['entry']) - p['entry']) * p['have'])}" for p in list(P.values())[:5]) + "।" if P else "मुख्य खाते में कोई सौदा खुला नहीं है।") + (f" एजेंटों के {len(O)} सौदे खुले हैं; सबसे नए: " + ", ".join(p["label"] for p in U) + "।" if O else ""), go="trade")
        if has(t, "जोखिम", "रिस्क", "risk", "लिमिट", "सीमा"): H = RK.halts(A); return dict(say=f"खुला जोखिम {rs(RK.open_risk(E.open()))}, सीमा {rs(RK.OPEN)}। एक सौदे में सबसे ज़्यादा {rs(RK.TRADE)}, एक दिन में {rs(RK.DAY)}। " + (H[0] + "।" if H else "सब सीमाएँ ठीक हैं।"), go="risk")
        if has(t, "खबर", "न्यूज", "news"): return dict(say="ताज़ा ख़बरें: " + "। ".join(x["t"][:110] for x in E.desk.N[:3]) if E.desk.N else "ख़बरें आ रही हैं।")
        s, G = find(t) if rest(t) else (None, [])
        if s: return dict(say=self.share(s), pre=s)
        for k, w in TOOL.items():
            if any(f" {norm(x)} " in f" {t} " for x in w.split()) and k in ic: return dict(say=f"{ic[k]['n']}: {ic[k]['say']}।", go="intel")
        if has(t, "बाजार", "मार्केट", "market", "निफ्टी", "nifty"):
            q = E.Q.c.get("^NSEI"); b = E.ic.brief(); return dict(say=(f"NIFTY {q['p']:,.0f}, आज {100 * (q['p'] / q['prev'] - 1):+.1f}%। " if q else "") + (f"बाज़ार की हालत: {b['state']}। अगले 5 दिन ऊपर {b['up']}%, नीचे {b['dn']}%, बाकी दायरे में; भरोसा कम। " if b else "") + (f"{pl['breadth'] * 100:.0f}% शेयर मज़बूत हैं। " if pl else "") + E.headline(A)[0] + "।", go="intel")
        for w, k in (("होम", "home"), ("लैब", "lab"), ("सेटिंग", "risk"), ("बाजार", "intel")):
            if has(t, w): return dict(say="खोल दिया।", go=k)
        if G and len(rest(t)) < 3: return self.which(G, "#info:SYM")
        return dict(say="यह समझ नहीं आया, इसलिए कुछ नहीं किया। नीचे के उदाहरणों में से कोई बोलकर देखें।", help=1)
