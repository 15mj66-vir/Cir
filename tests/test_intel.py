import datetime as dt, math, os, re, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import catalog as CT, intel as IC, micro as MC, quant as Q, risk as RK, store, tactics as TC
def bars(n=700, seed=3, vol=.012, drift=.0006): g = np.random.default_rng(seed); c = 100 * np.exp(np.cumsum(g.normal(drift, vol, n))); o = np.r_[c[0], c[:-1]] * (1 + g.normal(0, .002, n)); h = np.maximum(o, c) * (1 + abs(g.normal(0, .004, n))); l = np.minimum(o, c) * (1 - abs(g.normal(0, .004, n))); return o, h, l, c, g.uniform(1e6, 3e6, n)
def test_tactics_do_not_look_ahead():
    """Signals of a day must be the same when later days are cut away."""
    b = bars(); n = 700; m = 640; g = np.random.default_rng(1); rs, G = g.uniform(.6, 1, n), g.uniform(.8, 1, n); k = np.full(n, 4); sr = br = np.full(n, .7); mk = g.normal(0, .01, n); osc, _ = TC.mcclellan(mk * 20); v = Q.roll_std(mk, 20); st = TC.states(b[3], v)
    f = lambda z: TC.signals(Q.features(*(x[:z] for x in b)), rs[:z], G[:z], k[:z], sr[:z], br[:z], TC.mcclellan(mk[:z] * 20)[0], TC.states(b[3][:z], v[:z])); A, B = f(n), f(m)
    assert set(A) == set(TC.NAMES)
    for q in A: assert (np.asarray(A[q])[:m] == np.asarray(B[q])).all(), q
def test_only_the_rule_that_passed_became_an_agent():
    import arena, rank
    R = arena.roster(rank.M); assert set(TC.JOIN) <= set(R) and [r["n"] for r in TC.table()["rows"] if r["pass"]] == [TC.NAMES["mstate"]]
    for k, n, r, pf, t, rk, p in TC.ALL: assert bool(p) == (k in TC.JOIN) and (not p or pf >= 1.2 and t > 2.5)
def test_volatility_estimators_find_the_true_number():
    g = np.random.default_rng(2); s = .2 / 252 ** .5; P = np.exp(np.cumsum(g.normal(0, s / 390 ** .5, (600, 390)).ravel())).reshape(600, 390) * 100; o, h, l, c = P[:, 0], P.max(1), P.min(1), P[:, -1]
    for k, v in IC.ranges(o, h, l, c, 250).items():
        if k != "EWMA": assert 16 < v[-1] < 23, (k, v[-1])
    assert 14 < IC.har(h, l)[0] < 25; r = g.normal(0, s / 390 ** .5, 390); assert .5 < IC.kernel(r) / s ** 2 < 1.7
def test_information_flow_has_a_direction():
    g = np.random.default_rng(4); a = g.normal(size=900); b = np.r_[0, a[:-1]] * .8 + g.normal(size=900) * .5; assert IC.flow(a, b)[1] < .01 and IC.flow(b, a)[1] > .01
def test_conformal_band_keeps_its_promise(): w, z, cov, n = IC.conformal(np.random.default_rng(5).standard_t(4, 1500) * .01); assert abs(cov - .8) < .04 and w > 0
def test_change_tools():
    g = np.random.default_rng(6); x = np.r_[g.normal(0, 1, 200), g.normal(3, 1, 30)]; assert any(200 <= i < 215 for i in IC.page_hinkley(x)); assert 20 <= IC.bocpd(x)[1] <= 40 and IC.adwin(x) < 80 and IC.bocpd(g.normal(0, 1, 200))[1] > 100
def test_matrix_and_portfolio():
    C, P, H, stay = IC.matrix(np.array([0, 0, 1, 1, 0, 2])); assert np.allclose(P[[0, 1]].sum(1), 1) and C.sum() == 5; r = np.random.default_rng(7).normal(size=(5, 300)) * np.array([[1], [1], [1], [1], [3]]); w = IC.hrp(r); assert abs(w.sum() - 1) < 1e-9 and w.argmin() == 4
def test_catalogue_claims_are_true():
    """A name may say 'running' only when the thing it points to exists."""
    T = {t[0] for t in IC.TOOLS}; seen = 0
    for g in CT.GROUPS:
        for n, s, p in g["rows"]:
            seen += 1; assert s in CT.STAT
            if s == "i": assert p in T, n
            if s == "m": assert p in MC.INDEX, n
            if s == "a": assert p, n
    assert seen == CT.count()["n"] > 1100
def test_nothing_here_can_order_or_move_a_limit():
    for f in ("intel.py", "deep.py", "tactics.py", "catalog.py"): t = open(os.path.join(os.path.dirname(IC.__file__), f)).read(); assert not re.search(r"\.buy\(|addpos|\.send\(|setc\(|RK\.\w+\s*=[^=]", t), f
def test_missing_data_is_a_wait_not_a_number(tmp_path):
    class E: pass
    e = E(); e.s = store.Store(str(tmp_path)); e.S = e.nf = None; e.H = E(); e.arena = E(); e.ml = E(); e.ml.E = e; e.ml.feed = E(); e.ml.F = {}; e.ml.Fold = {}; c = IC.Center(e); c.build(); assert {r["st"] for r in c.R.values()} == {"wait"} and c.brief() is None and len(c.view()["rows"]) == len(IC.TOOLS)

def test_every_tool_has_a_place_on_the_screen():
    js = open(os.path.join(os.path.dirname(IC.__file__), "web", "intel.js")).read(); g = js[js.index("const G="):js.index("const dir=")]; assert set(re.findall(r'"([a-z]+)"', g)) == {t[0] for t in IC.TOOLS}
def test_simulated_market_stays_sane():
    """Calm days stay calm, a thin book makes the same news worse, and nothing explodes."""
    import deep as DP; a = [DP.sim(2, 1, 3, seed=s)[0] for s in range(8)]; low = lambda **k: np.median([DP.sim(2, 1, 3, seed=s, shock=-150., **k)[0].min() for s in range(8)]); n = low(); t = low(thin=.25, mm=.3); assert np.median([x.min() for x in a]) > -300 and -2500 < t <= n * 1.0 < -100
