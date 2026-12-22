"""The app's AI advisor: reads today's market, the ATM option Greeks and every strategy's tested numbers,
then names the strategy with the best expected profit per rupee of risk. It only picks among strategies that
pass the minimum risk-reward; the engine still takes a trade only when that strategy's own signal appears."""
import quant, strategies as st

def expectancy(t):
    """Average result per 1 unit of risk from the test: win% x reward - loss% x 1."""
    if not t or not t.get("n") or t.get("rr") is None or t.get("win") is None: return None
    p = t["win"] / 100; return round(p * t["rr"] - (1 - p), 2)

def atm_greeks(spot, vix, years):
    if not spot or not vix or not years or years <= 0: return None
    k = round(spot / 50) * 50; out = {}
    for t in ("ce", "pe"):
        g = quant.greeks(spot, k, years, vix / 100, t); out[t] = dict(price=round(quant.price(spot, k, years, vix / 100, t), 1), delta=round(g["delta"], 2), gamma=round(g["gamma"], 5), theta=round(g["theta"], 1), vega=round(g["vega"], 1))
    out["strike"] = k; return out

def candidates(m, intra_today):
    """Strategies that fit today: same-day ones allowed today, option ones the market calls for, stock rules for this trend."""
    c = [(k, "INTRA") for k in intra_today]
    if m and m.get("vix_rank") is not None: c += [(k, st.group(k)) for k in st.wanted(m) if k not in intra_today]
    if st.STOCKS_ON and m: c += [(k, "EQ") for k, v in st.RULES.items() if m.get("regime") in v["when"]]
    return c

def advise(m, intra_today, spot=None, years=None, min_rr=None):
    min_rr = min_rr or st.MIN_RR; rows = []
    for k, g in candidates(m, intra_today):
        R = st.RULES.get(k) if g == "EQ" else st.OPTIONS.get(k)
        if not R: continue
        t = R["test"]; rr = t.get("atr", {}).get("rr", t.get("rr")) if g == "EQ" else t.get("rr"); e = expectancy(dict(t, rr=rr))
        rows.append(dict(key=k, name=R["name"], group=g, rr=rr, win=t.get("win"), n=t.get("n"), exp=e, ok=bool(rr is not None and rr >= min_rr and e is not None and e > 0),
                         paper_only=bool(R.get("trial")), greeks=None if g == "EQ" else st.MAP.get(k, {}).get("greeks"), why=R["why"]))
    rows.sort(key=lambda r: (not r["ok"], -(r["exp"] or -9), -(r["n"] or 0)))
    best = next((r for r in rows if r["ok"]), None); opt = next((r for r in rows if r["ok"] and r["group"] != "EQ"), None)
    G = atm_greeks(spot or (m or {}).get("nifty"), (m or {}).get("vix"), years)
    return dict(best=best, best_option=opt, ranked=rows[:10], greeks=G, min_rr=min_rr, say=speech(m, G, best, min_rr, opt))

def speech(m, G, best, min_rr, opt=None):
    if not m: return "बाज़ार की जानकारी अभी नहीं आई।"
    ph = st.PHASE.get(m.get("phase"), "—"); v = m.get("vix")
    s = f"आज बाज़ार {ph} है। India VIX {v:.1f} है, {'डर कम और options सस्ते' if (m.get('vix_rank') or .5) < .4 else 'डर ज़्यादा और options महंगे' if (m.get('vix_rank') or .5) > .6 else 'डर सामान्य'}। "
    if G: s += f"NIFTY {G['strike']} का CALL: Delta {G['ce']['delta']}, Theta {G['ce']['theta']} रुपये रोज़, Vega {G['ce']['vega']}। PUT: Delta {G['pe']['delta']}। "
    if not best: return s + f"आज कोई रणनीति 1 : {min_rr:g} की शर्त पर पास नहीं हुई, इसलिए आज नया सौदा नहीं।"
    s += f"इसके हिसाब से आज सबसे अच्छी रणनीति: {best['name']}। जाँच में Risk : Reward 1 : {best['rr']:.2f}, हर एक रुपये के जोखिम पर औसत {best['exp']:.2f} रुपये का फ़ायदा। "
    if opt and opt is not best: s += f"Options में Greeks के हिसाब से सबसे अच्छी: {opt['name']}, Risk : Reward 1 : {opt['rr']:.2f}। "
    s += "इसका signal बनते ही ऐप Paper में खुद सौदा लेगा।" if best["paper_only"] else "इसका signal बनते ही ऐप खुद सौदा लेगा; Live में आपकी हाँ ज़रूरी है, जब तक आप पूरा अपने-आप चालू न करें।"
    return s + " यह पुरानी जाँच पर आधारित संभावना है, पक्की भविष्यवाणी नहीं।"
