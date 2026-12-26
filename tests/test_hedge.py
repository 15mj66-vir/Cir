"""The worked examples of the owner's master class (page numbers of his file), the Greeks against numeric slopes, and the department on a made-up chain."""
import datetime as dt, json, math, os, sys, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hedge as H, hmarket as M, hdesk as D
L = lambda *x: [H.leg(*i) for i in x]; pf = lambda l, S, lot: H.profile(l, S, lot)
@pytest.mark.parametrize("l,S,lot,ml,mg,be", [(L((-1, 1, 25200, 150), (1, 1, 25400, 60)), 25000, 75, 8250, 6750, [25290]), (L((-1, 1, 25200, 150), (1, 1, 25400, 70)), 25000, 65, 7800, 5200, [25280]), (L((-1, 1, 56500, 400), (1, 1, 57000, 220)), 56000, 30, 9600, 5400, [56680]), (L((1, 1, 25000, 250), (-1, 1, 25300, 130)), 25000, 65, 7800, 11700, [25120]),
    (L((-1, -1, 24900, 160), (1, -1, 24700, 80)), 25000, 65, 7800, 5200, [24820]), (L((1, -1, 24600, 30), (-1, -1, 24800, 70), (-1, 1, 25200, 80), (1, 1, 25400, 35)), 25000, 65, 7475, 5525, [24715, 25285]), (L((1, -1, 24800, 50), (-1, -1, 25000, 130), (-1, 1, 25000, 140), (1, 1, 25200, 60)), 25000, 65, 2600, 10400, [24840, 25160])])
def test_strategies_of_the_class(l, S, lot, ml, mg, be): r = pf(l, S, lot); assert r["ml"] == pytest.approx(ml) and r["mg"] == pytest.approx(mg) and r["be"] == pytest.approx(be, abs=.2) and not r["uL"] and not r["uG"]
def test_expiry_table_page_171():
    l = L((-1, 1, 25200, 150), (1, 1, 25400, 70)); assert [round(H.pnl(l, s, 65)) for s in (25000, 25200, 25250, 25280, 25300, 25400, 25600)] == [5200, 5200, 1950, 0, -1300, -7800, -7800]; b = L((-1, 1, 56500, 400), (1, 1, 57000, 220)); assert [round(H.pnl(b, s, 30)) for s in (56000, 56500, 56600, 56680, 56800, 57000, 57500)] == [5400, 5400, 2400, 0, -3600, -9600, -9600]
def test_small_sums():
    assert H.split(350, 25200, 25000, 1) == (200, 150) and H.split(300, 25000, 25000, 1) == (0, 300); assert [H.decay_flat(300, -8, d) for d in (0, 1, 2, 3, 5)] == [300, 292, 284, 276, 260]; assert H.units(-.08, .04) == 2 and H.units(-1500, 300) == 5; assert H.beta(.75, 1.5, 1) == 1.125 and H.effect_var(100, 40) == .6 and H.hedge_ratio(-10, 5) == 2; v, e = H.var_es(4000); assert v == 6580 and abs(e - 8252) < 5
    assert H.after_cost(5200, 40, 60, 500, 100) == 4500 and H.slippage(2, 4, 65) == 520; z = H.size(2e6, .5, 7800, 500); assert (z["budget"], z["total"], round(z["used"]), z["ok"], z["most"]) == (10000, 8300, 83, True, 1); assert [round(2e6 * p / 100) for p, _ in H.LEVELS] == [5000, 10000, 15000, 20000, 30000]
def test_delta_hedge_pages_98_and_151():
    d = -.5 * 65 + .45 * 65; assert d == pytest.approx(-3.25); h = H.delta_hedge(-30, 65); assert h["units"] == 30 and h["lots"] == 0; assert H.delta_hedge(-65, 65)["lots"] == 1 and H.delta_hedge(-65, 65)["left"] == 0
def test_greeks_are_the_slopes_of_the_price():
    a = (25000., 25200., .08, .14); q = .01
    for cp in (1, -1):
        P = lambda S=a[0], T=a[2], v=a[3]: H.price(S, a[1], T, v, cp, q=q); g = H.greeks(*a, cp, q=q); G = lambda S=a[0], T=a[2], v=a[3]: H.greeks(S, a[1], T, v, cp, q=q); h = 1e-5
        for k, n in dict(delta=(P(S=25001) - P(S=24999)) / 2, gamma=P(S=25001) + P(S=24999) - 2 * P(), theta=-(P(T=.08 + h) - P(T=.08 - h)) / 2 / h / 365, vega=(P(v=.141) - P(v=.139)) / .2, vanna=(G(v=.1401)["delta"] - G(v=.1399)["delta"]) / .02, vomma=(G(v=.1401)["vega"] - G(v=.1399)["vega"]) / .02, charm=-(G(T=.08 + h)["delta"] - G(T=.08 - h)["delta"]) / 2 / h / 365, speed=(G(S=25010)["gamma"] - G(S=24990)["gamma"]) / 20, colour=-(G(T=.08 + h)["gamma"] - G(T=.08 - h)["gamma"]) / 2 / h / 365, rho=(H.price(*a, cp, r=.0601, q=q) - H.price(*a, cp, r=.0599, q=q)) / .02).items(): assert g[k] == pytest.approx(n, rel=2e-3), (k, cp)
    assert H.price(*a, 1, q=q) - H.price(*a, -1, q=q) == pytest.approx(a[0] * math.exp(-q * a[2]) - a[1] * math.exp(-.06 * a[2])) and H.iv(H.price(*a, 1, q=q), a[0], a[1], a[2], 1, q=q) == pytest.approx(.14, abs=1e-4)
def test_heston_equals_black_scholes_when_volatility_stands_still(): assert all(H.heston(25000, k, .08, cp, .13 ** 2, 2, .13 ** 2, .01, 0.) == pytest.approx(H.price(25000, k, .08, .13, cp), abs=.1) for k, cp in ((25000, 1), (24000, -1), (26000, 1))); 
def test_neutral_really_is(): a, b = H.greeks(25000, 25000, .06, .13, 1), H.greeks(25000, 25500, .14, .14, 1); n = H.neutral(-30, -.08, -1500, a, b); assert all(abs(x) < 1e-6 for x in (-30 + n["a"] * a["delta"] + n["b"] * b["delta"] + n["fut"], -.08 + n["a"] * a["gamma"] + n["b"] * b["gamma"], -1500 + n["a"] * a["vega"] + n["b"] * b["vega"]))
def test_calendar_is_priced_again_at_the_near_expiry():
    T1, T2 = 30 / 365, 60 / 365; p1, p2 = H.price(25000, 25000, T1, .13, 1), H.price(25000, 25000, T2, .13, 1); r = pf(L((-1, 1, 25000, p1, T1, .13), (1, 1, 25000, p2, T2, .13)), 25000, 65); assert len(r["be"]) == 2 and r["mg"] > 0 and r["ml"] > (p2 - p1) * 65 * .9
def test_naked_sale_is_unlimited(): assert pf(L((-1, 1, 25200, 150)), 25000, 65)["uL"] and pf(L((1, 1, 25200, 150)), 25000, 65)["uG"]
def test_correlation_break_and_var():
    g = np.random.default_rng(1); a = g.normal(0, .01, 200); b = 1.1 * a + g.normal(0, .003, 200); assert not H.corr_watch(a, b)["broken"]; b[-20:] = g.normal(0, .01, 20); assert H.corr_watch(a, b)["broken"]; v, e = H.hist_var(g.normal(0, 4000, 40000)); assert abs(v - 6580) < 200 and e > v; m = H.min_var(1.2 * a, a); assert m["h"] == pytest.approx(1.2) and m["he"] == pytest.approx(1)
def test_monte_carlo_of_a_future_matches_theory():
    m = H.monte([dict(L=L((1, 0, 0, 25000)), S=25000, lot=1, sd=.01)], 40000, 4, 0., df=0, jump=0); assert abs(m["mid"] - 14) < 25 and m["p5"] == pytest.approx(-1.645 * .02 * 25000, rel=.06) and m["es"] > m["var"]
def test_stress_and_emergency():
    s = H.stress([dict(n="NIFTY", L=L((-1, 1, 25200, 150, .08, .14), (1, 1, 25400, 70, .08, .14)), S=25000, lot=65)], 2e6, 10000); assert len(s["rows"]) == 12 and s["worst"] == min(r["net"] for r in s["rows"]) and s["worst"] > -9000; assert H.emergency(-30000, 2e6)["level"] == 2 and H.emergency(-22000, 2e6)["level"] == 1 and H.emergency(500, 2e6)["level"] == 0; assert H.recover([1, -1], [1, 0])["block"] and "वापस" in H.recover([1, -1], [0, -1])["do"][1] and H.recover([1], [1])["ok"] and H.order_of(L((-1, 1, 1, 1), (1, 1, 2, 1))) == [1, 0]; assert [H.stage(d)[0] for d in (30, 21, 20, 11, 10, 5, 4, 0)] == [1, 1, 2, 2, 3, 3, 4, 4]
def bars(k, n=420, seed=3): g = np.random.default_rng(seed); c = 20000 * np.exp(np.cumsum(k + g.normal(0, .006, n))); o = np.r_[c[0], c[:-1]]; h, l = np.maximum(o, c) * 1.003, np.minimum(o, c) * .997; return o, h, l, c, g.uniform(1e5, 2e5, n)
def test_market_reader():
    up, dn = M.study(*bars(.003)), M.study(*bars(-.003)); assert (up["dir"], up["stage"], dn["dir"], dn["stage"]) == (1, 2, -1, 4); o, h, l, c, v = bars(0.); c[-30:] = c[-31] * (1 + .0008 * np.sin(np.arange(30))); o[-30:], h[-30:], l[-30:] = c[-30:], c[-30:] * 1.001, c[-30:] * .999; assert M.study(o, h, l, c, v)["comp"]; c[-2:] = c[-3] * np.array([1.012, 1.02]); h[-2:] = c[-2:] * 1.001; o[-2:] = c[-3:-1]; l[-2:] = o[-2:] * .999; x = M.study(o, h, l, c, v); assert x["phase"] == "brk" and x["fol"]["ok"] and x["fol"]["dir"] == 1; a = M.study(*(z[:-1] for z in bars(.001))); b = bars(.001); b[3][-1] *= 1.05; assert a == M.study(*(z[:-1] for z in b)), "yesterday's reading may not know today"
class A:
    """A made-up exchange: a smooth smile, one rupee between bid and ask."""
    def __init__(s, now, k=.0): s.n, s.K, s.S, s.L, s.op, s.k, s.kill = now, {}, 25000., [], True, k, None
    def nse(s, p, **q):
        X = [dt.date(2027, 1, 5), dt.date(2027, 1, 25), dt.date(2027, 2, 23)]
        if "contract" in p: return dict(expiryDates=[f"{x:%d-%b-%Y}" for x in X])
        e = dt.datetime.strptime(q["expiry"], "%d-%b-%Y"); S = s.S * (2.5 if q["symbol"] == "BANKNIFTY" else 1); T = max((e - s.n.replace(tzinfo=None)).days + .2, .1) / 365; R = []
        for k in np.arange(round(S * .85 / 100) * 100, S * 1.15, 50 if q["symbol"] == "NIFTY" else 100):
            r = {}
            for t, cp in (("CE", 1), ("PE", -1)): m = H.price(S, k, T, .13 + .4 * max(0, 1 - k / S), cp); r[t] = dict(strikePrice=float(k), lastPrice=m, buyPrice1=max(.05, m - .5), sellPrice1=m + .5, openInterest=100, changeinOpenInterest=1, totalTradedVolume=500)
            R.append(r)
        return dict(records=dict(data=R, underlyingValue=S, timestamp=f"{s.n:%d-%b-%Y %H:%M:%S}"))
    def bars(s, x): return bars(s.k)
    def days(s, x): return list(range(739000, 739000 + len(bars(s.k)[3])))
    def now(s): return s.n
    def is_open(s): return s.op
    def get(s, k): return json.loads(json.dumps(s.K.get(k)))
    def put(s, k, v): s.K[k] = json.loads(json.dumps(v))
    def log(s, t): s.L.append(t)
    def cap(s): return 5000
    def others(s, d): return []
    def halted(s): return s.kill
@pytest.fixture
def desk(): a = A(dt.datetime(2026, 12, 28, 11, 0)); d = D.Desk(a); d.last["disp"] = time.time(); a.put("hedge_off", True); d.tick(); assert not d.err, d.err; return a, d
def test_department_builds_every_strategy_and_never_breaks_a_limit(desk):
    a, d = desk; assert len(d.V) == 2; v = d.V["NIFTY"]; assert {x["code"] for x in v["X"]} == set(H.STRAT) and v["cap"] == 5000 and all(x["ml"] <= 5000 for x in v["X"] if x["can"]) and not any(x["can"] for x in v["X"] if x["ml"] is None); assert all(x["g"]["delta"] and len(x["stress"]["rows"]) == 12 and len(x["ck"]) == 8 for x in v["X"]); w = d.W; assert w["mc"]["n"] == 10000 and w["l4"]["heston"] and len(w["trig"]) == 8; assert len(json.dumps(d.view())) < 600000
def test_paper_trade_from_entry_to_exit(desk):
    a, d = desk; c = next(x["code"] for x in d.V["NIFTY"]["X"] if x["can"]); ok, w = d.take("NIFTY", c); assert ok, w; p = d.pos()[0]; assert p["ml"] <= 5000 and p["pnl"] < 0; assert not d.take("NIFTY", c)[0]; d.c = {k: v for k, v in d.c.items() if k[0] == "x"}; d.at = time.time(); d.tick(); q = d.pos()[0]; assert -5000 < q["pnl"] < 0 and q["g"]["vega"]; ok, w = d.close(q["id"]); assert ok and not d.pos() and d.account()["n"] == 1 and d.account()["real"] == d.pos("CLOSED")[0]["pnl"] and d.lesson(q["key"], q["code"])["n"] == 1
def test_no_trade_when_closed_halted_or_over_the_limit(desk):
    a, d = desk; c = next(x["code"] for x in d.V["NIFTY"]["X"] if x["can"]); a.op = False; assert not d.take("NIFTY", c)[0]; a.op = True; a.kill = "रुका"; assert d.take("NIFTY", c) == (False, "रुका"); a.kill = None; assert "सीमा" in d.take("NIFTY", "straddle")[1]; a.put("hedge_pos", [dict(id=1, st="CLOSED", sym="NIFTY", code="x", key="0|1", pnl=-31000, xd="2026-12-28", d="2026-12-28")]); assert "1.5%" in d.take("NIFTY", c)[1]
def test_kill_switch_and_expiry_close(desk):
    a, d = desk; c = next(x["code"] for x in d.V["NIFTY"]["X"] if x["can"]); assert d.take("NIFTY", c)[0]; a.put("hedge_kill", True); d.at = time.time(); d.tick(); assert d.pos("CLOSED")[0]["xw"] == "Kill Switch"; a.put("hedge_kill", False); assert d.take("BANKNIFTY", next(x["code"] for x in d.V["BANKNIFTY"]["X"] if x["can"]))[0]; a.n = dt.datetime(2027, 1, 25, 15, 0); d.c = {}; d.at = time.time(); d.tick(); assert not d.pos()
def test_veto_against_the_market(): a = A(dt.datetime(2026, 12, 28, 11, 0), .003); a.put("hedge_off", True); d = D.Desk(a); d.last["disp"] = time.time(); d.tick(); assert "उलटी" in d.veto("NIFTY", -1) and d.veto("NIFTY", 1) is None and d.veto("SBIN", -1) is None
def test_no_road_to_a_broker(): t = "".join(open(os.path.join(os.path.dirname(H.__file__), f)).read() for f in ("hedge.py", "hdesk.py", "hmarket.py")); assert not any(w in t for w in ("requests", "place_order", "/orders", "dhan", "eval(", "exec("))
