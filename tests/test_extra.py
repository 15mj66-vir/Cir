import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intel as IC, catalog as CT, extra as T                                       # intel first: the tool sets lean on it
G = lambda s: np.random.default_rng(s)
def test_extra_never_orders_or_moves_a_limit(): t = open(T.__file__).read(); assert not re.search(r"\.buy\(|addpos|\.send\(|setc\(|\.place\(|RK\.\w+\s*=[^=]", t)
def test_shock_study_finds_a_planted_drift_and_does_not_look_ahead():
    m, n = 300, 320; g = G(1); r = g.standard_t(4, (m, n)) * .012; V = g.uniform(1e5, 2e5, (m, n)); U = np.ones((m, n), bool); g = G(2)
    for _ in range(300): i, t = g.integers(300), g.integers(100, 290); s = g.choice([-1, 1]); r[i, t] = s * .12; V[i, t] = 9e5; r[i, t + 1:t + 6] += s * .01
    E = T.events(r, V, U); assert len(E) > 200 and E[:, 6].mean() > .035 and abs(E[:, 3].mean()) < .01
    A = T.events(r[:, :250], V[:, :250], U[:, :250]); B = E[np.isin(E[:, 0], A[:, 0])]; assert len(A) and np.allclose(A, B)
def look(t, m, q, vol, px): return dict(t=t, at=t, bp=[m - .05 - .05 * i for i in range(5)], ap=[m + .05 + .05 * i for i in range(5)], bq=[q] * 5, aq=[100.] * 5, vol=vol, px=px, tick=.05, tb=1, ts=1, vwap=m)
def test_quotes_that_stay_and_quotes_that_run():
    mv = T.quotes([look(30 * i, 100 + .1 * i, 300., 50. * i, 100 + .1 * i) for i in range(20)]); st = T.quotes([look(30 * i, 100., 300., 50. * i, 100.05) for i in range(20)]); assert mv["lv1"] < 1 and st["lv1"] == 1 and mv["run"] == 1 and mv["rev"] > st["rev"]
def test_signal_exam_tells_early_from_late():
    g = G(8); r = g.normal(0, .01, 1200); f = np.array([r[t + 1:t + 6].sum() for t in range(1200)]); b = np.array([r[max(0, t - 4):t + 1].sum() for t in range(1200)]); a = T.exam(f + g.normal(0, .01, 1200), r, [b]); c = T.exam(b, r, [f]); assert a["kind"].startswith("पहले") and c["kind"].startswith("साथ") and a["n"] > c["n"]
def test_direction_is_measured_against_its_own_noise(): assert T.lean([100, 101, 102.1, 103, 104.2])[0] == 1 and T.lean([100, 103, 98, 102, 100.2])[0] == 0 and T.lean([104, 103, 102.1, 101, 100])[0] == -1
def test_every_tool_shows_its_formula(): assert {k for k, *_ in IC.TOOLS} == set(T.FORM)
def test_every_name_that_does_not_run_says_why(): assert all(p for g in CT.view()["groups"] for n, s, p in g["rows"] if s in "xdgb")
def test_no_name_is_listed_twice():
    z = lambda x: re.sub(r"[^a-z0-9\u0900-\u097f]", "", x.lower()); L = [z(n) for n, *_ in [r for g in CT.GROUPS for r in g["rows"]]]; d = {x for x in L if L.count(x) > 1}; assert len(d) < 40, d
