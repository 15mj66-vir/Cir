import os, re, sys, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import anatomy, data as D, micro as MC, microdata as MD, microlab as ML, micromath as X, microsig as MS, quant as Q
def look(t, m, bq, aq, vol, px, sp=.1, tick=.1): return dict(t=t, at=t, bp=[round(m - sp / 2 - k * tick, 2) for k in range(5)], ap=[round(m + sp / 2 + k * tick, 2) for k in range(5)], bq=list(bq), aq=list(aq), tb=sum(bq) * 20., ts=sum(aq) * 20., px=px, vol=vol, vwap=m, tick=tick, dlv=50., ic=.01, iep=0., ieq=0., close=0.)
def market(side, n=40, seed=1, move=True, t0=None):
    """Books with steady pressure from one side (+1 buyers, -1 sellers, 0 none)."""
    g = np.random.default_rng(seed); m = 1000.; v = 1e5; t0 = t0 or time.time() - n * 20; B = []
    for i in range(n):
        s = side or g.choice([-1, 1]); big = g.integers(900, 1500, 5); small = g.integers(250, 500, 5); bq, aq = (big, small) if s > 0 else (small, big)
        if side == 0: bq, aq = g.integers(500, 900, 5), g.integers(500, 900, 5)
        m = round(m + (.1 * s if move and i % 3 == 0 else 0), 1); v += int(g.integers(300, 900)); B.append(look(t0 + i * 20, m, bq, aq, v, m + .05 * s))
    return B
def test_book_formulas():
    b = look(0, 100., [300, 1, 1, 1, 1], [100, 1, 1, 1, 1], 0, 100.); assert X.microprice(b) == pytest.approx((100.05 * 300 + 99.95 * 100) / 400); assert X.imbalance(300, 100) == .5 and X.imbalance(0, 0) == 0
    c = {**b, "bq": [350, 1, 1, 1, 1]}; assert X.ofi(b, c) == 50; d = {**b, "aq": [160, 1, 1, 1, 1]}; assert X.ofi(b, d) == -60
    up = look(1, 100.1, [200, 1, 1, 1, 1], [90, 1, 1, 1, 1], 0, 100.); assert X.ofi(b, up) == 200 + 100              # a higher bid is all new buying, the eaten ask is gone
def test_pressure_is_read_with_the_right_sign():
    for s in (1, -1):
        m = X.flow(market(s)); e = X.engines(m)
        for k in ("imb", "micro", "delta", "total", "run", "queue"): assert e[k] * s > .1, (k, s, e[k])
        assert m["mv"] * s > 0 and .0 <= X.fragile(m) <= 1
    assert abs(X.engines(X.flow(market(0)))["imb"]) < .4
    assert X.flow(market(1)[:5]) is None
def test_no_look_ahead_in_flow(): B = market(1, 60); assert X.flow(B[:30]) == X.flow(list(B)[:30])
def test_absorption_and_iceberg():
    B = []; v = 0
    for i in range(30): v += 5000 if i else 0; B.append(look(i * 20., 500., [900] * 5, [1000 + 40 * (i % 2)] * 5, v, 500.05))
    m = X.flow(B); assert X.absorb(m) < -.3 and m["hid"] > .5 and m["hidn"] > 20                             # buyers keep buying, price stands, the ask keeps coming back
def test_shock_and_recovery():
    B = market(0, 30, move=False); B[20]["bq"] = B[20]["aq"] = [100] * 5; m = X.flow(B); assert m["shocks"] == 1 and m["rec"] > .9 and m["rect"] == 20
    B = market(0, 30, move=False)
    for b in B[20:]: b["bq"] = b["aq"] = [60] * 5; b["ap"] = [a + .4 for a in b["ap"]]
    m = X.flow(B); assert X.fragile(m) > .5 and m["depr"] < .3
def test_models():
    g = np.random.default_rng(3); t = []; now = 0.
    while now < 600:                                                                                         # a self-exciting series made by thinning
        lam = .1 + sum(.6 * .8 * np.exp(-.8 * (now - a)) for a in t[-40:]) + .48; now += g.exponential(1 / lam)
        if g.random() < (.1 + sum(.48 * np.exp(-.8 * (now - a)) for a in t[-40:])) / lam: t.append(now)
    h = X.hawkes(t, 600); p = X.hawkes(np.sort(g.uniform(0, 600, len(t))), 600); assert h["n"] > .35 > p["n"] + .1
    r = g.normal(0, .001, 300); assert abs(X.jumps(r)["z"]) < 3; r[100] = .02; J = X.jumps(r); assert J["z"] > 5 and J["k"] == 100
    q = X.hmm(np.r_[g.normal(0, .005, 300), g.normal(0, .02, 100)]); assert q["calm"] < .1 and q["sd"][1] > 2 * q["sd"][0]
    x = np.cumsum(g.normal(0, .01, 500)); assert X.adf(x) > -2.86 and X.adf(g.normal(0, 1, 500)) < -5; c = X.coint(np.exp(5 + x), np.exp(4 + x / 2 + g.normal(0, .003, 500))); assert c["t"] < -4 and 1.7 < c["k"] < 2.1
    e = X.evt(g.standard_t(3, 3000) * .01); n = X.evt(g.normal(0, .01, 3000)); assert e["v999"] > e["v99"] > 0 and e["xi"] > n["xi"] and .02 < n["v99"] < .027
    k = X.kalman(100 * np.exp(np.arange(200) * .002)); assert abs(k["slope"] - .002) < 2e-4; a = X.garch(np.r_[g.normal(0, .01, 300), g.normal(0, .03, 30)]); assert a["next"] > a["long"]
    w = X.almgren(1, .02, 1e-6, 1., 5); assert abs(sum(w) - 1) < 1e-9 and w[0] > w[-1]; assert X.almgren(1, .02, 1e-6, 0., 5) == [.2] * 5; assert X.bh([.001, .2, .9]) == 1 and X.bh([.5, .6]) == 0
    v = X.iv(X.bs(100, 105, .1, .2, 1), 100, 105, .1, 1); assert abs(v - .2) < 1e-4; z = X.greeks(100, 100, .1, .2, 1); assert .5 < z["delta"] < .6 and abs(z["theta"] - (X.bs(100, 100, .1 - 1 / 365, .2, 1) - X.bs(100, 100, .1, .2, 1))) < .002
    m = X.metrics([2, -1, 1, -1]); assert m["pf"] == 1.5 and m["net"] == 1 and m["dd"] == 1
# ---------- feed ----------
class Emp:
    def __getattr__(s, k): return None
class Ar:
    hot = []; fo = {}; feats = {}; R = {}; Rs = None; err = {}
    def P(s, st="OPEN"): return []
    def books(s): return {}
class St:
    def __init__(s): s.d = {}
    def get(s, k, d=None): return s.d.get(k, d)
    def set(s, k, v): s.d[k] = v
    def q(s, *a): return []
    def one(s, *a): return None
    def pos(s, *a): return []
class En:
    def __init__(s): s.s = St(); s.arena = Ar(); s.O = type("O", (), dict(c={}))(); s.nf = s.S = None; s.vix = 14.; s.comf = {}; s.mis = 0; s.regime = {}; s.desk = type("K", (), dict(N=[], fii=None))(); s.err = {}
    def plan(s): return []
    def open(s): return []
    def account(s): return dict(used=0, dd=0)
def raw(b=1, **k): z = dict(zip([f"{s}{w}{i}" for i in range(1, 6) for s in ("buy", "sell") for w in ("Price", "Quantity")], [b * v for i in range(5) for v in (100 - i, 10, 101 + i, 20)])); return dict(equityResponse=[dict(orderBook={**z, "lastPrice": 100}, metaData=dict(averagePrice=100), tradeInfo=dict(totalTradedVolume=5), priceInfo=dict(tickSize=.05), lastUpdateTime="24-Dec-2026 10:00:00")])
def test_parse_and_refusals():
    x = MD.parse(raw()); assert x["bp"][0] == 100 and x["aq"][4] == 20; assert MD.parse(raw(0)) is None
    f = MD.Feed(En()); a = market(1, 3); assert f.add("X", a[0]) and not f.add("X", dict(a[0])); assert f.dup == 1; assert f.add("X", a[2]) and not f.add("X", a[1]); assert len(f.b["X"]) == 2
def test_source_failures_make_the_feed_rest(monkeypatch):
    f = MD.Feed(En()); n = []; monkeypatch.setattr(MD, "GAP", 0)
    def bad(*a, **k): n.append(1); raise OSError("403")
    monkeypatch.setattr(D, "nse", bad); f.books(); assert len(n) == 3 and f.stop > time.time() + 500; f.books(); assert len(n) == 3
# ---------- lab ----------
def lab(sides=(1, -1, 0, 1)):
    L = ML.Lab(En()); 
    for i, s in enumerate(sides): [L.feed.add(MD.CORE[i], x) for x in market(s, 40, i + 1)]
    L.compute(); return L
def test_every_engine_answers_or_says_why():
    L = lab(); L.build(); V = L.view(); bad = [(r["n"], r["w"]) for g in V["groups"] for r in g["rows"] if r["st"] not in ("ok", "wait", "no")]; assert not bad, bad
    bk = [r for g in V["groups"] for r in g["rows"] if r["src"] == "book"]; assert len(bk) > 50 and all(r["st"] == "ok" or "Routing" in r["n"] for r in bk), [r["n"] for r in bk if r["st"] != "ok"]
    assert all(r["w"] and "nan" not in r["w"] for g in V["groups"] for r in g["rows"]); assert sum(len(m["rows"]) for m in V["masters"]) == 42; __import__("json").dumps(V, default=float)
    E2 = ML.Lab(En()); E2.build(); assert all(r["st"] in ("wait", "ok", "no") for r in E2.R.values()) and not E2.err
def test_names_are_complete():
    """Counts of the owner's file: 100 modules, 30 ultra-micro engines, 6 mechanisms, 15 models, 71 specialist modules, 15 + 12 + 15 agents, 5 situations; 36 + 20 + 5 parts."""
    n = lambda P: sum(len(m) for _, _, m in P); assert (n(MC.V2), n(MC.V3), n(MC.MECH), n(MC.MODEL), n(MC.V1)) == (100, 30, 6, 15, 71); assert [len(MC.TEAM[k][1]) for k in ("whale", "lab", "rnd")] == [15, 12, 15] and len(MC.SCEN) == 5; assert [len(r) for _, r in anatomy.PARTS[:3]] == [36, 20, 5]
    for k in MC.TEAM:
        for _, E in MC.TEAM[k][1]: assert all(z.strip() in MC.INDEX for z in E.split(","))
    for _, _, M in MC.PARTS:
        for m in M: assert not isinstance(m[3], tuple) or m[3][1] in MC.INDEX
def test_learning_needs_proof_and_can_go_back(monkeypatch):
    L = lab(); g = np.random.default_rng(1); t = 1e9; K = list(ML.NAMES)
    for i in range(900): r = g.normal(); e = {k: float(g.uniform(-1, 1)) for k in K}; e["ofi"] = float(np.sign(r) * .8 if g.random() < .8 else -np.sign(r) * .8); L.day.append((t + i * 20, e, r))
    L.evening(); assert L.ver[-1]["v"] == 2 and L.W["ofi"] == max(L.W.values()); assert abs(sum(L.W.values()) - 1) < 1e-9
    L.mem["day"] = None
    for i in range(900): r = g.normal(); L.day.append((t + i * 20, {k: float(-np.sign(r) * .5) for k in K}, r))
    L.evening(); assert L.ver[-1]["v"] == 3 and L.W == L.ver[0]["w"] and "वापस" in L.ver[-1]["why"]
    L.mem["day"] = None; L.day = [(t, dict.fromkeys(K, .5), 1.)] * 10; L.evening(); assert L.ver[-1]["v"] == 3          # too few cases: nothing changes
def test_judged_only_after_ten_minutes():
    L = lab((1,)); s = MD.CORE[0]; L.judge(); assert len(L.wait) == 1 and not L.day; a = L.wait[0]; L.wait[0] = (a[0] - 601, a[1], a[2] - 1, a[3], a[4]); L.judge(); assert len(L.day) == 1 and L.mem["n"]["imb"][:2] == [1, 1]
def test_the_book_can_say_no():
    L = lab((1, -1)); u, d = MD.CORE[:2]; assert L.confirm(u)[0] is True and L.confirm(d)[0] is False and L.confirm("NONE")[0] is None
    q = L.feed.b[u]; [x.update(t=x["t"] - 400) for x in q]; L.compute(); assert L.confirm(u)[0] is None                    # old looks are not used
def test_signals_do_not_see_the_future():
    g = np.random.default_rng(5); c = 100 * np.exp(np.cumsum(g.normal(.002, .02, 600))); o = c * (1 + g.normal(0, .005, 600)); h, l = np.maximum(o, c) * 1.01, np.minimum(o, c) * .99; v = g.uniform(1e5, 9e5, 600); rr = np.full(600, .97)
    A = MS.signals(Q.features(o, h, l, c, v), rr); assert sum(x.sum() for x in A.values()) > 3
    for n in (420, 500, 555): B = MS.signals(Q.features(o[:n], h[:n], l[:n], c[:n], v[:n]), rr[:n]); assert all((A[k][:n] == B[k]).all() for k in A)
    C = 100 * np.exp(np.cumsum(g.normal(0, .02, (40, 500)), 1)); U = np.ones(C.shape, bool); R = MS.residual(C, U); assert (R[:, :430] == MS.residual(C[:, :430], U[:, :430])).all() and R[:, 300].max() == 1
def test_lab_cannot_reach_an_order():
    src = "".join(open(os.path.join(os.path.dirname(ML.__file__), f)).read() for f in ("micro.py", "microdata.py", "microlab.py", "micromath.py")); assert not re.search(r"\.buy\(|\.sell\(|\.place\(|addpos|requests\.post|place_order", src)
