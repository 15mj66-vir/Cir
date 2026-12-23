"""Read-only live screen for paper trades. It is opened with its own secret link, shows only paper money,
and has no button: nothing here can place, change or close a trade, or reach the broker."""
import datetime as dt, hmac, json, os, threading, time
import market as mk, strategies as st
HIDE = ("dhan", "token", "password", "live", "पूँजी")
def allowed(key):
    want = os.environ.get("MM_WATCH", ""); return len(want) >= 24 and hmac.compare_digest(str(key or "").encode(), want.encode())
def state_of(last, avg, stop, init, old, pnl=None):
    """One plain word for the condition of an open trade."""
    if old: return "ताज़ा भाव नहीं मिल रहा", "wait"
    if stop >= avg: return "मुनाफ़ा सुरक्षित: stop खरीद भाव से ऊपर आ चुका", "good"
    if last - stop < .25 * (avg - stop): return "ख़तरा: stop के बहुत पास, टूटते ही ऐप काट देगा", "bad"
    g = last - avg if pnl is None else pnl   # after costs
    return ("मुनाफ़े में", "good") if g > 0 else ("नुकसान में, stop के ऊपर", "bad") if g < 0 else ("बराबरी पर", "wait")
class Watch:
    def __init__(self, E): self.E = E; self.H = {k: v for k, v in (E.s.get("watch_hist") or {}).items()}; self.saved = 0
    def rows(self):
        E = self.E; out = []; now = time.time(); lab = E.s.get("lab") or dict(open=[], done=[])
        for t in E.open_trades("paper"):
            i = json.loads(t["inst"]); a = E.avg(t)
            if not t["bought"]: continue
            R = st.RULES.get(t["strategy"]) or st.OPTIONS[t["strategy"]]; q = t["bought"] - t["sold"]; last = t["last"] if t["last"] is not None else a
            out.append(dict(id=f"t{t['id']}", name=i["name"], why=R["name"], book="मुख्य", qty=q, lots=q // i["lot"] if i["kind"] == "OPT" else None, avg=a, last=last, stop=t["stop"], init=t["init_stop"], keep=round(E.kept(t, i)), take=t["take"], pnl=round(E.open_pnl(t)), at=t["opened"], seen=t["last_at"], est="MODEL:" in t["inst"], legs=[l["label"] for l in i.get("legs") or []]))
        h = E.hub.H.get("Paper परीक्षण खाता") or {}
        for p in lab["open"]:
            out.append(dict(id=f"l{p['s']}{p['d']}", name=p["n"], why=f"{p['kind']}: {p['why']}", book="परीक्षण", qty=round(p["risk"] / p["R"]) if p["R"] else 0, lots=None, avg=p["e"], last=p["px"], stop=p["stop"], init=p["s0"], take=None, pnl=round((p["px"] - p["e"]) / p["R"] * p["risk"]), at=None, day=p["d"], seen=h.get("ok"), est=False, legs=[]))
        for r in out: r["word"], r["tone"] = state_of(r["last"], r["avg"], r["stop"], r["init"], mk.is_open() and now - (r["seen"] or 0) > 600, r["pnl"])
        return out
    def sample(self):
        """Remember the path of each open trade, so the screen can draw which way it is going."""
        R = self.rows(); now = time.time(); live = {r["id"] for r in R}
        for r in R:
            L = self.H.setdefault(r["id"], [])
            if not L: L.append([r["at"] or now, r["avg"]])
            if L[-1][1] != r["last"] or now - L[-1][0] > 300: L.append([round(now), round(r["last"], 2)])
            if len(L) > 240: self.H[r["id"]] = L[:1] + L[1:-60:2] + L[-60:]
        for k in [k for k in self.H if k not in live]: self.H.pop(k)
        if now - self.saved > 60: self.saved = now; self.E.s.set("watch_hist", self.H)
    def loop(self):
        while not self.E.stop_flag:
            try: self.sample(); self.E.err.pop("watch", None)
            except Exception as e: self.E.err["watch"] = f"Live screen: {type(e).__name__}"
            time.sleep(10 if mk.is_open() else 60)
    def start(self): threading.Thread(target=self.loop, daemon=True, name="watch").start()
    def path(self, O):
        """Adds the drawn path and the last five minutes' direction to each open trade."""
        for r in O:
            L = self.H.get(r["id"], []); r["path"] = [p[1] for p in L][-120:]; old = [p[1] for p in L if p[0] <= time.time() - 300]; b = old[-1] if old else r["avg"]; r["dir"] = 1 if r["last"] > b else -1 if r["last"] < b else 0
        return O
    def view(self):
        E = self.E; n = mk.now(); day = n.date().isoformat(); t0 = dt.datetime.combine(n.date(), dt.time(), mk.IST).timestamp(); paper = E.mode() == "paper"; O = self.rows()
        self.path(O)
        D = [dict(name=json.loads(t["inst"])["name"], pnl=round(t["pnl"]), why=t["exit_reason"], at=t["closed"], book="मुख्य") for t in E.s.q("SELECT * FROM trades WHERE mode='paper' AND status='closed' ORDER BY closed DESC LIMIT 30")]
        lab = E.s.get("lab") or dict(open=[], done=[]); D += [dict(name=p["n"], pnl=p["pnl"], why=p["why"], day=p["xd"], book="परीक्षण") for p in lab["done"][-20:]]
        today = [d for d in D if (d.get("at") or 0) >= t0 or d.get("day") == day]
        P = [dict(name=json.loads(p["inst"])["name"], status=p["status"], note=p["note"], at=p["created"]) for p in E.s.q("SELECT * FROM proposals WHERE created>? ORDER BY id DESC LIMIT 25", t0)] if paper else []
        log = [dict(at=l["at"], text=l["text"]) for l in E.s.q("SELECT at,text FROM audit ORDER BY id DESC LIMIT 80") if not any(w in l["text"].lower() for w in HIDE)][:25] if paper else []
        auto = paper and E.s.get("auto_paper", True) and not E.s.get("kill") and not E.s.get("safe") and not E.limit_hit("paper")
        stop = None if auto else "ऐप Paper mode में नहीं है" if not paper else "Kill switch चालू है" if E.s.get("kill") else "ऐप ने गड़बड़ पकड़ी, नई खरीद रुकी है" if E.s.get("safe") else "आज का 1.5% नुकसान पूरा, नई खरीद कल" if E.limit_hit("paper") else "Paper में अपने-आप खरीद बंद है"
        bars = [dict(u=u, t=f"{(b[1] * 5 + 560) // 60}:{(b[1] * 5 + 560) % 60:02d}") for u, b in E.done_bar.items() if b[0] == n.date()]
        now_bar = (n.hour * 60 + n.minute - 555) // 5
        intra = [v["name"] for k, v in st.INTRA.items() if "expiry" not in k or mk.expiry("NIFTY", 0, E.exp_dates("NIFTY")) == n.date()]
        return dict(clock=n.strftime("%H:%M:%S"), open=mk.is_open(n), auto=bool(auto), stop=stop, beat=round(time.time() - E.beat) if E.beat else None, rows=sorted(O, key=lambda r: -(r["at"] or 0)), closed=today, past=D[:15], asks=P, log=log, bars=bars, intra=intra, shares=len(getattr(E.sc, "B", {}) or {}), est=not E.data_ok(), late=[u for u in ("NIFTY", "SENSEX") if mk.is_open(n) and now_bar > 5 and not E.data_ok() and (E.done_bar.get(u, (None, 0))[0] != n.date() or now_bar - E.done_bar[u][1] > 3)], openpnl=sum(r["pnl"] for r in O), donepnl=sum(d["pnl"] for d in today), limit=round(.015 * E.capital()), errors=[v for k, v in E.err.items() if not any(w in str(v).lower() for w in HIDE)])
