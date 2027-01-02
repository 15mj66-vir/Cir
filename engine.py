"""The autonomous loop: data > scan > committee > Risk Guardian > paper order > monitoring > exit > audit > learning. It runs on the server day and night; no screen has to be open."""
import datetime as dt, json, math, os, threading, time, traceback
import numpy as np
import agents as AG, orders as OD, arena as AR, desk as DK, data as D, intel as IC, microlab as ML, quant as Q, rank, risk as RK
from broker import Paper, charges
from store import Store
import secs, algo, greek50, premarket, school, council, angel, dhan, real, opt, voice, broker, lists, both, assess, cortex, train, shield, deal, ten, trio, wave, momo, optcheck, omom, plays, index50, decide, hunter, chartx, room, htf, obook, envir, dept, foot, analysis, hlink, pfguard, dates as DT
START = 2_000_000.0; M = rank.M; CFG = threading.RLock()
SECT = json.load(open(__file__.rsplit("/", 1)[0] + "/sector.json")) if "/" in __file__ else json.load(open("sector.json"))
XW = {0: "stop loss लगा", 1: "ट्रेंड टूटा, stop के नीचे बंद", 2: "25 दिन में आगे नहीं बढ़ा", 3: "समय पूरा", 5: "आपातकालीन बंदी", 6: "आपने बंद किया"}
ncdf = lambda x: .5 * (1 + math.erf(x / 2 ** .5))
def greeks(S, K, T, v, cp):
    v = max(v, .03); T = max(T, 1e-4); d = (math.log(S / K) + (.06 + v * v / 2) * T) / (v * T ** .5); n = math.exp(-d * d / 2) / 2.5066; return dict(delta=ncdf(d) - (cp < 0), gamma=n / (S * v * T ** .5), theta=-(S * n * v / (2 * T ** .5)) / 365, vega=S * n * T ** .5 / 100)

class Engine:
    def __init__(self, folder, notify=lambda t, b: None, live=True):
        self.s = Store(folder); self.H = D.History(folder); self.Q = D.Quotes(); self.B = Paper(self.s); self.O = D.Options(); self.an = angel.Angel(folder, self.s.log); self.dn = dhan.Dhan(folder, self.s.log); self.dh = self.Q.dh = self.O.dh = angel.Live(self.an, self.dn); self.real = real.Real(self, folder); self.opt = opt.Desk(self); self.voice = voice.Voice(self); self.lists = lists.Lists(self); self.both = both.Both(self); self.train = train.Train(self); self.shield = shield.Shield(self); self.pfg = pfguard.Guard(self); self.deal = deal.Deal(self); self.ten = ten.Ten(self); self.trio = trio.Trio(self); self.wave = wave.Wave(self); self.momo = momo.Momo(self); self.pace = momo.Reader(self); self.oc = optcheck.Check(self, folder); self.omom = omom.Omom(self); self.plays = plays.Plays(self); self.i50 = index50.Index50(self); self.dec = decide.Decide(self); self.dec.old = True; self.dec5 = decide.Fast(self); self.hunt = hunter.Hunter(self); self.greek = greek50.Greeks(self); self.algo = algo.Algo(self, folder); self.secs = self.dn.secs = secs.Secs(self, folder); self.chartx = chartx.Chart(self); self.room = room.Room(self); self.htf = htf.Desk(self); self.ob = obook.Book(self); self.env = envir.Dept(self); self.g200 = dept.Grand(self); self.foot = foot.Foot(self); self.anl = analysis.Lab(self); self.s.room = self.room.stamp; self.school = school.School(self, folder); self.pm = premarket.Premarket(self); self.hedge = hlink.make(self); self.pre = assess.Pre(self); self.asks = {}; self.optv = None; self.note = notify; self.S = None; self.ev = {}; self.evok = False; self.ctx = None; self.nf = None; self.vix = 0.0; self.comf = {}
        self.gift = None; self.err = {}; self.beat = time.time(); self.busy = None; self.tried = {}; self.lock = threading.RLock(); self.t = {}; self.mis = 0
        self.arena = AR.Arena(self, M, rank.score); self.desk = DK.Desk(self, folder); self.ml = ML.Lab(self); self.ic = IC.Center(self); self.cx = cortex.Cortex(self, folder); self.tape = IC.FR.Tape(folder); self.obo = OD.Watch(self.s)
        if self.s.get("launch") is None: self.s.set("launch", D.last_done().isoformat()); self.s.log("system", "ऐप शुरू: ₹20,00,000 की नकली पूँजी, Paper Mode")
        D.HOL.update(self.s.get("holidays") or [])
        if not self.s.get("auto1226"):          # the owner, 26 Dec 2026: everything on paper runs by itself and the training starts. The Kill Switch and the rules he gave stay as they are.
            self.s.set("auto1226", 1); [self.s.set(k, False) for k in ("arena_off", "train_off", "ten_off", "hedge_off", "school_off")]; self.setc(ask_first=False); d = D.now().date()
            if not self.s.get("train_plan") or self.s.get("train_plan")["b"] < d.isoformat(): self.s.set("train_plan", dict(a=d.isoformat(), b=(d + dt.timedelta(60)).isoformat(), days=60, eq=self.train.total()))
            self.s.log("owner", "Paper में सब टीमें और ट्रेनिंग अपने आप चालू")
        if not self.s.get("paper1227"):          # the owner, 27 Dec 2026: start paper trading, the momentum team too
            self.s.set("paper1227", 1); self.s.set("wave_off", False); self.s.log("owner", "Momentum टीम की Paper trading चालू")
        if not self.s.get("omom1227"):          # the owner, 27 Dec 2026: momentum is traded in options only. The share team buys nothing new; what it holds it manages to the end.
            self.s.set("omom1227", 1); self.s.set("wave_off", True); self.s.set("omom_off", False); self.s.log("owner", "Momentum अब सिर्फ़ ऑप्शन में: शेयर वाली टीम के नए सौदे बंद, ऑप्शन वाली टीम चालू")
        if not self.s.get("allmom1227"):          # the owner, 27 Dec 2026, 2:40: momentum is to be traded everywhere, not in options only. The share teams of a month and of 5-10 days both buy again.
            self.s.set("allmom1227", 1); self.s.set("wave_off", False); self.s.set("momo_off", False); self.s.log("owner", "Momentum हर जगह: शेयर वाली दोनों टीमें (महीना और 5-10 दिन) चालू")
        if (self.s.get("omom") or {}).get("ver") != omom.VER:          # the study of the older option teams, run on five years of the same real minute prices (research/index50_2026-12-27/om.py); the server need not ask Dhan for them again
            try: self.s.set("omom", json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "omom_ev.json"))))
            except (OSError, ValueError): pass
        if not self.s.get("idx501227"):          # the owner, 27 Dec 2026, 3:19: one engine and one team of its own for options of NIFTY 50 and SENSEX inside the day. The two older teams on the same contracts passed nothing in that study and would stand in its way: no new trades, until he switches them on.
            self.s.set("idx501227", 1); self.s.set("idx50_off", False); self.s.set("omom_off", True); self.s.set("play_off", True); self.s.log("owner", "NIFTY 50 और SENSEX का अलग इंजन चालू; पुरानी ऑप्शन Momentum टीम और रणनीति टीम के नए सौदे रुके, क्योंकि जाँच में उनका कोई तरीक़ा पास नहीं हुआ")
        if live and not self.s.get("only1227"):          # the owner, 27 Dec 2026, 23:28: no trades in shares; for now only NIFTY 50 and SENSEX
            self.s.set("only1227", 1); self.setc(only=["NIFTY", "SENSEX"]); self.s.log("owner", "नए सौदे सिर्फ़ NIFTY 50 और SENSEX में; शेयर, MCX और बाकी index के नए सौदे बंद")
        if live: threading.Thread(target=self.run, daemon=True, name="engine").start(); self.obo.start(); threading.Thread(target=self.ob.run, daemon=True, name="obook").start(); threading.Thread(target=self.env.run, daemon=True, name="envir").start(); threading.Thread(target=self.g200.run, daemon=True, name="dept").start(); threading.Thread(target=self.anl.run, daemon=True, name="analysis").start(); threading.Thread(target=self.real.run, daemon=True, name="real").start(); threading.Thread(target=self.arena.run, daemon=True, name="arena").start(); threading.Thread(target=self.sides, daemon=True, name="sides").start(); threading.Thread(target=self.ten.run, daemon=True, name="ten").start(); threading.Thread(target=self.trio.run, daemon=True, name="trio").start(); threading.Thread(target=self.wave.run, daemon=True, name="wave").start(); threading.Thread(target=self.momo.run, daemon=True, name="momo").start(); threading.Thread(target=self.pace.run, daemon=True, name="pace").start(); threading.Thread(target=self.oc.run, daemon=True, name="optcheck").start(); threading.Thread(target=self.omom.run, daemon=True, name="omom").start(); threading.Thread(target=self.i50.run, daemon=True, name="idx50").start(); threading.Thread(target=self.dec.run, daemon=True, name="dec").start(); threading.Thread(target=self.dec5.run, daemon=True, name="dec5").start(); threading.Thread(target=self.hunt.run, daemon=True, name="hunt").start(); threading.Thread(target=self.greek.run, daemon=True, name="greek").start(); threading.Thread(target=self.algo.run, daemon=True, name="algo").start(); threading.Thread(target=self.secs.run, daemon=True, name="secs").start(); threading.Thread(target=self.secs.listen, daemon=True, name="ticks").start(); threading.Thread(target=self.secs.slisten, daemon=True, name="sticks").start(); threading.Thread(target=self.school.run, daemon=True, name="school").start(); threading.Thread(target=self.pm.run, daemon=True, name="premarket").start(); threading.Thread(target=self.school.nights, daemon=True, name="schooln").start(); threading.Thread(target=self.hedge.run, args=(100,), daemon=True, name="hedge").start(); threading.Thread(target=self.desk.run, daemon=True, name="desk").start(); threading.Thread(target=self.ml.run, daemon=True, name="books").start(); threading.Thread(target=self.ml.runslow, daemon=True, name="micro").start(); threading.Thread(target=self.ic.run, daemon=True, name="intel").start(); threading.Thread(target=self.cx.run, daemon=True, name="cortex").start(); threading.Thread(target=self.train.loop, daemon=True, name="train").start()
    # ---------- account ----------
    def cfg(self): return {**dict(paused=False, emergency=False, reviewed=False, ask_first=False, est_ok=False, pop=50, only=None), **(self.s.get("cfg") or {})}
    def setc(self, **k):
        """Settings have a lock of their own, so that the Kill Switch never waits for a round that is talking to the exchange."""
        with CFG: self.s.set("cfg", {**self.cfg(), **k})
    # ---------- his yes and no ----------
    def propose(self, text, go, sec=300):
        """Ask before the trade; nothing is bought until his yes. The question ends after five minutes, because the price has moved by then."""
        i = int(time.time() * 1000) % 10 ** 9
        while i in self.asks: i += 1
        self.asks[i] = dict(id=i, t=text, go=go, till=time.time() + sec); self.arena.say("ask", text, ask=i, till=time.time() + sec); self.note("हाँ या नहीं?", text); return i
    def pending(self): n = time.time(); self.asks = {k: v for k, v in self.asks.items() if v["till"] > n}; return [dict(id=v["id"], t=v["t"], till=v["till"]) for v in self.asks.values()]
    def answer(self, i, yes):
        self.pending(); a = self.asks.pop(int(i), None)
        if not a: return "यह सवाल पुराना हो गया, कोई सौदा नहीं हुआ।"
        self.s.log("owner", ("हाँ: " if yes else "नहीं: ") + a["t"][:150])
        if not yes: return "ठीक है, यह सौदा नहीं लिया।"
        r = a["go"](); ok, w = r if isinstance(r, tuple) else (bool(r), ""); return ("सौदा ले लिया। " if ok else "सौदा नहीं हुआ: ") + (w or ("" if ok else "जाँच में शर्त अब पूरी नहीं है।"))
    def undo(self, pid):
        """His no after a paper trade was taken at once: it is closed at the next price."""
        L = [k for k in (self.lock, self.arena.lock) if k.acquire(timeout=20)]          # a round in progress would otherwise write its older copy over his order
        try: return self._undo(pid)
        finally: [k.release() for k in L]
    def _undo(self, pid):
        p = next((p for p in self.s.pos("ARENA", "OPEN") + self.s.pos("MAIN", "OPENING") + self.s.pos("MAIN", "OPEN") if p["id"] == int(pid)), None)
        if not p: return "यह सौदा पहले ही बंद है।"
        p["flag"] = "आपने नहीं कहा" if "agent" in p else 6; self.s.put(p); self.s.log("owner", f"नहीं: {p['label']} बंद करने का आदेश"); return f"{p['label']} बंद कर रहा हूँ।"
    def live_price(self, s): r = next((x for x in self.both.X if x["s"] == s), None); return bool(r and r.get("live"))
    def sides(self):
        while True:
            try: self.both.tick(D.now()); self.err.pop("दोनों तरफ़", None)
            except Exception as e: self.err["दोनों तरफ़"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(60)
    def open(self): return self.s.pos("MAIN", "OPENING") + self.s.pos("MAIN", "OPEN") + self.s.pos("MAIN", "CLOSING")
    def account(self):
        P = self.open(); C = self.s.pos("MAIN", "CLOSED"); real = sum(p["pnl"] for p in C); un = sum((p.get("mark", p["entry"]) - p["entry"]) * p["side"] * p["have"] + p.get("booked", 0) - p["fees"] for p in P if p["have"] or p.get("booked")); used = sum(p["entry"] * p["have"] * p["margin"] for p in P); OP = self.s.pos("OPT", "OPEN"); real += sum(p["pnl"] for p in self.s.pos("OPT", "CLOSED")); un += sum(p["pnl"] for p in OP); used += sum(p["full"] for p in OP)
        for p in P:
            if p["status"] == "OPENING": used += max(0, p["qty"] - p["have"]) * p["ref"] * p["margin"]
        eq = START + real + un; n = D.now(); d0 = n.date().isoformat(); w0 = (n.date() - dt.timedelta(n.weekday())).isoformat(); b = self.s.get("base") or {}
        if b.get("d") != d0: b = {**b, "d": d0, "deq": eq}
        if b.get("w") != w0: b = {**b, "w": w0, "weq": eq}
        b["peak"] = max(b.get("peak", START), eq)
        if b != self.s.get("base"): self.s.set("base", b)
        c = self.cfg(); return dict(optrisk=sum(p["risk"] for p in OP), eq=eq, start=START, cash=START + real - used + min(0, un), used=used, real=real, un=un, day=eq - b["deq"], week=eq - b["weq"], dd=max(0.0, 1 - eq / b["peak"]), peak=b["peak"], vix=self.vix, mismatch=self.mis > 2, **c)
    # ---------- loop ----------
    def run(self):
        while True:
            try: self.tick(); self.err.pop("loop", None)
            except Exception as e: self.err["loop"] = f"{type(e).__name__}: {e}"[:200]; traceback.print_exc()
            self.beat = time.time(); n = D.now(); time.sleep(8 if self.s.pos("OPT", "OPEN") and D.nse_open(n) else 15 if D.nse_open(n) or D.mcx_open(n) and self.open() else 40)
    def every(self, k, sec):
        if time.time() - self.t.get(k, 0) < sec: return False
        self.t[k] = time.time(); return True
    def tick(self):
        n = D.now()
        if self.every("dhan", 600): threading.Thread(target=self.dh.renew, daemon=True).start()
        if self.dn.dead() and D.tday(D.now().date()) and 7 <= D.now().hour < 15 and self.s.get("dhan_told") != D.now().date().isoformat():
            self.s.set("dhan_told", D.now().date().isoformat())
            try: self.note("Dhan का token ख़त्म हो गया", "Risk Guardian में Dhan का live data खोलकर नया token डालें। तब तक SENSEX के सौदे और सेकंड वाले चार्ट नहीं चलेंगे।")
            except Exception: pass
        if self.busy is None and self.need_eod(n) and self.every("eod", 600): self.busy = "eod"; threading.Thread(target=self._bg, args=(self.nightly,), daemon=True).start()
        if self.busy is None and self.every("com", 3600 if self.comf else 300): self.busy = "com"; threading.Thread(target=self._bg, args=(self.commodities,), daemon=True).start()
        if self.every("gift", 90): threading.Thread(target=self.pullgift, daemon=True).start()
        if self.every("lists", 900): self.lists.kick()
        if self.every("ev", 21600 if self.evok else 900): self.refresh()
        P = self.open(); eq = D.nse_open(n); mc = D.mcx_open(n); want = []
        if eq or self.every("idle", 900): want += ["^NSEI", "^INDIAVIX"] + [self.Q.key(p["mkt"], p["sym"]) for p in P if p["mkt"] == "EQ"] + [r["s"] + ".NS" for r in self.plan()[:6]]
        if mc or self.every("idlec", 900): want += ["INR=X"] + [k for k in D.COM if k != "HG=F"]
        if want: self.Q.pull(want)
        v = self.Q.c.get("^INDIAVIX"); self.vix = v["p"] if v else self.vix
        with self.lock:
            self.orders(eq, mc); self.protect(eq, mc); self.reconcile()
            if eq and n.time() >= dt.time(9, 16) and n.time() < dt.time(15, 0): self.enter_eq(n)
            if mc and dt.time(9, 5) <= n.time() < dt.time(22, 30): self.enter_com(n)
            if eq:
                try: self.opt.tick(n); self.err.pop("ऑप्शन", None)
                except Exception as e: self.err["ऑप्शन"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            if eq and self.every("lab", 240):
                try: self.lab(n); self.err.pop("option chain", None)
                except Exception as e: self.err["option chain"] = f"{type(e).__name__}"[:80]
            if (eq or mc) and self.every("snap", 300) or not self.s.one("SELECT at FROM eq LIMIT 1"): self.s.x("INSERT OR REPLACE INTO eq VALUES(?,?)", time.time(), self.account()["eq"])
        if self.busy is None and self.every("optv", 60 if eq else 1800): self.busy = "optv"; threading.Thread(target=self._bg, args=(self.optview,), daemon=True).start()
        for w in RK.halts(self.account()):
            if self.every("halt" + w[:12] + n.date().isoformat(), 86400): self.s.log("risk", "नई एंट्री बंद: " + w); self.note("नई एंट्री बंद", w)
    def pullgift(self):
        """GIFT Nifty from NSE's own feed, for the strip above every page."""
        try: self.gift = self.pm.gift(); self.err.pop("GIFT Nifty", None)
        except Exception as e: self.err["GIFT Nifty"] = type(e).__name__
    def optview(self):
        if not self.opt.b or D.nse_open(): self.opt.candles()
        self.optv = {**self.opt.view(), "dec": self.opt.decision()}; self.s.set("optv", self.optv)
    def _bg(self, f):
        k = self.busy
        try: f(); self.err.pop(k, None)
        except Exception as e: self.err[k] = f"{type(e).__name__}: {e}"[:160]; traceback.print_exc()
        finally: self.busy = None
    # ---------- data and plan ----------
    def need_eod(self, n): return self.S is None or not self.H.days or self.H.days[-1] < D.last_done(n)
    def refresh(self):
        try: self.ev = D.events(); self.evok = True; self.err.pop("नतीजों की तारीख़ें", None)
        except Exception as e: self.evok = False; self.err["नतीजों की तारीख़ें"] = type(e).__name__
        try: self.s.set("bands", D.bands()); self.err.pop("circuit सीमा", None)
        except Exception as e: self.err["circuit सीमा"] = type(e).__name__
        try: h = D.holidays(); D.HOL.update(h); self.s.set("holidays", sorted(D.HOL))
        except Exception: pass
    def event(self, s):
        n = D.now().date(); a = n if D.tday(n) else D.next_day(n); b = D.next_day(a)
        for d, w in self.ev.get(s, []):
            if a <= d <= b and ("result" in w.lower() or "financial" in w.lower()): return f"{d:%d-%m} को नतीजे: अभी नई ख़रीद नहीं"
        return None
    def nightly(self):
        cuts = self.H.update(D.last_done()); self.arena.split(cuts); self.ten.split(cuts); self.trio.split(cuts); self.wave.split(cuts); self.momo.split(cuts)
        for p in self.open():
            f = cuts.get(p["sym"]) if p["mkt"] == "EQ" else None
            if f: self.split(p, f)
        ds, o, h, l, c = D.index("^NSEI", "NIFTY 50", self.H.days[-1]); self.nf = dict(Q.features(o, h, l, c, np.ones(len(c))), d=[DT.num(x) for x in ds])
        S = rank.scan(self.H); names = {s: j for j, s in enumerate(self.H.names)}; g = {}
        for s in S["feats"]:
            x = S["RS"][names[s], -1]
            if x == x: g.setdefault(SECT.get(s), []).append(x)
        self.ctx = dict(sector=SECT, secrs={k: float(np.mean(v)) for k, v in g.items() if k and len(v) >= 5}, breadth=float(S["breadth"][-1]), event=self.event); self.S = S; self.regime = AG.regime(self.nf, self.vix or 15, S["breadth"][-1])
        last = [r for r in S["rows"] if r["t"] == len(self.H.days) - 1]; best = {}
        for r in sorted(last, key=lambda r: -r["score"]):
            if r["s"] not in best: best[r["s"]] = r; r["also"] = []
            else: best[r["s"]]["also"].append(Q.NAMES[r["k"]])
        rows = []
        for r in list(best.values())[:25]:
            f = S["feats"].get(r["s"]); st = M["tour"][r["k"]]["status"]
            if f is None: continue
            r = {**r, "st": RK.cap_stop(r["c"], r["st"]), "sector": SECT.get(r["s"]), "name": Q.NAMES[r["k"]], "status": st, "ag": AG.equity(r, f, S, self.ctx, M), "atrp": r["a"] / r["c"], "pass": bool(r["score"] >= S["bar"] and st in ("approved", "conditional")), "line": [round(float(x), 2) for x in f["c"][-90:]]}; rows.append(r)
        self.s.set("plan", dict(day=self.H.days[-1].isoformat(), for_=D.next_day(self.H.days[-1]).isoformat(), breadth=float(S["breadth"][-1]), bar=S["bar"], rows=rows, regime=self.regime, uni=S["uni"], n=len(last), secs=sorted(((k, round(v * 100)) for k, v in self.ctx["secrs"].items()), key=lambda x: -x[1])))
        with self.lock:
            for p in self.s.pos("MAIN", "OPEN"):
                if p["mkt"] == "EQ": self.manage(p, *self._eqbars(p["sym"]))
        self.arena.evening(S, self.H)
        self.shadow(S); self.s.log("scan", f"{self.H.days[-1]:%d-%m-%Y} का स्कैन: {S['uni']} शेयर, {len(last)} संकेत, {sum(r['pass'] for r in rows)} ML से पास, बाज़ार की मज़बूती {S['breadth'][-1] * 100:.0f}%")
    def _eqbars(self, s): ix, o, h, l, c, v = self.H.bars(s); return [self.H.days[i] for i in ix], Q.features(o, h, l, c, v)
    def split(self, p, f):
        for k in ("entry", "stop", "stop0", "best", "atr", "ref", "mark"): p[k] = p[k] * f if p.get(k) else p.get(k)
        for x in self.s.q("SELECT id FROM fills WHERE pid=?", p["id"]): self.s.x("UPDATE fills SET qty=qty/?,price=price*? WHERE id=?", f, f, x["id"])
        self.s.x("UPDATE orders SET qty=qty/?,filled=filled/? WHERE pid=?", f, f, p["id"]); p["qty"] /= f; p["have"] /= f; self.s.put(p); self.s.log("trade", f"{p['sym']}: split/bonus के हिसाब से मात्रा और stop ठीक किए (×{f:.3f})")
    def mcx_ratio(self, y, est):
        """MCX's own last close over the one worked out from the world price (duty and premium), so that the bars and the live rupee price speak of the same thing."""
        if self.dh.on():
            try:
                q = self.dh.quotes([y]).get(y); r = q["prev"] / est if q else 0
                if .75 < r < 1.35: self.Q.fac[y] = r; self.s.set("mcx_fac", self.Q.fac)
            except Exception as e: self.err["MCX भाव"] = type(e).__name__
            else: self.err.pop("MCX भाव", None)
        if not self.Q.fac: self.Q.fac.update(self.s.get("mcx_fac") or {})
        return self.Q.fac.get(y, 1.)
    def commodities(self):
        n = D.now(); cut = n.date() if n.hour >= 5 else n.date() - dt.timedelta(1); fd, _, _, _, fc, _, _ = D.daily("INR=X"); fx = dict(zip(fd, fc)); out = {}
        for y in ("GC=F", "SI=F", "CL=F", "NG=F"):
            ds, o, h, l, c, v, _ = D.daily(y); x = []; last = fc[0]
            for d in ds: last = fx.get(d, last); x.append(last)
            x = np.array(x) * D.COM[y][1]; k = [i for i, d in enumerate(ds) if d < cut]; r = self.mcx_ratio(y, float(c[k[-1]] * x[k[-1]])); x = x * r; f = Q.features(*(a[k] * x[k] for a in (o, h, l, c)), np.maximum(v[k], 1)); f["d"] = [DT.num(ds[i]) for i in k]; out[y] = ([ds[i] for i in k], f)
        self.comf = out
        self.arena.commodity_bars(out)
        with self.lock:
            for p in self.s.pos("MAIN", "OPEN"):
                if p["mkt"] == "COM" and p["sym"] in out: self.manage(p, *out[p["sym"]])
    def plan(self):
        p = self.s.get("plan") or {}; return [r for r in p.get("rows", []) if r["pass"]] if p.get("for_") == D.now().date().isoformat() else []
    # ---------- entries ----------
    def modelbad(self, k):
        r = [p["R"] for p in self.s.pos("MAIN", "CLOSED") if p["strat"] == k][-20:]
        if len(r) >= 12 and sum(x for x in r if x > 0) < .7 * -sum(x for x in r if x < 0): return "पिछले 20 ट्रेड में कमज़ोर: रणनीति अपने आप रुकी"
    def corr(self, a):
        def f(p):
            try:
                i, j = self.H.names.index(a), self.H.names.index(p["sym"]); x = DT.rows(self.S["C"][[i, j], -75:], 40, 60); return float(np.corrcoef(x)[0, 1]) if x is not None and x.std(1).min() > 0 else 0.0
            except Exception: return 0.0
        return f
    def decide(self, key, sym, act, why, **k):
        L = self.s.get("dec") or []; o = next((x for x in L if x["key"] == key), None); r = dict(key=key, sym=sym, act=act, why=why, at=time.time(), **k)
        if o and o["act"] == act and o["why"] == why: return
        self.s.set("dec", ([r] + [x for x in L if x["key"] != key])[:80])
        if not o or o["act"] != act: self.s.log("decision", f"{k.get('label', sym)}: {act}, {why}")
    def lowpop(self, k=None):
        """The main account's own strategies win 21 to 31% of the time; the owner takes nothing at 50% or less. His own spoken orders are not touched."""
        m = self.cfg()["pop"]; return bool(m) and (k is None or ((M["tour"].get(k) or {}).get("all") or {}).get("win", 0) <= m)
    def enter_eq(self, n):
        pl = self.s.get("plan") or {}; R = [r for r in self.plan() if not self.lowpop(r["k"])]
        if not R: return
        d = n.date().isoformat()
        if pl["breadth"] <= .5: return
        if n.time() > dt.time(11, 0): return
        for r in sorted(R, key=lambda r: -r["score"]):
            k = f"{d}:{r['s']}"; P = self.open()
            if any(p["sym"] == r["s"] for p in P) or self.s.get("in:" + k): continue
            q, bad = self.Q.get("EQ", r["s"]); f = self.S["feats"].get(r["s"]) if self.S else None
            if not q: continue
            px = q["p"] * 1.001
            if not bad and abs(q["p"] - r["c"]) > r["a"]: self.decide(k, r["s"], "छोड़ा", f"भाव संकेत से 1 ATR से ज़्यादा दूर (₹{q['p']:,.1f})", ag=r["ag"], label=r["s"]); continue
            st = RK.cap_stop(px, Q.first_stop(f, len(f["c"]) - 1, px) if f else r["st"])
            t = dict(mkt="EQ", sym=r["s"], side=1, entry=px, stop=st, cost=.0036, fixed=16., turn=r["to"], atrp=r["atrp"], bad=bad, event=self.event(r["s"]), sector=r["sector"], corr=self.corr(r["s"]), modelbad=self.modelbad(r["k"]), scale=.5 if r["status"] == "conditional" else 1)
            self.submit(k, t, r["s"], r["k"], r["name"], r["score"], r["ag"], r["a"])
    def enter_com(self, n):
        if not self.cfg()["est_ok"] and not any(self.Q.real(y) for y in self.comf): return          # without Angel One or Dhan, MCX prices here are worked out from world prices; the owner allows real prices only (25 Dec 2026)
        for y, (ds, f) in self.comf.items():
            i = len(ds) - 1; k = f"{n.date()}:{y}"
            if y == "NG=F" or not (f["st"][i] > 0 and f["st"][i - 1] < 0) or (n.date() - ds[-1]).days > 4 or self.s.get("in:" + k) or self.s.get(f"sig:{y}:{ds[-1]}") or any(p["sym"] == y for p in self.open()): continue
            q, bad = self.Q.get("COM", y, 1500); nm, _, unit, lot, cost, mar, ct = D.COM[y]
            if not q or not (self.Q.real(y) or self.cfg()["est_ok"]): continue
            px = q["p"] * 1.0005; a = f["atr"][i]
            if abs(px - f["c"][i]) > a: self.decide(k, y, "छोड़ा", "भाव संकेत से 1 ATR से ज़्यादा दूर", label=nm); continue
            t = dict(mkt="COM", sym=y, side=1, entry=px, stop=RK.cap_stop(px, Q.first_stop(f, i, px, 1, 2., 4.)), cost=cost, lot=lot, margin=mar, unit=unit.split("/")[1], atrp=a / px, bad=bad, sector="Commodity", corr=lambda p: .75 if p["mkt"] == "COM" else 0, modelbad=self.modelbad("com_supertrend"))
            if self.submit(k, t, y, "com_supertrend", "Commodity Supertrend", None, AG.commodity(y, f, i, px, M), a, nm + " · " + ct): self.s.set(f"sig:{y}:{ds[-1]}", 1)
    def tight(self, sym):
        """A share whose price may move only 5% or less a day can lock at the limit, and then no stop works there."""
        b = (self.s.get("bands") or {}).get(sym); return f"circuit सीमा सिर्फ़ {b:g}% है; भाव वहाँ अटके तो stop काम नहीं करता" if b and b <= 5 else None
    def outside(self, sym):
        """The owner's list of markets, one word for every team: a new trade in any other name is refused. What is already open is looked after to its end."""
        o = self.cfg()["only"]; return None if not o or sym in o else "आपका आदेश: नए सौदे सिर्फ़ " + " और ".join("NIFTY 50" if x == "NIFTY" else x for x in o) + " में"
    def killed(self):
        """The owner's Kill Switch, one word for every team: no new trade anywhere while it is on."""
        c = self.cfg(); return "Kill Switch चालू है, नए सौदे बंद" if c["paused"] or c["emergency"] else None
    def emergency(self): return "आपातकालीन बंदी" if self.cfg()["emergency"] else None
    def halted(self):
        """The Kill Switch, or the exchange itself: it stops the whole market when the index falls 10%. No new trade then."""
        if self.killed(): return self.killed()
        q = self.both.quote("NIFTY") or {}; return "NIFTY आज 10% या ज़्यादा गिरा है, नया सौदा बंद" if q.get("prev") and q["p"] <= .9 * q["prev"] else None
    def submit(self, key, t, sym, strat, sname, score, ag, atr, label=None):
        w = t["mkt"] == "EQ" and (self.tight(sym) or self.halted()) or strat != "owner" and council.why(self, sym, 1, strat, "मुख्य खाता")
        if w: self.decide(key, sym, "VETO", w, ag=ag, label=label or sym); return False
        A = self.account(); qty, C = RK.review(t, A, self.open()); qty = round(qty, 6); label = label or sym; no = [c for c in C if not c["ok"]]
        if not qty: self.decide(key, sym, "VETO", "Risk Guardian: " + "; ".join(f"{c['n']}: {c['w']}" for c in no[:2]), ag=ag, checks=C, label=label); return False
        try: w = self.pfg.why(t, qty, A["eq"]); self.err.pop("Portfolio Guardian", None)
        except Exception as e: w = None; self.err["Portfolio Guardian"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()          # the fifteen checks above have already passed
        if w: self.decide(key, sym, "VETO", w, ag=ag, checks=C, label=label); return False
        if (broker.needs_yes() or self.cfg()["ask_first"] and strat != "owner") and not t.get("yes"):
            old = next((x for x in self.s.get("dec") or [] if x["key"] == key), None)
            if not old or old["act"] != "मंज़ूरी चाहिए":
                self.decide(key, sym, "मंज़ूरी चाहिए", "सौदे से पहले आपकी हाँ ज़रूरी है", ag=ag, checks=C, label=label)
                def go():
                    q, bad = self.Q.get(t["mkt"], sym, 600 if t["mkt"] == "EQ" else 1500)
                    if not q or bad: return False, bad or "भाव नहीं मिला"
                    with self.lock: return self.submit(key, {**t, "yes": 1, "entry": q["p"] * 1.001}, sym, strat, sname, score, ag, atr, label), ""
                self.propose(f"{label} में ख़रीद का सौदा बन रहा है: {sname}, लगभग {t['entry']:,.1f} पर, stop {t['stop']:,.1f}। लूँ?", go)
            return False
        p = dict(mkt=t["mkt"], sym=sym, label=label, side=1, qty=qty, have=0, entry=t["entry"], ref=t["entry"], stop=t["stop"], stop0=t["stop"], best=t["entry"], n=0, day=D.now().date().isoformat(), last=None, atr=atr, strat=strat, sname=sname, score=score, ag=ag, checks=C, fees=0, booked=0, margin=t.get("margin", 1), unit=t.get("unit", "शेयर"), sector=t.get("sector"), opened=time.time(), mark=t["entry"], risk=qty * (t["entry"] - t["stop"] + t["entry"] * t["cost"]), log=[[time.time(), "एंट्री का फ़ैसला", t["stop"]]])
        pid = self.s.addpos(p); self.s.set("in:" + key, pid); self.B.place(f"E{pid}", pid, t["mkt"], sym, 1, qty, sname)
        self.decide(key, sym, "ENTRY", f"{sname}: {qty:g} {p['unit']}, stop ₹{t['stop']:,.1f}, अधिकतम तय जोखिम ₹{p['risk']:,.0f}", ag=ag, checks=C, label=label); self.note(f"नई ख़रीद: {label}", f"₹{t['entry']:,.1f} पर, stop ₹{t['stop']:,.1f}")
        if strat != "owner": self.arena.say("enter", f"मुख्य खाते में {label} ख़रीद रहा हूँ। {t['entry']:,.1f} पर, stop {t['stop']:,.1f}। वजह: {sname}। ठीक है? नहीं कहेंगे तो बंद कर दूँगा।", s=sym, pid=pid, yn=1)
        return True
    # ---------- orders, stops, exits ----------
    def sync(self, p):
        """Position facts come only from the fills, so a restart or a repeated message cannot change them."""
        F = self.s.q("SELECT * FROM fills WHERE pid=? ORDER BY id", p["id"]); b = [x for x in F if x["side"] == p["side"]]; s = [x for x in F if x["side"] != p["side"]]; nb, ns = sum(x["qty"] for x in b), sum(x["qty"] for x in s)
        if nb: p["entry"] = sum(x["qty"] * x["price"] for x in b) / nb
        p["have"] = round(nb - ns, 6); p["fees"] = sum(x["fee"] for x in F); p["booked"] = sum((x["price"] - p["entry"]) * p["side"] * x["qty"] for x in s); p["exit"] = sum(x["qty"] * x["price"] for x in s) / ns if ns else None; p["got"] = nb
        return p
    def orders(self, eq, mc):
        for o in self.s.q("SELECT * FROM orders WHERE status IN ('NEW','ACK','PARTIAL')"):
            if not (eq if o["mkt"] == "EQ" else mc): continue
            q, bad = self.Q.get(o["mkt"], o["sym"], 600 if o["mkt"] == "EQ" else 1500); r = None
            if q or bad: r = self.B.work(o, q, bad)
            o = self.s.one("SELECT * FROM orders WHERE id=?", o["id"]); p = next((x for x in self.open() if x["id"] == o["pid"]), None)
            if not p: continue
            self.sync(p)
            if o["key"][0] == "E":
                if o["status"] not in ("FILLED",) and time.time() - o["at"] > 1200: self.s.x("UPDATE orders SET status='CANCELLED',note='20 मिनट में पूरा नहीं भरा' WHERE id=?", o["id"]); o["status"] = "CANCELLED"
                if o["status"] == "CANCELLED" and not p["have"]: p["status"] = "CANCELLED"
                elif o["status"] in ("FILLED", "CANCELLED") and p["status"] == "OPENING": p["status"] = "OPEN"; p["qty"] = p["have"]; self.s.log("trade", f"ख़रीदा: {p['label']} {p['have']:g} {p['unit']} @ ₹{p['entry']:,.2f}")
            elif o["status"] == "FILLED" and p["have"] <= 1e-6: self.close(p)
            self.s.put(p)
    def close(self, p):
        p["have"] = 0; p["status"] = "CLOSED"; p["closed"] = time.time(); p["pnl"] = p["booked"] - p["fees"]; r0 = (p["ref"] - p["stop0"]) * p["got"]; p["R"] = round(p["pnl"] / r0, 2) if r0 > 0 else 0; b = (p["best"] - p["entry"]) * p["got"]
        p["lesson"] = ("ट्रेंड के साथ बने रहने से फ़ायदा मिला" if p["R"] >= 2 else "छोटा फ़ायदा") if p["pnl"] > 0 else ("फ़ायदा बना था पर लौट गया" if r0 > 0 and b > r0 else "शुरू से ही उल्टा गया; नुकसान सीमा में रुका" if p["R"] > -1.3 else "gap की वजह से नुकसान तय सीमा से ज़्यादा")
        self.s.log("trade", f"बेचा: {p['label']} @ ₹{p['exit']:,.2f}, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f} ({p['R']:+.1f}R), वजह: {p.get('xw')}"); self.note(f"बंद: {p['label']} ₹{p['pnl']:+,.0f}", p.get("xw") or ""); self.arena.say("exit", f"मुख्य खाते में {p['label']} बंद। {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} {abs(p['pnl']):,.0f} रुपये। वजह: {p.get('xw')}।", s=p["label"])
    def leave(self, p, w):
        if p["status"] == "OPENING": self.s.x("UPDATE orders SET status='CANCELLED',note='बाहर निकलने का आदेश' WHERE pid=? AND key LIKE 'E%' AND status!='FILLED'", p["id"]); self.sync(p)
        if not p["have"]: p["status"] = "CANCELLED"; self.s.put(p); return
        p["xw"] = XW[w]; p["status"] = "CLOSING"; p["log"].append([time.time(), "Exit: " + XW[w], p["stop"]]); self.s.put(p); self.B.place(f"X{p['id']}", p["id"], p["mkt"], p["sym"], -1, p["have"], XW[w])
    def protect(self, eq, mc):
        """Hard protection, separate from every other judgement: runs on each look at the market."""
        em = self.cfg()["emergency"]; today = D.now().date().isoformat()
        for p in self.s.pos("MAIN", "OPENING") + self.s.pos("MAIN", "OPEN"):
            q, bad = self.Q.get(p["mkt"], p["sym"], 600 if p["mkt"] == "EQ" else 1500); on = eq if p["mkt"] == "EQ" else mc
            if q and not (bad and "असामान्य" in bad) and not (bad and "डॉलर" in bad): p["mark"] = q["p"]; p["mark_at"] = q["at"]; self.s.put(p)
            if not on: continue
            if em: self.leave(p, 5); continue
            if p.get("flag") is not None: self.leave(p, p["flag"]); continue
            if not q or bad:
                if p["have"] and self.every(f"q{p['id']}", 3600): self.s.log("risk", f"{p['label']}: {bad or 'भाव नहीं'}; नया भाव आते ही stop जाँचा जाएगा")
                continue
            if p["have"] and (q["p"] <= p["stop"] or p["day"] < today and q.get("lo") and p["mkt"] == "EQ" and q["lo"] <= p["stop"]): self.leave(p, 0)
    def manage(self, p, ds, f):
        """After each finished day: trail the stop, lock profit, judge the trend. The stop never moves back."""
        X = Q.EXIT[p["mkt"]]; old = p["stop"]
        for i, d in enumerate(ds):
            if d.isoformat() < p["day"] or p.get("last") and d.isoformat() <= p["last"]: continue
            if f["l"][i] <= p["stop"] and d.isoformat() > p["day"] and p.get("flag") is None: p["flag"] = 0
            p["n"] += 1; st, be, x = Q.step(1, p["entry"], p["stop0"], p["stop"], p["best"], p["n"], f["h"][i], f["l"][i], f["c"][i], f["atr"][i], f["e20"][i], f["ll10"][i], X["trail"], X["be"], X["slow"], X["hold"])
            p["stop"], p["best"], p["last"] = float(st), float(be), d.isoformat()
            if x and p.get("flag") is None: p["flag"] = int(x)
        i = len(ds) - 1; c, e20, e50 = f["c"][i], f["e20"][i], f["e50"][i]; r0 = p["entry"] - p["stop0"]
        p["sig"] = [["मूल setup", bool(c > p["stop0"])], ["ट्रेंड (50 दिन)", bool(c > e50)], ["मोमेंटम (20 दिन)", bool(c > e20)], ["वॉल्यूम का साथ", bool(f["vr"][i] < 1.5 or f["c"][i] >= f["o"][i])], ["ढाँचा (10 दिन का निचला)", bool(c > f["ll10"][i])], ["चाल सामान्य", bool(f["rng"][i] < 2.5 * f["atr"][i])], ["फ़ायदा सुरक्षित", bool(p["stop"] >= p["entry"])], ["अब भी जोखिम के लायक", bool((p["best"] - p["entry"]) / r0 > .5 or p["n"] < 15)]]
        if p["stop"] > old + 1e-6: p["log"].append([time.time(), "stop ऊपर किया", p["stop"]]); self.s.log("trade", f"{p['label']}: stop ₹{old:,.1f} से ₹{p['stop']:,.1f}")
        if p.get("flag") is not None: self.s.log("trade", f"{p['label']}: अगले सत्र में निकलेंगे, वजह: {XW[p['flag']]}")
        self.s.put(p)
    def reconcile(self):
        bad = []
        for p in self.open():
            h = p["have"]; self.sync(p)
            if abs(h - p["have"]) > 1e-4: bad.append(p["label"]); self.s.put(p)
            if p["have"] < -1e-4: bad.append(p["label"])
        self.mis = self.mis + 1 if bad else 0
        if bad and self.every("mis", 600): self.s.log("risk", "मिलान में फ़र्क मिला और fills से ठीक किया: " + ", ".join(bad))
        self.t["rec"] = time.time()
    # ---------- option lab: real NSE quotes, one lot, no capital ----------
    def lab(self, n):
        if self.nf is None or n.time() < dt.time(9, 25): return
        f = self.nf; i = -1; c = f["c"][i]; T = {"bear_put": (c < f["e20"][i] and f["e20"][i] < f["e50"][i] and c < f["e200"][i], [(1, -1, 0), (-1, -1, -1)], 12, 25), "condor_side": ((self.regime or {}).get("eff", 1) < .25, [(-1, 1, 1), (1, 1, 2), (-1, -1, -1), (1, -1, -2)], 5, 12)}; P = self.s.pos("LAB", "OPEN"); LOT = 65
        for p in P:
            ex = dt.date.fromisoformat(p["exp"]); k = self.O.chain(ex); C = k["C"]; v = 0; g = dict(delta=0, gamma=0, theta=0, vega=0); yrs = max((ex - n.date()).days, .3) / 365
            for q, cp, K in p["legs"]:
                x = C.get((K, cp))
                if not x or not (x["bid"] and x["ask"]): break
                v += q * (x["bid"] if q > 0 else x["ask"]); z = greeks(k["S"], K, yrs, x["iv"] / 100, cp); g = {a: g[a] + q * z[a] * LOT for a in g}
            else:
                p["val"] = v; p["pnl"] = (v - p["ent"]) * LOT - p["fees"]; p["greeks"] = {a: round(b, 2) for a, b in g.items()}; p["S"] = k["S"]; r = p["pnl"] / p["ml"]; w = None
                if p["strat"] == "bear_put" and c > f["e20"][i]: w = "NIFTY 20 दिन के औसत के ऊपर"
                if p["strat"] == "condor_side" and (r > .35 or r < -.6): w = "तय फ़ायदा/नुकसान"
                if (ex - n.date()).days <= 0 or n.date() == ex: w = "expiry"
                if w: p["status"] = "CLOSED"; p["xw"] = w; p["closed"] = time.time(); p["R"] = round(r, 2); self.s.log("lab", f"लैब: {p['label']} बंद, ₹{p['pnl']:+,.0f} (नकली, 1 लॉट)")
                self.s.put(p)
        if n.time() > dt.time(11, 0) or self.killed(): return
        for k, (on, legs, a, b) in T.items():
            if not on or any(p["strat"] == k for p in P) or self.s.get(f"lab:{k}:{n.date()}"): continue
            E = [e for e in self.O.expiries() if a <= (e - n.date()).days <= b]
            if not E: continue
            ch = self.O.chain(E[0]); S = ch["S"]
            if time.time() - ch["at"] > 240: continue          # old prices: no trade on them
            sg = self.vix / 100 * math.sqrt((E[0] - n.date()).days / 365) * S; L = [(q, cp, float(round((S + z * sg) / 100) * 100)) for q, cp, z in legs]; X = [ch["C"].get((K, cp)) for _, cp, K in L]
            if any(not x or not x["bid"] or not x["ask"] for x in X): continue
            ent = sum(q * (x["ask"] if q > 0 else x["bid"]) for (q, _, _), x in zip(L, X)); ks = [0] + [K for _, _, K in L] + [1e5]; ml = -min(sum(q * max(0, (s - K) * cp) for q, cp, K in L) - ent for s in ks) * LOT; fee = 47.2 * len(L) + .0015 * LOT * sum(x["bid"] for (q, _, _), x in zip(L, X) if q < 0) * 2
            self.s.set(f"lab:{k}:{n.date()}", 1); nm = {"bear_put": "Bear Put Spread", "condor_side": "Iron Condor"}[k]; self.s.addpos(dict(sym="NIFTY", label=f"NIFTY {nm} {E[0]:%d-%m}", strat=k, legs=L, exp=E[0].isoformat(), ent=ent, val=ent, ml=ml + fee, fees=fee, pnl=-fee, opened=time.time(), S=S, greeks={}), "LAB", "OPEN"); self.s.log("lab", f"लैब: NIFTY {nm} शुरू (नकली, 1 लॉट, पूँजी से अलग)")
    # ---------- learning ----------
    def shadow(self, S):
        """Every signal since launch, taken or not, followed with the same exit rule: shows whether the ranker still works on days it has never seen."""
        d0 = dt.date.fromisoformat(self.s.get("launch")); X = Q.EXIT["EQ"]; B = dict(top=[], mid=[], low=[]); L = []
        for r in S["rows"]:
            if self.H.days[r["t"]] < d0 or r["t"] >= len(self.H.days) - 1: continue
            f = S["feats"].get(r["s"]); i = r["i"]
            if f is None or i + 1 >= len(f["c"]) or abs(f["o"][i + 1] - r["c"]) > r["a"]: continue
            e = f["o"][i + 1] * 1.001; st = RK.cap_stop(e, Q.first_stop(f, i, e))
            if st >= f["o"][i + 1]: continue
            x, px, w, _ = Q.walk(1, f["o"], f["h"], f["l"], f["c"], f["atr"], f["e20"], f["ll10"], i + 1, e, st, .001, X["trail"], X["be"], X["slow"], X["hold"]); R = (px * .9987 - e * 1.0013) / (e - st); b = "top" if r["score"] >= S["bar"] else "mid" if r["score"] >= S["q80"] else "low"; B[b].append(R)
            if b == "top": L.append(dict(s=r["s"], k=Q.NAMES[r["k"]], d=self.H.days[r["t"]].isoformat(), R=round(R, 2), open=w == 9))
        self.s.set("shadow", dict(b={k: dict(n=len(v), avg=round(float(np.mean(v)), 2) if v else None, win=round(100 * float(np.mean(np.array(v) > 0))) if v else None) for k, v in B.items()}, last=L[-15:][::-1]))
    def learn(self):
        C = self.s.pos("MAIN", "CLOSED") + self.s.pos("OPT", "CLOSED"); g, a = {}, {}
        for p in C:
            z = g.setdefault(p["sname"], []); z.append(p["R"])
            for x in p["ag"] or []:
                if abs(x["v"]) >= .2: y = a.setdefault(x["n"], [0, 0]); y[1] += 1; y[0] += (x["v"] > 0) == (p["pnl"] > 0)
        return dict(strat={k: dict(n=len(v), avg=round(sum(v) / len(v), 2), win=round(100 * sum(x > 0 for x in v) / len(v))) for k, v in g.items()}, agents={k: dict(n=v[1], hit=round(100 * v[0] / v[1])) for k, v in a.items()})
    def ready(self, A):
        C = self.s.pos("MAIN", "CLOSED") + self.s.pos("OPT", "CLOSED"); r = [p["pnl"] for p in C]; w, l = sum(x for x in r if x > 0), -sum(x for x in r if x < 0); d = (D.now().date() - dt.date.fromisoformat(self.s.get("launch"))).days
        return [dict(n="कम से कम 30 बंद ट्रेड", ok=len(C) >= 30, w=f"{len(C)} / 30"), dict(n="Profit Factor 1.3 से ऊपर", ok=len(C) >= 30 and w > 1.3 * l, w=f"{w / l:.2f}" if l else "अभी नहीं"), dict(n="Drawdown 3% से कम", ok=A["dd"] < .03 and len(C) >= 30, w=f"{A['dd'] * 100:.1f}%"), dict(n="90 दिन लगातार चला", ok=d >= 90, w=f"{d} / 90 दिन"), dict(n="ब्रोकर API, static IP और SEBI नियम", ok=False, w="बाकी")]
    # ---------- what the screen shows ----------
    def agentsum(self):
        """The agents' open trades, which are kept outside the main account, for the home screen."""
        O = self.s.pos("ARENA", "OPEN"); return dict(n=len(O), pnl=round(sum(self.arena.pnl(p) for p in O)), both=sum(p["agent"] == "both" for p in O))
    def headline(self, A):
        n = D.now(); pl = self.s.get("plan") or {}; P = self.open(); H = RK.halts(A)
        if not pl: return "पहला डेटा आ रहा है", "NSE के 430 दिनों की फ़ाइलें उतर रही हैं; इसमें कुछ मिनट लगते हैं।"
        fut = dt.date.fromisoformat(pl["for_"]); ok = [r for r in pl["rows"] if r["pass"]]
        if H: return "नई एंट्री बंद है", H[0] + "। खुली पोज़ीशन की रखवाली चालू है।"
        top = max([r["score"] for r in pl["rows"]] or [0])
        if ok and all(self.lowpop(r["k"]) for r in ok): return "मुख्य खाता: सौदा नहीं", f"{len(ok)} मौके दिखे, पर उनकी strategy पुराने रिकॉर्ड में 50% से कम बार जीती है। आपका नियम: ऐसे सौदे नहीं।"
        if pl["breadth"] <= .5: return "मुख्य खाता: आज नई ख़रीद नहीं", f"सिर्फ़ {pl['breadth'] * 100:.0f}% शेयर अपने 50 दिन के औसत के ऊपर हैं; 50% से ऊपर जाने पर ही शेयर ख़रीदे जाएँगे। {len(P)} पोज़ीशन खुली।"
        if not ok: return "कोई मौका पास नहीं हुआ", f"{pl['n']} संकेतों में सबसे अच्छे का score {top * 100:.1f} है, ज़रूरी {pl['bar'] * 100:.1f}। ज़बरदस्ती ट्रेड नहीं।"
        return f"{len(ok)} मौके तैयार", f"{fut:%d-%m} को 9:16 से 11:00 के बीच ऐप खुद जाँचकर लेगा: " + ", ".join(r["s"] for r in ok[:4])
    def state(self):
        A = self.account(); n = D.now(); pl = self.s.get("plan") or {}; P = [self.view(p) for p in self.open()]; C = [self.view(p) for p in self.s.pos("MAIN", "CLOSED")[::-1][:60]]; h, w = self.headline(A); L = RK.limits(); px = {}
        for k, y in (("NIFTY 50", "^NSEI"), ("India VIX", "^INDIAVIX")):
            q = self.Q.c.get(y); px[k] = dict(p=round(q["p"], 2), c=round((q["p"] / q["prev"] - 1) * 100, 2), at=q["at"]) if q else None
        g = self.gift or (self.s.get("pm") or {}).get("gift"); px["GIFT Nifty"] = dict(p=g["p"], c=round(g["ch"], 2), at=g["at"]) if g else None
        com = []
        for y in ("GC=F", "SI=F", "CL=F", "NG=F"):
            q, bad = self.Q.get("COM", y, 1500); f = self.comf.get(y)
            if q and self.Q.c.get("INR=X"): com.append(dict(n=D.COM[y][0], unit=D.COM[y][2], p=q["p"], c=round((q["p"] / q["prev"] - 1) * 100, 2), at=q["at"], bad=bad, trend=None if not f else "ऊपर" if f[1]["st"][-1] > 0 else "नीचे", sig=bool(f and f[1]["st"][-1] > 0 and f[1]["st"][-2] < 0), trade=y != "NG=F"))
        eqs = [[r["at"], r["v"]] for r in self.s.q("SELECT * FROM eq ORDER BY at")]; eqs = eqs[::max(1, len(eqs) // 200)] + [[time.time(), A["eq"]]]; rows = pl.get("rows", [])
        ov = self.optv or self.s.get("optv")          # after a restart the last saved chain stands until the next one comes
        health = [dict(n="इंजन", ok=time.time() - self.beat < 180, w=f"{int(time.time() - self.beat)} सेकंड पहले चला"), dict(n="NSE का दैनिक डेटा", ok=bool(self.H.days) and self.H.days[-1] >= D.last_done(n), w=f"{self.H.days[-1]:%d-%m-%Y} तक" if self.H.days else "आ रहा है"), *[dict(n=x.name + " live data", ok=v["ok"], w=v["err"] or ("भाव आ रहे हैं" if v["ok"] else "जुड़ा है, भाव बाज़ार खुलने पर")) for x in (self.an, self.dn) for v in [x.view()] if v["on"]], dict(n="भाव (Yahoo)", ok=time.time() - self.Q.ok_at < 1800, w="आख़िरी भाव " + (dt.datetime.fromtimestamp(self.Q.ok_at, D.IST).strftime("%H:%M") if self.Q.ok_at else "—")), dict(n="नतीजों की तारीख़ें", ok=self.evok, w=f"{len(self.ev)} कंपनियाँ"), dict(n="NSE option chain", ok=bool(ov), w=dt.datetime.fromtimestamp(ov["at"], D.IST).strftime("भाव %d-%m %H:%M का") if ov else "अभी नहीं मिला"), dict(n="MCX भाव", ok=not self.dn.dead() and "MCX भाव" not in self.err, w="असली live भाव रुके हैं: Dhan का token पुराना है। Dhan जुड़ते ही ठीक होगा" if self.dn.dead() else self.err.get("MCX भाव") or ("Dhan से, रुपये में" if self.dn.on() else "दुनिया के भाव से निकाले, रुपये में")), dict(n="खाते का मिलान", ok=self.mis == 0, w="हर ऑर्डर मिला हुआ" if self.mis == 0 else "जाँच जारी")] + [dict(n=k, ok=False, w=v) for k, v in self.err.items() if k not in ("नतीजों की तारीख़ें", "MCX भाव")]
        for r in health:
            if not r["ok"] and (r["n"] == "Dhan live data" or r["n"] == "MCX भाव" and self.dn.dead()): r["go"] = "dhan"          # a tap on the cross opens the form that mends it
        return dict(now=time.time(), env=self.env.brief(), mode=broker.MODE, only=self.cfg()["only"], dhan=self.dn.view(), angel=self.an.view(), brief=self.ic.brief(), open=dict(nse=D.nse_open(n), bse=D.nse_open(n), mcx=D.mcx_open(n)), head=[h, w], agents=self.agentsum(), acc={k: v for k, v in A.items()}, lim=L, openrisk=RK.open_risk(self.open()) + sum(p["risk"] for p in self.s.pos("OPT", "OPEN")), halts=RK.halts(A), pos=P, closed=C, px=px, com=com, plan={**{k: pl.get(k) for k in ("day", "for_", "breadth", "bar", "regime", "uni", "n", "secs")}, "rows": rows}, dec=self.s.get("dec") or [], audit=self.s.q("SELECT at,kind,text FROM audit ORDER BY id DESC LIMIT 120"), eq=eqs, opt=self.optv or self.s.get("optv"), optpos=self.s.pos("OPT", "OPEN"), optdone=self.s.pos("OPT", "CLOSED")[::-1][:40], lab=[self.view(p) for p in self.s.pos("LAB", "OPEN") + self.s.pos("LAB", "CLOSED")[::-1][:20]], shadow=self.s.get("shadow"), learn=self.learn(), ready=self.ready(A), health=health, launch=self.s.get("launch"), busy=self.busy, orders=self.s.q("SELECT id,sym,side,qty,filled,status,value,fees,why,note,at FROM orders ORDER BY id DESC LIMIT 40"))
    def view(self, p):
        r0 = (p["ref"] - p["stop0"]) * (p.get("got") or p["qty"]) if "ref" in p else 0
        if "ref" in p and p["status"] != "CLOSED": p["pnl"] = (p["mark"] - p["entry"]) * p["have"] + p["booked"] - p["fees"]; p["R"] = round(p["pnl"] / r0, 2) if r0 else 0; p["lock"] = max(0, p["stop"] - p["entry"]) * p["have"]
        return p
