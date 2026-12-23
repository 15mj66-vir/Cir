"""Every listed NSE and BSE share: lifetime high, lifetime low, and where a strong move may be starting.
Odds shown are the share of past cases (NSE, 2010-2026, with the owner's stop and trailing rules) that reached twice the risk."""
import concurrent.futures as cf, csv, datetime as dt, io, json, os, time, zipfile
import numpy as np, requests
import market as mk
from scanner import zone_stop, wall, ewm, span
ALL = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "all_shares.json")))
# group -> cases, 1:2 %, 1:3 %, average result per rupee risked, same since 2023
ODDS = dict(ath=dict(n=16041, p2=30, p3=20, avg=.02, new=.04), ath_tight=dict(n=1950, p2=30, p3=18, avg=.04, new=.03), low=dict(n=2065, p2=31, p3=17, avg=.10, new=.0), low_turn=dict(n=731, p2=32, p3=19, avg=.18, new=.08), low_strong=dict(n=193, p2=36, p3=19, avg=.37, new=.24))
def bars(j, upto):
    q = j["indicators"]["quote"][0]; R = []
    for i, t in enumerate(j.get("timestamp") or []):
        o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume")); d = dt.datetime.fromtimestamp(t, mk.IST).date()
        if c and h and l and l > 0 and d <= upto: R.append((d.toordinal(), o or c, max(h, c), min(l, c), c, v or 0))
    return np.array(R, float)
def official(day):
    """The exchanges' own closing files, for the newest day that Yahoo often still lacks at night."""
    O = {}
    for u, x in (("https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip", ".NS"), ("https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{:%Y%m%d}_F_0000.CSV", ".BO")):
        try:
            r = requests.get(u.format(day), headers={**mk.H, "Referer": "https://www.bseindia.com/"}, timeout=25); r.raise_for_status(); b = r.content
            if u.endswith("zip"): z = zipfile.ZipFile(io.BytesIO(b)); b = z.read(z.namelist()[0])
            for q in csv.DictReader(io.StringIO(b.decode("utf8", "ignore"))):
                if q.get("TradDt") == day.isoformat() and q.get("FinInstrmTp") == "STK":
                    v = tuple(float(q[k] or 0) for k in ("OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol")); s = q["TckrSymb"].strip() + x
                    if min(v[:4]) > 0 and (s not in O or v[4] > O[s][0][4]): O[s] = (v, float(q["PrvsClsgPric"] or 0))
        except Exception: continue
    return O
def fill(X, o, day):
    """Add the official bar; older prices are rescaled when the exchange's previous close shows a split or bonus."""
    if o is None or not len(X) or X[-1][0] >= day.toordinal(): return X
    v, pc = o; k = pc / X[-1][4] if pc else 1.
    if k < .8 or k > 1.25:
        if day.toordinal() - X[-1][0] > 5: return X
        X = X.copy(); X[:, 1:5] *= k; X[:, 5] /= k
    return np.vstack([X, [day.toordinal(), *v]])
def row(sym, X):
    """One share from its daily bars. None when there is too little to read."""
    if len(X) < 30: return None
    nm, ser, sid, H, Ht, L, Lt, first, ref, rt = ALL[sym]; d, o, h, l, c, v = X.T; n = len(c); q = c[-1]; k = 1.
    # a split or bonus after the list was made changes every old price: compare the same month's close
    past = np.where(d <= rt + 719163 + 31)[0]
    if len(past) and ref > 0:
        near = c[past[-25:]]; e = near[np.argmin(abs(np.log(near / ref)))] / ref
        if e < .8 or e > 1.25: k = e
    H, L = H * k, L * k; i, j = int(np.argmax(h)), int(np.argmin(l)); H, Hd = (h[i], d[i]) if h[i] >= H * .999 else (H, Ht + 719163); L, Ld = (l[j], d[j]) if l[j] <= L * 1.001 else (L, Lt + 719163)
    p = np.r_[c[0], c[:-1]]; A = ewm(np.maximum(h - l, np.maximum(abs(h - p), abs(l - p))), 1 / 14)[-1]; e50, e200 = span(c, 50)[-1], span(c, 200)[-1]; tov = float(np.median((c * v)[-60:])); m = lambda z: float(q / max(c[-1 - z], .01) - 1) if n > z else None; vr = float(v[-5:].mean() / max(v[-50:].mean(), 1)); w = np.lib.stride_tricks.sliding_window_view(c[-140:], 20) if n >= 45 else None
    bw = w.std(1) / np.maximum(w.mean(1), .01) if w is not None else np.array([1.]); tight = bool((bw < bw[-1]).mean() < .2 and len(bw) > 60); L = max(L, .001); fh, fl = q / H - 1, q / L - 1; back = int(d[-1] - Ld); r = dict(s=sym, n=nm, ex="NSE" if sym.endswith(".NS") else "BSE", px=round(q, 2), chg=round(100 * (q / max(c[-2], .01) - 1), 2), day=dt.date.fromordinal(int(d[-1])).isoformat(), hi=round(H, 2), hd=dt.date.fromordinal(int(Hd)).isoformat(), lo=round(L, 2), ld=dt.date.fromordinal(int(Ld)).isoformat(), fh=round(100 * fh, 1), fl=round(100 * fl, 1), tov=round(tov / 1e7, 2), vol=round(vr, 1), m1=m(21), m3=m(63), up50=bool(q > e50), up200=bool(q > e200 and n > 150), tight=tight, g=None, young=(d[-1] - first - 719163) < 400)
    ok = tov >= 1e7 and q >= 5; r["liquid"] = bool(ok)
    if fl <= .5 and back <= 365 and fh < -.08: r["g"] = "low_strong" if r["up50"] and r["up200"] and tov >= 1e8 else "low_turn" if r["up50"] and r["up200"] else "low"
    elif fh >= -.08: r["g"] = "ath_tight" if tight else "ath"
    r["turn"] = bool(r["g"] and r["g"].startswith("low") and r["up50"] and (r["m1"] or 0) > 0)
    r["score"] = round(float((r["m1"] or 0) * 100 / 5 + min(vr, 4) + 2 * r["up200"] + 2 * r["up50"] + 1.5 * tight), 1)   # orders the list only; not a probability
    if ok and r["g"] and n > 80:
        lv = H if fh >= -.08 and H - q <= .75 * A else float(h[-21:].max())
        if lv - q <= 1.5 * A:
            b = dict(o=o, h=h, l=l, c=c, A=A); s = zone_stop(b, lv); e = lv * 1.0005; W = None if lv >= H * .999 else min([x for x in (wall(b, lv), H) if x and x > e] or [H]); R = e - s
            if R > 0: r.update(lv=round(lv, 2), stop=round(s, 2), t2=round(e + 2 * R, 2), room=99. if W is None else round((W - e) / R, 1), atr=round(A, 2), odds=ODDS[r["g"]])
            r["take"] = bool(R > 0 and r["g"] in ("low_strong", "low_turn", "ath_tight") and r["room"] >= 2 and (not r["g"].startswith("low") or r["turn"]))
    j = c[1:] / np.maximum(c[:-1], .01); r["odd"] = bool((j < .55).any() or (j > 1.9).any())   # a halving or doubling in a day is usually an unadjusted split
    if r["odd"] and "take" in r: r["take"] = False
    return {k: v.item() if isinstance(v, np.generic) else v for k, v in r.items()}

class Every:
    def __init__(self, E): self.E, self.R, self.day, self.busy, self.done, self.at, self.live = E, {}, None, False, 0, None, {}; self.champ = self.vcp = self.pivot = None
    def load(self):
        x = self.E.s.get("every")
        if x: self.R, self.day, self.at = {r["s"]: r for r in x["r"]}, x["d"], x["at"]
    def build(self, syms=None):
        """All shares after the close: about five minutes, gently, in its own thread."""
        if self.busy: return
        self.busy = True; self.done = 0; day = mk.last_done(); O = official(day); out = {}; S = syms or list(ALL)
        def one(s):
            for a in range(3):
                try:
                    X = fill(bars(mk._chart(s, "2y", "1d"), day), O.get(s), day)
                    if self.champ:
                        try: self.champ.add(s, X)
                        except Exception: pass
                    for w in (self.vcp, self.pivot):
                        try: w and w.add(s, X)
                        except Exception: pass
                    return row(s, X)
                except requests.HTTPError as e:
                    if e.response is not None and e.response.status_code == 404: return None
                    time.sleep(4 * (a + 1))
                except (KeyError, IndexError, TypeError): return None
                except Exception: time.sleep(2)
            return None
        try:
            with cf.ThreadPoolExecutor(8) as ex:
                for r in ex.map(one, S):
                    self.done += 1
                    if r and (day - dt.date.fromisoformat(r["day"])).days <= 10: out[r["s"]] = r
            if len(out) < .5 * len(S): raise RuntimeError(f"सिर्फ़ {len(out)} शेयर आए")
            if not syms and sum(r["day"] == day.isoformat() for r in out.values()) < .5 * len(out): raise RuntimeError(f"{day:%d-%m} के भाव अभी नहीं आए")
            for r in out.values():
                for k in ("m1", "m3"): r[k] = None if r[k] is None else round(100 * r[k], 1)
            self.R, self.day, self.at = out, day.isoformat(), time.time(); keep = [r for r in out.values() if r["g"]]; self.E.s.set("every", dict(d=self.day, at=self.at, r=keep, n=len(out))); self.n = len(out)
            [w.finish(self.day) for w in (self.vcp, self.pivot) if w and not syms]; (self.champ and not syms) and self.champ.finish(self.day); T = self.takes(); self.E.s.log(f"सभी शेयर पढ़े: {len(out)} (NSE+BSE), {len(T)} पर शर्तें पास")
        finally: self.busy = False
    def takes(self): return sorted((r for r in self.R.values() if r.get("take")), key=lambda r: (-r["odds"]["avg"], -r["score"]))
    def view(self):
        G = [r for r in self.R.values() if r["g"]]; big = lambda r: (not r["liquid"], -r["score"]); hi = [r for r in G if r["g"].startswith("ath")]; lo = [r for r in G if r["g"].startswith("low")]
        return dict(day=self.day, at=self.at, busy=self.busy, done=self.done, total=len(ALL), n=getattr(self, "n", None) or (self.E.s.get("every") or {}).get("n"), odds=ODDS, live=self.live,
            low_mom=sorted((r for r in lo if r["turn"]), key=big)[:80], low=sorted((r for r in lo if r["fl"] <= 5), key=lambda r: (not r["liquid"], r["fl"]))[:150], high=sorted((r for r in hi if r["fh"] >= -2), key=big)[:150], near=sorted((r for r in hi if r["fh"] < -2), key=big)[:80], take=self.takes()[:20], c=dict(low_mom=sum(r["turn"] for r in lo), low=sum(r["fl"] <= 5 for r in lo), high=sum(r["fh"] >= -2 for r in hi), near=sum(r["fh"] < -2 for r in hi)))
