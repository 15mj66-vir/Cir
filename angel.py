"""Angel One's free data service (its trading API, read side only) as a source of live prices: shares, indices, MCX futures in rupees, and option chains of NSE and BSE.
Reading only. The only addresses this file knows are the four below: sign in, renew the sign-in, whose account it is, and live quotes. None of them can place, change or cancel an order.
The owner signs in on the app's own screen. A sign-in ends at midnight. He either gives his PIN and the six-digit code each morning (then neither is kept), or lets the app sign in by itself (then PIN and the code's secret are kept in this file's own store, never in the records, the backup, the log or an answer)."""
import base64, datetime as dt, hashlib, hmac, json, os, re, struct, threading, time, uuid
import requests
import data as D
BASE = "https://apiconnect.angelone.in/rest/"; HOSTS = (BASE, "https://apiconnect-v2.angelone.in/rest/"); MASTER = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
LOGIN = "auth/angelbroking/user/v1/loginByPassword"; FRESH = "auth/angelbroking/jwt/v1/generateTokens"; WHO = "secure/angelbroking/user/v1/getProfile"; QUOTE = "secure/angelbroking/market/v1/quote/"
READ = (WHO, QUOTE)          # LOGIN is called by _login() alone, FRESH by renew() alone
IDX = {"^NSEI": ("NSE", "99926000"), "^INDIAVIX": ("NSE", "99926017"), "^NSEBANK": ("NSE", "99926009"), "NIFTY_FIN_SERVICE.NS": ("NSE", "99926037"), "NIFTY_MID_SELECT.NS": ("NSE", "99926074"), "^BSESN": ("BSE", "99919000"), "BSE-BANK.BO": ("BSE", "99919012")}
UND = dict(NIFTY="^NSEI", BANKNIFTY="^NSEBANK", FINNIFTY="NIFTY_FIN_SERVICE.NS", MIDCPNIFTY="NIFTY_MID_SELECT.NS", SENSEX="^BSESN", BANKEX="BSE-BANK.BO")
MCX = {"GC=F": ("GOLD", "GOLDM"), "SI=F": ("SILVER", "SILVERM"), "CL=F": ("CRUDEOIL",), "NG=F": ("NATURALGAS",)}
WIDE = 24          # strikes on one side of an index chain; a share gets half. One question carries 50 names, one question a second
class Bad(Exception): pass
class Wrong(Bad): pass          # the sign-in itself was refused: never repeated by the app, or the account could be locked
def secret(s):
    """The code's secret, cleaned; also out of the otpauth link that a QR holds."""
    m = re.search(r"secret=([A-Za-z2-7]+)", str(s)); s = (m[1] if m else re.sub(r"[\s-]", "", str(s))).upper().rstrip("=")
    try: ok = len(base64.b32decode(s + "=" * (-len(s) % 8))) >= 10
    except Exception: ok = False
    if not ok: raise ValueError("TOTP की secret key सही नहीं है। यह QR के नीचे लिखे बड़े अक्षर और अंक हैं, 6 अंकों वाला कोड नहीं")
    return s
def code(s, t=None):
    """The six digits an authenticator shows at this moment (RFC 6238)."""
    h = hmac.new(base64.b32decode(s + "=" * (-len(s) % 8)), struct.pack(">Q", int((time.time() if t is None else t) // 30)), hashlib.sha1).digest(); o = h[-1] & 15; return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000:06d}"
def gate(s):
    """The owner's own Indian fixed address, written ip:port:name:password or http://name:password@ip:port."""
    s = str(s or "").strip().removeprefix("http://").rstrip("/"); m = re.fullmatch(r"([\w.~-]+):([\w.~-]+)@([\w.-]+):(\d{2,5})", s); m = m and m.groups()
    if not m: m = re.fullmatch(r"([\w.-]+):(\d{2,5}):([\w.~-]+):([\w.~-]+)", s); m = m and (m[3], m[4], m[1], m[2])
    if not m: raise ValueError("Static IP की लाइन सही नहीं है। ऐसी होती है: IP:port:नाम:पासवर्ड")
    return "http://{}:{}@{}:{}".format(*m)
class Angel:
    name = "Angel One"; full = False          # full: its chain also tells change in OI and IV. Angel's does not, so the NIFTY option desk stays with NSE's own chain
    def __init__(self, folder, log=lambda k, t: None, http=None):
        self.p = os.path.join(folder, "angel.json"); self.log = log; self.h = http or requests.Session(); self.lock = threading.RLock(); self.ml = threading.Lock(); self.last = {}; self.k = {}; self.ids = {}; self.com = {}; self.op = {}; self.lots = {}; self.spot = {}; self.day = None; self.ok_at = 0; self.err = None; self.n = 0; self.stop = 0; self.seen = None; self.ip = None
        try: self.k = json.load(open(self.p))
        except Exception: pass
        self.via()
    def via(self):
        """Angel One's calls alone go through his Indian address, when he has given one; nothing else in the app does. The traffic stays encrypted to Angel One itself."""
        x = self.k.get("px"); self.h.proxies = {"https": x} if x else {}; self.ip = x.rsplit("@", 1)[1].rsplit(":", 1)[0] if x else None
    # ---------- the sign-in ----------
    def live(self): return bool(self.k.get("jwt")) and self.k.get("day") == D.now().date().isoformat()
    def on(self): return self.live() and time.time() > self.stop
    def keep(self):
        t = self.p + ".tmp"; fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(self.k, f)
        os.replace(t, self.p)
    def put(self, key="", cid="", pin="", totp="", auto=False, px=""):
        """Sign in with what he typed. Key and client code may be left out when they are known. Returns words for the screen."""
        key, cid, pin = str(key or "").strip() or self.k.get("key", ""), str(cid or "").strip().upper() or self.k.get("cid", ""), str(pin or "").strip(); t = str(totp or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", key): raise ValueError("API Key पूरी नहीं है। दोबारा कॉपी करें")
        if not re.fullmatch(r"[A-Z0-9]{4,14}", cid): raise ValueError("Client Code सही नहीं है, जैसे A123456")
        if not re.fullmatch(r"\d{4,6}", pin): raise ValueError("PIN सिर्फ़ अंकों का होता है: वही जिससे Angel One ऐप खोलते हैं")
        s = secret(t) if auto else None
        if not auto and not re.fullmatch(r"\d{6}", t.replace(" ", "")): raise ValueError("authenticator ऐप का 6 अंकों का कोड डालें")
        x = gate(px) if str(px or "").strip() else self.k.get("px")
        with self.lock:
            if x != self.k.get("px"):
                was = self.k.get("px"); self.k["px"] = x; self.via(); self.seen = None
                if self.far(self.reach()):
                    self.k.pop("px"); self.k.update({"px": was} if was else {}); self.via(); self.seen = None; raise ValueError("इस static IP से Angel One का सर्वर जवाब नहीं दे रहा। लाइन दोबारा जाँचें")
                self.keep()
            old, self.k, self.stop = self.k, dict(key=key, cid=cid, **({"px": x} if x else {}), **(dict(pin=pin, sec=s) if auto else {})), 0
            try: self._login(pin, code(s) if auto else t.replace(" ", "")); self.call(WHO)
            except Bad as e: self.k = old; self.stop = 0; raise ValueError(f"Angel One ने नहीं माना: {e}")
            except requests.RequestException: self.k = old; raise ValueError("Angel One का सर्वर ऐप के server को जवाब नहीं दे रहा। " + ("थोड़ी देर में दोबारा करें" if x else "इसके लिए भारत का static IP डालना होगा"))
            self.keep()
        self.log("owner", "Angel One का data जुड़ा (सिर्फ़ भाव पढ़ने के लिए)" + ("; रोज़ अपने आप login" if auto else "")); return "Angel One जुड़ गया। यह सिर्फ़ भाव पढ़ता है, order नहीं लगा सकता। " + ("रोज़ सुबह login अपने आप होगा।" if auto else "यह आज रात 12 बजे तक चलेगा; कल सुबह PIN और नया कोड डालना होगा।")
    def drop(self):
        with self.lock:
            self.k = {}; self.err = None; self.stop = 0; self.via()
            if os.path.exists(self.p): os.remove(self.p)
        self.log("owner", "Angel One का data हटाया"); return "Angel One की सारी जानकारी ऐप से मिटा दी।"
    def _token(self, j):
        d = j.get("data") or {}; t = str(d.get("jwtToken") or "").removeprefix("Bearer ").strip()
        if not t: raise Bad("login का जवाब अधूरा आया")
        self.k.update(jwt=t, ref=d.get("refreshToken") or self.k.get("ref"), day=D.now().date().isoformat(), at=time.time()); self.stop = 0; self.err = None
    def _login(self, pin, totp):
        self._wait("l", 1.5); self._token(self._send("POST", LOGIN, dict(clientcode=self.k["cid"], password=pin, totp=totp), door=True))
    def renew(self):
        """Every ten minutes. With his leave the day's sign-in is made from 07:30 on; a sign-in refused during the day is renewed at most once an hour."""
        n = D.now()
        if not self.k.get("jwt"): return self.reach()
        if self.live() and not (self.err or "").startswith("login") or time.time() - self.k.get("try", 0) < (3600 if self.live() else 600): return
        if not self.live() and (not self.k.get("sec") or n.hour * 60 + n.minute < 450): return
        with self.lock:
            self.k["try"] = time.time()
            try:
                if self.live():
                    try: self._token(self._send("POST", FRESH, dict(refreshToken=self.k.get("ref"))))
                    except Bad:
                        if not self.k.get("sec"): raise
                        self._login(self.k["pin"], code(self.k["sec"]))
                else: self._login(self.k["pin"], code(self.k["sec"]))
                self.k.pop("no", None); self.log("system", "Angel One का आज का login हुआ")
            except Wrong as e:
                self.k["no"] = self.k.get("no", 0) + 1; self.log("system", "Angel One ने अपने आप login नहीं माना")
                if self.k["no"] > 1: self.k.pop("pin", None); self.k.pop("sec", None)          # twice is enough: a third try could lock his account
                self.err = f"login नहीं माना गया: {e}। PIN और कोड दोबारा डालें"
            except (Bad, requests.RequestException) as e: self.log("system", f"Angel One का login नहीं हुआ: {type(e).__name__}")
            self.keep()
    @staticmethod
    def far(c): return bool(c) and not any(isinstance(x, int) for x in c.values())
    def reach(self):
        """Does its server answer this machine at all? Asked without any key, a few times a day, while nothing is joined."""
        if self.seen and time.time() - self.seen[0] < 21600: return self.seen[1]
        c = {}
        for b in HOSTS:
            try: c[b[8:].split(".")[0]] = self.h.request("GET", b + WHO, json=None, headers={"Accept": "application/json"}, timeout=12).status_code
            except requests.RequestException as e: c[b[8:].split(".")[0]] = type(e).__name__
        self.seen = (time.time(), c); return c
    # ---------- calls ----------
    def _wait(self, k, gap):
        with self.lock: w = max(0., self.last.get(k, 0) + gap - time.time()); self.last[k] = time.time() + w
        if w: time.sleep(w)
    def _head(self):
        if not self.ip:          # the service asks every caller for its own address
            try: self.ip = requests.get("https://api.ipify.org", timeout=5).text.strip()[:45]
            except requests.RequestException: self.ip = "127.0.0.1"
        m = f"{uuid.getnode():012x}"; h = {"Accept": "application/json", "X-UserType": "USER", "X-SourceID": "WEB", "X-ClientLocalIP": "127.0.0.1", "X-ClientPublicIP": self.ip, "X-MACAddress": ":".join(m[i:i + 2] for i in range(0, 12, 2)), "X-PrivateKey": self.k.get("key", "")}
        return h
    def _send(self, m, path, body=None, door=False):
        h = self._head()
        if not door: h["Authorization"] = "Bearer " + self.k.get("jwt", "")
        r = self.h.request(m, BASE + path, json=body, headers=h, timeout=12)
        try: j = r.json()
        except ValueError: j = {}
        if not isinstance(j, dict): j = {}
        c = str(j.get("errorcode") or j.get("errorCode") or ""); w = re.sub(r"[^\w .,:-]", "", str(j.get("message") or ""))[:80]
        if door and r.status_code in (200, 400, 401) and j.get("status") is not True and (c or w) and c not in ("AB1004", "AB2001"): self.err = None; raise Wrong({"AB1050": "6 अंकों का कोड पुराना या गलत है", "AB1000": "Client Code या PIN गलत है", "AB1007": "Client Code या PIN गलत है"}.get(c) or w or c)
        if r.status_code == 401 or c in ("AG8001", "AG8002", "AG8003", "AB8050", "AB8051", "AB1010", "AB1011"): self.err = "login ख़त्म हो गया"; self.stop = time.time() + 300; raise Bad(self.err)
        if r.status_code in (403, 429): self.stop = time.time() + 20; self.err = "Angel One की सीमा पार, 20 सेकंड रुका"; raise Bad(self.err)
        if r.status_code != 200 or j.get("status") is not True: self.err = f"Angel One से जवाब ठीक नहीं ({c or r.status_code})"; raise Bad(self.err)
        self.ok_at = time.time(); self.n += 1; self.err = None; return j
    def call(self, path, body=None):
        if path not in READ: raise Bad("यह ऐप Angel One पर सिर्फ़ data पढ़ सकता है")
        if not self.live(): raise Bad("Angel One का आज का login नहीं है")
        self._wait("q" if path == QUOTE else "p", 1.1); return self._send("GET" if body is None else "POST", path, body)
    # ---------- names ----------
    @staticmethod
    def rows(chunks):
        """The list is 40 MB in one line: read it piece by piece, so that it never lies in memory whole."""
        b = ""
        for c in chunks:
            b += c; L = b.split("}"); b = L.pop()
            for x in L:
                i = x.find("{")
                if i >= 0: yield json.loads(x[i:] + "}")
    def master(self, src=None):
        """Angel One's own list of names, once a day: shares, the nearest MCX future with at least four days left, options of the next 70 days, and the lot of each expiry."""
        d = D.now().date()
        if self.day == d: return
        with self.ml:
            if self.day == d: return
            if src is None: r = requests.get(MASTER, headers=D.H, timeout=90, stream=True); r.raise_for_status(); r.encoding = "utf-8"; src = r.iter_content(262144, decode_unicode=True)
            I, C, O, L = {}, {}, {}, {}; want = {n for v in MCX.values() for n in v}; day = {}
            for x in self.rows(src):
                g, t = x["exch_seg"], x["instrumenttype"]
                if g == "NSE" and not t:
                    s = x["symbol"]
                    if s.endswith("-EQ") or s.endswith("-BE") and s[:-3] not in I: I[s[:-3]] = x["token"]
                elif t == "FUTCOM" and g == "MCX" and x["name"] in want or t in ("OPTIDX", "OPTSTK") and g in ("NFO", "BFO"):
                    z = x["expiry"]
                    if z not in day: day[z] = dt.datetime.strptime(z, "%d%b%Y").date()
                    e = day[z]; w = (e - d).days
                    if t == "FUTCOM":
                        if w >= 4: C[x["name"]] = min(C.get(x["name"], (dt.date.max, "")), (e, x["token"]))
                    elif 0 <= w <= 70 and (g == "NFO" or t == "OPTIDX"): O.setdefault(x["name"], {}).setdefault(e, []).append((float(x["strike"]) / 100, 1 if x["symbol"].endswith("CE") else -1, x["token"], g)); L[x["name"], e] = int(float(x["lotsize"]))
            if len(I) < 1000 or "NIFTY" not in O: raise RuntimeError("Angel One की नामों की सूची अधूरी")
            self.ids = I; self.com = {y: next(((n, *C[n]) for n in v if n in C), None) for y, v in MCX.items()}; self.op = O; self.lots = L; self.day = d
    def key(self, y):
        """(exchange, token) of a name written as the app writes it, or None."""
        if y in IDX: return IDX[y]
        if y in MCX: c = self.com.get(y); return ("MCX", c[2]) if c else None
        if y.endswith(".NS") and y[:-3] in self.ids: return "NSE", self.ids[y[:-3]]
    def lot(self, s, e): return self.lots.get((s, e))
    # ---------- prices ----------
    @staticmethod
    def when(*S):
        for s in S:
            try: t = dt.datetime.strptime(s, "%d-%b-%Y %H:%M:%S").replace(tzinfo=D.IST).timestamp()
            except (TypeError, ValueError): continue
            if t > 1e9: return t          # an index has no trade of its own and may carry 1970 or 1980 here
    def ask(self, K):
        """The raw answer for (exchange, token) pairs, 50 at a time."""
        out = {}
        for i in range(0, len(K), 50):
            B = {}
            for g, t in K[i:i + 50]: B.setdefault(g, []).append(t)
            for x in (self.call(QUOTE, dict(mode="FULL", exchangeTokens=B)).get("data") or {}).get("fetched") or []: out[x["exchange"], str(x["symbolToken"])] = x
        return out
    def quotes(self, ys):
        """{name: quote} for all names Angel One knows. The time is that of the last trade, so an old price stays old."""
        self.master(); K = {}; out = {}
        for y in dict.fromkeys(ys):
            k = self.key(y)
            if k: K[k] = y
        for k, x in self.ask(list(K)).items():
            y = K.get(k); p = float(x.get("ltp") or 0); prev = p - float(x.get("netChange") or 0); at = self.when(x.get("exchTradeTime"), x.get("exchFeedTime")); f = lambda n: float(x.get(n) or 0) or None
            if not y or p <= 0 or not at or not .5 < prev / p < 2: continue
            out[y] = dict(p=p, at=at, prev=prev, got=time.time(), o=f("open"), hi=f("high"), lo=f("low"), vol=float(x.get("tradeVolume") or 0), src="angel", rs=k[0] == "MCX")
        return out
    def under(self, s): return self.key(UND.get(s) or s + ".NS")
    def expiries(self, s):
        self.master()
        if s not in self.op or not self.under(s): raise Bad("यह नाम Angel One में नहीं")
        return sorted(self.op[s])
    def chain(self, s, e):
        """(underlying price, {(strike, side): price, bid, ask, OI, volume}) of one expiry, live, for the strikes around the price."""
        if e not in self.expiries(s): raise Bad("यह expiry Angel One में नहीं")
        u = self.under(s); S = self.spot.get(s); w = WIDE if s in UND else WIDE // 2
        if not S or time.time() - S[1] > 900: S = (float((self.ask([u]).get(u) or {}).get("ltp") or 0), time.time())
        if not S[0]: raise Bad("नीचे वाले का भाव नहीं आया")
        near = set(sorted({x[0] for x in self.op[s][e]}, key=lambda k: abs(k - S[0]))[:2 * w]); T = {(g, t): (k, cp) for k, cp, t, g in self.op[s][e] if k in near}; A = self.ask([u, *T]); C = {}; p = float((A.get(u) or {}).get("ltp") or 0)
        best = lambda x, k: float(next((z.get("price") for z in (x.get("depth") or {}).get(k) or [] if z.get("price")), 0) or 0)
        for k, z in T.items():
            x = A.get(k)
            if x: C[z] = dict(p=float(x.get("ltp") or 0), bid=best(x, "buy"), ask=best(x, "sell"), oi=float(x.get("opnInterest") or 0), ch=0., v=float(x.get("tradeVolume") or 0), iv=0.)
        if len(C) < 10 or p <= 0: raise Bad("option chain ख़ाली")
        self.spot[s] = (p, time.time()); return p, C
    def view(self):
        """For the screen. Never the key, the PIN, the secret or a token, not even a part of one."""
        a = bool(self.k.get("cid")); c = self.k.get("cid", ""); v = self.live(); return dict(on=a, live=v, ok=v and time.time() - self.ok_at < 1800 and not self.err, auto=bool(self.k.get("sec")), cid="•" * max(0, len(c) - 3) + c[-3:] if c else None, err=self.err or (None if v or not a else "आज का login बाकी है"), at=self.ok_at or None, n=self.n, seen=self.seen[1] if self.seen else None, far=not v and bool(self.seen) and self.far(self.seen[1]), px=bool(self.k.get("px")), mcx={y: f"{z[0]} {z[1]:%d-%m-%Y}" for y, z in self.com.items() if z})
class Live:
    """The one door to live prices: Angel One first, Dhan behind it. What the first does not have or fails to give is asked of the second."""
    def __init__(self, *S): self.S = S
    def ons(self): return [s for s in self.S if s.on()]
    def on(self): return bool(self.ons())
    @property
    def name(self): return next((s.name for s in self.ons()), "live data")
    def renew(self):
        for s in self.S: s.renew()
    def quotes(self, ys):
        out = {}; bad = None; L = self.ons()
        for s in L:
            ys = [y for y in ys if y not in out]
            if not ys: break
            try: out.update(s.quotes(ys))
            except Exception as e: bad = e
        if bad and not out: raise bad
        return out
    def _first(self, f, *a, L=None):
        bad = Bad("live data नहीं जुड़ा")
        for s in self.ons() if L is None else L:
            try: return getattr(s, f)(*a)
            except Exception as e: bad = e
        raise bad
    def expiries(self, s): return self._first("expiries", s)
    def chain(self, s, e): return self._first("chain", s, e)
    def fullchain(self, s, e): return self._first("chain", s, e, L=[x for x in self.ons() if x.full])
    def lot(self, s, e): return next((n for n in (x.lot(s, e) for x in self.S) if n), None)
    def view(self): V = [(s.name, s.view()) for s in self.S]; n, v = next(((n, v) for n, v in V if v["ok"]), next(((n, v) for n, v in V if v["on"]), V[0])); return dict(name=n, on=v["on"], ok=v["ok"], err=v["err"])
