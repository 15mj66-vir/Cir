"""Seven checks before a trade (27 Dec 2026, on the owner's order, from the lesson he shared): the larger trend, swing structure, liquidity, break of structure, displacement, volume with order flow, reward against risk.
Three of them were agents of the chart room already (the larger chart, the swings with their breaks, volume). Four are new here and enter nothing twice: a liquidity agent, a displacement agent, an order flow agent and a reward-to-risk agent. `report` puts all seven side by side for one trade.
Everything is taken from finished candles; a turning point counts only from the candle that confirmed it. Order flow is worked out from where each candle closed in its range and its volume, an estimate; the live order book is told beside it where the app reads one. How far the checks can be trusted is in `seven.json` (research/seven_2026-12-27). Nothing here can send an order."""
import json, os
import numpy as np
import chartx as X, quant as Q
TOOLS = dict(lq=("Liquidity एजेंट", "stop कहाँ जमा हैं और अभी किस तरफ़ के उड़ाए गए"), dp=("Displacement एजेंट", "तेज़, बड़ी और एकतरफ़ा candle, और उसकी छोड़ी ख़ाली जगह"), of=("Order Flow एजेंट", "हर candle में ख़रीदार जीते या बेचने वाले"), rr=("Risk-to-Reward एजेंट", "जितना जोखिम, उससे कितना गुना आगे जगह है"))
ROWS = (("ht", "बड़े समय का ट्रेंड"), ("sw", "Swing Structure"), ("lq", "Liquidity"), ("bo", "Break of Structure"), ("dp", "Displacement"), ("vf", "Volume और Order Flow"), ("rr", "Risk-to-Reward"))
NEAR, BODY, RR = 5, 1.2, 2.          # candles in which a sweep or a displacement is fresh; body in ATR; the owner's least reward for one of risk
def pools(S, h, l, c, a):
    """Where stops rest: confirmed turning points no later candle has passed. Two or more within a quarter ATR are equal highs or lows. ([price, how many] above, below), nearest first."""
    n = len(c); px = c[-1]; R = {1: [], -1: []}
    for i, p, s, t in S:
        if i + 1 >= n or not ((h[i + 1:] > p).any() if s > 0 else (l[i + 1:] < p).any()): R[s].append(p)
    def pack(P, s):
        G = []
        for p in sorted(P, reverse=s < 0):
            if G and abs(p - G[-1][-1]) <= .25 * a: G[-1].append(p)
            else: G.append([p])
        return [[float(max(g) if s > 0 else min(g)), len(g)] for g in G]
    return [g for g in pack(R[1], 1) if g[0] > px][:3], [g for g in pack(R[-1], -1) if g[0] < px][:3]
def sweep(S, h, l, c, k=NEAR):
    """The last raid within k candles: price went through a turning point confirmed before it and the same candle closed back. s: 1 stops below were taken and price came back up, -1 the other way."""
    n = len(c)
    for t in range(n - 1, max(0, n - 1 - k), -1):
        for i, p, s, q in reversed(S[-12:]):
            if q >= t: continue
            if s < 0 and l[t] < p < c[t] and not (l[i + 1:t] < p).any() and not (c[t:] < p).any(): return dict(s=1, p=float(p), ago=n - 1 - t)
            if s > 0 and h[t] > p > c[t] and not (h[i + 1:t] > p).any() and not (c[t:] > p).any(): return dict(s=-1, p=float(p), ago=n - 1 - t)
    return None
def shove(o, h, l, c, a, k=NEAR):
    """The last displacement within k candles: body of 1.2 usual ranges or more, seven tenths of the candle, and half of it not given back since. gap: the empty space it left (fair value gap), None when filled or not there."""
    n = len(c)
    for t in range(n - 1, max(1, n - 1 - k), -1):
        b = c[t] - o[t]; s = 1 if b > 0 else -1; m = (o[t] + c[t]) / 2
        if abs(b) < BODY * a[t - 1] or abs(b) < .7 * (h[t] - l[t]) or ((c[t:] - m) * s < 0).any(): continue
        g = None
        if t + 1 < n and t > 0:
            x, y = (h[t - 1], l[t + 1]) if s > 0 else (h[t + 1], l[t - 1])
            if y > x and not ((l[t + 2:] <= x).any() if s > 0 else (h[t + 2:] >= y).any()): g = [float(x), float(y)]
        return dict(s=s, b=round(float(abs(b) / a[t - 1]), 1), ago=n - 1 - t, gap=g)
    return None
def flow(h, l, c, v, k=20):
    """-1 to 1: each candle's volume shared out by where it closed in its own range."""
    if not v[-k:].max() > 0: return None
    w = (2 * c[-k:] - h[-k:] - l[-k:]) / np.maximum(h[-k:] - l[-k:], 1e-9); return round(float((w * v[-k:]).sum() / v[-k:].sum()), 2)
def plan(f, S, up, dn, side):
    """Stop where the app's teams put it (behind the last demand or supply, 1.2 to 3 ATR), aim at the nearest resting stops or tested level more than half an ATR away. to None: nothing in the way."""
    i = len(f["c"]) - 1; e = float(f["c"][-1]); a = float(f["atr"][-1]); st = float(Q.first_stop(f, i, e, side)); lo, hi = X.levels(S, a, e); P = [p for p, _ in (up if side > 0 else dn)] + [z["p"] for z in (hi if side > 0 else lo)]; P = [p for p in P if (p - e) * side > .5 * a]; to = float(min(P) if side > 0 else max(P)) if P else None
    return dict(e=e, st=st, to=to, r=round((to - e) * side / max((e - st) * side, 1e-9), 1) if to is not None else None)
def look(o, h, l, c, v):
    """What the four new tools hold on the last finished candle. At least 60 candles."""
    f = Q.features(o, h, l, c, np.maximum(v, 1)); a = f["atr"]; S = X.swings(h, l, a); up, dn = pools(S, h, l, c, float(a[-1]))
    return dict(up=up, dn=dn, sweep=sweep(S, h, l, c), dp=shove(o, h, l, c, a), of=flow(h, l, c, v), rr={"1": plan(f, S, up, dn, 1), "-1": plan(f, S, up, dn, -1)})
def sg(x, a): return 1 if x > a else -1 if x < -a else 0
def words4(z, d, m=None):
    """The four new tools: {name: (word for the chart itself, what is seen)}. The word of reward to risk is for side d. m: the live order book's numbers, told only."""
    p = lambda v: f"₹{v:,.2f}" if v < 1000 else f"₹{v:,.0f}"; ago = lambda n: "इसी candle में" if n == 0 else f"{n} candle पहले"; pl = lambda g: p(g[0]) + (f" ({g[1]} बराबर मोड़)" if g[1] > 1 else ""); w, q, r = z["sweep"], z["dp"], z["rr"]["1" if d >= 0 else "-1"]; o = z["of"]
    lq = (f"{ago(w['ago'])} {p(w['p'])} के {'नीचे' if w['s'] > 0 else 'ऊपर'} के stop उड़ाकर भाव वापस {'ऊपर' if w['s'] > 0 else 'नीचे'} आया" if w else "हाल में किसी तरफ़ के stop उड़ाकर भाव नहीं पलटा") + "; ऊपर जमा: " + (pl(z["up"][0]) if z["up"] else "कोई नहीं") + ", नीचे जमा: " + (pl(z["dn"][0]) if z["dn"] else "कोई नहीं")
    dp = f"{ago(q['ago'])} {'ऊपर' if q['s'] > 0 else 'नीचे'} की तेज़ candle, शरीर {q['b']} ATR" + (f"; ख़ाली जगह (FVG) {p(q['gap'][0])} से {p(q['gap'][1])}" if q["gap"] else "") if q else f"पिछली {NEAR} candle में कोई तेज़ एकतरफ़ा चाल नहीं"
    of = "इसमें मात्रा का डेटा नहीं आता" if o is None else f"20 candle में {'ख़रीदारों' if o > 0 else 'बेचने वालों'} का ज़ोर {100 * abs(o):.0f}% (candle कहाँ बंद हुई, उससे अनुमान)"
    if m: of += f"; live order book: सौदों में {'ख़रीद' if m['delta'] > 0 else 'बिक्री'} {100 * abs(m['delta']):.0f}% ज़्यादा, सिर्फ़ सूचना"
    rr = f"Stop {p(r['st'])}; " + (f"पहली रुकावट {p(r['to'])}, यानी जोखिम का {r['r']} गुना" if r["to"] is not None else "सामने कोई रुकावट नहीं, रास्ता खुला")
    return dict(lq=(w["s"] if w else 0, lq), dp=(q["s"] if q else 0, dp), of=(0 if o is None else sg(o, .1), of), rr=(1 if r["r"] is None or r["r"] >= RR else -1, rr))
def rows(z, v, x, d, m=None):
    """The seven checks for side d: [{k, n, v: 1 passed, -1 against, 0 not there}], and the four new tools' words. v, x: the chart room's own votes and values, read there once."""
    F = words4(z, d, m); e = x["ev"]; s = d or 1; b = e["s"] if e and e["ago"] <= 20 else 0; vf = sg(v["vo"] + F["of"][0], 0)
    T = dict(ht=v["wk"], sw=v["st"], lq=F["lq"][0], bo=b, dp=F["dp"][0], vf=vf); return [dict(k=k, n=n, v=F["rr"][0] if k == "rr" else T[k] * s) for k, n in ROWS], F
def day_levels(z, hi, lo, a):
    """For a trade inside the day: the last daily candle's high and low hold stops too. A new reading; the kept one is not touched."""
    px = z["rr"]["1"]["e"]; z = dict(z, up=sorted(z["up"] + ([[hi, 1]] if hi > px else [])), dn=sorted(z["dn"] + ([[lo, 1]] if lo < px else []), reverse=True), rr={k: dict(q) for k, q in z["rr"].items()})
    for k, p in (("1", hi), ("-1", lo)):
        q, s = z["rr"][k], int(k)
        if (p - px) * s > .5 * a and (q["to"] is None or (q["to"] - p) * s > 0): q["to"] = p; q["r"] = round((p - px) * s / max((px - q["st"]) * s, 1e-9), 1)
    return z
_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seven.json"); EV = json.load(open(_F)) if os.path.exists(_F) else None
def report(z, v, x, w, d, kind, m=None):
    """All seven for one trade. w: the chart room's sentences. May say no in one case only: the purchase of a share on a break or a rise with less than twice the risk in front of it. That is the owner's own rule (at least 1:2) and it held in both stretches of the test; for dips and the rest it did not, or was not tested, so there it only informs."""
    L, F = rows(z, v, x, d, m); e = x["ev"]; T = dict(ht=w["wk"], sw=" → ".join(x["sw"]) or "मोड़ अभी नहीं बने", lq=F["lq"][1], bo=f"{e['n']} {'ऊपर' if e['s'] > 0 else 'नीचे'}, {e['ago']} candle पहले" + ("" if e["ago"] <= 20 else "; पुरानी हो गई, गिनी नहीं") if e else "अभी कोई टूटन नहीं", dp=F["dp"][1], vf=w["vo"] + "; " + F["of"][1], rr=F["rr"][1])
    for r in L: r["w"] = T[r["k"]]; r["v"] = r["v"] if d else 0
    a, b = sum(r["v"] > 0 for r in L), sum(r["v"] < 0 for r in L); hard = kind == "move" and d > 0; ok = not hard or L[-1]["v"] > 0
    return dict(ok=ok, hard=hard, a=a, b=b, L=L, why=f"7 में से {a} जाँच साथ, {b} ख़िलाफ़" if ok else f"आगे की जगह जोखिम के {RR:.0f} गुना से कम ({z['rr']['1']['r']} गुना)", new=[[TOOLS[k][0], F[k][1], (F[k][0] if k == "rr" else F[k][0] * (d or 1)) if d else 0] for k in TOOLS])
