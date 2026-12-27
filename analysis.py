"""Analysis department (28 Dec 2026, on the owner's order: "take the whole master class he shared, make a tool of every topic, join it with the analysis the app already has, let the agents run it by themselves, and leave nothing out").
Thirty departments with one agent each, 619 topics with one tool each (anal_names.json is the list as it stands in the chat; analt1, analt2 and analt3 hold the tools in that order). The two hundred checks (dept.py), the larger timeframes (htf.py), the live footprint (foot.py), the order book, the option desk and the chart room are read, not made again.
On top the chief agent answers the twelve questions of the lesson's own framework, each from its own departments, so that ten tools which say the same thing count once. From the answers comes a full setup: side, trigger, entry, stop, targets, size, and the price that proves it wrong.
By itself: in market hours the four indices are read again every few minutes, in the evening every liquid F&O share; each opinion is written down with its price and judged five sessions later; what each department was worth on old prices and since then is shown beside it. It opens no trade and changes no limit: `research/anal_2026-12-28` says why."""
import datetime as dt, gc, json, os, threading, time
import numpy as np
import analt1, analt2, analt3, chartx as X, data as D, dept as G, room as RM
from analctx import Ctx, No, rs, sg, up, w1
HERE = os.path.dirname(os.path.abspath(__file__)); NM = json.load(open(os.path.join(HERE, "anal_names.json"), encoding="utf-8")); DEPS, PARTS = NM["depts"], NM["parts"]; T = {**analt1.T, **analt2.T, **analt3.T}; N = sum(len(d["t"]) for d in DEPS)
_F = os.path.join(HERE, "anal_ev.json"); EV = json.load(open(_F, encoding="utf-8")) if os.path.exists(_F) else None
SKILL = {1: "ट्रेंड है, दायरा है या पलटने की तैयारी", 2: "बड़े timeframe की दिशा, स्तर और लक्ष्य", 3: "छोटी चाल सिर्फ़ वापसी है या बड़ा ट्रेंड बदल रहा है", 4: "stop कहाँ जमा हैं, भाव किधर खिंचेगा", 5: "बड़े order के निशान; नाम नहीं, सिर्फ़ सबूत", 6: "ख़रीद और बिक्री के इलाके, उनकी ताक़त", 7: "अभी कौन ज़ोर लगा रहा है", 8: "order book, फ़र्क, फिसलन", 9: "चाल के पीछे भागीदारी है या नहीं", 10: "किस भाव को बाज़ार ने माना", 11: "मेहनत और नतीजे का मेल", 12: "candle में कौन जीता", 13: "ट्रेंड में कितना दम बचा", 14: "चाल कितनी बड़ी हो सकती है", 15: "संख्या पर कितना भरोसा", 16: "indicator क्या कहते हैं, और कहाँ चूकते हैं", 17: "टूटन सच्ची है या फँसाने वाली", 18: "पलटने के कितने अलग निशान", 19: "बाज़ार किस दौर में है, कौन सी रणनीति चले", 20: "चार्ट की आकृतियाँ और उनका असली रिकॉर्ड", 21: "future में किसका पैसा आ रहा है", 22: "option बेचने वाले कहाँ बैठे हैं", 23: "अभी कौन सी option रणनीति बैठती है", 24: "दिन, हफ़्ता, महीना: कब क्या होता है", 25: "दूसरे बाज़ार क्या इशारा दे रहे हैं", 26: "ब्याज, महँगाई, विदेशी पैसा", 27: "कौन सा समूह आगे, उसमें कौन सा शेयर", 28: "entry से exit तक पूरी योजना", 29: "कितना गँवा सकते हैं", 30: "मशीन और गणित की राय, अपनी जाँच के साथ"}
Q12 = [("Market Context", "बाज़ार किस हालत में है?", (19, 25, 26, 27)), ("HTF Bias", "बड़े timeframe की दिशा?", (2,)), ("Structure", "ढाँचा क्या कहता है?", (1, 3)), ("Liquidity", "stop किधर, खिंचाव किधर?", (4,)), ("Institutional", "बड़े order और इलाके?", (5, 6)), ("Volume", "भागीदारी असली है?", (9, 10, 11)), ("Order Flow", "कौन आक्रामक है?", (7, 8)), ("Momentum", "रफ़्तार किधर?", (12, 13, 16)), ("Volatility", "कितनी चाल बाकी?", (14,)), ("Confirmation", "कितने अलग सबूत साथ?", ()), ("Execution", "Entry, stop, target?", (17, 18, 20, 28)), ("Risk", "नुकसान कितना?", (29,))]
SIDE = (0, 1, 2, 3, 4, 5, 6, 7)          # the questions that can name a side; futures and options (21, 22) speak in a question of their own
FO = ("F&O", "future और option का रुझान?", (21, 22))
def word(L):
    """One word of many: only different sayings count, and a side needs a clear surplus."""
    S = {}
    for v, w in L:
        if v: S[w[:60]] = v
    a, b = sum(v > 0 for v in S.values()), sum(v < 0 for v in S.values()); return (1 if a > b and (a - b) / (a + b) > .33 else -1 if b > a and (b - a) / (a + b) > .33 else 0), a, b
def read(q):
    """All tools on one context: {department: [(word, text, read?)]}. A tool that breaks says so and the rest go on."""
    R = {}; bad = []
    for d in range(1, 31):
        L = []
        for j, (h, f) in enumerate(T[d]):
            try: z = f(q); z = (0, z) if isinstance(z, str) else z[:2]; L.append((int(z[0]), str(z[1]).replace("₹-", "−₹").replace("₹+", "+₹"), 1))
            except No as e: L.append((0, str(e), 0))
            except Exception as e: L.append((0, "यह टूल अभी पढ़ नहीं पाया", 0)); bad.append(f"{d}.{j + 1} {type(e).__name__}: {e}"[:110])
        R[d] = L
    return R, bad
def chief(q, R, m=None):
    """The twelve answers, the side and the setup."""
    W = {d: word([z[:2] for z in R[d] if z[2]]) for d in R}; A = []; first = lambda ds, s, a, b: next((z[1] for d in ds for z in R[d] if s and z[2] and z[0] == s), None) or (f"{a} बातें ऊपर, {b} नीचे: कोई साफ़ तरफ़ नहीं" if a or b else "अभी कोई तरफ़ नहीं बोली")
    for n, t, ds in (*Q12[:9], FO):
        L = [z[:2] for d in ds for z in R[d] if z[2]] if n != "Volatility" else []; v, a, b = word(L) if L else (0, 0, 0)
        if len(ds) > 1 and L: v = sg(sum(W[d][0] for d in ds)) or 0          # each department one vote
        A.append(dict(k=n, t=t, v=v, a=a, b=b, w=first(ds, v, a, b) if n != "Volatility" else R[14][16][1], n=len(L)))
    V = [A[i]["v"] for i in SIDE] + [A[9]["v"]]; a, b = sum(v > 0 for v in V), sum(v < 0 for v in V); d = 1 if a > b else -1 if b > a else 0; yes, no = (a, b) if d >= 0 else (b, a)
    x = q.x; dd = d or q.d; r = x["sv"]["rr"]["1" if dd > 0 else "-1"]; Rk = abs(r["e"] - r["st"]); t1 = r["to"] if r["to"] is not None else r["e"] + 2 * dd * Rk; rr = abs(t1 - r["e"]) / max(Rk, 1e-9); fr = G.Grand.fresh(x, dd); one = q.E.anl.one() if q.E else 5000.; n = int(one // max(Rk, 1e-9))
    if q.E and not q.idx: import risk as RK; n = min(n, int(RK.PERPOS // r["e"]))
    C = [("कम से कम 5 अलग सवाल एक तरफ़", yes >= 5), ("उल्टे सवाल 2 से ज़्यादा नहीं", no <= 2), ("बड़े timeframe ख़िलाफ़ नहीं", A[1]["v"] * dd >= 0), ("Risk-Reward 1:2 या बेहतर", rr >= 2), ("अभी entry का ताज़ा इशारा", bool(fr[0])), ("एजेंटों की बैठक की हाँ", bool(m and m["ok"]))]; ok = d and all(c for _, c in C); near = d and yes >= 5 and no <= 2 and A[1]["v"] * dd >= 0
    p = q.k["prot"]; S = dict(d=d, dd=dd, yes=yes, no=no, of=len(V), st="go" if ok else "wait" if near else "no", C=[[t, bool(c)] for t, c in C], e=r["e"], trg=float(q.h[-1] if dd > 0 else q.l[-1]), stop=r["st"], t1=t1, t2=r["e"] + 3 * dd * Rk, rr=round(rr, 1), R=Rk, n=n, inv=float(p) if p and (q.px - p) * dd > 0 else r["st"], fresh=fr[1], idx=q.idx, one=one)
    A.insert(9, dict(k="Confirmation", t=Q12[9][1], v=d if yes >= 5 and no <= 2 else 0, w=f"{len(V)} सवालों में {yes} {up(dd)} की तरफ़, {no} उल्टे", a=yes, b=no, n=len(V))); A.insert(10, dict(k="Execution", t=Q12[10][1], v=dd if rr >= 2 and fr[0] else 0, w=f"{rs(S['trg'])} {'के ऊपर जाए' if dd > 0 else 'के नीचे जाए'} तब; stop {rs(r['st'])}, लक्ष्य {rs(t1)} (1 : {rr:.1f})", a=0, b=0, n=1)); A.insert(11, dict(k="Risk", t=Q12[11][1], v=0, w=f"stop लगा तो {rs(Rk)} प्रति unit; ₹{one:,.0f} की सीमा में {n:,} unit", a=0, b=0, n=1)); return A, S, W
WAIT = 5; KEEP = 1500
class Lab:
    def __init__(self, E): self.E, self.s = E, E.s; self.c = {}; self.lock = threading.RLock(); self.err = {}; self.f = None; self.fd = None; self.ser = {}; self.lg = {}; self.scan = self.s.get("anal_scan") or {}; self.at = 0; self.busy = ""; self.flock = threading.Lock()
    # ---------- what the tools ask for ----------
    def one(self): import arena as AR; return min(float(AR.ONE), .005 * self.E.account()["eq"])
    def file(self):
        """Futures by expiry and the day's change of open interest, from NSE's closing F&O file, small enough to keep. Read in the background; until then None."""
        u = D.last_done()
        if self.fd != u and self.flock.acquire(False): threading.Thread(target=self._file, args=(u,), daemon=True, name="analfile").start()
        return self.f
    def _file(self, u):
        try:
            R = {}; f = lambda x: float(x or 0)
            for r in D.bhav(u, "FO") or []:
                q = R.setdefault(r["TckrSymb"].strip(), dict(F=[], O={}, S=0, L=0)); q["L"] = q["L"] or int(f(r["NewBrdLotQty"])); e = dt.date.fromisoformat(r["XpryDt"]); q["S"] = f(r["UndrlygPric"]) or q["S"]; t = (r["OptnTp"] or "").strip()
                if t in ("CE", "PE"): q["O"].setdefault(e, []).append((f(r["StrkPric"]), 1 if t == "CE" else -1, f(r["ChngInOpnIntrst"])))
                elif e >= u: q["F"].append((e, f(r["ClsPric"]), f(r["OpnIntrst"]), f(r["ChngInOpnIntrst"]), f(r["TtlTradgVol"])))
            o = {}
            for s, q in R.items():
                e = min((x for x in q["O"] if x > u), default=None); L = q["O"].get(e) or []; g = lambda c: sorted(((k, z) for k, cp, z in L if cp == c), key=lambda t: -t[1]); o[s] = dict(fut=sorted(q["F"])[:3], S=q["S"], lot=q["L"], ca=[z for z in g(1)[:3] if z[1] > 0], pa=[z for z in g(-1)[:3] if z[1] > 0], cc=sum(z for _, z in g(1)), pc=sum(z for _, z in g(-1)))
            import bsefo as BF
            z = BF.day(u, 1)          # SENSEX trades on BSE and stands in its file
            for s in ("SENSEX",):
                b = z and z[0] == u and z[1].get(s)
                if b:
                    e = min((x for x in b["exp"] if dt.date.fromisoformat(x) > u), default=None); q = b["exp"].get(e) or dict(C={}, lot=0); g = lambda c: sorted(((k, v[2]) for (k, cp), v in q["C"].items() if cp == c), key=lambda t: -t[1]); o[s] = dict(fut=sorted((dt.date.fromisoformat(e), v[0], v[1], v[3], v[2]) for e, v in b["F"].items() if v[0] and dt.date.fromisoformat(e) >= u)[:3], S=b["S"], lot=q["lot"], ca=[v for v in g(1)[:3] if v[1] > 0], pa=[v for v in g(-1)[:3] if v[1] > 0], cc=sum(v for _, v in g(1)), pc=sum(v for _, v in g(-1)))
            if o: self.f, self.fd = o, u; self.c.clear()
            self.err.pop("file", None)
        except Exception as e: self.err["file"] = f"{type(e).__name__}: {e}"[:100]
        finally: self.flock.release(); gc.collect()
    def series(self, y):
        """(ordinals, closes) of a world series; what the environment department has is used."""
        w = getattr(self.E.env, "w", {}).get(y)
        if w: return w
        k = self.ser.get(y)
        if k and time.time() - k[0] < 21600: return k[1]
        try: z = D.daily(y, "2y"); r = np.array([d.toordinal() for d in z[0]]), np.asarray(z[4], float)
        except Exception: r = k and k[1]
        self.ser[y] = (time.time() if r else time.time() - 21000, r); return r
    def long(self, s):
        k = self.lg.get(s)
        if k and time.time() - k[0] < 86400: return k[1]
        try: z = D.daily(X.IDX.get(s) or s + ".NS", "10y"); r = list(z[0]), [float(v) for v in z[4]]
        except Exception: raise No("10 साल के भाव अभी नहीं मिले")
        if len(self.lg) > 30: self.lg.pop(next(iter(self.lg)))
        self.lg[s] = (time.time(), r); return r
    def teams(self):
        import council as CO
        R = []
        for b, n in CO.TEAM.items():
            L = self.s.pos(b, "CLOSED")
            if L: R.append((round(sum(p.get("pnl", 0) for p in L)), len(L), n))
        return sorted(R, reverse=True)
    # ---------- one name ----------
    def ctx(self, s, d=None):
        E = self.E; z = E.g200.daily(s)
        if not z or len(z[1][3]) < 120: raise ValueError("इसके भाव का इतिहास कम है")
        days, B = z; g = E.g200.report(s, 1); x = E.room.read(s)
        if not g or not x: raise ValueError("इसका चार्ट अभी पढ़ा नहीं जा सका")
        S = {r[0]: (r[3], r[2], "ok" if r[4] else "na") for q in g["D"] for r in q["r"]}; k = G.chart(*B, days, x)[1]
        for i in range(11, 16):
            if S[i][2] == "ok": k["T"][i] = S[i][0]
        c = Ctx(s, days, B, x, S, k, E, d=d); c.g200 = dict(n=g["n"], a=g["a"], b=g["b"]); return c
    def report(self, s, old=None):
        """The whole reading of one name, kept for a few minutes."""
        k = self.c.get(s); age = old if old is not None else 240 if D.nse_open() else 1800
        if k and time.time() - k[0] < age: return k[1]
        with self.lock:
            k = self.c.get(s)
            if k and time.time() - k[0] < age: return k[1]
            t = time.time(); q = self.ctx(s); R, bad = read(q); A0 = chief(q, R)[1]; m = None
            try: m = self.E.room.meet(s, A0["dd"], None, "एनालिसिस विभाग")
            except Exception as e: self.err["meet"] = type(e).__name__
            A, S, W = chief(q, R, m); r = dict(s=s, g=q.g200, at=time.time(), day=q.D[-1].isoformat(), px=q.px, atr=q.at, A=A, S=S, why=m["why"] if m else "चार्ट की बैठक नहीं हो पाई", D=[dict(k=d, v=W[d][0], a=W[d][1], b=W[d][2], n=sum(z[2] for z in R[d]), r=[[z[0], z[1], z[2]] for z in R[d]]) for d in R], n=sum(z[2] for L in R.values() for z in L), of=N, bad=bad, sec=round(time.time() - t, 1))
            if bad: self.err["tools"] = f"{s}: {len(bad)}; {bad[0]}"
            else: self.err.pop("tools", None)
            self.note(r); self.c[s] = (time.time(), r)
            if len(self.c) > 24: self.c.pop(min(self.c, key=lambda z: self.c[z][0]))
            return r
    def small(self, s):
        """The last opinion on a name for the trade that is opened now; never made anew, so nothing waits for it."""
        k = self.c.get(s)
        if not k or time.time() - k[0] > 3600: return None
        S = k[1]["S"]; return dict(d=S["d"], yes=S["yes"], no=S["no"], st=S["st"], n=k[1]["n"], at=int(k[0]))
    # ---------- the agents' own diary ----------
    def note(self, r):
        """A change of opinion is written down at once; one opinion a day a name is kept to be judged."""
        s, S = r["s"], r["S"]; H = self.s.get("anal_now") or {}; o = H.get(s); n = [S["d"], S["st"]]
        if o and o[:2] != n:
            t = f"{s}: {self.say(o[0], o[1])} से {self.say(*n)}, {rs(r['px'])}"; L = self.s.get("anal_log") or []; self.s.set("anal_log", ([dict(t=time.time(), s=s, w=t)] + L)[:200])
            if S["st"] == "go": self.s.log("anal", "एनालिसिस विभाग: " + t)
        if not o or o[:2] != n or o[2] != r["day"]: H[s] = [*n, r["day"]]; self.s.set("anal_now", dict(list(H.items())[-400:]))
        self.keep(s, r["day"], r["px"], r["atr"], S, {str(z["k"]): z["v"] for z in r["D"]})
    @staticmethod
    def say(d, st): return "कोई तरफ़ नहीं" if not d else f"{up(d)} ({dict(go='सौदे लायक', wait='तैयारी', no='इंतज़ार')[st]})"
    def keep(self, s, day, px, a, S, W):
        P = self.s.get("anal_pred") or []
        if any(p["s"] == s and p["day"] == day for p in P[-400:]): return
        P.append(dict(s=s, day=day, px=px, a=a, d=S["d"], st=S["st"], y=S["yes"], n=S["no"], W=W)); self.s.set("anal_pred", P[-KEEP:])
    def judge(self):
        """Five sessions later: did the price go the way that was said, in ATR; for the chief and for each department."""
        P = self.s.get("anal_pred") or []; ch = 0
        for p in P:
            if "r" in p: continue
            try: days, B = self.E.g200.daily(p["s"]); ds = [d.isoformat() for d in days]; i = ds.index(p["day"])
            except Exception: continue
            if i + WAIT < len(ds): f = B[3][i] / p["px"]; p["r"] = round(float((B[3][i + WAIT] / f - p["px"]) / max(p["a"], 1e-9)), 3); ch += 1
        if ch: self.s.set("anal_pred", P)
        return ch
    def record(self):
        P = self.s.get("anal_pred") or []; J = [p for p in P if "r" in p and p["d"]]; v = [p["r"] * p["d"] for p in J]; return dict(n=len(v), hit=float(np.mean([x > 0 for x in v])) if v else None, avg=float(np.mean(v)) if v else None, wait=sum("r" not in p for p in P))
    def live(self):
        """What each department's word was worth since it began to run by itself."""
        J = [p for p in self.s.get("anal_pred") or [] if "r" in p]; o = {}
        for d in range(1, 31):
            v = [p["r"] * p["W"].get(str(d), 0) for p in J if p["W"].get(str(d))]; o[d] = [len(v), round(float(np.mean(v)), 2) if v else None]
        return o
    def changes(self, s=None): return [z["w"] for z in self.s.get("anal_log") or [] if s is None or z["s"] == s]
    # ---------- by itself ----------
    def names(self):
        """Liquid shares with futures, the ones with the most turnover first."""
        E = self.E; F = {q["s"] for q in ((E.arena.fo or {}).get("F") or [])} or set((E.oc.F.get("R") or {})); return [E.H.names[i] for i in np.argsort(-np.nanmean(np.nan_to_num(E.H.X[5][:, -20:]), 1)) if E.H.names[i] in F][:120]
    def light(self, s):
        """From finished candles alone, for the evening round over many shares."""
        days, B = self.E.g200.daily(s); x = self.E.room.read(s)
        if not x or len(B[3]) < 120: return None
        S, k = G.chart(*B, days, x); q = Ctx(s, days, B, x, S, k); R, bad = read(q); A, S_, W = chief(q, R); self.keep(s, days[-1].isoformat(), q.px, q.at, S_, {str(d): W[d][0] for d in W}); return dict(s=s, px=q.px, d=S_["d"], yes=S_["yes"], no=S_["no"], rr=S_["rr"], fresh=S_["C"][4][1], htf=A[1]["v"], stop=S_["stop"], t1=S_["t1"], trg=S_["trg"], sec=RM.SEC.get(s) or "")
    def evening(self):
        day = D.last_done().isoformat()
        if self.scan.get("day") == day or not self.E.H.days or self.E.H.days[-1].isoformat() != day: return
        R = []; L = self.names(); t = time.time()
        for i, s in enumerate(L):
            self.busy = f"{i + 1}/{len(L)} {s}"
            try: z = self.light(s); R.append(z) if z else None
            except Exception as e: self.err["scan"] = f"{s}: {type(e).__name__}: {e}"[:100]
            time.sleep(.4)
        self.busy = ""; self.judge()
        if R: R.sort(key=lambda z: (z["rr"] < 2, -(z["yes"] - z["no"]), -z["rr"])); self.scan = dict(day=day, at=time.time(), n=len(R), sec=round(time.time() - t), up=sum(z["d"] > 0 for z in R), dn=sum(z["d"] < 0 for z in R), rows=[z for z in R if z["yes"] >= 5 and z["no"] <= 2][:40]); self.s.set("anal_scan", self.scan)
    def run(self):
        time.sleep(240)
        while True:
            try:
                self.file()
                for s in X.IDX:
                    self.report(s, 600 if D.nse_open() else 3000); self.err.pop("run", None); time.sleep(3)
                if not D.nse_open(): self.evening()
                self.at = time.time()
            except Exception as e: self.err["run"] = f"{type(e).__name__}: {e}"[:120]
            time.sleep(420 if D.nse_open() else 1200)
    # ---------- screens ----------
    def board(self): return [dict(s=s, px=r["px"], d=r["S"]["d"], st=r["S"]["st"], yes=r["S"]["yes"], no=r["S"]["no"], at=at) for s in X.IDX for at, r in [self.c.get(s) or (0, None)] if r]
    def view(self, s): return dict(r=self.report(s), names=[d["n"] for d in DEPS], skill=SKILL, parts=PARTS, tools=[[[n, h] for n, (h, _) in zip(d["t"], T[i + 1])] for i, d in enumerate(DEPS)], ev=EV, live=self.live(), rec=self.record(), log=(self.s.get("anal_log") or [])[:12], scan=self.scan, board=self.board(), busy=self.busy, all=[*X.IDX, *self.E.H.names])
    def health(self): r = self.record(); return dict(tools=N, age=round(time.time() - self.at) if self.at else None, read={s: z[1]["n"] for s, z in list(self.c.items())[:4]}, sec={s: z[1]["sec"] for s, z in list(self.c.items())[:4]}, scan=self.scan.get("day"), scann=self.scan.get("n"), busy=self.busy, judged=r["n"], wait=r["wait"], err=self.err)
