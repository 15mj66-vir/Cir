"""Analysis tools, departments 21 to 30: futures, option chain, option strategies, time, other markets, macro, sectors, execution, risk, AI and automation. The form is analt1.py's. Option numbers come from the exchange's closing file, or from the live chain of the option desk where it has one."""
import datetime as dt, math
import numpy as np
import algog as OG, chartx as X, data as D, dept as G, quant as Q
from analctx import No, rs, sg, w1, up, pc, pp, cr, yn, corr, Nc
from analt1 import raid, vclu, absor, oconf, z2, large
from analt2 import rec, need, hmm, tq, bqs, RW, over, oos, dd
T = {}
def dep(no, *L): T[no] = [(L[i], L[i + 1]) for i in range(0, len(L), 2)]
n0 = lambda x: f"{x:,.0f}"
# ---------- 21 futures ----------
def fst(q): f = q.fut[0]; return f"expiry {f[0]:%d-%m-%Y}, 1 लॉट {q.lot} ({cr(q.lot * f[1])} का सौदा), भाव {rs(f[1])}, OI {n0(f[2] / max(q.lot, 1))} लॉट"
def basis(q): f = q.fut[0]; s = q.fo["S"] or q.px; return f[1] / s - 1, max((f[0] - q.D[-1]).days, 1)
def carry(q):
    """The premium as a yearly rate. In the last week of a contract a few paise look like a big rate, so the next month's contract speaks then."""
    f = next((f for f in q.fut if (f[0] - q.D[-1]).days >= 8), q.fut[0]); return (f[1] / (q.fo["S"] or q.px) - 1) * 365 / max((f[0] - q.D[-1]).days, 1)
def curve(q): F = q.fut; return F if len(F) > 1 else (_ for _ in ()).throw(No("दूर के future का भाव नहीं"))
def quad(q): f = q.fut; o = sum(x[2] for x in f); d = sum(x[3] for x in f); return 100 * d / max(o - d, 1), 100 * (q.c[-1] / q.c[-2] - 1)
QN = {(1, 1): ("नई ख़रीद (long buildup)", 1), (-1, 1): ("नई बिक्री (short buildup)", -1), (-1, -1): ("पुरानी ख़रीद कटी (long unwinding)", 0), (1, -1): ("पुरानी बिक्री कटी (short covering)", 0)}
def quadn(q): o, p = quad(q); n, s = QN[1 if p >= 0 else -1, 1 if o >= 0 else -1] if abs(o) > 1 else ("OI लगभग वही, नया पैसा किसी तरफ़ नहीं", 0); return s, f"सब expiry मिलाकर OI {o:+.1f}%, भाव {p:+.1f}%: {n}", n
def is_(q, k): v, w, n = quadn(q); return (v if k in n else 0), ("हाँ: " if k in n else "नहीं: ") + w
def roll(q): F = curve(q); a, b = F[0][2], sum(f[2] for f in F[1:]); n = (F[0][0] - q.D[-1]).days; c = F[1][1] / F[0][1] - 1; return f"अगले महीनों में {100 * b / max(a + b, 1):.0f}% OI जा चुका, expiry में {n} दिन; आगे ले जाने का खर्च {pp(c, 2)}"
def exb(q):
    P = []
    for i in range(21, q.n - 1):
        d = q.D[i]; nx = q.D[i + 1]
        if d.month != (d + dt.timedelta(7)).month and d.weekday() == (3 if q.s == "SENSEX" else 1): P.append(i)          # the last Tuesday of a month, the monthly expiry since September 2025
    if len(P) < 5: raise No("महीने की expiry के दिन कम")
    a = np.mean([abs(q.c[i] / q.c[i - 1] - 1) for i in P]); b = np.mean(abs(q.r[-250:])); return f"{len(P)} महीने की expiry (आख़िरी {'गुरुवार' if q.s == 'SENSEX' else 'मंगलवार'}) पर औसत चाल {pc(a)}, आम दिन {pc(b)}"
def fdiv(q): F = q.fut[0]; o, p = quad(q); c = carry(q); s = 1 if p < 0 and c > .08 else -1 if p > 0 and c < 0 else 0; return s, f"भाव {p:+.1f}%, future का सालाना premium {pp(c)}: " + ("spot गिरा पर future में भरोसा" if s > 0 else "spot चढ़ा पर future में भरोसा नहीं" if s < 0 else "दोनों साथ")
def fflow(q):
    if q.idx: r = q.m5["r"]; return (r["V"].get("oi", 0), r["W"]["oi"]) if r and "oi" in r["V"] else (_ for _ in ()).throw(No("index future का चलता data Dhan जुड़ने और बाज़ार खुलने पर"))
    f = q.fut[0]; return 0, f"future में {n0(f[4])} contract, OI में बदलाव {f[3] / max(q.lot, 1):+,.0f} लॉट (दिन के अंत की फ़ाइल)"
def fhedge(q): c, _, a, b = q.co(); s = np.cov(a[-120:], b[-120:]); be = s[0, 1] / s[1, 1]; import algo as AL; L = q.E.algo.lots.get("NIFTY") or 65; N = q.base[1][-1]; return 0, f"₹10 लाख के {q.s} पर NIFTY future के {1e6 * be / (L * N):.2f} लॉट बेचने से बाज़ार का जोखिम कटे (beta {be:.2f}); अपनी चाल का {100 * (1 - c * c):.0f}% फिर भी खुला"
def fbias(q): v, w, n = quadn(q); c = carry(q); s = v + sg(c, .08) - (c < 0); return sg(s, 1), f"{n}; सालाना premium {pp(c)}: " + ("ऊपर का रुझान" if s > 1 else "नीचे का रुझान" if s < -1 else "साफ़ रुझान नहीं")
dep(21,
"एक तय तारीख़ पर तय मात्रा का सौदा; पूरा पैसा नहीं, margin लगता है।", lambda q: (0, fst(q)), "future आम तौर पर spot से थोड़ा ऊपर; expiry पर दोनों बराबर।", lambda q: (lambda b: (0, f"future {pp(b[0], 2)} पर, {b[1]} दिन में बराबर होगा"))(basis(q)), "future − spot।", lambda q: (0, f"{rs(q.fut[0][1] - (q.fo['S'] or q.px)).replace('₹-', '−₹')} ({pp(basis(q)[0], 2)})"), "premium को साल भर के ब्याज में बदलें; 6-8% आम है।", lambda q: (0, f"सालाना {pp(carry(q))}: " + ("ख़रीद का दबाव ज़्यादा" if carry(q) > .1 else "बिक्री का दबाव या लाभांश" if carry(q) < .02 else "आम")), "दूर का महँगा: contango; दूर का सस्ता: backwardation।", lambda q: (lambda F: (0, " → ".join(f"{f[0]:%b} {rs(f[1])}" for f in F) + (": contango" if F[-1][1] > F[0][1] else ": backwardation")))(curve(q)), "कितने सौदे खुले हैं; बढ़े तो नया पैसा।", lambda q: (0, f"{n0(sum(f[2] for f in q.fut) / max(q.lot, 1))} लॉट, एक दिन में {quad(q)[0]:+.1f}%"), "भाव, मात्रा और OI तीनों साथ पढ़ें।", lambda q: (quadn(q)[0], quadn(q)[1] + f"; मात्रा {q.vr[-1]:.1f} गुना"), "भाव ऊपर, OI ऊपर।", lambda q: is_(q, "long buildup"), "भाव नीचे, OI ऊपर।", lambda q: is_(q, "short buildup"), "भाव नीचे, OI नीचे।", lambda q: is_(q, "long unwinding"), "भाव ऊपर, OI नीचे: नई ख़रीद नहीं, मजबूरी की।", lambda q: is_(q, "short covering"), "premium पर मिल रहा है या discount पर।", lambda q: (-1 if basis(q)[0] < -.001 else 0, ("Premium" if basis(q)[0] > 0 else "Discount") + f" {pp(basis(q)[0], 2)}"), "expiry से पहले सौदे अगले महीने जाते हैं।", lambda q: (0, roll(q)), "expiry के दिन चाल आम दिन से अलग होती है या नहीं।", lambda q: (0, exb(q)), "spot और future अलग कहानी कहें।", fdiv, "future में दिन के अंदर का खेल।", fflow, "शेयर रखकर NIFTY future से बाज़ार का जोखिम काटें।", fhedge, "buildup और premium मिलाकर।", fbias)
# ---------- 22 option chain ----------
def chs(q): a, m, f = q.cn; return f"{len(a.strikes)} strike, expiry {a.e:%d-%m}" + (f", महीने की {m.e:%d-%m}" if m is not a else "") + f"; ATM {a.at(0):,g}, future भाव {rs(a.F)}"
def coi(q): f = q.fo; return f if f.get("ca") else (_ for _ in ()).throw(No("OI का एक दिन का बदलाव फ़ाइल में नहीं"))
def dcoi(q): f = coi(q); a, b = f["cc"], f["pc"]; s = sg(b - a, .3 * (abs(a) + abs(b))); s = s if (b if s > 0 else a) > 0 else 0; return s, f"CALL में {a / q.lot:+,.0f} लॉट, PUT में {b / q.lot:+,.0f}; सबसे ज़्यादा जुड़े CALL {', '.join(f'{k:,g}' for k, _ in f['ca'][:2])}, PUT {', '.join(f'{k:,g}' for k, _ in f['pa'][:2])}: " + ("PUT बेचने वाले आगे" if s > 0 else "CALL बेचने वाले आगे" if s < 0 else "दोनों तरफ़ सौदे कट रहे" if a < 0 and b < 0 else "कोई साफ़ आगे नहीं")
def conc(q): a = q.cn[0]; o = np.sort(a.oi)[::-1]; return f"सबसे बड़े 5 strike में कुल OI का {100 * o[:5].sum() / max(o.sum(), 1):.0f}%: " + ("जमा हुआ, भाव इनके बीच बँध सकता है" if o[:5].sum() > .35 * o.sum() else "फैला हुआ")
def stw(q): a = q.cn[0]; T_ = {}; [T_.setdefault(k, [0, 0]).__setitem__(int(c < 0), o) for k, c, o in zip(a.K, a.cp, a.oi) if abs(k / a.F - 1) < .04]; L = sorted(T_.items(), key=lambda t: -sum(t[1]))[:4]; return "; ".join(f"{k:,g}: CALL {v[0] / q.lot:,.0f}, PUT {v[1] / q.lot:,.0f}" for k, v in sorted(L))
def money(q): a = q.cn[0]; K = a.at(0); s = [(n, k) for n, k in (("ITM CALL", a.at(-1)), ("ATM CALL", K), ("OTM CALL", a.at(1)))]; return "; ".join(f"{n} {k:,g}: ₹{a.px(k, 1):,.1f}, इसमें समय का दाम ₹{a.px(k, 1) - max(0, a.F - k):,.1f}" for n, k in s)
def grk(q, k, u=""): a = q.cn[0]; K = a.at(0); c, p = a.g(K, 1)[k], a.g(K, -1)[k]; return a, K, c, p
def gamx(q): a = q.cn[0]; g, f, p = a.gex(); return g, f, p, a
def gsq(q): g, f, p, a = gamx(q); o = q.oc; near = abs(q.px - o["cw"]) / q.at; return (1 if g < -.1 and q.px > .995 * o["cw"] else 0), f"सबसे बड़ा CALL {o['cw']:,g}, {near:.1f} ATR दूर; gamma {'negative' if g < 0 else 'positive'}: " + ("पार हुआ तो बेचने वाले भागेंगे, चाल तेज़" if g < -.1 and near < 1 else "squeeze की हालत नहीं")
def walls(q): o = q.oc; return (0), f"सबसे बड़ा CALL OI {o['cw']:,g} ({pp(o['cw'] / q.px - 1)}), सबसे बड़ा PUT OI {o['pw']:,g} ({pp(o['pw'] / q.px - 1)})"
def liq(q): a = q.cn[0]; m = abs(a.K / a.F - 1) < .03; return f"ATM के 3% में {n0(a.v[m].sum())} contract, {int((a.v[m] > 0).sum())}/{int(m.sum())} strike में सौदे हुए: " + ("तरल" if (a.v[m] > 0).mean() > .9 else "कुछ strike में सौदे कम, limit लगाएँ")
def bas(q):
    E = q.live()
    if q.s not in ("NIFTY", "SENSEX"): raise No("शेयर के option का live bid-ask यहाँ नहीं आता")
    try: c = E.i50.chain(q.s, D.now(), 60)
    except Exception: c = None
    if not c: raise No("live option chain बाज़ार खुलने पर")
    u, C, e, _ = c; K = min({k for k, _ in C}, key=lambda k: abs(k - u)); z = C[K, 1]; m = (z["bid"] + z["ask"]) / 2
    if not m: raise No("live option chain बाज़ार खुलने पर")
    return 0, f"{K:,.0f} CALL: {z['bid']} / {z['ask']}, फ़र्क {100 * (z['ask'] - z['bid']) / m:.1f}%"
def csig(q):
    L = []
    for f in (dcoi, lambda q: quadn(q)[:2], lambda q: q.g(135), lambda q: (sg(q.oc["pain"] / q.px - 1, .01), "")):
        try: L.append(f(q)[0])
        except No: pass
    if not L: raise No("option का data नहीं")
    a, b = sum(v > 0 for v in L), sum(v < 0 for v in L); return (1 if a >= 2 and not b else -1 if b >= 2 and not a else 0), f"{len(L)} इशारों में {a} ऊपर, {b} नीचे: " + ("एक तरफ़" if (a >= 2 and not b) or (b >= 2 and not a) else "मेल नहीं, अकेले chain पर सौदा नहीं")
def xday(q): a = q.cn[0]; n = max((a.e - D.now().date()).days, 0); g, f, p, _ = gamx(q); return f"सबसे पास की expiry {a.e:%d-%m}, {n} दिन बाद; सबसे ज़्यादा gamma {p:,g} पर, ±{rs(a.S * a.atm * a.T ** .5)} का दायरा माना गया" + ("; आज expiry: theta सबसे तेज़, gamma सबसे ख़तरनाक" if n == 0 else "")
dep(22,
"हर strike पर CALL और PUT का भाव, OI, मात्रा और IV।", lambda q: (0, chs(q)), "बड़ा CALL OI = बेचने वालों की छत; बड़ा PUT OI = फ़र्श।", lambda q: (0, f"CALL {q.oc['co'] / q.lot:,.0f} लॉट, PUT {q.oc['po'] / q.lot:,.0f} लॉट" if q.oc.get("co") else q.g(133)[1]), "एक दिन में किस तरफ़ नए सौदे जुड़े।", dcoi, "OI पुराना है, मात्रा आज की है।", lambda q: q.g(137) if q.G.get(137, (0, "", ""))[2] == "ok" else (0, f"{n0(q.cn[0].v.sum())} contract"), "कुछ ही strike पर जमा हो तो भाव बँधता है।", lambda q: (0, conc(q)), "PUT OI ÷ CALL OI।", lambda q: (1 if q.oc["pcr"] > 1.2 else -1 if q.oc["pcr"] < .6 else 0, f"{q.oc['pcr']:.2f}"), "किस strike पर कौन बैठा है।", lambda q: (0, stw(q)), "ITM में असली दाम, OTM में सिर्फ़ समय का दाम।", lambda q: (0, money(q)), "IV असली हलचल से महँगी है या सस्ती।", lambda q: (0, f"ATM IV {100 * q.oc['iv']:.1f}%, असली 20 दिन {100 * q.hv:.1f}%"), "PUT और CALL की IV का फ़र्क।", lambda q: __import__("analt2").skew(q), "Delta, Gamma, Theta, Vega, Rho एक साथ।", lambda q: (lambda a, K: (0, f"{K:,g} CALL: " + ", ".join(f"{n} {v:.{d}f}" for n, v, d in zip(("Delta", "Gamma", "Theta", "Vega", "Rho"), a.g(K, 1).values(), (2, 4, 1, 2, 2)))))(q.cn[0], q.cn[0].at(0)),
"भाव ₹1 चले तो option कितना।", lambda q: (lambda z: (0, f"{z[1]:,g} CALL {z[2]:+.2f}, PUT {z[3]:+.2f}"))(grk(q, "delta")), "Delta कितनी तेज़ी से बदलेगा।", lambda q: (lambda z: (0, f"{z[1]:,g} पर {z[2]:.5f}: भाव 1% चले तो Delta {z[2] * z[0].F * .01:+.2f} बदले"))(grk(q, "gamma")), "रोज़ कितना घिसेगा।", lambda q: (lambda z: (0, f"{z[1]:,g} CALL ₹{z[2]:.1f}, PUT ₹{z[3]:.1f} रोज़; 1 लॉट पर ₹{z[2] * q.lot:,.0f}"))(grk(q, "theta")), "IV एक अंक बदले तो कितना।", lambda q: (lambda z: (0, f"{z[1]:,g} पर ₹{z[2]:.2f}; 1 लॉट पर ₹{z[2] * q.lot:,.0f}"))(grk(q, "vega")), "ब्याज एक अंक बदले तो; छोटी expiry में नगण्य।", lambda q: (lambda z: (0, f"{z[1]:,g} CALL {z[2]:+.2f}, PUT {z[3]:+.2f}"))(grk(q, "rho")),
"बेचने वालों की gamma चाल को दबाती है या बढ़ाती है (अनुमान)।", lambda q: (0, f"net {100 * gamx(q)[0]:+.0f}%: " + ("positive, चाल दबेगी" if gamx(q)[0] > 0 else "negative, चाल बढ़ेगी")), "इस भाव के नीचे gamma negative।", lambda q: (0, f"{gamx(q)[1]:,.0f}; भाव उसके {up(q.px - gamx(q)[1])}"), "बड़े CALL के पार जाने पर मजबूरी की ख़रीद।", gsq, "जहाँ option बेचने वालों का नुकसान सबसे कम; expiry के पास ही थोड़ा काम का, चुंबक नहीं।", lambda q: (0, f"{q.oc['pain']:,g}, भाव से {pp(q.oc['pain'] / q.px - 1)}"), "ऊपर और नीचे की सबसे बड़ी दीवार।", walls, "मान लिया जाता है कि dealer ने CALL ख़रीदे, PUT बेचे; भारत में यह पक्का नहीं।", lambda q: (0, f"इस मान्यता पर dealer {'long' if gamx(q)[0] > 0 else 'short'} gamma: {'गिरावट में ख़रीदेंगे, चढ़ाई में बेचेंगे' if gamx(q)[0] > 0 else 'चढ़ाई में ख़रीदेंगे, गिरावट में बेचेंगे'}"), "PUT दीवार सहारा, CALL दीवार रुकावट, जब तक OI टिका रहे।", lambda q: (1 if q.px - q.oc["pw"] < .7 * q.at and q.px > q.oc["pw"] else -1 if q.oc["cw"] - q.px < .7 * q.at and q.px < q.oc["cw"] else 0, walls(q)[1]), "जहाँ सौदे कम, वहाँ फिसलन ज़्यादा।", lambda q: (0, liq(q)), "option में असली खर्च यही है।", bas, "दो इशारे साथ हों, उल्टा कोई नहीं।", csig, "expiry के दिन theta और gamma दोनों चरम पर।", lambda q: (0, xday(q)))
# ---------- 23 strategies ----------
def strat(q, L, days=None):
    """L: [(quantity, side 1 CALL -1 PUT 0 the share or future, moves away, 0 the month or 1 the month after)]. Loss, gain, break-evens and chance at the first expiry, for one lot, after costs."""
    a, m, f = q.cn; c = m; far = any(x[3] for x in L)
    if far and not f: raise No("अगले महीने की chain नहीं")
    P = []; cost = 0.
    for n, s, sd, e in L: k = f if e else c; K = c.at(sd) if s else c.F; p = k.px(K, s) if s else c.F; P.append((n, s, K, e, p)); cost += 24 / q.lot + (.0011 * p + .0003 * p if s else .0003 * c.S)
    x = np.linspace(c.F * math.exp(-4 * c.atm * c.T ** .5), c.F * math.exp(4 * c.atm * c.T ** .5), 401); y = np.zeros(401)
    for n, s, K, e, p in P: y += n * ((np.maximum(0, (x - K) * s) if not e else OG.price(x * f.F / c.F, K, f.T - c.T, f.vol(K), s)) if s else x) - n * p
    y -= 2 * cost; up_ = sum(n for n, sd_, *_ in P if sd_ >= 0); dn = sum(n * (1 if sd_ < 0 else -1 if sd_ == 0 else 0) for n, sd_, *_ in P); w = np.exp(-.5 * ((np.log(x / c.F) + c.atm ** 2 * c.T / 2) / (c.atm * c.T ** .5)) ** 2) / x; w /= w.sum(); z = np.where(np.sign(y[1:]) != np.sign(y[:-1]))[0]; mn, mx = y.min() * q.lot, y.max() * q.lot
    g = {k: sum(n * ((f if e else c).g(K, s)[k] if s else (1. if k == "delta" else 0.)) for n, s, K, e, p in P) for k in ("delta", "theta", "vega")}
    leg = " + ".join(f"{'ख़रीदें' if n > 0 else 'बेचें'} {abs(n) if abs(n) > 1 else ''}{'×' if abs(n) > 1 else ''}{f'{K:,g} ' + ('CALL' if s > 0 else 'PUT') if s else ('शेयर' if not q.idx else 'future')}{' (अगला महीना)' if e else ''}" for n, s, K, e, p in P); return dict(leg=leg, ml="असीमित" if up_ < 0 else "बहुत बड़ा, गिरावट के साथ बढ़ता" if dn < 0 else rs(max(-mn, 0)), mg="असीमित" if up_ > 0 else "गिरावट के साथ बढ़ता" if dn > 0 else rs(max(mx, 0)), be=[float(x[i]) for i in z], pop=float(w[y > 0].sum()), g=g, naked=up_ < 0 or dn < 0, loss=-mn, y=y, x=x)
def ft(q): r = q.x["rg"]; return dict(d=sg(q.k["T"].get(13, 0) + q.k["T"].get(12, 0) + q.tr, 1), cheap=q.oc["iv"] < .95 * q.hv, dear=q.oc["iv"] > 1.15 * q.hv, flat=q.x["adx"] < 20)
def sh(L, d=None, v=None, flat=None):
    """d: side it needs, v: 'cheap' or 'dear' volatility, flat: wants a quiet price."""
    def f(q):
        r = strat(q, L); z = ft(q); ok = (d is None or z["d"] == d) and (v is None or z[v]) and (flat is None or z["flat"] == flat); y = [t for t, k in ((f"दिशा {up(d)}" if d else "", d is not None and z["d"] != d), ("IV सस्ती" if v == "cheap" else "IV महँगी", v and not z[v]), ("शांत बाज़ार" if flat else "चलता बाज़ार", flat is not None and z["flat"] != flat)) if k]; return 0, f"{r['leg']}. 1 लॉट: नुकसान {r['ml']}, फ़ायदा {r['mg']}, बराबरी {', '.join(rs(b) for b in r['be'][:2]) or '—'}, जीत की संभावना {100 * r['pop']:.0f}%, Delta {r['g']['delta']:+.2f}, Theta {r['g']['theta']:+.1f}, Vega {r['g']['vega']:+.1f}. " + ("अभी के बाज़ार से मेल है" if ok else "अभी मेल नहीं: " + ", ".join(y) + " चाहिए") + ("; खुला जोखिम, hedge के बिना नहीं" if r["naked"] else f"; 1 लॉट ही आपकी ₹{q.E.anl.one():,.0f} की सीमा से बड़ा" if r["loss"] > q.E.anl.one() else "")
    return f
def both(a, b): return lambda q: (0, a(q)[1] + " | " + b(q)[1])
def parity(q):
    a = q.cn[1]; K = a.at(0); c, p = a.px(K, 1), a.px(K, -1); t = math.exp(-OG.R * a.T); e = c - p - t * (a.F - K); k = .0003 * a.S * 2 + .0022 * (c + p) + 100 / q.lot; return 0, f"{K:,g}: CALL − PUT अपने सही दाम से ₹{e:+.1f} दूर, खर्च ₹{k:.1f}: " + ("खर्च के बाद मौका, पर closing भाव एक समय के नहीं; live पर जाँचें" if abs(e) > k else "कोई मौका नहीं")
def pay(q): z = ft(q); L = [(1, 1, 0, 0), (-1, 1, 1, 0)] if z["d"] >= 0 else [(1, -1, 0, 0), (-1, -1, -1, 0)]; r = strat(q, L); i = [np.abs(r["x"] / q.cn[1].F - k).argmin() for k in (.95, .98, 1, 1.02, 1.05)]; return 0, "रुझान वाला spread, expiry पर: " + ", ".join(f"{100 * (r['x'][j] / q.cn[1].F - 1):+.0f}% → ₹{r['y'][j] * q.lot:,.0f}" for j in i) + f"; Greeks: Delta {r['g']['delta']:+.2f}, Theta {r['g']['theta']:+.1f}, Vega {r['g']['vega']:+.1f}"
def mlh(q): z = ft(q); return 0, "नंगी बिक्री को दूर का option ख़रीदकर बाँधें: " + strat(q, [(-1, 1, 1, 0), (-1, -1, -1, 0)])["leg"] + f" का नुकसान असीमित; दोनों तरफ़ एक-एक और दूर का ख़रीदें तो नुकसान {strat(q, [(-1, 1, 1, 0), (1, 1, 1.6, 0), (-1, -1, -1, 0), (1, -1, -1.6, 0)])['ml']} तक"
dep(23,
"दिशा का सीधा दाँव; नुकसान premium तक, पर समय ख़िलाफ़।", both(sh([(1, 1, 0, 0)], 1, "cheap"), sh([(1, -1, 0, 0)], -1, "cheap")), "समय साथ, पर नुकसान खुला: अकेले नहीं।", both(sh([(-1, 1, 1, 0)], -1, "dear"), sh([(-1, -1, -1, 0)], 1, "dear")), "ऊपर का सीमित दाँव।", sh([(1, 1, 0, 0), (-1, 1, 1, 0)], 1), "नीचे का सीमित दाँव।", sh([(1, -1, 0, 0), (-1, -1, -1, 0)], -1), "नीचे न गिरे तो कमाई।", sh([(-1, -1, -.5, 0), (1, -1, -1.3, 0)], 1, "dear"), "ऊपर न चढ़े तो कमाई।", sh([(-1, 1, .5, 0), (1, 1, 1.3, 0)], -1, "dear"), "Long: बड़ी चाल किसी तरफ़। Short: चाल न हो, नुकसान खुला।", both(sh([(1, 1, 0, 0), (1, -1, 0, 0)], None, "cheap", False), sh([(-1, 1, 0, 0), (-1, -1, 0, 0)], None, "dear", True)), "Straddle का सस्ता रूप, चाल और बड़ी चाहिए।", both(sh([(1, 1, .7, 0), (1, -1, -.7, 0)], None, "cheap", False), sh([(-1, 1, 1, 0), (-1, -1, -1, 0)], None, "dear", True)), "दोनों तरफ़ बाँधी हुई बिक्री।", sh([(-1, 1, 1, 0), (1, 1, 1.6, 0), (-1, -1, -1, 0), (1, -1, -1.6, 0)], None, "dear", True), "बीच में सबसे ज़्यादा कमाई।", sh([(-1, 1, 0, 0), (1, 1, 1, 0), (-1, -1, 0, 0), (1, -1, -1, 0)], None, "dear", True), "छोटे खर्च में एक भाव का निशाना।", sh([(1, 1, -.7, 0), (-2, 1, 0, 0), (1, 1, .7, 0)], None, None, True), "पास का बेचें, दूर का ख़रीदें।", sh([(-1, 1, 0, 0), (1, 1, 0, 1)], None, None, True), "अलग strike और अलग महीना।", sh([(-1, 1, .7, 0), (1, 1, 0, 1)], 1), "एक ख़रीदें, दो बेचें: ऊपर नुकसान खुला।", sh([(1, 1, 0, 0), (-2, 1, 1, 0)], None, "dear", True), "एक बेचें, दो ख़रीदें: बड़ी चाल पर कमाई।", sh([(-1, 1, 0, 0), (2, 1, 1, 0)], 1, "cheap", False), "CALL ख़रीद + PUT बिक्री = future।", sh([(1, 1, 0, 0), (-1, -1, 0, 0)], 1), "CALL − PUT का भाव future से न मिले तो बिना जोखिम का फ़र्क।", parity, "शेयर + PUT ख़रीद + CALL बिक्री: दोनों तरफ़ बँधा।", sh([(1, 0, 0, 0), (1, -1, -1, 0), (-1, 1, 1, 0)], 1), "शेयर रखकर ऊपर का CALL बेचें।", sh([(1, 0, 0, 0), (-1, 1, 1, 0)], None, "dear", True), "शेयर का बीमा।", sh([(1, 0, 0, 0), (1, -1, -.7, 0)], 1, "cheap"), "PUT बिक्री + CALL spread बिक्री; नीचे खुला।", sh([(-1, -1, -1, 0), (-1, 1, .7, 0), (1, 1, 1.2, 0)], 1, "dear"), "एक पंख दूर: एक तरफ़ का जोखिम हटे।", sh([(1, 1, -.5, 0), (-2, 1, .3, 0), (1, 1, 1.5, 0)], 1), "IV बढ़ने-घटने का खेल।", lambda q: (0, f"IV {100 * q.oc['iv']:.1f}%, अनुमानित हलचल {100 * q.hv:.1f}%: " + ("IV महँगी: बँधी हुई बिक्री (condor, butterfly)" if ft(q)["dear"] else "IV सस्ती: ख़रीद (straddle, calendar)" if ft(q)["cheap"] else "IV ठीक दाम पर: हलचल का दाँव नहीं")), "हर खुले पैर को बाँधें।", mlh, "सौदे से पहले हर भाव पर नतीजा देखें।", pay)
# ---------- 24 time ----------
def slot(q, a, b):
    R = []
    for r in q.ses[:-1] if q.last["day"] == D.now().date() else q.ses:
        i = (r["k"] >= a) & (r["k"] < b)
        if i.sum() >= 2: j = np.where(i)[0]; o = r["o"][j[0]]; R.append((r["c"][j[-1]] / o - 1, r["h"][j].max() / r["l"][j].min() - 1, r["c"][-1] / r["c"][j[-1]] - 1))
    if len(R) < 8: raise No("दिन के अंदर के दिन कम हैं")
    return np.array(R)
def slw(q, a, b, n): R = slot(q, a, b); k = (np.sign(R[:, 0]) == np.sign(R[:, 2])).mean(); return 0, f"{n}: {len(R)} दिन में औसत दायरा {pc(R[:, 1].mean(), 2)}; इसकी दिशा बाकी दिन {100 * k:.0f}% बार जारी रही"
def drive(q):
    r = q.last; k = r["k"] < 3; o = r["o"][0]; h, l, c = r["h"][k].max(), r["l"][k].min(), r["c"][k][-1]; m = (c - o) / max(h - l, 1e-9); s = 1 if m > .7 and o - l < .15 * (h - l) else -1 if m < -.7 and h - o < .15 * (h - l) else 0; return s, f"{q.tag()} पहले 15 मिनट {pp(c / o - 1, 2)}: " + (f"बिना रुके {up(s)}: opening drive" if s else "drive नहीं, दोनों तरफ़ खेल")
def tliq(q):
    if not q.m5["vol"]: raise No("मात्रा का data नहीं")
    P = [("9:15-10:15", 0, 12), ("10:15-12:15", 12, 36), ("12:15-2:15", 36, 60), ("2:15-3:30", 60, 75)]; W = np.array([[r["v"][(r["k"] >= a) & (r["k"] < b)].sum() for _, a, b in P] for r in q.ses[-20:]]); W = W.sum(0) / max(W.sum(), 1); return 0, "दिन की मात्रा: " + ", ".join(f"{n} {100 * w:.0f}%" for (n, *_), w in zip(P, W))
DW = ("सोम", "मंगल", "बुध", "गुरु", "शुक्र")
def dow(q): w = np.array([d.weekday() for d in q.D[1:]]); L = [(DW[k], q.r[w == k]) for k in range(5) if (w == k).sum() > 20]; t = max(abs(x.mean() / x.std() * len(x) ** .5) for _, x in L); return 0, ", ".join(f"{n} {pp(x.mean(), 2)}" for n, x in L) + ": " + ("फ़र्क दिखता है, फिर भी संयोग संभव" if t > 2.5 else "फ़र्क संयोग से ज़्यादा नहीं")
def wkx(q):
    if q.s not in ("NIFTY", "SENSEX"): raise No("साप्ताहिक expiry सिर्फ़ NIFTY (मंगल) और SENSEX (गुरु) की है")
    k = 1 if q.s == "NIFTY" else 3; i = [t for t in range(1, q.n) if q.D[t].weekday() == k and q.D[t] >= dt.date(2025, 9, 1)]; a = np.mean([q.rng[t] / q.c[t] for t in i]); b = np.mean((q.rng / q.c)[-250:]); return 0, f"सितंबर 2025 से {len(i)} expiry ({DW[k]}): दायरा {pc(a, 2)}, आम दिन {pc(b, 2)}"
MN = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
def seas(q):
    t, c = q.live().anl.long(q.s); m = q.D[-1].month; Y = {}
    for d, x in zip(t, c): Y.setdefault((d.year, d.month), []).append(x)
    K = sorted(Y); R = {k: Y[k][-1] / Y[p][-1] - 1 for p, k in zip(K, K[1:])}; a = [v for (y, n), v in R.items() if n == m][:-1] or [0]; n = m % 12 + 1; b = [v for (y, k), v in R.items() if k == n] or [0]; return 0, f"{MN[m - 1]}: {len(a)} साल में औसत {pp(np.mean(a))}, {sum(v > 0 for v in a)} बार ऊपर; {MN[n - 1]}: {pp(np.mean(b))}, {len(b)} में {sum(v > 0 for v in b)} बार. इतने कम सालों से पक्का नहीं होता"
def tpc(q):
    d = [q.n - 1 - w[0] for w in q.W2[-6:]]; g = np.mean(np.abs(np.diff([w[0] for w in q.W2[-8:]]))) if len(q.W2) > 3 else 0; near = [p for p in q.x["hi"][:1] + q.x["lo"][:1] if abs(p - q.px) < .5 * q.at]; k = d and g and abs(d[-1] - g) <= 2; return 0, f"मोड़ों के बीच औसतन {g:.0f} दिन, आख़िरी मोड़ {d[-1] if d else '—'} दिन पुराना; स्तर के {'पास' if near else 'पास नहीं'}: " + ("समय और भाव दोनों मिले" if k and near else "दोनों साथ नहीं")
def hurst(q):
    r = q.lr[-256:]; L = []
    for k in (8, 16, 32, 64, 128):
        z = r[:len(r) // k * k].reshape(-1, k); y = np.cumsum(z - z.mean(1, keepdims=True), 1); L.append((math.log(k), math.log(np.mean((y.max(1) - y.min(1)) / np.maximum(z.std(1), 1e-12)))))
    h = np.polyfit(*zip(*L), 1)[0]; x = np.log(q.c[-256:]); x = x - np.linspace(x[0], x[-1], len(x)); F = np.abs(np.fft.rfft(x * np.hanning(len(x)))); F[:3] = 0; j = int(F[:52].argmax()); return h, len(x) / max(j, 1), F[j] / F[3:52].mean()
def hur(q): h, p, s = hurst(q); return 0, f"सबसे ज़ोरदार चक्र {p:.0f} दिन का (औसत से {s:.1f} गुना); Hurst {h:.2f} (छोटे नमूने में 0.55-0.6 भी बेतरतीब है): " + ("चक्र कमज़ोर, भरोसा न करें" if s < 3 else "चक्र दिखता है, आगे टिके ज़रूरी नहीं")
def iwin(q): P = [("9:15-9:45", 0, 6), ("9:45-11:30", 6, 27), ("11:30-1:30", 27, 51), ("1:30-2:45", 51, 66), ("2:45-3:30", 66, 75)]; R = [(n, slot(q, a, b)[:, 1].mean() / (b - a) ** .5) for n, a, b in P]; R.sort(key=lambda z: -z[1]); return 0, f"सबसे तेज़ {R[0][0]}, सबसे सुस्त {R[-1][0]} (समय की लंबाई घटाकर)"
def tprob(q):
    n = {12: 0, 36: 0, 60: 0}; m = dict(n)
    for r in q.ses[-40:]:
        if len(r["c"]) < 70: continue
        for k in n: i = r["k"] < k; h, l = r["h"].max(), r["l"].min(); n[k] += 1; m[k] += (r["h"][i].max() >= h) or (r["l"][i].min() <= l)
    if n[12] < 8: raise No("पूरे दिन कम हैं")
    return 0, "दिन का ऊँचा या निचला बन चुका था: " + ", ".join(f"{t} तक {100 * m[k] / n[k]:.0f}%" for k, t in ((12, "10:15"), (36, "12:15"), (60, "2:15"))) + f" ({n[12]} दिन)"
def pre(q):
    s = (q.live().s.get("pm") or {}).get("sum") or {}
    if s.get("lead") is None: raise No("प्री-मार्केट रिपोर्ट अभी नहीं बनी")
    return sg(s["lead"], .2), f"खुलने का अनुमान {s['lead']:+.2f}% ({s.get('by', '')}); प्री-मार्केट विभाग से"
dep(24,
"सुबह, दोपहर और अंत: तीनों की चाल अलग।", lambda q: q.g(176), "9:15 से पहले दुनिया, GIFT Nifty और ख़बरें।", pre, "gap की तरफ़ बढ़ा या भरा।", lambda q: q.g(171), "पहले 15 मिनट बिना रुके एक तरफ़।", drive, "पहले 30 मिनट का दायरा।", lambda q: q.g(60), "पहले घंटे की दिशा कितनी टिकती है।", lambda q: slw(q, 0, 12, "पहला घंटा"), "दोपहर अक्सर सुस्त।", lambda q: slw(q, 27, 51, "11:30-1:30"), "आख़िरी 45 मिनट: बड़े फंड का समय।", lambda q: (lambda R: (0, f"2:45-3:30: औसत दायरा {pc(R[:, 1].mean(), 2)}, {100 * (R[:, 0] > 0).mean():.0f}% दिन ऊपर ({len(R)} दिन)"))(slot(q, 66, 75)), "मात्रा कब आती है, सौदा तभी सस्ता।", tliq, "हफ़्ते के दिन का असर; अक्सर संयोग।", dow, "महीने की expiry पर चाल।", lambda q: (0, exb(q)), "साप्ताहिक expiry पर चाल।", wkx,
"महीने-वार पुराना रिकॉर्ड।", seas, "समय और स्तर दोनों साथ आएँ।", tpc, "Gann की गिनती; इसका प्रमाण नहीं, इसलिए वोट नहीं।", lambda q: q.g(180), "चक्र की लंबाई, गणित से।", hur, "दिन के तेज़ और सुस्त हिस्से।", iwin, "दिन का ऊँचा-नीचा कब तक बन जाता है।", tprob)
# ---------- 25 other markets ----------
def ind2(y, n):
    def f(q):
        if q.s == {"^NSEBANK": "BANKNIFTY", "NIFTY_FIN_SERVICE.NS": "FINNIFTY"}[y]: raise No(f"यह ख़ुद {n} है; NIFTY चुनें")
        a, b, x, z = q.co(y); r = float(z[-20:].sum() - x[-20:].sum()); return (sg(r, .02) if q.idx else 0), f"{n} से मेल {a:+.2f} (120 दिन), {b:+.2f} (20 दिन); 20 दिन में {n} {pp(r)} {'आगे' if r > 0 else 'पीछे'}"
    return f
def tres(q):
    v, w = q.wd("^TNX", "अमेरिकी 10 साल", -1, 1.); return v, "अमेरिका 10 साल " + w
def asia(q): r = q.env("az"); return sg(r["sc"], .2), "; ".join(r["w"][:2])
def cmat(q):
    L = [("S&P", "^GSPC"), ("Nasdaq", "^IXIC"), ("Nikkei", "^N225"), ("Hang Seng", "^HSI"), ("डॉलर", "DX-Y.NYB"), ("कच्चा तेल", "BZ=F"), ("सोना", "GC=F"), ("VIX", "^VIX")]; R = []
    for n, y in L:
        try: R.append((n, q.co(y)[0]))
        except No: pass
    if not R: raise No("दुनिया का इतिहास नहीं आया")
    return 0, "120 दिन का मेल: " + ", ".join(f"{n} {v:+.2f}" for n, v in sorted(R, key=lambda z: -abs(z[1])))
def other(q): return q.co("^NSEBANK") if q.s == "NIFTY" else q.co()
def rollc(q): _, _, a, b = other(q); R = [corr(a[i - 60:i], b[i - 60:i]) for i in range(60, len(a) + 1, 5)]; return R
def rc(q): R = rollc(q); return 0, f"{'BANKNIFTY' if q.s == 'NIFTY' else 'NIFTY'} से 60 दिन का चलता मेल: अभी {R[-1]:+.2f}, साल में {min(R):+.2f} से {max(R):+.2f}"
def cbr(q): R = rollc(q); m, s = np.mean(R), max(np.std(R), .02); return 0, f"मेल औसत से {(R[-1] - m) / s:+.1f} σ: " + ("रिश्ता टूटा, पुराने hedge पर भरोसा न करें" if R[-1] < m - 1.5 * s else "रिश्ता बना है")
def rel(q): _, _, a, b = q.co(); r = [float((a[-k:] - b[-k:]).sum()) for k in (5, 20, 60)]; return (1 if min(r[1:]) > .01 else -1 if max(r[1:]) < -.01 else 0), f"NIFTY से 5 दिन {pp(r[0])}, 20 दिन {pp(r[1])}, 60 दिन {pp(r[2])}" if q.s != "NIFTY" else "यह ख़ुद NIFTY है"
def rot(q): r = q.env("se"); return 0, "; ".join(r["w"][:2])
def idiv(q):
    if q.s == "NIFTY": r = q.env("bw"); return sg(r["x"]["div"]), r["w"][3]
    n = q.base[1]; h = q.c[-20:].max() >= q.c[-60:].max(); m = n[-20:].max() >= n[-60:].max(); return (1 if h and not m else -1 if m and not h else 0), f"60 दिन का नया ऊँचा: {q.s} {yn(h)}, NIFTY {yn(m)}"
def risk_(q): r = q.env("ro"); return sg(r["sc"], .2), "; ".join(r["w"][:2])
dep(25,
"BANKNIFTY अक्सर NIFTY को खींचता है।", ind2("^NSEBANK", "BANKNIFTY"), "वित्तीय शेयरों का index।", ind2("NIFTY_FIN_SERVICE.NS", "FINNIFTY"), "डर का नाप; अचानक बढ़े तो सावधान।", lambda q: (lambda r: (sg(r["sc"], .2), "; ".join(r["w"][:2])))(q.env("vx")), "रात भर का इशारा, खुलने के लिए।", lambda q: (lambda r: (sg(r["sc"], .2), "; ".join(r["w"][:2])))(q.env("gf")), "रुपया गिरे तो विदेशी पैसा निकलता है।", lambda q: q.wd("INR=X", "डॉलर-रुपया", -1, .25), "डॉलर मज़बूत तो उभरते बाज़ार कमज़ोर।", lambda q: q.wd("DX-Y.NYB", "डॉलर index", -1, .3, 1), "अमेरिकी ब्याज बढ़े तो शेयर महँगे लगते हैं।", tres, "दुनिया का सबसे बड़ा बाज़ार।", lambda q: q.wd("^GSPC", "S&P 500", 1, .4, 0), "IT शेयरों के लिए ख़ास।", lambda q: q.wd("^IXIC", "Nasdaq", 1, .5, 0), "पुरानी बड़ी कंपनियाँ।", lambda q: q.wd("^DJI", "Dow Jones", 1, .4, 0), "जापान, हांगकांग, कोरिया, चीन।", asia, "भारत तेल ख़रीदता है: महँगा तेल बुरा।", lambda q: q.wd("BZ=F", "Brent", -1, 1.5), "डर में सोना चढ़ता है।", lambda q: (0, "सोना " + q.wd("GC=F", "सोना")[1] + " | चाँदी " + q.wd("SI=F", "चाँदी")[1]),
"किससे कितना मेल, एक नज़र में।", cmat, "मेल समय के साथ बदलता है।", rc, "मेल टूटे तो hedge बेकार।", cbr, "NIFTY से आगे या पीछे।", rel, "पैसा किस समूह से किस में।", rot, "एक नया ऊँचा बनाए, दूसरा नहीं।", idiv, "दुनिया जोखिम ले रही है या बच रही है।", risk_)
# ---------- 26 macro ----------
def pol(q): r = q.live().g200.mac.v.get("rbi"); return r or (_ for _ in ()).throw(No("RBI का पन्ना अभी नहीं पढ़ा गया"))
def real_(q): r = pol(q); c = q.E.g200.mac.v.get("cpi") or (_ for _ in ()).throw(No("महँगाई का आँकड़ा नहीं आया")); return 0, f"repo {r['repo']:.2f}% − महँगाई {c['v']:.2f}% = असली ब्याज {r['repo'] - c['v']:+.2f}%: " + ("RBI के पास दर घटाने की जगह" if r["repo"] - c["v"] > 2 else "घटाने की जगह कम" if r["repo"] - c["v"] < 1 else "बीच में")
def news(q, *K):
    N = (q.live().s.get("pm") or {}).get("themes")
    if not N: raise No("ख़बरों की छँटाई अभी नहीं आई")
    L = N if isinstance(N, list) else list(N.values()); R = [t for t in L if any(k in str(t).lower() for k in K)]
    return R, L
def fisc(q): R, L = news(q, "fiscal", "budget", "tax", "बजट", "सरकार", "gst"); return 0, (f"सरकारी खर्च या कर से जुड़े {len(R)} विषय आज की ख़बरों में" if R else "आज की ख़बरों में बजट या कर का बड़ा विषय नहीं") + "; अगला बजट फ़रवरी में"
def geo(q): R, L = news(q, "war", "युद्ध", "geopol", "sanction", "tariff", "भू-राज"); return 0, f"ख़बरों के {len(L)} विषयों में {len(R)} युद्ध, प्रतिबंध या tariff के" + (": gap का जोखिम, रात का सौदा hedge में" if R else "")
def flows(q):
    a, b = q.g(145), q.g(144); return (a[0] if a[0] == b[0] or not b[0] else 0), f"FII {a[1]}; DII {b[1]}"
def cbd(q): t = D.now().date(); L = [(d, w) for d, w in G.MEET if d >= t][:3]; return 0, ", ".join(f"{w} {d:%d-%m-%Y}" for d, w in L) or "अगली तारीख़ें घोषित नहीं"
def evr(q): e = q.g(170); d = q.g(179); return 0, f"{e[1]}; {d[1]}"
def trans(q):
    r = []
    for n, y, inv in (("तेल", "BZ=F", -1), ("डॉलर", "DX-Y.NYB", -1), ("अमेरिकी ब्याज", "^TNX", -1), ("S&P", "^GSPC", 1)):
        z = q.world.get(y)
        if z and not z.get("old"): r.append((n, inv * sg(z["ch"], .4)))
    if not r: raise No("दुनिया के ताज़ा भाव नहीं")
    s = sum(v for _, v in r); return sg(s, 1), "असर: " + ", ".join(f"{n} {'अच्छा' if v > 0 else 'बुरा' if v < 0 else 'चुप'}" for n, v in r)
def fta(q): a = [q.G.get(k) for k in (161, 163, 168, 169, 145)]; m = sg(sum(z[0] for z in a if z and z[2] == "ok")); t = sg(q.k["T"].get(12, 0) + q.k["T"].get(11, 0)); return (t if m == t else 0), f"बड़ी आर्थिक बातें {w1[m]}, चार्ट {w1[t]}: " + ("दोनों साथ" if m == t and t else "मेल नहीं")
dep(26,
"RBI की repo दर और उसकी दिशा।", lambda q: q.g(162), "महँगाई 4% लक्ष्य, 6% ऊपरी सीमा।", lambda q: (0, q.g(163)[1] + "; थोक महँगाई " + (q.G[164][1] if q.G[164][2] == "ok" else "नहीं मिली")), "असली ब्याज = दर − महँगाई।", real_, "देश की बढ़त की रफ़्तार।", lambda q: q.g(165), "सरकार का खर्च, कर और घाटा।", fisc, "पैसा सस्ता हो रहा है या महँगा।", lambda q: (0, q.g(161)[1] + "; " + q.g(169)[1]), "विदेशी और देसी संस्थाओं की नक़द ख़रीद-बिक्री।", flows, "नतीजों की तारीख़ के पास नया सौदा नहीं।", lambda q: q.g(170), "आने वाली तारीख़ें।", lambda q: q.g(177), "Fed और RBI के फ़ैसले।", cbd, "युद्ध, प्रतिबंध, tariff।", geo, "किस तारीख़ पर अचानक चाल आ सकती है।", evr, "तेल, डॉलर, ब्याज का भारतीय बाज़ार पर असर।", trans, "बड़ी तस्वीर और चार्ट साथ हों।", fta)
# ---------- 27 sectors ----------
def sfun(*n): return lambda q: q.sector(n)
def mine(q):
    s = q.sec or (_ for _ in ()).throw(No("index किसी एक सेक्टर का नहीं; शेयर चुनें" if q.idx else "इस शेयर का समूह पता नहीं")); r = next((r for r in q.secs if r["n"] == s), None); return s, r or (_ for _ in ()).throw(No(f"{s} की गिनती नहीं"))
def peers(q):
    import room as RM
    s, r = mine(q); E = q.E; L = [n for n in E.H.names if RM.SEC.get(n) == s]; X_ = E.H.X; K = []
    for n in L: c = X_[3][E.H.names.index(n)][-61:]; t = X_[5][E.H.names.index(n)][-20:]; K.append((float(c[-1] / c[0] - 1), n, float(np.nanmean(t)))) if np.isfinite(c).all() else None
    K = sorted((k for k in K if k[2] > 5e7), reverse=True); return s, K
def ssr(q): s, K = peers(q); i = next((i for i, k in enumerate(K) if k[1] == q.s), None); return (0, "गिनती नहीं हुई") if i is None else ((1 if i < .25 * len(K) else -1 if i > .75 * len(K) else 0), f"{s} के {len(K)} शेयरों में 60 दिन की चाल में {i + 1}वाँ ({pp(K[i][0])})")
def lead(q): 
    if q.idx: R = sorted(q.secs, key=lambda r: -r["sc"])[:1]; return 0, f"सबसे मज़बूत समूह {R[0]['n']}; किसी शेयर को चुनें तो उसके समूह के अगुवा दिखेंगे"
    s, K = peers(q); return 0, f"{s} के अगुवा: " + ", ".join(f"{n} {pp(v, 0)}" for v, n, _ in K[:4])
def sbrd(q):
    if q.idx: r = q.env("bw"); return sg(r["sc"], .2), r["w"][2]
    import room as RM
    s, K = peers(q); E = q.E; n = k = 0
    for _, m, _t in K: c = E.H.X[3][E.H.names.index(m)][-50:]; n += 1; k += c[-1] > np.nanmean(c)
    return (1 if k > .65 * n else -1 if k < .35 * n else 0), f"{s} के {n} में {k} शेयर 50 दिन के औसत से ऊपर"
def sbo(q): L = [r for r in q.secs if r["s5"] > 1.5 and r["s20"] > 0 and r["v"] > 1.1]; return 0, "मात्रा के साथ आगे निकले: " + (", ".join(f"{r['n']} {r['s5']:+.1f}%" for r in L[:3]) or "कोई नहीं")
def sdv(q): L = [r for r in q.secs if r["s20"] > 1 and r["s5"] < -.5]; M = [r for r in q.secs if r["s20"] < -1 and r["s5"] > .5]; return 0, "आगे थे, अब थक रहे: " + (", ".join(r["n"] for r in L[:3]) or "कोई नहीं") + "; पीछे थे, अब सुधर रहे: " + (", ".join(r["n"] for r in M[:3]) or "कोई नहीं")
def sfl(q): L = sorted(q.secs, key=lambda r: -r["v"]); return 0, "कारोबार सबसे ज़्यादा बढ़ा: " + ", ".join(f"{r['n']} {r['v']:.1f} गुना" for r in L[:3]) + "; घटा: " + ", ".join(f"{r['n']} {r['v']:.1f}" for r in L[-2:]) + ". यह सबका कारोबार है, सिर्फ़ संस्थाओं का नहीं"
def tdn(q):
    J = q.live().env.r["J"] if q.live().env.r else (_ for _ in ()).throw(No("वातावरण विभाग पढ़ रहा है")); R = sorted(q.secs, key=lambda r: -r["sc"]); import room as RM; top = [r["n"] for r in R[:3]]; E = q.E; K = []
    for i, n in enumerate(E.H.names):
        if RM.SEC.get(n) in top:
            c = E.H.X[3][i][-121:]; t = np.nanmean(E.H.X[5][i][-20:])
            if np.isfinite(c).all() and t > 2e8 and c[-1] > c[-50:].mean() and c[-1] > .93 * c.max(): K.append((float(c[-1] / c[0] - 1), n))
    K.sort(reverse=True); return 0, f"बाज़ार: {J['n']} → समूह: {', '.join(top)} → शेयर: " + (", ".join(n for _, n in K[:6]) or "कोई खरा नहीं उतरा")
dep(27,
"पैसा एक समूह से दूसरे में जाता है।", rot, "सबसे मज़बूत समूह ऊपर।", lambda q: (0, " > ".join(f"{r['n']} {r['s20']:+.1f}%" for r in sorted(q.secs, key=lambda r: -r["sc"])[:5])), "सबसे कमज़ोर समूह।", lambda q: (0, " < ".join(f"{r['n']} {r['s20']:+.1f}%" for r in sorted(q.secs, key=lambda r: r["sc"])[:5])), "कितने समूह ऊपर हैं।", lambda q: (lambda u, n: (sg(u / n - .5, .15), f"{n} में {u} समूह 20 दिन में ऊपर"))(sum(r["r20"] > 0 for r in q.secs), len(q.secs)), "सबसे भारी समूह।", sfun("बैंक", "Bank"), "डॉलर और Nasdaq से चलता है।", sfun("IT"), "गाँव की माँग और ब्याज।", sfun("Auto"), "बचाव वाला समूह।", sfun("Pharma"), "चीन और डॉलर से चलता है।", sfun("Metal"), "तेल और बिजली।", sfun("Oil", "Energy", "तेल", "Power"), "सुस्त बाज़ार में टिकता है।", sfun("FMCG"), "ब्याज से सबसे ज़्यादा चलता है।", sfun("Realty"), "सरकारी खर्च से चलता है।", sfun("Capital"), "समूह के कितने शेयर साथ हैं।", sbrd,
"अपने समूह में यह शेयर कहाँ।", ssr, "समूह में सबसे आगे कौन।", lead, "समूह NIFTY से मात्रा के साथ आगे निकले।", sbo, "आगे वाला थके, पीछे वाला सुधरे।", sdv, "किस समूह का कारोबार बढ़ रहा।", sfl, "बाज़ार → समूह → शेयर, इसी क्रम में।", tdn)
# ---------- 28 execution ----------
def setups(q): import algom as AM; S = AM.signals(q.o, q.h, q.l, q.c, q.v if q.vol else None); return S
def tset(q):
    L = [n for n, f in (("टूटन", q.g(100)), ("stop उड़ाकर पलटना", q.g(75)), ("BOS", q.g(25)), ("CHoCH", q.g(26)), ("तेज़ candle", q.g(40))) if f[0] == q.d]; return (q.d if L else 0), f"{up(q.d)} के लिए: " + (", ".join(L) or "कोई setup नहीं बना: सौदा नहीं")
def etime(q): z = (q.px - q.ema(20)[-1]) / q.at * q.d; return 0, f"भाव 20 के औसत से {z:+.1f} ATR (सौदे की तरफ़): " + ("देर हो चुकी, वापसी का इंतज़ार" if z > 2 else "उल्टी तरफ़, अभी नहीं" if z < -1.5 else "समय ठीक")
def etrig(q): return 0, f"{rs(q.h[-1] if q.d > 0 else q.l[-1])} के {'ऊपर' if q.d > 0 else 'नीचे'} जाते ही; NIFTY-SENSEX में 5 मिनट की डिसीजन कैंडल बंद होते ही"
def ordr(q): return q.g(193)
def sstop(q): p = q.k["prot"] or q.plan["st"]; return 0, f"ढाँचे का stop {rs(p - q.d * .15 * q.at) if (q.px - p) * q.d > 0 else rs(q.plan['st'])}: इसके पार सौदे की वजह ख़त्म"
def astop(q): return 0, f"2 ATR: {rs(q.px - q.d * 2 * q.at)}; 3 ATR: {rs(q.px - q.d * 3 * q.at)}"
def trail(q): b = q.c[-22:].max() if q.d > 0 else q.c[-22:].min(); w = [x["p"] for x in q.L1 if x["s"] == -q.d]; return 0, f"सबसे अच्छे भाव से 3 ATR पीछे {rs(b - q.d * 3 * q.at)}; आख़िरी छोटे मोड़ के पार {rs(w[-1]) if w else '—'}; stop कभी वापस नहीं जाता"
def partial(q): p = q.plan; return 0, f"एक तिहाई {rs(p['e'] + q.d * 1.5 * p['R'])} (1.5 गुना) पर, बाकी trailing पर. पूरी मात्रा trailing पर रखने से औसत कमाई ज़्यादा रहती है, पर मन को झेलना पड़ता है"
def tsel(q):
    p = q.plan; L = [("सामने का मोड़", p["wall"]), ("2 गुना", p["e"] + 2 * q.d * p["R"]), ("3 गुना", p["e"] + 3 * q.d * p["R"])]
    return 0, ", ".join(f"{n} {rs(v)}" for n, v in L if v)
def rrc(q): p = q.plan; return 0, f"entry {rs(p['e'])}, stop {rs(p['st'])}, लक्ष्य {rs(p['t1'])}: 1 : {abs(p['t1'] - p['e']) / max(p['R'], 1e-9):.1f}" + ("" if abs(p["t1"] - p["e"]) >= 2 * p["R"] else ". आपके 1:2 से कम: सौदा नहीं")
def lots_(q): 
    if not q.lot or q.lot <= 1: raise No("इसका F&O नहीं है")
    p = q.plan; k = p["R"] * q.lot; one = q.E.anl.one(); return 0, f"1 लॉट {q.lot}: stop लगा तो future में {rs(k)}; ₹{one:,.0f} की सीमा में {int(one // k)} लॉट" + ("; future बड़ा है, hedge वाला option चुनें" if one < k else "")
def slm(q): t = float((q.c[-20:] * q.v[-20:]).mean()) if q.vol and not q.idx else 0; return 0, f"रोज़ का कारोबार {cr(t)}: सौदा उसके 0.1% ({cr(t * .001)}) से नीचे रखें; limit order, और खुलने के पहले 5 मिनट नहीं" if t else "index का सौदा option या future में: limit order"
def lexe(q): return 0, f"जहाँ माल है वहीं भरें: {vclu(q)}"
def tman(q):
    L = [p for b in ("MAIN", "ARENA", "TEN", "TRIO", "WAVE", "MOMO") for p in q.live().s.pos(b, "OPEN") if p.get("sym") == q.s]; return 0, f"इस नाम में {len(L)} खुले Paper सौदे" + "".join(f"; entry {rs(p['entry'])}, stop {rs(p['stop'])}" for p in L[:2]) if L else "इस नाम में खुला सौदा नहीं"
def tinv(q): p = q.k["prot"]; return 0, f"तीन में से कोई एक: {rs(q.plan['st'])} छुए; {'ढाँचा ' + rs(p) + ' पर टूटे' if p and (q.px - p) * q.d > 0 else 'उल्टा CHoCH बने'}; 10 दिन में आधा जोखिम भी न कमाए"
def kill(q): import risk as RK; A = q.acc; R = RK.halts(A); return 0, "नई entry रुकी: " + "; ".join(R) if R else f"चालू; दिन में ₹{RK.DAY:,.0f} या हफ़्ते में ₹{RK.WEEK:,.0f} के नुकसान पर अपने आप बंद"
def review(q):
    L = sorted((p for b in ("MAIN", "ARENA", "TEN", "TRIO", "WAVE", "MOMO", "DEC5", "IDX50") for p in q.live().s.pos(b, "CLOSED")), key=lambda p: str(p.get("xd") or p.get("day") or ""))[-30:]
    if not L: raise No("अभी कोई बंद Paper सौदा नहीं")
    w = [p["pnl"] for p in L]; return 0, f"आख़िरी {len(L)} बंद सौदे: {sum(x > 0 for x in w)} जीते, कुल {sum(w):+,.0f} रुपये, सबसे बुरा {min(w):+,.0f}"
dep(28,
"setup न बने तो सौदा नहीं।", tset, "भागे हुए भाव के पीछे नहीं।", etime, "किस बात पर बटन दबेगा, पहले से तय।", etrig, "Limit में भाव तय, Market में भरना तय।", ordr, "stop वहाँ जहाँ सौदा ग़लत साबित हो।", lambda q: q.g(183), "ढाँचे के मोड़ के पार।", sstop, "हलचल के हिसाब से दूरी।", astop, "फ़ायदे के साथ stop चढ़े।", trail, "थोड़ा काटें, बाकी चलने दें।", partial, "लक्ष्य सामने के मोड़ या जोखिम के गुना से।", tsel, "1:2 से कम हो तो सौदा नहीं।", rrc, "जोखिम ÷ stop की दूरी।", lambda q: q.g(182), "लॉट में जोखिम नापें।", lots_, "छोटा सौदा, limit order।", slm, "आने-जाने का पूरा खर्च।", lambda q: q.g(195), "माल वाली जगह पर भरें।", lexe, "खुले सौदे पर नज़र।", tman, "कब मान लें कि ग़लत थे।", tinv, "नुकसान की हद पर सब नई entry बंद।", kill, "बंद सौदों से सीख।", review)
# ---------- 29 risk ----------
def accw(q): A = q.acc; return 0, f"Paper खाता {rs(A['eq'])}, ऊपर से {pc(A['dd'])} नीचे; आधा डूबे तो बराबर आने को दोगुना कमाना पड़ता है"
def exl(q): a, b, z, r = q.odds; one = q.E.anl.one() if q.E else 5000.; return 0, f"लक्ष्य पहले {100 * a:.0f}%, stop पहले {100 * b:.0f}% (बिना बढ़त मानकर): ₹{one:,.0f} के सौदे पर औसत नतीजा {one * (a * r - b):+,.0f} रुपये, खर्च से पहले"
def prsk(q): p = q.plan; n = min(q.qty, int(1e5 // p["e"])) if not q.idx else 0; return 0, f"{n:,} शेयर, stop पर ₹{n * p['R']:,.0f}" if n else f"stop {rs(p['R'])} दूर: 1 unit का जोखिम; option या future के लॉट से गुणा करें"
def opens(q): return [p for b in ("MAIN", "ARENA", "TEN", "TRIO", "WAVE", "MOMO") for p in q.live().s.pos(b, "OPEN")]
def port(q): O = opens(q); r = sum(max(0, (p["entry"] - p["stop"]) * p.get("side", 1)) * p.get("qty", 0) for p in O if p.get("stop") and p.get("entry")); return 0, f"सब टीमों के {len(O)} खुले सौदे; सब stop एक साथ लगें तो ₹{r:,.0f}"
def lev(q): A = q.acc; g = sum(p["entry"] * p.get("qty", 0) for p in opens(q) if p.get("entry")); return 0, f"मुख्य खाते में लगा {pc(A['used'] / A['eq'])}; leverage {A['used'] / A['eq']:.2f} गुना, सीमा 1.00"
def optr(q): z = q.oc; m = q.px * z["iv"] / 252 ** .5; return 0, f"एक दिन में ±{rs(m)} आम; ATM ख़रीद में रोज़ का घिसना और IV गिरना दोनों ख़िलाफ़; नंगी बिक्री में नुकसान असीमित"
def gap(q): return q.g(190)
def liqr(q):
    q.volume()
    if q.idx: raise No("index ख़ुद नहीं बिकता; option या future की तरलता Options विभाग में")
    t = float((q.c[-20:] * q.v[-20:]).mean()); return 0, f"₹10 लाख निकालने में रोज़ के कारोबार का {100 * 1e6 / t:.2f}%: " + ("आसान" if t > 2e8 else "एक दिन में भाव हिल सकता है")
def tailr(q): r = np.sort(q.r[-400:]); k = max(1, len(r) // 100); return 0, f"सबसे बुरे 1% दिनों का औसत {pc(-r[:k].mean())}; सबसे बुरा {pc(-r[0])}; normal मानें तो 1% दिन {pc(2.33 * r.std())}"
def kelly(q): R = need(q); w = (R > 0).mean(); b = R[R > 0].mean() / max(-R[R <= 0].mean(), 1e-9) if (R > 0).any() and (R <= 0).any() else 0; k = w - (1 - w) / b if b else 0; return 0, f"{RW}: Kelly {100 * k:.0f}%. {len(R)} सौदों से यह भरोसे लायक नहीं, और पूरा Kelly आधा खाता डुबो सकता है; आपकी 0.5% की सीमा ही चलेगी"
def ruin(q): R = need(q); g = np.random.default_rng(3).choice(R, (3000, 300)); e = np.cumsum(g, 1); f = lambda x: float((e.min(1) * x < -.2).mean()); return 0, f"{RW}, 300 सौदे: 20% डूबने की संभावना 0.5% जोखिम पर {100 * f(.005):.0f}%, 2% पर {100 * f(.02):.0f}%, 5% पर {100 * f(.05):.0f}%" + ("; औसत सौदा ही घाटे का है, इसलिए लंबे खेल में कोई मात्रा नहीं बचाती" if R.mean() < 0 else "")
def divf(q): O = opens(q); import room as RM; S = {}; [S.__setitem__(RM.SEC.get(p["sym"], "अन्य"), S.get(RM.SEC.get(p["sym"], "अन्य"), 0) + 1) for p in O if p.get("sym")]; n = sum(S.values()); return 0, f"{n} सौदे {len(S)} समूहों में; सबसे ज़्यादा " + ", ".join(f"{k} {v}" for k, v in sorted(S.items(), key=lambda t: -t[1])[:3]) if n else "खुला सौदा नहीं"
def dsize(q): r = q.x["rg"]; A = q.acc if q.E else dict(dd=0); k = (.5 if r and r["pc"] > .75 else 1.) * (.5 if A["dd"] > .02 else 1.); return 0, f"आज आम मात्रा का {100 * k:.0f}%: " + ("हलचल तेज़; " if r and r["pc"] > .75 else "") + ("खाता गिरावट में; " if A["dd"] > .02 else "") + ("कोई कटौती नहीं" if k == 1 else "कटौती ज़रूरी")
def alloc(q):
    T_ = q.live().anl.teams(); return 0, ("Paper रिकॉर्ड में आगे: " + ", ".join(f"{n} {p:+,.0f} ({c})" for p, c, n in T_[:3]) + "; पैसा रिकॉर्ड के हिसाब से बढ़ाएँ, 30 सौदों से पहले नहीं") if T_ else "अभी किसी टीम के पास बंद सौदों का रिकॉर्ड नहीं: बराबर बाँटें"
dep(29,
"पहला काम बचना है, दूसरा कमाना।", accw, "0.5% और ₹5,000 में जो कम हो।", lambda q: q.g(184), "हर सौदे का औसत नतीजा पहले सोचें।", exl, "खाता ऊपर से कितना नीचे।", lambda q: (0, q.g(160)[1] + f"; Paper खाता {pc(q.acc['dd'])} नीचे"), "इस एक सौदे में कितना।", prsk, "सब सौदे एक साथ उल्टे पड़ें तो।", port, "एक जैसे सौदे एक ही सौदा हैं।", lambda q: q.g(188), "कुल कितना लगा है।", lambda q: q.g(186), "उधार का पैसा नुकसान को बढ़ाता है।", lev, "समय, IV और gamma तीनों का जोखिम।", optr, "stop रात के gap से नहीं बचाता।", gap, "नतीजे और फ़ैसलों की तारीख़।", evr, "निकलना आसान है या नहीं।", liqr, "सबसे बुरे 1% दिन।", tailr,
"Kelly काग़ज़ पर अच्छा, असल में बहुत बड़ा।", kelly, "जोखिम बढ़े तो डूबने की संभावना तेज़ी से बढ़ती है।", ruin, "अलग-अलग समूहों में बाँटें।", divf, "हलचल और गिरावट में मात्रा घटे।", dsize, "जो टीम कमाए उसे ज़्यादा, पर रिकॉर्ड के बाद।", alloc, "आपातकाल में सब नई entry बंद।", kill)
# ---------- 30 AI ----------
def feats(q):
    c, a = q.c, q.a; e2, e5 = Q.ema(c, 20), Q.ema(c, 50); r = q.f["rsi"]; s = lambda k: np.r_[np.zeros(k), c[k:] / c[:-k] - 1]; F = np.c_[(c - e2) / a, (c - e5) / a, (r - 50) / 25, s(5) / (a / c), s(20) / (a / c) / 3, q.pos * 2 - 1, np.log(np.maximum(q.vr, .1)), a / c / np.mean(a / c) - 1]; return np.clip(np.nan_to_num(F), -4, 4)
def split(q, k=5):
    F = feats(q); y = np.r_[q.c[k:] > q.c[:-k], np.zeros(k, bool)]; i = np.arange(60, q.n - k); m = int(len(i) * .65); return F, y.astype(float), i[:m - k], i[m:], F[-1:]
_M = {}
def day1(k, q, f):
    """The models learn from finished days, so once a day a name is enough."""
    k = k, q.s, q.D[-1], q.n
    if k not in _M:
        if len(_M) > 200: _M.clear()
        _M[k] = f()
    return _M[k]
def score_(q, f, n): return day1(n, q, lambda: score1(q, f, n)) if not q.hist else score1(q, f, n)
def score1(q, f, n):
    """Learn on the first two thirds of this name's own days, judge on the rest, then speak about today."""
    if q.hist: raise No("सिर्फ़ चलती ऐप में")
    F, y, a, b, z = split(q); p, t = f(F[a], y[a], F[b]), f(F[a], y[a], z); acc = float(((p > .5) == y[b]).mean()); base = float(max(y[b].mean(), 1 - y[b].mean())); return (sg(t[0] - .5, .05) if acc > base + .1 else 0), f"{n}: अनदेखे {len(b)} दिनों पर {100 * acc:.0f}% सही, बिना सीखे {100 * base:.0f}%; आज 5 दिन में ऊपर की संभावना {100 * t[0]:.0f}%. " + ("काम का, पर नमूना छोटा" if acc > base + .1 else "सीखने से फ़ायदा नहीं हुआ, इसलिए वोट नहीं")
def tree(X_, y, w, g, depth, nf):
    if depth == 0 or len(y) < 12: return float((w * y).sum() / max(w.sum(), 1e-9))
    best = None; m = (w * y).sum() / w.sum(); s0 = (w * (y - m) ** 2).sum()
    for j in g.choice(X_.shape[1], nf, replace=False):
        for t in np.quantile(X_[:, j], (.2, .35, .5, .65, .8)):
            l = X_[:, j] <= t
            if 5 < l.sum() < len(y) - 5: v = sum((w[k] * (y[k] - (w[k] * y[k]).sum() / w[k].sum()) ** 2).sum() for k in (l, ~l)); best = (v, j, t, l) if best is None or v < best[0] else best
    if best is None or best[0] >= s0: return float(m)
    _, j, t, l = best; return j, t, tree(X_[l], y[l], w[l], g, depth - 1, nf), tree(X_[~l], y[~l], w[~l], g, depth - 1, nf)
def walk(t, X_): return np.array([(lambda n: n)(_w(t, x)) for x in X_])
def _w(t, x):
    while isinstance(t, tuple): t = t[2] if x[t[0]] <= t[1] else t[3]
    return t
def forest(X_, y, Z):
    g = np.random.default_rng(1); P = np.zeros(len(Z))
    for _ in range(40): i = g.integers(0, len(y), len(y)); P += walk(tree(X_[i], y[i], np.ones(len(y)), g, 3, 3), Z)
    return P / 40
def boost(X_, y, Z):
    g = np.random.default_rng(1); b = math.log(max(y.mean(), .01) / max(1 - y.mean(), .01)); f, h = np.full(len(y), b), np.full(len(Z), b)
    for _ in range(40): t = tree(X_, y - 1 / (1 + np.exp(-f)), np.ones(len(y)), g, 2, 5); f += .2 * 4 * walk(t, X_); h += .2 * 4 * walk(t, Z)
    return 1 / (1 + np.exp(-h))
def net(X_, y, Z):
    g = np.random.default_rng(1); A, a, B, b = g.normal(0, .3, (X_.shape[1], 6)), np.zeros(6), g.normal(0, .3, 6), 0.
    for _ in range(400): H = np.tanh(X_ @ A + a); p = 1 / (1 + np.exp(-(H @ B + b))); e = (p - y) / len(y); dH = np.outer(e, B) * (1 - H * H); A -= .5 * (X_.T @ dH + .01 * A); a -= .5 * dH.sum(0); B -= .5 * (H.T @ e + .01 * B); b -= .5 * e.sum()
    return 1 / (1 + np.exp(-(np.tanh(Z @ A + a) @ B + b)))
def logit(X_, y, Z):
    w = np.zeros(X_.shape[1] + 1); U = np.c_[X_, np.ones(len(y))]
    for _ in range(300): p = 1 / (1 + np.exp(-U @ w)); w -= .5 * (U.T @ (p - y) / len(y) + .02 * w)
    return 1 / (1 + np.exp(-np.c_[Z, np.ones(len(Z))] @ w))
def fcast(q):
    x = np.log(q.c); r = np.diff(x)[-250:]; m = r.mean(); f = corr(r[1:], r[:-1]); n = 170; e = []; b = []
    for t in range(n, len(r) - 1): k = corr(r[1:t], r[:t - 1]); e.append(r[t + 1] - k * r[t]); b.append(r[t + 1])
    s = r[-60:].std() * 5 ** .5; return 0, f"5 दिन का दायरा {z2(q.px * math.exp(-1.28 * s), q.px * math.exp(1.28 * s))} (80%); अगले दिन का AR अनुमान {pp(m + f * (r[-1] - m), 2)}, पर इसकी ग़लती 'कोई बदलाव नहीं' कहने से {100 * (np.std(e) / np.std(b) - 1):+.1f}%: " + ("थोड़ा काम का" if np.std(e) < .99 * np.std(b) else "भाव का अनुमान काम नहीं करता, दायरा करता है")
def vanom(q): q.volume(); l = np.log(np.maximum(q.v[-120:], 1)); z = (l[-1] - np.median(l)) / max(1.4826 * np.median(abs(l - np.median(l))), 1e-9); return 0, f"मात्रा का z {z:+.1f}: " + ("असामान्य, वजह ढूँढें" if abs(z) > 3 else "आम")
def pmatch(q):
    k = 20; w = lambda i: (lambda z: (z - z.mean()) / max(z.std(), 1e-9))(q.c[i:i + k]); a = w(q.n - k); R = sorted(((float((w(i) * a).mean()), i) for i in range(60, q.n - k - 10)), reverse=True); P = []
    for s, i in R:
        if all(abs(i - j) > 8 for _, j in P): P.append((s, i))
        if len(P) == 6: break
    f = [q.c[i + k + 9] / q.c[i + k - 1] - 1 for _, i in P]; return 0, f"पिछले 20 दिन जैसे {len(P)} टुकड़े (मेल {P[-1][0]:.2f} से {P[0][0]:.2f}): उसके 10 दिन बाद {sum(x > 0 for x in f)} बार ऊपर, औसत {pp(np.mean(f))}. छह से कुछ साबित नहीं होता"
def liqm(q): P = q.pf; A, B = q.x["sv"]["up"], q.x["sv"]["dn"]; return 0, "नक्शा, ऊपर से नीचे: " + " | ".join([rs(g[0]) for g in A[:2]][::-1] + ["भाव " + rs(q.px)] + [rs(g[0]) for g in B[:2]]) + f"; POC {rs(P['poc'])}"
def optm(q):
    if q.hist: raise No("सिर्फ़ चलती ऐप में")
    R = []
    for n in (10, 20, 40):
        for k in (2., 3., 4.):
            h, l = Q.prior_max(q.h, n), Q.prior_min(q.l, n); i = 60; L = []
            while i < q.n - 2:
                s = 1 if q.c[i] > h[i] else -1 if q.c[i] < l[i] else 0
                if not s: i += 1; continue
                e = q.o[i + 1]; r = 2 * q.a[i]; st = e - s * r; b = e; j = i + 1
                while j < q.n - 1 and ((q.l[j] if s > 0 else q.h[j]) - st) * s > 0: b = max(b, q.c[j]) if s > 0 else min(b, q.c[j]); v = b - s * k * q.a[j]; st = max(st, v) if s > 0 else min(st, v); j += 1
                x = st if ((q.l[j] if s > 0 else q.h[j]) - st) * s <= 0 else q.c[j]; L.append(((x - e) * s - .0026 * e) / r); i = max(j, i + 1)
            R.append((np.mean(L) if L else 0, n, k, len(L)))
    R.sort(reverse=True); p = sum(x[0] > 0 for x in R); return 0, f"9 setting में {p} फ़ायदे में; सबसे अच्छी {R[0][1]} दिन / {R[0][2]:.0f} ATR ({R[0][0]:+.2f}), सबसे बुरी {R[-1][0]:+.2f}: " + ("आसपास की setting भी चलीं, नियम मज़बूत" if p >= 7 else "setting पर टिका हुआ, भरोसा कम")
def btest(q): R = need(q); return 0, f"{RW}: {len(R)} सौदे, {100 * (R > 0).mean():.0f}% जीते, कुल {R.sum():+.1f} जोखिम, गिरावट {dd(R):.1f}; खर्च 0.26% काटकर"
def wft(q): R, D_ = rec(q); L = [R[(D_ >= a) & (D_ < a + 90)] for a in range(60, q.n - 40, 90)]; L = [x for x in L if len(x)]; return 0, f"{RW}, हर 90 दिन: " + ", ".join(f"{x.sum():+.1f}" for x in L) + f" जोखिम; {len(L)} में {sum(x.sum() > 0 for x in L)} टुकड़े फ़ायदे में"
def paper(q): n = q.live().anl.record(); return 0, f"इस विभाग की अपनी भविष्यवाणियाँ: {n['n']} परखी गईं" + (f", {100 * n['hit']:.0f}% सही दिशा, औसत {n['avg']:+.2f} ATR" if n["n"] else "; पहली 5 सत्र बाद") + f", {n['wait']} इंतज़ार में"
def alert(q): L = q.live().anl.changes(q.s); return 0, "; ".join(L[:3]) or "अभी तक कोई बदलाव दर्ज नहीं"
def gov(q): return 0, "Paper में एजेंट अपने आप पढ़ते और दर्ज करते हैं; असली पैसे के हर सौदे पर आपकी हाँ ज़रूरी. यह विभाग कोई order नहीं भेज सकता"
def ens(q): return day1("ens", q, lambda: ens1(q)) if not q.hist else ens1(q)
def ens1(q):
    if q.hist: raise No("सिर्फ़ चलती ऐप में")
    F, y, a, b, z = split(q); P = [f(F[a], y[a], F[b]) for f in (logit, forest, boost, net)]; m = np.mean(P, 0); br = float(((m - y[b]) ** 2).mean()); b0 = float(y[b].mean() * (1 - y[b].mean())); t = float(np.mean([f(F[a], y[a], z)[0] for f in (logit, forest, boost, net)])); return (sg(t - .5, .05) if br < .9 * b0 else 0), f"चार मॉडल मिलाकर आज {100 * t:.0f}% ऊपर; Brier {br:.3f}, बिना मॉडल {b0:.3f}: " + ("थोड़ी जानकारी है" if br < .9 * b0 else "जानकारी नहीं, वोट नहीं")
dep(30,
"BOS, CHoCH और मोड़ मशीन ख़ुद पहचानती है।", lambda q: (q.tr, f"{len(q.L)} मोड़, {len(q.Ev)} टूटन अपने आप पढ़ी गईं; ढाँचा {w1[q.tr]}"), "ATR से मोड़: हाथ से नहीं, नियम से।", lambda q: (0, f"बड़े {len(q.W4)}, मुख्य {len(q.W2)}, छोटे {len(q.W1)} मोड़; आख़िरी मुख्य {q.ago(q.W2[-1][0]) if q.W2 else '—'}"), "stop और काम के भाव का नक्शा।", liqm, "मात्रा आम से बहुत अलग हो तो पकड़ें।", vanom, "सब order flow पढ़ाई एक साथ।", oconf, "पुराने चार्ट में आज जैसा टुकड़ा।", pmatch, "ऊपर या नीचे में बाँटना (logistic)।", lambda q: score_(q, logit, "Logistic"), "40 पेड़ों का मत।", lambda q: score_(q, forest, "Random Forest"), "हर पेड़ पिछले की ग़लती सुधारे।", lambda q: score_(q, boost, "Gradient Boosting"), "छोटा neural network।", lambda q: score_(q, net, "Neural Network"), "भाव नहीं, दायरे का अनुमान काम करता है।", fcast, "छिपा दौर गणित से।", hmm,
"सब मॉडल मिलाकर एक संभावना; कसौटी Brier।", ens, "आसपास की setting भी चलनी चाहिए।", optm, "खर्च काटकर पुराने भाव पर।", btest, "हर टुकड़े पर अलग नतीजा।", wft, "अनदेखे हिस्से पर नतीजा।", oos, "अपनी भविष्यवाणी लिखें और बाद में जाँचें।", paper, "राय बदलते ही दर्ज और सूचना।", alert, "मशीन कहाँ तक, इंसान कहाँ।", gov)
