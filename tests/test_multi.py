import datetime as dt, os, re, sys, types
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intel as IC, multi as M, corrlab as K, data as D, dates as DT
G = lambda s: np.random.default_rng(s); T = dt.date(2026, 12, 24)
def test_never_orders(): assert not re.search(r"\.buy\(|addpos|\.send\(|setc\(|\.place\(", open(M.__file__).read())
def test_csv_is_taken_whole_or_not_at_all():
    h = "date,symbol,close,currency\n"; assert M.load_csv("\ufeff" + h + "2026-12-23,gold,2600.5,USD\n", T) == [("2026-12-23", "GOLD", "CSV", 2600.5, "USD")]
    for x in ("", "a,b\n1,2", h, h + "2026-12-23,ABC,1,INR", h + "23-12-2026,GOLD,1,USD", h + "2026-12-23,GOLD,-1,USD", h + "2026-12-23,GOLD,1,EUR", h + "2027-01-01,GOLD,1,USD", h + "2026-12-23,GOLD,1,USD\n2026-12-23,GOLD,2,USD", h + "2026-12-22,GOLD,1,USD\n2026-12-23,GOLD,2,INR", h + "2026-12-23,GOLD,nan,USD", "date,symbol,close,currency,adjusted\n2026-12-23,GOLD,1,USD,no"):
        with pytest.raises(ValueError): M.load_csv(x, T)
def test_sources_are_never_mixed(tmp_path):
    B = M.Bars(str(tmp_path)); d = lambda i: (T - dt.timedelta(i)).isoformat(); B.put([(d(i), "GOLD", "Yahoo", 100., "USD") for i in range(400)]); B.put([(d(i), "GOLD", "CSV", 9000., "INR") for i in range(100)]); assert B.read("GOLD")[1:] == ("Yahoo", "USD"); B.replace([(d(i), "GOLD", "CSV", 9000., "INR") for i in range(300)]); p, k, c = B.read("GOLD"); assert (k, c, set(p.values()), len(p)) == ("CSV", "INR", {9000.}, 300); B.drop(); assert B.read("GOLD")[1] == "Yahoo"; B.put([(d(i), "GOLD", "CSV", 9000., "INR") for i in range(50, 350)]); assert B.read("GOLD")[1] == "Yahoo"
def test_rupee_needs_the_rate_of_the_same_day(): assert M.rupee({1: 10., 2: 11.}, {1: 80.}, "USD") == {1: 800.} and M.rupee({1: 5.}, {}, "INR") == {1: 5.}
def test_split_keeps_the_limit():
    X = G(1).normal(0, .01, (300, 8)) * np.arange(1, 9); w, C = M.split(X); assert abs(w.sum() - 1) < 1e-9 and w.max() <= .2 + 1e-6 and M.psd(C)
    with pytest.raises(ValueError): M.split(X[:40])
def test_ewma_follows_the_newest_days(): x = np.r_[G(2).normal(0, .01, 200), G(3).normal(0, .04, 40)]; assert M.ewcov(np.c_[x, x])[0, 0] ** .5 > .03
def world(monkeypatch, tmp_path, n=700):
    monkeypatch.setattr(M.time, "sleep", lambda s: None); f = G(9).normal(0, .01, n); Y = [v[0] for v in M.REG.values()] + list(M.FX.values()); td = D.now().date()
    def daily(y, r="10y"): i = Y.index(y); c = 100 * np.exp(np.cumsum(.7 * f * (i < 4) + .006 * G(50 + i).normal(size=n))); k = [j for j in range(n) if (j + i) % 41]; return [td - dt.timedelta(n - j) for j in k], c[k], c[k], c[k], c[k], c[k], {}
    monkeypatch.setattr(D, "daily", daily); return types.SimpleNamespace(x=types.SimpleNamespace(once=lambda k, g: g()))
def test_page_speaks_and_uses_only_shared_days(monkeypatch, tmp_path):
    F = world(monkeypatch, tmp_path); d, X, src, bad, out, days = M.panel(F, str(tmp_path)); assert len(X) == 16 and not bad and len({len(v) for v in X.values()}) == 1 == len({len(d)} | {len(X["NIFTY"])}) and len(d) < days
    monkeypatch.setenv("IAT_DATA", str(tmp_path)); z = M.t_multi(F); assert len(z[6]["mat"]["m"]) == 16 and z[6]["csv"] and any("तारीख़ों" in r[0] for r in z[2]) and not any("nan" in str(r) for r in z[2])
def test_registered_once(): assert [t[0] for t in IC.TOOLS].count("multi") == 1
