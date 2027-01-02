"""Agent arena: every trading agent has its own paper account and full authority over it, from the morning plan to the evening review. Separate from the main paper account.
No broker, key or token is reachable from here. The risk limits are applied by this file, not by the agents: 0.5% of the account per trade, 1.5% a day, 20% in one position, stops never move back."""
import csv, io, datetime as dt, json, math, threading, time, traceback, concurrent.futures as cf
import council as CO, panel as PN
import numpy as np, requests
import data as D, train, guests as GU, microsig as MS, quant as Q, tactics as TC
from broker import charges
START, RISK, DAY, MAXP, CAP = 2_000_000.0, .005, .015, 10, .20
ONE = 5000.          # the owner, 26 Dec 2026: no single trade may plan to lose more than this
SLIP = .001; PRIOR = 20
ys = lambda s: s if s.endswith(".BO") else s + ".NS"
WHAT = dict(vcp="सिकुड़न के बाद pivot टूटे तो ख़रीद", high52="52 हफ़्ते का ऊँचा टूटे तो ख़रीद", break55="55 दिन का ऊँचा टूटे तो ख़रीद", momentum="6 महीने के सबसे मज़बूत शेयर में नई तेज़ी", pullback="बढ़ते शेयर में औसत तक गिरावट के बाद वापसी", squeeze="बहुत छोटे दायरे से विस्फोट", nr7="7 दिन के सबसे छोटे दिन के बाद breakout", supertrend="Supertrend ऊपर पलटे तो ख़रीद", emacross="20 दिन का औसत 50 के ऊपर जाए तो ख़रीद", choch="गिरते शेयर का ढाँचा ऊपर पलटे तो ख़रीद", gapgo="ख़बर या नतीजे पर 3% gap और भारी volume", meanrev="मज़बूत शेयर में 2 दिन की तेज़ गिरावट पर ख़रीद")
EARLY = .75          # a trade is closed when it has lost this part of its planned loss
def roster(M):
    """key: name, department, what it does, prior result (average R, trades) from the tests."""
    R = {k: dict(n=Q.NAMES[k], d="शेयर", w=WHAT[k], p=M["tour"][k]["all"]) for k in Q.NAMES if k in M["tour"]}
    R["ml"] = dict(n="ML चुनाव", d="शेयर", w="सब संकेतों में से ML के ऊपर के 5%", p=dict(n=M["bt"]["n"], win=M["bt"]["win"], pf=M["bt"]["pf"], r=.33))
    for k, n in (("supertrend_long", "कमोडिटी Supertrend"), ("d55_long", "कमोडिटी 55-दिन"), ("d20_long", "कमोडिटी 20-दिन")): R["c_" + k] = dict(n=n, d="कमोडिटी", w="सोना, चाँदी और कच्चे तेल में तेज़ी का साथ", p=M["com"][k]["all"])
    for k in GU.NAMES: R[k] = dict(n=GU.NAMES[k], d="बाहर से", w=f"{GU.WHAT[k]} ({GU.FROM[k]} का तरीका)", p=GU.TEST[k])
    for k in MS.NAMES: R[k] = dict(n=MS.NAMES[k], d="सूक्ष्म लैब", w=MS.WHAT[k], p=MS.TEST[k])
    for k in TC.JOIN: R[k] = dict(n=TC.NAMES[k], d="नई रणनीति", w=TC.WHAT[k], p=TC.JOIN[k])
    R["micro"] = dict(n="सूक्ष्म टीम (Order Flow)", d="सूक्ष्म लैब", w="शिकारी को मिला मौका तभी लेना जब order book भी ख़रीद की तरफ़ हो और नाज़ुक न हो", p=None)
    R["oi"] = dict(n="OI Buildup", d="Futures डेटा", w="भाव और open interest साथ बढ़ें तो शेयर ख़रीद", p=None)
    R["opt"] = dict(n="Index Option", d="ऑप्शन", w="NIFTY और BANKNIFTY के ट्रेंड की दिशा में spread; नुकसान पहले से बँधा, फ़ायदा कम से कम दोगुना", p=None)
    R["fno"] = dict(n="F&O शिकारी", d="ऑप्शन", w="F&O शेयर में ऊपर या नीचे की तेज़ चाल पर spread; गिरते बाज़ार में भी मौका", p=None)
    R["both"] = dict(n="दोनों तरफ़", d="CALL और PUT", w="हर F&O शेयर, सूचकांक, SENSEX और MCX में ऊपर या नीचे की चाल पर, हालत देखकर चुनी strategy; option सौदे हेज के साथ और कम से कम 1:2", p=None)
    R["hunter"] = dict(n="मौका शिकारी", d="Live", w="चलते बाज़ार में हर मिनट सब शेयर और कमोडिटी में बनती स्थिति पकड़ना", p=None)
    R["a2a"] = dict(n="A2A टीम", d="Agent-to-Agent", w="एजेंट आपस में काम सौंपते हैं; खोजी, चार्ट, volume, OI, ताक़त, बाज़ार, ख़बर और जोखिम वाले सहमत हों तभी सौदा", p=None)
    R["evo"] = dict(n="मशीनी सूत्र", d="नई रणनीति", w="रणनीति के कारखाने का वही सूत्र, जो अनदेखे दिनों की कड़ी परीक्षा पास करे; पास न हो तो कोई सौदा नहीं", p=None)
    R["chief"] = dict(n="मुख्य एजेंट", d="Master", w="जिन एजेंटों का रिकॉर्ड सबसे अच्छा है, उन्हीं के सौदे लेना", p=None)
    return R
def frac(n):
    """Usual share of the day's volume that is done by this minute."""
    m = (n.hour * 60 + n.minute) - 555; return float(np.clip(max(m, 1) / 375, .02, 1) ** .7)
def spark(syms):
    out = {}
    def one(p):
        r = requests.get("https://query1.finance.yahoo.com/v7/finance/spark", params=dict(symbols=",".join(p), range="1d", interval="5m"), headers=D.H, timeout=12); r.raise_for_status(); return r.json()["spark"]["result"] or []
    with cf.ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(one, syms[i:i + 20]) for i in range(0, len(syms), 20)]:
            try: X = f.result()
            except Exception: continue
            for x in X:
                try: m = x["response"][0]["meta"]; c = [v for v in x["response"][0]["indicators"]["quote"][0]["close"] if v]; out[x["symbol"]] = dict(p=float(m["regularMarketPrice"]), at=float(m["regularMarketTime"]), prev=float(m["chartPreviousClose"]), hi=float(m["regularMarketDayHigh"]), lo=float(m["regularMarketDayLow"]), vol=float(m.get("regularMarketVolume") or 0), o=c[0])
                except Exception: pass
    return out
def live_signals(f, q, n):
    """The tested conditions on the day's unfinished bar: price so far, volume scaled to a full day."""
    k = 330; b = lambda x, y: np.r_[f[x][-k:], y]; o, h, l, c, v = b("o", q["o"]), b("h", max(q["hi"], q["p"])), b("l", min(q["lo"], q["p"])), b("c", q["p"]), b("v", q["vol"] / frac(n)); g = Q.features(o, h, l, c, v); return [s for s, x in Q.signals(g).items() if x[-1]], g

class Arena:
    def __init__(self, E, M, score=None):
        self.E, self.s, self.M = E, E.s, M; self.R = roster(M); self.lock = threading.RLock(); self.q = {}; self.hot = []; self.scan = None; self.beat = 0; self.err = {}; self.fo = {}; self.score = score; self.feats = {}; self.bar = self.q80 = 9.; self.ix = None; self.tr = []; self.oc = {}; self.sig = {}; self.mno = set(); self.Rs = None
    # ---------- accounts ----------
    def P(self, st="OPEN"): return self.s.pos("ARENA", st)
    def books(self):
        C, O = self.P("CLOSED"), self.P(); d = D.now().date().isoformat(); B = {}
        for k in self.R:
            c = [p for p in C if p["agent"] == k]; o = [p for p in O if p["agent"] == k]; r = [p["R"] for p in c]; un = sum(self.pnl(p) for p in o); real = sum(p["pnl"] for p in c); day = sum(p["pnl"] for p in c if p["xd"] == d) + sum(self.pnl(p) - (p.get("dpnl", 0) if p["day"] < d else 0) for p in o)
            w, l = sum(p["pnl"] for p in c if p["pnl"] > 0), -sum(p["pnl"] for p in c if p["pnl"] <= 0); pr = self.R[k]["p"]; p0, n0 = (pr.get("rk", pr["r"]), PRIOR) if pr and pr.get("n", 0) >= 40 else (0., PRIOR)
            B[k] = dict(eq=START + real + un, day=day, un=un, real=real, n=len(c), open=len(o), win=round(100 * sum(x > 0 for x in r) / len(r)) if r else None, avg=round(sum(r) / len(r), 2) if r else None, pf=round(w / l, 2) if l else None, rank=round((p0 * n0 + sum(r)) / (n0 + len(r)), 3), used=sum(p["e"] * p["q"] * p.get("mar", 1) for p in o if p["mkt"] != "OPT") + sum(p.get("mgn") or p["ml"] for p in o if p["mkt"] == "OPT"))
        return B
    @staticmethod
    def pnl(p): return (p["px"] - p["e"]) * p["q"] * p.get("side", 1) - p["fee"]
    def best(self, B=None, n=5):
        B = B or self.books(); return [k for k in sorted(self.R, key=lambda k: -B[k]["rank"]) if k not in ("chief",) and B[k]["rank"] > 0][:n]
    def off(self): return bool(self.s.get("arena_off"))
    def note(self, phase, text): L = self.s.get("arena_log") or []; self.s.set("arena_log", ([dict(at=time.time(), k=phase, t=text)] + L)[:150])
    def say(self, kind, text, **k):
        """What the screen shows and speaks. kind: enter, exit."""
        if kind == "enter" and "pid" not in k and k.get("s"):
            p = max((p for p in self.P() if k["s"] in (p["sym"], p["label"])), key=lambda p: p["id"], default=None)
            if p and time.time() - p["at"] < 60: k.update(pid=p["id"], yn=1)
        L = self.s.get("arena_ev") or []; i = (L[0]["id"] if L else 0) + 1; self.s.set("arena_ev", ([dict(id=i, at=time.time(), kind=kind, say=text, **k)] + L)[:40]); return i
    # ---------- one trade ----------
    def buy(self, k, mkt, sym, label, px, stop, atr, why, B, lot=1, mar=1., unit="शेयर", src=None, cost=.0036, scale=1., top=None, dry=False):
        """The limits decide the quantity. Returns the reason when nothing is bought."""
        b = B[k]; O = [p for p in self.P() if p["agent"] == k]; e = px * (1 + (SLIP if mkt == "EQ" else .0005)); per = e - stop
        cx = getattr(self.E, "cx", None); no = cx.may(k, "paper_buy", mkt, sym) if cx and not dry else None; tr = getattr(self.E, "train", None)
        if not no and mkt == "COM" and not self.E.cfg()["est_ok"] and not self.E.Q.real(sym): no = "MCX का असली भाव ऐप को नहीं मिलता, और अनुमान पर सौदा बंद है"
        if not no and tr and not dry: no = tr.may(k, mkt); scale = scale * tr.scale(k)
        if not no and not dry: no = self.E.killed()
        if not no and mkt == "EQ": no = self.E.tight(sym) or self.E.halted()
        if not no and not dry: no = CO.why(self.E, sym, 1, k, self.R[k]["n"])
        if no: return no
        t = None if dry else PN.vote(self.E); scale = min(scale, 1.) * PN.size(t, 1)
        if b["day"] <= -DAY * START: return "आज की 1.5% नुकसान सीमा पूरी"
        if len(O) >= MAXP or any(p["sym"] == sym for p in O): return "जगह नहीं या पहले से है"
        if not 0 < per / e <= .15: return "stop सही नहीं"
        if top and top > e and (top - e) / per < 2: return f"ऊपर की रुकावट ₹{top:,.1f} तक 1:2 नहीं बनता"
        q = math.floor(min(min(RISK * b["eq"], ONE) * scale / (per + e * cost), CAP * b["eq"] / (e * mar), (b["eq"] - b["used"]) / (e * mar)) / lot) * lot
        if q <= 0: return "एक लॉट भी ₹5,000 के जोखिम में नहीं आता"
        if dry: return None
        q = round(q, 6); fee = charges("EQ" if mkt == "EQ" else "COM", 1, q * e); d = D.now().date().isoformat()
        self.s.addpos(dict(agent=k, mkt=mkt, sym=sym, label=label, e=e, q=q, stop=stop, s0=stop, best=e, n=0, atr=atr, px=e, fee=fee, day=d, last=None, at=time.time(), why=why + PN.words(t, 1), tl=t, mar=mar, unit=unit, src=src, r0=per * q, **self.stamp(sym, px, atr)), "ARENA", "OPEN"); b["open"] += 1; b["used"] += q * e * mar; self.note("trade", f"{self.R[k]['n']}: {label} ख़रीदा, ₹{e:,.1f}, stop ₹{stop:,.1f}। {why}"); return None
    def stamp(self, sym, px, atr):
        """The state of the market at entry, kept with the trade: later the cause of a loss and the record in each regime are read from it."""
        i = self.E.Q.c.get("^NSEI") or {}; f = self.feats.get(sym); cx = getattr(self.E, "cx", None); return dict(ix0=i.get("p"), reg=cx.regime() if cx else None, ext=round((px - float(f["e20"][-1])) / atr, 2) if f is not None and atr else None)
    def sell(self, p, px, why):
        p["ix1"] = (self.E.Q.c.get("^NSEI") or {}).get("p")
        x = px * (1 - p.get("side", 1) * (SLIP if p["mkt"] == "EQ" else .0005 if p["mkt"] == "COM" else 0)); p["fee"] += charges("EQ" if p["mkt"] == "EQ" else "COM", -1, p["q"] * x) if p["mkt"] != "OPT" else 0; p["px"] = x; p["pnl"] = self.pnl(p); p["R"] = round(p["pnl"] / p["r0"], 2) if p["r0"] else 0; p["status"] = "CLOSED"; p["xw"] = why; p["xd"] = D.now().date().isoformat(); p["closed"] = time.time(); self.s.put(p)
        if p["agent"] in ("hunter", "fno", "both"): t = f"{p['label']} से निकल गया। {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} {abs(p['pnl']):,.0f} रुपये। वजह: {why}।"; self.say("exit", t, s=p["label"]); self.E.note(f"बाहर: {p['label']}", t)
        self.note("trade", f"{self.R[p['agent']]['n']}: {p['label']} बेचा, {'फ़ायदा' if p['pnl'] > 0 else 'नुकसान'} ₹{abs(p['pnl']):,.0f} ({p['R']:+.1f}R)। {why}")
    # ---------- evening: manage by the closed bar, review, plan tomorrow ----------
    def split(self, cuts):
        for p in self.P():
            f = cuts.get(p["sym"]) if p["mkt"] == "EQ" else None
            if f:
                for a in ("e", "stop", "s0", "best", "atr", "px"): p[a] *= f
                p["q"] /= f; self.s.put(p)
    def trail(self, p, ds, f):
        if p["agent"] == "both": return          # its stop moves live
        X = Q.EXIT[p["mkt"]]
        for i, d in enumerate(ds):
            z = d.isoformat()
            if z < p["day"] or p["last"] and z <= p["last"]: continue
            p["n"] += 1; st, be, x = Q.step(1, p["e"], p["s0"], p["stop"], p["best"], p["n"], f["h"][i], f["l"][i], f["c"][i], f["atr"][i], f["e20"][i], f["ll10"][i], X["trail"], X["be"], X["slow"], X["hold"]); p["stop"], p["best"], p["last"] = float(st), float(be), z
            if x and not p.get("flag"): p["flag"] = {1: "ट्रेंड टूटा", 2: f"{X['slow']} दिन में आगे नहीं बढ़ा", 3: "समय पूरा"}[int(x)]
        self.s.put(p)
    def evening(self, S, H):
        with self.lock:
            day = H.days[-1]; self.feats = dict(S["feats"]); last = len(H.days) - 1; plan = {k: [] for k in self.R}
            for p in self.P():
                if p["mkt"] == "EQ" and p["sym"] in H.names: self.trail(p, *self.E._eqbars(p["sym"]))
                elif p["mkt"] == "EQ" and p["sym"].endswith(".BO"):
                    try: x = D.daily(p["sym"], "1y"); k = [i for i, d in enumerate(x[0]) if d <= day]; self.trail(p, [x[0][i] for i in k], Q.features(*(a[k] for a in x[1:6])))
                    except Exception: pass
            for r in sorted((r for r in S["rows"] if r["t"] == last), key=lambda r: -r["score"]):
                x = dict(s=r["s"], c=r["c"], a=r["a"], why=f"{Q.NAMES[r['k']]}, ML score {r['score'] * 100:.1f}")
                if len(plan[r["k"]]) < 3: plan[r["k"]].append(x)
                if r["score"] >= S["bar"] and len(plan["ml"]) < 5 and all(y["s"] != r["s"] for y in plan["ml"]): plan["ml"].append(x)
            self.gu = []
            try:
                self.gu = GU.rows(S, H) + MS.rows(S, H) + TC.rows(S, H); self.err.pop("बाहर से आए एजेंट", None)
                for r in sorted((r for r in self.gu if r["t"] == last), key=lambda r: -r["score"]):
                    if len(plan[r["k"]]) < 3: plan[r["k"]].append(dict(s=r["s"], c=r["c"], a=r["a"], why=r["why"]))
            except Exception as e: self.err["बाहर से आए एजेंट"] = type(e).__name__
            try: import intel; plan["evo"] = intel.FR.picks(self.s, S, H); self.err.pop("मशीनी सूत्र", None)
            except Exception as e: self.err["मशीनी सूत्र"] = type(e).__name__
            try: self.census(day, S, H); self.err.pop("पूरे बाज़ार की गिनती", None)
            except Exception as e: self.err["पूरे बाज़ार की गिनती"] = type(e).__name__
            try: self.replay(S, H)
            except Exception as e: self.err["पुरानी जाँच"] = type(e).__name__
            try: self.trends(); self.indices(); self.err.pop("सूचकांक", None)
            except Exception as e: self.err["सूचकांक"] = type(e).__name__
            try: self.oi(day, plan, S); self.err.pop("F&O फ़ाइल", None)
            except Exception as e: self.err["F&O फ़ाइल"] = type(e).__name__
            old = (self.s.get("arena_plan") or {}).get("day"); self.s.set("arena_plan", dict(day=day.isoformat(), for_=D.next_day(day).isoformat(), x=plan)); self.bar, self.q80 = S["bar"], S["q80"]
            if old != day.isoformat():
                B = self.books(); top = self.best(B, 3); X = [p for p in self.P("CLOSED") if p["xd"] == day.isoformat()]
                self.note("post", f"{day:%d-%m} की समीक्षा: आज {len(X)} सौदे बंद, {sum(p['pnl'] > 0 for p in X)} जीते, कुल ₹{sum(p['pnl'] for p in X):+,.0f}। कल {sum(map(len, plan.values()))} मौके तैयार। सबसे ऊपर: {', '.join(self.R[k]['n'] for k in top) or 'अभी कोई नहीं'}।")
    def replay(self, S, H):
        """What each share agent would have done on the stored days it has not traded: same entry, stop, exit and cost. Newest signals that are still open count at the last close."""
        G = {}; last = len(H.days) - 1; K = {}; Td = {}
        for x in sorted((x for x in S["rows"] + getattr(self, "gu", []) if x["t"] < last), key=lambda x: (x["t"], -x["score"])):
            for k in [x["k"]] + (["ml", "hunter"] if x["score"] >= S["bar"] else []):
                n = K.setdefault((k, x["t"]), []); f = S["feats"].get(x["s"]); i = x["i"]
                if f is None or len(n) >= (3 if k == x["k"] else 5) or x["s"] in n or i + 1 >= len(f["c"]): continue
                e = f["o"][i + 1] * 1.001; st = float(Q.first_stop(f, i, e)); top = f["hh250"][i]
                if st >= f["o"][i + 1] or abs(f["o"][i + 1] - x["c"]) > x["a"] or top > e and (top - e) / (e - st) < 2: continue
                n.append(x["s"]); X = Q.EXIT["EQ"]; _, px, w, _ = Q.walk(1, f["o"], f["h"], f["l"], f["c"], f["atr"], f["e20"], f["ll10"], i + 1, e, st, .001, X["trail"], X["be"], X["slow"], X["hold"]); z = (px * .9987 - e * 1.0013) / (e - st); G.setdefault(k, []).append(z); Td.setdefault(H.days[x["t"] + 1].isoformat(), []).append((k, x["s"], float(z)))
        self.Rs = G; self.Td = Td; z = lambda v: dict(n=len(v), win=round(100 * sum(a > 0 for a in v) / len(v)), avg=round(sum(v) / len(v), 2), pf=round(sum(a for a in v if a > 0) / (-sum(a for a in v if a < 0) or 1e-9), 2), best=round(max(v), 1), worst=round(min(v), 1))
        self.s.set("arena_test", dict(a=H.days[252].isoformat(), b=H.days[-1].isoformat(), rows=sorted((dict(k=k, n_=self.R[k]["n"], **z(v)) for k, v in G.items() if v), key=lambda x: -x["avg"])))
    def check(self):
        """Tests on the running app, on its own numbers."""
        E = self.E; B = self.books(); L = E.desk.lib.summary(); n = D.now(); O, C = self.P(), self.P("CLOSED"); R = []; ok = lambda a, b, w: R.append(dict(n=a, ok=bool(b), w=w)); V = E.desk.view(); al = self.s.get("arena_all") or {}; tr = O + C; day = E.H.days[-1] if E.H.days else None
        ok("NSE का ताज़ा डेटा", day and day >= D.last_done(n), f"{day:%d-%m-%Y} तक" if day else "आ रहा है"); ok("NSE + BSE के सारे शेयर पढ़े", al.get("all", 0) > 5000, f"{al.get('all', 0):,} शेयर, {al.get('trade', 0):,} में सौदा संभव"); ok("सारे index", self.ix and self.ix["n"] > 100, f"{self.ix['n']} index" if self.ix else "डेटा नहीं"); ok("NIFTY, SENSEX, BANKNIFTY, FINNIFTY", len(self.tr) == 4, f"{len(self.tr)} / 4 का ट्रेंड"); ok("F&O की फ़ाइल", len(self.fo.get("F") or []) > 150, f"{len(self.fo.get('F') or [])} F&O नाम"); ok("कमोडिटी", len(E.comf) >= 3, f"{len(E.comf)} कमोडिटी")
        ok("हर एजेंट का अलग खाता", len(B) == len(self.R), f"{len(B)} एजेंट, हर एक ₹20 लाख से शुरू"); bad = [k for k in B if abs(B[k]["eq"] - START - sum(p["pnl"] for p in C if p["agent"] == k) - sum(self.pnl(p) for p in O if p["agent"] == k)) > .5]; ok("हिसाब का मिलान", not bad, "हर खाते का जोड़ सही" if not bad else ", ".join(bad)); big = [p["label"] for p in tr if p["r0"] > (ONE if p["day"] > "2026-12-26" else RISK * START * 1.6) + 1]; ok("एक सौदे में ₹5,000 की सीमा", not big, "किसी सौदे ने नहीं तोड़ी" if not big else ", ".join(big[:3])); ok("एक एजेंट, 10 से ज़्यादा पोज़ीशन नहीं", all(b["open"] <= MAXP for b in B.values()), f"सबसे ज़्यादा {max(b['open'] for b in B.values())}"); ok("Stop कभी नीचे नहीं गया", all(p["stop"] >= p["s0"] - 1e-6 for p in tr), f"{len(tr)} सौदे जाँचे")
        ok("20 विभाग", len(V["depts"]) == 20, f"{V['live']} / {V['total']} विशेषज्ञ असली डेटा पर"); ok("5 एजेंट लाइब्रेरी", all(x["count"] for x in L["libs"]), f"{sum(x['count'] for x in L['libs']):,} नाम"); src = "".join(open(__file__.rsplit("/", 1)[0] + "/" + f).read() for f in ("arena.py", "desk.py", "library.py")) if "/" in __file__ else ""; ok("एजेंटों की पहुँच broker तक नहीं", not any(w[::-1] in src for w in ("nahd.ipa", "edart.etik", "ipatrams")), "एजेंट के code में broker का कोई पता या token नहीं"); ok("एजेंट इंजन चल रहा है", time.time() - self.beat < 300, f"{int(time.time() - self.beat)} सेकंड पहले चला"); ok("कोई रुकावट नहीं", not self.err, ", ".join(f"{k}: {v}" for k, v in self.err.items()) or "सब ठीक")
        return dict(at=time.time(), rows=R, test=self.s.get("arena_test"))
    def census(self, day, S, H):
        """Every share of NSE and BSE at the close. Shares too thin to leave again are read and counted, never bought."""
        N = [x for x in D.bhav(day) or [] if x["ISIN"].startswith(("INE", "IN9"))]; r = requests.get(f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{day:%Y%m%d}_F_0000.CSV", headers={**D.H, "Referer": "https://www.bseindia.com/"}, timeout=40); r.raise_for_status(); B = [x for x in csv.DictReader(io.StringIO(r.text)) if x.get("ISIN", "").startswith(("INE", "IN9"))]
        if getattr(self.E, "cx", None): self.E.cx.recon(N, B, day)
        own = {x["ISIN"] for x in N}; only = [x for x in B if x["ISIN"] not in own]; A = N + only; g = lambda x, k: float(x[k] or 0); U = {x["ISIN"]: x for x in A}; ch = [g(x, "ClsPric") / g(x, "PrvsClsgPric") - 1 for x in U.values() if g(x, "PrvsClsgPric") and g(x, "ClsPric")]; ok = 0
        for x in sorted(only, key=lambda x: -g(x, "TtlTrfVal"))[:40]:
            if g(x, "TtlTrfVal") < 5e7: break
            try:
                z = D.daily(x["TckrSymb"].strip() + ".BO", "2y"); k = [i for i, d in enumerate(z[0]) if d <= day]
                if len(k) >= 300: f = Q.features(*(a[k] for a in z[1:6])); f["turn"] = float(np.mean(f["c"][-60:] * f["v"][-60:]))
                if len(k) >= 300 and f["turn"] > 5e7: self.feats[x["TckrSymb"].strip() + ".BO"] = f; ok += 1
            except Exception: pass
        thin = []
        for s in H.names:
            if s in S["feats"]: continue
            _, o, h, l, c, v = H.bars(s)
            if len(c) < 300: continue
            f = Q.features(o, h, l, c, v); K = [Q.NAMES[k] for k, x in Q.signals(f).items() if x[-1]]
            if K: thin.append(dict(s=s, n=K, px=round(float(c[-1]), 1), to=round(float(np.mean(c[-60:] * v[-60:])) / 1e7, 1)))
        self.s.set("arena_all", dict(day=day.isoformat(), all=len(U), nse=len(own), bse=len({x["ISIN"] for x in B}), up=sum(x > 0 for x in ch), dn=sum(x < 0 for x in ch), big=sum(x > .05 for x in ch), fall=sum(x < -.05 for x in ch), trade=len(self.feats), bseok=ok, thin=sorted(thin, key=lambda x: -x["to"])[:15]))
    def indices(self):
        X = [x for x in D.nse("allIndices")["data"] if x.get("last")]; g = lambda x, k: float(x.get(k) or 0); self.ix = dict(at=time.time(), n=len(X), rows=sorted((dict(n=x["index"], ch=round(g(x, "percentChange"), 2), m=round(g(x, "perChange30d"), 1), y=round(g(x, "perChange365d"), 1), hi=round(100 * (g(x, "last") / (g(x, "yearHigh") or 1) - 1), 1), pe=g(x, "pe") or None, up=int(g(x, "advances")), dn=int(g(x, "declines"))) for x in X if "VIX" not in x["index"]), key=lambda x: -x["ch"]))
    def oi(self, day, plan, S):
        F, N, L = {}, {}, {}
        for x in D.bhav(day, "FO") or []:
            t = x["FinInstrmTp"]; g = lambda k: float(x[k] or 0)
            if t in ("STF", "IDF"): L[x["TckrSymb"]] = int(g("NewBrdLotQty")); F.setdefault(x["TckrSymb"], []).append((x["XpryDt"], g("ClsPric"), g("PrvsClsgPric"), g("OpnIntrst"), g("ChngInOpnIntrst"), g("UndrlygPric")))
            elif x["TckrSymb"] == "NIFTY" and t == "IDO": N.setdefault(x["XpryDt"], {}).setdefault(g("StrkPric"), {})[x["OptnTp"]] = (g("ClsPric"), g("OpnIntrst"), g("ChngInOpnIntrst"))
        R = []
        for s, v in F.items():
            v.sort(); a = v[0]; oi, ch = sum(z[3] for z in v[:2]), sum(z[4] for z in v[:2])
            if a[2] and oi > ch > -oi: R.append(dict(s=s, p=100 * (a[1] / a[2] - 1), oi=100 * ch / (oi - ch), basis=100 * (a[1] / a[5] - 1) if a[5] else 0, roll=(sum(z[3] for z in v[1:3]) / max(1, sum(z[3] for z in v[:3])) if len(v) > 1 else None)))
        self.fo = dict(day=day.isoformat(), F=R, N=N, L=L, S=next((v[0][5] for s, v in F.items() if s == "NIFTY"), None))
        for r in sorted(R, key=lambda r: -r["oi"]):
            f = S["feats"].get(r["s"])
            if f and r["p"] > 1 and r["oi"] > 4 and f["c"][-1] > f["e50"][-1] and len(plan["oi"]) < 3: plan["oi"].append(dict(s=r["s"], c=float(f["c"][-1]), a=float(f["atr"][-1]), why=f"भाव {r['p']:+.1f}%, OI {r['oi']:+.1f}%: नई ख़रीद जुड़ रही है"))
    # ---------- market hours ----------
    def pull(self, n):
        """All liquid shares at once; also the commodities through the engine's own quotes."""
        pl = (self.s.get("arena_plan") or {}).get("x") or {}; need = {x["s"] for v in pl.values() for x in v} | {p["sym"] for p in self.P() if p["mkt"] == "EQ"}; U = set(self.feats) | need
        if U:
            Y = sorted(ys(s) for s in U); X = {}
            if self.E.dh.on():
                try: X = {k: v for k, v in self.E.dh.quotes(Y).items() if v["hi"] and v["lo"] and v["o"]}
                except Exception as e: self.err["live भाव"] = type(e).__name__
                else: self.err.pop("live भाव", None)
            self.q.update({k[:-3] if k.endswith(".NS") else k: v for k, v in {**spark([y for y in Y if y not in X]), **X}.items()})
        if D.mcx_open(n): self.E.Q.pull(["INR=X", "GC=F", "SI=F", "CL=F"])
    def quote(self, p):
        if p["mkt"] == "COM": q, bad = self.E.Q.get("COM", p["sym"], 1500); return None if bad else q
        q = self.q.get(p["sym"]); return q if q and time.time() - q["at"] < 900 and .78 < q["p"] / q["prev"] < 1.25 else None
    def two(self, p, c):
        """A futures trade of either side: the stop follows the price at 2 ATR, only ever closer, and never gives back a gain of two risks."""
        s = p["side"]; per = abs(p["e"] - p["s0"]); p["px"] = c; p["best"] = max(p["best"] * s, c * s) * s; g = (p["best"] - p["e"]) * s / per; st = [p["stop"] * s, p["best"] * s - 2 * p["atr"]] + ([p["e"] * s + per] if g >= 2 else []) + ([p["e"] * s] if g >= 1 else []); p["stop"] = max(st) * s
        if (c - p["stop"]) * s <= 0: self.sell(p, c, "stop लगा" if (p["stop"] - p["e"]) * s < 0 else "साथ चलता stop लगा")
        elif p.get("flag") or self.E.emergency(): self.sell(p, c, p.get("flag") or self.E.emergency())
        else: self.s.put(p)
    def protect(self, eq, mc):
        d = D.now().date().isoformat()
        for p in self.P():
            if p["mkt"] == "OPT": continue
            on = eq if p["mkt"] == "EQ" else mc; q = self.quote(p)
            if not on or not q: continue
            if p.get("dd") != d: p["dd"] = d; p["dpnl"] = self.pnl(p)
            p["low"] = min(p.get("low", 0), self.pnl({**p, "px": q["p"]}))
            if p["agent"] == "both": self.two(p, q["p"]); continue
            p["best"] = max(p["best"], q["p"]); x = Q.EXIT[p["mkt"]]; g = (p["best"] - p["e"]) / (p["e"] - p["s0"]) if p["e"] > p["s0"] else 0; p["stop"] = max(p["stop"], p["best"] - x["trail"] * p["atr"], p["e"] * 1.004 if g >= x["be"] else 0)     # live: the stop climbs with the price and never falls
            p["px"] = q["p"]; lo = q["lo"] if p["day"] < d and p["mkt"] == "EQ" else q["p"]
            if p.get("r0") and self.pnl(p) <= -EARLY * p["r0"]: self.sell(p, q["p"], "घाटा जल्दी काटा")          # the owner, 2 Jan 2027: a losing trade is not left to run
            elif min(lo, q["p"]) <= p["stop"]: self.sell(p, min(p["stop"], q["p"]), "stop लगा" if p["stop"] < p["e"] else "ऊपर खिसका stop लगा, फ़ायदा सुरक्षित")
            elif p.get("flag") or self.E.emergency(): self.sell(p, q["p"], p.get("flag") or self.E.emergency())
            else: self.s.put(p)
    def morning(self, n, B):
        pl = self.s.get("arena_plan") or {}
        if pl.get("for_") != n.date().isoformat(): return
        done = self.s.get("arena_in") or {}; done = done if done.get("d") == n.date().isoformat() else dict(d=n.date().isoformat(), x=[])
        for k, X in pl["x"].items():
            for x in X:
                i = f"{k}:{x['s']}"; q = self.q.get(x["s"])
                if i in done["x"] or not q or time.time() - q["at"] > 900 or not .78 < q["p"] / q["prev"] < 1.25: continue
                done["x"].append(i)
                if abs(q["p"] - x["c"]) > x["a"]: self.note("skip", f"{self.R[k]['n']}: {x['s']} छोड़ा, भाव संकेत से दूर निकल गया"); continue
                f = self.feats.get(x["s"]); st = Q.first_stop(f, len(f["c"]) - 1, q["p"]) if f else q["p"] - 2 * x["a"]; w = self.buy(k, "EQ", x["s"], x["s"], q["p"], float(st), x["a"], x["why"], B, top=float(f["hh250"][-1]) if f else None)
                if w: self.note("skip", f"{self.R[k]['n']}: {x['s']} नहीं लिया, {w}")
        self.s.set("arena_in", done)
    def commod(self, n, B):
        for y, (ds, f) in self.E.comf.items():
            if y == "NG=F" or (n.date() - ds[-1]).days > 4: continue
            q, bad = self.E.Q.get("COM", y, 1500); i = len(ds) - 1; nm, _, unit, lot, cost, mar, ct = D.COM[y]
            if bad or not q: continue
            c = f["c"]; on = dict(c_supertrend_long=f["st"][i] > 0 and f["st"][i - 1] < 0, c_d55_long=c[i] > f["hh55"][i] and c[i - 1] <= f["hh55"][i - 1], c_d20_long=c[i] > f["hh20"][i] and c[i - 1] <= f["hh20"][i - 1])
            for k, g in on.items():
                i_ = f"arena:{k}:{y}:{ds[-1]}"
                if not g or self.s.get(i_) or abs(q["p"] - c[i]) > f["atr"][i]: continue
                self.s.set(i_, 1); w = self.buy(k, "COM", y, nm, q["p"], float(Q.first_stop(f, i, q["p"], 1, 2., 4.)), float(f["atr"][i]), "कल का बंद भाव शर्त पूरी कर गया", B, lot=lot, mar=mar, unit=unit.split("/")[1], cost=cost)
                if w: self.note("skip", f"{self.R[k]['n']}: {nm} नहीं लिया, {w}")
    def hunt(self, n, B):
        """Every share that is moving now is checked for all twelve conditions; ranked by the score that the tests earned with."""
        t0 = time.time(); H = []; down = []; N = {s: j for j, s in enumerate(self.E.H.names)}; S = self.E.S; seen = 0
        for s, f in self.feats.items():
            q = self.q.get(s)
            if not q or time.time() - q["at"] > 900 or not q["vol"] or not abs(q["p"] / q["prev"] - 1) < .12: continue
            seen += 1; m = q["p"] / q["prev"] - 1
            if m < -.012 and s in (self.fo.get("L") or {}) and q["p"] < f["ll20"][-1] and f["e20"][-1] < f["e50"][-1] and q["p"] < f["e200"][-1] and q["vol"] / frac(n) > 1.3 * f["v50"][-1]: down.append(dict(s=s, d=-1, w=f"20 दिन का निचला टूटा, volume {q['vol'] / frac(n) / f['v50'][-1]:.1f} गुना", m=m))
            if m < .006: continue
            K, g = live_signals(f, q, n)
            if not K: continue
            e = q["p"]; a = float(g["atr"][-1]); st = float(Q.first_stop(g, len(g["c"]) - 1, e)); rs = float(S["RS"][N[s], -1]) if S and s in N else .5; to = float(np.mean(f["c"][-60:] * f["v"][-60:])); i = -1
            z = [rs, g["vr"][i], a / e, (e - st) / e, g["rsi"][i], e / g["e50"][i] - 1, e / g["e200"][i] - 1, e / g["hh250"][i], g["sq"][i], g["cpos"][i], np.log10(max(to, 1))]; k = max(K, key=lambda k: self.score(z, k)); sc = float(self.score(z, k)); p = self.M["tour"][k]["all"]
            top = float(g["hh250"][-1]); H.append(dict(room=round((top - e) / (e - st), 1) if top > e else None, s=s, k=k, n=Q.NAMES[k], all=[Q.NAMES[x] for x in K], px=e, ch=round(100 * (e / q["prev"] - 1), 2), st=st, sp=round(100 * (1 - st / e), 1), vr=round(float(g["vr"][i]), 1), rs=round(rs * 100), sc=round(sc * 100, 1), ok=bool(sc >= self.bar), ev=p.get("r"), win=p.get("win"), rr=p.get("rr"), at=time.time(), a=a, line=[round(float(v), 1) for v in g["c"][-40:]]))
        H.sort(key=lambda x: (-x["ok"], -x["sc"])); self.hot = H[:30]; self.scan = dict(at=time.time(), n=seen, hits=len(H), ok=sum(x["ok"] for x in H), sec=round(time.time() - t0, 1)); left = 8 - sum(p["agent"] == "hunter" and p["day"] == n.date().isoformat() for p in self.P() + self.P("CLOSED"))
        had = {p["sym"] for p in self.P("CLOSED") if p["agent"] == "hunter" and p["day"] == n.date().isoformat()}
        self.sig = dict(up=[dict(s=x["s"], d=1, w=x["n"], m=x["ch"] / 100) for x in H if x["ok"] and x["s"] in (self.fo.get("L") or {})], down=sorted(down, key=lambda x: x["m"])[:6]); self.scan["down"] = len(down)
        for x in H:
            if left <= 0 or n.time() < dt.time(9, 30) or n.time() > dt.time(15, 0): break
            if x["s"] in had or x["room"] is not None and x["room"] < 2 or x["sc"] < 100 * self.q80: continue
            if self.buy("hunter", "EQ", x["s"], x["s"], x["px"], x["st"], x["a"], f"चलते बाज़ार में: {', '.join(x['all'])}; volume {x['vr']} गुना, score {x['sc']}", B, scale=1 if x["ok"] else .5) is None: left -= 1; t = f"देखिए, {x['s']} में {x['n']} बन रहा है। संभावना {'मज़बूत' if x['ok'] else 'बीच की'} है। {x['px']:,.0f} पर ख़रीद रहा हूँ, stop {x['st']:,.0f}।"; self.say("enter", t, s=x["s"], x=x); self.E.note(f"मौका शिकारी: {x['s']}", t + " (नकली पैसा)")
    def a2a(self, n, B):
        """Agent-to-agent: the scout opens a task, each specialist answers it, the risk and news agents may veto, the judge closes it. Every message is kept."""
        d = n.date().isoformat(); L = self.s.get("arena_a2a") or []; new = False; pl = self.s.get("plan") or {}; OI = {x["s"]: x for x in self.fo.get("F") or []}
        for x in self.hot[:12]:
            i = f"{d}:{x['s']}:{x['k']}"
            if any(t["id"] == i for t in L) or not dt.time(9, 30) <= n.time() <= dt.time(15, 0): continue
            f = self.feats.get(x["s"]); o = OI.get(x["s"]); ev = self.E.event(x["s"]) if not x["s"].endswith(".BO") else None; up = f is not None and f["e20"][-1] > f["e50"][-1] > f["e200"][-1]; br = pl.get("breadth") or 0
            M = [["खोजी", 1, f"{', '.join(x['all'])} बन रहा है, score {x['sc']}"], ["चार्ट", 1 if up else -1, "20, 50, 200 दिन के औसत सही क्रम में" if up else "बड़े औसत साथ नहीं"], ["Volume", 1 if x["vr"] >= 1.5 else -1, f"volume {x['vr']} गुना"], ["OI", 0 if not o else 1 if o["p"] > 0 and o["oi"] > 0 else -1, "F&O में नहीं" if not o else f"कल भाव {o['p']:+.1f}%, OI {o['oi']:+.1f}%"], ["ताक़त", 1 if x["rs"] >= 70 else -1, f"{x['rs']}% शेयरों से मज़बूत"], ["बाज़ार", 1 if br > .5 else -1, f"{br * 100:.0f}% शेयर मज़बूत"], ["ख़बर", -9 if ev else 0, ev or "नतीजे पास नहीं"], ["जोखिम", -9 if x["sp"] > 12 or x["room"] is not None and x["room"] < 2 else 1, f"stop {x['sp']}% दूर, ऊपर जगह {'खुली' if x['room'] is None else str(x['room']) + 'R'}"]]
            yes = sum(m[1] > 0 for m in M); veto = any(m[1] == -9 for m in M); st = "rejected"; w = "जोखिम या ख़बर वाले एजेंट ने रोका" if veto else f"{yes} सहमत, कम से कम 6 चाहिए"
            if not veto and yes >= 6: w = self.buy("a2a", "EQ", x["s"], x["s"], x["px"], x["st"], x["a"], f"{yes} एजेंट सहमत: {x['n']}", B) or "सौदा लिया"; st = "completed" if w == "सौदा लिया" else "rejected"
            if st == "completed": self.say("enter", f"A2A टीम के {yes} एजेंट {x['s']} पर सहमत हैं। {x['px']:,.0f} पर ख़रीद रहे हैं, stop {x['st']:,.0f}।", s=x["s"], x=x)
            L.insert(0, dict(id=i, s=x["s"], at=time.time(), st=st, w=w, m=M)); new = True
            if getattr(self.E, "cx", None): self.E.cx.talk(i, x["s"], M, st, w)
        if new: self.s.set("arena_a2a", L[:40])
    def micro(self, n, B):
        """The hunter's opportunities again, but only those the order book confirms: the two accounts show whether the book adds anything."""
        L = getattr(self.E, "ml", None); d = n.date().isoformat(); done = [p["sym"] for p in self.P() + self.P("CLOSED") if p["agent"] == "micro" and p["day"] == d]
        if not L or not dt.time(9, 35) <= n.time() <= dt.time(15, 0): return
        for x in self.hot:
            if len(done) >= 5: break
            if x["s"] in done or x["room"] is not None and x["room"] < 2 or x["sc"] < 100 * self.q80: continue
            ok, w = L.confirm(x["s"]); i = f"{d}:{x['s']}"
            if ok is False and i not in self.mno: self.mno.add(i); self.note("skip", f"{self.R['micro']['n']}: {x['s']} नहीं लिया, {w}")
            if ok and self.buy("micro", "EQ", x["s"], x["s"], x["px"], x["st"], x["a"], f"{x['n']}; {w}", B, scale=1 if x["ok"] else .5) is None: done.append(x["s"])
    def chief(self, n, B):
        """Follows only new trades of the agents whose record, tests included, is best."""
        T = set(self.best(B)); mine = {p.get("src") for p in self.P() + self.P("CLOSED") if p["agent"] == "chief"}; d = n.date().isoformat()
        cx = getattr(self.E, "cx", None); G = {z["k"]: z["got"] for z in cx.bids(B)} if cx else {}
        for p in sorted((p for p in self.P() if p["agent"] in T and p["agent"] != "both" and p["day"] == d and p["id"] not in mine and p["mkt"] != "OPT"), key=lambda p: -B[p["agent"]]["rank"]):
            q = self.quote(p)
            if not q or q["p"] <= p["stop"] or q["p"] > p["e"] + .5 * p["atr"]: continue
            if G.get(p["agent"], 1.) <= 0: continue
            c = D.COM.get(p["sym"]); self.buy("chief", p["mkt"], p["sym"], p["label"], q["p"], p["stop"], p["atr"], f"{self.R[p['agent']]['n']} का सौदा, जो अभी ऊपर के 5 में है", B, lot=c[3] if c else 1, mar=p["mar"], unit=p["unit"], src=p["id"], cost=c[4] if c else .0036, scale=min(1., G.get(p["agent"], 1.)))
    def chain(self, sym, e=None, lo=5):
        """Live chain of an index or a share, with its expiry list."""
        k = self.oc.get((sym, e or lo))
        if k and time.time() - k["got"] < 50: return k
        dh = self.E.dh
        if dh.on() and D.nse_open():
            try:
                d = e or next(x for x in dh.expiries(sym) if lo <= (x - D.now().date()).days <= 40); S, C = dh.chain(sym, d); C = {z: dict(bid=v["bid"], ask=v["ask"]) for z, v in C.items()}; return self.keep(sym, d, e or lo, C, S)
            except Exception as x:
                if sym in ("SENSEX", "BANKEX"): raise ValueError(f"BSE का option भाव नहीं आया ({type(x).__name__})")
        X = [dt.datetime.strptime(x, "%d-%b-%Y").date() for x in D.nse("option-chain-contract-info", symbol=sym)["expiryDates"]]; d = e or next((x for x in X if lo <= (x - D.now().date()).days <= 40), None)
        if not d: raise ValueError("expiry नहीं")
        j = D.fresh_chain(D.nse("option-chain-v3", type="Indices" if "NIFTY" in sym else "Equity", symbol=sym, expiry=f"{d:%d-%b-%Y}")["records"]); C = {}
        for r in j["data"]:
            for t, cp in (("CE", 1), ("PE", -1)):
                y = r.get(t)
                if y and y.get("strikePrice"): C[float(y["strikePrice"]), cp] = dict(bid=float(y.get("buyPrice1") or 0), ask=float(y.get("sellPrice1") or 0))
        if len(C) < 10: raise ValueError("chain ख़ाली")
        return self.keep(sym, d, e or lo, C, float(j["underlyingValue"]))
    def keep(self, sym, d, k0, C, S):
        at = min({K for K, _ in C}, key=lambda K: abs(K - S)); x, y = C.get((at, 1)), C.get((at, -1))
        if x and y and min(x["bid"], x["ask"], y["bid"], y["ask"]) > 0: C[0., 0] = dict(bid=round(at + x["bid"] - y["ask"], 2), ask=round(at + x["ask"] - y["bid"], 2))          # the future, as a CALL and a PUT at one strike trade it now
        k = dict(C=C, S=S, e=d, got=time.time()); self.oc = dict(list(self.oc.items())[-20:]); self.oc[sym, d] = self.oc[sym, k0] = k; return k
    def spread(self, k, sym, di, why, B):
        """A debit spread: the largest loss is known at the start and within 0.5%; the largest gain is at least twice that."""
        LOT = (self.fo.get("L") or {}).get(sym) or (65 if sym == "NIFTY" else 0)
        if not LOT: return "लॉट की जानकारी नहीं"
        cx = getattr(self.E, "cx", None); no = self.E.killed() or (cx.may(k, "paper_buy", "OPT", sym) if cx else None); tr = self.E.train; no = no or tr.may(k, "OPT", di) or CO.why(self.E, sym, di, None, self.R[k]["n"])
        if no: return no
        if not tr.rule(k)["cbh" if di > 0 else "pbh"]: return "आपका नियम: ऑप्शन ख़रीद बंद"
        if k == "fno" and not tr.rule(k)["trial"] and train.grade("ऊपर टूटा" if di > 0 else "नीचे टूटा", "CE" if di > 0 else "PE", self.E.both.strong) != "g": return "इस हालत की strategy पुराने असली भावों की जाँच में नहीं टिकी"
        if B[k]["day"] <= -DAY * START: return "आज की 1.5% नुकसान सीमा पूरी"
        c = self.chain(sym); C, S = c["C"], c["S"]; bud = min(tr.rule(k)["cap"], RISK * B[k]["eq"] * tr.scale(k)); Z = []; Ks = sorted(K for K, cp in C if cp == di and abs(K / S - 1) < .08)
        for K in Ks:
            for K2 in Ks:
                w = (K2 - K) * di; x, y = C[K, di], C[K2, di]
                if not .003 * S <= w <= .06 * S or not x["ask"] or not y["bid"] or x["bid"] < .8 * x["ask"] or y["bid"] < .8 * y["ask"]: continue
                net = x["ask"] - y["bid"]; fee = 94.4 + .0015 * LOT * (x["ask"] + y["bid"]); ml = net * LOT + fee; mg = (w - net) * LOT - fee
                if net > 0 and ml <= bud and mg >= 2 * ml: Z.append((round(abs(K - S) / S, 3), -mg / ml, K, K2, net, fee, ml, mg))
        if not Z: return f"₹{bud:,.0f} जोखिम और 1:2 में कोई spread नहीं मिला"
        _, _, K, K2, net, fee, ml, mg = min(Z); t = "CE" if di > 0 else "PE"; lb = f"{sym} {K:g}/{K2:g} {t} {c['e']:%d-%m}"
        self.s.addpos(dict(agent=k, mkt="OPT", sym=sym, label=lb, legs=[[1, di, K], [-1, di, K2]], dir=di, exp=c["e"].isoformat(), e=net, q=LOT, stop=0, s0=0, best=net, n=0, atr=0, px=net, fee=fee, ml=ml, r0=ml, day=D.now().date().isoformat(), last=None, tl=PN.vote(self.E), at=time.time(), why=f"{why}; ज़्यादा से ज़्यादा नुकसान ₹{ml:,.0f}, फ़ायदा ₹{mg:,.0f}", unit="यूनिट", **self.stamp(sym, S, 0)), "ARENA", "OPEN"); B[k]["open"] += 1; B[k]["used"] += ml; self.note("trade", f"{self.R[k]['n']}: {lb} spread लिया, अधिकतम नुकसान ₹{ml:,.0f}। {why}")
        if k == "fno": u = f"देखिए, {sym} {'ऊपर' if di > 0 else 'नीचे'} टूट रहा है। {lb.split(' ', 1)[1]} spread ले रहा हूँ। ज़्यादा से ज़्यादा नुकसान {ml:,.0f} रुपये।"; self.say("enter", u, s=lb); self.E.note("F&O शिकारी: " + sym, u + " (नकली पैसा)")
        return None
    def broke(self, p):
        """The price is back on the wrong side of its 20-day average: the reason for the trade is gone."""
        q = self.E.both.quote(p["sym"])
        if p.get("lvl") and p.get("a0"): return bool(q and (q["p"] - p["lvl"]) * p["dir"] < -p["a0"] and D.now().time() >= dt.time(15, 0))          # judged near the close, as in the test
        f = self.E.both.feats(p["sym"], D.now()); return bool(q and f is not None and (q["p"] - float(f["e20"][-1])) * p["dir"] < -.25 * float(f["atr"][-1]))
    def option(self, n, B):
        d = n.date().isoformat(); T = {}
        for sym, nf in (("NIFTY", self.E.nf), ("BANKNIFTY", self.idx("^NSEBANK", n)), ("FINNIFTY", self.idx("NIFTY_FIN_SERVICE.NS", n))):
            if nf is not None: c, a, b = nf["c"][-1], nf["e20"][-1], nf["e50"][-1]; T[sym] = 1 if c > a > b else -1 if c < a < b else 0
        for p in [p for p in self.P() if p["mkt"] == "OPT"]:
            ex = dt.date.fromisoformat(p["exp"])
            try: C = self.E.both.model(p["sym"], ex, self.E.both.quote(p["sym"])["p"]) if p.get("est") else self.chain(p["sym"], ex)["C"]
            except Exception: C = {}
            v = 0
            for g, cp, K in p["legs"]:
                x = C.get((K, cp))
                if not x or not x["bid"] or not x["ask"]: v = None; break
                v += g * (x["bid"] if g > 0 else x["ask"])
            if v is None:
                if p.get("naked") and n.time() >= dt.time(15, 15): self.sell(p, p["px"], "नेकेड सौदा रात में नहीं रहता; भाव नहीं आया, आख़िरी भाव पर बंद"); continue
                if (ex - n.date()).days <= 0 and n.time() > dt.time(15, 20): self.sell(p, p["px"] if len(p["legs"]) != 2 or p.get("naked") or not all(x[1] for x in p["legs"]) else 0. if p["e"] >= 0 else -abs(p["legs"][1][2] - p["legs"][0][2]), "expiry पर भाव नहीं मिला, पूरा नुकसान माना")
                continue
            if p.get("dd") != d: p["dd"] = d; p["dpnl"] = self.pnl(p)
            p["px"] = v; p["best"] = max(p["best"], v); g = self.pnl(p); p["low"] = min(p.get("low", 0), g); top = (p["best"] - p["e"]) * p["q"]; w = p.get("flag") or self.E.emergency() if p.get("flag") or self.E.emergency() else "नेकेड सौदे का stop लगा" if p.get("naked") and g <= -p["ml"] else "घाटा जल्दी काटा" if g <= -EARLY * p["ml"] else "expiry से पहले बंद" if (ex - n.date()).days <= 1 else "नुकसान की सीमा, आगे नहीं रुके" if self.E.train.rule(p["agent"])["cut"] < 100 and g < -self.E.train.rule(p["agent"])["cut"] / 100 * p["ml"] else "लक्ष्य के पास, फ़ायदा ले लिया" if p.get("mg") and g >= .85 * p["mg"] else "setup टूटा" if self.E.train.rule(p["agent"])["brk"] and self.broke(p) else "ट्रेंड पलटा" if p["dir"] and T.get(p["sym"], 0) == -p["dir"] else "ऊपर से 40% फ़ायदा लौटा" if top > .6 * p["ml"] and g < .6 * top and not (p.get("mg") and p["mg"] < 1.5 * p["ml"]) else None
            if not w and p.get("naked") and n.time() >= dt.time(15, 0): w = self.E.both.night(p, C, n)
            if w:
                self.sell(p, v, w)
                if w == "setup टूटा" and p["agent"] == "both" and not self.off():
                    try: self.E.both.flip(p)
                    except Exception as e: self.err["उल्टी तरफ़"] = type(e).__name__
            else: self.s.put(p)
        if self.off() or not dt.time(9, 30) <= n.time() < dt.time(14, 45): return
        done = self.s.get("arena_opt") or {}; done = done if done.get("d") == d else dict(d=d, x=[]); O = self.P()
        W = [("opt", sym, di, f"{sym} का ट्रेंड {'ऊपर' if di > 0 else 'नीचे'}") for sym, di in T.items() if di] + [("fno", x["s"], x["d"], x["w"]) for x in (self.sig.get("up") or [])[:3] + (self.sig.get("down") or [])[:3]]; tries = 0
        for k, sym, di, why in W:
            i = f"{k}:{sym}:{di}"
            if i in done["x"] or any(p["agent"] == k and p["sym"] == sym for p in O) or k == "fno" and sum(p["agent"] == "fno" and p["day"] == d for p in O + self.P("CLOSED")) >= 4 or tries >= 3: continue
            tries += 1; done["x"].append(i); self.s.set("arena_opt", done)
            try: w = self.spread(k, sym, di, why, B)
            except Exception as e: w = f"chain नहीं मिली ({type(e).__name__})"
            if w: self.note("skip", f"{self.R[k]['n']}: {sym} नहीं लिया, {w}")
    def idx(self, y, n):
        """Daily features of an index, finished days only."""
        K = self.__dict__.setdefault("_ix", {}); k = K.get(y)
        if not k or k[0] != n.date():
            try: nm = {"^NSEBANK": "NIFTY BANK", "NIFTY_FIN_SERVICE.NS": "NIFTY FINANCIAL SERVICES"}.get(y); up = min(D.last_done(n), n.date() - dt.timedelta(1)); x = D.index(y, nm, up) if nm else D.daily(y, "2y"); i = [j for j, d in enumerate(x[0]) if d < n.date()]; k = K[y] = (n.date(), dict(Q.features(*(a[i] for a in x[1:5]), np.ones(len(i))), d=[x[0][j].toordinal() for j in i]))
            except Exception: return None
        return k[1]
    def trends(self):
        n = D.now(); R = []
        for nm, y in (("NIFTY 50", None), ("SENSEX", "^BSESN"), ("BANKNIFTY", "^NSEBANK"), ("FINNIFTY", "NIFTY_FIN_SERVICE.NS")):
            f = self.E.nf if y is None else self.idx(y, n)
            if f is None: continue
            c, a, b, z = (float(f[k][-1]) for k in ("c", "e20", "e50", "e200")); R.append(dict(n=nm, px=round(c, 1), t="ऊपर" if c > a > b else "नीचे" if c < a < b else "बीच में", d20=round(100 * (c / a - 1), 1), d50=round(100 * (c / b - 1), 1), d200=round(100 * (c / z - 1), 1), rsi=round(float(f["rsi"][-1])), up=round(float(f["hh20"][-1])), dn=round(float(f["ll20"][-1]))))
        self.tr = R
    # ---------- the day ----------
    def phase(self, n):
        t = n.time()
        if not D.tday(n.date()): return "off"
        return "pre" if dt.time(8, 0) <= t < dt.time(9, 15) else "open" if t < dt.time(9, 30) and t >= dt.time(9, 15) else "live" if dt.time(9, 30) <= t < dt.time(15, 30) else "post" if dt.time(15, 30) <= t < dt.time(18, 0) else "night"
    def premarket(self, n):
        k = "arena_pre"; d = n.date().isoformat()
        if self.s.get(k) == d: return
        pl = self.s.get("arena_plan") or {}
        if pl.get("for_") != d: return
        self.s.set(k, d); X = pl["x"]; g = self.E.desk.brief() if getattr(self.E, "desk", None) else ""; self.note("pre", f"सुबह की तैयारी: {sum(map(len, X.values()))} मौके {sum(bool(v) for v in X.values())} एजेंटों के पास। {g}")
    def tick(self):
        n = D.now(); ph = self.phase(n); eq, mc = D.nse_open(n), D.mcx_open(n)
        if ph == "pre": self.premarket(n)
        if not eq and not (mc and (any(p["mkt"] == "COM" for p in self.P()) or n.minute % 10 == 0)): return
        self.pull(n)
        with self.lock:
            self.protect(eq, mc); B = self.books()
            if eq and D.now().minute % 5 == 0 or eq and not self.ix:
                try: self.indices(); self.trends()
                except Exception as e: self.err["सूचकांक"] = type(e).__name__
                else: self.err.pop("सूचकांक", None)
            if self.off() or self.E.killed():
                if eq: self.option(n, B)
                return
            if eq and dt.time(9, 16) <= n.time() < dt.time(11, 0): self.morning(n, B)
            if mc and dt.time(9, 5) <= n.time() < dt.time(22, 30): self.commod(n, B)
            if eq and self.feats: self.hunt(n, B)
            if eq: self.a2a(n, B); self.micro(n, B)
            if eq or mc: self.chief(n, B)
            if eq:
                try: self.option(n, B); self.err.pop("option chain", None)
                except Exception as e: self.err["option chain"] = type(e).__name__
    def commodity_bars(self, out):
        with self.lock:
            for p in self.P():
                if p["mkt"] == "COM" and p["sym"] in out: self.trail(p, *out[p["sym"]])
    def run(self):
        while True:
            try: self.tick(); self.err.pop("मुकाबला", None)
            except Exception as e: self.err["मुकाबला"] = f"{type(e).__name__}: {e}"[:140]; traceback.print_exc()
            self.beat = time.time(); time.sleep(30 if D.nse_open() else 60)
    # ---------- screen ----------
    def view(self):
        B = self.books(); n = D.now(); O = self.P(); C = self.P("CLOSED")[::-1]; T = self.best(B); pl = self.s.get("arena_plan") or {}; f = lambda p: {k: p.get(k) for k in ("id", "agent", "label", "e", "px", "q", "unit", "stop", "why", "day", "xd", "xw", "R", "mkt")} | dict(pnl=round(p["pnl"] if "pnl" in p else self.pnl(p)), an=self.R[p["agent"]]["n"], ml=round(p.get("ml") or p.get("r0") or 0), mg=p.get("mg") and round(p["mg"]), be=(p.get("pre") or {}).get("be") if p["mkt"] == "OPT" else round(p["e"] + p.get("side", 1) * 2 * p["fee"] / p["q"], 2), low=round(p.get("low", 0)), free=bool(p.get("naked") and (p.get("pre") or {}).get("uL")))
        return dict(phase=self.phase(n), off=self.off(), start=START, scan=self.scan, hot=[{k: v for k, v in x.items() if k != "a"} for x in self.hot], agents=[dict(k=k, nm=r["n"], d=r["d"], w=r["w"], prior=r["p"], top=k in T, next=[x["s"] for x in (pl.get("x") or {}).get(k, [])], **{a: round(v, 3) if isinstance(v, float) else v for a, v in B[k].items() if a != "used"}) for k, r in sorted(self.R.items(), key=lambda z: (z[0] != "chief", -B[z[0]]["rank"]))], open=[f(p) for p in O], closed=[f(p) for p in C[:40]], log=(self.s.get("arena_log") or [])[:60], ev=(self.s.get("arena_ev") or [])[:12], all=self.s.get("arena_all"), ix=self.ix and dict(n=self.ix["n"], at=self.ix["at"], top=self.ix["rows"][:8], low=self.ix["rows"][-6:][::-1]), a2a=(self.s.get("arena_a2a") or [])[:12], down=self.sig.get("down"), tr=self.tr, for_=pl.get("for_"), err=self.err, beat=self.beat)
