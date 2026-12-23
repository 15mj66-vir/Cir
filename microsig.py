"""Three engines of the micro lab that passed a ten-year test as complete buying rules, each now an agent with its own paper account.
Test: 24 Dec 2026, NSE shares June 2018 to Dec 2026 (delisted ones included), next-open entry, the app's own stop, exit and costs, three new trades a day, ten open. Six rules were written down first; to join: Profit Factor 1.2 or more, t above 2, better than each of five random pickers, and better than the plain rule it builds on. `research/micro_2026-12-24` repeats it.
`rk` is the average of the last three years only, which the chief's ranking uses."""
import numpy as np, quant as Q
from guests import fresh
NAMES = dict(resmom="अपनी तेज़ी (Residual Momentum)", impact="गहरी liquidity (Kyle/Amihud)", tail="छोटी पूँछ का मोमेंटम (EVT)")
WHAT = dict(resmom="बाज़ार का असर हटाकर ऊपर के 5% शेयर 20 दिन का ऊँचा तोड़ें", impact="उतने ही पैसे पर भाव पहले से 40% कम हिले, यानी कोई चुपचाप माल सोख रहा हो, और 20 दिन का ऊँचा टूटे", tail="6 महीने में 30% चढ़ा शेयर, जिसके बुरे दिन छोटे रहे हों, 20 दिन का ऊँचा तोड़े")
TEST = dict(resmom=dict(n=458, win=37, r=.32, pf=1.54, y="2018–26", rk=.05), impact=dict(n=539, win=37, r=.19, pf=1.32, y="2018–26", rk=.07), tail=dict(n=530, win=36, r=.22, pf=1.38, y="2018–26", rk=.11))
ALL = [["Residual Momentum", "resmom", 458, .32, 1.54, 2.99, .05, 1], ["Extreme Value (छोटी पूँछ)", "tail", 530, .22, 1.38, 2.65, .11, 1], ["Kyle/Amihud Impact", "impact", 539, .19, 1.32, 2.29, .07, 1], ["Hidden Markov छलनी", "hmm", 430, .20, 1.35, 2.29, .06, 0], ["Price Jump", "jump", 474, .16, 1.30, 2.00, -.06, 0], ["Kalman ढाल", "kalman", 617, .16, 1.25, 1.71, -.11, 0]]
WHY = dict(hmm="सादे मोमेंटम (+0.22R) से बेहतर नहीं निकला", jump="भरोसे का स्तर शर्त पर अटका और 2024 से घाटे में", kalman="भरोसे का स्तर कम और 2024 से घाटे में")
def csum(x, n): c = np.cumsum(np.insert(x, 0, 0., axis=1), 1); y = np.full(x.shape, np.nan); y[:, n - 1:] = c[:, n:] - c[:, :-n]; return y
def residual(C, U, n=252, skip=21):
    """Rank of each share's own strength: a year of returns without the last month, less the market's part, over its spread."""
    with np.errstate(all="ignore"): r = np.nan_to_num(C[:, 1:] / C[:, :-1] - 1, nan=0., posinf=0., neginf=0.)
    r = np.c_[np.zeros(len(C)), np.clip(r, -.25, .25)]; m = np.array([r[U[:, t], t].mean() if U[:, t].any() else 0. for t in range(r.shape[1])]); M = np.broadcast_to(m, r.shape); sx, sy, sxx, sxy, syy = (csum(a, n) for a in (M, r, M * M, M * r, r * r)); k = n - skip
    lag = lambda x: np.c_[np.full((len(x), skip), np.nan), csum(x, k)[:, :-skip]]
    with np.errstate(all="ignore"): b = (sxy - sx * sy / n) / (sxx - sx * sx / n); v = np.sqrt(np.maximum((syy - sy * sy / n - b * (sxy - sx * sy / n)) / n, 1e-12)); e = (lag(r) - b * lag(M)) / v
    R = np.zeros(C.shape, np.float32)
    for t in range(n, r.shape[1]):
        u = np.where(U[:, t] & np.isfinite(e[:, t]))[0]
        if len(u) > 20: R[u, t] = np.argsort(np.argsort(e[u, t])) / (len(u) - 1)
    return R
def signals(f, rr):
    h, l, c, v = f["h"], f["l"], f["c"], f["v"]; ret = np.diff(c, prepend=c[0]) / np.r_[c[0], c[:-1]]; il = np.abs(ret) / np.maximum(c * v, 1) * 1e9; t = np.full(len(c), np.nan)
    if len(c) >= 250: t[249:] = np.partition(np.lib.stride_tricks.sliding_window_view(-ret, 250), -4, axis=1)[:, -4]
    with np.errstate(invalid="ignore"):
        new = (c > f["hh20"]) & (Q.shift(c) <= Q.shift(f["hh20"])) & (c > f["e200"]); a = Q.sma(il, 20) / np.maximum(Q.sma(il, 250), 1e-12)
        return dict(resmom=fresh(new & (rr >= .95)), impact=fresh(new & (a < .6) & (f["cpos"] > .6)), tail=fresh(new & (f["mom"] > .3) & (t < 2.2 * Q.roll_std(ret, 120))))
def rows(S, H):
    N = {s: j for j, s in enumerate(H.names)}; R = residual(S["C"], S["U"]); out = []
    for s, f in S["feats"].items():
        j, ix = N[s], f["ix"]; rs = np.nan_to_num(S["RS"][j, ix], nan=.5)
        for k, x in signals(f, R[j, ix]).items():
            for i in np.where(x)[0]:
                if S["U"][j, ix[i]]: out.append(dict(s=s, k=k, t=int(ix[i]), i=int(i), score=float(rs[i]) - 100, c=float(f["c"][i]), a=float(f["atr"][i]), why=WHAT[k] + (f"; अपनी तेज़ी में {R[j, ix[i]] * 100:.0f}वाँ percentile" if k == "resmom" else "")))
    return out
