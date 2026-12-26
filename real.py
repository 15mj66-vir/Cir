"""Real orders at Dhan, in the owner's own account. The only file of this app that can send one.
Every order starts with his finger: he fills the ticket, the app shows cost, largest loss and every check, and his yes sends exactly that. No agent, strategy, voice order or timer can open a trade here.
Entry, stop loss and target go to Dhan together as one Super Order, so the stop rests at Dhan even when this server is down. Same-day (INTRADAY) trades only; options are only bought.
An answer that did not arrive is never answered by sending again: the order is looked up at Dhan by its own number first."""
import csv, datetime as dt, ipaddress, json, math, os, re, secrets, sqlite3, threading, time, traceback
import requests
import data as D
from angel import gate
BASE = "https://api.dhan.co/v2/"; MASTER = "https://images.dhan.co/api-data/api-scrip-master.csv"
WRITE = (("POST", r"super/orders"), ("PUT", r"super/orders/\d+"), ("DELETE", r"super/orders/\d+/(ENTRY|TARGET|STOP_LOSS)_LEG"), ("POST", r"orders"), ("DELETE", r"orders/\d+"), ("POST", r"ip/setIP"))
READ = (("GET", r"super/orders|orders|positions|fundlimit|ip/getIP|profile"), ("POST", r"margincalculator"))
# the owner's limits (22 and 26 Dec 2026): 0.5% of the capital and Rs 5,000 a trade, 1.5% and Rs 5,000 a day, two trades a day, at least 1:2
SHARE, ONE, DSHARE, DAY, MAXN, RR = .005, 5000., .015, 5000., 2, 2.
MULT = dict(GOLD=100, GOLDM=10, GOLDTEN=1, GOLDGUINEA=1, GOLDPETAL=1, SILVER=30, SILVERM=5, SILVERMIC=1, CRUDEOIL=100, CRUDEOILM=10, NATURALGAS=1250, NATGASMINI=250)          # rupees per point of one MCX lot
NEAR = dict(EQ=.01, FUT=.007, OPT=.05, COM=.007); SLIP = dict(EQ=.001, FUT=.0005, OPT=.02, COM=.0007)
DEAD = ("REJECTED", "CANCELLED", "EXPIRED"); GONE = ("DH-907",)
WAIT, ASK = 120, 60          # seconds an unfilled entry rests; seconds a shown ticket stays valid
class No(Exception): pass          # Dhan said no, or was never reached: nothing exists there
class Unknown(Exception): pass          # it may or may not have arrived
num = lambda x: float(x or 0)
def tick(p, t, up=None):
    n = p / t; return round((round(n) if up is None else math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)) * t, 4)
def charges(k, side, v1, v2):
    """Rough brokerage, tax and fees of a round trip; v1 entry value, v2 exit value."""
    b, s = (v1, v2) if side > 0 else (v2, v1); br = 40. if k == "OPT" else sum(min(20., v * .0003) for v in (b, s)); stt, ex, st = dict(EQ=(.00025, .000031, .00003), OPT=(.0015, .00036, .00003), FUT=(.0005, .000019, .00002), COM=(.0001, .000022, .00002))[k]; return br * 1.18 + s * stt + (b + s) * ex * 1.18 + b * st

class Names:
    """Dhan's own list of tradable names, kept in a small file of its own and renewed once a day."""
    def __init__(self, folder): self.p = os.path.join(folder, "dhan_names.db"); self.day = None; self.err = None; self.l = threading.Lock()
    def rows(self, lines):
        t = D.now().date().isoformat()
        for x in csv.DictReader(lines):
            ex, sg, k, s = x["SEM_EXM_EXCH_ID"], x["SEM_SEGMENT"], x["SEM_INSTRUMENT_NAME"], x["SEM_TRADING_SYMBOL"]; e = (x["SEM_EXPIRY_DATE"] or "")[:10]; lot = int(float(x["SEM_LOT_UNITS"] or 1)); tk = float(x["SEM_TICK_SIZE"] or 5) / 100; m = 1
            if "TEST" in s: continue
            if ex == "NSE" and sg == "E" and x["SEM_SERIES"] == "EQ" and k == "EQUITY": seg, kind, und, lab, e = "NSE_EQ", "EQ", s, x["SEM_CUSTOM_SYMBOL"] or s, ""
            elif e < t: continue
            elif sg == "D" and (ex == "NSE" and k in ("OPTSTK", "OPTIDX", "FUTSTK", "FUTIDX") or ex == "BSE" and k in ("OPTIDX", "FUTIDX") and s.startswith(("SENSEX-", "BANKEX-"))): seg, kind, und, lab = ex + "_FNO", k[:3], re.sub(r"-(?:\d{2})?[A-Z][a-z]{2}\d{4}-.*$", "", s), x["SEM_CUSTOM_SYMBOL"]
            elif ex == "MCX" and k == "FUTCOM" and x["SM_SYMBOL_NAME"] in MULT: seg, kind, und, lab = "MCX_COMM", "COM", x["SM_SYMBOL_NAME"], x["SEM_CUSTOM_SYMBOL"]; m = MULT[und]
            else: continue
            yield int(x["SEM_SMST_SECURITY_ID"]), seg, kind, s, " ".join(lab.split()), und, lot, max(tk, .01), e, m
    def load(self, lines=None):
        d = D.now().date().isoformat()
        if self.day == d: return
        with self.l:
            if self.day == d: return
            t = self.p + ".tmp"
            if os.path.exists(t): os.remove(t)
            if lines is None: r = requests.get(MASTER, headers=D.H, timeout=90, stream=True); r.raise_for_status(); r.encoding = "utf-8"; lines = (l for l in r.iter_lines(decode_unicode=True) if l)
            c = sqlite3.connect(t); c.execute("CREATE TABLE n(id INTEGER,seg TEXT,kind TEXT,sym TEXT,lab TEXT,und TEXT,lot INTEGER,tick REAL,exp TEXT,mult REAL,find TEXT,PRIMARY KEY(seg,id))"); c.executemany("INSERT OR REPLACE INTO n VALUES(?,?,?,?,?,?,?,?,?,?,?)", ((*x, f" {x[3]} {x[4]}".upper()) for x in self.rows(lines))); n = c.execute("SELECT COUNT(*) FROM n WHERE kind='EQ'").fetchone()[0]; c.commit(); c.close()
            if n < 3: raise RuntimeError("Dhan की नामों की सूची अधूरी")
            os.replace(t, self.p); self.day = d; self.err = None
    def q(self, s, *a):
        if not os.path.exists(self.p): return []
        c = sqlite3.connect(self.p); c.row_factory = sqlite3.Row
        try: return [dict(r) for r in c.execute(s, a)]
        finally: c.close()
    def find(self, t):
        W = [dict(CE="CALL", PE="PUT", FUTURE="FUT").get(w, w) for w in re.findall(r"[A-Z0-9&.]+", str(t).upper())][:6]
        if not W: return []
        return self.q(f"SELECT * FROM n WHERE (exp='' OR exp>=?) AND {' AND '.join(['find LIKE ?'] * len(W))} ORDER BY sym!=?, und!=?, find NOT LIKE ?, CASE kind WHEN 'EQ' THEN 0 WHEN 'COM' THEN 1 WHEN 'FUT' THEN 1 ELSE 2 END, exp, length(sym), sym LIMIT 30", D.now().date().isoformat(), *[f"%{w}%" for w in W], W[0], W[0], f"% {W[0]}%")
    def one(self, seg, i): r = self.q("SELECT * FROM n WHERE seg=? AND id=? AND (exp='' OR exp>=?)", str(seg), int(i), D.now().date().isoformat()); return r[0] if r else None
    def share(self, s): r = self.q("SELECT * FROM n WHERE kind='EQ' AND sym=?", s); return r[0] if r else None

class Real:
    def __init__(self, E, folder, http=None):
        self.E, self.s, self.dn = E, E.s, E.dn; self.p = os.path.join(folder, "real.json"); self.n = Names(folder); self.h = http or requests.Session(); self.w = http or requests.Session(); self.lock = threading.RLock(); self.wl = threading.Lock(); self.last = 0.; self.tk = {}; self.ips = None; self.own = None; self.f = None; self.err = None; self.miss = 0; self.said = {}; self.c = {}; self.beat = 0
        try: self.c = json.load(open(self.p))
        except Exception: pass
        self.via()
    def keep(self):
        t = self.p + ".tmp"; fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(self.c, f)
        os.replace(t, self.p)
    # ---------- the road to Dhan ----------
    def via(self):
        """Orders alone leave through the owner's fixed address, when he has given one. Reading needs none."""
        if isinstance(self.w, requests.Session): self.w.trust_env = False if self.c.get("px") else True; self.w.proxies = {"https": self.c["px"]} if self.c.get("px") else {}
    def _send(self, m, path, body=None):
        wr = any(m == a and re.fullmatch(b, path) for a, b in WRITE)
        if not wr and not any(m == a and re.fullmatch(b, path) for a, b in READ): raise No("यह काम इस ऐप में नहीं है")
        k = self.dn.k
        if not k.get("tok"): raise No("Dhan का token नहीं है")
        with self.wl: g = max(0., self.last + .22 - time.time()); self.last = time.time() + g          # under five calls a second; the rule's line is ten orders
        if g: time.sleep(g)
        if body is not None: body = {"dhanClientId": k["cid"], **body}
        try: r = (self.w if wr else self.h).request(m, BASE + path, json=body, headers={"access-token": k["tok"], "client-id": k["cid"], "Accept": "application/json"}, timeout=(8, 15))
        except (requests.exceptions.ConnectTimeout, requests.exceptions.ProxyError) as e: raise No("Static IP वाला रास्ता बंद है" if isinstance(e, requests.exceptions.ProxyError) else "Dhan का सर्वर नहीं मिला")
        except requests.RequestException as e: raise Unknown(type(e).__name__)
        try: j = r.json()
        except ValueError: j = None
        if 200 <= r.status_code < 300: return j if j is not None else {}
        j = j if isinstance(j, dict) else {}; c = str(j.get("errorCode") or ""); w = re.sub(r"[^\w .,:%/()₹-]", "", str(j.get("errorMessage") or j.get("message") or ""))[:140]
        if c in GONE and m == "GET": return []
        if r.status_code >= 500 and wr: raise Unknown(c or str(r.status_code))
        if r.status_code == 401 or c == "DH-901": raise No("Dhan का token पुराना हो गया, नया token डालें")
        if "ip" in re.findall(r"[a-z]+", w.lower()): raise No("Dhan ने इस server का IP नहीं माना। Static IP जाँचें")
        raise No(f"Dhan का जवाब: {w or c or r.status_code}")
    # ---------- fixed address ----------
    def home(self):
        """The address orders leave from, or None when it is not a fixed one. Railway's own address changes, so it never counts."""
        x = self.c.get("px")
        if x: return x.rsplit("@", 1)[1].rsplit(":", 1)[0]
        if any(k.startswith("RAILWAY_") for k in os.environ): return None
        if not self.own or time.time() - self.own[0] > 3600:
            try: self.own = (time.time(), str(ipaddress.IPv4Address(requests.get("https://checkip.amazonaws.com", timeout=6).text.strip())))
            except Exception: return self.own[1] if self.own else None
        return self.own[1]
    def seen(self, fresh=False):
        """The addresses written at Dhan."""
        if fresh or not self.ips or time.time() - self.ips[0] > 900:
            try: j = self._send("GET", "ip/getIP"); self.ips = (time.time(), j if isinstance(j, dict) else {})
            except (No, Unknown): return self.ips[1] if self.ips and not fresh else {}
        return self.ips[1]
    def ipok(self, fresh=False): h = self.home(); j = self.seen(fresh) if h else {}; return bool(h) and h in (j.get("primaryIP"), j.get("secondaryIP"))
    def setpx(self, line):
        """A fixed address of his own that passes orders on (ip:port:name:password)."""
        x = gate(line)
        try: ipaddress.IPv4Address(x.rsplit("@", 1)[1].rsplit(":", 1)[0])
        except ValueError: raise ValueError("लाइन की शुरुआत में static IP के अंक होने चाहिए")
        old = self.c.get("px"); self.c["px"] = x; self.via()
        try: self.w.request("GET", BASE + "profile", json=None, headers={"Accept": "application/json"}, timeout=(8, 12))
        except requests.RequestException: self.c.pop("px"); self.c.update({"px": old} if old else {}); self.via(); raise ValueError("इस static IP से Dhan का सर्वर नहीं मिला। लाइन दोबारा जाँचें")
        self.c.pop("on", None); self.keep(); self.s.log("owner", "असली order के लिए static IP की लाइन डाली"); return "Static IP जुड़ गया। अब इसे Dhan में दर्ज करें।"
    def register(self):
        h = self.home()
        if not h: raise ValueError("पहले पक्का static IP चाहिए। यह server का IP बदलता रहता है")
        if self.ipok(True): return "यह IP Dhan में पहले से दर्ज है।"
        j = self.ips[1] if self.ips else {}
        if j.get("primaryIP") and j.get("secondaryIP"): raise ValueError("Dhan में दोनों IP पहले से दर्ज हैं। Dhan की वेबसाइट से बदलें")
        try: self._send("POST", "ip/setIP", dict(ip=h, ipFlag="SECONDARY" if j.get("primaryIP") else "PRIMARY"))
        except No as e: raise ValueError(str(e))
        except Unknown: pass
        if not self.ipok(True): raise ValueError("Dhan में IP अभी दर्ज नहीं दिखा। एक मिनट बाद देखें")
        self.s.log("owner", f"Static IP {h} Dhan में दर्ज किया"); return f"{h} Dhan में दर्ज हो गया। अब यह 7 दिन तक नहीं बदलेगा।"
    # ---------- the lock ----------
    def on(self): return self.c.get("on") == D.now().date().isoformat()
    def why(self):
        """What still stands between him and a real order, in order. Empty when the road is open."""
        W = []
        if not self.dn.k.get("tok"): W.append("Dhan का token डालें")
        elif self.dn.err and "token" in self.dn.err: W.append("Dhan का token पुराना है, नया डालें")
        if not self.home(): W.append("पक्का static IP चाहिए")
        elif not self.ipok(): W.append("Static IP Dhan में दर्ज नहीं है")
        if not self.on(): W.append("असली order का ताला बंद है")
        if self.E.killed(): W.append(self.E.killed())
        return W
    def unlock(self, yes):
        if not yes: self.c.pop("on", None); self.tk.clear(); self.keep(); self.s.log("owner", "असली order का ताला बंद किया"); return "ताला बंद। अब नया असली order नहीं जाएगा। खुले सौदों की रखवाली चलती रहेगी।"
        w = [x for x in self.why() if "ताला" not in x]
        if w: raise ValueError(w[0])
        self.c["on"] = D.now().date().isoformat(); self.keep(); self.s.log("owner", "असली order का ताला आज के लिए खोला"); return "ताला आज के लिए खुल गया। रात 12 बजे अपने आप बंद हो जाएगा।"
    # ---------- the ticket ----------
    def quote(self, x):
        """Dhan's price of this very contract now, with its best bid and ask and the day's limits."""
        try: j = self.dn.call("marketfeed/quote", {x["seg"]: [x["id"]]})["data"]; q = (j.get(x["seg"]) or {}).get(str(x["id"])) or {}
        except Exception as e: raise ValueError(f"Dhan से भाव नहीं आया: {e}" if type(e).__name__ == "Bad" else "Dhan से भाव नहीं आया")
        d = q.get("depth") or {}; g = lambda k: num(((d.get(k) or [{}])[0] or {}).get("price")); return dict(p=num(q.get("last_price")), at=self.dn.when(q.get("last_trade_time")), bid=g("buy"), ask=g("sell"), lo=num(q.get("lower_circuit_limit")), up=num(q.get("upper_circuit_limit")))
    def open_(self, x):
        n = D.now(); t = n.time(); m = n.hour * 60 + n.minute
        if x["seg"] == "MCX_COMM": return D.mcx_open(n) and 545 <= m < self.end(x) - 40
        return D.nse_open(n) and t >= dt.time(9, 16) and m < 885
    def end(self, x):
        """The minute of the day at which an open trade is closed by the app, before the broker does it for a fee."""
        if x["seg"] != "MCX_COMM": return 910
        n = D.now(); return 1390 if D._us_dst(n.date()) else 1415
    def money(self, fresh=False):
        if fresh or not self.f or time.time() - self.f["at"] > 25:
            f = self._send("GET", "fundlimit"); P = self._send("GET", "positions") or []; P = P if isinstance(P, list) else []; self.f = dict(at=time.time(), free=num(f.get("availabelBalance") or f.get("availableBalance")), used=num(f.get("utilizedAmount")), day=sum(num(p.get("realizedProfit")) + num(p.get("unrealizedProfit")) for p in P), pos=P)
        return self.f
    def P(self, st=("OPENING", "OPEN", "CLOSING")): return [p for k in st for p in self.s.pos("REAL", k)]
    def limits(self, f): eq = f["free"] + f["used"]; return min(ONE, SHARE * eq), min(DAY, DSHARE * eq)
    def check(self, j):
        """Everything about one ticket: numbers, every check, and whether it may go. Sends nothing."""
        x = self.n.one(j.get("seg"), int(num(j.get("id"))))
        if not x: raise ValueError("यह नाम सूची में नहीं है")
        side = -1 if str(j.get("side")) == "-1" else 1; k = x["kind"]; t = x["tick"]; lots = int(num(j.get("lots"))); q = self.quote(x); f = self.money(True)
        px = tick(num(j.get("price")) or (q["ask"] if side > 0 else q["bid"]) or q["p"], t); st = tick(num(j.get("stop")), t); d = (px - st) * side
        if px <= 0: raise ValueError("अभी कोई भाव नहीं है")
        if lots < 1: raise ValueError("मात्रा डालें")
        if st <= 0: raise ValueError("Stop loss के बिना order नहीं जाएगा")
        if d <= 0: raise ValueError("ख़रीद में stop भाव से नीचे और बिक्री में ऊपर होना चाहिए")
        tg = tick(num(j.get("target")) or px + side * RR * d, t, side > 0); qty = lots * x["lot"]; u = qty * x["mult"]; val = px * u; fee = charges(k, side, val, abs(st) * u); loss = d * u + st * SLIP[k] * u + fee; gain = abs(tg - px) * u - fee; cap, day = self.limits(f); O = self.P(); today = D.now().date().isoformat(); n = sum(p["day"] == today for p in O + self.P(("CLOSED",))); risk = sum(p["loss"] for p in O); age = time.time() - q["at"] if q["at"] else 1e9; C = []
        def c(n_, ok, w): C.append(dict(n=n_, ok=bool(ok), w=w))
        w = self.why(); c("रास्ता", not w, "; ".join(w) or "token, static IP और ताला ठीक")
        c("बाज़ार", self.open_(x), "खुला है" if self.open_(x) else "अभी नया सौदा नहीं: NSE में 9:16 से 14:45, MCX में बंद होने से एक घंटा पहले तक")
        c("ताज़ा भाव", age < (300 if k == "OPT" else 90), f"आख़िरी सौदा {age:.0f} सेकंड पहले" if age < 1e6 else "आख़िरी सौदे का समय नहीं मिला")
        c("Order का भाव", abs(px / q["p"] - 1) <= NEAR[k] if q["p"] else 0, f"बाज़ार ₹{q['p']:,.2f}, आपका ₹{px:,.2f}")
        c("दिन की सीमा (circuit)", (not q["lo"] or min(px, st) >= q["lo"]) and (not q["up"] or max(px, st) <= q["up"]), f"₹{q['lo']:,.2f} से ₹{q['up']:,.2f}")
        if k == "OPT": c("सिर्फ़ ख़रीद", side > 0, "option बेचने में नुकसान की सीमा नहीं होती, इसलिए यहाँ बंद है" if side < 0 else "option ख़रीद"); s = (q["ask"] - q["bid"]) / q["p"] if q["ask"] and q["bid"] and q["p"] else 1; c("ख़रीद-बिक्री का अंतर", s <= .05, f"{s * 100:.1f}% (5% तक ठीक)" if s < 1 else "ख़रीदार या बेचने वाला नहीं दिखा")
        if k == "EQ": b = self.E.tight(x["sym"]); c("शेयर की circuit", not b, b or "ठीक"); c("Stop की दूरी", .001 <= d / px <= .05, f"{d / px * 100:.1f}% (5% तक)")
        elif k == "OPT": c("Stop की दूरी", .03 <= d / px <= .6, f"premium का {d / px * 100:.0f}%")
        else: c("Stop की दूरी", .0008 <= d / px <= .03, f"{d / px * 100:.2f}% (3% तक)")
        c("जोखिम और फ़ायदा", abs(tg - px) >= RR * d - t * 1.01, f"1:{abs(tg - px) / d:.1f}, कम से कम 1:2")
        c("एक सौदे का नुकसान", loss <= cap, f"₹{loss:,.0f}, सीमा ₹{cap:,.0f} (पूँजी का 0.5%, ज़्यादा से ज़्यादा ₹5,000)")
        c("आज का नुकसान", max(0, -f["day"]) + risk + loss <= day, f"आज {f['day']:+,.0f}, खुला जोखिम ₹{risk:,.0f}, सीमा ₹{day:,.0f}")
        c("आज के सौदे", n < MAXN, f"{n} हो चुके, सीमा {MAXN}")
        hit = any(p["sec"] == x["id"] and p["seg"] == x["seg"] for p in O) or any(str(p.get("securityId")) == str(x["id"]) and p.get("exchangeSegment") == x["seg"] and num(p.get("netQty")) for p in f["pos"]); c("दोहरा सौदा", not hit, "इसमें पहले से सौदा खुला है" if hit else "नहीं")
        try: m = self._send("POST", "margincalculator", dict(exchangeSegment=x["seg"], transactionType="BUY" if side > 0 else "SELL", quantity=qty, productType="INTRADAY", securityId=str(x["id"]), price=px, triggerPrice=0)); need = num(m.get("totalMargin")); free = f["free"]
        except (No, Unknown) as e: need = free = 0; c("पैसा", 0, f"Dhan से margin नहीं आया: {e}")
        else:
            c("पैसा", 0 < need <= free, f"चाहिए ₹{need:,.0f}, खाते में ₹{free:,.0f}")
            if k in ("FUT", "COM"): c("Lot का मिलान", .02 <= need / val <= 1.2, f"margin सौदे की क़ीमत का {need / val * 100:.0f}%")
        dr = side * (-1 if k == "OPT" and " PUT" in x["find"] else 1); m = self.E.room.meet(x["und"] or x["sym"], dr, "day", "आप"); c("चार्ट रिपोर्ट", m, f"{m['f']} एजेंट साथ, {m['g']} ख़िलाफ़" if m else "इसका चार्ट पढ़ा नहीं जा सका; रिपोर्ट के बिना order नहीं")
        jump = tick(d / 2, t, True) if j.get("trail", True) else 0.
        return dict(x=x, side=side, lots=lots, qty=qty, price=px, stop=st, target=tg, jump=jump, val=val, need=need, free=free, loss=round(loss), full=round(val) if k == "OPT" else None, gain=round(gain), fee=round(fee), be=tick(px + side * fee / u, t, side > 0), ltp=q["p"], room=m and dict(ok=m["ok"], f=m["f"], g=m["g"], why=m["why"], kn=m["kn"], at=m["at"], talk=m["talk"][1:]), checks=C, ok=all(z["ok"] for z in C))
    def ticket(self, j):
        v = self.check(j)
        if v["ok"]: t = secrets.token_urlsafe(18); self.tk = {k: z for k, z in self.tk.items() if z["till"] > time.time()}; self.tk[t] = dict(till=time.time() + ASK, j=dict(seg=v["x"]["seg"], id=v["x"]["id"], side=v["side"], lots=v["lots"], price=v["price"], stop=v["stop"], target=v["target"], trail=v["jump"] > 0)); v = {**v, "t": t, "sec": ASK}
        return v
    def go(self, t):
        """His yes. The ticket works once, for a minute; every check is made again at this moment."""
        with self.lock:
            a = self.tk.pop(str(t), None)
            if not a or a["till"] < time.time(): raise ValueError("यह order पुराना हो गया, कुछ नहीं भेजा। दोबारा जाँचें")
            v = self.check(a["j"]); bad = next((c for c in v["checks"] if not c["ok"]), None)
            if bad: raise ValueError(f"नहीं भेजा। {bad['n']}: {bad['w']}")
            x = v["x"]; p = dict(sym=x["sym"], label=x["lab"], sec=x["id"], seg=x["seg"], kind=x["kind"], side=v["side"], lots=v["lots"], qty=v["qty"], mult=x["mult"], tick=x["tick"], price=v["price"], stop=v["stop"], stop0=v["stop"], target=v["target"], jump=v["jump"], loss=v["loss"], need=v["need"], room=v["room"], have=0, entry=None, ltp=v["ltp"], oid=None, cor="IT" + secrets.token_hex(8), day=D.now().date().isoformat(), at=time.time(), say="भेज रहे हैं", log=[], miss=0)
            p["id"] = self.s.addpos(p, "REAL", "OPENING"); p["status"] = "OPENING"; w = f"{'ख़रीद' if p['side'] > 0 else 'बिक्री'}: {p['label']}, {p['qty']} @ ₹{p['price']:,.2f}, stop ₹{p['stop']:,.2f}, target ₹{p['target']:,.2f}"; self.s.log("owner", "असली order की हाँ: " + w)
            try: r = self._send("POST", "super/orders", dict(correlationId=p["cor"], transactionType="BUY" if p["side"] > 0 else "SELL", exchangeSegment=p["seg"], productType="INTRADAY", orderType="LIMIT", securityId=str(p["sec"]), quantity=p["qty"], price=p["price"], targetPrice=p["target"], stopLossPrice=p["stop"], trailingJump=p["jump"]))
            except No as e: self.end_(p, "CANCELLED", str(e)); raise ValueError(f"Order नहीं लगा। {e}")
            except Unknown as e: r = {}
            p["oid"] = str(r.get("orderId") or "") or None
            if str(r.get("orderStatus")) == "REJECTED": self.end_(p, "CANCELLED", "Dhan ने order अस्वीकार किया"); raise ValueError("Dhan ने order अस्वीकार किया। वजह Dhan ऐप की order book में दिखेगी")
            self.step(p, "Dhan को मिल गया, भरने का इंतज़ार" if p["oid"] else "जवाब नहीं आया। Dhan की सूची में खोज रहे हैं, दोबारा नहीं भेजेंगे"); return p["say"]
    # ---------- keeping watch ----------
    def step(self, p, w):
        if p["say"] != w: p["say"] = w; p["log"] = (p["log"] + [[time.time(), w]])[-40:]; self.s.log("trade", f"असली {p['label']}: {w}")
        self.s.put(p)
    def tell(self, p, w, again=300):
        k = (p["id"], w[:30])
        if time.time() - self.said.get(k, 0) > again: self.said[k] = time.time(); self.E.note(f"असली सौदा: {p['label']}", w)
    def end_(self, p, st, w, px=None):
        p["status"] = st; p["closed"] = time.time(); p["xw"] = w
        if st == "CLOSED":
            p["exit"] = px; u = p["have"] * p["mult"]; p["fee"] = charges(p["kind"], p["side"], p["entry"] * u, px * u); p["pnl"] = (px - p["entry"]) * p["side"] * u - p["fee"]; w = f"बंद ₹{px:,.2f} पर, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f} (खर्च अनुमान से)। {w}"
        self.f = None; self.step(p, w); self.tell(p, w)
    def leave(self, p, w):
        """Out of a trade: first both resting legs are taken back, then what is really held is sold. Never held up by lock, limit or Kill Switch."""
        if p["status"] == "CLOSING": return
        p["status"] = "CLOSING"; p["xw"] = w; p["x"] = dict(n=0, t=0, leg=0); self.step(p, "बंद कर रहे हैं: " + w)
    def close(self, i, w="आपने बंद किया"):
        with self.lock:
            p = next((p for p in self.P() if p["id"] == int(i)), None)
            if not p: raise ValueError("यह सौदा पहले ही बंद है")
            self.leave(p, w)
        return "बंद करने का आदेश ले लिया।"
    def tighten(self, i, px):
        with self.lock:
            p = next((p for p in self.P(("OPEN",)) if p["id"] == int(i)), None)
            if not p: raise ValueError("यह सौदा खुला नहीं है")
            v = tick(num(px), p["tick"]); s = p["side"]
            if (v - p["stop"]) * s <= 0: raise ValueError("Stop सिर्फ़ फ़ायदे की तरफ़ खिसकता है, पीछे नहीं")
            if (p["ltp"] - v) * s <= 0: raise ValueError("Stop अभी के भाव से आगे नहीं हो सकता")
            try: self._send("PUT", f"super/orders/{p['oid']}", dict(orderId=p["oid"], legName="STOP_LOSS_LEG", stopLossPrice=v, trailingJump=p["jump"]))
            except (No, Unknown) as e: raise ValueError(f"Stop नहीं बदला। {e}")
            p["stop"] = v; self.step(p, f"आपने stop ₹{v:,.2f} किया"); return p["say"]
    def watch(self):
        """One look at Dhan's own book for every living trade. Facts come only from there."""
        with self.lock:
            A = self.P() + [p for p in self.P(("CANCELLED",)) if p.get("lost") and time.time() - p["at"] < 900]
            if not A: self.miss = 0; return
            if self.E.emergency():
                for p in A:
                    if p["status"] in ("OPENING", "OPEN"): self.leave(p, "आपातकालीन बंदी")
            try: B = self._send("GET", "super/orders"); O = self._send("GET", "orders") if any(p["status"] == "CLOSING" for p in A) else []; self.err = None; self.miss = 0
            except (No, Unknown) as e:
                self.err = f"Dhan से हाल नहीं आया: {e}"; self.miss += 1
                if self.miss >= 5: self.tell(A[0], f"{self.err}। Stop Dhan के पास लगा है; Dhan ऐप में एक बार देख लें", 900)
                return
            B, O = ([z for z in y if isinstance(z, dict)] if isinstance(y, list) else [] for y in (B, O))
            for p in A:
                try: self.look(p, B, O)
                except (No, Unknown, ValueError) as e: p["note"] = str(e)[:160]; self.s.put(p)
    def look(self, p, B, O):
        x = next((z for z in B if p["oid"] and str(z.get("orderId")) == p["oid"] or z.get("correlationId") == p["cor"]), None); now = time.time()
        if not x:
            if p["status"] == "CANCELLED": return
            p["miss"] += 1
            if not p["oid"] and p["miss"] >= 6 and now - p["at"] > 60: p["lost"] = 1; self.end_(p, "CANCELLED", "Dhan की सूची में यह order नहीं है, यानी वहाँ पहुँचा ही नहीं"); return
            if p["oid"] and p["miss"] >= 10: self.tell(p, "यह order Dhan की सूची में नहीं दिख रहा। Dhan ऐप में देखें", 1800)
            return self.s.put(p)
        if p["status"] == "CANCELLED": p["status"] = "OPENING"; p.pop("lost", None)
        p["miss"] = 0; p["oid"] = str(x.get("orderId") or p["oid"]); st = str(x.get("orderStatus")); f = int(num(x.get("filledQty"))) or (p["qty"] if st in ("TRADED", "CLOSED", "TRIGGERED") else 0); L = {str(l.get("legName")): l for l in x.get("legDetails") or []}; sl, tg = L.get("STOP_LOSS_LEG") or {}, L.get("TARGET_LEG") or {}; p["ltp"] = num(x.get("ltp")) or p["ltp"]
        if f:
            p["entry"] = num(x.get("averageTradedPrice")) or p["entry"] or p["price"]
            if f != p["have"]:
                p["have"] = f; p["full"] = p.get("full") or now
                if p["status"] == "OPENING": p["status"] = "OPEN"
                if p["status"] == "OPEN": w = f"{'पूरा' if f >= p['qty'] else 'आंशिक'} भरा: {f} @ ₹{p['entry']:,.2f}"; self.step(p, w); self.tell(p, w)
        elif st in DEAD: return self.end_(p, "CANCELLED", str(x.get("omsErrorDescription") or "")[:140] or {"REJECTED": "Dhan या एक्सचेंज ने अस्वीकार किया", "CANCELLED": "रद्द हुआ, कुछ नहीं ख़रीदा-बेचा", "EXPIRED": "समय पूरा, भरा नहीं"}[st])
        for l, w in ((sl, "Stop loss लगा"), (tg, "Target पूरा")):
            if f and l.get("orderStatus") == "TRADED": return self.end_(p, "CLOSED", w, num(l.get("averageTradedPrice")) or num(l.get("price")) or num(l.get("triggerPrice")) or p["ltp"])
        if num(sl.get("triggerPrice")) and num(sl["triggerPrice"]) != p["stop"]:
            if p["status"] == "OPEN": p["stop"] = num(sl["triggerPrice"]); self.step(p, f"Stop ₹{p['stop']:,.2f} पर आया")
        if not f:
            if p["status"] == "CLOSING" or now - p["at"] > WAIT:
                if now - p.get("cx", 0) > 6: p["cx"] = now; self._send("DELETE", f"super/orders/{p['oid']}/ENTRY_LEG"); self.step(p, "भरा नहीं, order वापस ले रहे हैं")
            return self.s.put(p)
        if p["status"] == "OPEN":
            n = D.now(); alive = sl and sl.get("orderStatus") not in DEAD
            if st == "CLOSED" and not alive and self.held(p) == 0: return self.gone(p, "Dhan में बंद हो चुका है")
            if not alive and now - p["full"] > 20: self.tell(p, "Stop loss Dhan पर नहीं दिखा, इसलिए सौदा बंद कर रहे हैं"); self.leave(p, "Dhan पर stop loss नहीं था")
            elif n.date().isoformat() != p["day"] or n.hour * 60 + n.minute >= self.end(p): self.leave(p, "दिन पूरा, सौदा उसी दिन बंद")
            else:
                if now - p.get("hc", p["full"]) > 30:
                    p["hc"] = now; p["zero"] = 0 if self.held(p) else p.get("zero", 0) + 1
                    if p["zero"] >= 2: self.leave(p, "Dhan ऐप से बंद हुआ")          # closed by hand elsewhere: the resting stop would otherwise open a new trade
                if p["status"] == "OPEN": return self.s.put(p)
        self.out(p, st, sl, tg, O)
    def held(self, p):
        """What the account really holds of this contract, on this trade's side."""
        self.f = None; n = sum(num(z.get("netQty")) for z in self.money(True)["pos"] if str(z.get("securityId")) == str(p["sec"]) and z.get("exchangeSegment") == p["seg"] and z.get("productType") == "INTRADAY"); return int(min(p["have"], max(0, n * p["side"])))
    def gone(self, p, w):
        z = next((z for z in self.money()["pos"] if str(z.get("securityId")) == str(p["sec"]) and z.get("exchangeSegment") == p["seg"] and z.get("productType") == "INTRADAY"), {}); self.end_(p, "CLOSED", w, num(z.get("sellAvg" if p["side"] > 0 else "buyAvg")) or p["ltp"])
    def out(self, p, st, sl, tg, O):
        """One step of leaving at each look. The next step waits until Dhan's book shows that the last one is done, so nothing is ever sold twice."""
        a, now = p["x"], time.time(); rest = [n for n, l in (("TARGET_LEG", tg), ("STOP_LOSS_LEG", sl)) if l and l.get("orderStatus") not in DEAD]
        if st in ("TRANSIT", "PENDING", "PART_TRADED", "MODIFIED"): rest.insert(0, "ENTRY_LEG")          # the part not yet filled comes back first
        if rest:
            if now - a["leg"] > 5:
                a["leg"] = now; a["tries"] = a.get("tries", 0) + 1; self.s.put(p)
                for n in rest:
                    try: self._send("DELETE", f"super/orders/{p['oid']}/{n}")
                    except (No, Unknown) as e: p["note"] = str(e)[:160]
                if a["tries"] >= 4: self.tell(p, "Stop और target वापस नहीं हो रहे, इसलिए सौदा अभी खुला है। Dhan ऐप से बंद करें", 120)
            return self.s.put(p)
        o = next((z for z in O if a.get("oid") and str(z.get("orderId")) == a["oid"] or a.get("cor") and z.get("correlationId") == a["cor"]), None) if a.get("cor") else None
        if o:
            s = str(o.get("orderStatus")); a["oid"] = str(o.get("orderId"))
            if s == "TRADED" and self.held(p) == 0: return self.end_(p, "CLOSED", p["xw"], num(o.get("averageTradedPrice")) or p["ltp"])
            if s == "TRADED" and now - a["t"] < 60: return self.s.put(p)          # sold; the list of holdings is a little behind
            if s not in DEAD + ("TRADED",):
                if now - a["t"] > 15 and now - a.get("cx", 0) > 5: a["cx"] = now; self.s.put(p); self._send("DELETE", f"orders/{a['oid']}")
                return self.s.put(p)
        elif a.get("cor") and now - a["t"] < 30: return self.s.put(p)          # sent, and not yet in the book: wait, never send a second one beside it
        if now - a["t"] < min(30, 2 + 4 * a["n"]): return self.s.put(p)
        n = self.held(p)
        if n == 0: return self.gone(p, p["xw"])
        if a["n"] >= 3: self.tell(p, f"{n} अब भी खुला है, और stop भी हट चुका है। Dhan ऐप से तुरंत बंद करें; ऐप कोशिश कर रहा है", 60)
        q = self.quote(p | dict(id=p["sec"])); s = -p["side"]; b = (q["bid"] if s < 0 else q["ask"]) or q["p"]; px = tick(b * (1 + s * (.002 if p["kind"] != "OPT" else .02) * (a["n"] + 1)), p["tick"], s > 0); px = min(max(px, q["lo"] or 0, p["tick"]), q["up"] or 1e12)
        a.update(n=a["n"] + 1, t=now, cor="IX" + secrets.token_hex(8), oid=None); self.s.put(p)
        try: r = self._send("POST", "orders", dict(correlationId=a["cor"], transactionType="BUY" if s > 0 else "SELL", exchangeSegment=p["seg"], productType="INTRADAY", orderType="LIMIT", validity="DAY", securityId=str(p["sec"]), quantity=n, price=px, triggerPrice=0, disclosedQuantity=0, afterMarketOrder=False)); a["oid"] = str(r.get("orderId") or "") or None
        except No as e: a["cor"] = None; p["note"] = str(e)[:160]; self.tell(p, f"बंद करने का order नहीं गया: {e}", 60)
        except Unknown: pass
        self.step(p, f"बंद करने का order: {n} @ ₹{px:,.2f}")
    def run(self):
        time.sleep(15)
        while True:
            try: self.n.load()
            except Exception as e: self.n.err = type(e).__name__
            t = time.time()
            while time.time() - t < 1800:
                try: self.watch(); self.beat = time.time(); self.E.err.pop("असली order", None)
                except Exception as e: self.E.err["असली order"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
                time.sleep(3 if self.P() else 15)
    # ---------- the screen ----------
    def ideas(self):
        """Today's own paper purchases of shares, to start a ticket from. Those rules hold for days; a real trade here ends the same day."""
        d = D.now().date().isoformat(); R = {}
        for p in self.s.pos("MAIN", "OPEN") + self.s.pos("ARENA", "OPEN"):
            if p.get("mkt") == "EQ" and p.get("day") == d and p["sym"] not in R:
                x = self.n.share(p["sym"])
                if x: R[p["sym"]] = dict(seg=x["seg"], id=x["id"], lab=x["lab"], sym=x["sym"], lot=1, kind="EQ", tick=x["tick"], stop=round(p["stop"], 2), why=str(p.get("sname") or p.get("why") or "")[:90])
        return list(R.values())[:12]
    def view(self):
        """For the screen. Never the token or the password of the fixed address."""
        k = self.dn.k; h = self.home(); f = None
        if k.get("tok"):
            try: f = self.money()
            except (No, Unknown) as e: self.err = str(e)
        cap, day = self.limits(f) if f else (0, 0); u = lambda p: {z: p.get(z) for z in ("id", "label", "side", "qty", "lots", "price", "entry", "have", "stop", "target", "ltp", "loss", "say", "status", "at", "closed", "pnl", "exit", "xw", "note", "log")} | dict(pnl=p.get("pnl") if p["status"] in ("CLOSED", "CANCELLED") else (p["ltp"] - p["entry"]) * p["side"] * p["have"] * p["mult"] if p.get("entry") else None)
        return dict(on=self.on(), why=self.why(), tok=bool(k.get("tok")), home=h, fixed=bool(h), px=bool(self.c.get("px")), reg=self.ipok() if h else False, ips=[z for z in ((self.ips or (0, {}))[1].get("primaryIP"), (self.ips or (0, {}))[1].get("secondaryIP")) if z], f=dict(free=f["free"], used=f["used"], day=f["day"]) if f else None, cap=cap, day=day, maxn=MAXN, open=[u(p) for p in self.P()], done=[u(p) for p in sorted(self.P(("CLOSED", "CANCELLED")), key=lambda p: -p["at"])[:20]], ideas=self.ideas(), err=self.err, names=bool(self.n.day), ready=self.E.ready(self.E.account()))
