"""One table for all teams (the owner, 26 Dec 2026: "are all the agents working together?"). Every team keeps its own paper account, but before a new trade it looks at what the others hold: nobody bets against a colleague in the same name.
Leaving a trade is never stopped here, and the owner's own orders are not touched. It opens nothing."""
import threading
TEAM = dict(ALGO="Algo विभाग", MAIN="मुख्य खाता", OPT="NIFTY ऑप्शन डेस्क", ARENA="एजेंट मुकाबला", TEN="10 साल वाली टीम", TRIO="तीन जोड़ियों वाली टीम", WAVE="Momentum टीम (शेयर)", MOMO="Compression और 5-10 दिन Momentum टीम", OMOM="ऑप्शन Momentum टीम", PLAY="रणनीति टीम", IDX50="NIFTY-SENSEX इंजन", DEC="डिसीजन कैंडल टीम", DEC5="डिसीजन कैंडल टीम, 5 मिनट", HUNT="Setup शिकारी टीम", GREEK="Greeks की algo टीम", DAY="दिन वाली टीम")
LOOPS = dict(engine="मुख्य इंजन", arena="एजेंट मुकाबला, A2A और मुख्य एजेंट", sides="दोनों तरफ़ (CALL और PUT)", ten="10 साल वाली टीम", trio="तीन जोड़ियों वाली टीम", wave="Momentum टीम (शेयर)", momo="Compression और 5-10 दिन Momentum टीम", omom="ऑप्शन Momentum टीम", idx50="NIFTY-SENSEX इंजन", dec="डिसीजन कैंडल, पुरानी 15 मिनट वाली (बंद)", dec5="डिसीजन कैंडल टीम, 5 मिनट", hunt="Setup शिकारी टीम", algo="Algo विभाग", greek="Greeks की algo टीम", school="दिन वाली टीम", schooln="दिन की ट्रेनिंग", premarket="प्री-मार्केट विभाग", hedge="हेजिंग विभाग", desk="विशेषज्ञ विभाग", books="सूक्ष्म लैब", obook="Order Book एजेंट", envir="बाज़ार के वातावरण का विभाग", dept="200 जाँच के 20 विभाग", analysis="एनालिसिस विभाग (30 एजेंट, 619 टूल)")
def side(b, p): return 1 if b in ("TEN", "TRIO", "WAVE", "MOMO") else p.get("side") or p.get("dir") or (0 if p.get("mkt") == "OPT" else 1)
def held(E):
    """[(team, name, direction)] of every open trade of every team."""
    R = []
    for b in TEAM:
        for p in [p for p in E.s.pos(b, "OPEN") if not p.get("watch")] + (E.s.pos(b, "OPENING") if b == "MAIN" else []): R.append((E.arena.R[p["agent"]]["n"] if b == "ARENA" and p.get("agent") in E.arena.R else TEAM[b], p["sym"], side(b, p)))
    return R
def why(E, sym, d, k=None, who=""):
    """The reason against a new trade, or None: a colleague holds the opposite side of the same name, or the chart room, which reads this very chart first, said no."""
    w = E.outside(sym) if hasattr(E, "outside") else None          # the owner names the markets: said before any chart is read
    if w: return w
    t = next((t for t, s, x in held(E) if s == sym and x * d < 0), None); return f"{t} इसी में {'गिरावट' if d > 0 else 'तेज़ी'} का सौदा रखे है; टीमें एक-दूसरे के ख़िलाफ़ नहीं जातीं" if t else E.room.why(sym, d, k, who) if getattr(E, "room", None) else None
def view(E):
    H = held(E); up, dn = {}, {}
    for t, s, x in H: (up if x > 0 else dn if x < 0 else {}).setdefault(s, set()).add(t)
    A = {t.name for t in threading.enumerate()}; agree = sorted(((s, sorted(v)) for z in (up, dn) for s, v in z.items() if len(v) > 1), key=lambda x: -len(x[1])); return dict(run=[dict(n=n, ok=k in A) for k, n in LOOPS.items()], open=len(H), clash=[dict(s=s, a=sorted(up[s]), b=sorted(dn[s])) for s in sorted(set(up) & set(dn))], agree=[dict(s=s, t=t) for s, t in agree[:10]])
def health(E): v = view(E); return dict(run=sum(r["ok"] for r in v["run"]), of=len(v["run"]), dead=[r["n"] for r in v["run"] if not r["ok"]], open=v["open"], clash=[c["s"] for c in v["clash"]], agree=len(v["agree"]))
