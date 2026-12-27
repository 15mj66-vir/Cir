import datetime as dt, json, os
import numpy as np
import foot as F, school as S, engine, data as D
def bars(days=40, seed=1, last=75, hot=None):
    """Weekday sessions of 5-minute candles with a loud morning. hot: multiple of the usual volume in the last candle."""
    g = np.random.default_rng(seed); T, X = [], []; p = 100.; d = dt.date(2026, 9, 1); n = 0
    while n < days:
        if d.weekday() < 5:
            n += 1; m = last if n == days else 75; t0 = dt.datetime(d.year, d.month, d.day, 9, 15, tzinfo=D.IST).timestamp()
            for i in range(m): o = p; p *= 1 + g.normal(0, .001); T.append(t0 + 300 * i); X.append([o, max(o, p) * 1.0005, min(o, p) * .9995, p, 1000. * (3 if i < 6 else 1)])
        d += dt.timedelta(1)
    X = np.array(X)
    if hot: X[-1, 4] *= hot
    return [np.array(T), *X.T]
def test_a_loud_morning_is_not_unusual():
    B = bars(); a, c = F.same_time(B[0], B[5]); k = np.isfinite(a); assert abs(a[k] - 1).max() < 1e-9 and abs(c[k] - 1).max() < 1e-9 and not k[:300].any()
    B = bars(last=30, hot=3); a, _ = F.same_time(B[0], B[5]); assert abs(a[-1] - 3) < 1e-9
def test_volume_reading_never_uses_later_candles():
    B = bars(last=50); a, c = F.same_time(B[0], B[5]); n = len(B[0]) - 20; a2, c2 = F.same_time(B[0][:n], B[5][:n]); assert np.allclose(a[:n], a2, equal_nan=True) and np.allclose(c[:n], c2, equal_nan=True)
def test_structure_never_uses_later_candles():
    B = bars(30, 3); full = F.frame(*B[:5], 3); 
    for n in (900, 1201, 1777): t, E, _ = F.frame(*(q[:n] for q in B[:5]), 3); assert (t[:-3] == full[0][:n - 3]).all() and [e["at"] for e in E] == [e["at"] for e in full[1] if e["at"] < n]
def test_what_the_volume_did():
    assert F.effort(100, 102, 99.9, 101.9, 1, 2)[0:2] == ("push", 1) and F.effort(100, 100.2, 98, 100.1, 1, 2) == ("soak", 1) and F.effort(100, 102, 99.9, 100, 1, 2) == ("soak", -1) and F.effort(100, 100.2, 99.9, 100.1, 1, 2) == ("stuck", 0) and F.effort(100, 100.2, 99.9, 100.1, 1, .5) == ("thin", 0) and F.effort(1, 1, 1, 1, 1, np.nan) == ("none", 0)
def test_price_with_open_interest(): assert [F.quad(p, o)[0] for p, o in ((1, 2), (-1, 2), (1, -2), (-1, -2), (0, 3))] == ["long", "short", "cover", "exit", "flat"] and F.quad(1, -2)[1] == 0
def test_the_reading_and_its_word():
    B = bars(last=40, hot=2); oi = np.linspace(1e6, 1.2e6, len(B[0])); r = F.read(B, oi=oi, spot=B[4][-1] * .999, exp=dt.date(2026, 12, 29)); assert set(r["W"]) == {"rv", "ef", "oi", "io"} and r["oi"]["o"] > 0 and abs(r["basis"] - .1) < .01 and "29-12" in r["W"]["oi"]; json.dumps(r, default=float)
    assert F.total(dict(V=dict(a=1, b=1, c=0)))[0] == 1 and F.total(dict(V=dict(a=1, b=1, c=-1)))[0] == 0 and F.total(dict(V=dict(a=1)))[0] == 0
    B[5] = np.zeros(len(B[0])); r = F.read(B); assert "नहीं" in r["W"]["rv"] and "rv" not in r["V"]
def test_a_tail_is_not_a_break(): h = np.array([1, 5, 3, 3, 6, 3.]); l = h - 1; c = h - .5; c[4] = 4.; assert F.wick([[1, 5., 1, 2]], h, l, c) == (1, 5.) and F.wick([[1, 5., 1, 2]], h, l, np.array([1, 4, 3, 3, 5.5, 3.])) is None
def test_most_volume_price(): p, a, b = F.profile(np.array([11, 11, 20.]), np.array([10, 10, 10.]), np.array([10, 10, 20.]), np.array([500, 500, 10.])); assert 10 <= p <= 11 and a >= 10 and b <= 11.5
def test_the_study_enters_after_the_break_and_learns_forward():
    B = bars(420, 5); NF = {int(x): np.zeros(75) for x in np.unique(F.dayno(B[0]) + 719163)}; Z = F.cases(B, NF); assert len(Z) > 200 and Z.shape[1] == len(F.COLS) + 2 and np.isfinite(Z).all() and Z[:, -1].max() < 80
    J = F.judge(Z, np.median(Z[:, 0])); json.dumps(S.plain(J)); assert not J["learn"]["1:2"]["ok"]
    i = F.march(Z, -2); Y = Z.copy(); D_ = np.unique(Z[:, 0]); Y[Y[:, 0] >= D_[-30], -2] = 9; j = F.march(Y, -2); k = D_[-51]; assert [a for a in i if Z[a, 0] < k] == [a for a in j if Z[a, 0] < k]
def test_future_candles_with_open_interest(tmp_path):
    import dhan
    x = dhan.Dhan(str(tmp_path)); x.day = D.now().date(); x.fut = {"FUT:NIFTY": (dt.date(2026, 12, 29), 77, "NSE_FNO")}; seen = []
    x.call = lambda p, b=None: seen.append(b) or dict(timestamp=[1, 2], open=[1, 1], high=[1, 1], low=[1, 1], close=[1, 1], volume=[5, 5], open_interest=[9, 10]); r = x.futbars("FUT:NIFTY", dt.date(2026, 12, 1), dt.date(2026, 12, 2)); assert r[6] == [9., 10.] and seen[0]["oi"] is True and seen[0]["instrument"] == "FUTIDX" and x.futbars("FUT:XYZ", dt.date(2026, 12, 1), dt.date(2026, 12, 2)) is None
def test_engine_screen_and_trade(tmp_path, monkeypatch):
    E = engine.Engine(str(tmp_path), live=False); B = bars(last=40, hot=2); E.H.names = ["AAA"]; monkeypatch.setattr(E.foot, "bars", lambda s: (B, None, None, "शेयर", "Dhan")); assert E.foot.row("AAA", 1) is None; v = E.foot.view("AAA"); assert len(v["r"]["L"]) == 5 and v["ev"] is None; r = E.foot.row("AAA", 1); assert r[0].startswith("Live Footprint") and r[2] in (-1, 0, 1)
    a = open(os.path.join(os.path.dirname(F.__file__), "app.py")).read() if os.path.exists(os.path.join(os.path.dirname(F.__file__), "app.py")) else ""; w = lambda f: open(os.path.join(os.path.dirname(F.__file__), "web", f)).read(); assert '"foot.js"' in a and "/foot.js" in w("sw.js") and "/foot.js" in w("index.html")
