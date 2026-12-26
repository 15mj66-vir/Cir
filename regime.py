"""The regime department (27 Dec 2026, on the owner's order: every item of his list becomes an agentic tool of its own, looked at before any trade, and the agents are trained on it). Seven tools, each reads finished candles by itself and says its word in the meeting (room.py):
trend strength, directional bias, realized volatility, ADX with ATR, change of regime, map of past regimes, and how the app's own setups did in this very regime.
Two axes are kept apart: the trend (up, sideways, down) and the volatility (low, normal, high), so a fall with wild prices is not the same as a quiet fall. Every value at a candle uses that candle and earlier ones only. Nothing here can send an order."""
import json, os
import numpy as np
import quant as Q
TOOLS = dict(ts=("ट्रेंड की ताक़त एजेंट", "चाल कितनी सीधी और मज़बूत है"), db=("दिशा का झुकाव एजेंट", "ज़ोर ऊपर है या नीचे"), rv=("Realized Volatility एजेंट", "असली उतार-चढ़ाव, अपने ही पिछले साल से मुकाबला"), ax=("ADX और ATR एजेंट", "ट्रेंड बन रहा है या थक रहा है, चाल फैल रही है या सिकुड़ रही है"), tn=("हालत बदलने वाला एजेंट", "बाज़ार की हालत कब बदली और अब बदलने वाली है क्या"), mp=("पुरानी हालतों का नक्शा एजेंट", "पहले ऐसी हालत कितने दिन चली और उसके बाद क्या हुआ"), pf=("हालत में रणनीति एजेंट", "इसी हालत में ऐसे सौदों का पुराना नतीजा"))
TR = {1: "ऊपर का ट्रेंड", 0: "साइडवेज़", -1: "नीचे का ट्रेंड"}; VO = {0: "कम उतार-चढ़ाव", 1: "सामान्य उतार-चढ़ाव", 2: "तेज़ उतार-चढ़ाव"}
STRONG, HOLD, AHEAD = 40., 3, 10          # strength from which a trend is one; candles a new regime must last; candles looked ahead on the map
def roll_sum(x, n): s = np.cumsum(np.r_[0., x]); y = np.empty(len(x)); y[:n] = s[1:n + 1]; y[n:] = s[n + 1:] - s[1:-n]; return y
def adx(h, l, c, n=14):
    """ADX, +DI and -DI at every candle."""
    u, d = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0]); p, m = np.where((u > d) & (u > 0), u, 0.), np.where((d > u) & (d > 0), d, 0.); a = np.maximum(Q.wilder(Q.true_range(h, l, c), n), 1e-9); x, y = 100 * Q.wilder(p, n) / a, 100 * Q.wilder(m, n) / a; return Q.wilder(100 * abs(x - y) / np.maximum(x + y, 1e-9), n), x, y
def series(h, l, c):
    """Every measure at every candle, then the two axes. At least 60 candles."""
    n = len(c); g = np.log(np.maximum(c, 1e-9)); r = np.diff(g, prepend=g[0]); a = np.maximum(Q.wilder(Q.true_range(h, l, c), 14), 1e-9); al = np.maximum(Q.wilder(Q.true_range(h, l, c), 100), 1e-9); e20, e50 = Q.ema(c, 20), Q.ema(c, 50); A, p, m = adx(h, l, c); k = 20
    er = np.zeros(n); er[k:] = abs(c[k:] - c[:-k]) / np.maximum(roll_sum(abs(np.diff(c, prepend=c[0])), k)[k:], 1e-9)
    w = 50; t = np.arange(n, dtype=float); sx, sy, sxy, sxx, syy = roll_sum(t, w), roll_sum(g, w), roll_sum(t * g, w), roll_sum(t * t, w), roll_sum(g * g, w); q = np.minimum(np.arange(n) + 1, w); cv, vx, vy = q * sxy - sx * sy, q * sxx - sx * sx, q * syy - sy * sy; r2 = np.clip(cv * cv / np.maximum(vx * vy, 1e-12), 0, 1); r2[:w - 1] = 0
    ts = 100 * (np.clip(A / 40, 0, 1) + np.clip(er / .6, 0, 1) + r2) / 3; z = lambda x, s: np.tanh(x / s); sl = np.zeros(n); sl[10:] = (e50[10:] - e50[:-10]) / a[10:]
    db = (z((c - e50) / a, 3) + z((e20 - e50) / a, 1.5) + z(sl, 1.) + (p - m) / np.maximum(p + m, 1e-9) * 1.5) / 4.5; rv = np.sqrt(np.maximum(roll_sum(r * r, 20) / 20, 0)) * 252 ** .5 * 100
    pc = np.full(n, .5)
    for i in range(60, n): b = rv[max(20, i - 250):i + 1]; pc[i] = (b < rv[i]).mean()
    raw = np.where(ts < STRONG, 0, np.where(db > .1, 1, np.where(db < -.1, -1, 0))); st = np.zeros(n, int); cur = 0; run = 0
    for i in range(n):          # a regime counts once it has lasted three candles, so one odd day changes nothing
        run = run + 1 if i and raw[i] == raw[i - 1] else 1
        if raw[i] != cur and run >= HOLD: cur = int(raw[i])
        st[i] = cur
    return dict(ts=ts, db=db, rv=rv, pc=pc, adx=A, dip=p, dim=m, atp=100 * a / c, ex=a / al, raw=raw, st=st, vs=np.where(pc < .3, 0, np.where(pc > .7, 2, 1)))
def runs(st, a=60):
    """[(regime, first candle, length)] from candle a on."""
    k = np.r_[a, 1 + a + np.where(np.diff(st[a:]))[0], len(st)]; return [(int(st[i]), int(i), int(j - i)) for i, j in zip(k[:-1], k[1:]) if j > i]
def look(h, l, c):
    """What the seven tools hold on the last finished candle, or None with fewer than 100 candles."""
    if len(c) < 100: return None
    s = series(h, l, c); n = len(c); i = n - 1; R = runs(s["st"]); cur, at, age = R[-1]; was = R[-2][0] if len(R) > 1 else None; old = [x for x in R[1:-1] if x[0] == cur]; F = c[AHEAD:] / c[:-AHEAD] - 1; j = np.arange(60, n - AHEAD); same = j[(s["st"][j] == cur) & (s["vs"][j] == s["vs"][i])]; nxt = {k: sum(b[0] == k for a, b in zip(R[1:-1], R[2:]) if a[0] == cur) for k in (1, 0, -1)}; v = lambda k, d=2: round(float(s[k][i]), d)
    return dict(ts=v("ts", 0), db=v("db"), rv=v("rv", 1), pc=v("pc"), adx=v("adx", 1), up5=round(float(s["adx"][i] - s["adx"][i - 5]), 1), dip=v("dip", 1), dim=v("dim", 1), atp=v("atp"), ex=v("ex"), st=cur, vs=int(s["vs"][i]), raw=int(s["raw"][i]), age=age if at > 60 else None, was=was, share={str(k): round(float((s["st"][60:] == k).mean()), 2) for k in (1, 0, -1)}, len=round(float(np.median([x[2] for x in old])), 0) if len(old) >= 2 else None, nold=len(old), nxt=nxt, fw=round(100 * float(F[same].mean()), 2) if len(same) >= 20 else None, fu=round(100 * float((F[same] > 0).mean())) if len(same) >= 20 else None, nf=int(len(same)))
def grade(x):
    """A: a straight strong trend in prices that are not wild; C: falling, or prices wilder than in 85 of 100 days of its own year; B: the rest. Found on 2018-22, held on 2023-26, for purchases of shares (regime.json)."""
    return "C" if x["st"] < 0 or x["pc"] > .85 else "A" if x["ts"] >= 75 else "B"
EV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "regime.json"))) if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "regime.json")) else None
def votes(x, d, kind="move"):
    """The word of each tool on side d: 1 for, -1 against, 0 silent. The seventh speaks only where both stretches of the test agree."""
    s = x["st"] * d; up = x["dip"] > x["dim"]; r = cell(x, kind) if d > 0 else None
    return dict(ts=s if x["ts"] >= 75 else 0, db=1 if x["db"] * d > .4 else -1 if x["db"] * d < -.1 else 0, rv=-1 if x["pc"] > .85 else 0, ax=(1 if up == (d > 0) else -1) if x["adx"] >= 35 else 0, tn=s if (x["age"] or 99) > 3 else 0, mp=0 if x["fw"] is None else 1 if x["fw"] * d > 2.5 and (x["fu"] >= 55 if d > 0 else x["fu"] <= 45) else -1 if x["fw"] * d < -2.5 and (x["fu"] <= 45 if d > 0 else x["fu"] >= 55) else 0, pf=0 if not r or None in r else 1 if min(r[0]["avg"], r[1]["avg"]) > .1 else -1 if max(r[0]["avg"], r[1]["avg"]) < .03 else 0)
def cell(x, kind): return EV[kind]["cell"].get(f"{x['st']}|{x['vs']}") if EV and kind in ("move", "dip") else None
def name(x): return f"{TR[x['st']]}, {VO[x['vs']]}"
def words(x, d=1, kind="move"):
    p = lambda v: f"{v:+.1f}%"; r = cell(x, kind); nx = max(x["nxt"], key=lambda k: x["nxt"][k]) if any(x["nxt"].values()) else None; warn = x["raw"] != x["st"]
    return dict(ts=f"ताक़त 100 में {x['ts']:.0f}" + (": बहुत सीधी चाल" if x["ts"] >= 75 else ": ट्रेंड है" if x["ts"] >= STRONG else ": ट्रेंड नहीं, इधर-उधर की चाल"), db=f"झुकाव {x['db']:+.2f} (−1 पूरा नीचे, +1 पूरा ऊपर)", rv=f"20 दिन की असली volatility सालाना {x['rv']:.0f}%; अपने पिछले साल के 100 में {100 * x['pc']:.0f} दिनों से ज़्यादा" + (". बहुत तेज़, यहाँ stop जल्दी लगते हैं" if x["pc"] > .85 else ""),
        ax=f"ADX {x['adx']:.0f}, 5 दिन में {x['up5']:+.0f} ({'ट्रेंड मज़बूत हो रहा है' if x['up5'] > 0 else 'ट्रेंड थक रहा है'}); ATR भाव का {x['atp']:.1f}%, आम से {x['ex']:.1f} गुना ({'चाल फैल रही है' if x['ex'] > 1.1 else 'चाल सिकुड़ रही है' if x['ex'] < .9 else 'चाल आम जैसी'})",
        tn=f"हालत: {TR[x['st']]}" + (f", {x['age']} candle से" if x["age"] else ", बहुत समय से") + (f"; उससे पहले {TR[x['was']]}" if x["was"] is not None else "") + (f". चेतावनी: अब {TR[x['raw']]} जैसा दिख रहा है, {HOLD} candle टिका तो हालत बदलेगी" if warn else ""),
        mp=(f"पहले ऐसी हालत आम तौर पर {x['len']:.0f} candle चली ({x['nold']} बार)" if x["len"] else "ऐसी हालत का पुराना रिकॉर्ड कम है") + (f"; उसके बाद ज़्यादातर {TR[nx]} आया" if nx is not None else "") + (f". ऐसे दिनों के {AHEAD} candle बाद औसत {p(x['fw'])}, 100 में {x['fu']} बार ऊपर" if x["fw"] is not None else ""),
        pf="इस तरह के सौदे का हालत के हिसाब से रिकॉर्ड नहीं" if not r or None in r else f"इसी हालत ({name(x)}) में ऐसी ख़रीद: {EV['years'][0]} में औसत जोखिम का {r[0]['avg']:+.2f} गुना ({r[0]['n']:,} सौदे), {EV['years'][1]} में {r[1]['avg']:+.2f} ({r[1]['n']:,} सौदे)")
GR = dict(A="A: सबसे अच्छी हालत", B="B: ठीक हालत", C="C: ख़राब हालत")
def judge(x, d, kind):
    """(may the trade go on, reason, grade). Only purchases of shares were tested by regime, so only they can be stopped here; for the rest the seven tools tell what they see."""
    g = grade(x)
    if kind not in ("move", "dip") or d < 0: return True, f"बाज़ार की हालत: {name(x)}. इस तरह के सौदे पर हालत का नियम परखा नहीं गया, इसलिए सिर्फ़ जानकारी", None
    return g != "C", f"हालत {g}: " + dict(A="ट्रेंड बहुत सीधा है और उतार-चढ़ाव काबू में", B=name(x), C="शेयर गिरावट की हालत में है" if x["st"] < 0 else "उतार-चढ़ाव अपने साल के सबसे ऊँचे 15% में है; ऐसे में ख़रीद जाँच में कमज़ोर निकली")[g], g
def report(x, d, kind):
    ok, w, g = judge(x, d, kind); V, W = votes(x, d or 1, kind), words(x, d, kind); return dict(ok=ok, why=w, g=g, gn=GR.get(g), name=name(x), L=[dict(k=k, n=n, j=j, v=V[k] if d else 0, w=W[k]) for k, (n, j) in TOOLS.items()])
