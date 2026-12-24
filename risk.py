"""Risk Guardian: the highest authority. It can refuse or shrink any trade; no other part can change its answer or its limits."""
import math
import broker
# The owner's limits (24 Dec 2026), in rupees. They do not grow with the account and nothing in the app can raise them.
TRADE, OPEN, DAY, WEEK, PERPOS, MAXPOS, CAP, WARN, HALT = 1000.0, 5000.0, 5000.0, 30000.0, 100000.0, 15, .05, .02, .03
def limits(): return dict(trade=TRADE, open=OPEN, day=DAY, week=WEEK, warn=WARN, halt=HALT, maxpos=MAXPOS, perpos=PERPOS, cap=CAP)
def cap_stop(entry, stop, side=1): return max(stop, entry * (1 - CAP)) if side > 0 else min(stop, entry * (1 + CAP))
def open_risk(P): return sum(max(0.0, (p["entry"] - p["stop"]) * p["side"]) * p["qty"] * p.get("mult", 1) for p in P)
def halts(A):
    """Reasons that stop every NEW entry. Exits always keep running. A: account facts."""
    L = limits(); R = []
    if A["paused"]: R.append("Kill Switch 1: आपने नई एंट्री रोकी है")
    if A["emergency"]: R.append("Kill Switch 2: आपातकालीन बंदी")
    if A["day"] <= -L["day"]: R.append(f"आज का नुकसान ₹{-A['day']:,.0f}, सीमा ₹{L['day']:,.0f}")
    if A["week"] <= -L["week"]: R.append(f"हफ़्ते का नुकसान ₹{-A['week']:,.0f}, सीमा ₹{L['week']:,.0f}")
    if A["dd"] >= HALT and not A["reviewed"] and broker.needs_yes(): R.append(f"Drawdown {A['dd'] * 100:.1f}%: समीक्षा तक नई एंट्री बंद")
    if A["mismatch"]: R.append("खाते का मिलान नहीं हुआ (Reconciliation)")
    return R
def review(t, A, P):
    """Fifteen checks on one proposal t. Returns (allowed quantity, checks). Quantity 0 means veto."""
    L = limits(); C = []; ok = lambda n, g, w: C.append(dict(n=n, ok=bool(g), w=w)) or bool(g)
    e, s, sd, m, lot = t["entry"], t["stop"], t["side"], t.get("mult", 1), t.get("lot", 1); per = (e - s) * sd * m; cost = e * m * t["cost"]
    H = halts(A); ok("Kill Switch", not A["paused"] and not A["emergency"], "चालू" if not (A["paused"] or A["emergency"]) else "नई एंट्री बंद")
    ok("Pre-Trade / डेटा", not t.get("bad"), t.get("bad") or "भाव ताज़ा और सही"); ok("Stop Loss", 0 < per / (e * m) <= CAP + 1e-9, f"stop {abs(e - s) / e * 100:.1f}% दूर, सीमा {CAP * 100:.0f}%")
    budget = L["trade"] * (.5 if A["dd"] >= WARN or A.get("vix", 0) > 25 else 1) * t.get("scale", 1); room = min(L["open"] - open_risk(P) - A.get("optrisk", 0), L["day"] + min(0, A["day"]), L["week"] + min(0, A["week"])); b = min(budget, room) - t.get("fixed", 0)
    ok("Portfolio Exposure", room >= .3 * budget, f"खुला जोखिम ₹{open_risk(P):,.0f} / सीमा ₹{L['open']:,.0f}"); ok("कुल पोज़ीशन", len(P) < L["maxpos"], f"{len(P)} / {L['maxpos']}")
    same = [p for p in P if p.get("sector") and p.get("sector") == t.get("sector")]; hi = max([t["corr"](p) for p in P if p["mkt"] == t["mkt"]] or [0]); ok("Correlation", len(same) < 3 and hi < .8, f"इसी सेक्टर में {len(same)}, सबसे ज़्यादा मेल {hi:.2f}")
    ok("Liquidity", t.get("turn", 1e12) >= 1e8, f"रोज़ का कारोबार ₹{t.get('turn', 0) / 1e7:,.0f} करोड़" if t.get("turn") else "MCX का सक्रिय contract")
    ok("Gap Risk", not t.get("event") and t["atrp"] < .09, t.get("event") or f"रोज़ की चाल {t['atrp'] * 100:.1f}%"); ok("Volatility", A.get("vix", 0) < 35, f"India VIX {A.get('vix', 0):.1f}")
    ok("Daily / Weekly Limit", A["day"] > -DAY and A["week"] > -WEEK, f"आज ₹{A['day']:,.0f} (रोक ₹{DAY:,.0f}), हफ़्ता ₹{A['week']:,.0f} (रोक ₹{WEEK:,.0f})")
    ok("Drawdown", A["dd"] < HALT or A["reviewed"] or not broker.needs_yes(), f"{A['dd'] * 100:.1f}%" + ("; Paper में रुकता नहीं, 2% के बाद आधी मात्रा" if not broker.needs_yes() else " (चेतावनी 2%, रोक 3%)")); ok("Model Risk", not t.get("modelbad"), t.get("modelbad") or "रणनीति का हाल का रिकॉर्ड ठीक"); ok("Execution / मिलान", not A["mismatch"], "खाता मिला हुआ है" if not A["mismatch"] else "मिलान की गड़बड़ी")
    q = 0
    if per > 0: q = math.floor(min(b / (per + cost), L["perpos"] / (e * m * t.get("margin", 1)), max(0, A["cash"]) / (e * m * t.get("margin", 1) * 1.003), t.get("want") or 1e12) / lot) * lot
    ok("Margin / नकद", q * e * m * t.get("margin", 1) <= A["cash"] + 1 and A["cash"] > 0, f"उपलब्ध ₹{A['cash']:,.0f}"); ok("Position Size", q > 0 and q * e * m >= 5000 * (t["mkt"] == "EQ"), f"{q:,.0f} {t.get('unit', 'शेयर')}, stop पर नुकसान ₹{q * (per + cost) + t.get('fixed', 0):,.0f} (खर्च सहित)" if q else "एक लॉट भी ₹ जोखिम सीमा में नहीं आता")
    return (q if all(c["ok"] for c in C) else 0), C
