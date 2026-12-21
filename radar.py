"""Live market reading for one index from 5-minute and daily candles. Description only: nothing here places an order.
Liquidity and big-player areas are estimates from price and open interest; nobody can see other people's stops."""
import datetime as dt

def _atr(b, n=14):
    t = [max(x[2] - x[3], abs(x[2] - p[4]), abs(x[3] - p[4])) for p, x in zip(b, b[1:])][-n:]; return sum(t) / len(t) if t else 0
def _ema(v, n):
    e = v[0]
    for x in v[1:]: e += 2 / (n + 1) * (x - e)
    return e

def candle(b):
    """Name of the last closed candle. b rows: (time, open, high, low, close)."""
    a = _atr(b[:-1]) or 1; _, o, h, l, c = b[-1]; _, po, ph, pl, pc = b[-2]; r, body = max(h - l, 1e-9), abs(c - o); up, lo = h - max(o, c), min(o, c) - l; g = c > o
    size = r / a
    if size >= 2 and body > .6 * r: return ("बहुत बड़ी हरी" if g else "बहुत बड़ी लाल") + " candle", "Institutional आकार: बड़े खिलाड़ियों के " + ("खरीदने" if g else "बेचने") + " का संकेत", 1 if g else -1, size
    if g and pc < po and c > po and o <= pc: return "Bullish Engulfing", "खरीदार विक्रेताओं पर भारी पड़े", 1, size
    if not g and pc > po and c < po and o >= pc: return "Bearish Engulfing", "विक्रेता खरीदारों पर भारी पड़े", -1, size
    if lo > 2 * body and up < .3 * r and size > .6: return "Hammer", "नीचे से खरीदारी आई", 1, size
    if up > 2 * body and lo < .3 * r and size > .6: return "Shooting Star", "ऊपर से बिकवाली आई", -1, size
    if body < .1 * r: return "Doji", "खरीदार और विक्रेता बराबर, असमंजस", 0, size
    if h < ph and l > pl: return "Inside candle", "भाव सिकुड़ रहा है", 0, size
    if size < .5: return "बहुत छोटी candle", "बाज़ार लगभग रुका है", 0, size
    return ("हरी" if g else "लाल") + " candle", "सामान्य", 1 if g else -1, size

def speed(b):
    """Pace of the last 30 minutes against the recent norm (1.0 = usual), and how it is changing."""
    T = [max(x[2] - x[3], abs(x[4] - p[4])) for p, x in zip(b, b[1:])]
    if len(T) < 40: return None
    base = sorted(T[-150:])[len(T[-150:]) // 2] or 1e-9; now, prev = sum(T[-6:]) / 6 / base, sum(T[-12:-6]) / 6 / base
    name = "लगभग रुका हुआ" if now < .55 else "धीमी" if now < .85 else "सामान्य" if now < 1.35 else "तेज़" if now < 2 else "बहुत तेज़"
    ch = "रफ़्तार बढ़ रही है" if now > 1.25 * prev else "रफ़्तार घट रही है" if now < .8 * prev else "रफ़्तार वैसी ही है"
    return dict(x=round(now, 2), prev=round(prev, 2), name=name, change=ch, next=round(base * (.55 * now + .45) * 6 ** .5 * 1.25))

def trend(b):
    c = [x[4] for x in b]; a = _atr(b) or 1; e9, e21, e50 = _ema(c[-60:], 9), _ema(c[-90:], 21), _ema(c[-150:], 50); s = (e9 - e21) / a; slope = (c[-1] - c[-13]) / a if len(c) > 13 else 0; old = (_ema(c[-66:-6], 9) - _ema(c[-96:-6], 21)) / a
    if c[-1] > e21 > e50 and s > .25: k = 1
    elif c[-1] < e21 < e50 and s < -.25: k = -1
    else: k = 0
    weak = k and abs(s) < .7 * abs(old); strong = k and abs(s) > 1.2 * abs(old)
    return dict(k=k, name={1: "ऊपर की ओर (bullish)", -1: "नीचे की ओर (bearish)", 0: "बीच में (sideways)"}[k], state="कमज़ोर पड़ रही है" if weak else "मज़बूत हो रही है" if strong else "बनी हुई है" if k else "दिशा तय नहीं", slope=round(slope, 1))

def swings(b, k=3):
    H = [(b[i][2], i) for i in range(k, len(b) - k) if b[i][2] == max(x[2] for x in b[i-k:i+k+1])]; L = [(b[i][3], i) for i in range(k, len(b) - k) if b[i][3] == min(x[3] for x in b[i-k:i+k+1])]
    return H, L
def levels(b, days, spot):
    """Three supports and resistances: swing points of both time frames plus yesterday's range, merged; more touches = stronger."""
    a = _atr(b) or 1; tol = max(1.2 * a, spot * .0006); P = []
    H, L = swings(b)
    for p, i in H + L: P.append((p, 1 + (i > len(b) * .6)))
    H, L = swings(days[-120:], 2)
    for p, i in H + L: P.append((p, 2))
    if days: P += [(days[-1][2], 3), (days[-1][3], 3)]
    P.sort(); G = []
    for p, w in P:
        if G and p - G[-1][0] / G[-1][1] <= tol: G[-1][0] += p * w; G[-1][1] += w; G[-1][2] += 1
        else: G.append([p * w, w, 1])
    Z = [(round(s / w), w, n) for s, w, n in G]; gap = max(tol, spot * .0012)
    def pick(side):
        out = []
        for p, w, n in sorted((z for z in Z if (z[0] - spot) * side > .5 * a), key=lambda z: abs(z[0] - spot)):
            if not out or abs(p - out[-1]["p"]) >= gap: out.append(dict(p=p, strong=w >= 5))
            elif w > out[-1]["w"]: out[-1] = dict(p=p, strong=w >= 5, w=w)
            out[-1]["w"] = max(w, out[-1].get("w", 0))
            if len(out) == 3: break
        step = max(3 * a, spot * .002)
        while len(out) < 3: base = out[-1]["p"] if out else spot; out.append(dict(p=round(base + side * step), strong=False, w=0, est=True))
        return [dict(p=o["p"], strong=o["strong"], est=o.get("est", False)) for o in out]
    return pick(-1), pick(1)
def liquidity(b, days, spot):
    """Where stops probably rest: just beyond equal highs/lows and yesterday's extremes that are still untouched."""
    a = _atr(b) or 1; H, L = swings(b); up, dn = [], []
    for S, out, sgn, col in ((H, up, 1, 2), (L, dn, -1, 3)):
        S = [(p, i) for p, i in S if all((b[j][col] - p) * sgn <= 0 for j in range(i + 1, len(b)))]
        used = set()
        for x, (p, i) in enumerate(S):
            if x in used: continue
            near = [y for y, (q, _) in enumerate(S) if abs(q - p) <= .5 * a]; used |= set(near); out.append((round(max(S[y][0] for y in near) if sgn > 0 else min(S[y][0] for y in near)), len(near), "बराबर के top" if sgn > 0 and len(near) > 1 else "बराबर के bottom" if len(near) > 1 else "swing"))
    if days:
        _, _, h, l, _ = days[-1]
        if h > spot: up.append((round(h), 3, "पिछले दिन का high"))
        if l < spot: dn.append((round(l), 3, "पिछले दिन का low"))
    f = lambda o: [dict(p=p, why=w) for p, n, w in sorted((x for x in o if abs(x[0] - spot) < .03 * spot), key=lambda x: (-x[1], abs(x[0] - spot)))[:2]]
    return dict(up=f(up), down=f(dn))
def zones(b, spot):
    """Fresh demand/supply: a small pause followed by a strong move away that price has not yet closed back through."""
    D, S = [], []
    for i in range(20, len(b) - 3):
        a = _atr(b[max(0, i-20):i]) or 1; lo, hi = min(b[i-1][3], b[i][3]), max(b[i-1][2], b[i][2])
        if hi - lo > 1.3 * a: continue
        mv = b[i+3][4] - b[i][4]; later = b[i+4:]
        if mv > 2.2 * a and not any(x[4] < lo for x in later) and hi < spot: D.append((round(lo), round(hi), mv / a))
        if mv < -2.2 * a and not any(x[4] > hi for x in later) and lo > spot: S.append((round(lo), round(hi), -mv / a))
    f = lambda z, k: (lambda s: dict(lo=s[0], hi=s[1]) if s else None)(min(z, key=k, default=None)); return f(D, lambda z: spot - z[1]), f(S, lambda z: z[0] - spot)
def oi_walls(oc, spot):
    """Largest open interest near spot. Option sellers usually defend these strikes."""
    C = [(v["ce"].get("oi") or 0, k, (v["ce"].get("oi") or 0) - (v["ce"].get("previous_oi") or 0)) for k, v in oc.items() if v.get("ce") and spot <= k < spot * 1.03]; P = [(v["pe"].get("oi") or 0, k, (v["pe"].get("oi") or 0) - (v["pe"].get("previous_oi") or 0)) for k, v in oc.items() if v.get("pe") and spot * .97 < k <= spot]
    if not C or not P or max(C)[0] <= 0 or max(P)[0] <= 0: return None
    c, p = max(C), max(P); return dict(seller=c[1], buyer=p[1], seller_add=c[2] > 0, buyer_add=p[2] > 0, pcr=round(sum(x[0] for x in P) / sum(x[0] for x in C), 2))

def gamma_blast(b, sp, dte, now, walls=None):
    """Expiry-day squeeze: quiet, then a fast break of the last hour's range near the money. Returns score 0-5 and direction."""
    if dte is None or dte > 1: return dict(on=False, score=0, why=["बाज़ार बंद है; expiry के आसपास बाज़ार खुलने पर जाँच होगी" if dte is None else "आज या कल expiry नहीं है"], dir=0)
    today = [x for x in b if x[0].date() == now.date()]; why, sc, d = [], 0, 0
    if dte == 0: sc += 1; why.append("आज expiry है")
    if now.time() >= dt.time(13, 0): sc += 1; why.append("दोपहर 1 बजे के बाद gamma सबसे ज़्यादा")
    if len(today) >= 16:
        q = today[-14:-2]; hi, lo = max(x[2] for x in q), min(x[3] for x in q); a = _atr(b, 60) or 1; c = today[-1][4]
        if hi - lo < 4 * a: sc += 1; why.append("पिछले एक घंटे भाव दबा हुआ था")
        if c > hi: d = 1
        elif c < lo: d = -1
        if d: sc += 1; why.append("दबी हुई रेंज " + ("ऊपर" if d > 0 else "नीचे") + " टूटी")
        T = sorted(x[2] - x[3] for x in b[-150:]); f = (sum(x[2] - x[3] for x in today[-2:]) / 2) / (T[len(T) // 2] or 1e-9)
        if f > 1.5: sc += 1; why.append("आख़िरी दो candle सामान्य से %.1f गुना बड़ी" % f)
    return dict(on=sc >= 5 and d != 0, watch=sc >= 3, score=sc, why=why, dir=d)

def read(b, days, now, dte=None, oc=None, name="NIFTY"):
    """Full reading plus the Hindi sentence the app speaks."""
    if len(b) < 60 or len(days) < 10: return None
    spot = b[-1][4]; t, s, (cn, cw, cd, cs) = trend(b), speed(b), candle(b); S, R = levels(b, days, spot); D, U = zones(b, spot); w = oi_walls(oc, spot) if oc else None; g = gamma_blast(b, s, dte, now, w); lq = liquidity(b, days, spot)
    say = f"{name} {round(spot)} पर है। चाल {t['name'].split(' (')[0]} है और {t['state']}। "
    if s: say += f"रफ़्तार {s['name']} है, {s['change'].replace('रफ़्तार ', '')}। "
    if cs >= 2: say += f"अभी {cn} बनी है, {cw}। "
    say += f"{R[0]['p']} के ऊपर गया तो अगला पड़ाव {R[1]['p']}। {S[0]['p']} के नीचे गया तो {S[1]['p']}। "
    if g["on"]: say = f"ध्यान दें! Gamma blast की स्थिति बन रही है, {'ऊपर' if g['dir'] > 0 else 'नीचे'} की तरफ़। " + say
    return dict(name=name, spot=round(spot, 2), at=b[-1][0].timestamp(), trend=t, speed=s, candle=dict(name=cn, why=cw, dir=cd, size=round(cs, 1)), S=S, R=R, demand=D, supply=U, liq=lq, walls=w, gamma=g, say=say.strip(), bars=[[round(v, 1) for v in x[1:]] for x in b[-60:]])
