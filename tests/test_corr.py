import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intel as IC, corrlab as K, shield as SH
G = lambda s: np.random.default_rng(s)
def test_never_orders_or_moves_a_limit(): assert not re.search(r"\.buy\(|addpos|\.send\(|setc\(|\.place\(|RK\.\w+\s*=[^=]", open(K.__file__).read())
def test_two_equal_assets_match_the_chat():
    for r, v in ((-1, 0), (0, 14.14), (.2, 15.49), (.5, 17.32), (.75, 18.71), (1, 20)): C = 400 * np.array([[1, r], [r, 1]]); w = np.array([.5, .5]); assert abs((w @ C @ w) ** .5 - v) < .01
def test_minimum_variance_is_the_minimum():
    S = np.cov(G(1).normal(size=(6, 400)) * np.arange(1, 7)[:, None] + G(2).normal(size=400)); w = K.minvar(S); v = w @ S @ w; assert abs(w.sum() - 1) < 1e-9 and w.min() >= 0 and all(v <= u @ S @ u + 1e-9 for u in G(3).dirichlet(np.ones(6), 3000)); c = K.minvar(S, .3); assert c.max() <= .3 + 1e-6 and abs(c.sum() - 1) < 1e-9
def test_risk_shares_sum_to_one(): S = np.cov(G(4).normal(size=(4, 99))); assert abs(K.share(S, np.array([.4, -.1, .5, .2])).sum() - 1) < 1e-12
def test_shrinkage_is_whole_for_noise_and_small_for_structure():
    x = G(5).normal(size=(60, 20)); a, k = K.ledoit(x); f = G(6).normal(size=(3000, 1)); b, j = K.ledoit(f + .1 * G(7).normal(size=(3000, 5))); assert k > .5 and j < .05 and np.linalg.eigvalsh(a)[0] > np.linalg.eigvalsh(np.cov(x.T))[0]
def test_dcc_follows_a_change_and_does_not_look_ahead():
    n = 800; z = G(8).normal(size=(2, n)); r = np.where(np.arange(n) < 400, .9, -.5); x, y = z[0], r * z[0] + np.sqrt(1 - r * r) * z[1]; R, ab = K.dcc(x, y); assert R[350:400].mean() > .5 and R[600:].mean() < .1
    a = K.dcc(x[:500], y[:500], (ab,), 200)[0]; b = K.dcc(x, y, (ab,), 200)[0]; assert np.allclose(a[:501], b[:501])
def test_breakdown_alarm():
    z = G(9).normal(size=(2, 400)); r = np.where(np.arange(400) < 300, .95, 0); a = K.broke(z[0], r * z[0] + np.sqrt(1 - r * r) * z[1]); assert np.nanmin(a[200:299]) > -4 and a[319] < -5 and np.isnan(a[138])
def test_hedge_ratio_is_found(): x = G(10).normal(size=600); y = 1.3 * x + .3 * G(11).normal(size=600); b, e, _ = K.hedge(y, x); assert abs(b - 1.3) < .1 and e > .9
def test_wrong_price_is_dropped_and_a_real_fall_is_kept(): assert K.clean([100, 101, 1, 1, 102, 103])[2] == 101 and list(K.clean([100, 80, 78, 79, 80])) == [100, 80, 78, 79, 80]
class Obj: pass
def desk(P):
    e = Obj(); e.s = Obj(); e.s.pos = lambda *a: P; e.s.get = lambda k: None; e.halted = lambda: None; s = SH.Shield(e); f = G(12).normal(size=121); B = {n: .78 ** .5 * f + .22 ** .5 * G(20 + i).normal(size=121) for i, n in enumerate("ABCDEFGH")}; s.closes = lambda n: {740000 + i: v for i, v in enumerate(np.exp(np.cumsum(.01 * np.r_[0, B[n]])))} if n in B else None; return s
T = lambda s, d, ml=5000: dict(agent="both", mkt="OPT", sym=s, dir=d, ml=ml)
def test_joint_risk_adds_up_same_side_and_cancels_opposite_side():
    a = desk([T("A", 1), T("B", 1)]).together(); b = desk([T("A", 1), T("B", -1)]).together(); n = desk([T("A", 0), T("B", 1)]).together(); assert 8500 < a[0] < 10000 and b[0] < 5500 and abs(n[0] - 10000) < 1 and desk([]).together() is None
def test_joint_risk_stops_the_trade_that_breaks_the_day_limit():
    b = dict(eq=2e6, day=0, used=0); s = desk([T(c, 1, 9000) for c in "ABC"]); assert s.gate("D", 1, 9000, 9000, b) and "मिला-जुला" in s.gate("D", 1, 9000, 9000, b); assert s.gate("D", -1, 9000, 9000, b) is None and s.gate("D", 1, 1000, 1000, b) is None
def feed(monkeypatch, n=500):
    import datetime as dt, data as D, wide as W
    f = G(30).normal(0, .01, n); day = [dt.date(2026, 12, 24) - dt.timedelta(i) for i in range(n)][::-1]
    def daily(y, r): i = list(K.AS).index(y); c = 100 * np.exp(np.cumsum((.9 if i < 2 else .1) * f + .004 * G(40 + i).normal(size=n))); return day, c, c, c, c, c, {}
    monkeypatch.setattr(D, "daily", daily); monkeypatch.setattr(W, "net", lambda k, g: g())
class X_:
    def once(s, k, f): return f()
def test_both_tools_speak_on_full_data(monkeypatch):
    feed(monkeypatch); F = Obj(); F.x = X_(); a = K.t_match(F); assert len(a) == 7 and len(a[6]["mat"]["m"]) == 8 and a[6]["mat"]["m"][0][1] > .8 and "BANKNIFTY" in a[1]
    F.E = Obj(); F.E.s = Obj(); F.E.s.pos = lambda *a: []; F.H = Obj(); F.H.names = []; monkeypatch.setattr("deep.panel", lambda F: dict(r=np.zeros((0, 300)))); b = K.t_calm(F); assert b[6]["sim"] and any("BANKNIFTY को NIFTY" in r[0] for r in b[2])
def test_tools_are_registered_once(): k = [t[0] for t in IC.TOOLS]; assert k.count("match") == k.count("calm") == 1
