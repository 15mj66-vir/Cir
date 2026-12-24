"""Offline study: what option prices do around a company's results. Run by hand; writes iv_study.json, which free.py shows.
Every F&O share, every quarterly result filed in the last year. IV = ATM straddle / (0.8 * spot * sqrt(T)) from NSE's official closes, nearest expiry with 6 to 45 days left.
before = the last close that could not know the result; after = the first close that did."""
import collections, datetime as dt, json, os, pickle, re, time
import concurrent.futures as cf
import numpy as np
import data as D
def ivs(d):
    for k in range(3):
        try: R = D.bhav(d, "FO"); break
        except Exception: R = None; time.sleep(2)
    if not R: return d, None
    Z = collections.defaultdict(dict); U = {}
    for r in R:
        if r["FinInstrmTp"] != "STO": continue
        T = (dt.date.fromisoformat(r["XpryDt"]) - d).days
        if not 6 <= T <= 45: continue
        s = r["TckrSymb"]; U[s] = float(r["UndrlygPric"]); Z[s, T].setdefault(float(r["StrkPric"]), {})[r["OptnTp"]] = (float(r["ClsPric"]), float(r["TtlTradgVol"]))
    out = {}
    for (s, T), K in sorted(Z.items(), key=lambda z: z[0][1]):
        if s in out: continue
        k = [x for x, v in K.items() if len(v) == 2 and min(v["CE"][1], v["PE"][1]) > 0]
        if not k: continue
        a = min(k, key=lambda x: abs(x / U[s] - 1))
        if abs(a / U[s] - 1) < .03: v = K[a]; out[s] = (T, (v["CE"][0] + v["PE"][0] - abs(U[s] - a)) / (.8 * U[s] * (T / 365) ** .5), U[s])
    return d, out
if __name__ == "__main__":
    end = D.last_done(D.now()); days = []; d = end
    while len(days) < 262:
        if d.weekday() < 5: days.append(d)
        d -= dt.timedelta(1)
    if os.path.exists("/tmp/ivs.pkl"): I = pickle.load(open("/tmp/ivs.pkl", "rb"))
    else:
        with cf.ThreadPoolExecutor(4) as ex: I = {d: v for d, v in ex.map(ivs, days) if v}
        pickle.dump(I, open("/tmp/ivs.pkl", "wb"))
    days = sorted(I); syms = sorted(I[days[-1]]); print(len(days), "days", len(syms), "shares", flush=True); ev = []
    for s in syms:
        try: F = D.nse("corporate-announcements", index="equities", symbol=s, from_date=f"{days[0]:%d-%m-%Y}", to_date=f"{days[-1]:%d-%m-%Y}")
        except Exception as e: print(s, type(e).__name__, flush=True); time.sleep(5); continue
        T = sorted(dt.datetime.fromisoformat(f["sort_date"]) for f in F if f.get("desc") in ("Outcome of Board Meeting", "Financial Result Updates") and re.search(r"financial results?\b.{0,60}(?:period|quarter)|quarter.{0,40}financial result", f.get("attchmntText") or "", re.I)); last = None
        for t in T:
            if last and (t - last).days < 45 or t.date() <= days[8]: continue
            last = t; i = next((j for j, x in enumerate(days) if x > t.date() or x == t.date() and t.hour * 60 + t.minute < 930), None)
            if i is None or i < 7: continue
            a, b, n = I[days[i - 1]].get(s), I[days[i]].get(s), [I[days[j]].get(s) for j in range(i - 7, i - 4)]; n = [x[1] for x in n if x]
            if a and b and n and a[0] - b[0] < 8 and a[0] > b[0] and abs(b[2] / a[2] - 1) < .3: ev.append(dict(s=s, d=days[i].isoformat(), n=float(np.mean(n)), a=a[1], b=b[1], m=abs(b[2] / a[2] - 1), x=.8 * a[1] / 252 ** .5))
        time.sleep(.35)
    A = {k: np.array([e[k] for e in ev]) for k in "nabmx"}; print(len(ev))
    # what a day's move would have to be for the drop in IV to be paid for: the straddle bought at the close before and sold at the close after
    r = dict(n=len(ev), shares=len({e["s"] for e in ev}), a=ev and min(e["d"] for e in ev), z=ev and max(e["d"] for e in ev), rise=float(np.median(A["a"] / A["n"] - 1)), drop=float(np.median(A["b"] / A["a"] - 1)), fell=float(np.mean(A["b"] < A["a"])), before=float(np.median(A["a"])), after=float(np.median(A["b"])), move=float(np.median(A["m"])), big=float(np.quantile(A["m"], .9)), usual=float(np.median(A["x"])), top=[[s, round(float(np.median([e["b"] / e["a"] - 1 for e in ev if e["s"] == s])), 3), round(float(np.median([e["m"] for e in ev if e["s"] == s])), 4), sum(e["s"] == s for e in ev)] for s in sorted({e["s"] for e in ev})])
    json.dump(r, open("iv_study.json", "w"), ensure_ascii=False); print({k: v for k, v in r.items() if k != "top"})
