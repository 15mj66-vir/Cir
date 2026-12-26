import datetime as dt, json, os, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import gurus as G, school as SC, data as D
from test_iat import E
from test_school import bars, L
def parts(seed=3, n=40): U, O, H, L_, C, V = SC.grid(*bars(n, seed)); return O, H, L_, C, V
def test_no_method_reads_a_later_candle():
    O, H, L_, C, V = parts(); nm = np.zeros(75); n = 0
    for d in range(21, 40):
        x = G.ctx(O, H, L_, C, V, d); full, _ = G.day(x, O[d], H[d], L_[d], C[d], V[d], nm)
        for m in (4, 12, 22, 40, 68):
            a = lambda z: np.r_[z[d][:m], np.full(75 - m, 1e6)]; part, _ = G.day(x, a(O), a(H), a(L_), a(C), a(V), nm, m); n += len(part); assert part == {k: v for k, v in full.items() if v[0] < m}
    assert n > 80 and all(k in G.G for k, _ in full)
def test_the_three_ends():
    f = lambda v: np.array([100.] + v + [v[-1]] * (74 - len(v)), float); e = 100 * (1 + SC.SLIP); c = f([100.5, 103.]); a, b, t = G.ends(c, c, c, c, c, 0, 1, e * .99, .01, .001); assert abs(b - 1.9) < 1e-6 and 2.8 < a < 2.9 and t > 2; c = f([98.]); a, b, t = G.ends(c, c, c, c, c, 0, 1, e * .99, .01, .001); assert a < -1.9 and abs(a - b) + abs(a - t) < 1e-9
def case(day, k, i, rk): return [day, G.K.index(k), 1, 1, 1, 1, i, 1, rk]
def test_the_pick_of_a_day_uses_only_what_was_known():
    X = np.array([case(d, "orb30", 10 + j, j) for d in range(40) for j in range(10)], float); Z = G.top(X, 2); d = Z[Z[:, 0] == 39]; assert len(d) == 2 and d[0, 8] >= 5
    Y = X.copy(); Y[(Y[:, 0] == 39) & (Y[:, 6] > d[1, 6]), 8] = 99; assert np.array_equal(G.top(Y, 2), Z)          # a better name later in the day changes nothing
    X = np.array([case(0, "play", 3, 1), case(0, "play", 9, 5), case(0, "play", 5, 3)], float); assert list(G.top(X, 2)[:, 8]) == [5, 3]
def test_chance_seldom_passes_and_an_edge_does():
    r = np.random.default_rng(0); d = np.repeat(np.arange(738200, 739900), 8); X = np.zeros((len(d), 9)); X[:, 0] = d; X[:, 1] = r.integers(0, 14, len(d)); X[:, 2] = r.choice([1, -1], len(d)); X[:, 6] = r.integers(3, 60, len(d)); X[:, 8] = r.random(len(d)); y = r.normal(-.1, 1.2, (len(d), 3)); X[:, 3:6] = y; R = G.judge(X); assert sum(q["ok"] for q in R) <= 2
    X[X[:, 1] == 2, 3:6] += .4; ok = {q["k"] for q in G.judge(X) if q["ok"]}; assert "nr7" in ok; T = G.table(G.judge(X), []); assert next(t for t in T if t["k"] == "nr7")["ok"] and len(T) == 14
def test_the_lab_reads_once_and_shows_its_table(L, monkeypatch):
    S = L.school; B = {y: np.array(bars(60, i)) for i, y in enumerate(("AAA.NS", "BBB.NS", "^NSEI", "^NSEBANK"))}; seen = []
    class Dn:
        def on(s): return True
        def candles(s, y, a, b): seen.append(y); X = B[y]; t = [dt.datetime.fromtimestamp(z, D.IST).date() for z in X[0]]; k = [a <= z <= b for z in t]; return [list(x[k]) for x in X] if any(k) else None
    monkeypatch.setattr(L, "dn", Dn()); monkeypatch.setattr(S, "blast", lambda d: None); monkeypatch.setattr(S, "momentum", lambda d: None); monkeypatch.setattr(S, "runs", lambda d: None); S.night(); g = L.s.get("gurus"); assert g["names"] == 2 and g["n"] > 200 and g["day"] == "2026-12-24" and S.health()["lab"]["tried"] == g["tried"] and not [k for k in L.err if "रिसर्च" in k]; json.dumps(S.view(), default=float)
    n = len(seen); X = S.old("AAA.NS", dt.date(2026, 12, 24)); assert len(seen) == n and np.allclose(X[4], B["AAA.NS"][4], atol=.006) and np.allclose(X[0], B["AAA.NS"][0]); S.night(); assert len(seen) == n + 1          # only the question whether Dhan answers
