"""Option desk: chain, open interest, max pain, IV, buildup, and strategies with their payoff. From NSE's live chain, or its official end-of-day file."""
import csv, datetime as dt, io, math, time, zipfile
import requests
import market as mk, quant as Q
from world import nse
IDX = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"); num = lambda x: float(x or 0)
class Desk:
    def __init__(self, E): self.E, self.day, self.F, self.O, self.cache = E, None, {}, {}, {}
    def eod(self):
        """The whole F&O market at the close: 218 shares and four indices, every strike."""
        d = mk.last_done()
        for _ in range(3):
            r = requests.get(f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip", headers=mk.H, timeout=30)
            if r.ok: break
            d -= dt.timedelta(days=1)
            while not mk.trading_day(d): d -= dt.timedelta(days=1)
        r.raise_for_status(); z = zipfile.ZipFile(io.BytesIO(r.content)); F, O = {}, {}
        for x in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            s, e, t = x["TckrSymb"], x["XpryDt"], x["FinInstrmTp"]; L_ = num(x["NewBrdLotQty"]) or 1; oi = num(x["OpnIntrst"]) / L_   # contracts, the same unit as the live chain
            if t in ("STF", "IDF"): F.setdefault(s, []).append(dict(e=e, px=num(x["ClsPric"]), prev=num(x["PrvsClsgPric"]), oi=oi, ch=num(x["ChngInOpnIntrst"]) / L_, vol=num(x["TtlTradgVol"]), lot=int(num(x["NewBrdLotQty"])), S=num(x["UndrlygPric"])))
            elif oi or num(x["TtlTradgVol"]): O.setdefault(s, {}).setdefault(e, {}).setdefault(num(x["StrkPric"]), {})[x["OptnTp"].lower()] = dict(p=num(x["ClsPric"]), oi=oi, ch=num(x["ChngInOpnIntrst"]) / L_, v=num(x["TtlTradgVol"]))
        if len(F) < 100: raise RuntimeError("F&O file अधूरी")
        self.F, self.O, self.day = {s: sorted(v, key=lambda a: a["e"]) for s, v in F.items()}, {s: {e: k for e, k in sorted(v.items())[:3]} for s, v in O.items()}, d
        H = self.E.s.get("iv_hist") or {}
        for s in self.O:
            e = self.near(s)
            if e: H.setdefault(s, {})[d.isoformat()] = e
        self.E.s.set("iv_hist", {s: dict(sorted(v.items())[-260:]) for s, v in H.items()})
    def spot(self, s): return (self.F.get(s) or [{}])[0].get("S")
    def years(self, e, live=False):
        a = mk.now() if live else dt.datetime.combine(self.day or mk.now().date(), dt.time(15, 30), mk.IST); return max((dt.datetime.combine(dt.date.fromisoformat(e), dt.time(15, 30), mk.IST) - a).total_seconds() / 86400 / 365, .0005)
    def near(self, s):
        S = self.spot(s); E = [e for e in self.O.get(s, {}) if self.years(e) > 4 / 365]
        if not S or not E: return None
        C = self.O[s][E[0]]; K = [k for k in C if "ce" in C[k] and "pe" in C[k]]
        if not K: return None
        k = min(K, key=lambda k: abs(k - S)); v = [Q.iv(C[k][t]["p"], S, k, self.years(E[0]), t) for t in ("ce", "pe")]; v = [x for x in v if x]; return round(100 * sum(v) / len(v), 1) if v else None
    def raw(self, s, e=None):
        """Live chain when NSE gives it, else the closing file."""
        now = mk.now(); live = mk.is_open(now); key = (s, e); c = self.cache.get(key)
        if c and time.time() - c["at"] < (150 if live else 1800): return c
        try:
            X = [dt.datetime.strptime(x, "%d-%b-%Y").date() for x in nse("option-chain-contract-info", symbol=s)["expiryDates"]]; X = [x for x in X if x > now.date() or x == now.date() and now.time() < dt.time(15, 30)][:6]; d = dt.date.fromisoformat(e) if e else X[0]
            j = nse("option-chain-v3", type="Indices" if s in IDX else "Equity", symbol=s, expiry=f"{d:%d-%b-%Y}")["records"]; C = {}
            for r in j["data"]:
                for t in ("CE", "PE"):
                    y = r.get(t)
                    if y and y.get("strikePrice"): C.setdefault(float(y["strikePrice"]), {})[t.lower()] = dict(p=num(y["lastPrice"]), oi=num(y["openInterest"]), ch=num(y["changeinOpenInterest"]), v=num(y["totalTradedVolume"]), bid=num(y.get("buyPrice1")), ask=num(y.get("sellPrice1")))
            S = num(j.get("underlyingValue")) or self.spot(s); lot = 1
            if not C or not S: raise ValueError
            f = (self.F.get(s) or [{}])[0].get("lot"); c = dict(C=C, S=S, e=d.isoformat(), X=[x.isoformat() for x in X], at=time.time(), live=live, src="NSE live" if live else "NSE", unit=1, lot=f or 1, t=j.get("timestamp"))
        except Exception:
            O = self.O.get(s)
            if not O: raise ValueError("इस नाम की option chain नहीं मिली")
            e = e if e in O else next((x for x in O if x > (self.day or now.date()).isoformat()), next(iter(O))); f = self.F[s][0]; c = dict(C=O[e], S=f["S"], e=e, X=list(O), at=time.time(), live=False, src=f"NSE, {self.day:%d-%m} का बंद भाव", unit=f["lot"], lot=f["lot"], t=None)
        self.cache = dict(list(self.cache.items())[-40:]); self.cache[key] = c; return c
    def chain(self, s, e=None):
        c = self.raw(s, e); C, S = c["C"], c["S"]; T = max((dt.datetime.combine(dt.date.fromisoformat(c["e"]), dt.time(15, 30), mk.IST) - (mk.now() if c["live"] else dt.datetime.combine(self.day or mk.last_done(), dt.time(15, 30), mk.IST))).total_seconds() / 86400 / 365, .0005)
        K = sorted(k for k in C if "ce" in C[k] and "pe" in C[k] and abs(k / S - 1) < .25)
        if len(K) < 5: raise ValueError("इस expiry में काफ़ी strike नहीं हैं")
        g = lambda k, t, n: C[k][t].get(n, 0); a = min(K, key=lambda k: abs(k - S)); i = K.index(a); ce, pe = sum(g(k, "ce", "oi") for k in K), sum(g(k, "pe", "oi") for k in K); cc, pc = sum(g(k, "ce", "ch") for k in K), sum(g(k, "pe", "ch") for k in K); pain = min(K, key=lambda z: sum(g(k, "ce", "oi") * max(0, z - k) + g(k, "pe", "oi") * max(0, k - z) for k in K)); rows = []; near = K[max(0, i - 10):i + 11]; IV = {}
        for k in K:
            for t in ("ce", "pe"):
                v = Q.iv(g(k, t, "p"), S, k, T, t) if g(k, t, "p") > 0 else None; IV[k, t] = v
        for k in near:
            r = dict(k=k)
            for t in ("ce", "pe"): v = IV[k, t]; G = Q.greeks(S, k, T, v, t) if v else {}; r[t] = dict(p=g(k, t, "p"), oi=g(k, t, "oi"), ch=g(k, t, "ch"), iv=round(100 * v, 1) if v else None, d=round(G["delta"], 2) if G else None, th=round(G["theta"], 1) if G else None, ga=round(G["gamma"], 5) if G else None, ve=round(G["vega"], 1) if G else None)
            rows.append(r)
        va = [x for x in (IV[a, "ce"], IV[a, "pe"]) if x]; iv = sum(va) / len(va) if va else None; sd = S * iv * math.sqrt(T) if iv else None; op = [k for k in K if k < S and IV[k, "pe"]]; oc = [k for k in K if k > S and IV[k, "ce"]]; sk = None
        if iv and op and oc: x, y = min(op, key=lambda k: abs(k - (S - sd))), min(oc, key=lambda k: abs(k - (S + sd))); sk = round(100 * (IV[x, "pe"] - IV[y, "ce"]), 1)
        H = list((self.E.s.get("iv_hist") or {}).get(s, {}).values()); rank = round(100 * sum(x < H[-1] for x in H) / len(H)) if len(H) >= 60 else None; V = [r[4] for r in self.E.hub.world.D.get("^INDIAVIX", [])[-250:]] if s == "NIFTY" else []; rank = round(100 * sum(x < V[-1] for x in V) / len(V)) if len(V) > 200 else rank; b = self.E.sc.B.get(s) or self.E.sc.B.get({"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK"}.get(s)); hv = round(100 * b["vol"] * math.sqrt(252), 1) if b else None; st = g(a, "ce", "p") + g(a, "pe", "p"); gex = sum((Q.greeks(S, k, T, IV[k, "ce"], "ce")["gamma"] * g(k, "ce", "oi") if IV[k, "ce"] else 0) - (Q.greeks(S, k, T, IV[k, "pe"], "pe")["gamma"] * g(k, "pe", "oi") if IV[k, "pe"] else 0) for k in K)
        return dict(s=s, S=S, e=c["e"], X=c["X"], src=c["src"], t=c["t"], lot=c["lot"], days=round(T * 365, 1), atm=a, pcr=round(pe / ce, 2) if ce else None, pain=pain, cw=max(K, key=lambda k: g(k, "ce", "oi")), pw=max(K, key=lambda k: g(k, "pe", "oi")), iv=round(100 * iv, 1) if iv else None, hv=hv, rank=rank, ranks=len(H), straddle=round(st, 2), lo=round(S - sd, 1) if sd else None, hi=round(S + sd, 1) if sd else None, skew=sk, gex=1 if gex > 0 else -1, rows=rows,
            say=("PUT ज़्यादा बिके: नीचे सहारा बन रहा है" if pc > 1.3 * max(cc, 0) and pc > 0 else "CALL ज़्यादा बिके: ऊपर रुकावट बन रही है" if cc > 1.3 * max(pc, 0) and cc > 0 else "दोनों तरफ़ लगभग बराबर") + ("। IV असली उतार-चढ़ाव से महँगा है।" if iv and hv and 100 * iv > 1.2 * hv else "। IV असली उतार-चढ़ाव से सस्ता है।" if iv and hv and 100 * iv < .85 * hv else "।"))
    def build(self, s, e, mood, legs=None):
        """Ready strategies for a view, each with largest loss, largest profit, break-even and odds. Or the owner's own legs."""
        c = self.raw(s, e); C, S = c["C"], c["S"]; x = self.chain(s, e); T = x["days"] / 365; K = sorted(k for k in C if C[k].get("ce", {}).get("p", 0) > 0 and C[k].get("pe", {}).get("p", 0) > 0); sd = (x["hi"] - x["lo"]) / 2 if x["lo"] else S * .03; at = lambda z: min(K, key=lambda k: abs(k - z)); a = at(S); P = lambda k, t: C[k][t]["p"]; U1, U2, D1, D2 = at(S + .6 * sd), at(S + 1.2 * sd), at(S - .6 * sd), at(S - 1.2 * sd)
        M = dict(up=[("Bull Call Spread", [(1, a, "ce"), (-1, U2, "ce")]), ("Bull Put Spread", [(-1, D1, "pe"), (1, D2, "pe")]), ("Call खरीद", [(1, a, "ce")]), ("Call Butterfly", [(1, a, "ce"), (-1, U1, "ce"), (-1, U1, "ce"), (1, at(2 * U1 - a), "ce")])],
            down=[("Bear Put Spread", [(1, a, "pe"), (-1, D2, "pe")]), ("Bear Call Spread", [(-1, U1, "ce"), (1, U2, "ce")]), ("Put खरीद", [(1, a, "pe")]), ("Put Butterfly", [(1, a, "pe"), (-1, D1, "pe"), (-1, D1, "pe"), (1, at(2 * D1 - a), "pe")])],
            side=[("Iron Condor", [(-1, U1, "ce"), (1, U2, "ce"), (-1, D1, "pe"), (1, D2, "pe")]), ("Iron Butterfly", [(-1, a, "ce"), (-1, a, "pe"), (1, U2, "ce"), (1, D2, "pe")]), ("Call Butterfly (बीच में)", [(1, D1, "ce"), (-1, a, "ce"), (-1, a, "ce"), (1, at(2 * a - D1), "ce")])],
            big=[("Long Straddle", [(1, a, "ce"), (1, a, "pe")]), ("Long Strangle", [(1, U1, "ce"), (1, D1, "pe")]), ("Reverse Iron Condor", [(1, U1, "ce"), (-1, U2, "ce"), (1, D1, "pe"), (-1, D2, "pe")])])
        L = [("मेरी रणनीति", legs)] if legs else M[mood]; out = []; lot = c["lot"]
        for nm, G in L:
            if any(k not in C or C[k].get(t, {}).get("p", 0) <= 0 for _, k, t in G) or len({(k, t) for _, k, t in G}) < len({k for _, k, _ in G}): continue
            Z = [(g, k, t, P(k, t)) for g, k, t in G]; net = sum(g * p for g, _, _, p in Z); r = Q.spread(Z, S, T, net, lot)
            if not r: continue
            pay = lambda z: sum(g * max(0, z - k if t == "ce" else k - z) for g, k, t, _ in Z) - net; ks = sorted({k for _, k, _, _ in Z}); slope = sum(g for g, _, t, _ in Z if t == "ce"); pts = [pay(k) for k in ks] + [pay(.01)]; top = None if slope > 0 or sum(g for g, _, t, _ in Z if t == "pe") > 0 else max(pts); low = None if slope < 0 else min(pts); xs = [S * (1 + (i - 30) / 30 * min(.3, 2.6 * sd / S)) for i in range(61)]
            fee = 25 * len(Z) * 2 * 1.18 + .0016 * sum(p for g, _, _, p in Z if g < 0) * lot + .0015 * sum(p for _, _, _, p in Z) * lot; ml = None if low is None else round(-low * lot + fee); mp = None if top is None else round(top * lot - fee); rr = round(mp / ml, 2) if ml and mp and ml > 0 else None
            out.append(dict(n=nm, legs=[dict(side="खरीद" if g > 0 else "बेच", k=k, t=t.upper(), p=p) for g, k, t, p in Z], net=round(net * lot), loss=ml, gain=mp, rr=rr, ok=bool(ml and (mp is None or rr and rr >= 2)), pop=r["pop"], be=r["be"], fee=round(fee), delta=round(r["delta"], 1), theta=round(r["theta"]), vega=round(r["vega"]), curve=[[round(z, 1), round(pay(z) * lot)] for z in xs]))
        return dict(s=s, S=S, e=c["e"], lot=lot, src=c["src"], list=out)
    def futures(self):
        """Price and open interest together: who is entering, who is leaving."""
        R = []
        for s, f in self.F.items():
            a = f[0]; oi, ch = sum(x["oi"] for x in f[:2]), sum(x["ch"] for x in f[:2])
            if not a["prev"] or oi - ch <= 0: continue
            p, o = 100 * (a["px"] / a["prev"] - 1), 100 * ch / (oi - ch); R.append(dict(s=s, px=a["px"], p=round(p, 2), oi=round(o, 1), k="lb" if p > 0 and o > 0 else "sb" if p < 0 and o > 0 else "sc" if p > 0 else "lu", basis=round(100 * (a["px"] / a["S"] - 1), 2) if a["S"] else None, lot=a["lot"], iv=None))
        return dict(day=self.day.isoformat() if self.day else None, rows={k: sorted((r for r in R if r["k"] == k), key=lambda r: -abs(r["oi"]))[:15] for k in ("lb", "sb", "sc", "lu")}, n={k: sum(r["k"] == k for r in R) for k in ("lb", "sb", "sc", "lu")})
