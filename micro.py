"""Micro lab: every micro engine, its master agents, the shared report and the record of how often each engine was right.
From the owner's 345-page file of 24 Dec 2026 (GM-UFIOS V1, V2, V3). An engine either computes on real data or says what it is waiting for; nothing here invents a reading. None of it can place an order: the `micro` agent in arena.py buys only under the same limits as every other agent."""
import datetime as dt, math, re, threading, time, traceback
import numpy as np
import data as D, dates as DT, micromath as X, microdata as MD, risk as RK
class Wait(Exception): pass                                    # the data will come by itself
class No(Exception): pass                                      # the data cannot be had with what the app has
SRC = dict(book=("NSE order book, 5 स्तर", 60, "अनुमान: अलग-अलग order नहीं दिखते"), m1=("1 मिनट के भाव", 600, ""), chain=("NIFTY option chain", 120, ""), fo=("NSE F&O दिन की फ़ाइल", 90000, "दिन के बंद भाव"), eod=("NSE दिन की फ़ाइल", 90000, "दिन के बंद भाव"), deals=("NSE bulk/block deal", 90000, ""), part=("NSE participant OI", 90000, "दिन के बंद भाव"), world=("विदेशी बाज़ार", 90000, ""), news=("ख़बरें", 1800, ""), fil=("कंपनियों की घोषणाएँ", 1800, ""), auc=("NSE pre-open auction", 90000, ""), own=("ऐप का अपना रिकॉर्ड", 600, ""), rule=("तय नियम", 0, ""), none=("डेटा नहीं", 0, ""))
P = lambda x, d=1: f"{x:+.{d}f}%"
def arrow(v): return "ख़रीद की तरफ़" if round(v, 2) >= .15 else "बिक्री की तरफ़" if round(v, 2) <= -.15 else "बराबर"
# ---------- facts for one round ----------
class Ctx:
    def __init__(self, L):
        self.L = L; E = self.E = L.E; self.fd = L.feed; self.ar = E.arena; self.F = dict(L.F); self.old = L.Fold; self.n = D.now(); self.S = E.S; self.m = {}
    def once(self, k, f):
        if k not in self.m:
            try: self.m[k] = f()
            except Exception as e: self.m[k] = e
        r = self.m[k]
        if isinstance(r, Exception): raise r
        return r
    @property
    def nf(self):
        if self.E.nf is None: raise Wait("NIFTY का इतिहास आ रहा है")
        return self.E.nf
    @property
    def ret(self): return np.diff(np.log(self.nf["c"]))
    @property
    def books(self):
        if not self.F: raise Wait("बाज़ार खुलने पर, 9:15 के बाद")
        return self.F
    def w(self, k):
        r = self.fd.world.get(k)
        if not r: raise Wait("विदेशी बाज़ार का डेटा आ रहा है")
        return r
    def pair(self, a, b="^NSEI", lag=0, n=250):
        """Daily returns of two series on common days; lag shifts a one session earlier."""
        A, B = self.w(a), self.w(b); d = sorted(set(A) & set(B))[-n - 2:]; x, y = (np.diff(np.log([Z[k] for k in d])) for Z in (A, B)); return (x[:-lag], y[lag:]) if lag else (x, y)
    @property
    def m1(self):
        r = self.fd.m1.get("NIFTY")
        if r is None or len(r) < 400: raise Wait("1 मिनट के भाव आ रहे हैं")
        return r
    def day(self, s="NIFTY"):
        """The last session's one-minute bars."""
        r = self.fd.m1.get(s)
        if r is None or not len(r): raise Wait("1 मिनट के भाव आ रहे हैं")
        k = np.floor((r[:, 0] + 19800) / 86400); d = k[-1] if (k == k[-1]).sum() > 30 else k[k < k[-1]][-1]; return r[k == d]
    @property
    def fut(self):
        F = self.ar.fo.get("F")
        if not F: raise Wait("F&O की फ़ाइल शाम को आती है")
        return [z for z in F if abs(z["p"]) < 20]                       # a split day is not a move
    def surf(self):
        """Implied volatility, forward and gamma of each near expiry from the day's official closing prices."""
        def f():
            N = self.ar.fo.get("N")
            if not N: raise Wait("F&O की फ़ाइल शाम को आती है")
            d = dt.date.fromisoformat(self.ar.fo["day"]); S = float(self.ar.fo.get("S") or self.nf["c"][-1]); out = []
            for e in sorted(N):
                T = (dt.date.fromisoformat(e) - d).days / 365; C = {k: v for k, v in N[e].items() if len(v) == 2 and abs(k / S - 1) < .1 and v["CE"][0] > 0 and v["PE"][0] > 0}
                if T <= 0 or T > .4 or len(C) < 8: continue
                K = sorted(C); a = min(K, key=lambda k: abs(C[k]["CE"][0] - C[k]["PE"][0])); F = a + (C[a]["CE"][0] - C[a]["PE"][0]) * math.exp(.06 * T); s0 = F * math.exp(-.06 * T); V = {}
                for k in K:
                    cp = 1 if k >= F else -1; v = X.iv(C[k]["CE" if cp > 0 else "PE"][0], s0, k, T, cp)
                    if v: V[k] = v
                if a not in V or len(V) < 6: continue
                G = {k: X.greeks(s0, k, T, V[k], 1) for k in V}; out.append(dict(e=e, T=T, F=F, a=a, atm=V[a], V=V, C=C, G=G, S=S))
            if not out: raise Wait("chain में काफ़ी भाव नहीं")
            return out
        return self.once("surf", f)
    def gex(self):
        """Gamma exposure for a 1% move, in crore. Assumes dealers are long calls and short puts; the file does not say who holds what."""
        def f(): z = {}; [z.__setitem__(k, z.get(k, 0) + g["gamma"] * (o["C"][k]["CE"][1] - o["C"][k]["PE"][1]) * o["S"] ** 2 * .01 / 1e7) for o in self.surf()[:4] for k, g in o["G"].items()]; return z
        return self.once("gex", f)
    def live(self):
        k = next(iter(self.E.O.c.values()), None)
        if not k: raise Wait("live chain बाज़ार खुलने पर")
        return k
    def C(self):
        if self.S is None: raise Wait("शेयरों का इतिहास आ रहा है")
        return self.S["C"], self.S["U"]
    def rets(self): return self.once("rets", lambda: np.clip(np.nan_to_num(self.C()[0][:, 1:] / self.C()[0][:, :-1] - 1, posinf=0, neginf=0), -.25, .25))
    def core(self, n=250):
        """Daily returns of the heaviest names, one row each."""
        def f():
            C, _ = self.C(); N = self.E.H.names; s = [a for a in MD.CORE if a in N and np.isfinite(C[N.index(a), -n - 1:]).sum() > .9 * n]; r = DT.rows(C[[N.index(a) for a in s], -n - 1:])
            if r is None: raise Wait("शेयरों के साझा दिन काफ़ी नहीं")
            return s, r
        return self.once("core", f)
    def factors(self):
        """Five factors ranked across the market each week for the last 60 sessions, with the return that followed: information coefficient by horizon."""
        def f():
            C, U = self.C(); n = C.shape[1]; r = self.rets(); mk = np.array([r[U[:, t + 1], t].mean() if U[:, t + 1].any() else 0. for t in range(n - 1)]); out = {}
            v = np.nan_to_num(self.E.H.X[4]).astype(float); rk = lambda a: np.argsort(np.argsort(a)) / max(len(a) - 1, 1)
            for t in range(n - 1 - 100, n - 1, 5):
                u = np.where(U[:, t] & np.isfinite(C[:, t - 252]) & (C[:, t - 252] > 0))[0]
                if len(u) < 100: continue
                w = slice(t - 252, t); b = (r[u][:, w] @ (mk[w] - mk[w].mean())) / max(((mk[w] - mk[w].mean()) ** 2).sum(), 1e-12); res = r[u][:, w] - b[:, None] * mk[w]; J = dict(मोमेंटम=C[u, t - 21] / C[u, t - 252], अपनी_तेज़ी=res[:, :-21].sum(1) / (res.std(1) + 1e-9), हफ़्ते_की_वापसी=-C[u, t] / C[u, t - 5], कम_उतार_चढ़ाव=-r[u][:, t - 60:t].std(1), volume_बढ़त=v[u, t - 5:t].mean(1) / (v[u, t - 60:t].mean(1) + 1))
                for h in (1, 5, 10, 20):
                    if t + h >= n: continue
                    y = rk(C[u, t + h] / C[u, t])
                    for k, a in J.items(): out.setdefault(k, {}).setdefault(h, []).append((float(np.corrcoef(rk(a), y)[0, 1]), float(mk[max(0, t - 20):t].sum())))
                self.last = (u, J)
            if not out: raise Wait("इतिहास कम है")
            return out
        return self.once("fac", f)
    @property
    def news(self):
        if not self.E.desk.N: raise Wait("ख़बरें आ रही हैं")
        return self.E.desk.N
    @property
    def fil(self):
        if not self.fd.fil: raise Wait("घोषणाएँ आ रही हैं")
        return self.fd.fil
    def Rs(self):
        r = getattr(self.ar, "Rs", None)
        if not r: raise Wait("रात के स्कैन के बाद")
        return r
    def allR(self): return [a for k, v in self.Rs().items() if k not in ("ml", "hunter") for a in v]
# ---------- order-book helpers ----------
def top(x, g, n=1): return sorted(((g(m), s, m) for s, m in x.books.items() if g(m) is not None), key=lambda z: -abs(z[0]))[:n]
def bk(g, txt, sign=lambda v: X.tanh(v)):
    """Engine over all watched books: the average reading and the share where it is strongest."""
    def f(x):
        A = [g(m) for m in x.books.values() if g(m) is not None]
        if not A: return None, "अभी ऐसी घटना नहीं हुई"
        v, s, m = top(x, g)[0]; return (float(np.mean([sign(a) for a in A])) if sign else None), f"{len(A)} शेयरों का औसत {np.mean(A):.2f}; सबसे ज़्यादा {s}: " + txt(m)
    return f
def count(g, yes, no="अभी किसी शेयर में नहीं दिखा", v=lambda m: 0.):
    def f(x):
        H = [(s, m) for s, m in x.books.items() if g(m)]
        return (float(np.mean([v(m) for _, m in H])), f"{', '.join(s for s, _ in H[:4])}: {yes(H[0][1])}") if H else (0., no)
    return f
# ---------- V2: one hundred modules ----------
def _deal(x, k):
    d = x.fd.deals
    if not d: raise Wait("deal की सूची आ रही है")
    R = {}
    for z in d.get(k) or []:
        try: q = float(z["qty"]) * float(z["watp"]) / 1e7
        except (TypeError, ValueError): continue
        a = R.setdefault(z["symbol"], [0., 0., set(), set()]); b = z["buySell"].upper().startswith("B"); a[0 if b else 1] += q; a[2 if b else 3].add(z["clientName"])
    return d.get("as_on_date"), R
def deals(k, nm):
    def f(x):
        d, R = _deal(x, k)
        if not R: return 0., f"{d}: कोई {nm} नहीं"
        s = max(R, key=lambda s: abs(R[s][0] - R[s][1])); g = max(R, key=lambda s: R[s][0]); b, c = sum(v[0] for v in R.values()), sum(v[1] for v in R.values()); two = sum(bool(v[2] & v[3]) for v in R.values()); return X.imbalance(b, c), f"{d}: {len(R)} शेयर; सबसे बड़ी ख़रीद {g} ₹{R[g][0]:,.0f} करोड़ ({next(iter(R[g][2]), '—')[:40]});" + (f" एकतरफ़ा सबसे ज़्यादा {s} ₹{R[s][0] - R[s][1]:+,.0f} करोड़;" if abs(R[s][0] - R[s][1]) > 1 else " हर सौदे में ख़रीदार और बेचने वाला दोनों सूची में, इसलिए शुद्ध शून्य;") + f" {two} शेयरों में वही नाम दोनों तरफ़ (दिन का कारोबार, जमा करना नहीं)"
    return f
def _part(x, who, kind="Future Index"):
    p = x.fd.part
    if not p: raise Wait("participant OI आ रहा है")
    g = lambda r: r[who][kind + " Long"] - r[who][kind + " Short"]; a = g(p[0][1]); b = g(p[1][1]) if len(p) > 1 else a; t = p[0][1][who]; return a, a - b, t[kind + " Long"] / max(t[kind + " Long"] + t[kind + " Short"], 1), p[0][0]
def m_part(x):
    F, dF, l, d = _part(x, "FII"); C, dC, lc, _ = _part(x, "Client"); return X.tanh((l - .5) * 2), f"{d:%d-%m} को index futures: FII {l * 100:.0f}% long ({dF:+,.0f} सौदे आज), आम ग्राहक {lc * 100:.0f}% long ({dC:+,.0f})"
def m_fii(x):
    f = x.E.desk.fii
    if not f: raise Wait("FII/DII का आँकड़ा आ रहा है")
    a, b = (float(next(z for z in f if z["category"].startswith(k))["netValue"]) for k in ("FII", "DII")); return X.tanh((a + b) / 5000), f"FII {a:+,.0f} करोड़, DII {b:+,.0f} करोड़ ({f[0]['date']})"
def m_futpos(x):
    F = x.fut; lb, sb, sc, lu = (sum(1 for z in F if z["p"] * a > 0 and z["oi"] * b > 0) for a, b in ((1, 1), (-1, 1), (1, -1), (-1, -1))); n = next((z for z in F if z["s"] == "NIFTY"), None); return X.imbalance(lb + .5 * sc, sb + .5 * lu), f"नई ख़रीद {lb}, नई बिक्री {sb}, short कटे {sc}, long कटे {lu} शेयर" + (f"; NIFTY OI {n['oi']:+.1f}%, basis {n['basis']:+.2f}%" if n else "")
def m_optpos(x):
    o = x.surf()[0]; C = o["C"]; a = max(C, key=lambda k: C[k]["CE"][2]); b = max(C, key=lambda k: C[k]["PE"][2]); ce, pe = (sum(C[k][t][2] for k in C) for t in ("CE", "PE")); return X.tanh((pe - ce) / max(abs(pe) + abs(ce), 1)), f"{o['e']}: सबसे ज़्यादा नया Call OI {a:.0f}, नया Put OI {b:.0f}; Put में {pe / 1e5:+,.0f} लाख, Call में {ce / 1e5:+,.0f} लाख"
def m_cross(x):
    A = [("NIFTY", x.nf["c"])] + [(D.COM[y][0], f["c"]) for y, (_, f) in x.E.comf.items()]; v = [(n, 100 * (c[-1] / c[-6] - 1)) for n, c in A]; return X.tanh(v[0][1] / 3), "5 दिन में: " + ", ".join(f"{n} {P(a)}" for n, a in v)
def m_hedge(x):
    (a, da, l, d), (p, dp, lp, _) = _part(x, "FII"), _part(x, "FII", "Option Index Put"); return X.tanh(-dp / 1e5), f"FII के index Put: शुद्ध {p:+,.0f} सौदे, आज {dp:+,.0f}; {'बचाव बढ़ा रहे हैं' if dp > 0 else 'बचाव घटा रहे हैं'}"
def m_conc(x):
    o = x.surf()[0]; C = o["C"]; t = sorted((C[k]["CE"][1] + C[k]["PE"][1] for k in C), reverse=True); return None, f"{o['e']}: {sum(t[:3]) / max(sum(t), 1) * 100:.0f}% OI सिर्फ़ 3 strikes पर"
def m_memory(x):
    """Days of the last two years whose five-day path looked like the present one, and what came next."""
    r = x.ret; s = r.std(); z = r[-5:] / s; W = np.lib.stride_tricks.sliding_window_view(r[:-1], 5)[:-5] / s; d = ((W - z) ** 2).sum(1); k = np.argsort(d)[:15]; y = [r[i + 5:i + 10].sum() for i in k]; return X.tanh(np.mean(y) / (s * 5 ** .5) * 2), f"ऐसी 5 दिन की चाल 15 बार पहले दिखी; उसके बाद 5 दिन में औसत {P(100 * np.mean(y))}, {sum(a > 0 for a in y)} बार ऊपर"
def m_oivel(x):
    q = list(x.fd.oi)
    if len(q) < 3: return m_optpos(x)
    a, b = q[max(0, len(q) - 8)], q[-1]; h = max((b[0] - a[0]) / 60, 1); d = sorted(((b[3][k][0] - a[3][k][0], k) for k in b[3] if k in a[3]), key=lambda z: -abs(z[0]))[:2]; return X.tanh(sum(v * -k[1] for v, k in d) / max(sum(abs(v) for v, _ in d), 1)), f"{h:.0f} मिनट में: " + ", ".join(f"{k[0]:.0f} {'CE' if k[1] > 0 else 'PE'} {v:+,.0f}" for v, k in d)
def m_oidiv(x): F = [z for z in x.fut if z["p"] * z["oi"] < 0 and abs(z["oi"]) > 4]; F.sort(key=lambda z: -abs(z["oi"])); return X.tanh(np.mean([np.sign(z["p"]) for z in F])) * .5 if F else 0., (f"{len(F)} शेयरों में भाव और OI उल्टे: " + ", ".join(f"{z['s']} (भाव {P(z['p'])}, OI {P(z['oi'])})" for z in F[:3])) if F else "कोई बड़ा उल्टा संकेत नहीं"
def m_surf(x): o = x.surf(); return None, "ATM IV: " + ", ".join(f"{z['e'][5:]} {z['atm'] * 100:.1f}%" for z in o[:4]) + f"; {sum(len(z['V']) for z in o)} strikes की सतह"
def skew(o): f = lambda q: o["V"][min(o["V"], key=lambda k: abs(k / o["F"] - q))]; return f(.97) - f(1.03)
def m_skew(x): o = x.surf(); o = o[min(1, len(o) - 1)]; s = skew(o); return X.tanh(-(s - .03) * 15), f"{o['e']}: 3% नीचे के Put का IV 3% ऊपर के Call से {s * 100:+.1f} अंक; {'गिरावट का डर ज़्यादा' if s > .04 else 'सामान्य'}"
def m_term(x): o = x.surf(); a, b = o[0]["atm"], o[min(3, len(o) - 1)]["atm"]; return X.tanh((b - a) * 10), f"पास की expiry {a * 100:.1f}%, दूर की {b * 100:.1f}%: {'शांत ढाँचा' if b >= a else 'पास में घबराहट, उल्टा ढाँचा'}"
def m_gmap(x): g = x.gex(); k = max(g, key=lambda k: abs(g[k])); up = max(g, key=lambda k: g[k]); return None, f"सबसे ज़्यादा gamma {k:.0f} पर (₹{abs(g[k]):,.0f} करोड़ प्रति 1%); ऊपर की दीवार {up:.0f}"
def m_dealer(x):
    g = x.gex(); t = sum(g.values()); return None, f"कुल gamma अनुमान ₹{t:+,.0f} करोड़ प्रति 1%: hedging चाल को {'दबा' if t > 0 else 'बढ़ा'} सकती है। मान्यता: dealer Call long, Put short"
def m_optliq(x):
    k = x.live(); R = [(v["ask"] - v["bid"]) / ((v["ask"] + v["bid"]) / 2) * 100 for z, v in k["C"].items() if v["bid"] > 0 and v["ask"] > v["bid"] and abs(z[0] / k["S"] - 1) < .01]
    if not R: raise Wait("bid/ask बाज़ार खुलने पर")
    return None, f"ATM के पास {len(R)} strikes में औसत spread {np.mean(R):.2f}%: {'आसानी से सौदा' if np.mean(R) < 1 else 'खर्च ज़्यादा'}"
def m_optodd(x):
    q = list(x.fd.oi)
    k = q[-1] if q else None
    if not k: raise Wait("live chain बाज़ार खुलने पर")
    R = sorted(((v[2] / max(v[0], 1), z, v) for z, v in k[3].items() if v[0] > 1000), key=lambda a: -a[0]); m = np.median([r[0] for r in R]); r = R[0]; return None, f"{r[1][0]:.0f} {'CE' if r[1][1] > 0 else 'PE'}: volume OI का {r[0]:.0f} गुना, आम strike {m:.0f} गुना"
def m_synth(x): o = x.surf()[0]; f = next((z for z in x.fut if z["s"] == "NIFTY"), None); return X.tanh((o["F"] / o["S"] - 1) * 100), f"Call और Put से बना futures {o['F']:,.0f}, NIFTY {o['S']:,.0f} (फ़र्क {o['F'] - o['S']:+.0f})" + (f"; असली futures का basis {f['basis']:+.2f}%" if f else "")
def pain(C): return min(C, key=lambda s: sum(max(0, s - k) * v["CE"][1] + max(0, k - s) * v["PE"][1] for k, v in C.items()))
def m_expiry(x): o = x.surf()[0]; p = pain(o["C"]); return X.tanh((p / o["S"] - 1) * 60), f"{o['e']} (बाकी {o['T'] * 365:.0f} दिन): max pain {p:.0f}, NIFTY से {p - o['S']:+.0f}; expected move ±{o['S'] * o['atm'] * o['T'] ** .5:.0f}"
def m_xexp(x):
    o = x.surf()
    if len(o) < 2: raise Wait("दूसरी expiry के भाव कम हैं")
    a, b = o[0], o[1]; f = math.sqrt(max((b["atm"] ** 2 * b["T"] - a["atm"] ** 2 * a["T"]) / (b["T"] - a["T"]), 0)); return None, f"दोनों expiry के बीच का forward IV {f * 100:.1f}%; पास का {a['atm'] * 100:.1f}%, अगला {b['atm'] * 100:.1f}%"
def ic(x, h=5): return {k: (np.mean([a for a, _ in v[h]]), np.mean([a for a, _ in v[h]]) / (np.std([a for a, _ in v[h]]) + 1e-9) * len(v[h]) ** .5) for k, v in x.factors().items() if h in v}
def m_fact(x): I = ic(x); k = max(I, key=lambda k: abs(I[k][1])); return None, f"5 factors जाँचे; अभी सबसे काम का: {k.replace('_', ' ')} (IC {I[k][0]:+.3f}, t {I[k][1]:+.1f})"
def m_decay(x): F = x.factors(); I = ic(x); k = max(I, key=lambda k: abs(I[k][1])); return None, f"{k.replace('_', ' ')} की ताक़त: " + ", ".join(f"{h} दिन {np.mean([a for a, _ in v]):+.3f}" for h, v in sorted(F[k].items()))
def m_regalpha(x):
    v = x.factors()["मोमेंटम"][5]; a, b = [i for i, m in v if m > 0], [i for i, m in v if m <= 0]; return None, f"मोमेंटम का IC: चढ़ते बाज़ार में {np.mean(a) if a else 0:+.3f} ({len(a)} हफ़्ते), गिरते में {np.mean(b) if b else 0:+.3f} ({len(b)})"
def _best(x, k):
    x.factors(); u, J = x.last; o = np.argsort(-J[k])[:5]; return [x.E.H.names[u[i]] for i in o]
def m_rank(x): return None, "मोमेंटम में सबसे आगे: " + ", ".join(_best(x, "मोमेंटम"))
def m_pairs(x):
    def f():
        s, _ = x.core(); C, _ = x.C(); N = x.E.H.names; Z = {a: C[N.index(a), -400:] for a in s}; return sorted(((X.coint(Z[a], Z[b]), a, b) for i, a in enumerate(s) for b in s[i + 1:]), key=lambda z: z[0]["t"])
    return x.once("pairs", f)
def m_stat(x): c, a, b = max(m_pairs(x)[:8], key=lambda z: abs(z[0]["z"])); return None, f"{a} और {b}: सामान्य फ़ासले से {c['z']:+.1f}σ दूर" + (f", आधी दूरी भरने में लगभग {c['hl']:.0f} दिन" if c["hl"] else "") + ". शेयर short करना delivery में संभव नहीं, इसलिए सिर्फ़ जानकारी"
def m_coin(x): R = m_pairs(x); k = sum(r[0]["t"] < -3.34 for r in R); c, a, b = R[0]; return None, f"{len(R)} जोड़ियों में {k} पक्के रिश्ते वाली; सबसे मज़बूत {a}-{b} (t {c['t']:.1f}, ज़रूरी −3.34)"
def m_resid(x): return None, "बाज़ार का असर हटाकर सबसे तेज़: " + ", ".join(_best(x, "अपनी_तेज़ी"))
def m_bayes(x):
    """Odds of an up session, starting from the base rate and moved by each independent-looking sign's own two-year record."""
    r = x.ret; c = x.nf["c"]; up = r[1:] > 0; p = up.mean(); S = {"कल की दिशा": (r[:-1] > 0), "20 दिन से ऊपर": (c[1:-1] > x.nf["e20"][1:-1]), "RSI 50 से ऊपर": x.nf["rsi"][1:-1] > 50}; now = [r[-1] > 0, c[-1] > x.nf["e20"][-1], x.nf["rsi"][-1] > 50]; o = math.log(p / (1 - p))
    for (k, s), z in zip(S.items(), now): a = (np.sum(up & (s == z)) + 5) / (np.sum(up) + 10); b = (np.sum(~up & (s == z)) + 5) / (np.sum(~up) + 10); o += .6 * math.log(a / b)
    q = 1 / (1 + math.exp(-o)); return (q - .5) * 2, f"अगले दिन ऊपर बंद होने की संभावना {q * 100:.0f}% (सामान्य {p * 100:.0f}%)"
def m_ens(x):
    v = [X.tanh(x.nf["c"][-1] / x.nf[k][-1] * 40 - 40) for k in ("e20", "e50", "e200")] + [m_bayes(x)[0], X.tanh(X.kalman(x.nf["c"][-250:])["slope"] * 500)]; return float(np.mean(v)), f"5 अलग तरीकों की राय: {sum(a > .1 for a in v)} ऊपर, {sum(a < -.1 for a in v)} नीचे"
def m_drift(x):
    R = x.Rs(); G = [(k, np.mean(v[-30:]) - np.mean(v[:-30]), len(v)) for k, v in R.items() if len(v) >= 80]
    if not G: raise Wait("काफ़ी सौदे नहीं")
    k, d, n = min(G, key=lambda z: z[1]); return None, f"{sum(g[1] < -.3 for g in G)} रणनीतियाँ हाल में कमज़ोर; सबसे ज़्यादा {x.ar.R[k]['n']}: {d:+.2f}R का फ़र्क"
def m_mult(x):
    I = [X.metrics(v) for v in x.Rs().values() if len(v) >= 20]; p = [1 - X.ncdf(m["t"]) for m in I]; return None, f"{len(p)} रणनीतियों में {sum(a < .05 for a in p)} अकेले पास दिखीं; गिनती का असर हटाकर {X.bh(p, .05)} बचीं"
def m_attr(x):
    B = x.ar.books()
    if not any(b["n"] or b["open"] for b in B.values()): return None, "एजेंटों का पहला सौदा होने के बाद दिखेगा"
    T = sorted(((b["eq"] - 2e6, k) for k, b in B.items()), reverse=True); return None, f"सबसे ज़्यादा जोड़ा {x.ar.R[T[0][1]]['n']} ₹{T[0][0]:+,.0f}; सबसे ज़्यादा घटाया {x.ar.R[T[-1][1]]['n']} ₹{T[-1][0]:+,.0f}"
def curve(x, s="RELIANCE"):
    r = x.fd.m1.get(s)
    if r is None or len(r) < 400: raise Wait("1 मिनट के भाव आ रहे हैं")
    m = ((r[:, 0] + 19800) % 86400 / 60 - 555).astype(int); v = np.zeros(375); [v.__setitem__(a, v[a] + b) for a, b in zip(m, r[:, 4]) if 0 <= a < 375]; return v / max(v.sum(), 1)
def m_vwap(x): v = curve(x); h = [v[a:b].sum() * 100 for a, b in ((0, 60), (60, 180), (180, 300), (300, 375))]; return None, f"volume का बँटवारा: पहला घंटा {h[0]:.0f}%, 10:15–12:15 {h[1]:.0f}%, 12:15–14:15 {h[2]:.0f}%, आख़िरी सवा घंटा {h[3]:.0f}%; बड़ा order इसी अनुपात में"
def order_(x):
    p = next((r for r in x.E.plan()), None) or next((r for r in (x.E.s.get("plan") or {}).get("rows", [])), None); return (p["s"], 100000., p.get("to", 5e8)) if p else ("RELIANCE", 100000., 8e9)
def m_twap(x): s, v, t = order_(x); return None, f"{s} में ₹{v:,.0f}: 10 बराबर हिस्से, हर 3 मिनट पर ₹{v / 10:,.0f}"
def m_pov(x): s, v, t = order_(x); return None, f"{s}: बाज़ार के 1% volume पर चलें तो ₹{v:,.0f} में लगभग {max(v / (t / 375 * .01), .1):.1f} मिनट"
def m_is(x):
    R = x.E.s.q("SELECT o.side s,SUM(f.qty*f.price)/SUM(f.qty) p,o.pid i,SUM(f.qty) q FROM fills f JOIN orders o ON o.id=f.oid GROUP BY o.id"); ref = {p["id"]: p for p in x.E.s.pos("MAIN", "OPEN") + x.E.s.pos("MAIN", "CLOSED")}; c = [r["s"] * (r["p"] / ref[r["i"]]["ref"] - 1) * 1e4 for r in R if r["s"] > 0 and r["i"] in ref and ref[r["i"]].get("ref")]
    if not c: return None, "मुख्य खाते में अभी कोई पूरा order नहीं; पहला order होते ही फ़ैसले के भाव से फ़र्क नपेगा"
    return None, f"{len(c)} orders: फ़ैसले के भाव से औसत {np.mean(c):+.1f} bp महँगे"
def m_slice(x):
    s, v, t = order_(x); m = x.F.get(s); w = X.almgren(v, .001, 2e-6, 1., 6); return None, f"{s}: 6 हिस्सों में {', '.join(f'{a * 100:.0f}%' for a in w)}" + (f"; एक बार में पहली कतार के 20% से ज़्यादा नहीं (₹{.2 * m['depr_'] / 5:,.0f})" if m else "")
def m_route(x): H = [(s, "रुककर" if m["spr"] > 1.2 and (m["fill"] or 0) > .5 and (m["adv"] or 0) >= 0 else "तुरंत") for s, m in x.books.items()]; return None, "limit लगाकर रुकना बेहतर: " + (", ".join(s for s, a in H if a == "रुककर") or "अभी किसी में नहीं") + "; बाकी में तुरंत"
def m_queue(x): return bk(lambda m: m["fill"], lambda m: f"सबसे अच्छे भाव पर limit order भरने की संभावना {m['fill'] * 100:.0f}% (लगभग 3 मिनट में)", None)(x)
def m_urg(x): R = top(x, lambda m: m["lam"] * m["ofi"] / max(m["n"], 1)); v, s, m = R[0]; return None, f"{s}: रुकने की लागत {abs(v):.2f} tick, spread {m['spt']:.1f} tick; {'जल्दी करें' if abs(v) > m['spt'] / 2 else 'रुक सकते हैं'}"
def m_sor(x):
    A = [s for s in x.ar.feats if s in MD.CORE]; Y = x.L.venue
    if not Y: raise Wait("NSE और BSE के भाव साथ में, बाज़ार खुलने पर")
    s, a, b = max(Y, key=lambda z: abs(z[1] / z[2] - 1)); return None, f"{s}: NSE {a:,.2f}, BSE {b:,.2f}; {'BSE सस्ता' if b < a else 'NSE सस्ता'}, फ़र्क {abs(a / b - 1) * 1e4:.1f} bp"
def m_tca(x):
    r = x.E.s.one("SELECT COUNT(*) n,SUM(fees) f,SUM(value) v FROM orders WHERE filled>0"); C = x.ar.P("CLOSED"); f = sum(p["fee"] for p in C); return None, (f"मुख्य खाता: {r['n']} orders, खर्च ₹{r['f'] or 0:,.0f} ({(r['f'] or 0) / max(r['v'] or 1, 1) * 1e4:.0f} bp); " if r and r["n"] else "") + f"एजेंट खाते: {len(C)} बंद सौदों पर ₹{f:,.0f} खर्च"
def m_fail(x): r = {z["status"]: z["n"] for z in x.E.s.q("SELECT status,COUNT(*) n FROM orders GROUP BY status")}; return (-1. if x.E.mis else None), f"पूरे {r.get('FILLED', 0)}, अधूरे {r.get('PARTIAL', 0)}, रद्द {r.get('CANCELLED', 0)}; मिलान {'में फ़र्क, नई एंट्री बंद' if x.E.mis else 'ठीक'}"
def wret(x, k, n=5): w = x.w(k); d = sorted(w); return 100 * (w[d[-1]] / w[d[-1 - n]] - 1), w[d[-1]]
def m_risk(x): a, v, t, u = (wret(x, k)[0] for k in ("ES=F", "^VIX", "^TNX", "DX-Y.NYB")); s = X.tanh(a / 2 - v / 20 - u / 2 + wret(x, "HG=F")[0] / 6); return s, f"5 दिन में: S&P {P(a)}, अमेरिकी VIX {P(v)}, डॉलर {P(u)}: {'जोखिम लेने का माहौल' if s > .15 else 'बचने का माहौल' if s < -.15 else 'मिला-जुला'}"
def wc(k, sg, what):
    def f(x): a, b = x.pair(k, n=60); c = float(np.corrcoef(a, b)[0, 1]); r, v = wret(x, k); return X.tanh(sg * r / 4), f"{MD.WORLD[k]} {v:,.2f}, 5 दिन में {P(r)}; NIFTY से 60 दिन का मेल {c:+.2f}. {what}"
    return f
def m_com(x): I = [(MD.WORLD[k], wret(x, k)[0], float(np.corrcoef(*x.pair(k, n=60))[0, 1])) for k in ("CL=F", "GC=F", "HG=F")]; return X.tanh(-I[0][1] / 8), "; ".join(f"{n} {P(r)} (NIFTY से मेल {c:+.2f})" for n, r, c in I)
CB = re.compile(r"\b(?:RBI|MPC|repo|Fed|FOMC|Powell|ECB|BoJ|rate (?:cut|hike|decision))\b", re.I); GEO = re.compile(r"\b(?:war|air ?strike|military|missile|sanction|tariff|border|conflict|ceasefire|Iran|Israel|Ukraine|Taiwan|Hormuz)\b", re.I)
def nw(R, no):
    def f(x): L = [z for z in x.news if R.search(z["t"])]; return (float(np.clip(np.mean([z["s"] for z in L]) * min(1, len(L) / 5), -1, 1)), f"{len(L)} ख़बरें; ताज़ा: {L[0]['t'][:110]}") if L else (0., no)
    return f
def m_lead(x):
    R = [(float(np.corrcoef(*x.pair(k, lag=1))[0, 1]), k) for k in ("ES=F", "^VIX", "DX-Y.NYB", "CL=F", "^N225", "^HSI", "^TNX")]; c, k = max(R, key=lambda z: abs(z[0])); r = wret(x, k, 1)[0]; return X.tanh(c * r * 2), f"अगले दिन के NIFTY का सबसे अच्छा सुराग: {MD.WORLD[k]} (मेल {c:+.2f}), जो पिछले सत्र में {P(r)}"
def m_geo(x):
    b = float(np.polyfit(*x.pair("CL=F", n=250), 1)[0]); v = nw(GEO, "तनाव की कोई ताज़ा ख़बर नहीं")(x); return v[0], v[1] + f". कच्चा तेल 10% उछले तो पुराने रिश्ते से NIFTY पर {b * 10:+.1f}%"
BADORD = re.compile(r"GST|appellate|penalt|demand|tribunal|court|tax|litigation", re.I); ORD = r"(?:receiv|bag|secur|award|won\b|win).{0,50}\b(?:orders?|contracts?|LOI|letter of (?:intent|award))|(?:purchase|work) order"
EV = (("order मिला", ORD), ("नतीजे", r"financial result|results"), ("पूँजी जुटाना", r"QIP|preferential|rights issue|fund rais|allotment"), ("अधिग्रहण", r"acqui|merger|amalgam|stake"), ("rating", r"rating"), ("इस्तीफ़ा/बदलाव", r"resign|cessation|appointment"), ("जुर्माना/मुक़दमा", r"penalt|order passed|litigation|fraud|GST"))
def evs(x):
    R = {}
    for z in x.fil:
        t = z["d"] + " " + z["w"]
        for n, p in EV:
            if re.search(p, t, re.I) and not (n == "order मिला" and BADORD.search(t)): R.setdefault(n, []).append(z); break
    return R
def m_ext(x): R = evs(x); return None, f"{len(x.fil)} घोषणाओं और {len(x.news)} ख़बरों से: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(R.items(), key=lambda z: -len(z[1]))[:4])
def m_nlp(x): N = x.news; p, q = sum(z["s"] > 0 for z in N), sum(z["s"] < 0 for z in N); return X.imbalance(p, q), f"{len(N)} शीर्षक पढ़े: {p} अच्छे, {q} बुरे, {len(N) - p - q} सामान्य (शब्दों के नियम से, AI model नहीं)"
def m_mom(x): N = x.news; t = time.time(); a, b = [z["s"] for z in N if t - z["at"] < 21600], [z["s"] for z in N if t - z["at"] >= 21600]; d = (np.mean(a) if a else 0) - (np.mean(b) if b else 0); return X.tanh(d), f"पिछले 6 घंटे का रुख {np.mean(a) if a else 0:+.2f}, उससे पहले {np.mean(b) if b else 0:+.2f}"
def fil(R, no, bad=None):
    def f(x): L = [z for z in x.fil if re.search(R, z["d"] + " " + z["w"], re.I) and not (bad and bad.search(z["d"] + " " + z["w"]))]; return None, (f"{len(L)}: " + "; ".join(f"{z['s']}: {z['w'][:90]}" for z in L[:2])) if L else no
    return f
def m_imp(x):
    """Shares with a filing whose price was watched: move after the news against the market."""
    S = x.S; 
    if S is None: raise Wait("इतिहास आ रहा है")
    N = {s: i for i, s in enumerate(x.E.H.names)}; r = x.rets()[:, -1]; m = np.median(r[S["U"][:, -1]]); L = [(100 * (r[N[z["s"]]] - m), z) for z in x.fil if z["s"] in N]
    if not L: return None, "घोषणा वाले शेयरों का भाव अभी नहीं"
    v, z = max(L, key=lambda a: abs(a[0])); return None, f"{len(L)} शेयर; सबसे बड़ा असर {z['s']} बाज़ार से {P(v)}: {z['d']}"
def m_rel(x): R = {}; [R.setdefault(z["src"], []).append(z["at"]) for z in x.news]; e = x.fd.err; return (-.5 if e else None), "स्रोत: NSE की घोषणा 1.0, " + ", ".join(f"{k} {.8 if k != 'Google' else .5} ({len(v)})" for k, v in R.items()) + (f"; रुके हुए: {', '.join(e)}" if e else "")
E_ = "अलग order नहीं दिखते, इसलिए स्तरों के बदलाव से अनुमान"
V2 = [
 ("A", "Ultra-Deep Order Book", [
  ("Order Lifecycle Tracker", "book", "दो झलकों के बीच जुड़ी, हटी और बिकी मात्रा", bk(lambda m: m["arr"] - m["can"], lambda m: f"हर सेकंड {m['arr']:,.0f} जुड़े, {m['can']:,.0f} हटे, {m['vol'] / m['span']:,.0f} बिके", None)),
  ("Queue Position Estimator", "book", "सामने की मात्रा ÷ खपने की गति", bk(lambda m: min(m["dnt"], 600), lambda m: f"bid की कतार {m['dnt']:.0f} सेकंड में, ask की {m['upt']:.0f} सेकंड में ख़त्म (अभी की गति से)", None)),
  ("Order Arrival Rate", "book", "प्रति सेकंड जुड़ी मात्रा", bk(lambda m: m["arr"], lambda m: f"{m['arr']:,.0f} शेयर प्रति सेकंड", None)),
  ("Cancellation Velocity", "book", "हटी मात्रा − बिकी मात्रा", bk(lambda m: m["can"], lambda m: f"{m['can']:,.0f} शेयर प्रति सेकंड बिना बिके हटे", None)),
  ("Bid-Ask Depth Imbalance", "book", "(Qb−Qa)÷(Qb+Qa), पाँच स्तर", bk(lambda m: m["imb"], lambda m: f"{m['imb']:+.2f}, {arrow(m['imb'])}")),
  ("Multi-Level Liquidity Gradient", "book", "दूर के स्तर ÷ पहला स्तर", bk(lambda m: m["grad"], lambda m: f"दूर के स्तरों पर पहले से {m['grad']:.1f} गुना मात्रा", None)),
  ("Order Persistence Analyzer", "book", "औसत depth ÷ हटने की गति", bk(lambda m: min(m["life"], 3600), lambda m: f"मात्रा औसतन {m['life']:.0f} सेकंड टिकती है", None)),
  ("Liquidity Replenishment Detector", "book", "जुड़ी ÷ हटी मात्रा, हर तरफ़", bk(lambda m: m["bid_back"] - m["ask_back"], lambda m: f"bid {m['bid_back']:.1f} गुना और ask {m['ask_back']:.1f} गुना लौटी")),
  ("Order Book Resilience", "book", "लौटी ÷ खपी मात्रा", bk(lambda m: m["rec"], lambda m: f"झटके के बाद {m['rec'] * 100:.0f}% मात्रा लौटी", lambda v: 0.)),
  ("Spoofing-Like Pattern Detector", "book", "बिना सौदे के आकर हटने वाली मात्रा", count(lambda m: m["flee"] > .6 and m["c2e"] > 5, lambda m: f"{m['flee'] * 100:.0f}% नई मात्रा तुरंत हटी। सिर्फ़ शक, सबूत नहीं")),
  ("Layering-Like Pattern Detector", "book", "3+ स्तर एक साथ बढ़ें और बिना सौदे हटें", count(lambda m: m["layer"] > 0, lambda m: f"{m['layer']} बार। सिर्फ़ जाँच के लिए निशान")),
  ("Hidden Liquidity Hypothesis Engine", "book", "बिक्री − दिखी हुई मात्रा, भाव वहीं रहे", bk(lambda m: m["hid"], lambda m: f"{m['hid'] * 100:.0f}% सौदे दिखी मात्रा से ज़्यादा हुए ({m['hidn']} बार)", None))]),
 ("B", "Institutional Trade Flow", [
  ("Aggressor Side Classifier", "book", "सौदे का भाव बनाम बीच का भाव (Lee-Ready)", bk(lambda m: m["aggr"] - .5, lambda m: f"{m['aggr'] * 100:.0f}% बार ख़रीदार ने पहल की", lambda v: X.tanh(3 * v))),
  ("Trade Initiation Analyzer", "book", "पहल की दिशा × volume", bk(lambda m: m["delta"], lambda m: f"शुद्ध पहल {m['delta']:+.2f}, {arrow(m['delta'])}")),
  ("Volume Delta Engine", "book", "ख़रीद − बिक्री volume", bk(lambda m: m["delta"] * m["vol"] / 1e3, lambda m: f"{m['delta'] * m['vol']:+,.0f} शेयर", lambda v: X.tanh(v / 50))),
  ("Cumulative Delta Engine", "book", "delta का जोड़ और उसकी दिशा", bk(lambda m: m["d2"], lambda m: f"कुल {m['delta']:+.2f}, दूसरे हिस्से में {m['d2']:+.2f} बदला")),
  ("Trade Size Distribution", "book", "90वाँ percentile ÷ बीच का", bk(lambda m: m["size"], lambda m: f"बड़े हिस्से आम से {m['size']:.1f} गुना", None)),
  ("Large Trade Cluster Detector", "book", "2σ से बड़े volume का समूह", bk(lambda m: m["bigside"] * min(m["big"], 3), lambda m: f"{m['big']} बड़े झोंके, दिशा {m['bigside']:+.2f}, लगातार {m['bigrow']}")),
  ("Block Trade Analyzer", "deals", "NSE की block सूची", deals("BLOCK_DEALS_DATA", "block deal")),
  ("Absorption Intelligence", "book", "एक तरफ़ा सौदे, भाव स्थिर, मात्रा लौटे", bk(X.absorb, lambda m: f"पहल {m['delta']:+.2f} पर भाव सिर्फ़ {m['mv']:+.0f} tick, ask {m['ask_back']:.1f} और bid {m['bid_back']:.1f} गुना लौटी")),
  ("Exhaustion Detector", "book", "delta दूसरे हिस्से में उल्टा", count(lambda m: abs(m["delta"]) > .2 and m["d2"] * m["delta"] < -.1, lambda m: f"{'ख़रीद' if m['delta'] > 0 else 'बिक्री'} थक रही है ({m['d2']:+.2f})", v=lambda m: -np.sign(m["delta"]) * .5)),
  ("Trade Burst Detector", "book", "ताज़ा volume का z", bk(lambda m: m["burst"], lambda m: f"ताज़ा volume सामान्य से {m['burst']:+.1f}σ", None)),
  ("Price Impact per Volume", "book", "भाव का बदलाव ~ शुद्ध volume", bk(lambda m: m["imp"], lambda m: f"पूरे volume जितनी एक तरफ़ा पहल पर {m['imp']:+.1f} tick", None)),
  ("Flow Divergence Engine", "book", "भाव और delta उल्टे", count(lambda m: m["mv"] * m["delta"] < 0 and abs(m["delta"]) > .15, lambda m: f"भाव {m['mv']:+.0f} tick पर पहल {m['delta']:+.2f}", v=lambda m: -np.sign(m["mv"]) * .4))]),
 ("C", "Liquidity और Market Impact", [
  ("Liquidity Heatmap Engine", "book", "सबसे बड़ी मात्रा का भाव", bk(lambda m: max(m["wall"], m["awall"]), lambda m: f"ख़रीद की दीवार ₹{m['wallp']:,.1f} ({m['wall']:.1f} गुना), बिक्री की ₹{m['awallp']:,.1f} ({m['awall']:.1f} गुना)", None)),
  ("Liquidity Vacuum Detector", "book", "depth सामान्य के 55% से कम", count(lambda m: m["depr"] < .55, lambda m: f"मात्रा सामान्य की {m['depr'] * 100:.0f}%")),
  ("Liquidity Migration Tracker", "book", "मात्रा का भार दूर या पास", bk(lambda m: -m["mig"], lambda m: f"bid का भार {abs(m['mig']):.2f} स्तर {'दूर' if m['mig'] > 0 else 'पास'} खिसका")),
  ("Sweep Detection Engine", "book", "एक झलक में 2+ tick और बड़ा volume", bk(lambda m: float(m["sweep"]), lambda m: f"{m['sweep']} बार कई स्तर एक साथ खपे", None)),
  ("Refill Speed Analyzer", "book", "85% depth लौटने का समय", bk(lambda m: None if m["rect"] is None else min(m["rect"], 900), lambda m: f"{m['rect']:.0f} सेकंड में लौटी" if m["rect"] < 1e6 else "अभी नहीं लौटी", None)),
  ("Spread Dynamics Engine", "book", "spread ÷ अपना सामान्य", bk(lambda m: m["spr"], lambda m: f"spread {m['sp']:.1f} bp, सामान्य का {m['spr']:.1f} गुना", None)),
  ("Depth Fragility Score", "book", "depth, spread, वापसी और रद्द का मिला अंक", bk(X.fragile, lambda m: f"{X.fragile(m) * 100:.0f}/100", None)),
  ("Market Impact Model", "book", "½ spread + λ × order ÷ depth", bk(lambda m: m["spt"] / 2 + abs(m["lam"]) * 1e5 / max(m["depr_"], 1), lambda m: f"₹1 लाख के order का असर लगभग {m['spt'] / 2 + abs(m['lam']) * 1e5 / max(m['depr_'], 1):.1f} tick; NSE का impact cost {m['ic']}%", None)),
  ("Slippage Forecast Engine", "book", "असर ÷ भाव", bk(lambda m: (m["spt"] / 2 + abs(m["lam"]) * 1e5 / max(m["depr_"], 1)) * m["tick"] / m["mid"] * 1e4, lambda m: f"₹1 लाख पर {(m['spt'] / 2 + abs(m['lam']) * 1e5 / max(m['depr_'], 1)) * m['tick'] / m['mid'] * 1e4:.1f} bp; ऐप हर सौदे में 10 bp काटता है", None)),
  ("Fill Probability Engine", "book", "bid पर रुके order की नकल", m_queue),
  ("Adverse Selection Detector", "book", "भरने के बाद भाव का बदलाव", bk(lambda m: m["adv"], lambda m: f"भरने के बाद भाव {m['adv']:+.1f} tick {'साथ' if m['adv'] > 0 else 'ख़िलाफ़'}", None)),
  ("Liquidity-adjusted Position Sizing", "eod", "रोज़ के कारोबार का 1%", lambda x: (None, (lambda s, v, t: f"{s}: रोज़ ₹{t / 1e7:,.0f} करोड़; 1% नियम से ₹{t * .01:,.0f} तक, ऐप की सीमा ₹{v:,.0f}")(*order_(x))))]),
 ("D", "Whale और Institutional Positioning", [
  ("Large Participant Footprint", "book", "बड़े झोंकों की दिशा", bk(lambda m: m["bigside"] if m["big"] else 0., lambda m: f"{m['big']} बड़े झोंके, {arrow(m['bigside'])}। नाम नहीं दिखता, सिर्फ़ अनुमान")),
  ("Participant Flow Inference", "part", "FII, DII, Pro, Client की शुद्ध स्थिति", m_part),
  ("Institutional Flow Tracker", "part", "एक दिन का बदलाव", lambda x: (X.tanh(_part(x, "FII")[1] / 2e4), "index futures में आज: " + ", ".join(f"{w} {_part(x, w)[1]:+,.0f}" for w in ("FII", "DII", "Pro", "Client")))),
  ("FII/DII Activity Analyzer", "part", "रोज़ का शुद्ध पैसा", m_fii),
  ("Bulk Deal Intelligence", "deals", "NSE की bulk सूची", deals("BULK_DEALS_DATA", "bulk deal")),
  ("Block Deal Intelligence", "deals", "NSE की block सूची", deals("BLOCK_DEALS_DATA", "block deal")),
  ("Futures Positioning Engine", "fo", "भाव × OI के चार खाने", m_futpos), ("Options Positioning Engine", "fo", "strike के हिसाब से नया OI", m_optpos),
  ("Cross-Asset Positioning", "eod", "NIFTY, सोना, चाँदी, तेल, गैस", m_cross), ("Hedging Activity Estimator", "part", "FII के index Put का बदलाव", m_hedge),
  ("Position Concentration Engine", "fo", "ऊपर के 3 strikes का हिस्सा", m_conc), ("Institutional Behaviour Memory", "eod", "मिलते-जुलते 15 पुराने दौर", m_memory)]),
 ("E", "Options और Derivatives Micro", [("Strike-wise OI Velocity", "chain", "OI का बदलाव प्रति मिनट", m_oivel), ("OI-Price Divergence", "fo", "भाव और OI उल्टे", m_oidiv), ("IV Surface Analyzer", "fo", "हर strike, हर expiry का IV", m_surf), ("Volatility Skew Monitor", "fo", "97% Put IV − 103% Call IV", m_skew), ("Volatility Term Structure", "fo", "पास बनाम दूर की expiry", m_term), ("Gamma Concentration Map", "fo", "gamma × OI, हर strike", m_gmap), ("Dealer Hedge Flow Estimator", "fo", "शुद्ध gamma × 1%", m_dealer), ("Options Liquidity Analyzer", "chain", "ATM के पास spread %", m_optliq), ("Options Flow Anomaly", "chain", "volume ÷ OI", m_optodd), ("Synthetic Futures Analyzer", "fo", "K + (C−P)e^rT", m_synth), ("Expiry Risk Engine", "fo", "max pain और expected move", m_expiry), ("Cross-Expiry Arbitrage Research", "fo", "forward IV", m_xexp)]),
 ("F", "Quantitative Alpha Discovery", [("Factor Discovery Engine", "eod", "rank IC, 20 हफ़्ते", m_fact), ("Alpha Decay Analyzer", "eod", "1, 5, 10, 20 दिन का IC", m_decay), ("Regime Conditional Alpha", "eod", "चढ़ते और गिरते बाज़ार का IC", m_regalpha), ("Cross-Sectional Ranking", "eod", "12−1 महीने की rank", m_rank), ("Statistical Arbitrage Engine", "eod", "जोड़ी का z", m_stat), ("Cointegration Engine", "eod", "Engle-Granger t", m_coin), ("Residual Momentum Engine", "eod", "बाज़ार हटाकर मोमेंटम", m_resid), ("Bayesian Signal Fusion", "eod", "log-odds का जोड़", m_bayes), ("Ensemble Model Engine", "eod", "5 तरीकों का औसत", m_ens), ("Online Drift Detection", "own", "हाल के 30 बनाम पुराने सौदे", m_drift), ("Multiple Testing Control", "own", "Benjamini-Hochberg 5%", m_mult), ("Alpha Attribution Engine", "own", "एजेंट के हिसाब से कमाई", m_attr)]),
 ("G", "Advanced Execution", [("VWAP Execution Optimizer", "m1", "दिन का volume curve", m_vwap), ("TWAP Execution Optimizer", "rule", "बराबर समय के हिस्से", m_twap), ("POV Execution Engine", "eod", "volume का तय %", m_pov), ("Implementation Shortfall Optimizer", "own", "भरा भाव − फ़ैसले का भाव", m_is), ("Adaptive Order Slicing", "rule", "Almgren-Chriss", m_slice), ("Passive/Aggressive Router", "book", "spread, भरने की संभावना, उल्टा असर", m_route), ("Queue-aware Execution", "book", "कतार की नकल", m_queue), ("Execution Urgency Engine", "book", "λ × OFI बनाम spread", m_urg), ("Broker Quality Analyzer", "none", "broker के असली fills", lambda x: (_ for _ in ()).throw(No("असली broker के orders चाहिए; ऐप Paper Mode में है"))), ("Smart Order Routing", "book", "NSE बनाम BSE का भाव", m_sor), ("Post-Trade TCA", "own", "खर्च ÷ सौदे की रकम", m_tca), ("Execution Failure Recovery", "own", "अधूरे order, मिलान", m_fail)]),
 ("H", "Global Macro और Cross-Market", [("Global Risk-on/Risk-off Engine", "world", "S&P, VIX, डॉलर, ताँबा", m_risk), ("Currency-Market Correlation", "world", "60 दिन का मेल", wc("INR=X", -1, "रुपया कमज़ोर होना आमतौर पर दबाव")), ("Bond Yield Intelligence", "world", "60 दिन का मेल", wc("^TNX", -1, "ब्याज बढ़े तो विदेशी पैसा घटता है")), ("Commodity Transmission Engine", "world", "तेल, सोना, ताँबा", m_com), ("Central Bank Event Analyzer", "news", "RBI/Fed की ख़बर", nw(CB, "RBI या Fed की कोई ताज़ा ख़बर नहीं")), ("Macro Surprise Engine", "none", "असली − अनुमानित आँकड़ा", lambda x: (_ for _ in ()).throw(No("अर्थशास्त्रियों के अनुमान (consensus) का मुफ़्त स्रोत नहीं है"))), ("Cross-Market Lead-Lag Engine", "world", "एक दिन पहले का मेल", m_lead), ("Geopolitical Risk Scenario Engine", "news", "ख़बर + तेल का असर", m_geo)]),
 ("I", "News, Alternative Data और Events", [("News Event Extraction", "fil", "घटना के प्रकार", m_ext), ("Financial NLP Engine", "news", "वित्तीय शब्दों के नियम", m_nlp), ("Sentiment Momentum Engine", "news", "6 घंटे बनाम पहले", m_mom), ("Earnings Call Intelligence", "fil", "call और transcript की सूचना", fil(r"earnings call|conference call|transcript|con\.? ?call|analyst.{0,20}meet", "अभी किसी earnings call की सूचना नहीं")), ("Corporate Filing Intelligence", "fil", "ताज़ा घोषणाएँ", lambda x: (None, f"{len(x.fil)} घोषणाएँ; ताज़ा {x.fil[0]['s']}: {x.fil[0]['w'][:120]}")), ("Supply Chain Intelligence", "fil", "order और supply की घोषणाएँ", fil(ORD + r"|supply agreement", "order मिलने की कोई ताज़ा घोषणा नहीं", BADORD)), ("Event Impact Attribution", "fil", "बाज़ार से अलग चाल", m_imp), ("Information Reliability Scorer", "own", "स्रोत का भरोसा", m_rel)])]
# ---------- V3: thirty ultra-micro engines, six mechanisms, fifteen models ----------
def hk(x):
    r = x.day("RELIANCE"); v = r[:, 4]; t = (r[v > np.percentile(v, 80), 0] - r[0, 0]) / 60; h = X.hawkes(t, (r[-1, 0] - r[0, 0]) / 60 + 1)
    if not h: raise Wait("काफ़ी घटनाएँ नहीं")
    return h, len(t)
def m_hawkes(x): h, n = hk(x); return None, f"RELIANCE में {n} बड़े मिनट; {h['n'] * 100:.0f}% पिछले झोंके से पैदा हुए" + (", यानी झोंके झुंड में आते हैं" if h["n"] > .3 and h["gain"] > 2 else ", यानी लगभग बेतरतीब")
def m_point(x): h, n = hk(x); return None, f"बिना असर वाली दर {h['mu'] * 60:.1f} प्रति घंटा; एक झोंके का असर {.69 / h['b']:.1f} मिनट में आधा"
def m_rv(x): r = np.diff(np.log(x.day()[:, 3])); s = r.std() * math.sqrt(375 * 252) * 100; return None, f"NIFTY की 1 मिनट से नापी सालाना चाल {s:.1f}%; VIX {x.E.vix or 0:.1f}"
def m_jump(x):
    a = x.day(); c = a[::5, 3]; J = X.jumps(np.diff(np.log(c)))
    if not J: raise Wait("दिन अभी शुरू हुआ है")
    return (X.tanh(J["big"] * 300) if J["z"] > 3 else 0.), f"चाल का {J['share'] * 100:.0f}% झटकों से (z {J['z']:.1f}, 3 से ऊपर पक्का); सबसे बड़ा 5 मिनट {P(100 * J['big'], 2)}"
def m_xi(x):
    a, b = x.day(), x.day("HDFCBANK"); n = min(len(a), len(b)) - 1; r, s = np.diff(np.log(a[-n - 1:, 3])), np.diff(np.log(b[-n - 1:, 3])); c0, c1 = np.corrcoef(s, r)[0, 1], np.corrcoef(s[:-1], r[1:])[0, 1]; return None, f"HDFCBANK की चाल से NIFTY का मेल उसी मिनट {c0:+.2f}, अगले मिनट {c1:+.2f}"
def m_noise(x): r = np.diff(np.log(x.day()[:, 3])); q = np.diff(np.log(x.day()[::5, 3])); a = float(np.corrcoef(r[1:], r[:-1])[0, 1]); return None, f"1 मिनट की चाल 5 मिनट वाली की {r.var() * 5 / max(q.var(), 1e-12):.2f} गुना; पिछले मिनट से मेल {a:+.2f} ({'शोर ज़्यादा' if a < -.05 else 'शोर कम'})"
V3 = [
 ("A3", "Matching Engine और Price Formation", [("Matching Priority Intelligence", "rule", "NSE: पहले भाव, फिर समय", lambda x: (None, "NSE और BSE में बेहतर भाव पहले, बराबर भाव पर पहले आया order पहले")), ("Queue Depletion Predictor", "book", "कतार ÷ खपने की गति", bk(lambda m: math.log(max(m["dnt"], .1) / max(m["upt"], .1)), lambda m: f"ask {m['upt']:.0f} और bid {m['dnt']:.0f} सेकंड में ख़त्म; {'ऊपर' if m['upt'] < m['dnt'] else 'नीचे'} की कतार पहले टूटे")), ("Microprice Engine", "book", "(Ask×Qb+Bid×Qa)÷(Qb+Qa)", bk(lambda m: m["micro"], lambda m: f"उचित भाव बीच से spread का {m['micro'] * 100:+.0f}%", lambda v: X.tanh(3 * v))), ("Tick Size Impact Engine", "book", "spread ÷ tick", bk(lambda m: m["spt"], lambda m: f"tick ₹{m['tick']}, spread {m['spt']:.0f} tick" + (" (tick ही सीमा है)" if m["spt"] < 1.5 else ""), None)), ("Order Event Sequencer", "book", "समय और volume का क्रम", lambda x: (None, f"{x.fd.seen:,} झलकें, {x.fd.dup} दोहराई या उल्टे क्रम की हटाई, {x.fd.gap} जगह बीच में कमी")), ("Price Discovery Engine", "book", "भाव ~ OFI का R²", bk(lambda m: m["r2"], lambda m: f"भाव की {m['r2'] * 100:.0f}% चाल order flow से समझ आती है", None))]),
 ("B3", "Hidden Liquidity और Order Behaviour", [("Iceberg Replenishment Inference", "book", "भाव वहीं, सौदे होते रहें", bk(lambda m: float(m["hidn"]), lambda m: f"{m['hidn']} बार दिखी मात्रा से ज़्यादा बिका पर भाव नहीं हिला", None)), ("Reserve Liquidity Estimator", "book", "ज़्यादा बिकी ÷ कुल", bk(lambda m: m["hid"] * m["vol"], lambda m: f"लगभग {m['hid'] * m['vol']:,.0f} शेयर छिपी मात्रा का अनुमान", None)), ("Order Modification Fingerprint", "book", "एक साथ जुड़ना और हटना", bk(lambda m: min(m["arr"], m["can"]) / max(m["arr"], m["can"], 1), lambda m: f"{min(m['arr'], m['can']) / max(m['arr'], m['can'], 1) * 100:.0f}% बदलाव जगह बदलने जैसे", None)), ("Cancellation-to-Execution Ratio", "book", "हटी ÷ बिकी", bk(lambda m: m["c2e"], lambda m: f"हर बिके शेयर पर {m['c2e']:.1f} हटे", None)), ("Fleeting Liquidity Detector", "book", "अगली झलक में हटी नई मात्रा", bk(lambda m: m["flee"], lambda m: f"{m['flee'] * 100:.0f}% नई मात्रा टिकी नहीं", None)), ("Passive Liquidity Provider Analyzer", "book", "दोनों तरफ़ लौटती मात्रा", bk(lambda m: min(m["bid_back"], m["ask_back"]), lambda m: f"दोनों तरफ़ कम से कम {min(m['bid_back'], m['ask_back']):.1f} गुना लौटी", None))]),
 ("C3", "Order Flow और Market Pressure", [("Multi-Level OFI", "book", "पाँच स्तर का OFI ÷ depth", bk(lambda m: m["ofi"], lambda m: f"{m['ofi']:+.2f}, {arrow(m['ofi'])}")), ("Event-Based OFI", "book", "पहले स्तर का OFI, हर बदलाव", bk(lambda m: m["ofi1"], lambda m: f"{m['ofi1']:+.2f}")), ("Queue Imbalance Persistence", "book", "एक ही तरफ़ लगातार झलकें", bk(lambda m: np.sign(m["imb"]) * m["run"] / 10, lambda m: f"{m['run']} झलकों से {arrow(m['imb'])}")), ("Order Flow Acceleration", "book", "दूसरा हिस्सा − पहला", bk(lambda m: m["acc"], lambda m: f"{m['acc']:+.2f}")), ("Trade-to-Quote Ratio", "book", "सौदे वाली ÷ बदलाव वाली झलकें", bk(lambda m: m["t2q"], lambda m: f"{m['t2q']:.2f}", None)), ("Price Response Elasticity", "book", "tick प्रति OFI", bk(lambda m: m["lam"], lambda m: f"depth जितने एक तरफ़ा flow पर {m['lam']:.1f} tick", None))]),
 ("D3", "Market Resilience और Liquidity Shock", [("Liquidity Shock Detector", "book", "depth एक झलक में 40% घटे", bk(lambda m: float(m["shocks"]), lambda m: f"{m['shocks']} झटके", None)), ("Book Recovery Time Engine", "book", "85% लौटने का समय", bk(lambda m: None if m["rect"] is None else min(m["rect"], 900), lambda m: f"{min(m['rect'], 900):.0f} सेकंड", None)), ("Spread Shock Detector", "book", "spread 2 गुना", count(lambda m: m["spr"] >= 2, lambda m: f"spread सामान्य का {m['spr']:.1f} गुना")), ("Depth Recovery Analyzer", "book", "लौटी ÷ खपी", bk(lambda m: m["rec"], lambda m: f"{m['rec'] * 100:.0f}% लौटी", None)), ("One-Sided Pressure Engine", "book", "bid और ask अपने सामान्य से", bk(lambda m: m["bidr"] - m["askr"], lambda m: f"bid सामान्य का {m['bidr']:.1f}, ask {m['askr']:.1f} गुना")), ("Market Fragility Predictor", "book", "मिला हुआ नाज़ुकता अंक", count(lambda m: X.fragile(m) > .5, lambda m: f"नाज़ुक {X.fragile(m) * 100:.0f}/100: छोटा order भी भाव हिला सकता है", "सब शेयरों की किताब मज़बूत"))]),
 ("E3", "High-Frequency Statistics", [("Hawkes Process Engine", "m1", "झोंके से झोंका: likelihood", m_hawkes), ("Point Process Intelligence", "m1", "दर और असर का आधा जीवन", m_point), ("Realized Volatility Engine", "m1", "√Σr²", m_rv), ("Jump Detection Engine", "m1", "realized − bipower", m_jump), ("Cross-Impact Engine", "m1", "एक का दूसरे पर असर", m_xi), ("Microstructure Noise Filter", "m1", "1 बनाम 5 मिनट", m_noise)])]
def m_auc(x):
    a = x.fd.auc
    if not a or not a["rows"]: raise Wait("सुबह 9:08 के बाद")
    R = a["rows"]; g = float(np.median([r["g"] for r in R[:50]])); i = float(np.mean([r["i"] for r in R[:50]])); u = max(R[:80], key=lambda r: abs(r["un"]) * 1.); return X.tanh(g), f"{a['at']}: बड़े 50 शेयरों का बीच का gap {P(g, 2)}, order का झुकाव {i:+.2f}; सबसे ज़्यादा बचे order {u['s']} (₹{u['un']:+,.1f} करोड़)"
def m_lat(x):
    if not x.fd.lat: raise Wait("बाज़ार खुलने पर")
    L = list(x.fd.lat); return None, f"NSE के समय से औसत {np.median(L):.0f} सेकंड देर, सबसे ज़्यादा {max(L):.0f}; दोहराव {x.fd.dup}, बीच की कमी {x.fd.gap}। यह तेज़ (HFT) सौदे के लायक नहीं"
def m_metao(x): return count(lambda m: m["bigrow"] >= 2 or abs(m["delta"]) > .35 and m["run"] > 10, lambda m: f"एक ही तरफ़ लगातार हिस्से (पहल {m['delta']:+.2f}, {m['run']} झलकें): बड़ा order टुकड़ों में हो सकता है", v=lambda m: np.sign(m["delta"]) * .5)(x)
def m_casc(x):
    r = x.nf["c"][-1] / x.nf["c"][-6] - 1; v = (x.E.vix or 15) / 15; f = np.mean([X.fragile(m) for m in x.F.values()]) if x.F else 0; F = [z for z in x.fut if z["p"] < -1 and z["oi"] < -4]; s = float(np.clip(max(0, -r * 12) + max(0, v - 1) + f * .5 + len(F) / 100, 0, 1)); return -s, f"ज़बरदस्ती बिकवाली का ख़तरा {s * 100:.0f}/100; {len(F)} शेयरों में गिरावट के साथ सौदे कट रहे"
MECH = [("M", "Market के छिपे तंत्र", [("Opening & Closing Auction Intelligence", "auc", "IEP, बचे हुए order", m_auc), ("Latency & Feed Synchronization Intelligence", "book", "NSE का समय − मिलने का समय", m_lat), ("Cross-Instrument Price Discovery", "m1", "भारी शेयर बनाम NIFTY", m_xi), ("Metaorder & Execution Footprint Intelligence", "book", "लगातार एक तरफ़ा हिस्से", m_metao), ("Dynamic Hedging Feedback Intelligence", "fo", "gamma × चाल", m_dealer), ("Forced Liquidation Cascade Intelligence", "fo", "गिरावट, VIX, नाज़ुकता, OI", m_casc)])]
def m_mark(x): r = x.day("RELIANCE"); v = r[:, 4]; k = v > np.percentile(v, 80); d = np.sign(np.diff(r[:, 3], prepend=r[0, 3])); return X.tanh(np.mean(d[k])), f"{k.sum()} बड़े मिनट: {np.sum(d[k] > 0)} ऊपर, {np.sum(d[k] < 0)} नीचे; औसत आकार आम मिनट का {v[k].mean() / max(np.median(v), 1):.1f} गुना"
def m_hmm(x): h = x.once("hmm", lambda: X.hmm(x.ret[-500:])); return (h["calm"] - .5) * 1., f"शांत दौर की संभावना {h['calm'] * 100:.0f}%; शांत में रोज़ {h['sd'][0] * 100:.1f}%, उथल-पुथल में {h['sd'][1] * 100:.1f}% चाल"
def m_kal(x): k = x.once("kal", lambda: X.kalman(x.nf["c"][-300:])); return X.tanh(k["slope"] * 400), f"NIFTY का उचित भाव {k['fair']:,.0f}, अभी {x.nf['c'][-1]:,.0f}; ढाल रोज़ {k['slope'] * 100:+.2f}%"
def m_ss(x): k = x.once("kal", lambda: X.kalman(x.nf["c"][-300:])); h = m_hmm(x); return X.tanh(k["slope"] * 400) * (.5 + .5 * abs(h[0])), f"हालत: {'चढ़ता' if k['slope'] > 0 else 'गिरता'}, {'शांत' if h[0] > 0 else 'उथल-पुथल'}; पिछले सत्र की चाल अनुमान से {k['z']:+.1f}σ"
def m_kyle(x): 
    C, U = x.C(); V = np.nan_to_num(x.E.H.X[5]).astype(float); r = np.abs(x.rets()); u = U[:, -1]; a, b = (np.median(np.mean(r[u][:, -k:] / np.maximum(V[u][:, -k:] / 1e9, 1e-3), 1)) for k in (10, 250)); return None, f"पूरे बाज़ार में ₹100 करोड़ के सौदे पर औसत चाल साल भर के सामान्य की {a / b:.2f} गुना ({'नाज़ुक' if a / b > 1.25 else 'सामान्य' if a / b > .8 else 'गहरा'} बाज़ार)" + (f"; live λ {np.mean([m['lam'] for m in x.F.values()]):.1f} tick" if x.F else "")
def m_vpin(x):
    r = x.day("RELIANCE"); v = r[:, 4]; T = v.sum() / 40; s = np.diff(np.log(r[:, 3]), prepend=np.log(r[0, 3])); z = np.array([X.ncdf(a / (s.std() + 1e-12)) for a in s]); c = np.cumsum(v) / max(T, 1); k = np.minimum(c.astype(int), 39); b = np.array([(v[k == i] * (2 * z[k == i] - 1)).sum() for i in range(40)]); t = np.array([v[k == i].sum() for i in range(40)]); q = np.abs(b).sum() / max(t.sum(), 1); return None, f"RELIANCE में एक तरफ़ा बहाव {q:.2f} (0 संतुलित, 1 पूरा एक तरफ़ा), 40 volume हिस्सों से"
def m_ga(x): g = x.once("garch", lambda: X.garch(x.ret[-500:])); return None, f"कल की अनुमानित चाल {g['next'] * 100:.2f}% (साल भर का औसत {g['long'] * 100:.2f}%); असर का टिकाऊपन {g['pers']:.2f}"
def m_evt(x):
    e = X.evt(x.ret[-500:]); return None, f"NIFTY में 100 में 1 दिन {e['v99'] * 100:.1f}% या ज़्यादा, 1000 में 1 दिन {e['v999'] * 100:.1f}% गिरावट; पूँछ {'मोटी' if e['xi'] > .1 else 'सामान्य'} ({e['xi']:+.2f})"
def m_cop(x): R = [(X.taildep(*x.pair(k)[::-1]), k) for k in ("ES=F", "CL=F", "^NSEBANK", "GC=F")]; return None, "NIFTY के सबसे बुरे 10% दिनों में साथ गिरे: " + ", ".join(f"{MD.WORLD[k]} {v * 100:.0f}%" for v, k in R)
def m_net(x): s, r = x.core(120); c = np.corrcoef(r); np.fill_diagonal(c, 0); w, v = np.linalg.eigh(np.maximum(c, 0)); k = np.abs(v[:, -1]); return None, f"बड़े {len(s)} शेयरों के जाल का केंद्र {s[int(np.argmax(k))]}; औसत मेल {c.sum() / (len(s) * (len(s) - 1)):.2f}। यह मेल का graph है, neural network नहीं"
def m_rl(x): R = x.L.rl; T = {k: v for k, v in R.items() if v[1] >= 30}; return None, ("सीखी नीति: " + "; ".join(f"spread {k}: {'रुकें' if v[0] > 0 else 'तुरंत'} ({v[0]:+.1f} tick, {v[1]} बार)" for k, v in sorted(T.items()))) if T else "नीति सीख रहा है: रुककर ख़रीदना या तुरंत, किससे सस्ता पड़ा (30 उदाहरण चाहिए)"
def m_optx(x): w = X.almgren(1, .001, 2e-6, 1., 6); return None, f"{', '.join(f'{a * 100:.0f}%' for a in w)}: छोटे order के लिए जल्दी निपटाना बेहतर, इसलिए ऐप 2% volume तक एक बार में भरता है"
def m_ac(x): s, v, t = order_(x); return None, f"{s} में ₹{v:,.0f} रोज़ के कारोबार का {v / t * 100:.4f}%: असर नगण्य, देर का जोखिम बड़ा"
MODEL = [("Q", "Hedge Fund और HFT के मॉडल", [("Hawkes Processes · Event Intensity Agent", "m1", "स्वयं-उत्तेजित घटनाएँ", m_hawkes), ("Marked Point Processes · Trade Event Agent", "m1", "घटना, आकार और दिशा", m_mark), ("Hidden Markov Models · Regime Intelligence Agent", "eod", "2 छिपी हालत, Baum-Welch", m_hmm), ("Kalman Filters · Fair Value Agent", "eod", "स्तर और ढाल", m_kal), ("State-Space Models · Market State Agent", "eod", "Kalman + HMM", m_ss), ("Optimal Execution Models · Execution Optimizer", "rule", "असर बनाम देरी", m_optx), ("Almgren-Chriss Model · Impact Optimization Agent", "eod", "sinh curve", m_ac), ("Kyle's Lambda · Price Impact Agent", "eod", "|r| ÷ कारोबार, live ΔP=λQ", m_kyle), ("VPIN-style Flow Toxicity · Toxic Flow Research Agent", "m1", "volume हिस्से, 40", m_vpin), ("Bayesian Filtering · Bayesian Intelligence Agent", "eod", "log-odds", m_bayes), ("GARCH-family Models · Volatility Agent", "eod", "GARCH(1,1)", m_ga), ("Extreme Value Theory · Tail Risk Agent", "eod", "Pareto पूँछ", m_evt), ("Copula Models · Dependency Risk Agent", "world", "निचली पूँछ का मेल", m_cop), ("Graph Neural Networks · Market Network Agent", "eod", "मेल का graph, केंद्रीयता", m_net), ("Reinforcement Learning · Execution Learning Agent", "book", "दो विकल्प, इनाम = बचा tick", m_rl)])]
# ---------- V1: the five specialists' inner modules ----------
def sw(f, n=5):
    h, l = f["h"], f["l"]; m = len(h); H = [i for i in range(n, m - n) if h[i] == h[i - n:i + n + 1].max()]; L = [i for i in range(n, m - n) if l[i] == l[i - n:i + n + 1].min()]; return H, L
def s_trend(x): f = x.nf; H, L = sw(f); a, b = f["h"][H[-1]] > f["h"][H[-2]], f["l"][L[-1]] > f["l"][L[-2]]; return (a + b - 1.), f"NIFTY: {'ऊँचा' if a else 'नीचा'} शिखर, {'ऊँचा' if b else 'नीचा'} तला"
def s_swing(x): f = x.nf; H, L = sw(f); return None, f"आख़िरी पक्का शिखर {f['h'][H[-1]]:,.0f}, तला {f['l'][L[-1]]:,.0f}"
def s_bos(x): f = x.nf; H, L = sw(f); c = f["c"][-1]; u, d = c > f["h"][H[-1]], c < f["l"][L[-1]]; return float(u) - float(d), "शिखर के ऊपर बंद: BOS" if u else "तले के नीचे बंद: BOS नीचे" if d else "ढाँचा अभी नहीं टूटा"
def s_choch(x):
    f = x.nf; H, L = sw(f); c = f["c"][-1]; dn = f["h"][H[-1]] < f["h"][H[-2]] and f["l"][L[-1]] < f["l"][L[-2]]; up = f["h"][H[-1]] > f["h"][H[-2]] and f["l"][L[-1]] > f["l"][L[-2]]; return (1., "गिरावट में शिखर टूटा: CHoCH ऊपर") if dn and c > f["h"][H[-1]] else (-1., "तेज़ी में तला टूटा: CHoCH नीचे") if up and c < f["l"][L[-1]] else (0., "रुख पलटने का निशान नहीं")
def s_phase(x): r = x.E.regime or {}; return (.5 if r.get("ok") else -.3), f"{r.get('name', '—')}; दक्षता {r.get('eff', '—')}, {r.get('breadth', '—')}% शेयर मज़बूत"
def ad(x):
    f = x.nf; C, U = x.C(); u = np.where(U[:, -1])[0]; H = x.E.H.X; o, c, v = (H[k][u][:, -20:] for k in (0, 3, 4)); a = np.nansum(np.where(c > o, v, 0), 1); b = np.nansum(np.where(c <= o, v, 0), 1); rg = C[u, -20:].max(1) / C[u, -20:].min(1) - 1; q = (a - b) / np.maximum(a + b, 1); return [x.E.H.names[u[i]] for i in np.argsort(-q) if rg[i] < .1 and q[i] > .25], [x.E.H.names[u[i]] for i in np.argsort(q) if rg[i] < .1 and q[i] < -.25]
def s_acc(x): a, b = x.once("ad", lambda: ad(x)); return X.imbalance(len(a), len(b)), f"तंग दायरे में ख़रीद जमा होती: {len(a)} शेयर ({', '.join(a[:4])}). अनुमान, पक्का नहीं"
def s_dis(x): a, b = x.once("ad", lambda: ad(x)); return -X.imbalance(len(b), len(a)), f"तंग दायरे में बिक्री निकलती: {len(b)} शेयर ({', '.join(b[:4])}). अनुमान, पक्का नहीं"
def s_comp(x): q = x.nf["sq"]; p = float((q[-250:] < q[-1]).mean()); return None, f"NIFTY का दायरा साल के {p * 100:.0f}% दिनों से चौड़ा" + (": सिकुड़ा हुआ, बड़ी चाल बन सकती है" if p < .2 else "")
def s_exp(x): a = x.nf["atr"]; r = a[-1] / a[-21]; return None, f"रोज़ की चाल 20 दिन पहले की {r:.2f} गुना: {'फैल रही' if r > 1.1 else 'सिकुड़ रही' if r < .9 else 'स्थिर'}"
def s_sr(x): f = x.nf; H, L = sw(f); c = f["c"][-1]; u = sorted(f["h"][i] for i in H[-12:] if f["h"][i] > c)[:1]; d = sorted((f["l"][i] for i in L[-12:] if f["l"][i] < c), reverse=True)[:1]; return None, f"पास की रुकावट {u[0]:,.0f}" * bool(u) + ", " * bool(u and d) + (f"सहारा {d[0]:,.0f}" if d else "")
def s_mtf(x): c = x.nf["c"]; w, m = c[::-1][::5][::-1], c[::-1][::21][::-1]; a = [c[-1] > c[-21:].mean(), w[-1] > w[-10:].mean(), m[-1] > m[-10:].mean()]; return sum(a) / 1.5 - 1, "दिन, हफ़्ता, महीना: " + ", ".join("ऊपर" if z else "नीचे" for z in a)
def s_fake(x): R = [r for r in (x.E.s.get("plan") or {}).get("rows", []) if r.get("ag")]; k = [r["s"] for r in R if any(a["n"] == "Fake Breakout" and a["v"] < 0 for a in r["ag"])]; return None, f"आज के {len(R)} संकेतों में {len(k)} में नकली breakout के लक्षण" + (f": {', '.join(k[:4])}" if k else "")
def vixrank(x): w = x.w("^INDIAVIX"); v = np.array([w[k] for k in sorted(w)][-250:] + ([x.E.vix] if x.E.vix else [])); return v[-1], (v[-1] - v.min()) / (v.max() - v.min()), float((v < v[-1]).mean())
def s_ivr(x): v, r, p = vixrank(x); return None, f"India VIX {v:.1f}: IV Rank {r * 100:.0f}, Percentile {p * 100:.0f}: ऑप्शन {'महँगे' if p > .7 else 'सस्ते' if p < .3 else 'सामान्य'}"
def o1(x): return x.surf()[0]
def s_gr(x): o = o1(x); g = X.greeks(o["S"], o["a"], o["T"], o["atm"], 1); return None, f"{o['a']:.0f} CE: Delta {g['delta']:.2f}, Gamma {g['gamma']:.4f}, Theta {g['theta']:.1f}, Vega {g['vega']:.1f}, Vanna {g['vanna']:.4f}, Charm {g['charm']:.4f}"
def s_exposure(k, nm):
    def f(x): o = o1(x); v = sum(X.greeks(o["S"], K, o["T"], s, cp)[k] * o["C"][K][t][1] for K, s in o["V"].items() for cp, t in ((1, "CE"), (-1, "PE"))) * (o["S"] if k == "delta" else 1) / 1e7; return None, f"{o['e']} के सब सौदों का {nm} ₹{v:,.0f} करोड़ (किसके पास है, पता नहीं)"
    return f
def s_chain(x): o = o1(x); C = o["C"]; return None, f"{o['e']}: Call की दीवार {max(C, key=lambda k: C[k]['CE'][1]):.0f}, Put की {max(C, key=lambda k: C[k]['PE'][1]):.0f}"
def s_pcr(x): C = o1(x)["C"]; p = sum(v["PE"][1] for v in C.values()) / max(sum(v["CE"][1] for v in C.values()), 1); return X.tanh(p - 1), f"PCR {p:.2f}"
def s_rv(x): r = x.ret; return None, f"असली चाल: 10 दिन {r[-10:].std() * 1587:.1f}%, 20 दिन {r[-20:].std() * 1587:.1f}%, 60 दिन {r[-60:].std() * 1587:.1f}%"
def s_expb(x): c = x.nf["c"]; w = np.abs(np.diff(np.log(c[-250:][::5]))) * 100; return None, f"पिछले साल 5 दिन में NIFTY औसतन {w.mean():.1f}% चला; 80% बार {np.quantile(w, .8):.1f}% के अंदर"
def s_vr(x): g = X.garch(x.ret[-500:]); v = vixrank(x)[0]; return None, f"VIX {v:.1f} बनाम GARCH {g['next'] * 1587:.1f}%: बेचने वाले को {v - g['next'] * 1587:+.1f} अंक का फ़ासला"
def s_pay(x): o = o1(x); a = o["a"]; b = min(o["C"], key=lambda k: abs(k - a - 200)); d = o["C"][a]["CE"][0] - o["C"][b]["CE"][0]; return a, b, d
def s_payoff(x): a, b, d = s_pay(x); return None, f"{a:.0f}/{b:.0f} Call spread: ज़्यादा से ज़्यादा नुकसान {d:.0f}, फ़ायदा {b - a - d:.0f} अंक"
def s_be(x): a, b, d = s_pay(x); o = o1(x); q = X.ncdf((math.log(o["S"] / (a + d)) + (.06 - o["atm"] ** 2 / 2) * o["T"]) / (o["atm"] * o["T"] ** .5)); return None, f"बराबरी का भाव {a + d:,.0f}; वहाँ से ऊपर रहने की संभावना {q * 100:.0f}%"
def s_build(x): a, b, d = s_pay(x); r = (b - a - d) / max(d, 1); return None, f"1:2 नियम पर {'पास' if r >= 2 else 'फ़ेल'}: 1:{r:.1f}"
def q_dist(x): r = x.ret[-500:]; z = (r - r.mean()) / r.std(); return None, f"NIFTY की रोज़ की चाल: तिरछापन {np.mean(z ** 3):+.2f}, मोटी पूँछ {np.mean(z ** 4):.1f} (सामान्य 3)"
def q_reg(x): c = np.log(x.nf["c"][-60:]); k = np.arange(60); a, b = np.polyfit(k, c, 1); e = c - a * k - b; r2 = 1 - e.var() / c.var(); return X.tanh(a * 500) * r2, f"60 दिन की रेखा रोज़ {a * 100:+.2f}%, R² {r2:.2f}"
def q_corr(x): s, r = x.core(120); c = np.corrcoef(r); i = np.triu_indices(len(s), 1); k = int(np.argmax(c[i])); return None, f"सबसे ज़्यादा साथ {s[i[0][k]]}-{s[i[1][k]]} {c[i][k]:.2f}; औसत {c[i].mean():.2f}"
def q_cov(x): s, r = x.core(120); S = .8 * np.cov(r) + .2 * np.diag(np.var(r, 1)); w = np.linalg.solve(S, np.ones(len(s))); w = np.maximum(w, 0); w /= w.sum(); k = np.argsort(-w)[:3]; return None, "सबसे कम उतार-चढ़ाव वाला मेल: " + ", ".join(f"{s[i]} {w[i] * 100:.0f}%" for i in k)
def q_mc(x): r = x.ret[-500:]; g = np.random.default_rng(len(r)); q = np.exp(g.choice(r, (4000, 10)).sum(1)); c = x.nf["c"][-1]; return None, f"10 दिन बाद NIFTY 80% बार {c * np.quantile(q, .1):,.0f} से {c * np.quantile(q, .9):,.0f} के बीच (4000 नकली रास्ते)"
def q_fc(x): k = X.kalman(x.nf["c"][-300:]); c = x.nf["c"][-1]; s = x.ret[-60:].std() * 5 ** .5; return X.tanh(k["slope"] * 400), f"5 दिन का अनुमान {c * math.exp(5 * k['slope']):,.0f}, ±{c * s:,.0f} की अनिश्चितता के साथ"
def q_hyp(x): r = x.ret[-250:]; t = r.mean() / r.std() * len(r) ** .5; return None, f"साल भर का औसत रोज़ {r.mean() * 100:+.3f}%, t {t:+.1f}: {'शून्य से अलग' if abs(t) > 2 else 'शून्य से अलग साबित नहीं'}"
def q_boot(x): a, b, p = X.boot(x.allR()); return None, f"सब रणनीतियों की असली औसत कमाई 90% भरोसे से {a:+.2f}R से {b:+.2f}R के बीच"
def q_adf(x): a, b = X.adf(np.log(x.nf["c"][-400:])), X.adf(x.ret[-400:]); return None, f"NIFTY का भाव {'स्थिर' if a < -2.86 else 'स्थिर नहीं'} (t {a:.1f}), रोज़ की चाल {'स्थिर' if b < -2.86 else 'स्थिर नहीं'} (t {b:.1f})"
def q_ac(x): r = x.ret[-250:]; a = [float(np.corrcoef(r[k:], r[:-k])[0, 1]) for k in (1, 2, 5)]; return X.tanh(a[0] * np.sign(r[-1]) * 3), f"एक दिन का दूसरे से मेल: 1 दिन {a[0]:+.2f}, 2 दिन {a[1]:+.2f}, 5 दिन {a[2]:+.2f} (±0.13 तक संयोग)"
def ac(x): return x.once("acc", x.E.account)
def g_trade(x): L = RK.limits(); P_ = x.E.open(); return None, f"मुख्य खाता: एक शेयर में ₹{L['trade']:,.0f} तक; सबसे बड़ा खुला जोखिम ₹{max([p.get('risk', 0) for p in P_] or [0]):,.0f}"
def g_port(x): L = RK.limits(); r = RK.open_risk(x.E.open()); return -r / L["open"] * .5, f"खुला जोखिम ₹{r:,.0f} / ₹{L['open']:,.0f}"
def g_exp(x): a = ac(x); O = x.ar.P(); return None, f"मुख्य खाते में ₹{a['used']:,.0f} लगे; एजेंट खातों में {len(O)} सौदे"
def g_corr(x):
    O = [p for p in x.ar.P() if p["mkt"] == "EQ"]; s = list(dict.fromkeys(p["sym"] for p in O + x.E.open()))[:12]
    if len(s) < 2: return None, "मेल नापने के लिए दो सौदे चाहिए"
    v = max((x.E.corr(a)(dict(sym=b)), a, b) for i, a in enumerate(s) for b in s[i + 1:]); return -max(0, v[0] - .5), f"सबसे ज़्यादा मेल {v[1]}-{v[2]} {v[0]:.2f}"
def g_liq(x): O = [p for p in x.ar.P() if p["mkt"] == "EQ" and p["sym"] in x.ar.feats]; R = [(p["q"] * p["px"] / max(np.mean(x.ar.feats[p["sym"]]["c"][-60:] * x.ar.feats[p["sym"]]["v"][-60:]), 1), p["sym"]) for p in O]; return None, f"सबसे भारी सौदा {max(R)[1]}: रोज़ के कारोबार का {max(R)[0] * 100:.2f}%" if R else "शेयर का कोई खुला सौदा नहीं"
def g_gap(x): f = x.nf; g = np.abs(f["o"][1:] / f["c"][:-1] - 1)[-250:]; return None, f"NIFTY का रात का gap: औसत {g.mean() * 100:.2f}%, साल का सबसे बड़ा {g.max() * 100:.1f}%"
def g_vol(x): v = x.E.vix or 0; return X.tanh((15 - v) / 10), f"India VIX {v:.1f}; 25 से ऊपर जोखिम आधा, 35 से ऊपर नई एंट्री बंद"
def g_conc(x): R = {}; [R.__setitem__(p["sym"], R.get(p["sym"], 0) + 1) for p in x.ar.P()]; k = max(R, key=R.get) if R else None; return None, f"{len(R)} अलग नाम; सबसे ज़्यादा एजेंट {k} में ({R[k]})" if k else "कोई खुला सौदा नहीं"
def g_dd(x): a = ac(x); return -a["dd"] * 20, f"शिखर से {a['dd'] * 100:.2f}% नीचे; चेतावनी 2%, रोक 3%"
def g_stress(x):
    O = x.ar.P(); e = x.E.open(); L = [("NIFTY −5%", -.05), ("NIFTY −10%", -.10)]; T = sum(p["q"] * p["px"] for p in O if p["mkt"] == "EQ") + sum(p["have"] * p.get("mark", p["entry"]) for p in e if p["mkt"] == "EQ"); return None, f"शेयरों में ₹{T:,.0f}: " + ", ".join(f"{n} पर ₹{T * k * 1.2:,.0f}" for n, k in L) + " (stop से पहले)"
def g_scen(x): b = float(np.polyfit(*x.pair("ES=F", n=250), 1)[0]); c = float(np.polyfit(*x.pair("CL=F", n=250), 1)[0]); return None, f"अमेरिका 3% गिरे तो NIFTY {b * -3:+.1f}%, तेल 10% चढ़े तो {c * 10:+.1f}% (साल भर के रिश्ते से)"
def g_veto(x): D_ = x.E.s.get("dec") or []; return None, f"हाल के {len(D_)} फ़ैसलों में {sum(d['act'] == 'VETO' for d in D_)} Risk Guardian ने रोके; कोई एजेंट इसे बदल नहीं सकता"
def use(n): return ("@", n)
V1 = [("S1", "Market Structure Agent", [("Trend Structure Analyzer", "eod", "शिखर और तले", s_trend), ("Swing High/Low Detector", "eod", "5 bar के शिखर", s_swing), ("Break of Structure Detector", "eod", "बंद भाव शिखर पार", s_bos), ("Change of Character Detector", "eod", "उल्टी दिशा का पहला BOS", s_choch), ("Market Phase Classifier", "eod", "औसत, दक्षता, breadth", s_phase), ("Accumulation Detector", "eod", "तंग दायरा + चढ़ते दिन का volume", s_acc), ("Distribution Detector", "eod", "तंग दायरा + गिरते दिन का volume", s_dis), ("Compression Detector", "eod", "Bollinger चौड़ाई", s_comp), ("Expansion Detector", "eod", "ATR का बदलाव", s_exp), ("Support/Resistance Engine", "eod", "पास के शिखर, तले", s_sr), ("Multi-Timeframe Synchronization", "eod", "दिन, हफ़्ता, महीना", s_mtf), ("False Breakout Verification", "own", "volume, बंद भाव, दूरी", s_fake)]),
 ("S2", "Institutional Footprint Agent", [("Order Book Imbalance", "book", "", use("Bid-Ask Depth Imbalance")), ("Bid-Ask Pressure", "book", "", use("One-Sided Pressure Engine")), ("Volume Delta", "book", "", use("Volume Delta Engine")), ("Cumulative Volume Delta", "book", "", use("Cumulative Delta Engine")), ("Absorption Detection", "book", "", use("Absorption Intelligence")), ("Liquidity Sweep Detection", "book", "", use("Sweep Detection Engine")), ("Large Trade Detection", "book", "", use("Large Trade Cluster Detector")), ("Trade Aggression Analysis", "book", "", use("Aggressor Side Classifier")), ("Open Interest Change Analysis", "fo", "", use("Futures Positioning Engine")), ("Futures Basis Analysis", "fo", "futures ÷ spot", lambda x: (X.tanh(np.mean([z["basis"] for z in x.fut])), f"औसत basis {np.mean([z['basis'] for z in x.fut]):+.2f}%; {sum(z['basis'] < 0 for z in x.fut)} में उल्टा")), ("Liquidity Concentration", "book", "", use("Liquidity Heatmap Engine")), ("Market Impact Estimation", "book", "", use("Market Impact Model"))]),
 ("S3", "Options Intelligence Agent", [("Options Chain Analyzer", "fo", "सबसे बड़ा OI", s_chain), ("Greeks Calculator", "fo", "Black-Scholes", s_gr), ("Implied Volatility Engine", "fo", "", use("IV Surface Analyzer")), ("Realized Volatility Engine (दिन)", "eod", "10, 20, 60 दिन", s_rv), ("IV Rank and Percentile", "world", "साल भर का VIX", s_ivr), ("Skew Analysis", "fo", "", use("Volatility Skew Monitor")), ("Term Structure Analysis", "fo", "", use("Volatility Term Structure")), ("Gamma Exposure Estimation", "fo", "", use("Dealer Hedge Flow Estimator")), ("Delta Exposure", "fo", "delta × OI", s_exposure("delta", "Delta")), ("Vega Exposure", "fo", "vega × OI", s_exposure("vega", "Vega (1 अंक IV)")), ("Theta Decay Analysis", "fo", "theta × OI", s_exposure("theta", "रोज़ का Theta")), ("Put-Call Analysis", "fo", "Put OI ÷ Call OI", s_pcr), ("Open Interest Analysis", "fo", "", use("Options Positioning Engine")), ("Max Pain Research", "fo", "", use("Expiry Risk Engine")), ("Expiry Behaviour Research", "eod", "5 दिन की चाल", s_expb), ("Strategy Payoff Calculator", "fo", "expiry पर हिसाब", s_payoff), ("Breakeven Calculator", "fo", "N(d2)", s_be), ("Spread Construction Engine", "fo", "1:2 जाँच", s_build), ("Volatility Regime Detection", "eod", "VIX बनाम GARCH", s_vr)]),
 ("S4", "Quant Intelligence Agent", [("Probability Distribution Engine", "eod", "तिरछापन, मोटाई", q_dist), ("Regression Engine", "eod", "60 दिन की रेखा", q_reg), ("Correlation Engine", "eod", "120 दिन", q_corr), ("Covariance Engine", "eod", "सिकोड़ा हुआ Σ, न्यूनतम जोखिम", q_cov), ("Bayesian Inference", "eod", "", use("Bayesian Signal Fusion")), ("Monte Carlo Simulation", "eod", "4000 रास्ते", q_mc), ("Time-Series Forecasting", "eod", "Kalman ढाल", q_fc), ("Hypothesis Testing", "eod", "t जाँच", q_hyp), ("Bootstrap Testing", "own", "400 बार दोबारा चुनाव", q_boot), ("Stationarity Testing", "eod", "Dickey-Fuller", q_adf), ("Autocorrelation Analysis", "eod", "1, 2, 5 दिन", q_ac), ("Volatility Modeling", "eod", "", use("GARCH-family Models · Volatility Agent")), ("Tail Risk Analysis", "eod", "", use("Extreme Value Theory · Tail Risk Agent")), ("Regime Detection", "eod", "", use("Hidden Markov Models · Regime Intelligence Agent"))]),
 ("S5", "Risk Guardian Agent", [("Trade-Level Risk", "own", "₹1,000 सीमा", g_trade), ("Portfolio-Level Risk", "own", "₹5,000 सीमा", g_port), ("Exposure Limits", "own", "लगी पूँजी", g_exp), ("Correlation Risk", "own", "60 दिन का मेल", g_corr), ("Liquidity Risk", "own", "सौदा ÷ कारोबार", g_liq), ("Gap Risk", "eod", "रात का gap", g_gap), ("Volatility Risk", "own", "VIX की सीमा", g_vol), ("Concentration Risk", "own", "एक नाम में कितने", g_conc), ("Counterparty Risk", "none", "broker और clearing", lambda x: (_ for _ in ()).throw(No("असली पैसा और broker जुड़ने पर ही लागू"))), ("Execution Risk", "own", "", use("Execution Failure Recovery")), ("Drawdown Monitoring", "own", "शिखर से गिरावट", g_dd), ("Stress Testing", "own", "−5%, −10%", g_stress), ("Scenario Testing", "world", "अमेरिका, तेल", g_scen), ("Independent Trade Veto", "own", "15 जाँच", g_veto)])]
PARTS = V2 + V3 + MECH + MODEL + V1
INDEX = {}
for g, gn, M in PARTS:
    for i, m in enumerate(M): INDEX.setdefault(m[0], f"{g}-{i + 1:02d}")
# ---------- master agents: a name, what it is for, and the engines that report to it ----------
TEAM = dict(whale=("Institutional और Whale विभाग (Department 21)", [("Institutional Footprint Agent", "Order Book Imbalance,Multi-Level OFI,Volume Delta Engine,Absorption Intelligence"), ("Whale Activity Detection Agent", "Large Trade Cluster Detector,Large Participant Footprint,Trade Size Distribution"), ("Large Order Behaviour Agent", "Large Trade Cluster Detector,Metaorder & Execution Footprint Intelligence"), ("Order Absorption Agent", "Absorption Intelligence,Exhaustion Detector,Iceberg Replenishment Inference"), ("Liquidity Manipulation Detection Agent", "Spoofing-Like Pattern Detector,Layering-Like Pattern Detector,Fleeting Liquidity Detector"), ("Smart Money Flow Inference Agent", "Participant Flow Inference,Institutional Flow Tracker,Futures Positioning Engine"), ("FII/DII Intelligence Agent", "FII/DII Activity Analyzer,Institutional Flow Tracker"), ("Block & Bulk Deal Agent", "Bulk Deal Intelligence,Block Deal Intelligence"), ("Futures Positioning Agent", "Futures Positioning Engine,OI-Price Divergence,Futures Basis Analysis"), ("Options Dealer Exposure Agent", "Dealer Hedge Flow Estimator,Gamma Concentration Map,Options Positioning Engine"), ("Cross-Market Flow Agent", "Cross-Asset Positioning,Cross-Market Lead-Lag Engine,Global Risk-on/Risk-off Engine"), ("Institutional Accumulation Agent", "Accumulation Detector,Order Book Resilience"), ("Institutional Distribution Agent", "Distribution Detector,Exhaustion Detector"), ("Large Participant Behaviour Memory Agent", "Institutional Behaviour Memory"), ("Institutional Activity Verification Agent", "Flow Divergence Engine,OI-Price Divergence,Information Reliability Scorer")]),
 lab=("Market Mechanics Intelligence Lab", [("MM-001 Matching Engine Agent", "Matching Priority Intelligence,Order Event Sequencer"), ("MM-002 Microprice Agent", "Microprice Engine,Tick Size Impact Engine"), ("MM-003 Queue Dynamics Agent", "Queue Depletion Predictor,Queue Imbalance Persistence,Queue Position Estimator"), ("MM-004 Hidden Liquidity Agent", "Hidden Liquidity Hypothesis Engine,Iceberg Replenishment Inference,Reserve Liquidity Estimator"), ("MM-005 Order Flow Physics Agent", "Multi-Level OFI,Event-Based OFI,Order Flow Acceleration,Price Response Elasticity"), ("MM-006 Event Intensity Agent", "Hawkes Process Engine,Point Process Intelligence,Trade Burst Detector"), ("MM-007 Market Resilience Agent", "Order Book Resilience,Book Recovery Time Engine,Depth Recovery Analyzer,Liquidity Shock Detector"), ("MM-008 Market Impact Agent", "Market Impact Model,Slippage Forecast Engine,Price Impact per Volume"), ("MM-009 Metaorder Inference Agent", "Metaorder & Execution Footprint Intelligence,Large Trade Cluster Detector"), ("MM-010 Cross-Asset Mechanics Agent", "Cross-Instrument Price Discovery,Cross-Impact Engine,Synthetic Futures Analyzer,Dynamic Hedging Feedback Intelligence"), ("MM-011 Auction Mechanics Agent", "Opening & Closing Auction Intelligence"), ("MM-012 Market Surveillance Agent", "Spoofing-Like Pattern Detector,Layering-Like Pattern Detector,Market Fragility Predictor,Forced Liquidation Cascade Intelligence")]),
 rnd=("15 Research Agents", [("Exchange Matching Mechanics Research Agent", "Matching Priority Intelligence,Tick Size Impact Engine"), ("Market Data Forensics Agent", "Latency & Feed Synchronization Intelligence,Order Event Sequencer"), ("Order Event Sequence Agent", "Order Event Sequencer,Order Lifecycle Tracker"), ("Queue Priority Research Agent", "Queue Position Estimator,Fill Probability Engine"), ("Microstructure Noise Research Agent", "Microstructure Noise Filter"), ("Hidden Liquidity Research Agent", "Hidden Liquidity Hypothesis Engine,Reserve Liquidity Estimator"), ("Market Resilience Research Agent", "Order Book Resilience,Refill Speed Analyzer"), ("Price Impact Calibration Agent", "Price Impact per Volume,Kyle's Lambda · Price Impact Agent"), ("Metaorder Research Agent", "Metaorder & Execution Footprint Intelligence"), ("High-Frequency Statistical Agent", "Realized Volatility Engine,Hawkes Process Engine"), ("Cross-Instrument Lead-Lag Agent", "Cross-Impact Engine,Cross-Market Lead-Lag Engine"), ("Auction Price Discovery Agent", "Opening & Closing Auction Intelligence"), ("Volatility Jump Research Agent", "Jump Detection Engine"), ("Market Fragmentation Agent", "Smart Order Routing"), ("Microstructure Model Validation Agent", "Multiple Testing Control,Online Drift Detection,Price Discovery Engine")]))
SCEN = [("Potential Absorption", "ख़रीद बहुत, भाव नहीं चढ़ रहा", lambda x: [s for s, m in x.books.items() if m["delta"] > .25 and m["mv"] <= 1 and m["ask_back"] > .9], "सामने काफ़ी बिकवाली है। breakout और पलटाव दोनों संभव"),
 ("Liquidity Fragility", "गिरावट से पहले मात्रा घट रही", lambda x: [s for s, m in x.books.items() if m["bidr"] < .7 and m["spr"] > 1.2 and m["bid_back"] < 1 and m["delta"] < 0], "नीचे की तरफ़ झटका बड़ा हो सकता है: चेतावनी"),
 ("Cross-Market Divergence", "Futures और cash अलग चल रहे", lambda x: [z["s"] for z in x.fut if z["basis"] < -.15 and z["p"] > .5 or z["basis"] > .9 and z["p"] < -.5][:6], "पहले पुष्टि, फिर सौदा"),
 ("Order Book Instability", "अचानक बहुत order हटे", lambda x: [s for s, m in x.books.items() if m["depr"] < .6 and m["c2e"] > 3 and m["spr"] > 1.1], "मात्रा कम हो रही है; हटना अपने आप में ग़लत काम का सबूत नहीं"),
 ("Hedging Feedback", "ऑप्शन की hedging का दबाव", lambda x: ["NIFTY"] if sum(x.gex().values()) < 0 and abs(x.ret[-1]) > .007 else [], "gamma उल्टी हो तो चाल तेज़ हो सकती है")]
