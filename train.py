"""The owner's control over the agents. His spoken or written orders become rules that every agent must pass before a new paper trade, and the agents practise under those rules on NSE's real past prices whenever the market is closed.
Real prices only: the practice uses NSE's own closing premiums of 2024-26 (train.npz) and the stored share prices; when the market is open the agents trade the live prices. A rule can only narrow the risk: 0.5% a trade stays the ceiling. Practice money is kept apart from the paper accounts."""
import datetime as dt, hashlib, json, os, re, threading, time, traceback
import numpy as np
import council as CO, data as D
HERE = os.path.dirname(os.path.abspath(__file__)); Z = {k: v for k, v in np.load(os.path.join(HERE, "train.npz")).items()}; DAYS = [str(x) for x in Z["D"]]; EV = json.load(open(os.path.join(HERE, "evid.json")))["opt"]
# brk is the owner's order of 25 Dec 2026: a trade ends when the structure behind it breaks. Judged near the close, one ATR past the level: closer stops lost more in the same retest (research/exit_2026-12-25).
OPTS = ("both", "fno", "opt"); KIND = dict(cb="CALL ख़रीद", pb="PUT ख़रीद", cs="CALL बिक्री", ps="PUT बिक्री", fb="फ्यूचर ख़रीद", fs="फ्यूचर बिक्री"); KINDS = {k + h: f"{n}, {'हेज के साथ' if h == 'h' else 'नेकेड'}" for k, n in KIND.items() for h in "hn"} | dict(ic="Iron Condor, दोनों तरफ़ हेज", ifl="Iron Butterfly, दोनों तरफ़ हेज", sdl="Straddle ख़रीद (CALL और PUT दोनों)", sgl="Strangle ख़रीद (CALL और PUT दोनों)"); BOTHWAY = ("ic", "ifl", "sdl", "sgl")
RISKY = ("csn", "psn", "fbn", "fsn")          # the loss has no fixed end: off until he turns them on, and never kept overnight without a hedge
BASE = dict(off=False, side=0, trial=False, max=2, t0=930, t1=1510, cut=100, brk=True, win=55, risk=.5, cap=5000, mkt=False) | {k: k not in RISKY for k in KINDS}
# 25 Dec 2026: compression, breakout, breakdown, reversal and retest, both directions, were run on NSE's real option premiums (July 2024 to 24 Dec 2026, about 280 F&O names) as hedged bought pairs of 1:2 and 1:1 and as hedged sales. Kept: a gain in each of three periods, 100 trades or more, and a gain in 2024, 2025 and 2026 with position limits.
BD, RT, FAKE = "ब्रेकडाउन, volume के साथ", "रीटेस्ट, नीचे", "रिवर्सल: नकली ब्रेकआउट"; FORM = ("buy", "itm", "sell", "condor"); WORD = dict(condor="Iron Condor, दोनों तरफ़ हेज", buy="PUT ख़रीद, 1:2", itm="PUT ख़रीद, 1:1", sell="CALL बिक्री, हेज के साथ")
REGN = {1: "ऊपर", 0: "साइडवेज़", -1: "नीचे"}; UPN = "NIFTY ऊपर के ट्रेंड में"
# in order of choice: setup, form, only while more than half of the F&O names are above their 50-day average, and the states of NIFTY in which it gained in the retest
# 26 Dec 2026: (BD, itm) was dropped. On the ten years 2016-26 it lost (PF 0.81); the two that stay made a little (PF 1.18 and 1.07), far less than in 2024-26 alone.
PLAN = [(BD, "sell", True, (1, 0, -1)), (RT, "itm", True, (1, 0))]
def regime(f, c=None):
    """1: NIFTY above its 20-day average and that above the 50-day one, -1: the other way round, 0: sideways."""
    if f is None: return None
    c = float(f["c"][-1]) if c is None else c; a, b = float(f["e20"][-1]), float(f["e50"][-1]); return 1 if c > a > b else -1 if c < a < b else 0
def box(f):
    """His words of 25 Dec 2026: compression has no candle limit; it is measured by time and by size. The longest run of days, back from today, that fits inside three usual daily moves, and the height of that box in usual moves. A slow steady climb or fall is not a rest."""
    if f is None or len(f["c"]) < 30: return None
    h, l, a = f["h"], f["l"], float(f["atr"][-1]); i = len(h) - 1; hi, lo = float(h[i]), float(l[i]); k = i
    while k > 0:
        x, y = max(hi, float(h[k - 1])), min(lo, float(l[k - 1]))
        if x - y > 3 * a: break
        hi, lo, k = x, y, k - 1
    n = i - k + 1; flat = abs(float(f["c"][i] - f["c"][k])) <= .6 * (hi - lo); r5 = float(np.max(h[-5:]) - np.min(l[-5:])) / a; return dict(days=n, hi=round(hi, 2), lo=round(lo, 2), size=round((hi - lo) / a, 1), on=n >= 12 and flat or r5 <= 1.6, by="समय" if n >= 12 and flat else "साइज़" if r5 <= 1.6 else None)
def kind(form, di): return "ic" if form == "condor" else ("cs" if di < 0 else "ps") + "h" if form == "sell" else ("cb" if di > 0 else "pb") + "h"
SETUPS = json.load(open(os.path.join(HERE, "evid.json")))["setups"]
WAS = dict(pnl=-24739, n=1064, win=35, dd=409624); KN = json.load(open(os.path.join(HERE, "evid.json")))["kinds"]; CALLS = dict(pnl=-564590, n=827, win=31, dd=804763)          # the old rules, and the CALL side alone, in the same retest
def grade(st, side, strong):
    """The app's older conditions: none passed the retest. b: lost, t: near zero, so only as a trial he allows."""
    v = EV.get(f"{st}|{side}|{'S' if strong else 'W'}"); return "b" if side == "CE" or not v or v["avg"] < -.1 else "t"
def setups(o, h, l, c, f):
    """[(setup, level)] on the last bar of the day, the same words as in the retest. f: features of these bars."""
    i = len(c) - 1; a = f["atr"][i]; lows = lambda j: float(np.min(l[j - 20:j])); highs = lambda j: float(np.max(h[j - 20:j])); pos = (c[i] - l[i]) / max(h[i] - l[i], 1e-9); S = []; LL, HH = lows(i), highs(i)
    if c[i] < LL and f["vr"][i] > 1.5 and pos < .3: S.append((BD, LL))
    if h[i] > HH and c[i] < HH and pos < .4 and c[i] < o[i]: S.append((FAKE, HH))
    for k in range(2, 11):
        L = lows(i - k)
        if c[i - k] < L and np.max(c[i - k:i]) < L + .3 * a and abs(h[i] - L) < .4 * a and c[i] < L and c[i] < o[i] and pos < .45: S.append((RT, L)); break
    return S
def leave(i, r):
    """How a stored trade ends under these rules: (result in risks, day, reason). Seen once a day, at the close."""
    a, b = Z["o"][i], Z["o"][i + 1]; top = 0; cut = r["cut"] / 100; g = 0.; rr = float(Z["rr"][i])
    for j in range(a, b):
        g = Z["g"][j] / 1000; top = max(top, g); w = "expiry से पहले बंद" if Z["left"][j] <= 1 else "नुकसान की सीमा" if cut < 1 and g < -cut else "लक्ष्य के पास" if g >= .85 * rr else "ऊपर से 40% फ़ायदा लौटा" if rr >= 1.5 and top > .6 and g < .6 * top else "setup टूटा" if r["brk"] and Z["lv"][j] < -10 else None
        if w: return g, int(Z["pd"][j]), w
    return g, int(Z["pd"][b - 1]), "डेटा यहीं तक"
def _grades():
    n = len(Z["d"]); ST = np.array([str(x) for x in Z["ST"]])[Z["st"]]; g = np.zeros(n, np.int8); w = np.zeros(n); pr = np.full(n, 9); K = {}; R = np.array([leave(i, BASE)[0] for i in range(n)])
    for st in set(ST):
        q = (ST == st) & (Z["kind"] == 0); g[q] = 1 if R[q].mean() > -.1 else 0; w[q] = 100 * (R[q] > 0).mean()
    for z, (st, form, strong, regs) in enumerate(PLAN):
        q = (ST == st) & (Z["kind"] == FORM.index(form)) & (Z["strong"] if strong else True) & np.isin(Z["REG"][Z["d"]], regs); g[q] = 2; pr[q] = z; v = R[q]; w[q] = round(100 * (v > 0).mean()); K[st, form] = dict(n=int(q.sum()), win=round(100 * float((v > 0).mean())), avg=round(float(v.mean()), 3), rr=round(float(np.median(Z["rr"][q])), 2), regs=list(regs), pf=round(float(v[v > 0].sum() / -v[v < 0].sum()), 2))
    return g, w, pr, K
G, WIN, PREF, PROOF = _grades()
IDX = {}
for _i, _d in enumerate(Z["d"]): IDX.setdefault(int(_d), []).append(_i)
def day_trades(d, r, open_, tie=None):
    """The option trades the agent takes on past day d. open_: {name: day it ends}. tie: the order in which names are looked at."""
    out = []; n = tr = 0
    if r["off"]: return out
    tie = TIE if tie is None else tie
    for i in sorted((i for i in IDX.get(d, []) if G[i] == 2 or G[i] == 1 and r["trial"]), key=lambda i: (-G[i], Z["kind"][i] == 3, tie[Z["s"][i]], PREF[i])):
        s, di = int(Z["s"][i]), int(Z["di"][i])
        if n >= r["max"] or len(open_) >= 12: break
        if s in open_ or di and r["mkt"] and bool(Z["up"][i]) != (di > 0) or r["side"] and di and di != r["side"] or not r[kind(FORM[Z["kind"][i]], di)] or Z["ml"][i] > r["cap"] or WIN[i] < r["win"] or WIN[i] <= 50 or Z["ml"][i] > 20000 * r["risk"] or G[i] == 1 and tr: continue
        n += 1; tr += int(G[i] == 1); g, e, w = leave(i, r); open_[s] = e; out.append((i, g, e, w))
    return out
TIE = np.random.default_rng(1).permutation(len(Z["S"]))
def run(r, orders=9):
    """The whole stored past under one set of rules, as the average of nine random orders of picking, so that one lucky order does not flatter it."""
    X = [_run(r, np.random.default_rng(s).permutation(len(Z["S"]))) for s in range(orders)]; Y = sorted({y for x in X for y in x["y"]}); m = lambda k: float(np.mean([x[k] for x in X]))
    return dict(n=round(m("n")), pnl=round(m("pnl")), win=round(m("win")), avg=round(m("avg"), 3), dd=round(m("dd")), y={y: round(float(np.mean([x["y"].get(y, 0) for x in X]))) for y in Y})
def _run(r, tie):
    op = {}; R = []
    for d in range(len(DAYS)):
        for s in [s for s, e in op.items() if e <= d]: del op[s]
        R += [(DAYS[d], g * float(Z["ml"][i]), g) for i, g, e, w in day_trades(d, r, op, tie)]
    if not R: return dict(n=0, pnl=0, win=0, avg=0, dd=0, y={})
    p = np.array([x[1] for x in R]); c = np.cumsum(p); y = {}
    for d, v, _ in R: y[d[:4]] = y.get(d[:4], 0) + v
    return dict(n=len(R), pnl=round(float(p.sum())), win=round(100 * float((p > 0).mean())), avg=round(float(np.mean([x[2] for x in R])), 3), dd=round(float((np.maximum.accumulate(np.r_[0, c]) - np.r_[0, c]).max())), y={k: round(v) for k, v in y.items()})
def label(i):
    a, b = Z["K"][i], Z["K2"][i]
    if Z["kind"][i] == 3: return f"{Z['S'][Z['s'][i]]} {b:g} PE + {a:g} CE बिक्री, हेज के साथ"
    up = Z["di"][i] > 0; sell = Z["kind"][i] == 2; t = ("PE" if up else "CE") if sell else ("CE" if up else "PE"); return f"{Z['S'][Z['s'][i]]} {a:g}/{b:g} {t} {'बिक्री' if sell else 'ख़रीद'}"
NAME = dict(off="रुका", side="तरफ़", cap="हेज के बाद अधिकतम नुकसान", trial="परीक्षण वाले सौदे", max="दिन में सौदे", t0="कब से", t1="कब तक", cut="काटने की सीमा", brk="ट्रेंड टूटते ही बाहर", win="कम से कम जीत", risk="एक सौदे का जोखिम", mkt="NIFTY की दिशा")
def say(f, v):
    if f in KINDS: return KINDS[f] + (" चालू" if v else " बंद")
    if f == "cap": return f"एक सौदे में अधिकतम नुकसान ₹{v:,}"
    hm = lambda x: f"{x // 100}:{x % 100:02d}"
    return dict(off="नए सौदे बंद" if v else "नए सौदे चालू", side={0: "ऊपर और नीचे, दोनों तरफ़ के सौदे", 1: "सिर्फ़ ऊपर वाले सौदे", -1: "सिर्फ़ नीचे वाले सौदे"}.get(v), trial="परीक्षण वाले सौदे " + ("चालू" if v else "बंद"), max=f"दिन में ज़्यादा से ज़्यादा {v} सौदे", t0=f"{hm(v) if f == 't0' else ''} से पहले नया सौदा नहीं", t1=f"{hm(v) if f == 't1' else ''} के बाद नया सौदा नहीं", cut=f"अधिकतम नुकसान का {v}% होते ही सौदा बंद" if v < 100 else "बीच में नहीं काटेगा; हेज से नुकसान पहले से बँधा है", brk="setup या ट्रेंड टूटते ही सौदा बंद" if v else "setup टूटने पर अलग से नहीं काटेगा", win=f"सिर्फ़ वे सौदे जिनका पुराना रिकॉर्ड {v}% या ज़्यादा जीत का है", risk=f"एक सौदे में जोखिम {v:g}%" if f == "risk" else "", mkt="सिर्फ़ NIFTY की दिशा के साथ वाले सौदे" if v else "शेयर की अपनी दिशा देखेगा, NIFTY की शर्त नहीं")[f]
def clean(f, v):
    """A value inside its allowed range, or None. No rule can go above the owner's 0.5% a trade."""
    try:
        if f in KINDS or f in ("off", "trial", "brk", "mkt"): return bool(v)
        v = float(v)
        if f == "side": return int(v) if v in (-1, 0, 1) else None
        if f == "risk": return round(v, 2) if .05 <= v <= .5 else None
        lo, hi = dict(cap=(1000, 5000), max=(0, 10), t0=(930, 1510), t1=(930, 1510), cut=(10, 100), win=(51, 90))[f]; return int(v) if lo <= v <= hi and (f not in ("t0", "t1") or v % 100 < 60) else None
    except (KeyError, TypeError, ValueError): return None
def both(ch):
    """buy and sell as one word: all bought pairs, or all option sales (switching on never switches on the unhedged ones)."""
    ch = dict(ch); b, s = ch.pop("buy", None), ch.pop("sell", None)
    if b is not None: ch |= {k: bool(b) for k in ("cbh", "cbn", "pbh", "pbn", "sdl", "sgl")}
    if s is not None: ch |= {k: bool(s) for k in ("csh", "psh", "ic", "ifl") + (() if s else ("csn", "psn"))}
    return ch
class Train:
    def __init__(self, E):
        self.E, self.s = E, E.s; R = self.s.get("train_rules") or {}
        if any({"buy", "sell"} & set(v) for v in R.values()): self.s.set("train_rules", {k: both(v) for k, v in R.items()})          # his earlier orders, in the words of the new switches
        self.lock = threading.RLock(); self.cache = {}; self.S = {}
        if not self.s.get("cap5000"):          # the owner's word of 26 Dec 2026: the largest loss in one trade goes from Rs 2,000 to Rs 5,000; the practice starts again under it
            R = self.s.get("train_rules") or {}; self.s.set("train_rules", {k: w for k, w in ((k, {f: x for f, x in v.items() if (f, x) != ("cap", 2000)}) for k, v in R.items()) if w}); self.s.set("train_run", None); self.s.set("cap5000", 1)
    # ---------- rules ----------
    def rules(self): return self.s.get("train_rules") or {}
    def rule(self, k): R = self.rules(); return {**BASE, **R.get("*", {}), **R.get(k, {})}
    def result(self, r):
        k = json.dumps(r, sort_keys=True)
        if k not in self.cache: self.cache = dict(list(self.cache.items())[-30:]); self.cache[k] = run(r)
        return self.cache[k]
    def put(self, who, ch, words):
        ch = both(ch)
        with self.lock:
            R = self.rules(); self.s.set("train_prev", R); new = {k: dict(v) for k, v in R.items()}
            for w in who:
                for f, v in ch.items():
                    if w == "*":
                        for o in new.values(): o.pop(f, None)
                    new.setdefault(w, {})[f] = v
            self.s.set("train_rules", {k: v for k, v in new.items() if v}); self.note(words, "; ".join(say(f, v) for f, v in ch.items()), who); self.restart()
    def note(self, t, w, who=("*",), ok=True): L = self.s.get("train_log") or []; self.s.set("train_log", ([dict(at=time.time(), t=t[:200], w=w[:300], who=list(who), ok=ok)] + L)[:80]); self.s.log("owner", f"एजेंट को आदेश: {t[:80]} → {w[:160]}")
    def may(self, k, mkt, side=1, own_word=False):
        """None when the owner's rules allow a new trade now, else the reason."""
        r = self.rule(k); n = D.now(); m = n.hour * 100 + n.minute; d = n.date().isoformat(); o = self.rules(); own = {**o.get("*", {}), **o.get(k, {})}
        if r["off"] and not own_word: return "आपने इस एजेंट को रोका है"
        w = None if own_word else self.unproven(k)
        if w and (not r["trial"] or self.low(k)): return w
        if mkt == "OPT" and not own_word and r["side"] and side and side != r["side"]: return "आपका नियम: " + say("side", r["side"])
        if mkt != "COM" and ("t0" in own and m < r["t0"] or "t1" in own and m > r["t1"]): return "आपके तय समय से बाहर"
        if not own_word and "max" in own and sum(p["agent"] == k and p["day"] == d for p in self.E.s.pos("ARENA", "OPEN") + self.E.s.pos("ARENA", "CLOSED")) >= r["max"]: return f"आपका नियम: दिन में {r['max']} सौदे"
    def unproven(self, k):
        """Why this agent may not trade on its own: no tested setup behind it, or a setup that lost in its test."""
        w = self.low(k)
        if w: return w
        if k in ("oi", "opt", "fno"): return "इस एजेंट के पास जाँचा हुआ setup नहीं है"
        if k.startswith("c_"): return None if self.E.cfg()["est_ok"] or any(self.E.Q.real(y) for y in self.E.comf) else "MCX का असली भाव नहीं मिलता"
        p = (self.E.arena.R.get(k) or {}).get("p"); return f"इसका setup जाँच में फ़ेल है (Profit Factor {p['pf']})" if p and p.get("pf") is not None and p["pf"] < 1.1 else None
    def low(self, k):
        """The owner's order of 25 Dec 2026: no trade whose tested chance of a gain is 50% or less, by any agent."""
        m = self.E.cfg()["pop"]; p = (self.E.arena.R.get(k) or {}).get("p")
        if not m or k == "both": return None          # its setups are weighed one by one
        if p and p.get("win") is not None: return f"पुराने रिकॉर्ड में सिर्फ़ {p['win']}% बार जीता, {m}% से ज़्यादा ज़रूरी" if p["win"] <= m else None
        return f"इसकी {m}% से ज़्यादा जीत साबित नहीं हुई"
    def scale(self, k): return self.rule(k)["risk"] / .5
    # ---------- his words ----------
    def who(self, t):
        from voice import norm
        R = self.E.arena.R; A = {"दोनों तरफ": ["both"], "मौका शिकारी": ["hunter"], "एफ एंड ओ": ["fno"], "एफएनओ": ["fno"], "f&o": ["fno"], "fno": ["fno"], "इंडेक्स ऑप्शन": ["opt"], "ऑप्शन वाले एजेंट": list(OPTS), "ऑप्शन एजेंट": list(OPTS), "कमोडिटी": [k for k in R if k.startswith("c_")], "मुख्य एजेंट": ["chief"], "a2a": ["a2a"], "ऑर्डर फ्लो": ["micro"], "सूक्ष्म टीम": ["micro"]}
        B = {norm(a): v for a, v in A.items()} | {norm(r["n"]): [k] for k, r in R.items() if len(norm(r["n"])) > 3}; hit = max((a for a in B if f" {a}" in f" {t}"), key=len, default=None)
        if not hit and " शिकारी " in f" {t} ": return ["hunter"], "शिकारी"
        return (B[hit], hit) if hit else (["*"], "")
    def hear(self, raw, force=False):
        """One order in his words. Returns the answer, or None when it is not about training the agents."""
        from voice import lakh, norm, numbers
        t = norm(raw); who, nm = self.who(t); u = f" {t.replace(nm, ' ', 1) if nm else t} "; u = re.sub(r"(कॉल|काल) (और|या) (पुट)( दोनों)?", " दोनोंसाइड ", u); X = {}; bad = []; rx = lambda p, z=None: re.search(norm2(p), z if z is not None else u)
        if rx("नियम (हटा|मिटा|रीसेट)|रीसेट|पहले जैसा"):
            with self.lock:
                R = self.rules(); self.s.set("train_prev", R); self.s.set("train_rules", {} if who == ["*"] else {k: v for k, v in R.items() if k not in who}); self.note(raw, "आपके नियम हटाए", who); self.restart()
            return dict(say=("सब एजेंटों" if who == ["*"] else self.names(who)) + " से आपके दिए नियम हटा दिए। अब वे शुरू वाले नियम पर चलेंगे।", go="control")
        for c in re.split(r" (?:और|फिर|लेकिन|पर|मगर) |[,।]", u):
            c = f" {c.strip()} "; no = bool(rx(r" (मत|ना|न|नहीं|नही|बंद|रोक|रोको|हटा|हटाओ) | रोक| बंद", c)); N = [v for v, _ in numbers(c.strip())]; half = bool(rx("आधा|आधी", c))
            K = self.kinds(c, rx, no)
            if K: X.update({k: not no for k in K}); continue
            if N and rx("नुकसान|घाटा|लॉस|loss|रिस्क|जोखिम", c) and max(N) >= 500:
                v = clean("cap", max(N)); X.update(cap=v) if v is not None else bad.append("एक सौदे में नुकसान ₹5,000 से ज़्यादा नहीं रख सकता, यह आपकी पक्की सीमा है"); continue
            if rx("परीक्षण|प्रयोग|एक्सपेरिमेंट|टेस्ट वाले", c): X["trial"] = not no; continue
            if rx("(मार्केट|बाजार|निफ्टी|nifty) (की|के|वाली)? ?(दिशा|साथ|तरफ|पीछे|खिलाफ|उल्टा|उल्टी|ट्रेंड|डायरेक्शन)", c): X["mkt"] = bool(rx("खिलाफ|उल्ट", c)) if no else not rx("शर्त हटा|बिना", c); continue
            if rx("जोखिम|रिस्क|risk", c) and (N or half):
                v = .25 if half else N[0]; X["risk"] = clean("risk", v)
                if X["risk"] is None: del X["risk"]; bad.append(f"जोखिम {v:g}% नहीं रख सकता, आपकी सीमा 0.5% है")
                continue
            if rx("बजे", c) and N:
                h = N[0]; h = h + 12 if h < 8 else h; m = 30 if rx("साढ", c) else 0; v = int(h) * 100 + (int(round(h % 1 * 100)) or m); f = "t0" if rx("पहले|से शुरू|के बाद ही", c) else "t1"; v = clean(f, v)
                if v is None: bad.append("समय 9:30 से 3:10 के बीच का बोलें")
                else: X[f] = v
                continue
            if rx("ट्रेंड|स्ट्रक्चर|structure|सेटअप|setup", c) and rx("टूट|बदल|पलट|break", c): X["brk"] = not no or bool(rx("काट|बाहर|निकल|बंद", c)) and not rx(" मत | नहीं ", c); continue
            if rx("नुकसान|घाटा|घाटे|लॉस|loss", c) and (rx("काट|बंद|निकल|बाहर|कट", c)):
                if rx("मत काट|मत बंद|मत निकल", c): X["cut"] = 100; continue
                v = clean("cut", N[0]) if N else 10
                if v is None: bad.append("काटने की सीमा 10% से 100% के बीच बोलें")
                else: X["cut"] = v
                continue
            if rx("जीत|संभावना|प्रोबेबिलिटी|probability|एक्यूरेसी", c) and N: v = clean("win", N[0]); X.update(win=v) if v is not None else bad.append("जीत 51% से 90% के बीच बोलें"); continue
            if N and rx("ट्रेड|सौदे|सौदा", c) and rx("दिन|रोज|से ज्यादा", c): v = clean("max", N[0]); X.update(max=v) if v is not None else bad.append("दिन में 0 से 10 सौदे तक बोलें"); continue
            if rx("दोनोंसाइड|दोनों साइड", c): X["side"] = 0; continue
            a = rx(r"कॉल|काल| ऊपर|call", c); b = rx(r"पुट| नीचे|put", c)
            if a and not b or b and not a: X["side"] = (1 if a else -1) * (-1 if no else 1); continue
            if N and rx("दिन|महीने|महीना|हफ्ते|सप्ताह", c) and rx("ट्रेनिंग|ट्रेंड|सिखा|सीख|अभ्यास|प्रैक्टिस|training", u): X["_days"] = int(N[0] * (30 if rx("महीन", c) else 7 if rx("हफ्त|सप्ताह", c) else 1)); continue
            if rx("महीने|महीना", c) and rx("ट्रेनिंग|ट्रेंड|सिखा|सीख|अभ्यास", u): X["_days"] = 30; continue
            if (nm or rx("एजेंट", u)) and rx(r"बंद|रोक|रुक|छुट्टी|stop", c): X["off"] = True; continue
            if (nm or rx("एजेंट", u)) and rx("चालू|शुरू|काम पर|start", c): X["off"] = False; continue
        if not X and not bad and not force: return None
        if not X:
            if bad: return dict(say="यह नियम नहीं लगाया: " + "; ".join(bad) + "।", go="control")
            self.note(raw, "लिख लिया, पर इसे नियम में नहीं बदल पाया", who, False); return dict(say="यह बात लिख ली है, पर इसे मैं नियम में नहीं बदल पाया, इसलिए एजेंट अभी इस पर नहीं चलेंगे। ऐसे बोलें: सिर्फ़ पुट के सौदे लो, दिन में 2 सौदे लो, या 1 बजे के बाद सौदा मत लो।", go="control")
        W = "सब एजेंट" if who == ["*"] else self.names(who); T = []; days = X.pop("_days", None)
        if days:
            days = max(1, min(days, 180)); n = D.now().date(); self.s.set("train_plan", dict(a=n.isoformat(), b=(n + dt.timedelta(days)).isoformat(), days=days, eq=self.total())); T.append(f"{days} दिन की ट्रेनिंग शुरू, {n + dt.timedelta(days):%d-%m-%Y} तक")
            if not X: self.note(raw, T[0], who)
        opt = who == ["*"] or any(k in OPTS for k in who); k = "both" if who == ["*"] or "both" in who else who[0]; old = self.rule(k)
        if X: self.put(who, X, raw)
        T += [say(f, v) for f, v in X.items()]; T = T if len(T) < 7 else T[:6] + [f"और {len(T) - 6} बदलाव"]; w = f"समझ गया। {W}: " + "; ".join(T) + "।" + (" यह नहीं लगाया: " + "; ".join(bad) + "।" if bad else ""); O = []
        if X and opt and set(X) - {"t0", "t1"}:
            a, b = self.result(old), self.result(self.rule(k)); f = lambda x: f"{'+' if x['pnl'] >= 0 else '−'}₹{lakh(x['pnl'])} ({x['n']} सौदे, जीत {x['win']}%)"; w += f" पुराने असली NSE भाव पर ढाई साल का नतीजा पहले {f(a)} था, इस नियम से {f(b)}।"
            if b["pnl"] < a["pnl"]: w += " यानी यह नियम पुराने डेटा पर कमाई घटाता है। रखना है या हटाना है, आप तय करें।"; O = [dict(t="यह नियम हटाओ", c="#trainundo"), dict(t="रहने दो", c="#no")]
        if {"t0", "t1"} & set(X): w += " समय वाले नियम की पुरानी जाँच नहीं हो सकती, क्योंकि पुराना डेटा दिन के बंद भाव का है।"
        return dict(say=w, opts=O, go="control")
    @staticmethod
    def kinds(c, rx, no):
        """Which of the sixteen kinds of trade he names in one clause."""
        if rx("कंडोर|कोंडोर|condor", c): return ["ic"]
        if rx("बटरफ्लाई|बटरफ्लाय|butterfly", c): return ["ifl"]
        if rx("स्ट्रैडल|स्ट्रेडल|straddle", c): return ["sdl"]
        if rx("स्ट्रैंगल|स्ट्रेंगल|strangle", c): return ["sgl"]
        nk = rx("नेकेड|नेक्ड|नैकेड|नेकड|naked|बिना हेज", c); hd = rx("हेज|hedge", c) and not nk; f = rx("फ्यूचर|फ्युचर|future", c); s = rx("सेलिंग|selling|राइटिंग|writing|बेच|बिक्री|सेल |शॉर्ट", c); b = rx("बाइंग|बाईंग|buying|खरीद|बाय ", c)
        if not (f or nk or s or b): return []
        a, p = rx("कॉल|काल|call", c), rx("पुट|put", c); I = ["f"] if f else [k for k, on in (("c", a or not p), ("p", p or not a)) if on]; D_ = [k for k, on in (("b", b or not s), ("s", s or not b)) if on]; H = ["n"] if nk else ["h"] if hd else ["h", "n"]; K = [i + d + h for i in I for d in D_ for h in H]
        if not nk and not no: K = [k for k in K if k not in RISKY]          # an unhedged sale is switched on only when he says so
        return K + (["ic"] if not f and s and not a and not p and not nk else [])
    def names(self, who): return ", ".join(self.E.arena.R[k]["n"] for k in who[:3])
    def regime(self): q = self.E.both.quote("NIFTY"); return regime(self.E.nf, q["p"] if q else None)
    def undo(self):
        with self.lock: R = self.s.get("train_prev"); self.s.set("train_rules", R or {}); self.note("वापस लो", "पिछला नियम हटाया, उससे पहले वाले नियम वापस"); self.restart()
        return "पिछला बदलाव हटा दिया। एजेंट उससे पहले वाले नियम पर हैं।"
    # ---------- practice on the past ----------
    def total(self): A = self.E.arena; return round(sum(p["pnl"] if "pnl" in p else A.pnl(p) for p in A.P() + A.P("CLOSED")))
    def restart(self): self.s.set("train_run", None)
    def step(self):
        """One past day for every agent, in the order it happened. Nothing after that day is used for the entry."""
        with self.lock:
            st = self.s.get("train_run") or dict(i=0, pas=(self.s.get("train_pas") or 0) + 1, eq=0., n=0, w=0, op={}, ag={}, st={}, T=[], c=[0], at=time.time())
            d = st["i"]
            if d >= len(DAYS):
                H = self.s.get("train_hist") or []; self.s.set("train_hist", ([dict(p=st["pas"], n=st["n"], w=st["w"], pnl=round(st["eq"]), at=time.time())] + H)[:12]); self.s.set("train_pas", st["pas"]); self.s.set("train_run", None); return
            op = {int(k): v for k, v in st["op"].items() if v > d}; r = self.rule("both"); A = self.E.arena
            def add(k, lab, pnl, w):
                st["eq"] += pnl; st["n"] += 1; st["w"] += int(pnl > 0); a = st["ag"].setdefault(k, [0, 0, 0.]); a[0] += 1; a[1] += int(pnl > 0); a[2] = round(a[2] + pnl); st["T"] = ([dict(d=DAYS[d], k=k, n=lab, p=round(pnl), w=w)] + st["T"])[:40]
            for i, g, e, w in day_trades(d, r, op):
                x = f"{Z['ST'][Z['st'][i]]}|{WORD[FORM[Z['kind'][i]]] if Z['di'][i] <= 0 else 'CALL ख़रीद, 1:2'}"; z = st["st"].setdefault(x, [0, 0, 0.]); p = g * float(Z["ml"][i]); z[0] += 1; z[1] += int(p > 0); z[2] = round(z[2] + p); add("both", label(i), p, f"{DAYS[e][8:]}-{DAYS[e][5:7]}: {w}")
            cnt = {}
            for k, sym, R in (getattr(A, "Td", None) or {}).get(DAYS[d], []):
                z = self.rule(k); own = {**self.rules().get("*", {}), **self.rules().get(k, {})}
                if z["off"] or self.low(k) or "max" in own and cnt.get(k, 0) >= z["max"]: continue
                cnt[k] = cnt.get(k, 0) + 1; add(k, sym, R * 20000 * z["risk"], f"{R:+.1f}R")
            st["op"] = op; st["i"] = d + 1; st["c"] = (st["c"] + [round(st["eq"])])[-700:]; self.s.set("train_run", st)
    def loop(self):
        time.sleep(45)
        while True:
            try:
                n = D.now()
                if not D.nse_open(n) and not self.s.get("train_off"): self.step()
                self.E.err.pop("ट्रेनिंग", None)
            except Exception as e: self.E.err["ट्रेनिंग"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            time.sleep(15)
    def health(self): st = self.s.get("train_run") or {}; O = self.s.pos("ARENA", "OPEN"); return dict(day=st.get("i"), n=st.get("n"), pas=st.get("pas"), open=len(O), closing=sum(bool(p.get("flag")) for p in O))
    def view(self):
        E = self.E; A = E.arena; R = self.rules(); st = self.s.get("train_run") or {}; P = self.s.get("train_plan"); n = D.now(); B = A.books(); r = self.rule("both"); i = st.get("i", 0); T = self.total()
        if P: P = {**P, "day": min(P["days"], (n.date() - dt.date.fromisoformat(P["a"])).days + 1), "over": n.date().isoformat() > P["b"], "gain": T - P["eq"]}
        return dict(ten=E.ten.view(), trio=E.trio.view(), wave=E.wave.view(), momo=E.momo.view(), omom=E.omom.view(), dec=E.dec.view(), dec5=E.dec5.view(), hunt=E.hunt.view(), plays=E.plays.view(), school=E.school.view(), team=CO.view(E), open=D.nse_open(n), off=A.off(), toff=bool(self.s.get("train_off")), base=BASE, all={**BASE, **R.get("*", {})}, name=NAME, own=R, ag=[dict(k=k, n=x["n"], d=x["d"], w=x["w"], opt=k in OPTS, off=self.rule(k)["off"], no=self.low(k) or (None if self.rule(k)["trial"] else self.unproven(k)), proof=(x["p"] and dict(n=x["p"]["n"], win=x["p"]["win"], pf=x["p"]["pf"])), rules=[say(f, v) for f, v in R.get(k, {}).items()], open=B[k]["open"], cl=B[k]["n"], pnl=round(B[k]["eq"] - 2e6), tr=(st.get("ag") or {}).get(k)) for k, x in A.R.items()], log=self.s.get("train_log") or [], plan=P, total=T, now=self.result(r), was=WAS, calls=CALLS, setups=SETUPS, names=sorted((A.fo.get("L") or {})), kinds=KN, kn=KINDS, reg=(lambda g: None if g is None else REGN[g])(self.regime()), caps=[dict(c=c, **self.result({**r, "cap": c})) for c in (2000, 5000, 10000)], shield=E.shield.tools(), kill=self.s.get("kill_syms") or [], proof=[dict(st=k[0], w=WORD[k[1]], **v) for k, v in PROOF.items()], a=DAYS[0], b=DAYS[-1], run=dict(d=DAYS[min(i, len(DAYS) - 1)], i=i, of=len(DAYS), pas=st.get("pas", (self.s.get("train_pas") or 0) + 1), eq=round(st.get("eq", 0)), n=st.get("n", 0), w=st.get("w", 0), T=(st.get("T") or [])[:15], c=(st.get("c") or [0])[::max(1, len(st.get("c") or [0]) // 120)], st=sorted(([k, *v] for k, v in (st.get("st") or {}).items()), key=lambda x: -x[3])), hist=self.s.get("train_hist") or [])
def norm2(p):
    """The words of a pattern in the same spelling as the heard text."""
    from voice import norm
    return re.sub(r"[ऀ-ॿ]+", lambda m: norm(m.group()) or m.group(), p)
