"""Sixteen markets in rupees. From the ChatGPT chat the owner shared on 26 Dec 2026 (GitHub PR 123, "Portfolio Engine Phase 1").
corrlab.py already had Pearson, Spearman, rolling windows, DCC, Ledoit-Wolf, minimum variance and the hedge ratio, so those are used from there; the book of open trades is pfguard.py. New here: a permanent daily store with the source of every price, all sixteen markets turned into rupees before a move is taken, the owner's own CSV, EWMA covariance and the ten-year test of the split.
Moves are taken only between days on which all markets, and the currencies they need, have their own real price (dates.py).
Same contract as intel.py: real data or a plain wait, never an order. The split is shown, not traded."""
import csv, datetime as dt, io, json, math, os, sqlite3, threading, time
import numpy as np
import data as D, dates as DT, corrlab as K
# name: Yahoo symbol, Hindi name, currency, can money be put in it
REG = {"NIFTY": ("^NSEI", "NIFTY", "INR", 1), "BANKNIFTY": ("^NSEBANK", "BANKNIFTY", "INR", 1), "FINNIFTY": ("NIFTY_FIN_SERVICE.NS", "FINNIFTY", "INR", 1), "SENSEX": ("^BSESN", "SENSEX", "INR", 1),
    "GOLD": ("GC=F", "सोना", "USD", 1), "SILVER": ("SI=F", "चाँदी", "USD", 1), "CRUDEOIL": ("CL=F", "कच्चा तेल", "USD", 1), "USDINR": ("INR=X", "डॉलर", "INR", 1),
    "SPX": ("^GSPC", "S&P 500", "USD", 1), "NASDAQ100": ("^NDX", "NASDAQ 100", "USD", 1), "DJI": ("^DJI", "Dow Jones", "USD", 1), "DAX": ("^GDAXI", "DAX (जर्मनी)", "EUR", 1), "FTSE100": ("^FTSE", "FTSE 100 (लंदन)", "GBP", 1),
    "NIKKEI225": ("^N225", "Nikkei (जापान)", "JPY", 1), "HANGSENG": ("^HSI", "Hang Seng", "HKD", 1), "VIX": ("^VIX", "VIX (डर)", "USD", 0)}
FX = dict(USD="INR=X", EUR="EURINR=X", GBP="GBPINR=X", JPY="JPYINR=X", HKD="HKDINR=X"); CAP, MIN, WIN = .2, 60, (5, 20, 60, 120, 250)
try: REC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "multi.json")))
except Exception: REC = {}
def wait(s): import intel as I; return I.Wait(s)
class Bars:
    """Daily closes that stay on the server: day, name, close, currency, source. The owner's CSV and the free source are never mixed inside one series, because the step between them would look like a move of the market."""
    def __init__(self, folder):
        self.l = threading.RLock(); self.d = sqlite3.connect(os.path.join(folder, "bars16.db"), check_same_thread=False); self.d.executescript("CREATE TABLE IF NOT EXISTS bars(day TEXT,sym TEXT,src TEXT,close REAL NOT NULL CHECK(close>0),cur TEXT NOT NULL,PRIMARY KEY(sym,src,day)); CREATE TABLE IF NOT EXISTS got(sym TEXT PRIMARY KEY,at REAL)"); self.d.commit()
    def put(self, R):
        with self.l, self.d: self.d.executemany("INSERT INTO bars(day,sym,src,close,cur) VALUES(?,?,?,?,?) ON CONFLICT(sym,src,day) DO UPDATE SET close=excluded.close,cur=excluded.cur", R)
        return len(R)
    def replace(self, R):
        """A new file takes the place of the older one for every name in it."""
        with self.l, self.d: self.d.executemany("DELETE FROM bars WHERE src='CSV' AND sym=?", [(s,) for s in {r[1] for r in R}]); return self.put(R)
    def drop(self):
        with self.l, self.d: return self.d.execute("DELETE FROM bars WHERE src='CSV'").rowcount
    def read(self, s):
        """{day: close}, the source used and its currency: his CSV once it covers a year and is not old, else Yahoo."""
        with self.l: L = self.d.execute("SELECT src,day,close,cur FROM bars WHERE sym=? ORDER BY day", (s,)).fetchall()
        P, C = {}, {}
        for a, b, c, u in L: P.setdefault(a, {})[DT.num(b)] = c; C[a] = u
        k = "CSV" if len(P.get("CSV", ())) >= 260 and max(P["CSV"]) >= max(P.get("Yahoo") or [0]) - DT.OLD else "Yahoo"; return P.get(k, {}), k, C.get(k)
    def fresh(self, s, age=21600):
        with self.l: r = self.d.execute("SELECT at FROM got WHERE sym=?", (s,)).fetchone()
        return bool(r and time.time() - r[0] < age)
    def pull(self, s, y, cur, today):
        """Ten years the first time, then the last three months. Today's unfinished price is left out."""
        with self.l: n = self.d.execute("SELECT COUNT(*) FROM bars WHERE sym=? AND src='Yahoo'", (s,)).fetchone()[0]
        x = D.daily(y, "3mo" if n > 2000 else "10y"); R = [(str(d), s, "Yahoo", float(c), cur) for d, c in zip(x[0], K.clean(x[4], .25)) if d < today and math.isfinite(c) and c > 0]; self.put(R)
        with self.l, self.d: self.d.execute("INSERT INTO got VALUES(?,?) ON CONFLICT(sym) DO UPDATE SET at=excluded.at", (s, time.time()))
        return len(R)
_B = {}
def bars(folder=None): f = folder or os.environ.get("IAT_DATA", "/data"); return _B.get(f) or _B.setdefault(f, Bars(f))
def load_csv(text, today=None):
    """The owner's file: date,symbol,close,currency[,adjusted]. One wrong line refuses the whole file, so that half a file is never stored."""
    r = csv.DictReader(io.StringIO(text.lstrip("\ufeff"))); need = {"date", "symbol", "close", "currency"}; O, seen, cur = [], set(), {}; today = today or D.now().date()
    if not r.fieldnames or not need <= {x.strip().lower() for x in r.fieldnames if x}: raise ValueError("पहली लाइन में date,symbol,close,currency होना चाहिए")
    for i, x in enumerate(r, 2):
        x = {(a or "").strip().lower(): (b or "").strip() for a, b in x.items() if not isinstance(b, list)}
        try: d = dt.date.fromisoformat(x["date"]); c = float(x["close"].replace(",", ""))
        except ValueError: raise ValueError(f"लाइन {i}: तारीख़ 2026-12-24 जैसी और भाव सिर्फ़ नंबर में लिखें") from None
        s, u = x["symbol"].upper(), x["currency"].upper()
        if s not in REG: raise ValueError(f"लाइन {i}: {s[:20]} इन 16 बाज़ारों में नहीं है")
        if u not in ("INR", REG[s][2]): raise ValueError(f"लाइन {i}: {s} का भाव INR या {REG[s][2]} में होना चाहिए")
        if not math.isfinite(c) or c <= 0 or d > today: raise ValueError(f"लाइन {i}: भाव या तारीख़ गलत है")
        if x.get("adjusted", "").lower() in ("0", "false", "no"): raise ValueError(f"लाइन {i}: बिना सुधारा हुआ भाव नहीं चलेगा")
        if (d, s) in seen: raise ValueError(f"लाइन {i}: {s} की यही तारीख़ दो बार है")
        if cur.setdefault(s, u) != u: raise ValueError(f"लाइन {i}: {s} में दो currency मिली हुई हैं")
        seen.add((d, s)); O.append((str(d), s, "CSV", c, u))
        if len(O) > 60000: raise ValueError("फ़ाइल बहुत बड़ी है")
    if not O: raise ValueError("फ़ाइल में कोई भाव नहीं")
    return O
# ---------- mathematics ----------
def ewcov(X, l=.94):
    """Exponentially weighted covariance; the newest day weighs most."""
    X = np.asarray(X, float); w = l ** np.arange(len(X))[::-1]; w = w / w.sum(); Y = X - w @ X; return (Y * w[:, None]).T @ Y
def tocor(C): s = np.sqrt(np.maximum(np.diag(C), 1e-18)); return C / np.outer(s, s)
def twoday(X):
    """Covariance of one day measured on two-day moves, because America closes hours after Mumbai."""
    X = np.asarray(X, float); return np.atleast_2d(np.cov((X[1:] + X[:-1]).T)) / 2
def shrink(C, k=.1): return (1 - k) * C + k * np.diag(np.diag(C))
def psd(C): return bool(np.allclose(C, C.T) and np.linalg.eigvalsh(C)[0] > -1e-10)
def split(X, cap=CAP):
    """Minimum variance on days x markets. Refuses a table that is not a covariance."""
    C = shrink(twoday(X))
    if len(X) < MIN or not psd(C): raise ValueError("इतने डेटा से बँटवारा नहीं निकल सकता")
    return K.minvar(C, cap), C
def rupee(P, F, cur): return dict(P) if cur == "INR" else {d: v * F[d] for d, v in P.items() if d in F}          # only days with a real rate too
def panel(F, folder=None):
    """Sixteen markets in rupees over the days they share; missing or old series are fetched first."""
    def f():
        B = bars(folder); td = D.now().date(); bad = []
        for s, y, c in [(s, v[0], v[2]) for s, v in REG.items()] + [("FX" + c, y, "INR") for c, y in FX.items()]:
            if B.fresh(s): continue
            try: B.pull(s, y, c, td); time.sleep(.3)
            except Exception: bad.append(s)
        R = {c: B.read("FX" + c)[0] for c in FX}; P, src = {}, {}
        for s, v in REG.items():
            p, k, cur = B.read(s)
            if p: P[s] = p if s == "VIX" else rupee(p, R.get(cur, {}), cur); src[s] = k
        if len(P.get("NIFTY", ())) < 300: raise wait("16 बाज़ारों का 10 साल का डेटा उतर रहा है")
        a = min(P["NIFTY"]); young = [s for s, p in P.items() if p and min(p) > a + 400]          # a young series must not cut the history of the others
        d, X, out = DT.returns({s: p for s, p in P.items() if s not in young}, 260, max(P["NIFTY"]))
        if len(X) < 6 or "NIFTY" not in X: raise wait("16 बाज़ारों का डेटा अधूरा है")
        return [dt.date.fromordinal(x).isoformat() for x in d], X, src, bad, {**out, **{s: "इतिहास छोटा है" for s in young}, **{s: "भाव नहीं मिला" for s in REG if s not in P}}, sum(x >= d[0] for x in P["NIFTY"])
    return F.x.once("multi16", f)
nm = lambda s: REG[s][1]
def t_multi(F):
    d, X, src, bad, out, days = panel(F); S = [s for s in REG if s in X]; Z = np.array([X[s] for s in S]).T; C = tocor(twoday(Z[-120:])); E_ = tocor(ewcov(Z[-250:])); q = [i for i, s in enumerate(S) if REG[s][3]]; n = S.index("NIFTY"); w, V = split(Z[-250:][:, q]); k = len(q); e = np.full(k, 1 / k); per = 250 / max((dt.date.fromisoformat(d[-1]) - dt.date.fromisoformat(d[-251])).days / 365.25, .5) if len(d) > 250 else 248; yr = lambda u: 100 * (u @ V @ u * per) ** .5; pc = lambda u: ", ".join(f"{nm(S[q[i]])} {100 * u[i]:.0f}%" for i in np.argsort(-u) if u[i] > .005)
    two = Z[1:] + Z[:-1]; ro = lambda i, m: K.cor(two[-m:, n], two[-m:, i]) if m > 5 else K.cor(Z[-5:, n], Z[-5:, i]); R = [[f"NIFTY और {nm(s)}", ", ".join(f"{m} दिन {ro(i, m):+.2f}" for m in WIN) + f"; ताज़ा दिनों को ज़्यादा वज़न (EWMA) {E_[n, i]:+.2f}, दर्जे से (Spearman) {K.spear(two[-250:, n], two[-250:, i]):+.2f}"] for i, s in enumerate(S) if s != "NIFTY"]
    R += [["सबसे शांत बँटवारा, एक में 20% से ज़्यादा नहीं", pc(w)], ["साल का उतार-चढ़ाव, रुपये में", f"इससे {yr(w):.1f}%, सब में बराबर {yr(e):.1f}%, सिर्फ़ NIFTY {yr(np.eye(k)[q.index(n)]):.1f}%"]]
    if REC: R += [[f"{REC['from'][:4]} से अब तक, हर महीने बाँटकर: {a}", f"सालाना {v['cagr']:+.1f}%, उतार-चढ़ाव {v['vol']:.1f}%, सबसे बड़ी गिरावट {v['dd']:.0f}%"] for a, v in REC["rows"].items()] + [["जाँच से क्या निकला", REC["say"]]]
    R += [["डेटा", f"{len(S)} में से {sum(src[s] == 'CSV' for s in S)} आपकी CSV से, बाकी Yahoo से; {d[0]} से {d[-1]} तक" + (f"; आज नया भाव नहीं आया: {', '.join(nm(s) if s in REG else s[2:] + ' का भाव' for s in bad)}" if bad else "")], ["तारीख़ों का मिलान", f"NIFTY के {days} दिनों में से वे {len(d)} दिन लिए जिन पर सभी बाज़ारों का अपना असली भाव है; छुट्टी के दिन पुराना भाव नहीं भरा"]]
    if out: R.append(["इस हिसाब से बाहर", ", ".join(f"{nm(s)} ({v})" for s, v in out.items())])
    R.append(["सीमा", "सोना, चाँदी और तेल दुनिया के भाव को रुपये में बदलकर हैं, MCX के असली भाव नहीं; index में dividend नहीं जुड़ा। VIX सिर्फ़ डर नापता है, उसमें पैसा नहीं लगता। ऐप इस बँटवारे से अपने आप पैसा नहीं लगाता"])
    hi = max((abs(C[i, j]), i, j) for i in q for j in q if i < j and not {S[i], S[j]} <= {"NIFTY", "SENSEX", "BANKNIFTY", "FINNIFTY"}); lo = min((C[n, i], i) for i in q if i != n)
    return None, f"{len(S)} बाज़ार: NIFTY से सबसे अलग {nm(S[lo[1]])} ({lo[0]:+.2f}); सबसे साथ {nm(S[hi[1]])} और {nm(S[hi[2]])}", R, None, None, None, dict(mat=dict(n=[nm(s) for s in S], m=[[round(float(v), 2) for v in r] for r in C]), csv=1)
TOOLS = [("multi", "दुनिया के 16 बाज़ार, रुपये में", "भारत, दुनिया, सोना-चाँदी-तेल और डॉलर का मेल, सबसे शांत बँटवारा और उसकी 10 साल की जाँच (Portfolio Engine)", t_multi)]
SLOW = {"multi"}
FORM = dict(multi="भाव₹ = भाव × मुद्रा; Σ = cov(दो दिन की चाल) ÷ 2, 10% shrink; min w′Σw, Σw = 1, 0 ≤ w ≤ 20%; EWMA λ = 0.94")
