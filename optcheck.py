"""What must be known before an option trade (27 Dec 2026, on the owner's order: research it first, put it into the app, train the agents on it). Fourteen tools, each finds its own fact and says yes, no or nothing. The facts come from NSE's closing file of all options (volatility at the money, open interest, volume, PUT-CALL balance, max pain), a year of them kept for every name, and from the live chain when a trade is laid out.
What the agents learned: 11,340 hedged option trades of the app at NSE's real premiums, July 2024 to December 2026 (research/regime_2026-12-27/opa.py, opr.py, optcheck.json). A PUT spread gained in all three stretches only when the premium was not dear in its own year, PUTs did not outweigh CALLs, and the strikes were busy; a CALL spread only when the premium was dear in its own year. Hedged selling gained in none. All three stretches were looked at before the rule was written, so expect less.
Agents must pass it; the owner is told and decides. Nothing here can send an order."""
import csv, datetime as dt, io, json, math, os, threading, time, zipfile
import numpy as np
import data as D, opt as OP, regime as G
HERE = os.path.dirname(os.path.abspath(__file__)); EV = json.load(open(os.path.join(HERE, "optcheck.json")))
TOOLS = dict(rg="शेयर की हालत एजेंट", iv="IV एजेंट", rv="IV बनाम असली चाल एजेंट", oi="Liquidity एजेंट", gap="Bid-Ask एजेंट", dte="समय एजेंट", em="Expected Move एजेंट", gk="Greeks एजेंट", pcr="PUT-CALL एजेंट", wall="OI की दीवार एजेंट", ev="नतीजे और घटना एजेंट", ban="F&O रोक एजेंट", dl="Delivery एजेंट", ml="नुकसान-फ़ायदा एजेंट")
WHAT = dict(rg="ट्रेंड और उतार-चढ़ाव", iv="premium अपने साल में महँगा या सस्ता", rv="premium में जितनी चाल गिनी गई है, शेयर उतना चलता है क्या", oi="इसमें ख़रीदार और बेचने वाले काफ़ी हैं क्या", gap="लेने और बेचने के भाव का फ़र्क", dte="expiry कितनी दूर, रोज़ कितना घटेगा", em="बाज़ार कितनी चाल मान रहा है, break-even कहाँ है", gk="Delta, Gamma, Theta, Vega", pcr="PUT और CALL का OI", wall="सबसे बड़ा CALL और PUT OI, Max Pain", ev="expiry से पहले कंपनी के नतीजे", ban="NSE ने नए सौदे रोके हैं क्या", dl="expiry पर शेयर देने-लेने का झंझट", ml="ज़्यादा से ज़्यादा नुकसान, फ़ायदा, जीत की संभावना")
IVPUT, IVCALL, PCRMAX, LOTS = .6, .8, 1.1, 1000
def skew(C, S, T):
    """Volatility of the PUT 5% below less that of the CALL 5% above, from traded strikes only; None when one of them is not there."""
    R = []
    for cp, k0 in ((-1, .95), (1, 1.05)):
        K = [k for (k, q), z in C.items() if q == cp and z[2] > 0 and abs(k / S - k0) < .015]; k = min(K, key=lambda k: abs(k / S - k0), default=None); v = k and OP.iv(C[k, cp][0], S, k, T, cp)
        if not v: return None
        R.append(v)
    return round(float(R[0] - R[1]), 4)
def facts(rows, d):
    """{name: facts} from NSE's closing file of day d (its rows as dictionaries): volatility from the nearest expiry five days or more away, the rest from the first one eight days or more away, as in the study."""
    B, FU = {}, {}
    for x in rows:
        if x["OptnTp"] in ("CE", "PE"): B.setdefault(x["TckrSymb"], {}).setdefault(x["XpryDt"], []).append(x)
        elif x.get("FinInstrmTp") in ("STF", "IDF"): FU.setdefault(x["TckrSymb"], []).append((x["XpryDt"], float(x["ClsPric"] or 0)))
    R = {}; iv0 = {}
    for s, E in B.items():
        for e in sorted(E):
            n = (dt.date.fromisoformat(e) - d).days
            if n < 5: continue
            q = E[e]; S = float(q[0]["UndrlygPric"] or 0); C = {(float(x["StrkPric"]), 1 if x["OptnTp"] == "CE" else -1): (float(x["ClsPric"]), float(x["OpnIntrst"]), float(x["TtlTradgVol"])) for x in q}; K = sorted({k for k, cp in C if C[k, cp][2] > 0 and C.get((k, -cp), (0, 0, 0))[2] > 0}, key=lambda k: abs(k - S))
            if S <= 0 or not K or abs(K[0] / S - 1) > .03: continue
            a = K[0]; v = [y for y in (OP.iv(C[a, cp][0], S, a, n / 365, cp) for cp in (1, -1)) if y]
            if not v: continue
            iv0.setdefault(s, float(np.mean(v)))
            if n < 8 and e != max(E): continue          # volatility from the nearest, the rest from the expiry the agents trade
            lot = float(q[0]["NewBrdLotQty"] or 1); ks = np.array(sorted({k for k, _ in C})); ce, pe = (np.array([C.get((k, cp), (0, 0, 0))[1] for k in ks]) for cp in (1, -1)); near = [z for (k, _), z in C.items() if abs(k / S - 1) < .05]
            R[s] = dict(e=e, n=n, S=S, iv=iv0[s], sd=C[a, 1][0] + C[a, -1][0], oi=sum(z[1] for z in near) / lot, vol=sum(z[2] for z in near), pcr=float(pe.sum() / max(ce.sum(), 1)), pain=float(ks[np.argmin([(ce * np.maximum(0, z - ks)).sum() + (pe * np.maximum(0, ks - z)).sum() for z in ks])]), cw=float(ks[ce.argmax()]), pw=float(ks[pe.argmax()]), lot=lot, co=float(ce.sum()), po=float(pe.sum()), sk=skew(C, S, n / 365), bs=round(100 * (min(FU[s])[1] / S - 1), 2) if FU.get(s) and min(FU[s])[1] > 0 else None); break
    return R
class Check:
    def __init__(self, E, folder):
        self.E = E; self.f = os.path.join(folder, "ivh.npz"); self.lock = threading.RLock(); self.err = None; self.ban = (0, None); self.c = {}; z = None
        for p in (self.f, os.path.join(HERE, "ivh.npz")):
            try: q = np.load(p); q = (list(map(str, q["s"])), list(map(str, q["d"])), q["v"].astype(np.float32))
            except Exception: continue
            if z is None or q[1][-1] > z[1][-1]: z = q
        if z is None: z = ([], [(D.last_done() - dt.timedelta(25)).isoformat()], np.zeros((0, 1), np.float32))          # no year of volatility: the app still starts, the ranks stay unknown until it is there
        self.N, self.D, self.V = z; self.F = E.s.get("opt_eod") or {}
    # ---------- the evening file ----------
    def add(self, d, R):
        with self.lock:
            new = [s for s in R if s not in self.N]; V = np.vstack([self.V, np.zeros((len(new), self.V.shape[1]), np.float32)]) if new else self.V; N = self.N + new; v = np.array([R[s]["iv"] if s in R else 0 for s in N], np.float32)[:, None]; self.N, self.D, self.V = N, (self.D + [d.isoformat()])[-260:], np.hstack([V, v])[:, -260:]; self.F = dict(day=d.isoformat(), R=R); self.E.s.set("opt_eod", self.F); np.savez_compressed(self.f + ".tmp.npz", s=np.array(self.N), d=np.array(self.D), v=self.V.astype(np.float16)); os.replace(self.f + ".tmp.npz", self.f); self.c = {}
    def night(self):
        """Every closing file since the last one is read, at most fifteen."""
        last = D.last_done(); d = dt.date.fromisoformat(self.D[-1]); L = []
        if (self.F.get("day") != self.D[-1] or "co" not in next(iter((self.F.get("R") or {}).values()), {})) and d <= last: L.append(d)          # the year of volatility is there, the day's other facts are not yet
        while (d := D.next_day(d)) <= last: L.append(d)
        for d in L[-15:]:
            r = D.bhav(d, "FO")
            if r is None: continue
            R = facts(r, d); del r
            if len(R) < 50: continue
            if d.isoformat() == self.D[-1]: self.F = dict(day=d.isoformat(), R=R); self.E.s.set("opt_eod", self.F)
            else: self.add(d, R)
    def run(self):
        while True:
            try: self.night(); self.err = None
            except Exception as e: self.err = f"{type(e).__name__}: {e}"[:120]
            time.sleep(1800)
    def health(self): return dict(day=self.F.get("day"), names=len(self.F.get("R") or {}), days=len(self.D), err=self.err)
    # ---------- the facts of one name ----------
    def rank(self, s, v=None):
        """Part of the past year's days on which this name's premium was cheaper than now, or None with fewer than 60 days."""
        if s not in self.N: return None
        x = self.V[self.N.index(s)]; x = x[x > 0]; v = v or (x[-1] if len(x) else 0); return float((x < v).mean()) if len(x) >= 60 else None
    def banned(self):
        t, L = self.ban
        if time.time() - t > (3600 if L is not None else 300):
            try: r = D.requests.get("https://nsearchives.nseindia.com/content/fo/fo_secban.csv", headers=D.H, timeout=15); r.raise_for_status(); L = [x[1].strip() for x in csv.reader(io.StringIO(r.text)) if len(x) > 1]
            except Exception: L = None
            self.ban = (time.time(), L)
        return L
    def state(self, s):
        x = self.E.room.read(s) if getattr(self.E, "room", None) else None; return x and x.get("rg")
    def rule(self, f, r, d, sell):
        """The learned part alone: (True, False or None when it was not learned, words)."""
        if r is None: return None, "साल भर का IV इस नाम का नहीं मिला"
        if sell: return None, "हेज वाली बिक्री किसी दौर में नहीं कमा पाई, इसलिए इस पर सीखा हुआ नियम नहीं"
        if d < 0:
            B = [w for ok, w in ((r <= IVPUT, f"premium अपने साल के 100 में {100 * r:.0f} दिनों से महँगा है"), (f["pcr"] <= PCRMAX, f"PUT का OI CALL से ज़्यादा है ({f['pcr']:.2f})"), (f["oi"] >= LOTS, f"आसपास के strike में सिर्फ़ {f['oi']:,.0f} लॉट हैं")) if not ok]; return not B, "; ".join(B) or "premium महँगा नहीं, PUT की भीड़ नहीं, और liquidity ठीक है"
        return r > IVCALL, f"premium अपने साल के 100 में {100 * r:.0f} दिनों से महँगा है; " + ("CALL ख़रीद इसी हालत में कमाई" if r > IVCALL else f"CALL ख़रीद जाँच में {100 * IVCALL:.0f} से ऊपर ही कमाई, इससे नीचे हारी")
    def report(self, s, d, legs=None, C=None, S=None, e=None, a=None, sell=False, k=None):
        """All fourteen facts for a trade on side d (1 rises, -1 falls, 0 both). legs [(quantity, 1 call / -1 put, strike)] with the live chain C, or None to look at the name alone. None when the name has no option facts."""
        f = (self.F.get("R") or {}).get(s)
        if not f: return None
        x = self.state(s); L = []; S = S or f["S"]; e = e.isoformat() if hasattr(e, "isoformat") else e or f["e"]; n = max((dt.date.fromisoformat(e) - D.now().date()).days, 0); T = max(n, .5) / 365; v = f["iv"]; idx = s in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"); r = self.rank(s); two = d == 0; A = lambda k, w, y=0, hard=False: L.append(dict(k=k, n=TOOLS[k], j=WHAT[k], w=w, v=int(y), hard=bool(hard)))
        if C:
            K = [q for q, cp in C if q and cp == 1 and C.get((q, -1))]
            if K:
                at = min(K, key=lambda q: abs(q - S)); z = [OP.iv((C[at, cp]["bid"] + C[at, cp]["ask"]) / 2, S, at, OP.years(dt.date.fromisoformat(e)), cp) for cp in (1, -1) if C[at, cp]["bid"] and C[at, cp]["ask"]]; z = [q for q in z if q]; v = sum(z) / len(z) if z else v
        ok, why = self.rule(f, r, d, sell) if not two else (None, "दोनों तरफ़ वाले सौदे पर सीखा हुआ नियम नहीं")
        A("rg", f"{G.name(x)}; ताक़त 100 में {x['ts']:.0f}" if x else "शेयर का चार्ट नहीं पढ़ा जा सका", 0 if not x or two else x["st"] * d)
        A("iv", f"IV {100 * v:.0f}%" + (f"; कल का IV अपने साल के 100 में {100 * r:.0f} दिनों से महँगा" if r is not None else "; साल भर का IV नहीं"), 0 if r is None or two or sell else (1 if r <= IVPUT else -1) if d < 0 else (1 if r > IVCALL else -1))
        q = 100 * v / x["rv"] if x and x["rv"] else None; A("rv", f"premium {100 * v:.0f}% चाल मानकर बना है, शेयर 20 दिन से {x['rv']:.0f}% की रफ़्तार से चल रहा है: " + ("premium सस्ता" if q < .85 else "premium महँगा" if q > 1.2 else "बराबर") if q else "तुलना नहीं हो सकी", 0 if q is None or two else (1 if q < .7 else 0) if not sell else 0)
        A("oi", f"ATM के 5% के अंदर {f['oi']:,.0f} लॉट OI, {f['vol']:,.0f} सौदे", 1 if f["oi"] >= 3000 else 0 if f["oi"] >= LOTS else -1)
        g = None
        if legs and C:
            Z = [(q, cp, K, C.get((K, cp))) for q, cp, K in legs if cp]; P = [z["ask"] if q > 0 else z["bid"] for q, cp, K, z in Z if z]; w = [z["ask"] - z["bid"] for *_, z in Z if z]; big = max((z["ask"] / max(z["bid"], .05) - 1 for *_, z in Z if z), default=9); A("gap", f"सब हिस्सों में मिलाकर ₹{sum(w):,.2f}, सबसे चौड़ा {100 * big:.0f}%", 1 if big < .05 else 0 if big < .25 else -1, big > .43); g = {}
            for q, cp, K in legs:
                if cp:
                    for a_, b_ in OP.greeks(S, K, T, max(v, .05), cp).items(): g[a_] = g.get(a_, 0) + q * b_
        else: A("gap", "सौदा बनाते समय live भाव से देखा जाएगा")
        A("dte", f"expiry {n} दिन दूर ({dt.date.fromisoformat(e):%d-%m-%Y})" + (f"; रोज़ एक यूनिट पर करीब ₹{g['theta']:+,.2f}" if g else ""), 0 if n >= 7 else -1, n < 3 and not idx)
        m = S * v * T ** .5; be = (a or {}).get("be") or []; far = min((abs(b - S) for b in be), default=None); A("em", f"expiry तक बाज़ार ±₹{m:,.0f} ({100 * m / S:.1f}%) की चाल मान रहा है; ATM CALL+PUT ₹{f['sd']:,.0f}" + (f"; break-even ₹{', ₹'.join(f'{b:,.0f}' for b in be)}, {far / m:.1f} गुना दूर" if far is not None and m else ""), 0 if far is None or not m else 1 if far < .5 * m else -1 if far > m else 0)
        A("gk", f"Delta {g['delta']:+.2f}, Gamma {g['gamma']:+.5f}, Theta {g['theta']:+.2f}, Vega {g['vega']:+.2f} (एक यूनिट)" if g else "सौदा बनाते समय निकलेंगे", 0 if not g or two else 1 if g["delta"] * d > .1 else -1 if g["delta"] * d < 0 else 0)
        A("pcr", f"PUT का OI CALL का {f['pcr']:.2f} गुना", 0 if two else -1 if d < 0 and f["pcr"] > PCRMAX else 1 if d < 0 and f["pcr"] <= .6 else 0); A("wall", f"सबसे बड़ा CALL OI ₹{f['cw']:,g} (ऊपर की रुकावट), PUT OI ₹{f['pw']:,g} (नीचे का सहारा), Max Pain ₹{f['pain']:,g}. जाँच में इनसे फ़र्क साबित नहीं हुआ, इसलिए सिर्फ़ जानकारी")
        ev = next((q for q in (self.E.ev or {}).get(s, []) if D.now().date() <= q[0] <= dt.date.fromisoformat(e) and ("result" in q[1].lower() or "financial" in q[1].lower())), None) if not idx else None; A("ev", f"{ev[0]:%d-%m-%Y} को नतीजे हैं: उसके बाद IV गिरता है, सही दिशा में भी नुकसान हो सकता है" if ev else "expiry से पहले नतीजों की कोई तारीख़ नहीं मिली" if not idx else "index है, कंपनी के नतीजे नहीं", -1 if ev and not sell else 0, bool(ev) and (ev[0] - D.now().date()).days <= 2)
        b = self.banned() if not idx else []; A("ban", "NSE की रोक सूची में है, नया सौदा नहीं ले सकते" if b and s in b else "रोक सूची नहीं मिली, broker पर देख लें" if b is None else "रोक नहीं है", -1 if b and s in b else 0, bool(b) and s in b)
        A("dl", "index का हिसाब नकद में होता है" if idx else "शेयर का option है: expiry तक रखा तो पूरे शेयर देने या लेने पड़ सकते हैं। ऐप उससे पहले निकलता है", 0)
        A("ml", "सौदा बनाते समय निकलेगा" if not a else ("नुकसान की पक्की सीमा नहीं" if a.get("uL") else f"नुकसान ₹{a['ml'] or 0:,} तक") + f", फ़ायदा {'असीमित' if a.get('uG') else '₹' + format(a.get('mg') or 0, ',')}, जीत की संभावना {a.get('pop')}%", 0 if not a else -1 if a.get("uL") else 1 if a.get("uG") or (a.get("mg") or 0) >= 2 * (a.get("ml") or 1) else 0)
        H = [z["n"] + ": " + z["w"] for z in L if z["hard"]]; go = not H and ok is not False; return dict(s=s, d=d, ok=go, rule=ok, why="; ".join(H) or why, f=sum(z["v"] > 0 for z in L), g=sum(z["v"] < 0 for z in L), L=L, day=self.F.get("day"), sell=sell)
    def why(self, s, d, legs=None, C=None, S=None, e=None, a=None, sell=False):
        """The door for the agents: None is yes. (reason, report)."""
        r = self.report(s, d, legs, C, S, e, a, sell)
        if r is None: return ("option की पूरी जानकारी (IV, OI) अभी नहीं आई; उसके बिना सौदा नहीं" if s not in ("SENSEX", "BANKEX") else None), None          # BSE gives no such free file
        return (None if r["ok"] else "option की जाँच ने ना कहा: " + r["why"]), r
    def small(self, r): return r and dict(ok=r["ok"], why=r["why"], f=r["f"], g=r["g"], L=[[z["n"], z["w"], z["v"]] for z in r["L"]])
    def view(self, s): return dict(s=s, r={str(d): self.report(s, d) for d in (1, -1)}, ev=EV, day=self.F.get("day"), n=len(self.F.get("R") or {}), err=self.err)
