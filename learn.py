"""Three helpers around the engine. None of them can raise risk or place an order.
analog(): nearest-neighbour model, "which past days looked like today, and what followed".
review(): self-correction. Tags each closed trade with its mistake and cuts or pauses weak strategies.
detect(): error detection. Checks data, prices, stops and bookkeeping; repairs what it safely can."""
import json, math, time
import market as mk, strategies as st

def _rank(x, i, n=250):
    w = [v for v in x[max(0, i-n+1):i+1] if v == v]; return sum(v <= x[i] for v in w) / len(w) if w else .5
def _feat(s, i):
    a, c = s.ind, s.close[i]
    f = [(c - a["ema50"][i]) / a["atr"][i] / 3, (a["ema50"][i] / a["ema200"][i] - 1) * 15, (a["rsi14"][i] - 50) / 12, (a["adx"][i] - 22) / 8,
         (c / s.close[i-20] - 1) * 20, (_rank(a["bb_width"], i) - .5) * 3, (_rank(a["atr_pct"], i) - .5) * 3]
    return f if all(v == v for v in f) else None
def analog(s, i=None, k=40, ahead=10):
    """Uses only days whose outcome was already known at bar i; keeps picks at least 5 days apart."""
    i = len(s) - 1 if i is None else i; t = _feat(s, i)
    if not t: return None
    if not hasattr(s, "_f"): s._f = {}
    d = []
    for j in range(260, i - ahead):
        if j not in s._f: s._f[j] = _feat(s, j)
        if s._f[j]: d.append((sum((a - b) ** 2 for a, b in zip(t, s._f[j])), j))
    d.sort(); pick = []
    for _, j in d:
        if all(abs(j - p) >= 5 for p in pick): pick.append(j)
        if len(pick) == k: break
    if len(pick) < 20: return None
    r = sorted(s.close[j+ahead] / s.close[j] - 1 for j in pick); base = [s.close[j+ahead] / s.close[j] - 1 for j in range(260, i - ahead)]
    c = s.close[i]; n = len(r)
    return dict(n=n, up=round(100 * sum(x > 0 for x in r) / n), usual=round(100 * sum(x > 0 for x in base) / len(base)), mid=round(100 * r[n//2], 2),
                low=round(c * (1 + r[int(n*.1)])), high=round(c * (1 + r[int(n*.9)])), days=ahead, like=[s.dates[j].isoformat() for j in pick[:3]])

MIN, LOOK = 8, 20
REG = dict(strong_bull="तेज़ बढ़त", bull="बढ़त", sideways="बीच में", bear="गिरावट", strong_bear="तेज़ गिरावट")
def context(m):
    """Market condition at entry, stored with every trade."""
    v = m.get("vix_rank"); return dict(reg=m.get("regime"), vix="कम" if v is not None and v < .4 else "ज़्यादा" if v is not None and v > .6 else "सामान्य", nifty=m.get("nifty"), quiet=bool(m.get("squeeze")))
def lesson(t, m):
    """Why this trade won or lost, from what actually happened to it and to the market."""
    inst, c = json.loads(t["inst"]), json.loads(t["ctx"] or "{}"); a = t["buy_value"] / t["bought"]; per = max(1e-9, a - t["init_stop"])
    r = t["pnl"] / (per * t["bought"]); pk = ((t["peak"] or a) - a) / per; ex = t["sell_value"] / t["sold"]; hours = (t["closed"] - t["opened"]) / 3600
    mv = (m["nifty"] / c["nifty"] - 1) * 100 if c.get("nifty") and m.get("nifty") and hours > 20 else None; now = m.get("regime")
    if t["pnl"] >= 0:
        if pk >= 2: return r, "बड़ी चाल पकड़ी", f"भाव जोखिम के {pk:.1f} गुना तक गया और trailing stop ने मुनाफ़ा बचाया"
        if mv is not None and mv > 1.5: return r, "बाज़ार साथ था", f"इस दौरान NIFTY {mv:+.1f}% चला, पूरा बाज़ार मदद में था"
        if t["exit_reason"] in ("वापसी पूरी हुई", "मुनाफ़े का लक्ष्य मिला"): return r, "नियम का लक्ष्य मिला", "सौदा ठीक योजना के मुताबिक पूरा हुआ"
        return r, "छोटा मुनाफ़ा", "चाल छोटी रही, stop ने मुनाफ़े में ही निकाल दिया"
    if t["exit_reason"] in ("Stop-loss", "Trailing stop") and (t["stop"] - ex) / per > .3: return r, "भाव फिसला", "Stop से काफ़ी नीचे बिका: रात का gap या तेज़ गिरावट"
    if pk >= 1: return r, "मुनाफ़ा लौटा", f"पहले जोखिम का {pk:.1f} गुना मुनाफ़ा था, फिर पूरा लौट गया"
    if mv is not None and mv < -1.5: return r, "पूरा बाज़ार गिरा", f"इस दौरान NIFTY {mv:+.1f}% गिरा, शेयर अकेला दोषी नहीं"
    if c.get("reg") and now and now != c["reg"]: return r, "बाज़ार की हालत बदली", f"खरीद के समय {REG.get(c['reg'])}, बाद में {REG.get(now)}"
    if hours < 72 and pk < .3: return r, "गलत समय पर खरीद", "खरीदते ही गिरा, कभी ठीक मुनाफ़े में नहीं आया"
    return r, "सामान्य नुकसान", "नियम सही चला पर चाल नहीं आई। stop ने नुकसान सीमित रखा"

def conditions(seen, since=0):
    """Profit and loss by market condition at entry, and by strategy in that condition."""
    A, B = {}, {}
    for v in seen.values():
        if v["at"] <= since: continue
        c = v.get("c") or {}
        for k in ([REG[c["reg"]]] if c.get("reg") in REG else []) + (["डर (VIX) " + c["vix"]] if c.get("vix") else []): A.setdefault(k, []).append(v["r"])
        if c.get("reg"): B.setdefault(v["s"] + "|" + c["reg"], []).append(v["r"])
    f = lambda x: dict(n=len(x), win=round(100 * sum(r > 0 for r in x) / len(x)), r=round(sum(x) / len(x), 2), total=round(sum(x), 1))
    return {k: f(x) for k, x in A.items()}, B

def review(E):
    """Runs after each session. Risk factor per strategy: 1, 0.5 or 0 (rest). Never above 1."""
    S = E.s; seen = S.get("lessons", {}); m = S.get("market") or {}
    for t in S.q("SELECT * FROM trades WHERE status='closed' ORDER BY id"):
        if str(t["id"]) in seen or not t["sold"]: continue
        r, tag, why = lesson(t, m); seen[str(t["id"])] = dict(s=t["strategy"], m=t["mode"], r=round(r, 2), tag=tag, why=why, name=json.loads(t["inst"])["name"], at=t["closed"], c=json.loads(t["ctx"] or "{}"))
    S.set("lessons", seen); F = S.get("factors", {}); today = mk.now().date().isoformat()
    for k in [*st.RULES, *st.OPTIONS]:
        f = F.get(k, dict(f=1, since=0)); x = [v["r"] for v in seen.values() if v["s"] == k and v["at"] > max(f["since"], S.get("learn_since", 0))][-LOOK:]
        if f["f"] == 0:
            if today >= f["until"]: F[k] = dict(f=.5, since=time.time(), why="आराम पूरा, आधे पैसे से दोबारा परख"); S.log(f"सुधार: {name(k)} आधे पैसे से वापस", "learn")
            continue
        if len(x) < MIN: continue
        m = sum(x) / len(x); sd = (sum((v - m) ** 2 for v in x) / (len(x) - 1)) ** .5 or 1e-9; t = m / (sd / math.sqrt(len(x)))
        if m < -.25 and t < -1.5:
            d = mk.now().date()
            for _ in range(20): d = mk.next_day(d)
            new = dict(f=0, since=time.time(), until=d.isoformat(), why=f"{len(x)} सौदों में औसत {m:+.2f}R, यानी जाँच से बहुत नीचे") if f["f"] < 1 or t < -2.3 else dict(f=.5, since=f["since"], why=f"{len(x)} सौदों में औसत {m:+.2f}R, कमज़ोर")
        elif f["f"] < 1 and m > 0: new = dict(f=1, since=f["since"], why=f"{len(x)} सौदों में औसत {m:+.2f}R, फिर ठीक")
        else: continue
        if new["f"] != f["f"]:
            F[k] = new; E.alert(f"सुधार: {name(k)} " + {0: "रोकी गई", .5: "का पैसा आधा किया", 1: "फिर पूरे पैसे पर"}[new["f"]] + f"। {new['why']}", "learn")
    S.set("factors", F); A, B = conditions(seen, S.get("learn_since", 0)); S.set("conditions", A); blocked = S.get("blocked", {})
    for k, x in B.items():   # the same mistake in the same condition: stop repeating it for 60 days
        x = x[-LOOK:]; until = blocked.get(k, {}).get("until", "")
        if until > today or len(x) - blocked.get(k, {}).get("n", 0) < MIN: continue
        mu = sum(x) / len(x); sd = (sum((v - mu) ** 2 for v in x) / (len(x) - 1)) ** .5 or 1e-9
        if mu < -.25 and mu / (sd / math.sqrt(len(x))) < -1.8:
            import datetime as dt; s, r = k.split("|"); blocked[k] = dict(until=(mk.now().date() + dt.timedelta(days=60)).isoformat(), n=len(x))
            E.alert(f"सबक: {name(s)} '{REG.get(r, r)}' में बार-बार नुकसान दे रही थी ({len(x)} सौदे, औसत {mu:+.2f}R)। 60 दिन इस हालत में बंद।", "learn")
    S.set("blocked", blocked)
    return F
def allowed(S, k, reg): return (S.get("blocked", {}).get(f"{k}|{reg}") or {}).get("until", "") <= mk.now().date().isoformat()
def name(k): return (st.RULES.get(k) or st.OPTIONS[k])["name"]

def detect(E):
    """Returns the list of checks. Any unrepaired serious fault pauses new entries (safe mode); exits keep running."""
    S, n, out = E.s, mk.now(), []
    def add(what, ok, fix="", serious=True): out.append(dict(what=what, ok=bool(ok), fix=fix, serious=serious))
    want = mk.last_done(n).isoformat(); fresh = S.get("scan_day") == want
    if not fresh and not E.scanning:
        E.scan(); fresh = S.get("scan_day") == want
    add("पिछले सत्र का data पूरा", fresh, "" if fresh else "दोबारा मँगाया, अभी नहीं मिला")
    miss = (S.get("market") or {}).get("missing") or []; add("सभी शेयरों का data", len(miss) <= 5, f"{len(miss)} शेयर छूटे: " + ", ".join(miss[:5]) if miss else "")
    bad = []
    for t in E.open_trades():
        if t["status"] == "wait_buy": continue
        if t["bought"] and t["stop"] < t["init_stop"] - 1e-6: S.update("trades", t["id"], stop=t["init_stop"]); bad.append(t["symbol"])
    add("हर सौदे का stop अपनी जगह", True, "ठीक किया: " + ", ".join(bad) if bad else "")
    wrong = [t["id"] for t in S.q("SELECT * FROM trades WHERE status='closed'") if abs(t["pnl"] - (t["sell_value"] - t["buy_value"] - t["costs"])) > 1 or t["sold"] != t["bought"]]
    add("हिसाब का मिलान", not wrong, f"{len(wrong)} सौदों का हिसाब नहीं मिला" if wrong else "")
    dup = S.q("SELECT symbol,strategy,mode,COUNT(*) c FROM trades WHERE status NOT IN('closed','failed') GROUP BY 1,2,3 HAVING c>1"); add("कोई सौदा दो बार नहीं", not dup, "दोहरा: " + ", ".join(d["symbol"] for d in dup) if dup else "")
    if mk.is_open(n):
        old = [t["symbol"] for t in E.open_trades() if t["bought"] and time.time() - (t["last_at"] or 0) > 900]; add("खुले सौदों के ताज़ा भाव", not old, "भाव नहीं: " + ", ".join(old) if old else "")
        eq = [(t["symbol"], json.loads(t["inst"])["key"]) for t in E.open_trades() if json.loads(t["inst"])["kind"] == "EQ"][:5]; off = []
        if eq and E.dhan_ok():
            y = mk.yahoo_quotes([s for s, _ in eq])
            for s, k in eq:
                q = E.quotes.get(k)
                if q and q["src"] == "Dhan" and s in y and time.time() - y[s]["at"] < 1200 and abs(q["ltp"] / y[s]["ltp"] - 1) > .05: off.append(s)
        add("Dhan और दूसरे स्रोत के भाव मेल", not off, "फ़र्क़: " + ", ".join(off) if off else "")
    add("बाज़ार की live नज़र", "look" not in E.err, E.err.get("look", ""), serious=False)
    add("Engine बिना रुके", "loop" not in E.err, E.err.get("loop", ""))
    try: S.set("_probe", time.time()); ok = S.one("PRAGMA quick_check")["quick_check"] == "ok"
    except Exception: ok = False
    add("Database सही", ok)
    safe = any(not c["ok"] and c["serious"] for c in out); was = bool(S.get("safe")); S.set("safe", safe); S.set("checks", dict(at=time.time(), list=out))
    if safe and not was: E.alert("गड़बड़ पकड़ी, नई खरीद रोकी: " + "; ".join(c["what"] for c in out if not c["ok"]) + "। Stop चलते रहेंगे।", "warn")
    if was and not safe: S.log("गड़बड़ ठीक हुई, नई खरीद फिर चालू", "learn")
    return out
