"""Everything around the trading engine: world, news, all shares, option desk, a Paper test book, and the doctor that repairs what stops.
The doctor can retry, reconnect, switch source, restart a stopped part and back up the data. It never edits rules, stops or money settings."""
import datetime as dt, glob, math, os, shutil, sqlite3, threading, time
import numpy as np
import market as mk, patterns, scanner as sc, ta, world as wd, every as ev, options as op, champions as chp, vcp as vp, pivot as pv
TF = {"5m": ("5 मिनट", "1mo", "5m"), "15m": ("15 मिनट", "1mo", "15m"), "1h": ("1 घंटा", "6mo", "1h"), "1d": ("1 दिन", "2y", "1d"), "1wk": ("1 हफ़्ता", "10y", "1wk"), "1mo": ("1 महीना", "max", "1mo")}
class Hub:
    def __init__(self, E):
        self.E = E; self.world, self.every, self.desk = wd.World(E), ev.Every(E), op.Desk(E); self.vcp = vp.Vcp(self); self.champ = chp.Champions(self); self.pivot = pv.Pivot(self); self.every.champ, self.every.vcp, self.every.pivot = self.champ, self.vcp, self.pivot; self.H = {}; self.tac = {}; self.lq = {}; self.th = {}; self._bk = 0; self.on = False; n = lambda f: f
        # name, work, seconds while NSE is open, seconds otherwise, thread
        self.T = [("दुनिया के भाव", self.world.quotes, 300, 300, 0), ("GIFT Nifty", self.world.giftnifty, 90, 120, 0), ("दुनिया के chart", self.world.daily, 7200, 5400, 0), ("भारत का अनुमान", self.world.forecast, 600, 300, 0), ("ख़बरें", self.world.read_news, 600, 900, 0), ("FII/DII", self.world.flows, 7200, 3600, 0), ("Results की तारीखें", self.world.calendar, 21600, 21600, 0), ("USFDA की सूचना", self.world.usfda, 1800, 3600, 0),
            ("Option का बंद भाव", self.eod, 14400, 3600, 0), ("Paper परीक्षण खाता", self.book, 120, 300, 0), ("Champion setup", self.champ.live, 150, 1200, 0), ("VCP Pivot", self.pivot.live, 120, 1200, 0), ("बाज़ार की छुट्टियाँ", self.holidays, 43200, 43200, 0), ("सभी शेयर", self.shares, 3600, 1800, 1)]
        for t in self.T: self.H[t[0]] = dict(ok=None, bad=0, next=0, err=None, fixed=0, told=False)
    def eod(self):
        if self.desk.day != mk.last_done(): self.desk.eod()
    def holidays(self):
        """NSE's own list of trading holidays; next year's appears in December. Expiry days and entries depend on it."""
        L = {dt.datetime.strptime(x["tradingDate"], "%d-%b-%Y").date().isoformat() for x in wd.nse("holiday-master", type="trading")["CM"]}
        if len(L) < 8: raise ValueError("छुट्टियों की सूची अधूरी")
        old = set(self.E.s.get("holidays") or []); mk.HOLIDAYS.update(L | old); self.E.s.set("holidays", sorted(L | old))
    def shares(self):
        if not self.every.R: self.every.load()
        if (self.every.day != mk.last_done().isoformat() or self.champ.day != self.every.day or self.vcp.day != self.every.day or self.pivot.day != self.every.day) and not (mk.is_open()) : self.every.build()
    # ---------- the doctor ----------
    def run_one(self, t):
        nm, f, a, b, _ = t; h = self.H[nm]
        try: f(); e = None
        except Exception as x: e = f"{type(x).__name__}: {str(x)[:90]}"
        now = time.time()
        if e is None:
            if h["bad"] >= 3: self.fix(nm, "अपने-आप फिर चालू हो गया" + (f" ({h['did']})" if h.get("did") else "")); h["fixed"] += 1
            if h["told"]: self.E.s.log(f"सुधार: {nm} फिर ठीक", "learn")
            h.update(ok=now, bad=0, err=None, next=now + (a if mk.is_open() else b), told=False, did=None); return
        h["bad"] += 1; h["err"] = e; h["next"] = now + min(30 * 2 ** h["bad"], 1800)   # try again soon, then slower
        if h["bad"] == 3: h["did"] = self.repair(nm)
        if h["bad"] >= 6 and not h["told"]: h["told"] = True; self.E.s.log(f"{nm}: {h['bad']} बार कोशिश हुई, अभी नहीं चल रहा। सौदों पर असर नहीं।", "warn")
    def repair(self, nm):
        """Three failures in a row: a fresh connection and a clean cache."""
        wd._ns = None; self.desk.cache.clear(); self.tac.clear(); return "नया connection और cache साफ़"
    def fix(self, what, did):
        L = self.E.s.get("fixes") or []; L.append(dict(at=time.time(), what=what, did=did)); self.E.s.set("fixes", L[-60:])
    def loop(self, k):
        while self.on:
            for t in self.T:
                if t[4] == k and time.time() >= self.H[t[0]]["next"] and self.on: self.run_one(t)
            time.sleep(3)
    def start(self):
        if self.on: return
        self.on = True; threading.Thread(target=self.watch, daemon=True, name="doctor").start()
    def spawn(self, nm, f, *a): self.th[nm] = t = threading.Thread(target=f, args=a, daemon=True, name=nm); t.start()
    def watch(self):
        """Once a minute: are all parts alive, is there room on the disk, is the data file healthy, is there a backup?"""
        while self.on:
            try:
                for nm, f, a in (("hub", self.loop, (0,)), ("hub-shares", self.loop, (1,))):
                    t = self.th.get(nm)
                    if not t or not t.is_alive():
                        if t: self.fix(nm, "रुका हुआ हिस्सा दोबारा चालू किया")
                        self.spawn(nm, f, *a)
                s = getattr(self.E, "scan_th", None)
                if s and not s.is_alive() and not self.E.stop_flag: self.fix("बाज़ार scanner", "रुका हुआ हिस्सा दोबारा चालू किया"); self.E.scan_th = threading.Thread(target=self.E.scan_loop, daemon=True, name="scanner"); self.E.scan_th.start()
                if time.time() - self._bk > 21600: self._bk = time.time(); self.care()
            except Exception as e: self.E.err["doctor"] = f"सुधार वाला हिस्सा: {type(e).__name__}"
            else: self.E.err.pop("doctor", None)
            time.sleep(60)
    def care(self):
        """Four times a day: check the data file, keep three copies, keep the disk clear."""
        p = self.E.s.path; d = os.path.join(os.path.dirname(p), "backup"); os.makedirs(d, exist_ok=True); c = sqlite3.connect(p, timeout=20)
        try:
            ok = c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            if ok:
                f = os.path.join(d, f"{mk.now():%Y%m%d}.db"); b = sqlite3.connect(f)
                with b: c.backup(b)
                b.close(); [os.remove(x) for x in sorted(glob.glob(os.path.join(d, "*.db")))[:-3]]
            else: self.E.alert("Data file में गड़बड़ मिली। नई खरीद रोकने की सलाह; पिछली copy सुरक्षित है।", "warn")
        finally: c.close()
        free = shutil.disk_usage(d).free / 1e6
        if free < 80: [os.remove(x) for x in sorted(glob.glob(os.path.join(d, "*.db")))[:-1]]; self.fix("Disk", "जगह कम थी, पुरानी copy हटाईं")
        self.db = dict(ok=ok, at=time.time(), free=round(free), n=len(glob.glob(os.path.join(d, "*.db"))))
    def health(self):
        n = time.time(); L = [dict(n=k, ok=h["ok"], err=h["err"], state="ठीक" if h["ok"] and not h["bad"] else "सुधार की कोशिश" if h["bad"] else "शुरू हो रहा है", bad=h["bad"]) for k, h in self.H.items()]; r = getattr(self.E, "radar", None)
        L.insert(0, dict(n="सौदों का engine", ok=self.E.beat or None, err=None if n - (self.E.beat or 0) < 180 else "धीमा", state="ठीक" if n - (self.E.beat or 0) < 180 else "जाँचें", bad=0)); L.append(dict(n="Dhan", ok=n if self.E.dhan_ok() else None, err=None, state="जुड़ा" if self.E.dhan_ok() else "जुड़ा नहीं", bad=0))
        return dict(parts=L, fixes=(self.E.s.get("fixes") or [])[::-1][:25], db=getattr(self, "db", None), errors=self.E.err, trust=self.E.s.get("scan_trust"), lessons=len(self.E.s.get("lessons") or {}))
    # ---------- commodities ----------
    # Buying a close above the 20-day high, 3-ATR trail. Daily prices Dec 2016 - Dec 2026, profit factor before / after 2022. Both halves must earn. Selling lost in every rule tested, so it is never taken.
    COMM = {"CL=F": ("Crude Oil", 4.13, 2.08), "GC=F": ("Gold", 2.46, 2.05), "SI=F": ("Silver", .93, 1.63), "NG=F": ("Natural Gas", 3.02, .57), "HG=F": ("Copper", 1.1, 1.29)}
    UNIT = {"CL=F": (1, "प्रति बैरल"), "NG=F": (1, "प्रति mmBtu"), "GC=F": (10 / 31.1035, "प्रति 10 ग्राम"), "SI=F": (1000 / 31.1035, "प्रति किलो"), "HG=F": (2.20462, "प्रति किलो")}
    @staticmethod
    def mcx_close(d):
        """Metals and energy on MCX, NSE and BSE: until 23:55, and until 23:30 while the US is on daylight saving time (second Sunday of March to first Sunday of November)."""
        sun = lambda m, k: [x for x in (dt.date(d.year, m, i) for i in range(1, 29)) if x.weekday() == 6][k]
        return dt.time(23, 30) if sun(3, 1) < d < sun(11, 0) else dt.time(23, 55)
    def mcx_open(self, n=None): n = n or mk.now(); return n.weekday() < 5 and dt.time(9, 0) <= n.time() < self.mcx_close(n.date())
    def comm_load(self):
        """Hourly: finished daily bars (today's bar is still moving, so it is left out) and the dollar in rupees."""
        if time.time() - getattr(self, "_cl", 0) < 3600: return
        out = {}
        for y in self.COMM:
            j = mk._chart(y, "6mo", "1d"); q = j["indicators"]["quote"][0]; X = [[q[k][i] for k in ("high", "low", "close")] for i, t in enumerate(j["timestamp"]) if dt.datetime.fromtimestamp(t, mk.IST).date() < mk.now().date() and None not in [q[k][i] for k in ("high", "low", "close")]]
            hh, l, c = np.array(X, float).T; p = np.r_[c[0], c[:-1]]; out[y] = dict(h=hh, c=c, A=float(sc.ewm(np.maximum(hh - l, np.maximum(abs(hh - p), abs(l - p))), 1 / 14)[-1]))
        self.cd = out; self.fx = float(mk._chart("INR=X", "1d", "5m")["meta"]["regularMarketPrice"]); self._cl = time.time()
    def comm(self):
        """Direction and decision for each commodity; rupee prices are the world price times the dollar, without import duty, so MCX differs a little (gold and silver more)."""
        out = []; fx = getattr(self, "fx", None)
        for y, (nm, a, b) in self.COMM.items():
            r, x, v = self.E.sc.rows.get(y), getattr(self, "cd", {}).get(y), self.world.q.get(y) or {}
            if not r or not x or len(x["c"]) < 25: continue
            c, h, k = x["c"], x["h"], r["st"]["k"]; ok = min(a, b) >= 1.2; hi, top = float(h[-21:-1].max()), float(h[-20:].max()); go = bool(ok and c[-1] > hi); u, w = self.UNIT[y]; rs = lambda z: round(z * fx * u, 1 if z * fx * u < 2000 else 0) if fx else None; px = v.get("px", float(c[-1])); f = f"₹{rs(top):,.0f}" if fx else f"${top:,.2f}"
            out.append(dict(s=y, n=nm, px=px, rs=rs(px), unit=w, chg=round(100 * (px / c[-1] - 1), 2) if abs(px / c[-1] - 1) < .08 else None, k=k, trend=r["st"]["trend"], hi=round(top, 2), hi_rs=rs(top), go=go, ok=ok, atr=x["A"], close=float(c[-1]), pf=[a, b],
                say=("खरीद की शर्त पूरी" if go else f"{f} के ऊपर बंद होने पर खरीद") if ok else "सौदा नहीं: पुरानी जाँच के दोनों हिस्सों में कमाई नहीं"))
        return out
    def comm_book(self, B, n):
        day = n.date().isoformat(); held = {p["s"] for p in B["open"]}; cap = self.E.capital(); fresh = lambda q: q and time.time() - q["at"] < 1500
        for p in B["open"]:
            q = self.world.q.get(p["s"])
            if p["kind"] == "Commodity" and fresh(q): p["top"] = max(p["top"], q["px"]); p["stop"] = max(p["stop"], round(p["top"] - 3 * p["A"], 4))
        self.comm_load()
        for r in self.comm() if self.mcx_open(n) else ():   # new commodity trades only while MCX, NSE and BSE trade them, 9:00 to the night close
            q = self.world.q.get(r["s"])
            if not r["go"] or r["s"] in held or not fresh(q) or self.E.s.get("kill") or self.E.mode() != "paper" or abs(q["px"] - r["close"]) > .5 * r["atr"] or any(p["s"] == r["s"] and p["xd"] == day for p in B["done"]): continue
            e, R_ = q["px"], 3 * r["atr"]; B["open"].append(dict(s=r["s"], n=r["n"], kind="Commodity", d=day, e=e, stop=round(e - R_, 4), s0=round(e - R_, 4), R=R_, t2=round(e + 2 * R_, 4), risk=round(min(.005 * cap, .2 * cap * R_ / e)), c=.0008, px=e, A=r["atr"], top=e, why="20 दिन की ऊँचाई के ऊपर बंद"))
            self.E.s.log(f"परीक्षण खाता (नकली पैसा): {r['n']} खरीदा {e:,.2f}, stop {e - R_:,.2f}", "trade")
    def vcp_book(self, B, n, Q):
        """Strict VCP: buys only in the last minutes, when the day's volume is known. Stop 2 daily ATRs under the best price, never lower."""
        V = self.vcp; S = self.E.s; day = n.date().isoformat(); cap = self.E.capital()
        for p in B["open"]:
            q = Q.get(p["s"])
            if p["kind"] == "VCP" and q and time.time() - q["at"] < 1500: p["top"] = max(p["top"], q["px"]); p["stop"] = max(p["stop"], round(p["top"] - vp.STOP * p["A"], 2))
        if not V.L or not mk.is_open(n) or V.day != mk.last_done(n).isoformat(): return
        q = wd.spark(sorted(V.L)); last = dt.time(15, 5) <= n.time() and mk.entry_ok(n); mine = [p for p in B["open"] + B["done"] if p["kind"] == "VCP"]; left = min(4 - sum(p["kind"] == "VCP" for p in B["open"]), 2 - sum(p["d"] == day for p in mine)); held = {p["s"] for p in B["open"]} | {t["symbol"] + ".NS" for t in self.E.open_trades()}
        for s, r in sorted(V.L.items(), key=lambda z: -z[1]["rs"]):
            x = q.get(s)
            if not x or time.time() - x["at"] > 1500: continue
            V.now[s] = dict(px=round(x["px"], 2), say="ऊँचाई टूटी, volume की जाँच 3:05 बजे" if x["px"] > r["lv"] else None)
            if not last or x["px"] <= r["lv"]: continue
            try: j = mk._chart(s, "1d", "5m")
            except Exception: continue
            z = j["indicators"]["quote"][0]; b = [(t, c, v or 0) for t, c, v in zip(j.get("timestamp") or [], z["close"], z["volume"]) if c]
            if not b or dt.datetime.fromtimestamp(b[-1][0], mk.IST).date() != n.date(): continue
            m = dt.datetime.fromtimestamp(b[-1][0], mk.IST); g = V.judge(r, b[-1][1], sum(k[2] for k in b), max(.5, vp.BY15 - .003 * max(0, 915 - m.hour * 60 - m.minute - 5))); V.now[s]["say"] = g["why"] or "शर्तें पूरी"
            if not g["ok"] or left <= 0 or s in held or S.get("kill") or self.E.mode() != "paper" or sum(p["pnl"] for p in B["done"] if p["xd"] == day) <= -.015 * cap: continue
            bad = self.world.bad(r["t"])
            if bad: V.now[s]["say"] = "खरीद रोकी: " + str(bad)[:60]; continue
            e, R = g["e"], g["e"] - g["stop"]; risk = min(.0025 * cap, .2 * cap * R / e); left -= 1; held.add(s)
            B["open"].append(dict(s=s, n=r["t"], kind="VCP", d=day, e=e, stop=g["stop"], s0=g["stop"], R=R, t2=round(e + 2 * R, 2), risk=round(risk), c=.0025, px=e, A=r["atr"], top=e, why="सिकुड़न " + " → ".join(f"{w:g}%" for w in r["w"]) + f", volume {g['pace']:.1f} गुना"))
            S.log(f"परीक्षण खाता (नकली पैसा): VCP में {r['t']} खरीदा {e:,.2f}, stop {g['stop']:,.2f}", "trade")
    # ---------- Paper test book: world markets and shares outside F&O ----------
    def book(self):
        B = self.E.s.get("lab") or dict(open=[], done=[]); n = mk.now(); day = n.date().isoformat(); held = {p["s"] for p in B["open"]}; T = [r for r in self.every.takes()[:60] if r["s"].endswith(".BO")] if mk.entry_ok(n) and not self.vcp.strict() else []   # NSE shares trade in the main Paper account (scanner.wide)
        watch = {r["s"] for r in T} | {p["s"] for p in B["open"] if p["s"] in ev.ALL and mk.is_open(n)}; Q = wd.spark(sorted(watch)) if watch else {}; Q.update(self.world.q); self.every.live = {s: round(q["px"], 2) for s, q in Q.items() if s in ev.ALL}; fresh = lambda q: q and time.time() - q["at"] < 1500
        self.comm_book(B, n); self.vcp_book(B, n, Q); held = {p["s"] for p in B["open"]}
        for p in list(B["open"]):
            q = Q.get(p["s"]); 
            if p["kind"] not in ("Champion", "Commodity", "VCP", pv.KIND) and p.get("td") != day and self.trail(p): p["td"] = day
            if not fresh(q): continue
            x = q["px"]; p["px"] = x; why = "stop" if x <= p["stop"] else "9 दिन के औसत के नीचे बंद" if p.get("out") and mk.is_open(n) else "समय पूरा" if p["kind"] != "Commodity" and (n.date() - dt.date.fromisoformat(p["d"])).days >= (87 if p["kind"] == "VCP" else 57) else None
            if why: r = (x - p["e"] - p["c"] * p["e"]) / p["R"]; B["open"].remove(p); B["done"].append(dict(p, x=x, xd=day, r=round(r, 2), pnl=round(r * p["risk"]), why=why)); self.E.s.log(f"परीक्षण खाता: {p['n']} बंद, {round(r * p['risk']):+,} रुपये (नकली)")
        own = ("Champion", pv.KIND); today = sum(p["d"] == day and p["kind"] not in own for p in B["open"] + B["done"]); cap = self.E.capital(); wn = sum(p["kind"] == "दुनिया" for p in B["open"]); lost = sum(p["pnl"] for p in B["done"] if p["xd"] == day)
        for r in [*T, *sorted((dict(x, n=x["n"]) for x in self.world.rows.values() if x.get("take")), key=lambda x: -x["odds"]["new"])]:
            s = r["s"]; q = Q.get(s); W = s not in ev.ALL
            if s in held or not fresh(q) or today >= 4 or sum(p["kind"] not in own for p in B["open"]) >= 10 or W and wn >= 4 or lost <= -.015 * cap or self.E.s.get("kill") or any(p["s"] == s and (n.date() - dt.date.fromisoformat(p["xd"])).days < 10 for p in B["done"]): continue
            e, R = q["px"], q["px"] - r["stop"]; first = (r["t2"] - r["lv"] * 1.0005) / 2
            if not (e > r["lv"] and R > 0 and R <= 1.35 * first) or r["room"] < 99 and (r["lv"] + r["room"] * first - e) / R < 2 or not W and self.world.bad(s[:-3]): continue
            c = dict(cry=.003, us=.001).get(r.get("g"), .0008) if W else .004; risk = min(.005 * cap, .2 * cap * R / e); B["open"].append(dict(s=s, n=r["n"], kind="दुनिया" if W else "शेयर", d=day, e=e, stop=r["stop"], s0=r["stop"], R=R, t2=round(e + 2 * R, 4), risk=round(risk), c=c, px=e, why="21 दिन की ऊँचाई टूटी" if W else {"ath_tight": "All-time high के पास सिकुड़न टूटी"}.get(r["g"], "All-time low से मुड़कर ऊँचाई टूटी"))); held.add(s); today += 1; wn += W
            self.E.s.log(f"परीक्षण खाता (नकली पैसा): {r['n']} खरीदा {e:,.2f}, stop {r['stop']:,.2f}")
        B["done"] = B["done"][-500:]; self.E.s.set("lab", B)
    def trail(self, p):
        """Stop moves up under the newest demand swing, never down."""
        try:
            j = mk._chart(p["s"], "6mo", "1d"); q = j["indicators"]["quote"][0]; a = np.array([[q[k][i] for k in ("open", "high", "low", "close")] for i in range(len(j["timestamp"])) if None not in [q[k][i] for k in ("open", "high", "low", "close")]], float); o, h, l, c = a.T
            c0 = np.r_[c[0], c[:-1]]; A = sc.ewm(np.maximum(h - l, np.maximum(abs(h - c0), abs(l - c0))), 1 / 14)[-1]; p["stop"] = max(p["stop"], float(sc.zone_stop(dict(o=o, h=h, l=l, c=c, A=A), c[-1]))); return True
        except Exception: return False
    def lab(self):
        B = self.E.s.get("lab") or dict(open=[], done=[]); D = B["done"]; w = [p for p in D if p["r"] > 0]
        return dict(open=[dict(p, pnl=round((p["px"] - p["e"]) / p["R"] * p["risk"])) for p in B["open"]], done=D[::-1][:30], n=len(D), win=round(100 * len(w) / len(D)) if D else None, pnl=sum(p["pnl"] for p in D), avg=round(sum(p["r"] for p in D) / len(D), 2) if D else None)
    # ---------- technical analysis of anything ----------
    def find(self, q):
        q = q.strip().upper(); I = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN"}; L = [(k, k) for k in I if q in k] + [(s, v[0]) for s, v in wd.W.items() if q in v[0].upper() or q == s]
        A = [(s, v[0]) for s, v in ev.ALL.items() if q in s or q in v[0].upper()]; A.sort(key=lambda x: (x[0].split(".")[0] != q, not x[0].startswith(q), not x[1].upper().startswith(q), x[0].endswith(".BO"), len(x[0]))); return [dict(s=I.get(s, s), n=n, t=s) for s, n in (L + A)[:14]]
    def ta(self, s, tf):
        if tf not in TF: raise ValueError("Time frame सही नहीं")
        s = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN"}.get(s, s)
        if s not in ev.ALL and s not in wd.W: s = s + ".NS" if s + ".NS" in ev.ALL else s + ".BO"
        if s not in ev.ALL and s not in wd.W: raise ValueError("यह नाम नहीं मिला")
        c = self.tac.get((s, tf))
        if c and time.time() - c[0] < 120: return c[1]
        b = self.E.sc.B.get(s[:-3] if s.endswith(".NS") else s) if tf == "1d" else None
        if b: X = [list(z) for z in zip(b["o"], b["h"], b["l"], b["c"], b["ser"].volume)]   # the scanner's bars already hold NSE's own close
        else: j = mk._chart(s, *TF[tf][1:]); q = j["indicators"]["quote"][0]; X = [[q[k][i] for k in ("open", "high", "low", "close")] + [q["volume"][i] or 0] for i in range(len(j.get("timestamp") or [])) if None not in [q[k][i] for k in ("open", "high", "low", "close")]]
        if len(X) < 60: raise ValueError("इस time frame में काफ़ी data नहीं है")
        o, h, l, c_, v = np.array(X[-1500:], float).T; h, l = np.maximum(h, np.maximum(o, c_)), np.minimum(l, np.minimum(o, c_)); r = ta.read(o, h, l, c_, v, tf[-1] in "mh" )
        if len(c_) > 210 and tf == "1d":
            p = np.r_[c_[0], c_[:-1]]; A = sc.ewm(np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))), 1 / 14); r["pats"] = [dict(n=sc.PN[k], avg=sc.PT[k]["avg"], h2=sc.PT[k]["h2"]) for k in sorted({k + ("+" if d > 0 else "-") for k, d in patterns.find(patterns.ctx(o, h, l, c_, A, sc.span(c_, 20), sc.span(c_, 50), sc.span(c_, 200)), len(c_) - 1)})]
        r.update(s=s, name=(ev.ALL.get(s) or wd.W.get(s))[0], tf=tf, tfn=TF[tf][0], tested=tf == "1d", bars=[[round(float(z), 2) for z in x[:4]] for x in X[-60:]]); self.tac = dict(list(self.tac.items())[-60:]); self.tac[s, tf] = (time.time(), r); return r
