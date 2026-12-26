"""The join between the measuring tools and the agents (26 Dec 2026; the owner: "are the agents trained to use the tools?").
Every new trade carries what each tool said at that moment. When the tools together speak against the trade, it is taken at half size; they can never make a trade larger, open one or loosen a limit. When a trade ends, each tool that had spoken gets a right or a wrong, and a tool that is often right counts for more in the next vote.
Also here: the EMA groups and the weekly filter, the two names of the 528-page file that had not been built."""
import time
import numpy as np
MIN, AGAINST, OLD = .15, -.15, 4 * 86400
def side(p): return p.get("side") or p.get("dir") or (1 if p.get("mkt") != "OPT" else 0)
def record(s):
    """{tool: [times right, times spoken]} over the finished paper trades that carried the tools' words."""
    o = {}
    for b in ("ARENA", "TEN", "TRIO", "WAVE", "DAY"):
        for p in s.pos(b, "CLOSED"):
            t, d, g = p.get("tl"), side(p), p.get("pnl")
            if not t or not d or not g: continue
            for k, v in t["v"].items():
                if abs(v) >= MIN: r = o.setdefault(k, [0, 0]); r[1] += 1; r[0] += (v * d > 0) == (g > 0)
    return o
def weight(r): return 1. if not r or not r[1] else float(np.clip(1 + 3 * (r[0] / r[1] - .5) * r[1] / (r[1] + 30), .25, 2.))          # thirty trades count as much as the start value
def vote(E):
    """What the tools say of the market now, or None when fewer than four speak. d: -1 (fall) to 1 (rise)."""
    R = getattr(getattr(E, "ic", None), "R", None) or {}; V = {k: float(r["v"]) for k, r in R.items() if k != "court" and r.get("st") == "ok" and r.get("v") is not None and time.time() - (r.get("at") or 0) < OLD}
    if len(V) < 4: return None
    c = getattr(E, "_pn", None)
    if not c or time.time() - c[0] > 300: c = E._pn = (time.time(), record(E.s))
    w = {k: weight(c[1].get(k)) for k in V}; return dict(d=round(sum(w[k] * V[k] for k in V) / sum(w.values()), 3), v={k: round(v, 2) for k, v in V.items()})
def size(t, d): return .5 if t and d and t["d"] * d <= AGAINST else 1.
def words(t, d, cut=True):
    if not t or not d: return ""
    a = sum(v * d >= MIN for v in t["v"].values()); b = sum(v * d <= -MIN for v in t["v"].values()); return f"; tools: {a} साथ, {b} ख़िलाफ़" + (", इसलिए आधी मात्रा" if cut and size(t, d) < 1 else "")
# ---------- on the screen ----------
def t_vote(F):
    from intel import TOOLS, Wait, clip
    E = F.E; t = vote(E); nm = {k: n for k, n, *_ in TOOLS}; o = record(E.s)
    if not t: raise Wait("पहले बाकी tools का हिसाब आएगा")
    n = sum(bool(p.get("tl")) for b in ("ARENA", "TEN", "TRIO", "WAVE", "DAY") for p in E.s.pos(b, "OPEN") + E.s.pos(b, "CLOSED")); L = sorted(t["v"].items(), key=lambda x: -abs(x[1])); T = sorted(((r[0] / r[1], r[1], k) for k, r in o.items() if r[1] >= 5), reverse=True); up, dn = size(t, 1), size(t, -1)
    R = [["ख़रीद के नए सौदे", "पूरी मात्रा" if up == 1 else "आधी मात्रा"], ["गिरावट वाले नए सौदे", "पूरी मात्रा" if dn == 1 else "आधी मात्रा (एक लॉट से कम नहीं हो सकता)"], ["सबसे ज़ोर से बोलने वाले", "; ".join(f"{nm.get(k, k)} {'▲' if v > 0 else '▼'}" for k, v in L[:4])], ["कितने सौदों पर tools की राय दर्ज", str(n)], *[[f"सही निकला: {nm.get(k, k)}", f"{100 * a:.0f}% ({m} सौदे), वज़न {weight(o[k]):.2f}"] for a, m, k in T[:4]], *[[f"गलत निकला: {nm.get(k, k)}", f"{100 * a:.0f}% ({m} सौदे), वज़न {weight(o[k]):.2f}"] for a, m, k in T[4:][-3:]], ["नियम", "tools मात्रा सिर्फ़ घटा सकते हैं; सौदा बनाना, बढ़ाना या सीमा बदलना उनके बस में नहीं"]]
    if not T: R.insert(4, ["किस tool की राय सही निकली", "कम से कम 5 बंद सौदों के बाद दिखेगा"])
    return None, f"{len(L)} tools की राय हर नए सौदे से जुड़ती है: अभी {'ऊपर' if t['d'] >= MIN else 'नीचे' if t['d'] <= -MIN else 'कोई साफ़ पक्ष नहीं'} ({t['d']:+.2f})", R, None
def emas(C, n):
    """EMA of every row over its own traded days; a missing day keeps the last value."""
    a = 2 / (n + 1); e = np.full(C.shape, np.nan); s = np.full(C.shape[0], np.nan)
    for t in range(C.shape[1]): x = C[:, t]; s = np.where(np.isfinite(x), np.where(np.isfinite(s), s + a * (x - s), x), s); e[:, t] = s
    return e
def groups(C):
    """+1 lead: price over EMA 10 over 20 over 50. -1 lag: the opposite order. 0: mixed."""
    a, b, c = emas(C, 10), emas(C, 20), emas(C, 50); return np.where((C > a) & (a > b) & (b > c), 1, np.where((C < a) & (a < b) & (b < c), -1, 0))
def weekly(C):
    """True where the weekly chart falls: the price is under its ten-week average and that average is lower than four weeks ago."""
    e = emas(C, 50); f = np.full(C.shape, False); f[:, 20:] = (C[:, 20:] < e[:, 20:]) & (e[:, 20:] < e[:, :-20]); return f
def t_ema(F, H=10):
    from intel import Wait
    C = np.where(np.asarray(F.C, float) > 0, F.C, np.nan); U = np.asarray(F.U, bool); n = C.shape[1]
    if n < 150: raise Wait("इतिहास कम है")
    G, W = groups(C), weekly(C); lo = np.full(C.shape, False)
    for t in range(80, n): lo[:, t] = C[:, t] <= np.nanmin(np.where(np.isfinite(C[:, t - 20:t]), C[:, t - 20:t], np.inf), 1)
    S = {k: [] for k in (1, 0, -1, "w", "x")}
    for t in range(80, n - H, H):
        y = C[:, t + H] / C[:, t] - 1; ok = U[:, t] & np.isfinite(y)
        if ok.sum() < 50: continue
        y = y - y[ok].mean()
        for k in (1, 0, -1):
            m = ok & (G[:, t] == k)
            if m.sum() >= 5: S[k].append(y[m].mean())
        for k, m in (("w", ok & lo[:, t] & W[:, t]), ("x", ok & lo[:, t] & ~W[:, t])):
            if m.sum() >= 3: S[k].append(y[m].mean())
    q = lambda k: f"{100 * np.mean(S[k]):+.2f}% औसत, {len(S[k])} में से {sum(v > 0 for v in S[k])} बार बाज़ार से आगे" if len(S[k]) >= 5 else "नमूने कम हैं"; u = U[:, -1] & np.isfinite(C[:, -1]); g = G[:, -1]; N = np.array(F.H.names); r = C[:, -1] / C[:, -21] - 1; top = lambda m, s: ", ".join(N[i] for i in np.where(m)[0][np.argsort(-s * np.nan_to_num(r[m]))][:8]) or "कोई नहीं"; c = [int((u & (g == k)).sum()) for k in (1, 0, -1)]; good = len(S[1]) >= 5 and np.mean(S[1]) > np.mean(S[-1] or [0])
    return None, f"आगे {c[0]}, बीच में {c[1]}, पीछे {c[2]} शेयर; आगे वाले समूह का बीता रिकॉर्ड " + ("पीछे वालों से बेहतर" if good else "पीछे वालों से बेहतर नहीं"), [["आगे (Lead): भाव > EMA 10 > 20 > 50", top(u & (g == 1), 1)], ["पीछे (Lag): उल्टा क्रम", top(u & (g == -1), -1)], ["आगे वाले, अगले 10 दिन", q(1)], ["बीच वाले (Mediocre), अगले 10 दिन", q(0)], ["पीछे वाले, अगले 10 दिन", q(-1)], ["Weekly छन्नी: गिरावट के सौदे लायक", f"{int((u & W[:, -1]).sum())} शेयर, जिनका हफ़्ते का चार्ट भी नीचे है"], ["20 दिन का निचला टूटा, weekly भी नीचे", q("w")], ["20 दिन का निचला टूटा, weekly नीचे नहीं", q("x")], ["ध्यान दें", "प्रतिशत उसी दौर के आम शेयर से फ़र्क है; यह सूचना है, इससे सौदा नहीं बनता"]], None
TOOLS = [("vote", "Tools और एजेंटों का जोड़", "हर नए सौदे पर tools की राय, और किस tool की राय सही निकली", t_vote), ("ema", "EMA समूह और Weekly छन्नी", "आगे, बीच और पीछे वाले शेयर; गिरावट के सौदे में हफ़्ते का चार्ट", t_ema)]
SLOW = {"ema"}
FORM = dict(vote="d = Σ wₖvₖ ÷ Σ wₖ; wₖ = 1 + 3(सही% − 50%)·n ÷ (n + 30); d × दिशा ≤ −0.15 हो तो मात्रा आधी", ema="Lead: भाव > EMA₁₀ > EMA₂₀ > EMA₅₀; Lag: उल्टा; Weekly नीचे: भाव < 50 दिन का EMA और वह 20 दिन पहले से नीचे")
