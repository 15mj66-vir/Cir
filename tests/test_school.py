import datetime as dt, json, os, pickle, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import school as SC, data as D
from test_iat import E
D0 = dt.date(2026, 12, 24)
def days(n, end=D0):
    out = []; d = end
    while len(out) < n:
        if d.weekday() < 5: out.append(d)
        d -= dt.timedelta(1)
    return out[::-1]
def bars(n=40, seed=0, end=D0):
    """Random 5-minute candles in epoch seconds."""
    r = np.random.default_rng(seed); T = [dt.datetime.combine(d, dt.time(9, 15), D.IST).timestamp() + 300 * k for d in days(n, end) for k in range(75)]; c = 100 * np.exp(np.cumsum(r.normal(0, .0015, len(T)))); o = np.r_[c[0], c[:-1]]; h = np.maximum(o, c) * (1 + r.random(len(T)) * .001); l = np.minimum(o, c) * (1 - r.random(len(T)) * .001); return [np.array(T), o, h, l, c, r.lognormal(10, .6, len(T))]
def test_candles_fall_on_their_own_day_and_minute():
    B = bars(3); U, O, H, L, C, V = SC.grid(*B); assert [dt.date.fromordinal(int(x)) for x in U] == days(3) and C.shape == (3, 75) and np.allclose(C.ravel(), B[4])
    k = np.ones(len(B[0]), bool); k[80] = False; U, O, H, L, C, V = SC.grid(*[x[k] for x in B]); assert C[1, 5] == C[1, 4] and V[1, 5] == 0
def test_a_signal_never_reads_a_later_candle():
    U, O, H, L, C, V = SC.grid(*bars(30, 3)); n = 0
    for d in range(15, 30):
        x = SC.ctx(O, H, L, C, V, d); f = lambda m: SC.sig(O[d][:m], H[d][:m], L[d][:m], C[d][:m], V[d][:m], x["ph"], x["pl"], SC.a5of(H[d][:m], L[d][:m], C[d][:m])); full = f(75)
        for m in range(8, 65, 7):
            part = f(m); n += len(part); assert part == {k: v for k, v in full.items() if v[0] < m}
    assert n > 50
def test_the_end_of_a_case():
    f = lambda v: np.array([100.] + v + [v[-1]] * (75 - 1 - len(v)), float); e = 100 * (1 + SC.SLIP); k = (SC.COST + SC.SLIP) / .01
    c = f([103.]); a, b, q = SC.walk(c, c, c, c, 0, 1, e * .99, .01); assert abs(a - (2 - k)) < 1e-6 and q == 1 and b > a
    c = f([98.5]); a, b, q = SC.walk(np.full(75, 99.5), np.maximum(c, 99.5), c, c, 1, 1, 98.9, .006); assert a < -1 and q == 1
    h, l = np.full(75, 103.), np.full(75, 98.); o = np.full(75, 100.); assert SC.walk(o, h, l, o, 5, 1, e * .99, .01)[0] < -1          # both in one candle: the worse one counts
    c = f([97.]); e = 100 * (1 - SC.SLIP); assert SC.walk(c, c, c, c, 0, -1, e * 1.01, .01)[0] > 1.8
def test_the_stop_is_never_too_near_or_too_far(): assert SC.plan(100, 97, 1, .1) is None and SC.plan(100, 99.9, 1, .1)[1] == .004 and SC.plan(100, 101, -1, .1)[0] > 101
def cases(n=300, m=60, seed=0, edge=0.):
    r = np.random.default_rng(seed); X = np.zeros((n * m, 6 + len(SC.F)), np.float32); X[:, 0] = np.repeat(np.arange(739000, 739000 + n), m); X[:, 1] = r.integers(0, 6, n * m); X[:, 2] = r.choice([1, -1], n * m); X[:, 6:] = r.uniform(SC.LO, SC.UP, (n * m, len(SC.F))); y = np.where(r.random(n * m) < .32, 1.9, -1.1); g = X[:, 6 + 8] > 1.8; y[g] += edge * 3 * (r.random(g.sum()) < .5); X[:, 3] = X[:, 4] = np.minimum(y, 1.9); return X
def test_chance_fails_the_examination_and_a_real_edge_passes():
    assert not any(SC.verdict(SC.march(cases(seed=s))[1])["ok"] for s in range(6)); v = SC.verdict(SC.march(cases(edge=1.))[1]); assert v["ok"] and v["win"] > 50 and not SC.verdict(SC.march(cases(edge=1.))[1], 3, 99)["ok"]
def test_the_examination_does_not_see_the_future():
    X = cases(200, edge=1.); a = SC.march(X)[1]; Y = X.copy(); q = Y[:, 0] >= 739000 + 144; Y[q, 3] = -9; b = SC.march(Y)[1]; f = lambda g: g[g[:, 0] < 739000 + 144][:, [0, 1, 2, 6]]; assert np.array_equal(f(a), f(b))
@pytest.fixture
def L(E, monkeypatch):
    """Two names with a stored past and a brain that likes everything, on Monday morning."""
    B = {"AAA.NS": bars(45, 1), "BBB.NS": bars(45, 2), "^NSEI": bars(45, 9)}; t = np.array(B["AAA.NS"][0])
    monkeypatch.setattr(SC, "WARM", 15); monkeypatch.setattr(SC.time, "sleep", lambda s: None); monkeypatch.setattr(D, "nse_open", lambda n=None: E.open_); E.open_ = False
    monkeypatch.setattr(D, "chart", lambda y, a, b: dict(timestamp=B[y][0].tolist(), indicators=dict(quote=[dict(open=B[y][1].tolist(), high=B[y][2].tolist(), low=B[y][3].tolist(), close=B[y][4].tolist(), volume=B[y][5].tolist())])))
    n = 300; f = dict(c=np.full(n, 100.), v=np.full(n, 1e7)); E.arena.feats = dict(AAA=f, BBB=f); E.arena.fo = dict(L=dict(AAA=1, BBB=1)); E.event = lambda s: None; E.tight = lambda s: None; return E
def test_a_night_teaches_and_the_next_one_has_nothing_to_do(L, monkeypatch):
    S = L.school; S.night(); z = L.s.get("school"); assert z["day"] == "2026-12-24" and z["n"] > 100 and z["src"] == "yahoo" and set(S.cx) == {"AAA", "BBB"} and S.B.w is not None and not S.ready(); json.dumps(S.view(), default=float); json.dumps(S.health(), default=float)
    monkeypatch.setattr(S, "lesson", lambda *a: 1 / 0); S.night(); T = SC.School(L, os.path.dirname(S.d)); assert np.allclose(T.B.w, S.B.w) and set(T.cx) == set(S.cx)          # and after a restart it still knows
def live(E, B, upto=75, base=None):
    """One live day candle by candle; four looks in each."""
    E.open_ = True; S = E.school
    for b in range(upto):
        for k, f in enumerate((1, 2, 3, 4)):
            E.clock.t = dt.datetime.combine(dt.date(2026, 12, 28), dt.time(9, 15), D.IST) + dt.timedelta(minutes=5 * b, seconds=20 + 65 * k); ts = E.clock.t.timestamp()
            for s, X in B.items():
                p = X[f][b]; hi, lo = max(X[2][:b + 1]) if k else max([*X[2][:b], X[1][b]]), min(X[3][:b + 1]) if k > 1 else min([*X[3][:b], X[1][b]]); q = dict(p=float(p), at=ts, prev=100., hi=float(hi), lo=float(lo), o=float(X[1][0]), vol=float(sum(X[5][:b]) + X[5][b] * k / 3), got=ts)
                if s == "^NSEI": E.Q.c[s] = q
                else: E.arena.q[s] = q
            S.tick(D.now())
def monday(seed, c0): X = bars(1, seed, dt.date(2026, 12, 28)); f = c0 / X[1][0]; return [X[0]] + [x * f for x in X[1:5]] + [X[5]]
def test_a_live_day(L):
    S = L.school; S.night(); S.B.cut = -9.; B = {"AAA": monday(5, bars(45, 1)[4][-1]), "BBB": monday(6, bars(45, 2)[4][-1]), "^NSEI": monday(7, 100.)}; live(L, B, 40); assert np.allclose(S.T["AAA"][3, :39], B["AAA"][4][:39]) and np.allclose(S.T["AAA"][1, :39], B["AAA"][2][:39]) and S.look["seen"] == 2
    live_ = S.P() + S.P("CLOSED"); assert 1 <= len(live_) <= 2 and all(p["stage"] == "practice" and p["r0"] <= 2000 for p in live_)
    live(L, B, 75); C = S.P("CLOSED"); assert not S.P() and 1 <= len(C) <= 2 and all(p["pnl"] > -2600 for p in C) and not L.s.pos("MAIN", "OPEN") and not L.s.pos("ARENA", "OPEN"); json.dumps(S.view(), default=float)
@pytest.mark.parametrize("stop", ["off", "paused", "emergency"])
def test_his_stop_is_obeyed(L, stop):
    S = L.school; S.night(); S.B.cut = -9.; L.s.set("school_off", stop == "off"); L.setc(paused=stop == "paused", emergency=stop == "emergency"); live(L, {"AAA": monday(5, bars(45, 1)[4][-1]), "BBB": monday(6, bars(45, 2)[4][-1]), "^NSEI": monday(7, 100.)}, 60); assert not S.P() and not S.P("CLOSED")
def test_no_broker_word_here(): src = open(SC.__file__).read(); assert "real." not in src.replace("realised", "") and "orders" not in src and "requests" not in src
def test_the_start_is_automatic_and_his_later_word_stays(E, tmp_path):
    import engine as EN
    assert E.s.get("auto1226") and not E.cfg()["ask_first"] and E.s.get("train_plan")["days"] == 60; E.s.set("train_off", True); assert EN.Engine(str(tmp_path), live=False).s.get("train_off")
