"""Dhan's paid data plan as the first source of live prices: shares, indices, MCX futures in rupees, and option chains of NSE and BSE.
Reading only. The only addresses this file knows are the six below; none of them can place, change or cancel an order.
The owner either enters his client id and a day's token, or once his PIN and the secret of his six-digit code, and the app makes each day's token itself (AUTH below gives a token and nothing else). They are kept in their own file, never in the records, the backup, the log or an answer. A token lives 24 hours, so it is renewed before it ends."""
import csv, datetime as dt, json, os, threading, time
import requests
import data as D
from angel import code, secret
BASE = "https://api.dhan.co/v2/"; AUTH = "https://auth.dhan.co/app/generateAccessToken"; MASTER = "https://images.dhan.co/api-data/api-scrip-master.csv"
READ = ("profile", "marketfeed/quote", "optionchain", "optionchain/expirylist", "charts/intraday", "charts/rollingoption")          # RenewToken is called by renew() alone
IDX = {"^NSEI": 13, "^INDIAVIX": 21, "^NSEBANK": 25, "NIFTY_FIN_SERVICE.NS": 27, "NIFTY_MID_SELECT.NS": 442, "^BSESN": 51, "BSE-BANK.BO": 69}
UND = dict(NIFTY=13, BANKNIFTY=25, FINNIFTY=27, MIDCPNIFTY=442, SENSEX=51, BANKEX=69)
MCX = {"GC=F": ("GOLD", "GOLDM"), "SI=F": ("SILVER", "SILVERM"), "CL=F": ("CRUDEOIL",), "NG=F": ("NATURALGAS",)}          # the contract whose price stands for the name; all are quoted in the app's own rupee units
class Bad(Exception): pass
class Dhan:
    name = "Dhan"; full = True
    def lot(self, s, e): return None
    def __init__(self, folder, log=lambda k, t: None, http=None):
        self.p = os.path.join(folder, "dhan.json"); self.folder = folder; self.log = log; self.h = http or requests.Session(); self.lock = threading.RLock(); self.last = {}; self.k = {}; self.ids = {}; self.com = {}; self.day = None; self.ok_at = 0; self.err = None; self.n = 0; self.info = {}; self.stop = 0; self.fut = {}; self.secs = None; self.tape = None          # tape: obook.Tape keeps the order book that comes with every quote
        try: self.k = json.load(open(self.p))
        except Exception: pass
    # ---------- the key ----------
    def on(self): return bool(self.k.get("tok")) and time.time() > self.stop
    def keep(self):
        t = self.p + ".tmp"; fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(self.k, f)
        os.replace(t, self.p)
    def put(self, cid, tok):
        """Keep a new key only when Dhan itself accepts it. Returns words for the screen."""
        cid, tok = str(cid).strip(), "".join(str(tok).split())
        if not cid.isdigit() or not 6 <= len(cid) <= 14: raise ValueError("Client ID सिर्फ़ अंकों का होता है")
        if not 40 < len(tok) < 4000: raise ValueError("Access Token पूरा नहीं है। दोबारा कॉपी करें")
        with self.lock:
            old, self.k, self.stop = self.k, dict(cid=cid, tok=tok, at=time.time(), exp=time.time() + 82800), 0
            try: self.info = self.profile()
            except Bad as e: self.k = old; raise ValueError(f"Dhan ने यह token नहीं माना: {e}")
            except requests.RequestException: self.k = old; raise ValueError("Dhan का सर्वर अभी जवाब नहीं दे रहा। थोड़ी देर में दोबारा करें")
            if str(self.info.get("dhanClientId") or cid) != cid: self.k = old; raise ValueError("Client ID और token अलग-अलग खाते के हैं")
            self.err = None; self.keep()
        self.log("owner", "Dhan का data जुड़ा "); return "Dhan का data जुड़ गया। live भाव इसी से आएँगे।" + ("" if self.plan() else " पर आपके खाते में Data API plan चालू नहीं दिखा।")
    def auto(self, cid, pin, totp):
        """The owner's leave to make each day's key without him: his PIN and the secret of his six-digit code are kept in this file's own store, as the key is."""
        cid, pin = str(cid or "").strip() or self.k.get("cid", ""), str(pin or "").strip()
        if not cid.isdigit() or not 6 <= len(cid) <= 14: raise ValueError("Client ID सिर्फ़ अंकों का होता है")
        if not pin.isdigit() or not 4 <= len(pin) <= 6: raise ValueError("PIN सिर्फ़ अंकों का होता है: वही जिससे Dhan ऐप खोलते हैं")
        s = secret(totp)
        with self.lock:
            old, self.k, self.stop = self.k, dict(cid=cid, pin=pin, sec=s), 0
            try: self._make(); self.info = self.profile()
            except Bad as e: self.k = old; raise ValueError(f"Dhan ने नहीं माना: {e}")
            except requests.RequestException: self.k = old; raise ValueError("Dhan का सर्वर अभी जवाब नहीं दे रहा। दो मिनट बाद दोबारा करें") from None          # the address holds the PIN: it must not reach a log
            self.err = None; self.keep()
        self.log("owner", "Dhan का data जुड़ा; रोज़ का token ऐप ख़ुद बनाएगा"); return "Dhan जुड़ गया। अब रोज़ का token ऐप ख़ुद बनाएगा, आपको डालना नहीं पड़ेगा।" + ("" if self.plan() else " पर आपके खाते में Data API plan चालू नहीं दिखा।")
    def _make(self):
        """A new key from PIN and code. Dhan wants them in the address, so nothing of this call is ever logged."""
        r = self.h.request("POST", AUTH, params=dict(dhanClientId=self.k["cid"], pin=self.k["pin"], totp=code(self.k["sec"])), headers={"Accept": "application/json"}, timeout=15)
        try: j = r.json()
        except ValueError: j = {}
        t = next((v for v in (j.get("accessToken"), j.get("token")) if isinstance(v, str) and len(v) > 40), None) if isinstance(j, dict) else None
        if not t:
            if r.status_code >= 500 or r.status_code == 429: raise requests.ConnectionError("busy")
            raise Bad("PIN या TOTP की secret key सही नहीं, या TOTP चालू नहीं है")
        self.k.update(tok=t, exp=time.time() + 82800, at=time.time()); self.stop = 0; self.err = None
    def drop(self):
        with self.lock:
            self.k = {}; self.info = {}; self.err = None
            if os.path.exists(self.p): os.remove(self.p)
        self.log("owner", "Dhan का data हटाया"); return "Dhan का token ऐप से हटा दिया।"
    def plan(self): return str(self.info.get("dataPlan", "")).lower() == "active"
    # ---------- calls ----------
    def _wait(self, k, gap):
        with self.lock: w = max(0., self.last.get(k, 0) + gap - time.time()); self.last[k] = time.time() + w
        if w: time.sleep(w)
    def _send(self, m, path, body=None, head=None):
        r = self.h.request(m, BASE + path, json=body, headers={"access-token": self.k["tok"], "client-id": self.k["cid"], "Accept": "application/json", **(head or {})}, timeout=12)
        try: j = r.json()
        except ValueError: j = {}
        if r.status_code in (401, 403) or str(j.get("errorCode", "")) in ("DH-901", "DH-902"):
            self.err = "token पुराना हो गया या गलत है" if r.status_code == 401 or j.get("errorCode") == "DH-901" else "Data API plan चालू नहीं है"; self.stop = time.time() + 300; raise Bad(self.err)
        if r.status_code == 429: self.stop = time.time() + 20; self.err = "Dhan की सीमा पार, 20 सेकंड रुका"; raise Bad(self.err)
        if "rolling" in path and not j.get("data"): self.odd = f"{r.status_code} {r.text[:240]}"
        if path.startswith("charts") and (r.status_code == 400 or r.status_code == 200 and not (j.get("data") if "rolling" in path else j.get("timestamp"))): return {}          # no candles in this period
        if r.status_code != 200 or j.get("status") == "failure": self.err = f"Dhan से जवाब ठीक नहीं ({r.status_code})"; raise Bad(self.err)
        self.ok_at = time.time(); self.n += 1; self.err = None; return j
    def call(self, path, body=None):
        if path not in READ: raise Bad("यह ऐप Dhan पर सिर्फ़ data पढ़ सकता है")
        if not self.k.get("tok"): raise Bad("Dhan नहीं जुड़ा")
        self._wait("c" if path.startswith("charts") else "oc" if path.startswith("option") else "q" if path.startswith("market") else "p", .21 if "rolling" in path else .5 if path.startswith("charts") else 3.1 if path.startswith("option") else 1.1); return self._send("GET" if body is None else "POST", path, body)
    def profile(self): return self.call("profile")
    def renew(self):
        """A token lives a day. From twelve hours before its end it is exchanged for a fresh one, at most once an hour."""
        if self.k.get("sec"): return self.daily()
        if not self.k.get("tok") or self.k.get("exp", 0) - time.time() > 43200 or time.time() - self.k.get("try", 0) < 3600: return
        with self.lock:
            self.k["try"] = time.time()
            try:
                j = self._send("GET", "RenewToken", None, dict(dhanClientId=self.k["cid"])); d = j.get("data"); d = d if isinstance(d, dict) else {}; t = next((v for q in (j, d) for v in (q.get("token"), q.get("accessToken")) if isinstance(v, str) and len(v) > 40), None)          # Dhan answers with "token" here and "accessToken" elsewhere; read under one name only, the fresh key was thrown away while the old one had already been ended
                if not t: raise Bad("नया token नहीं मिला, जवाब में: " + ", ".join(sorted(j)[:8]))
                self.k.update(tok=t, exp=time.time() + 82800, at=time.time()); self.stop = 0; self.log("system", "Dhan का token अगले 24 घंटे के लिए नया हुआ")
            except (Bad, requests.RequestException) as e: self.log("system", f"Dhan का token नया नहीं हुआ: {e if isinstance(e, Bad) else type(e).__name__}")
            self.keep()
    def daily(self):
        """Made anew six hours before its end or when Dhan refuses the old one; at most every ten minutes. Two refusals of PIN or code and the app stops trying, or his account could be locked."""
        if self.k.get("tok") and self.k.get("exp", 0) - time.time() > 21600 and "token" not in (self.err or "") or time.time() - self.k.get("try", 0) < 590: return
        with self.lock:
            self.k["try"] = time.time()
            try: self._make(); self.k.pop("no", None); self.log("system", "Dhan का आज का token ऐप ने ख़ुद बनाया")
            except Bad as e:
                self.k["no"] = self.k.get("no", 0) + 1; self.log("system", "Dhan ने अपने आप token बनाना नहीं माना")
                if self.k["no"] > 1: self.k.pop("pin", None); self.k.pop("sec", None); self.err = f"token नहीं बना: {e}। PIN और TOTP दोबारा डालें"
            except requests.RequestException as e: self.log("system", f"Dhan का token अभी नहीं बना ({type(e).__name__}), फिर कोशिश होगी")
            self.keep()
    def dead(self):
        """The key is refused: only the owner can put a new one."""
        return bool(self.k.get("tok")) and "token" in (self.err or "")
    # ---------- names ----------
    def master(self):
        """Dhan's own list of names, once a day: {share: id} and the nearest MCX future with at least four days left."""
        d = D.now().date()
        if self.day == d: return
        r = requests.get(MASTER, headers=D.H, timeout=60, stream=True); r.raise_for_status(); r.encoding = "utf-8"; E, C, F = {}, {}, {}; want = {n for v in MCX.values() for n in v}
        for x in csv.DictReader(l for l in r.iter_lines(decode_unicode=True) if l):
            ex, sg = x["SEM_EXM_EXCH_ID"], x["SEM_SEGMENT"]
            if ex == "NSE" and sg == "E" and x["SEM_SERIES"] in ("EQ", "BE"): E[x["SEM_TRADING_SYMBOL"]] = int(x["SEM_SMST_SECURITY_ID"])
            elif ex == "MCX" and x["SEM_INSTRUMENT_NAME"] == "FUTCOM" and x["SM_SYMBOL_NAME"] in want:
                e = dt.date.fromisoformat(x["SEM_EXPIRY_DATE"][:10])
                if (e - d).days >= 4: C[x["SM_SYMBOL_NAME"]] = min(C.get(x["SM_SYMBOL_NAME"], (dt.date.max, 0)), (e, int(x["SEM_SMST_SECURITY_ID"])))
            elif x["SEM_INSTRUMENT_NAME"] == "FUTIDX" and x["SEM_TRADING_SYMBOL"].split("-")[0] in {"NSE": ("NIFTY", "BANKNIFTY", "FINNIFTY"), "BSE": ("SENSEX",)}.get(ex, ()):
                n = "FUT:" + x["SEM_TRADING_SYMBOL"].split("-")[0]; e = dt.date.fromisoformat(x["SEM_EXPIRY_DATE"][:10])
                if e >= d: F[n] = min(F.get(n, (dt.date.max, 0, "")), (e, int(x["SEM_SMST_SECURITY_ID"]), ex + "_FNO"))
        if len(E) < 1000: raise RuntimeError("Dhan की नामों की सूची अधूरी")
        self.ids = E; self.fut = F; self.com = {y: next(((n, *C[n]) for n in v if n in C), None) for y, v in MCX.items()}; self.day = d
    def key(self, y):
        """(segment, id) of a name written as the app writes it, or None."""
        if y in IDX: return "IDX_I", IDX[y]
        if y in MCX: c = self.com.get(y); return ("MCX_COMM", c[2]) if c else None
        if y in self.fut: return self.fut[y][2], self.fut[y][1]          # read for its order book: an index has none
        if y.endswith(".NS") and y[:-3] in self.ids: return "NSE_EQ", self.ids[y[:-3]]
    # ---------- prices ----------
    @staticmethod
    def when(s):
        try: return dt.datetime.strptime(s, "%d/%m/%Y %H:%M:%S").replace(tzinfo=D.IST).timestamp()
        except (TypeError, ValueError): return None
    def quotes(self, ys):
        """{name: quote} for all names Dhan knows. The time is that of the last trade, so an old price stays old."""
        self.master(); K = {}
        for y in dict.fromkeys(ys):
            k = self.key(y)
            if k: K[k] = y
        out = {}; L = list(K)
        for i in range(0, len(L), 1000):
            B = {}
            for s, n in L[i:i + 1000]: B.setdefault(s, []).append(n)
            j = self.call("marketfeed/quote", B)["data"]
            for s, m in j.items():
                for n, x in (m or {}).items():
                    y = K.get((s, int(n))); p = float(x.get("last_price") or 0); o = x.get("ohlc") or {}; at = self.when(x.get("last_trade_time")); prev = p - float(x.get("net_change") or 0)
                    if not y or p <= 0: continue
                    if self.tape is not None and s != "IDX_I":
                        try: self.tape.add(y, x)
                        except (TypeError, ValueError): pass          # a broken book never costs a price
                    if s == "IDX_I" and self.secs is not None: self.secs.asked(y, p)
                    if s == "IDX_I" and at is None: at = time.time() if D.nse_open() else 0
                    if not at or not .5 < prev / p < 2: continue
                    out[y] = dict(p=p, at=at, prev=prev, got=time.time(), o=float(o.get("open") or 0) or None, hi=float(o.get("high") or 0) or None, lo=float(o.get("low") or 0) or None, vol=float(x.get("volume") or 0), src="dhan", rs=s == "MCX_COMM")
        return out
    def candles(self, y, a, b, minutes=5):
        """Dhan's own candles of one share or index from day a to day b (at most 90 days): [time, open, high, low, close, volume] as columns, or None when there are none."""
        self.master(); k = self.key(y)
        if not k or k[0] == "MCX_COMM": return None
        j = self.call("charts/intraday", dict(securityId=str(k[1]), exchangeSegment=k[0], instrument="INDEX" if k[0] == "IDX_I" else "EQUITY", interval=str(minutes), oi=False, fromDate=a.isoformat(), toDate=(b + dt.timedelta(1)).isoformat()))
        if not j: return None
        return [[float(x or 0) for x in j[n]] for n in ("timestamp", "open", "high", "low", "close", "volume")]
    def futbars(self, y, a, b, minutes=5):
        """Candles of the nearest index future with its open interest, from day a to day b: [time, open, high, low, close, volume, open interest] as columns, or None. Dhan keeps them for running contracts only."""
        self.master(); k = self.fut.get(y)
        if not k: return None
        j = self.call("charts/intraday", dict(securityId=str(k[1]), exchangeSegment=k[2], instrument="FUTIDX", interval=str(minutes), oi=True, fromDate=a.isoformat(), toDate=(b + dt.timedelta(1)).isoformat()))
        if not j: return None
        n = len(j["timestamp"]); o = j.get("open_interest") or []; return [[float(x or 0) for x in j[q]] for q in ("timestamp", "open", "high", "low", "close", "volume")] + [[float(x or 0) for x in o] if len(o) == n else [0.] * n]
    def past(self, s, k, cp, d, to=None, more=False):
        """One minute candles of an option that has expired, by its place against the index price (k = 0 is at the money): [time, open, high, low, close, volume, strike, index price] as columns, or None."""
        j = self.call("charts/rollingoption", dict(exchangeSegment="BSE_FNO" if s in ("SENSEX", "BANKEX") else "NSE_FNO", interval="1", securityId=str(UND[s]), instrument="OPTIDX", expiryFlag="WEEK", expiryCode=1, strike="ATM" + (f"{k:+d}" if k else ""), drvOptionType="CALL" if cp > 0 else "PUT", requiredData=["open", "high", "low", "close", "volume", "strike", "spot"] + (["oi", "iv"] if more else []), fromDate=d.isoformat(), toDate=((to or d) + dt.timedelta(1)).isoformat())); x = (j.get("data") or {}).get("ce" if cp > 0 else "pe") if j else None
        return [[float(v or 0) for v in x[n]] for n in ("timestamp", "open", "high", "low", "close", "volume", "strike", "spot") + (("oi", "iv") if more else ())] if x and x.get("timestamp") else None
    def under(self, s): return (UND[s], "IDX_I") if s in UND else (self.ids[s], "NSE_EQ") if s in self.ids else (self.com[s][2], "MCX_COMM") if s in MCX and self.com.get(s) else None          # an MCX option stands on its future
    def expiries(self, s):
        self.master(); u = self.under(s)
        if not u: raise Bad("यह नाम Dhan में नहीं")
        c = self.info.setdefault("_x", {}).get(s)
        if c and c[0] == D.now().date(): return c[1]
        X = sorted(dt.date.fromisoformat(x) for x in self.call("optionchain/expirylist", dict(UnderlyingScrip=u[0], UnderlyingSeg=u[1]))["data"]); self.info["_x"][s] = (D.now().date(), X); return X
    def chain(self, s, e):
        """(underlying price, {(strike, side): price, bid, ask, OI, change in OI, volume, IV}) of one expiry, live."""
        self.master(); u = self.under(s)
        if not u: raise Bad("यह नाम Dhan में नहीं")
        j = self.call("optionchain", dict(UnderlyingScrip=u[0], UnderlyingSeg=u[1], Expiry=e.isoformat()))["data"]; C = {}; f = lambda x, k: float(x.get(k) or 0)
        for K, v in j["oc"].items():
            for t, cp in (("ce", 1), ("pe", -1)):
                x = v.get(t)
                if x: C[float(K), cp] = dict(p=f(x, "last_price"), bid=f(x, "top_bid_price"), ask=f(x, "top_ask_price"), oi=f(x, "oi"), ch=f(x, "oi") - f(x, "previous_oi"), v=f(x, "volume"), iv=f(x, "implied_volatility"))
        if len(C) < 10 or not j.get("last_price"): raise Bad("option chain ख़ाली")
        return float(j["last_price"]), C
    def view(self):
        """For the screen. Never the token, not even a part of it."""
        t = self.k.get("tok"); c = self.k.get("cid", ""); return dict(auto=bool(self.k.get("sec")), on=bool(t), ok=bool(t) and time.time() - self.ok_at < 1800 and not self.err, cid="•" * max(0, len(c) - 3) + c[-3:] if c else None, err=self.err, at=self.ok_at or None, n=self.n, plan=self.plan(), until=self.info.get("dataValidity"), mcx={y: f"{v[0]} {v[1]:%d-%m-%Y}" for y, v in self.com.items() if v})
