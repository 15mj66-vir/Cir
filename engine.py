"""The brain: nightly scan -> proposal -> owner's YES -> entry -> automatic stop, trailing and exit.
No AI model is in this path; every exit is a fixed rule. All state lives in the database, so a restart resumes."""
import datetime as dt, json, math, os, threading, time, uuid
import learn, market as mk, quant, radar, strategies as st
import five, trailing, intraday, livefeed, scanner, hub, hlink, folio
import numpy as np
from dhan import Dhan, DhanError, Unknown, FINAL

RISK, DAY_LOSS, MAX_POS, MAX_OPEN_RISK, MAX_NOTIONAL, MAX_TOTAL = 0.005, 0.015, 10, 0.05, 0.20, 1.0
PAPER_OPT, PAPER_OPT_RISK = 5, 0.025   # paper only: a separate place for option trades
MODES = ("paper", "manual", "live")
TRY_WAIT = float(os.environ.get("MM_ORDER_WAIT", "6"))

class Refuse(Exception): pass

def tick(p, t, up): return round((math.ceil if up else math.floor)(p / t - (1e-6 if up else -1e-6)) * t, 2)

def cost(inst, side, price, qty):
    if inst["kind"] == "EQ":
        v = price * qty; return v * (0.00115 if side == "BUY" else 0.001) + v * 0.0000363 + (15.93 if side == "SELL" else 0)
    c = 0
    for g, p in zip([l["g"] for l in inst["legs"]], price if isinstance(price, list) else [price]):
        sells = (g > 0) == (side == "SELL"); c += 23.6 + abs(p) * qty * (0.00045 + (0.0015 if sells else 0))
    return c

class Engine:
    def __init__(self, store, notify=lambda *a: None):
        self.s, self.notify = store, notify
        self.lock = threading.RLock(); self.dhan = None; self.bars = {}; self.scanning = False
        self.zone = {}; self.hist = {}; self.today = {}; self.spot = {}; self.done_bar = {}; self.quotes = {}; self.err = {}; self.beat = 0; self.stop_flag = False; self.radar = None; self.server_ip = None; self.ips = None
        self.feed = livefeed.LiveFeed({k: v['id'] for k, v in {**scanner.UNI, **mk.INST}.items()}); self.sc = scanner.Scanner(self); self.hub = hub.Hub(self); self.hedge = hlink.make(self); self.folio = folio.Folio(self)
        st.MIN_RR = float(self.s.get("min_rr", st.MIN_RR))
        self.load_dhan()

    # ---------- settings ----------
    def mode(self): return self.s.get("mode", "paper")
    def capital(self): return float(self.s.get("capital", 2_000_000))
    def alert(self, text, level="alert"):
        self.s.log(text, level); self.notify("Money Making", text)
    def load_dhan(self):
        c, t = self.s.get("dhan_client"), self.s.secret_get("dhan_token")
        self.dhan = Dhan(c, t, os.environ.get("MM_DHAN", "https://api.dhan.co/v2"), os.environ.get("MM_DHAN_PROXY")) if c and t else None
    def dhan_ok(self):
        i = self.s.get("dhan_info") or {}
        return bool(self.dhan and i.get("ok") and (i.get("exp") is None or i["exp"] > time.time()))
    def check_dhan(self):
        """Verify the token, data plan, funds and registered IP. Each result is shown to the owner."""
        i = dict(ok=False, exp=self.dhan.expiry(), at=time.time())
        try:
            p = self.dhan.profile(); i["ok"] = True
            if str(p.get("dhanClientId") or self.dhan.cid) != self.dhan.cid: i["ok"] = False; i["error"] = "Client ID और token अलग खाते के हैं"
            i["segments"] = p.get("activeSegment"); i["ddpi"] = p.get("ddpi")
        except DhanError as e: i["error"] = "Token गलत है या पुराना हो गया" if e.code in ("DH-901", "401", "403") else str(e)
        if i["ok"]:
            for k, f in (("funds", self.dhan.funds), ("data", lambda: bool(self.dhan.quotes(["NSE_EQ:2885"]))), ("ips", self.dhan.registered_ips)):
                try: i[k] = f()
                except DhanError as e: i[k] = None if k != "data" else False; i[k + "_error"] = str(e)
        self.s.set("dhan_info", i); return i
    def find_ip(self):
        try:
            import requests; p = os.environ.get("MM_DHAN_PROXY"); self.server_ip = requests.get("https://api.ipify.org", timeout=6, proxies=dict(http=p, https=p) if p else None).text.strip()
        except Exception: self.server_ip = None
    def live_checks(self):
        i = self.s.get("dhan_info") or {}
        return [("Dhan token चालू है", self.dhan_ok()), ("Dhan का live data चालू है", bool(i.get("data"))),
                ("Server का IP Dhan में दर्ज है", bool(self.server_ip and self.server_ip in (i.get("ips") or []))),
                ("Dhan खाते में पैसा है", bool((i.get("funds") or 0) > 0))]

    def record(self):
        """Shown before real money is switched on; information, not a lock."""
        x = [t["pnl"] for t in self.s.q("SELECT pnl FROM trades WHERE mode='paper' AND status='closed'")]; p = sum(x)
        return [(f"Paper में 30 सौदे पूरे (अभी {len(x)})", len(x) >= 30), (f"Paper में खर्च काटकर मुनाफ़ा (अभी {'+' if p > 0 else '−'}₹{abs(p):,.0f})", p > 0), ("कोई गड़बड़ नहीं पकड़ी गई", not self.s.get("safe"))]

    # ---------- account ----------
    def base(self, mode=None):
        c = self.capital(); return c
    def equity(self, mode):
        r = self.s.one("SELECT COALESCE(SUM(pnl),0) p FROM trades WHERE mode=? AND status='closed'", mode)["p"]
        return self.capital() + r + sum(self.open_pnl(t) for t in self.open_trades(mode))
    def open_trades(self, mode=None):
        q = "SELECT * FROM trades WHERE status NOT IN('closed','failed')"
        return self.s.q(q + " AND mode=?", mode) if mode else self.s.q(q)
    @staticmethod
    def avg(t): return t["buy_value"] / t["bought"] if t["bought"] else 0
    def open_pnl(self, t):
        left = t["bought"] - t["sold"]
        return t["sell_value"] - t["buy_value"] + left * (t["last"] if t["last"] is not None else self.avg(t)) - t["costs"] if t["bought"] else 0
    def day_pnl(self, mode):
        today = mk.now().date().isoformat(); b = self.s.get("daybase_" + mode)
        e = self.equity(mode)
        if not b or b["d"] != today:
            b = dict(d=today, e=self.s.get("lasteq_" + mode, e)); self.s.set("daybase_" + mode, b)
        self.s.set("lasteq_" + mode, e); return e - b["e"]
    def limit_hit(self, mode): return self.day_pnl(mode) <= -DAY_LOSS * self.capital()
    def risk_of(self, t): return max(0, (self.avg(t) or t["init_stop"]) - t["stop"]) * (t["bought"] - t["sold"] or t["qty"])

    def held(self, t):
        """Money in one position: market value for shares, the most it can lose for options (premium, or width less credit)."""
        inst = json.loads(t["inst"]); q = t["bought"] - t["sold"] or t["qty"]
        return q * (inst["ml"] if inst["kind"] == "OPT" else t["last"] or self.avg(t) or t["init_stop"] + 2.5 * (t["atr"] or 0))
    def total(self, mode): return sum(self.held(t) for t in self.open_trades(mode))
    def room(self, mode): return max(0, MAX_TOTAL * self.capital() - self.total(mode))

    def stop_for(self, sym, c, atr, t):
        """First stop: just under the recent demand zone. The 0.5% rule limits the loss of total capital and only sets the quantity."""
        s = self.bars.get(sym); x = trailing.first_stop(s.low, c, atr) if s else None
        return tick(x, t, False) if x else None
    def rr(self, inst, name, price, stop, q):
        """Reward per rupee of loss: average tested win and loss under the stop in use, with this order's real charges."""
        if inst["kind"] != "EQ": return st.OPTIONS[name]["test"]["rr"] or st.MIN_RR
        if inst.get("scan"):   # planned on the chart before entry: free room to the next supply zone (open sky counts as 5 R), charges included
            e = (cost(inst, "BUY", price, q) + cost(inst, "SELL", stop, q)) / q; w = inst["scan"]["wall"] or price + 5 * (price - stop)
            return round((w - price - e) / (price - stop + e), 2) if price > stop else 0
        b = st.RULES[name]["test"]["atr"]; c = 100 * (cost(inst, "BUY", price, q) + cost(inst, "SELL", stop, q)) / (price * q)
        return round((b["w"] + .33 - c) / (b["l"] - .33 + c), 2)
    def factor(self, k): return min(1, (self.s.get("factors", {}).get(k) or {}).get("f", 1))   # learning can only lower risk
    @staticmethod
    def loss(inst, c, stop, q): return round((c - stop) * q + cost(inst, "BUY", c, q) + cost(inst, "SELL", stop, q))
    def size(self, inst, price, stop, budget=None):
        """Shares so that loss to the stop plus all costs stays within 0.5% of capital."""
        cap = self.capital(); unit = price - stop; budget = budget or RISK * cap
        if unit <= 0: return 0
        q = int(min(budget / unit, MAX_NOTIONAL * cap / price)); f = lambda q: unit * q + cost(inst, "BUY", price, q) + cost(inst, "SELL", stop, q) + price * q * 0.001
        while q > 0 and f(q) > budget: q -= 1
        return q

    # ---------- scan ----------
    def scan(self):
        day = mk.last_done()
        if self.scanning: return
        self.scanning = True
        try:
            B, bad = mk.all_bars(day)
            nifty = B.get("^NSEI")
            if nifty and nifty.dates[-1] < day and mk.was_holiday(day): self.s.log(f"{day:%d-%m} को बाज़ार बंद था"); return
            if not nifty or nifty.dates[-1] != day or len(B) < 40:
                self.err["scan"] = f"{day:%d-%m} के closing भाव अभी पूरे नहीं आए; अपने-आप दोबारा कोशिश होगी"; return
            self.bars = B; self.sc.merge(); st.MARKET = nifty; st.RANK = st.ranks([s for k, s in B.items() if not k.startswith("^")], day); st.MONTH_END = mk.next_day(day).month != day.month; st.WEEK_END = mk.next_day(day).isocalendar()[1] != day.isocalendar()[1]; reg = st.regime(nifty); new = 0; watch = []
            exp = dt.datetime.combine(mk.next_day(day), dt.time(11, 0), mk.IST).timestamp()
            if self.s.get("rules_v") != st.VERSION: self.s.x("UPDATE proposals SET status='expired',note='नियम बदल गए' WHERE status IN('new','approved')")
            for sym, s in B.items() if st.STOCKS_ON else ():
                if sym.startswith("^"): continue
                if s.dates[-1] != day: bad.append(sym); continue
                a, c = s.ind["atr"][-1], s.close[-1]
                e20, e50, e200 = (s.ind[k][-1] for k in ("ema20", "ema50", "ema200"))
                if e20 < e50 and (e50 - e20) / c < 0.004 and c > e200 and e20 > s.ind["ema20"][-2]: watch.append(dict(symbol=sym, gap=round((e50 - e20) / c * 100, 2)))
                for name, r in st.RULES.items():
                    if reg not in r["when"] or self.factor(name) == 0 or not learn.allowed(self.s, name, reg) or not r["fn"](s, len(s) - 1): continue
                    inst = dict(kind="EQ", key="NSE_EQ:" + mk.INST[sym]["id"], tick=mk.INST[sym]["tick"], lot=1, name=mk.INST[sym]["name"])
                    stop = self.stop_for(sym, c, a, inst["tick"])
                    if stop is None: continue
                    q = self.size(inst, c, stop, RISK * self.capital() * (self.factor(name) or 1))
                    if q < 1 or time.time() > exp or not st.rr_ok(name) or self.rr(inst, name, c, stop, q) < st.MIN_RR: continue
                    if self.s.one("SELECT 1 FROM proposals WHERE symbol=? AND signal_date=? AND strategy<>?", sym, day.isoformat(), name): continue  # one card per stock; best-tested rule first
                    stopped = self.hub.world.bad(sym); ok = not stopped
                    cur = self.s.x("""INSERT OR IGNORE INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst,note)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", sym, name, day.isoformat(), c, a, stop, q, self.loss(inst, c, stop, q), r["why"],
                        "new" if ok else "blocked", time.time(), exp, json.dumps(inst), None if ok else "खरीद रोकी: " + stopped[:110])
                    if cur.rowcount and ok: new += 1
            vix = B.get("^INDIAVIX")
            self.s.set("market", dict(day=day.isoformat(), nifty=round(nifty.close[-1], 2), regime=reg, vix=round(vix.close[-1], 2) if vix else None,
                vix_rank=round(st.vix_rank(vix), 2) if vix and vix.dates[-1] == day else None, rsi=round(nifty.ind["rsi14"][-1], 1),
                **st.condition(nifty), analog=learn.analog(nifty), support=round(min(nifty.low[-20:]), 0), resistance=round(max(nifty.high[-20:]), 0), missing=bad, watch=sorted(watch, key=lambda w: w["gap"])[:6]))
            self.s.set("scan_day", day.isoformat()); self.s.set("rules_v", st.VERSION); self.err.pop("scan", None)
            self.s.log(f"{day:%d-%m-%Y} की जाँच पूरी: {len(B)-1} शेयर/सूचकांक, {new} नए मौके")
            if new: self.alert(f"{new} नए मौके मिले। " + ("Paper में ऐप खुद खरीदेगा।" if self.mode() == "paper" and self.s.get("auto_paper", True) else "ऐप खोलकर हाँ या नहीं बताएँ।"), "proposal")
        finally: self.scanning = False

    def scan_options(self):
        """Once a day after 9:30, if the VIX rule is on and Dhan is connected, price today's contract."""
        m = self.s.get("market") or {}; today = mk.now().date()
        again = self.s.get("opt_day") == today.isoformat() and self.mode() == "paper" and mk.now().time() < dt.time(15, 0) and time.time() - self.s.get("opt_at", 0) > 3600 and sum(json.loads(t["inst"])["kind"] == "OPT" for t in self.open_trades("paper")) < PAPER_OPT
        if self.s.get("opt_day") == today.isoformat() and not again or not (self.data_ok() or self.mode() == "paper") or m.get("vix_rank") is None or m.get("day") != mk.last_done().isoformat(): return
        want = [(k, u) for k in st.wanted(m) if self.factor(k) and learn.allowed(self.s, k, m.get("regime")) for u in st.OPTIONS[k]['und']]
        self.s.set("opt_at", time.time())   # paper: a chance missed earlier today (no free place, or time ran out) is priced again every hour
        if again:
            for name, u in want: self.s.x("DELETE FROM proposals WHERE strategy=? AND symbol=? AND signal_date=? AND status IN('expired','blocked')", name, u, today.isoformat())
            want = [w for w in want if (st.OPTIONS[w[0]]["test"].get("second") or {}).get("pf", 0) >= 1]   # later in the day only what also earned in the newer half of its test
        ph = m.get("phase"); quiet = ph in ("still", "choppy")
        want.sort(key=lambda w: (ph not in st.MAP[w[0]]["phases"], quiet and "Theta" not in st.MAP[w[0]]["greeks"], -self.edge(w[0])))   # made for today's market first (sideways: what earns from time), then the best tested result
        for name, u in want:
            try: self.propose_option(name, u, m)
            except (DhanError, KeyError, StopIteration, ValueError, TypeError) as e:
                self.s.log(f"{st.OPTIONS[name]['name']} ({u}): आज का भाव नहीं बना: {type(e).__name__} {e}", "warn")
            self.tick()   # stops keep being watched between two strategies
        self.err.pop("opt", None); self.s.set("opt_day", today.isoformat())

    @staticmethod
    def forecast(k, inst=None):
        """Owner's rule, 23 Dec 2026: before every new trade, does this kind of trade earn or lose on average after costs? Loses, or never tested -> no trade.
        It is a forecast from past trades, not a promise: single trades still lose. Returns win %, average per rupee risked, ok, why not."""
        if k in st.OPTIONS:
            t = st.OPTIONS[k]["test"]; n, win, avg = t.get("n") or 0, t.get("win"), Engine.edge(k); P = t.get("parts") or [(t.get(x) or {}).get("pf") or 0 for x in ("first", "second")]; sx = t.get("sensex_all")
            why = "पुरानी जाँच नहीं हुई, इसलिए अनुमान नहीं" if not n else "पुरानी जाँच के एक हिस्से में घाटा" if min(P) < 1 else "औसत कमाई बहुत कम" if avg < .08 else "SENSEX पर जाँच में घाटा" if inst and inst.get("und") == "SENSEX" and sx is not None and sx < 1 else None
        elif k == "scan_break":
            s = (inst or {}).get("scan") or {}
            if s.get("all"): win, avg = s["hit"].get("2", s["hit"].get(2)), s.get("new", 0); why = None if avg >= .05 else "नए सालों की जाँच में औसत कमाई लगभग शून्य"
            else: win, avg, why = 30, -.018, "2025-26 के 297 breakout की जाँच में औसत घाटा"   # hourly prices, Jan 2025 - Dec 2026, today's exit rules
        else: t = st.RULES[k]["test"]; win, avg, why = t.get("win"), -.02, "तेज़ exit के साथ 1,852 सौदों की जाँच में औसत घाटा"
        return dict(win=win, avg=round(avg, 2), ok=why is None, why=why)
    @staticmethod
    def side(k, inst):
        """+1: earns when the market rises, -1: when it falls, 0: neither (time value or a big move either way)."""
        if inst["kind"] == "EQ": return 1
        if inst.get("intra"): return 0 if k == "expiry_fly" else 1 if inst.get("up") else -1
        d = st.MAP[k]["dirn"]; return -1 if "गिरावट" in d else 1 if "तेज़ी" in d else 0
    @staticmethod
    def edge(k): t = st.OPTIONS[k]["test"]; w = (t.get("win") or 0) / 100; return w * (t.get("rr") or 0) - (1 - w)   # average tested result per rupee risked
    def data_ok(self): return self.dhan_ok() and bool((self.s.get("dhan_info") or {}).get("data"))
    def expiries(self, u):
        if self.data_ok(): return sorted(e[:10] for e in self.dhan.expiries(st.INDEX[u]["und"]))
        return [mk.expiry(u, k).isoformat() for k in range(6)]
    def chain(self, u, ex):
        """(spot, {strike: {ce, pe}}). Without Dhan data: Black-Scholes prices at today's VIX, for paper only."""
        if self.data_ok(): time.sleep(3.1); return self.dhan.chain(st.INDEX[u]["und"], ex)
        if self.mode() != "paper": raise ValueError("Option के असली भाव के लिए Dhan का live data चाहिए")
        self.spots([u]); s, at = self.spot[u]
        if time.time() - at > 180: raise ValueError("Index का ताज़ा भाव नहीं मिला")
        v = round((self.s.get("market") or {})["vix"], 2); g = st.INDEX[u]["step"]; a = round(s / g) * g; oc = {}
        for k in range(a - 40 * g, a + 41 * g, g):
            oc[k] = {}
            for t in ("ce", "pe"): p = self.model(s, k, t, ex, v); w = max(.35, .0035 * p); oc[k][t] = dict(key=f"MODEL:{u}|{k}|{t}|{ex}|{v}", top_ask_price=round(p + w, 2), top_bid_price=round(max(.05, p - w), 2))
        return s, oc
    @staticmethod
    def model(s, k, t, ex, v): return max(.05, quant.price(s, k, max(1e-6, mk.trading_years(dt.date.fromisoformat(ex))), v / 100, t))
    def spots(self, us):
        for u in us:
            if time.time() - self.spot.get(u, (0, 0))[1] < 8: continue
            q = mk.yahoo_quotes([st.INDEX[u]["y"]]).get(st.INDEX[u]["y"])
            if q: self.spot[u] = (q["ltp"], q["at"])

    # ---------- same-day trading ----------
    def candles(self, u):
        """Today's closed 5-minute candles for one index, and what was known before the open."""
        n = mk.now(); day = n.date()
        if self.hist.get(u, (None,))[0] != day:
            past = [x for x in intraday.sessions(mk.five_min_history(u)) if x[0] < day]; self.hist[u] = (day, intraday.context(past))
        b = mk.five_min(self.dhan if self.data_ok() else None, u); b = [x for x in b if x[0].date() == day]
        m = {(x[0].hour * 60 + x[0].minute - 555) // 5: x[1:] for x in b}; self.today[u] = intraday.filled(m, max(m) + 1) if m else []
        return self.hist[u][1], self.today[u]
    def intra(self, n):
        """Every new 5-minute candle: look for same-day entries on NIFTY and SENSEX."""
        bar = (n.hour * 60 + n.minute - 555) // 5 - 1   # the candle that has just closed
        if bar < 0 or bar >= intraday.END or n.minute % 5 > 2 or (n.minute % 5 == 0 and n.second < 4): return
        for u in ("NIFTY", "SENSEX"):
            if self.done_bar.get(u) == (n.date(), bar): continue
            try: ctx, b = self.candles(u); self.err.pop("intra" + u, None)
            except Exception as e: self.err["intra" + u] = f"{u} की 5 मिनट की candle नहीं मिली ({type(e).__name__})"; continue
            if not ctx or len(b) <= bar: continue   # try again in a few seconds
            self.done_bar[u] = (n.date(), bar)
            for name, g in intraday.signals(ctx, b[:bar + 1], mk.expiry(u, 0, self.exp_dates(u)) == n.date()).items():
                O = st.OPTIONS[name]; side = next((s for i, s in g if i == bar), 0)
                if not side or u not in O["und"] or not st.rr_ok(name) or self.factor(name) == 0: continue
                try: self.propose_option(name, u, self.s.get("market") or {}, side, bar)
                except (DhanError, KeyError, StopIteration, ValueError, TypeError) as e: self.s.log(f"{O['name']} ({u}): सौदा नहीं बना: {e}", "warn")
    def exp_dates(self, u):
        """Dhan's own expiry list, once a day, when connected."""
        k = (u, mk.now().date())
        if not self.data_ok(): return None
        if getattr(self, "_xd", {}).get(u, (None,))[0] != k:
            try: x = self.expiries(u); self._xd = {**getattr(self, "_xd", {}), u: (k, x)}
            except DhanError: return None
        return self._xd[u][1]

    def propose_option(self, name, u, m, side=1, bar=None):
        if self.s.get("forecast_gate", True) and not self.forecast(name, dict(und=u))["ok"]: return
        today = mk.now().date(); lo, hi = st.OPTIONS[name]["days"]
        O = st.OPTIONS[name]; D = lambda e: (dt.date.fromisoformat(e) - today).days; all_ex = self.expiries(u); ex = next(e for e in all_ex if lo <= D(e) <= hi); I = dict(st.INDEX[u], lot=st.lot(u, ex))
        spot, oc = self.chain(u, ex); days = (dt.date.fromisoformat(ex) - today).days
        want, W = st.build(name, u, spot, side * spot * (m.get("vix") or 14) / 100 * math.sqrt(max(days, 1) / 365))
        legs, px, Ts = [], [], []; far = next(e for e in all_ex if 5 <= D(e) - D(ex) <= 35) if any(len(l) > 3 for l in want) else None
        if far: oc2 = self.chain(u, far)[1]
        yrs = lambda e: (dt.datetime.combine(dt.date.fromisoformat(e), dt.time(15, 30), mk.IST) - mk.now()).total_seconds() / (365 * 86400)
        for g, k, t, *f in want:
            o = (oc2 if f else oc)[k][t]; e = far if f else ex; Ts.append(yrs(e)); p = float(o["top_ask_price"] if g > 0 else o["top_bid_price"])
            if p <= 0 or float(o["top_ask_price"]) > 1.15 * float(o["top_bid_price"]) + 1: raise ValueError("bid/ask का फ़र्क़ बहुत ज़्यादा")
            legs.append(dict(g=g, key=o.get("key") or f"{I['seg']}:{o['security_id']}", label=f"{'खरीदें' if g > 0 else 'बेचें'} {u} {k} {t.upper()}" + (f" ({e[8:10]}-{e[5:7]})" if far else ""))); px.append(p)
        net = sum(l["g"] * p for l, p in zip(legs, px)); condor = name == "vix_high_condor"
        ml = 200 + net if condor else net; mp = -net if condor else W - net if W else net if len(legs) == 2 else 3 * net
        if name == "iron_fly": ml, mp = W + net, -net
        if name == "expiry_fly": ml, mp = W + net, -net
        if name == "call_backspread": ml = W + net; mp = 3 * ml
        if name in ("iron_fly", "squeeze_put", "month_put_spread") and ml < .06 * W: raise ValueError("भाव भरोसे लायक नहीं")
        if ml <= 0 or mp < 12: raise ValueError("सौदा फ़ायदे लायक नहीं")
        G = quant.spread([(l[0], l[1], l[2], p) for l, p in zip(want, px)], spot, Ts, net, I["lot"])
        if G is None or any(not math.isfinite(v) for v in G.values() if isinstance(v, float)) or not 3 < G["iv"] < 150: raise ValueError("Greeks/IV सही नहीं बने, भाव भरोसे लायक नहीं")
        inst = dict(kind="OPT", key=legs[0]["key"], legs=legs, tick=0.05, lot=I["lot"], expiry=ex, name=f"{u} {ex[8:10]}-{ex[5:7]} " + (f"{want[0][1]} {want[0][2].upper()}" if len(legs) == 1 else st.OPTIONS[name]["name"].split(":")[-1].split(" (")[0].strip()), ml=ml, mp=mp, sf=O["stop"], und=u, greeks=G)
        sf = O["stop"] if name != "expiry_fly" else round(.2 * -net / ml, 4); inst["sf"] = sf
        if O.get("intra"): inst.update(intra=True, up=side > 0, zone=O["zone"], until=min(360, (bar + 1) * 5 + O["mins"]))
        stop = round(net - sf * ml, 2); take = round(net + O["take"] * ml, 2) if O["take"] else None if name not in ("straddle", "strangle", "vix_high_condor", "put_butterfly", "call_butterfly", "gamma_blast") or name in ("vix_low_put", "vix_low_spread", "breakdown_put") else round(net + (1 if name in ("straddle", "strangle") else .5) * mp, 2)
        if O.get("tgt"): f = cost(inst, "BUY", px, I["lot"]) + cost(inst, "SELL", px, I["lot"]); take = round(net + O["tgt"] * (sf * ml + f / I["lot"]) + f / I["lot"], 2)
        if name == "gamma_blast": f = cost(inst, "BUY", px, I["lot"]) + 2 * cost(inst, "SELL", px, I["lot"]); take = round(net + (2 * (.5 * ml * I["lot"] + f) + f) / I["lot"], 2)
        per = sf * ml * I["lot"] + cost(inst, "BUY", px, I["lot"]) + cost(inst, "SELL", px, I["lot"]); lots = int(RISK * self.factor(name) * self.capital() // per)
        if lots < 1: self.s.log(f"{inst['name']}: एक lot का जोखिम ₹{per:,.0f} है, सीमा से ज़्यादा; छोड़ा", "info"); return
        q = lots * I["lot"]; exp = min(time.time() + (300 if O.get("intra") else 1800), dt.datetime.combine(today, dt.time(15, 10), mk.IST).timestamp())
        c = self.s.x("""INSERT OR IGNORE INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst,take)
            VALUES(?,?,?,?,?,?,?,?,?,'new',?,?,?,?)""", u, name, today.isoformat() + (f" {bar}" if name == "scalp_thrust" else ""), net, 0, stop, q, round(per * lots), st.OPTIONS[name]["why"], time.time(), exp, json.dumps(inst), take)
        if c.rowcount: self.alert(f"{inst['name']}: नया option मौका। " + ("Paper में ऐप खुद फ़ैसला लेगा।" if self.mode() == "paper" and self.s.get("auto_paper", True) else f"{5 if O.get('intra') else 30} मिनट में हाँ या नहीं बताएँ।"), "proposal")

    def look(self):
        """Refresh the live market reading; on an expiry-day squeeze break, alert once and offer the paper-only trade."""
        n = mk.now(); s = self.bars.get("^NSEI")
        if not s: return
        d = self.dhan if self.dhan_ok() and (self.s.get("dhan_info") or {}).get("data") else None; b = mk.five_min(d); last = b[-1][0].date() if b else None
        days = [(s.dates[i], s.open[i], s.high[i], s.low[i], s.close[i]) for i in range(max(0, len(s) - 130), len(s)) if not last or s.dates[i] < last]
        ex, oc = getattr(self, "_ex", None), getattr(self, "_oc", None)
        if d and mk.is_open(n) and time.time() - getattr(self, "_oct", 0) > 180:
            self._oct = time.time()
            try:
                if not ex or ex[0] != n.date(): self._ex = ex = (n.date(), sorted(e[:10] for e in d.expiries(13) if e[:10] >= n.date().isoformat())[0]); time.sleep(3.1)
                self._oc = oc = d.chain(13, ex[1])[1]
            except (DhanError, IndexError, KeyError, ValueError): pass
        if ex and ex[0] == n.date(): dte = (dt.date.fromisoformat(ex[1]) - n.date()).days
        else:   # NIFTY weekly expiry is Tuesday, or the trading day before a Tuesday holiday
            e = n.date() + dt.timedelta(days=(1 - n.date().weekday()) % 7)
            while not mk.trading_day(e): e -= dt.timedelta(days=1)
            dte = (e - n.date()).days if e >= n.date() else None
        r = radar.read(b, days, n, dte if mk.is_open(n) else None, oc if mk.is_open(n) else None)
        if not r: return
        r["live"] = mk.is_open(n) and time.time() - r["at"] < 1500; self.radar = r
        if r["gamma"]["on"] and r["live"] and self.s.get("gb_day") != n.date().isoformat():
            self.s.set("gb_day", n.date().isoformat()); self.alert(f"Gamma blast की स्थिति: NIFTY {'ऊपर' if r['gamma']['dir'] > 0 else 'नीचे'} की तरफ़ टूटा। " + ", ".join(r["gamma"]["why"]))

    # ---------- owner's decision ----------
    def decide(self, pid, yes):
        with self.lock:
            p = self.s.one("SELECT * FROM proposals WHERE id=?", pid)
            if not p or p["status"] != "new": raise Refuse("इस मौके पर फ़ैसला पहले ही हो चुका है")
            if time.time() > p["expires"]: self.s.update("proposals", pid, status="expired"); raise Refuse("समय निकल गया")
            if not yes: self.s.update("proposals", pid, status="rejected", decided=time.time()); self.s.log(f"{p['symbol']}: आपने नहीं कहा"); return "ठीक है, छोड़ दिया"
            m = self.mode(); self.guard(p, m)
            self.s.update("proposals", pid, status="approved", mode=m, decided=time.time())
            self.s.log(f"{p['symbol']}: आपने हाँ कहा ({m})")
            return "हाँ दर्ज हुआ" + ("" if mk.entry_ok() else "। बाज़ार खुलते ही (9:16 के बाद) लगेगा")

    def guard(self, p, m):
        """Risk Guardian: the last word before any new entry."""
        if self.s.get("kill"): raise Refuse("Kill switch चालू है")
        if json.loads(p["inst"]).get("free"):   # five.py: the owner's order, paper money only
            if m != "paper": raise Refuse("यह सौदा सिर्फ़ Paper के लिए है")
            if any(t["symbol"] == p["symbol"] for t in self.open_trades(m)): raise Refuse("इसका सौदा पहले से खुला है")
            return
        if json.loads(p["inst"])["kind"] == "EQ" and self.hub.vcp.strict() and not self.hub.vcp.has(p["symbol"]): raise Refuse("VCP नहीं बना, इसलिए इस शेयर में खरीद नहीं")
        f = self.forecast(p["strategy"], json.loads(p["inst"]))
        if not f["ok"] and self.s.get("forecast_gate", True): raise Refuse("नुकसान का अनुमान, इसलिए सौदा नहीं: " + f["why"])
        if json.loads(p["inst"])["kind"] == "EQ" and self.hub.pivot.why(): raise Refuse("शेयर नहीं खरीदा: " + self.hub.pivot.why())
        if self.s.get("safe"): raise Refuse("ऐप ने गड़बड़ पकड़ी है; ठीक होने तक नई खरीद बंद")
        if self.factor(p["strategy"]) == 0: raise Refuse("यह रणनीति सुधार के लिए रोकी गई है")
        r = self.radar or {}; k = (r.get("trend") or {}).get("k", 0) if r.get("live") else 0; w = self.side(p["strategy"], json.loads(p["inst"]))
        if k * w < 0: raise Refuse("NIFTY अभी " + ("ऊपर जा रहा है, इसलिए नीचे का सौदा नहीं" if k > 0 else "नीचे जा रहा है, इसलिए ऊपर का सौदा नहीं"))
        if not learn.allowed(self.s, p["strategy"], (self.s.get("market") or {}).get("regime")): raise Refuse("इस बाज़ार हालत में यह रणनीति नुकसान दे चुकी है, अभी बंद है")
        if not st.rr_ok(p["strategy"]) or self.rr(json.loads(p["inst"]), p["strategy"], p["ref"], p["stop"], p["qty"]) < st.MIN_RR: raise Refuse(f"Risk-reward 1:{st.MIN_RR:g} से कम है, इसलिए सौदा नहीं")
        if p["strategy"] in st.OPTIONS and p["strategy"] not in st.ACTIVE: raise Refuse("यह रणनीति अब बंद है")
        if m != "paper" and "MODEL:" in p["inst"]: raise Refuse("यह सौदा अनुमानित भाव पर बना है; असली सौदे के लिए Dhan जोड़ें")
        if self.limit_hit(m): raise Refuse("आज का 1.5% नुकसान पूरा हो गया; नई खरीद कल")
        op = self.open_trades(m)
        inst = json.loads(p["inst"]); same, most, cap = op, MAX_POS, MAX_OPEN_RISK
        if m == "paper":   # shares held for weeks must not take the place of today's option trades
            same = [t for t in op if (json.loads(t["inst"])["kind"] == "OPT") == (inst["kind"] == "OPT")]
            if inst["kind"] == "OPT": most, cap = PAPER_OPT, PAPER_OPT_RISK
        if len(same) >= most: raise Refuse(f"{most} {'option ' if most == PAPER_OPT else ''}सौदे पहले से खुले हैं")
        if self.room(m) < inst["lot"] * (inst["ml"] if inst["kind"] == "OPT" else p["ref"]): raise Refuse("कुल पोज़ीशन पूँजी के 100% तक पहुँच गई; कोई सौदा बंद होने पर ही नया")
        if any(t["symbol"] == p["symbol"] and (inst["kind"] == "EQ" or t["strategy"] == p["strategy"]) for t in op): raise Refuse("इसका सौदा पहले से खुला है")
        if inst["kind"] == "OPT":
            if m != "paper" and any(json.loads(t["inst"])["kind"] == "OPT" for t in op): raise Refuse("एक index option सौदा पहले से खुला है")
            if len(inst["legs"]) > 1 and m != "paper": raise Refuse("कई हिस्सों वाला option सौदा अभी सिर्फ़ Paper में चलेगा")
        if sum(self.risk_of(t) for t in same) + p["risk"] > cap * self.capital(): raise Refuse(f"कुल खुला जोखिम {100 * cap:g}% से ऊपर जाएगा")
        if (st.RULES.get(p["strategy"]) or st.OPTIONS[p["strategy"]])["trial"] and m != "paper": raise Refuse("यह रणनीति अभी परीक्षण में है, सिर्फ़ Paper में चलेगी")
        if inst["kind"] == "OPT":
            z = self.hedge.veto(inst.get("und") or "NIFTY", w)          # his order of 26 Dec 2026: the agents listen to the hedging department
            if z: raise Refuse(z)
        try: w = self.folio.why(p, m); self.err.pop("folio", None)
        except Exception as e: w = None; self.err["folio"] = f"Portfolio Guardian का हिसाब रुका: {type(e).__name__}"   # every other check above has passed
        if w: raise Refuse(w)
        if m == "live":
            if not self.s.get("live_on"): raise Refuse("असली ट्रेडिंग चालू नहीं है")
            for n, ok in self.live_checks():
                if not ok: raise Refuse("रुका: " + n + " — यह पूरा नहीं है")

    # ---------- prices ----------
    def refresh(self, items):
        """items: [(symbol, inst)]. Dhan first; Yahoo only for stocks and never for live entries."""
        keys = {}
        for sym, inst in items:
            for l in inst.get("legs") or [dict(key=inst["key"])]: keys[l["key"]] = sym if inst["kind"] == "EQ" else None
        got = {}; mod = [k for k in keys if k.startswith("MODEL:")]
        if mod:
            self.spots({k[6:].split("|")[0] for k in mod})
            for k in mod:
                u, K, t, ex, v = k[6:].split("|"); s, at = self.spot.get(u, (None, 0)); keys.pop(k)
                if s: p = self.model(s, float(K), t, ex, float(v)); w = max(.35, .0035 * p); got[k] = dict(ltp=p, bid=max(.05, p - w), ask=p + w, at=at, src="Model")
        for k in list(keys):
            q = self.feed.quote(k)
            if q: got[k] = q; keys.pop(k)
        if keys and self.dhan_ok():
            try: got.update(self.dhan.quotes(list(keys))); self.err.pop("quote", None)
            except DhanError as e: self.err["quote"] = "Dhan के भाव रुके: " + str(e)
        miss = {s: k for k, s in keys.items() if s and k not in got}
        if miss and time.time() - getattr(self, "_y", 0) > 14:
            self._y = time.time()
            for s, q in mk.yahoo_quotes(list(miss)).items(): got[miss[s]] = q
        for k, q in got.items(): self.quotes[k] = dict(q, got=time.time())

    def price(self, inst, side, live=False):
        """Price you could trade at now, or None when the quote is old. Per-leg list for spreads."""
        out = []
        for l in inst.get("legs") or [dict(key=inst["key"], g=1)]:
            q = self.quotes.get(l["key"]); n = time.time()
            if not q or n - q["got"] > 20 or not q["at"]: return None
            lim = 120 if inst["kind"] == "EQ" and q["src"].startswith("Dhan") else 300 if inst["kind"] == "OPT" else 1500
            if n - q["at"] > lim or (live and not q["src"].startswith("Dhan")): return None
            buy = (l["g"] > 0) == (side == "BUY"); out.append((q["ask"] if buy else q["bid"]) or (None if inst["kind"] == "OPT" else q["ltp"]))
        if None in out: return None
        return out
    @staticmethod
    def net(inst, px): return sum(l["g"] * p for l, p in zip(inst.get("legs") or [dict(g=1)], px))

    # ---------- main loop ----------
    def tick(self):
        with self.lock:
            n = mk.now(); self.beat = time.time()
            for p in self.s.q("SELECT * FROM proposals WHERE status IN('new','approved') AND expires<?", time.time()):
                self.s.update("proposals", p["id"], status="expired", note=p["note"] or "समय निकल गया")
            if not mk.is_open(n): return
            T = self.open_trades(); P = self.s.q("SELECT * FROM proposals WHERE status IN('approved','new')")
            self.refresh([(x["symbol"], json.loads(x["inst"])) for x in T + P])
            for t in T:
                try: self.manage(t, n)
                except Unknown as e: self.s.update("trades", t["id"], note=str(e))
                except DhanError as e: self.s.update("trades", t["id"], note=str(e))
            if mk.entry_ok(n):
                if self.mode() == "paper" and self.s.get("auto_paper", True) or self.mode() == "live" and self.s.get("auto_live"):
                    for p in P:
                        if p["status"] == "new":
                            try: self.decide(p["id"], True)
                            except Refuse as e: self.s.update("proposals", p["id"], note=str(e))
                for p in self.s.q("SELECT * FROM proposals WHERE status='approved'"): self.enter(p)
            for m in MODES: self.day_pnl(m)

    def enter(self, p):
        inst, m = json.loads(p["inst"]), p["mode"]; name = inst["name"]
        try: self.guard(p, m)
        except Refuse as e: self.s.update("proposals", p["id"], status="blocked", note=str(e)); self.alert(f"{name}: खरीद नहीं हुई। {e}"); return
        px = self.price(inst, "BUY", m == "live")
        if px is None: self.s.update("proposals", p["id"], note="ताज़ा भाव का इंतज़ार"); return
        c = self.net(inst, px)
        if inst["kind"] == "EQ":
            if abs(c - p["ref"]) > p["atr"] and not inst.get("free"): self.s.update("proposals", p["id"], status="blocked", note="भाव बहुत बदल गया"); self.alert(f"{name}: भाव ₹{c:,.2f} हो गया, योजना से दूर। खरीद नहीं हुई।"); return
            stop = p["stop"] if inst.get("scan") or inst.get("free") else self.stop_for(p["symbol"], c, p["atr"], inst["tick"]) or p["stop"]
            if c <= stop: self.s.update("proposals", p["id"], status="blocked", note="भाव stop से नीचे आ गया"); return
            qty = min(p["qty"] if not inst.get("free") else 10 ** 9, self.size(inst, c, stop, RISK * self.capital() * (1 if inst.get("free") else self.factor(p["strategy"])) * (inst.get("scan") or {}).get("tier", 1))); take = None
        else:
            if abs(c - p["ref"]) > .15 * inst["ml"]: self.s.update("proposals", p["id"], status="blocked", note="भाव बहुत बदल गया"); self.alert(f"{name}: भाव बदल गया। खरीद नहीं हुई।"); return
            d = c - p["ref"]; ml = inst["ml"] + d; sf = inst.get("sf", .5); stop = round(c - sf * ml, 2); take = None if p["take"] is None else round(p["take"] + d, 2)
            per = sf * ml * inst["lot"] + 2 * cost(inst, "BUY", px, inst["lot"]); qty = min(p["qty"], int(RISK * self.factor(p["strategy"]) * self.capital() // per) * inst["lot"])
        qty = min(qty, int(self.room(m) / (c if inst["kind"] == "EQ" else ml)) // inst["lot"] * inst["lot"])   # total positions stay within 100% of capital
        if qty >= 1 and not inst.get("free") and self.rr(inst, p["strategy"], c, stop, qty) < st.MIN_RR: self.s.update("proposals", p["id"], status="blocked", note=f"Risk-reward 1:{st.MIN_RR:g} से कम है, इसलिए सौदा नहीं"); return
        if qty < 1: self.s.update("proposals", p["id"], status="blocked", note="जोखिम या कुल पोज़ीशन की सीमा में एक भी शेयर/lot नहीं आता"); return
        if m == "live" and c * qty * 1.003 > (self.dhan.funds() if self.dhan else 0):
            f = self.dhan.funds(); qty = int(f / (c * 1.003)) // inst["lot"] * inst["lot"]
            if qty < 1: self.s.update("proposals", p["id"], status="blocked", note="Dhan में पैसा कम है"); self.alert(f"{name}: Dhan में पैसा कम है।"); return
        if inst.get("wide") and m == "paper": inst["pat"] = stop; stop = tick(five.cap(stop, c * 1.0005, qty, lambda s: cost(inst, "BUY", c, qty) + cost(inst, "SELL", s, qty)), inst["tick"], True)   # at most 1% of the money in this share; the quantity stays as planned
        self.s.update("proposals", p["id"], status="done")
        cur = self.s.x("""INSERT INTO trades(proposal_id,symbol,strategy,mode,status,qty,atr,stop,init_stop,inst,take,opened,trail_day)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", p["id"], p["symbol"], p["strategy"], m, "entering", qty, p["atr"], stop, stop, json.dumps(inst), take, time.time(), p["signal_date"])
        self.s.update("trades", cur.lastrowid, ctx=json.dumps(learn.context(self.s.get("market") or {})))
        t = self.s.one("SELECT * FROM trades WHERE id=?", cur.lastrowid)
        if m == "paper":
            self.fill(t, "BUY", qty, px, paper=True); b = self.price(inst, "SELL")
            if b: self.s.update("trades", t["id"], day_ref=self.net(inst, b))   # what it could be sold for at once: loss is counted from here
        elif m == "manual":
            self.s.update("trades", t["id"], status="wait_buy", last=c); self.alert(f"अभी Dhan में खरीदें: {name}, {qty} नग, भाव ₹{c:,.2f} के आसपास। फिर ऐप में 'खरीद लिया' दबाएँ।")
        else: self.work(t, "BUY")

    # ---------- fills ----------
    def fill(self, t, side, qty, px, paper=False):
        inst = json.loads(t["inst"]); px = px if isinstance(px, list) else [px]
        if paper and inst["kind"] == "EQ": px = [px[0] * (1.0005 if side == "BUY" else 0.9995)]
        v = self.net(inst, px) * qty; c = t["costs"] + cost(inst, side, px if inst["kind"] == "OPT" else px[0], qty)
        if side == "BUY": u = dict(bought=t["bought"] + qty, buy_value=t["buy_value"] + v, costs=c)
        else: u = dict(sold=t["sold"] + qty, sell_value=t["sell_value"] + v, costs=c)
        self.s.update("trades", t["id"], **u); t = self.s.one("SELECT * FROM trades WHERE id=?", t["id"])
        if side == "BUY" and t["bought"] >= t["qty"] or side == "BUY" and t["mode"] != "live": self.opened(t)
        if side == "SELL" and t["sold"] >= t["bought"]: self.closed(t)
        return t
    def opened(self, t):
        a = self.avg(t)
        self.s.update("trades", t["id"], status="open", last=a, peak=a, last_at=time.time(), attempts=0, next_try=0, note=None)
        self.alert(f"खरीद हुई: {json.loads(t['inst'])['name']}, {t['bought']} नग, ₹{a:,.2f}। Stop ₹{t['stop']:,.2f}", "trade")
    def closed(self, t):
        pnl = t["sell_value"] - t["buy_value"] - t["costs"]; self.s.update("trades", t["id"], status="closed", pnl=pnl, closed=time.time(), last=t["sell_value"] / t["sold"], note=None)
        t = self.s.one("SELECT * FROM trades WHERE id=?", t["id"]); _, tag, why = learn.lesson(t, self.s.get("market") or {})
        self.alert(f"सौदा बंद: {json.loads(t['inst'])['name']}। {'मुनाफ़ा' if pnl >= 0 else 'नुकसान'} ₹{abs(pnl):,.0f} ({t['exit_reason']})। कारण: {tag}। {why}।", "trade")

    # ---------- managing open trades ----------
    def manage(self, t, n):
        inst = json.loads(t["inst"]); live = t["mode"] == "live"
        if t["status"] in ("entering", "exiting") and live:
            if time.time() >= t["next_try"]: self.work(t, "BUY" if t["status"] == "entering" else "SELL")
            return
        if t["status"] == "wait_buy":
            if n.time() >= dt.time(15, 15): self.s.update("trades", t["id"], status="failed", note="आपने खरीद दर्ज नहीं की"); self.alert(f"{inst['name']}: खरीद दर्ज नहीं हुई, सौदा रद्द।")
            return
        px = self.price(inst, "SELL")
        if px is None and t["mode"] == "paper" and inst.get("expiry", "9") < n.date().isoformat():
            self.begin_exit(t, inst, self.settled(inst, t), "Expiry निकल गई"); return
        if px is None:
            if time.time() - (t["last_at"] or 0) > 600: self.s.update("trades", t["id"], note="ताज़ा भाव नहीं मिल रहे, stop पर नज़र नहीं रख पा रहा")
            if time.time() - (t["last_at"] or 0) > 600 and not self.s.get(f"stale{t['id']}") == n.date().isoformat():
                self.s.set(f"stale{t['id']}", n.date().isoformat()); self.alert(f"{inst['name']}: 10 मिनट से भाव नहीं आ रहे। Dhan में खुद नज़र रखें।")
            return
        c = self.net(inst, px)
        if inst["kind"] == "EQ":
            ref = (self.bars.get(t["symbol"]) or None); ref = ref.close[-1] if ref and ref.dates[-1] == mk.last_done(n) else None
            if ref and c < .72 * ref:  # looks like a split/bonus or a bad price, not a fall we can trust
                self.s.update("trades", t["id"], note="भाव अचानक बहुत गिरा (split/bonus?)। खुद जाँचें।")
                if not self.s.get(f"jump{t['id']}"): self.s.set(f"jump{t['id']}", 1); self.alert(f"{inst['name']}: भाव अचानक बहुत गिरा। Split/bonus हो सकता है, खुद जाँचें।")
                return
        if t.get("day_ref") is None: self.s.update("trades", t["id"], day_ref=c); t["day_ref"] = c
        up = dict(last=c, last_at=time.time(), peak=max(t["peak"] or c, c), note=None if t["status"] == "open" else t["note"]); self.s.update("trades", t["id"], **up); t.update(up)
        if t["status"] == "wait_sell": return
        self.follow(t, inst, c)
        why = self.exit_reason(t, inst, c, n)
        if why: self.begin_exit(t, inst, px, why)
        elif live: self.protect(t, inst, c)

    def settled(self, inst, t):
        """Paper only: value of an already expired option from the index close on its expiry day; the last known price if that is missing."""
        try:
            d = dt.date.fromisoformat(inst["expiry"]); s = [x[4] for x in mk.five_min_history(inst["und"]) if x[0].date() == d][-1]; out = []
            if any("(" in l["label"] for l in inst["legs"]): raise ValueError
            for l in inst["legs"]: k, c = l["label"].split()[-2:]; out.append(max(0, s - float(k) if c == "CE" else float(k) - s))
            return out
        except Exception:
            c = t["last"] if t["last"] is not None else self.avg(t); return [l["g"] * c if i == 0 else 0 for i, l in enumerate(inst["legs"])]

    def zones(self):
        """Every minute in market hours: newest hourly demand/supply zone for each open position."""
        out, seen = {}, {}
        for t in self.open_trades():
            inst = json.loads(t["inst"]); eq = inst["kind"] == "EQ"; rule = None if eq else st.OPTIONS[t["strategy"]]["index"]
            if inst.get("zone") and t["status"] in ("open", "wait_sell"):
                try:
                    u, o = inst["und"], dt.datetime.fromtimestamp(t["opened"], mk.IST); self.spots([u]); b = self.candles(u)[1]; s, at = self.spot[u]
                    if time.time() - at < 300: out[t["id"]] = dict(level=intraday.zone(b, o.hour * 60 + o.minute - 555, inst["zone"], inst["up"]), up=inst["up"], spot=s, at=time.time())
                except Exception as e: self.err["zone"] = f"Trailing के लिए index का भाव नहीं मिला ({type(e).__name__})"
                else: self.err.pop("zone", None)
                continue
            if t["status"] not in ("open", "wait_sell") or not (eq or rule): continue
            y = t["symbol"] + ".NS" if eq else st.INDEX[inst["und"]]["y"]
            if y not in seen:
                try: seen[y] = mk.hourly(y)
                except Exception: seen[y] = None
            if not seen[y] or not seen[y][0]: continue
            bars, spot = seen[y]; k, up = (5, True) if eq else rule; since = dt.datetime.fromtimestamp(t["opened"], mk.IST); lv = trailing.demand(bars, since, self.avg(t), t["last"] or spot, k) if eq else trailing.index_level(bars, k, up, since, spot)
            out[t["id"]] = dict(level=lv, up=up, spot=spot, at=time.time(), choch=trailing.structure(bars, since, t["last"] or spot) if eq else None)
        self.zone = out

    def cut_at(self, t, inst):
        """Loss begins here. A trade is bought at the ask and valued at the bid, so its first bid is the starting line, not the price paid."""
        a = self.avg(t); eq = inst["kind"] == "EQ"
        if inst.get("wide") and t.get("mode") == "paper": return t["init_stop"]   # VCP needs its own room: no cut at once
        if t.get("mode") != "paper": return tick(trailing.cut_stop(a, t["init_stop"], t["atr"] or 0, eq), inst["tick"], True)
        s = trailing.cut_stop(a, t["init_stop"], t["atr"] or 0, eq, trailing.CUT_PAPER)   # paper: at once
        if t.get("day_ref") is not None: s = max(t["init_stop"], s - max(0, a - t["day_ref"]))
        return tick(s, inst["tick"], False)
    def trending(self, t, inst):
        """Paper: does this trade have a trend level to follow? Then a pullback above that level is left alone and no part-profit lock applies."""
        return t.get("mode") == "paper" and inst["kind"] == "EQ"   # options keep at least half of their best profit instead
    def restart_trail(self):
        """Once: stops that an older rule had pulled close to the price go back to the trend level (never below the loss cut)."""
        if self.s.get("trend_rule") == 1 or self.mode() != "paper": return
        T = [t for t in self.open_trades("paper") if t["status"] == "open" and json.loads(t["inst"])["kind"] == "EQ"]
        if any(t["id"] not in self.zone or not t["last"] for t in T): return
        with self.lock:
            for t in T:
                inst = json.loads(t["inst"]); z = self.zone[t["id"]]; t["stop"] = max(t["init_stop"], self.cut_at(t, inst)); c = t["last"]
                s = max(trailing.zone_stop(t["stop"], z.get("level"), t["atr"] or 0, c), z["choch"] if z.get("choch") and z["choch"] < c else 0, self.locked(t, inst, c)); self.s.update("trades", t["id"], stop=tick(s, inst["tick"], False))
            self.s.set("trend_rule", 1)
    def kept(self, t, inst):
        """Result after charges if the stop is hit exactly at its price."""
        q = t["bought"] - t["sold"]; out = cost(inst, "SELL", t["stop"], q) if inst["kind"] == "EQ" else t["costs"]
        return t["sell_value"] - t["buy_value"] + t["stop"] * q - t["costs"] - out
    def locked(self, t, inst, c):
        """Stop after the profit lock; charges for both sides count as part of the buying price."""
        a = self.avg(t); q = t["bought"] - t["sold"] or 1; fee = t["costs"] / q + (cost(inst, "SELL", c, q) / q + .001 * c if inst["kind"] == "EQ" else t["costs"] / q)
        s = trailing.turn_stop(t["stop"], a, t["init_stop"], t["atr"] or 0, inst["kind"] == "EQ", t["peak"] or c, c, fee)
        return s if self.trending(t, inst) else trailing.lock_stop(s, a, t["init_stop"], t["peak"] or c, c, fee, trailing.LOCK[inst["kind"]])
    def follow(self, t, inst, c):
        """Stop follows the live price. It only ever tightens."""
        if inst.get("wide") and t["mode"] == "paper":   # daily swing lows are handled in trail()
            new = tick(five.even(t["stop"], self.avg(t), inst.get("pat") or t["init_stop"], t["peak"] or c, c), inst["tick"], False)
            if new > t["stop"]: t["stop"] = new; self.s.update("trades", t["id"], stop=new)
            return
        z = self.zone.get(t["id"]) or {}; old = self.cut_at(t, inst)
        if old > t["stop"]: t["stop"] = old; self.s.update("trades", t["id"], stop=old)
        old = t["stop"]
        if inst["kind"] == "EQ":
            s = self.bars.get(t["symbol"]); a = s.ind["atr"][-1] if s and s.ind["atr"][-1] == s.ind["atr"][-1] else t["atr"]
            new = tick(trailing.zone_stop(old, z.get("level"), a, c), inst["tick"], False)
            if (z.get("choch") or 0) > new and z["choch"] < c: new = tick(z["choch"], inst["tick"], False)
            if t["mode"] == "paper": new = max(new, tick(trailing.peak_stop(self.avg(t), t["init_stop"], a, t["peak"] or c, c) or 0, inst["tick"], False))
        else: new = round(trailing.premium_stop(old, self.avg(t), t["peak"], inst["ml"], *st.OPTIONS[t["strategy"]]["trail"]), 2)
        new = max(new, tick(self.locked(t, inst, c), inst["tick"], False))
        if new <= old: return
        t["stop"] = new; self.s.update("trades", t["id"], stop=new); told = self.s.get(f"told{t['id']}", t["init_stop"])
        if t["mode"] == "manual" and inst["kind"] == "EQ" and new >= told * 1.005: self.s.set(f"told{t['id']}", new); self.alert(f"{inst['name']}: stop ऊपर गया, नया stop ₹{new:,.2f}। Dhan में भी बदल दें।")

    def exit_reason(self, t, inst, c, n):
        if c <= t["stop"] and t["stop"] > t["init_stop"] and t["stop"] <= self.cut_at(t, inst): return "नुकसान शुरू होते ही काटा"
        ch = (self.zone.get(t["id"]) or {}).get("choch")
        if c <= t["stop"] and ch and abs(t["stop"] - ch) <= 2 * inst["tick"]: return "Trend टूटा (CHoCH)"
        if c <= t["stop"]: return "मुनाफ़ा ऊपर से घटा: trailing stop" if t["mode"] == "paper" and t["stop"] > self.avg(t) else "Trailing stop" if t["stop"] > t["init_stop"] else "Stop-loss"
        if inst.get("scan") and t["bars"] <= 2 and n.time() >= dt.time(15, 10) and c < inst["scan"]["level"] - .25 * inst["scan"]["atr"]: return "Breakout फेल: भाव वापस अंदर आया"
        if inst.get("wide") and t["mode"] == "paper" and t["bars"] >= 2 and n.time() >= dt.time(15, 10):
            s = self.bars.get(t["symbol"]); e = scanner.span(np.array(s.close, float), 20)[-1] if s and len(s.close) >= 60 else None
            if e and c < e: return "Momentum कमज़ोर: भाव 20 दिन के औसत के नीचे"
        if inst["kind"] == "EQ":
            return "समय पूरा" if t["bars"] >= st.RULES[t["strategy"]]["hold"] and n.time() >= dt.time(15, 10) else None
        z = self.zone.get(t["id"])
        if z and time.time() - z["at"] < 300 and trailing.broken(z["level"], z["up"], z["spot"]): return "Demand zone टूटा" if z["up"] else "Supply zone टूटा"
        a = self.avg(t); held = (n.date() - dt.datetime.fromtimestamp(t["opened"], mk.IST).date()).days
        if inst.get("intra"):
            if t["take"] is not None and c >= t["take"]: return "मुनाफ़े का लक्ष्य मिला"
            return "दिन का समय पूरा" if held or n.hour * 60 + n.minute - 555 >= inst["until"] else None
        if t["strategy"] in st.SWING and n.time() >= dt.time(15, 5) and (mk.next_day(n.date()) - n.date()).days + held > st.MAX_DAYS: return "7 दिन की सीमा"
        g, pk = c - a, t["peak"] - a; big = .5 * inst["mp"]
        if t["take"] is not None and c >= t["take"]: return "मुनाफ़े का लक्ष्य मिला"
        if pk > big and g < .5 * pk: return "मुनाफ़ा घटने लगा"
        if (dt.date.fromisoformat(inst["expiry"]) - n.date()).days <= 1 and n.time() >= dt.time(15, 5): return "Expiry पास है"
        return None

    def begin_exit(self, t, inst, px, why):
        self.s.update("trades", t["id"], exit_reason=why); t["exit_reason"] = why; left = t["bought"] - t["sold"]
        if t["mode"] == "paper": self.fill(t, "SELL", left, px, paper=True)
        elif t["mode"] == "manual":
            self.s.update("trades", t["id"], status="wait_sell"); self.alert(f"अभी Dhan में बेचें: {inst['name']}, {left} नग। कारण: {why}। फिर ऐप में 'बेच दिया' दबाएँ।")
        else: self.s.update("trades", t["id"], status="exiting", attempts=0, next_try=0); self.work(self.s.one("SELECT * FROM trades WHERE id=?", t["id"]), "SELL")

    def trail(self):
        """After each session: count the days held, and move the stop under a newly confirmed daily demand zone if the live trail has not already."""
        day = mk.last_done()
        for t in self.open_trades():
            inst = json.loads(t["inst"]); s = self.bars.get(t["symbol"])
            if inst["kind"] != "EQ" or t["status"] == "wait_buy" or not s or s.dates[-1] != day or t["trail_day"] >= day.isoformat(): continue
            first = dt.datetime.fromtimestamp(t["opened"], mk.IST).date()
            j = next((i for i, d in enumerate(s.dates) if d >= first), len(s)) if inst.get("scan") else 0
            z = trailing.new_day_low(s.low[j:], s.dates[j:], first, 3 if j or inst.get("scan") else 5); new = tick(trailing.zone_stop(t["stop"], z, s.ind["atr"][-1], s.close[-1]), inst["tick"], False)
            if day >= first: self.s.update("trades", t["id"], stop=max(t["stop"], new), trail_day=day.isoformat(), bars=sum(d >= first for d in s.dates[-200:]))

    # ---------- real orders ----------
    def work(self, t, side):
        """One step of a live entry or exit. Orders are saved before they are sent and never re-sent blindly."""
        inst = json.loads(t["inst"]); name = inst["name"]
        for o in self.s.q("SELECT * FROM orders WHERE trade_id=? AND done=0", t["id"]):
            if not self.settle(t, o, cancel=True): self.s.update("trades", t["id"], next_try=time.time() + 5, note="पिछले order की पुष्टि का इंतज़ार"); return
        t = self.s.one("SELECT * FROM trades WHERE id=?", t["id"])
        if t["status"] in ("closed", "open") : return
        left = t["qty"] - t["bought"] if side == "BUY" else t["bought"] - t["sold"]
        if side == "BUY" and (self.s.get("kill") or t["attempts"] >= 3 or not mk.entry_ok()):
            if t["bought"]: self.s.update("trades", t["id"], qty=t["bought"]); self.opened(self.s.one("SELECT * FROM trades WHERE id=?", t["id"]))
            else: self.s.update("trades", t["id"], status="failed", note=t["note"] or "order पूरा नहीं हुआ"); self.alert(f"{name}: खरीद नहीं हो पाई। {t['note'] or ''}")
            return
        self.refresh([(t["symbol"], inst)]); px = self.price(inst, side, live=(side == "BUY"))
        if px is None: self.s.update("trades", t["id"], next_try=time.time() + 5, attempts=t["attempts"] + (side == "BUY"), note="ताज़ा भाव का इंतज़ार"); return
        k = min(t["attempts"], 4); slip = (.001 + .001 * k) if inst["kind"] == "EQ" else (.01 + .01 * k)
        price = max(inst["tick"], tick(px[0] * (1 + slip if side == "BUY" else 1 - slip), inst["tick"], side == "BUY"))
        cid = f"mm{t['id']}{side[0]}{uuid.uuid4().hex[:12]}"
        oid = self.s.x("INSERT INTO orders(trade_id,side,cid,qty,price,status,created) VALUES(?,?,?,?,?,?,?)", t["id"], side, cid, left, price, "SENDING", time.time()).lastrowid
        self.s.update("trades", t["id"], attempts=t["attempts"] + 1)
        try:
            r = self.dhan.place(side, inst["key"], left, price, cid); self.s.update("orders", oid, broker_id=str(r["orderId"]), status=r.get("orderStatus") or "PENDING")
        except Unknown as e: self.s.update("orders", oid, status="UNKNOWN", error=str(e))
        except DhanError as e:
            self.s.update("orders", oid, status="REJECTED", error=str(e), done=1); self.refused(t, side, name, str(e)); return
        end = time.time() + TRY_WAIT; o = self.s.one("SELECT * FROM orders WHERE id=?", oid)
        while time.time() < end:
            time.sleep(min(1, TRY_WAIT / 3))
            if self.settle(t, o): break
            o = self.s.one("SELECT * FROM orders WHERE id=?", oid)
        self.s.x("UPDATE trades SET next_try=? WHERE id=? AND status IN('entering','exiting')", time.time() + (1 if self.s.one("SELECT done FROM orders WHERE id=?", oid)["done"] else 0), t["id"])

    def protect(self, t, inst, c):
        """A stop-loss order kept at the exchange, a little under the app's own stop: it sells even when this server, its internet or the token fails.
        The app's stop acts first. work() cancels this order, and books anything it sold, before the app sells."""
        k = f"guard{t['id']}"; g = self.s.get(k) or {}; day = mk.now().date().isoformat(); g = g if g.get("d") == day else dict(d=day, n=0, at=0)
        if len(inst.get("legs") or [1]) > 1 or not self.dhan_ok() or not mk.is_open(): return
        a = self.avg(t); unit = max(a - t["init_stop"], .01 * a); want = tick(max(t["stop"] - .35 * unit, 2 * inst["tick"]), inst["tick"], False)
        o = self.s.one("SELECT * FROM orders WHERE id=? AND done=0", g["oid"]) if g.get("oid") else None
        if o:
            if time.time() - g["at"] < 60: return
            g["at"] = time.time(); self.s.set(k, g)
            if self.settle(t, o, cancel=want >= g["trig"] + .5 * unit): self.guard_done(t, g)   # the stop has climbed: replace the order on the next pass
            return
        if g["n"] >= 6 or time.time() - g["at"] < 5 or want >= c: return
        left = t["bought"] - t["sold"]; low = max(inst["tick"], tick(want * (.985 if inst["kind"] == "EQ" else .9), inst["tick"], False)); cid = f"mg{t['id']}{uuid.uuid4().hex[:12]}"
        oid = self.s.x("INSERT INTO orders(trade_id,side,cid,qty,price,status,created) VALUES(?,?,?,?,?,?,?)", t["id"], "SELL", cid, left, low, "GUARD", time.time()).lastrowid
        g.update(oid=oid, trig=want, at=time.time(), n=g["n"] + 1); self.s.set(k, g)
        try: r = self.dhan.place("SELL", inst["key"], left, low, cid, want); self.s.update("orders", oid, broker_id=str(r["orderId"]), status=r.get("orderStatus") or "PENDING")
        except Unknown as e: self.s.update("orders", oid, status="UNKNOWN", error=str(e))
        except DhanError as e: self.s.update("orders", oid, status="REJECTED", error=str(e), done=1); self.no_guard(t, inst, str(e), g)
    def no_guard(self, t, inst, msg, g):
        if g["n"] in (1, 6): self.alert(f"{inst['name']}: Dhan पर सुरक्षा stop नहीं लगा ({msg[:90]})। ऐप का stop चल रहा है, पर Dhan में भी खुद stop लगा दें।")
    def guard_done(self, t, g):
        o = self.s.one("SELECT * FROM orders WHERE id=?", g["oid"])
        if o["status"] == "REJECTED": self.no_guard(t, json.loads(t["inst"]), o["error"] or "Dhan ने लौटा दिया", g)
    def is_guard(self, o): return (o["cid"] or "").startswith("mg")
    def refused(self, t, side, name, msg):
        n = self.s.one("SELECT attempts FROM trades WHERE id=?", t["id"])["attempts"]
        self.s.update("trades", t["id"], note=msg[:200], next_try=time.time() + (2 if side == "BUY" else min(300, 10 * n)))
        if side == "BUY": self.s.update("trades", t["id"], attempts=9)
        elif n in (1, 4): self.alert(f"जल्दी करें: {name} अपने-आप नहीं बिका। Dhan में खुद बेचें। कारण: {msg[:120]}")

    def settle(self, t, o, cancel=False):
        """Bring one order up to date with the broker. True once it is final and its fills are booked."""
        try: b = self.dhan.order(o["broker_id"]) if o["broker_id"] else self.dhan.by_cid(o["cid"])
        except Unknown: return False
        except DhanError as e:
            if o["broker_id"] or e.code in ("DH-901", "DH-904", "401", "429"): return False
            if time.time() - o["created"] < 30: return False   # it may still be arriving
            self.s.update("orders", o["id"], status="NOT_PLACED", done=1); return True
        if not b.get("orderId"): return False
        s = b.get("orderStatus", ""); self.s.update("orders", o["id"], broker_id=str(b["orderId"]), status=s)
        if s not in FINAL:
            if cancel:
                try: self.dhan.cancel(b["orderId"])
                except DhanError: pass
                time.sleep(min(1, TRY_WAIT / 3))
                try: b = self.dhan.order(b["orderId"])
                except DhanError: return False
                s = b.get("orderStatus", "")
            if s not in FINAL: return False
        q = int(b.get("filledQty") or (o["qty"] if s == "TRADED" else 0)); avg = float(b.get("averageTradedPrice") or 0)
        if q and not avg: return False
        err = b.get("omsErrorDescription") or None
        with self.s.lock:
            if self.s.one("SELECT done FROM orders WHERE id=?", o["id"])["done"]: return True
            self.s.update("orders", o["id"], status=s, filled=q, avg=avg, error=err, done=1)
            if q:
                if self.is_guard(o) and not t["exit_reason"]: self.s.update("trades", t["id"], exit_reason="Dhan पर लगे सुरक्षा stop से बिका")
                self.fill(self.s.one("SELECT * FROM trades WHERE id=?", t["id"]), o["side"], q, avg)
        if s == "REJECTED" and not self.is_guard(o): self.refused(t, o["side"], json.loads(t["inst"])["name"], err or "Dhan ने order लौटा दिया")
        return True

    # ---------- buttons ----------
    def manual(self, tid, side, qty, price):
        with self.lock:
            t = self.s.one("SELECT * FROM trades WHERE id=?", tid)
            if not t or t["mode"] != "manual": raise Refuse("सौदा नहीं मिला")
            if not (0 < price < 1e6 and 0 < qty): raise Refuse("भाव और संख्या सही भरें")
            if side == "BUY":
                if t["status"] != "wait_buy" or qty > 2 * t["qty"]: raise Refuse("संख्या योजना से बहुत ज़्यादा है या सौदा खुल चुका है")
                shift = price - (t["last"] or price); self.s.update("trades", tid, qty=qty, stop=round(t["stop"] + shift, 2), init_stop=round(t["init_stop"] + shift, 2)); self.fill(self.s.one("SELECT * FROM trades WHERE id=?", tid), "BUY", qty, price)
            else:
                if t["status"] not in ("open", "wait_sell") or qty != t["bought"] - t["sold"]: raise Refuse("पूरी संख्या भरें: " + str(t["bought"] - t["sold"]))
                self.s.update("trades", tid, exit_reason=t["exit_reason"] or "आपने बेचा"); self.fill(self.s.one("SELECT * FROM trades WHERE id=?", tid), "SELL", qty, price)
    def exit_now(self, tid):
        with self.lock:
            t = self.s.one("SELECT * FROM trades WHERE id=?", tid)
            if not t: raise Refuse("सौदा नहीं मिला")
            if t["status"] == "wait_buy": self.s.update("trades", tid, status="failed", note="आपने रद्द किया"); return
            if t["status"] != "open": raise Refuse("इस पर काम चल रहा है")
            if not mk.is_open(): raise Refuse("बाज़ार बंद है (9:15 से 3:30)")
            inst = json.loads(t["inst"]); self._y = 0; self.refresh([(t["symbol"], inst)]); px = self.price(inst, "SELL")
            if px is None: raise Refuse("ताज़ा भाव नहीं मिला, 10 सेकंड बाद फिर दबाएँ")
            self.begin_exit(t, inst, px, "आपने बेचा")

    def cut_losers(self):
        """The owner's order, once per order name (MM_CUT_LOSERS): sell every Paper trade that is in loss right now. Never touches real money."""
        o = os.environ.get("MM_CUT_LOSERS", "")
        if not o or self.s.get("cut_order") == o or self.mode() != "paper" or not mk.is_open(): return
        with self.lock:
            T = [t for t in self.open_trades("paper") if t["status"] == "open"]; wait = 0
            for t in T:
                inst = json.loads(t["inst"]); px = self.price(inst, "SELL")
                if px is None: wait += 1; continue
                t = self.s.one("SELECT * FROM trades WHERE id=?", t["id"]); t["last"] = self.net(inst, px)
                if self.open_pnl(t) < 0: self.begin_exit(t, inst, px, "आपके कहने पर काटा: घाटे में था")
            if not wait: self.s.set("cut_order", o)

    # ---------- background ----------
    def reconcile(self):
        """Live positions must exist at the broker; warn (never trade) if they do not match."""
        L = [t for t in self.open_trades("live") if t["status"] == "open"]
        if not L or not self.dhan_ok(): return
        try:
            have = {}
            for h in self.dhan.holdings(): have[str(h.get("securityId"))] = have.get(str(h.get("securityId")), 0) + int(h.get("totalQty") or 0)
            for p in self.dhan.positions(): have[str(p.get("securityId"))] = have.get(str(p.get("securityId")), 0) + int(p.get("netQty") or 0)
        except DhanError: return
        for t in L:
            i = json.loads(t["inst"]); k = i["key"].split(":")[1]
            if have.get(k, 0) < t["bought"] - t["sold"]:
                self.s.update("trades", t["id"], note="Dhan में इतनी संख्या नहीं दिख रही")
                if self.s.get(f"rec{t['id']}") != mk.now().date().isoformat(): self.s.set(f"rec{t['id']}", mk.now().date().isoformat()); self.alert(f"{i['name']}: ऐप और Dhan की संख्या नहीं मिल रही। Dhan में जाँचें।")

    def keep_token(self):
        if not self.dhan or not self.dhan_ok(): 
            if self.dhan and self.s.get("tok_warn") != mk.now().date().isoformat() and mk.trading_day(mk.now().date()) and mk.now().hour >= 8:
                self.s.set("tok_warn", mk.now().date().isoformat()); self.alert("Dhan का token पुराना हो गया। ऐप में नया token डालें।")
            return
        e = self.dhan.expiry()
        if e and e - time.time() < 12 * 3600 and time.time() - self.s.get("renew_try", 0) > 3600:
            self.s.set("renew_try", time.time())
            try: self.s.secret_set("dhan_token", self.dhan.renew()); self.check_dhan(); self.s.log("Dhan token अपने-आप 24 घंटे आगे बढ़ा")
            except DhanError as x: self.s.log(f"Token नहीं बढ़ा: {x}", "warn")

    def live_feed(self):
        """Keep the NSE/BSE/MCX live feed running whenever Dhan's data plan works; read-only."""
        if self.data_ok(): self.feed.start(self.dhan.cid, self.dhan.token)
        elif self.feed.on: self.feed.stop()

    def scan_loop(self):
        """Its own thread: reading 200 charts must never delay a stop."""
        while not self.stop_flag:
            try:
                n = mk.now()
                if self.sc.day != mk.last_done(n) and time.time() - getattr(self, "_sb", 0) > (60 if not self.sc.day else 900): self._sb = time.time(); self.sc.build()
                if self.sc.day == mk.last_done(n) and n.weekday() < 5 and dt.time(9, 0) <= n.time() < dt.time(23, 55) and time.time() - getattr(self, "_ss", 0) > (55 if mk.is_open(n) else 300): self._ss = time.time(); self.sc.step(n)
                if time.time() - getattr(self, "_sf", 0) > (120 if mk.is_open(n) else 3600): self._sf = time.time(); self.sc.load_frames()
                self.err.pop("scan2", None)
            except Exception as e:
                import traceback; traceback.print_exc(); self.err["scan2"] = f"पूरे बाज़ार का scanner रुका: {type(e).__name__}"
            time.sleep(5)

    def stuck(self, now=None):
        """No heartbeat for 15 minutes in market hours: the process is hung."""
        return bool(self.beat and mk.is_open() and (now or time.time()) - self.beat > 900)
    def dog(self):
        """Ends a hung process; the host starts it again and every open trade resumes from the database."""
        while not self.stop_flag:
            time.sleep(30)
            if self.stuck():
                try: self.s.log("Engine 15 मिनट से रुका था; server अपने-आप दोबारा चालू किया", "warn")
                finally: os._exit(1)
    def run(self):
        mk.HOLIDAYS.update(self.s.get("holidays") or []); threading.Thread(target=self.dog, daemon=True, name="dog").start()
        self.scan_th = threading.Thread(target=self.scan_loop, daemon=True, name="scanner"); self.scan_th.start(); self.hub.start()
        slow = rec = 0
        while not self.stop_flag:
            try:
                n = mk.now()
                if time.time() - slow > 300:
                    slow = time.time(); self.keep_token(); self.live_feed(); five.place(self); five.tell(self)
                    if not self.server_ip or n.minute < 5: self.find_ip()
                    if self.s.get("scan_day") != mk.last_done(n).isoformat() or not self.bars or self.s.get("rules_v") != st.VERSION: self.scan()
                    with self.lock: self.trail(); learn.detect(self)
                    if self.s.get("review_day") != self.s.get("scan_day"): learn.review(self); self.s.set("review_day", self.s.get("scan_day"))
                if mk.entry_ok(n) and n.time() >= dt.time(9, 30) and time.time() - getattr(self, "_o", 0) > 300: self._o = time.time(); self.scan_options()
                if mk.entry_ok(n): self.intra(n)
                if mk.is_open(n) and time.time() - getattr(self, "_z", 0) > 60: self._z = time.time(); self.sc.merge(); self.zones(); self.restart_trail()
                self.tick(); self.cut_losers()
                if time.time() - getattr(self, "_lk", 0) > (45 if mk.is_open(n) else 900):
                    self._lk = time.time()
                    try: self.look(); self.err.pop("look", None)
                    except Exception as e: self.err["look"] = f"बाज़ार की live जानकारी रुकी: {type(e).__name__}"
                if mk.is_open(n) and time.time() - rec > 120: rec = time.time(); self.reconcile()
                self.err.pop("loop", None)
            except Exception as e:
                import traceback; traceback.print_exc(); self.err["loop"] = f"{type(e).__name__}: {e}"[:200]
            time.sleep(5 if mk.is_open() else 20)
