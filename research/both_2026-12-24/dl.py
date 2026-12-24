"""NSE's own F&O closing files since July 2024: every stock and index option near the money that traded, nearest two expiries."""
import sys, os, pickle, datetime as dt, concurrent.futures as cf, time
h = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(h, "../..")); import data as D
def one(d):
    p = os.path.join(h, "raw", f"{d}.pkl")
    if os.path.exists(p): return 0
    for k in range(4):
        try: R = D.bhav(d, "FO"); break
        except Exception: time.sleep(2 + 3 * k)
    else: return -1
    if not R: return 0
    F, O = {}, {}; g = lambda r, k: float(r[k] or 0)
    for r in R:
        t, s = r["FinInstrmTp"], r["TckrSymb"]
        if t in ("STF", "IDF"): F.setdefault(s, []).append((r["XpryDt"], g(r, "ClsPric"), g(r, "OpnIntrst"), int(g(r, "NewBrdLotQty")), g(r, "UndrlygPric")))
        elif g(r, "TtlTradgVol") > 0:
            S, K = g(r, "UndrlygPric"), g(r, "StrkPric")
            if S and abs(K / S - 1) < .16: O.setdefault(s, {}).setdefault(r["XpryDt"], {})[K, 1 if r["OptnTp"] == "CE" else -1] = (g(r, "ClsPric"), int(g(r, "TtlTradgVol")), int(g(r, "OpnIntrst")), g(r, "SttlmPric"))
    O = {s: {e: x[e] for e in sorted(x)[:4]} for s, x in O.items()}; pickle.dump((F, O), open(p + ".t", "wb")); os.replace(p + ".t", p); return 1
d0 = dt.date(2024, 7, 8); X = [d0 + dt.timedelta(i) for i in range((dt.date(2026, 12, 24) - d0).days) if (d0 + dt.timedelta(i)).weekday() < 5]
with cf.ProcessPoolExecutor(2) as ex: r = list(ex.map(one, X, chunksize=4))
print(sum(x == 1 for x in r), "files", [str(d) for d, x in zip(X, r) if x < 0][:9])
