"""A move of one day is never set against a move of two days (owner's screenshot SS-30670)."""
import datetime as dt, os, sys, types
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dates as DT, corrlab as K, shield as SH, data as D
G = lambda s: np.random.default_rng(s)
def two(n=600, r=.89, seed=1): z = G(seed).normal(size=(2, n)); f = lambda x: dict(zip(range(740000, 740000 + n), 100 * np.exp(np.cumsum(.01 * x)))); return f(z[0]), f(r * z[0] + (1 - r * r) ** .5 * z[1])
def test_missing_days_do_not_bend_the_correlation():
    L = []
    for seed in range(20):
        a, b = two(1250, seed=seed); w = K.cor(*(np.diff(np.log(list(x.values()))) for x in (a, b))); gone = set(G(seed + 99).choice(list(b)[1:-1], 125, replace=False).tolist()); _, R, out = DT.returns(dict(a=a, b={k: v for k, v in b.items() if k not in gone})); assert not out; L.append((w, K.cor(R["a"], R["b"])))
    L = np.array(L).mean(0); assert abs(L[0] - L[1]) < .01
def test_both_moves_cover_the_same_stretch():
    a = {1: 100., 2: 110., 3: 121., 4: 133.1}; b = {1: 100., 3: 121., 4: 133.1}; d, R, _ = DT.returns(dict(a=a, b=b), need=1); assert d == [3, 4] and np.allclose(R["a"], R["b"])
def test_two_exchanges_with_their_own_holidays_still_work():
    a, b = two(); india = {k: v for k, v in a.items() if k % 29}; us = {k: v for k, v in b.items() if k % 31}; d, R, out = DT.returns(dict(NIFTY=india, SPX=us)); assert not out and len(d) > 500 and all(k % 29 and k % 31 for k in d)
def test_old_and_short_series_are_named_not_filled():
    a, b = two(); old = {k: v for k, v in b.items() if k < 740580}; new = {k: v for k, v in b.items() if k > 740560}; _, V, out = DT.common(dict(a=a, old=old, new=new, none={})); assert list(V) == ["a"] and out == dict(old="भाव पुराना है", new="इतिहास छोटा है", none="भाव नहीं मिला")
def test_a_day_given_twice_is_an_error():
    with pytest.raises(ValueError): DT.series([1, 1], [10., 11.])
def test_wrong_prices_are_not_prices(): assert DT.series([1, 2, 3, 4], [10., None, float("nan"), -1.]) == {1: 10.}
def test_gaps_against_the_exchange_calendar(): assert DT.gaps({1: 1., 4: 1.}, [0, 1, 2, 4, 5]) == [2]
def test_rows_use_only_full_days():
    C = np.exp(np.cumsum(G(3).normal(0, .01, (3, 200)), 1)); C[1, 50] = np.nan; r = DT.rows(C); assert r.shape == (3, 198) and np.isclose(r[0, 49], np.log(C[0, 51] / C[0, 49])); C[2, :150] = np.nan; assert DT.rows(C) is None
def desk(P, C): e = types.SimpleNamespace(s=types.SimpleNamespace(pos=lambda *a: P, get=lambda k: None), halted=lambda: None); s = SH.Shield(e); s.closes = C.get; return s
T = lambda s, d, ml=9000: dict(agent="both", mkt="OPT", sym=s, dir=d, ml=ml)
def test_the_gate_sees_twins_even_when_one_lacks_days():
    a, b = two(300, .97, 5); hole = {k: v for k, v in b.items() if k % 13}; s = desk([T("A", 1)], dict(A=a, B=hole)); w = s.gate("B", 1, 5000, 5000, dict(eq=2e6, day=0, used=0)); assert w and "साथ चलते" in w
def test_a_name_without_history_is_full_risk(): a, _ = two(); s = desk([T("A", 1)], dict(A=a)); assert abs(s.together("X", 1, 9000)[1] - 18000) < 1
def test_shield_reads_the_days_that_travel_with_prices():
    H = [dt.date(2026, 1, 1) + dt.timedelta(i) for i in range(5)]; F = dict(X=dict(c=np.array([1., 2., 3.]), ix=np.array([0, 2, 4])), N=dict(c=np.array([5., 6.]), d=[1, 2]), O=dict(c=np.array([1., 2.]))); e = types.SimpleNamespace(H=types.SimpleNamespace(days=H), both=types.SimpleNamespace(feats=lambda s, n: F.get(s))); s = SH.Shield(e); assert list(s.closes("X")) == [H[0].toordinal(), H[2].toordinal(), H[4].toordinal()] and s.closes("N") == {1: 5., 2: 6.} and s.closes("O") is None and s.closes("Q") is None
def test_correlation_page_drops_foreign_holidays(monkeypatch):
    import wide as W
    n = 500; day = [dt.date(2026, 12, 24) - dt.timedelta(i) for i in range(n)][::-1]; f = G(30).normal(0, .01, n)
    def daily(y, r):
        i = list(K.AS).index(y); c = 100 * np.exp(np.cumsum((.9 if i < 2 else .1) * f + .004 * G(40 + i).normal(size=n))); k = [j for j in range(n) if y != "^GSPC" or j % 25]; return [day[j] for j in k], c[k], c[k], c[k], c[k], c[k], {}
    monkeypatch.setattr(D, "daily", daily); monkeypatch.setattr(W, "net", lambda k, g: g()); F = types.SimpleNamespace(x=types.SimpleNamespace(once=lambda k, f: f())); d, X = K.closes(F); hol = {day[j].toordinal() for j in range(0, n, 25)}; assert len(X) == 8 and not hol & set(d) and len({len(v) for v in X.values()}) == 1; assert any(r[0] == "तारीख़ों का मिलान" for r in K.t_match(F)[2])
