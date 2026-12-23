"""Risk Guardian: the highest authority. It can refuse or shrink any trade; no other part can change its answer or its limits."""
import math
PROFILE = dict(safe=("सुरक्षित (PDF)", .01, 10, .20), mid=("संतुलित", .02, 10, .20), fast=("तेज़", .03, 15, .12))
RISK, DAY, WEEK, WARN, HALT = .005, .01, .025, .03, .05
def limits(profile, eq): p = PROFILE[profile]; return dict(trade=RISK * eq, open=p[1] * eq, day=DAY * eq, week=WEEK * eq, warn=WARN, halt=HALT, maxpos=p[2], perpos=p[3])
def open_risk(P): return sum(max(0.0, (p["entry"] - p["stop"]) * p["side"]) * p["qty"] * p.get("mult", 1) for p in P)
def halts(A):
    """Reasons that stop every NEW entry. Exits always keep running. A: account facts."""
    L = limits(A["profile"], A["start"]); R = []
    if A["paused"]: R.append("Kill Switch 1: आपने नई एंट्री रोकी है")
    if A["emergency"]: R.append("Kill Switch 2: आपातकालीन बंदी")
    if A["day"] <= -L["day"]: R.append(f"आज का नुकसान ₹{-A['day']:,.0f}, सीमा ₹{L['day']:,.0f}")
    if A["week"] <= -L["week"]: R.append(f"हफ़्ते का नुकसान ₹{-A['week']:,.0f}, सीमा ₹{L['week']:,.0f}")
    if A["dd"] >= HALT and not A["reviewed"]: R.append(f"Drawdown {A['dd'] * 100:.1f}%: समीक्षा तक नई एंट्री बंद")
    if A["mismatch"]: R.append("खाते का मिलान नहीं हुआ (Reconciliation)")
    return R
def review(t, A, P):
    """Fifteen checks on one proposal t. Returns (allowed quantity, checks). Quantity 0 means veto."""
    L = limits(A["profile"], A["eq"]); C = []; ok = lambda n, g, w: C.append(dict(n=n, ok=bool(g), w=w)) or bool(g)
    e, s, sd, m, lot = t["entry"], t["stop"], t["side"], t.get("mult", 1), t.get("lot", 1); per = (e - s) * sd * m; cost = e * m * t["cost"]
    H = halts(A); ok("Kill Switch", not A["paused"] and not A["emergency"], "चालू" if not (A["paused"] or A["emergency"]) else "नई एंट्री बंद")
    ok("Pre-Trade / डेटा", not t.get("bad"), t.get("bad") or "भाव ताज़ा और सही"); ok("Stop Loss", per > 0 and per / (e * m) < .25, f"stop {abs(e - s) / e * 100:.1f}% दूर, बाज़ार के ढाँचे पर")
    budget = L["trade"] * (.5 if A["dd"] >= WARN or A.get("vix", 0) > 25 else 1) * t.get("scale", 1); room = L["open"] - open_risk(P); b = min(budget, room)
    ok("Portfolio Exposure", room >= .3 * budget, f"खुला जोखिम ₹{open_risk(P):,.0f} / सीमा ₹{L['open']:,.0f}"); ok("कुल पोज़ीशन", len(P) < L["maxpos"], f"{len(P)} / {L['maxpos']}")
    same = [p for p in P if p.get("sector") and p.get("sector") == t.get("sector")]; hi = max([t["corr"](p) for p in P if p["mkt"] == t["mkt"]] or [0]); ok("Correlation", len(same) < 3 and hi < .8, f"इसी सेक्टर में {len(same)}, सबसे ज़्यादा मेल {hi:.2f}")
    ok("Liquidity", t.get("turn", 1e12) >= 1e8, f"रोज़ का कारोबार ₹{t.get('turn', 0) / 1e7:,.0f} करोड़" if t.get("turn") else "MCX का सक्रिय contract")
    ok("Gap Risk", not t.get("event") and t["atrp"] < .09, t.get("event") or f"रोज़ की चाल {t['atrp'] * 100:.1f}%"); ok("Volatility", A.get("vix", 0) < 35, f"India VIX {A.get('vix', 0):.1f}")
    ok("Daily / Weekly Limit", A["day"] > -limits(A["profile"], A["start"])["day"] and A["week"] > -limits(A["profile"], A["start"])["week"], f"आज ₹{A['day']:,.0f}, हफ़्ता ₹{A['week']:,.0f}")
    ok("Drawdown", A["dd"] < HALT or A["reviewed"], f"{A['dd'] * 100:.1f}% (चेतावनी 3%, रोक 5%)"); ok("Model Risk", not t.get("modelbad"), t.get("modelbad") or "रणनीति का हाल का रिकॉर्ड ठीक"); ok("Execution / मिलान", not A["mismatch"], "खाता मिला हुआ है" if not A["mismatch"] else "मिलान की गड़बड़ी")
    q = 0
    if per > 0: q = math.floor(min(b / (per + cost), L["perpos"] * A["eq"] / (e * m * t.get("margin", 1)), max(0, A["cash"]) / (e * m * t.get("margin", 1) * 1.003)) / lot) * lot
    ok("Margin / नकद", q * e * m * t.get("margin", 1) <= A["cash"] + 1 and A["cash"] > 0, f"उपलब्ध ₹{A['cash']:,.0f}"); ok("Position Size", q > 0 and q * e * m >= .02 * A["eq"] * (t["mkt"] == "EQ"), f"{q:,.0f} {t.get('unit', 'शेयर')}, अधिकतम नुकसान ₹{q * (per + cost):,.0f}" if q else "एक लॉट भी ₹ जोखिम सीमा में नहीं आता")
    return (q if all(c["ok"] for c in C) else 0), C
