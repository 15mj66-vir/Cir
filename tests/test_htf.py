"""The larger timeframes."""
import datetime as dt, json
import numpy as np, pytest
import htf as H, room as R, seven as V, council, data as D, chartx as X
from test_room import eng
def days(n, end=dt.date(2026, 12, 24)):
    L = []; d = end
    while len(L) < n:
        if d.weekday() < 5: L.append(d)
        d -= dt.timedelta(1)
    return L[::-1]
def path(n=1200, g=.0012, seed=3, s=.012):
    r = np.random.default_rng(seed); c = 100 * np.exp(np.cumsum(g + r.normal(0, s, n))); o = np.r_[c[0], c[:-1]]; return [o, np.maximum(o, c) * 1.004, np.minimum(o, c) * .996, c, r.uniform(1e5, 2e5, n)]
def hourly(n=300, g=.001, last=dt.date(2026, 12, 24)):
    T = []; [T.extend(int(dt.datetime(d.year, d.month, d.day, 9, 15, tzinfo=D.IST).timestamp()) + 3600 * k for k in range(7)) for d in days(n // 7 + 1, last)]; T = T[-n:]; return T, path(n, g, 5, .004)
def test_weeks_and_months_end_only_when_the_next_trading_day_is_another():
    T = days(400); B = path(400); P, run = H.split(T, B, "W", dt.date(2026, 12, 25)); Q_, r2 = H.split(T, B, "W", dt.date(2026, 12, 28)); assert run and r2 is None and len(Q_[0]) == len(P[0]) + 1 and Q_[3][-1] == B[3][-1]
    M, m = H.split(T, B, "M", dt.date(2026, 12, 28)); i = next(j for j, d in enumerate(T) if d >= dt.date(2026, 12, 1)); assert m[1] == B[1][i:].max() and M[3][-1] == B[3][i - 1] and m[0] == B[0][i]
def test_two_four_hour_candles_a_day_and_the_running_one_is_left_out():
    T, B = hourly(70); a, b, d = H.hours(T, [np.asarray(q) for q in B], T[-1] + 9999); assert len(a[0]) == 70 and len(b[0]) == 20 and b[3][-1] == B[3][-1] and b[3][-2] == B[3][-4]
    a, b, _ = H.hours(T, [np.asarray(q) for q in B], T[-1] + 60); assert len(a[0]) == 69 and len(b[0]) == 19
    a, *_ = H.hours(T + [T[-1] + 900], [np.r_[q, 1.] for q in B], T[-1] + 9999); assert len(a[0]) == 70          # the 15:30 print
def test_every_agent_speaks_and_the_list_has_25_points():
    T = days(1200); x = H.read(T, path(), dt.date(2026, 12, 28), hourly(), hourly()[0][-1] + 9999); r = H.report(x, 1, "move", dict(st=1., to=None, r=None)); json.dumps(r); assert r["px"] == x["px"] and [z["k"] for z in r["L"]] == list(H.TOOLS) and len(r["L"]) == 14 and all(z["w"] and z["v"] in (-1, 0, 1) for z in r["L"]) and len(r["C"]) == 25 and all(c["w"] for c in r["C"]) and all(t["st"] is not None for t in r["T"])
    y = H.report(x, -1); assert all(a["v"] == -b["v"] for a, b in zip(r["L"], y["L"])) and len(r["new"]) == 15
def test_direction_of_a_long_rise_and_a_long_fall():
    T = days(1200); u, w = (H.read(T, path(g=g, s=.006), dt.date(2026, 12, 28)) for g in (.0018, -.0018)); assert H.decide(u)["b"] == 1 and H.votes(u)["al"] == 1 and H.decide(w)["b"] == -1 and H.decide(u)["bad"] < u["px"] and H.decide(w)["bad"] > w["px"] and "भाव" in H.words(u)["h4"]
def test_big_two_against_each_other_give_no_side():
    x = H.read(days(1200), path(g=.0018, s=.006), dt.date(2026, 12, 28)); x["U"]["W"]["st"] = -1; assert H.decide(x)["b"] == 0 and "टकराव" in H.decide(x)["why"]
def test_nothing_from_later_days():
    T, B = days(1200), path(); a = H.read(T[:900], [q[:900] for q in B], T[900]); C = [q.copy() for q in B]
    for q in C: q[900:] *= 3
    assert json.dumps(a) == json.dumps(H.read(T[:900], [q[:900] for q in C], T[900]))
def test_premium_discount_and_ote_numbers_of_the_lesson():
    x = H.read(days(1200), path(), dt.date(2026, 12, 28)); x["U"]["W"]["rg"] = dict(hi=25000., lo=24000., eq=24500., pos=.25, up=True); x["px"] = 24250.; assert H.votes(x)["pd"] == 1; w = H.words(x)["pd"]; assert "₹24,500" in w and "Discount" in w and "₹24,214 से ₹24,382" in w and "अभी OTE" in w
def test_zone_points_add_up_and_a_touched_zone_loses():
    n = 60; c = np.full(n, 100.); c[40:] = np.r_[99.6, 101.5, 103.5, 105., np.full(16, 105.)]; o = np.r_[100., c[:-1]]; h, l = np.maximum(o, c) + .2, np.minimum(o, c) - .2; v = np.full(n, 1e5); v[41:44] = 3e5; a = np.full(n, 1.); z = dict(i=40, lo=99.4, hi=100.2, s=1); E = [dict(i=42, s=1)]
    r = H.score(z, o, h, l, c, v, a, E, [dict(lo=99, hi=101, s=1)], True); assert r["sc"] == sum(r["P"].values()) and r["P"]["dep"] == 20 and r["P"]["bos"] == 20 and r["P"]["fresh"] == 15 and r["P"]["vol"] == 15 and r["P"]["mtf"] == 10
    l[55] = 99.8; assert H.score(z, o, h, l, c, v, a, E, [], True)["P"]["fresh"] == 8
def test_acceptance_rejection_and_volume_profile():
    n = 40; c = np.full(n, 100.); h, l = c + .5, c - .5; L = [["x", 101., 1, 35]]; assert H.auction(L, h, l, c, 1.) == []; h[-1] = 102.; assert H.auction(L, h, l, c, 1.)[0]["k"] == "r" and H.auction(L, h, l, c, 1.)[0]["s"] == -1
    c[-2:] = 101.6; h[-2:] = 102.; q = H.auction(L, h, l, c, 1.)[0]; assert q["k"] == "a" and q["s"] == 1 and H.auction([["x", 101., 1, 39]], h, l, c, 1.) == []
    p = H.profile(np.r_[np.full(50, 101.), 110.], np.r_[np.full(50, 99.), 109.], np.ones(51)); assert 99 <= p["val"] <= p["poc"] <= p["vah"] <= 101.2
def test_gap_kind_and_a_filled_one_is_gone():
    r = np.random.default_rng(1); n = 80; c = 100 + r.normal(0, .2, n); c[60:] += 5; o = c - .05; h, l = c + .3, c - .3; v = np.full(n, 1e5); v[60] = 4e5; a = np.full(n, .7); g = H.gaps(o, h, l, c, v, a); assert len(g) == 1 and g[0]["s"] == 1 and g[0]["k"].startswith("दायरा") and g[0]["ago"] == 19; l[70] = 99.; assert H.gaps(o, h, l, c, v, a) == []
def test_the_meeting_and_an_index_trade_carry_it(tmp_path, monkeypatch):
    import test_room as TR; monkeypatch.setattr(TR, "rng", np.random.default_rng(5)); monkeypatch.setattr(R.Room, "fear", lambda s: [12., 15.]); E = eng(tmp_path, dict(UP=TR.rise())); x = H.read(days(1200), path(), dt.date(2026, 12, 28), hourly(), hourly()[0][-1] + 9999)
    class K: read = staticmethod(lambda s: x)
    a = E.room.meet("UP", 1, "momentum"); assert a["ht"] is None and any("लंबे भाव" in t[1] for t in a["talk"]); E.htf = K(); m = E.room.meet("UP", 1, "momentum"); assert m["ok"] == (a["ok"] and m["ht"]["ok"]) and {n for n, _ in H.TOOLS.values()} <= {t[0] for t in m["talk"]} and m["ht"]["D"]["n"]; json.dumps(m)
    f = dict(R.facts(*TR.rise()), src="x"); E.room.read = lambda s, tf="D": f; E.s.addpos(dict(sym="NIFTY", side=1, room=dict(ok=True, why="own")), "DEC", "OPEN"); p = E.s.pos("DEC", "OPEN")[0]; assert p["htf"]["n"] in ("Bullish", "Bearish", "Neutral") and p["seven"]
def test_commodity_is_read_in_rupees(monkeypatch):
    T = days(300)
    def daily(y, r="2y"): B = path(300); return (T, *([np.full(300, 80.)] * 4 if y == "INR=X" else [q for q in B[:4]]), B[4], {})
    monkeypatch.setattr(D, "daily", daily); monkeypatch.setattr(D, "last_done", lambda n=None: T[-1])
    class E: pass
    e = E(); e.H = E(); e.H.names = []; e.Q = E(); e.Q.fac = {}; _, B = H.Desk(e).days("GOLD"); assert B[3][-1] == pytest.approx(path(300)[3][-1] * 80 * 10 / 31.1034768)
def test_months_and_four_hours_on_the_chart():
    T = [d.isoformat() for d in days(400)]; B = path(400); t, *b = X.grow(T, *B, "M"); assert len(t) == len({x[:7] for x in T}) and b[4].sum() == pytest.approx(B[4].sum()); h, C = hourly(70); t, *b = X.grow(h, *[np.asarray(q) for q in C], 240); assert len(t) == 20
def test_only_the_two_tested_purchases_can_be_refused():
    x = H.read(days(1200), path(g=-.0018, s=.006), dt.date(2026, 12, 28)); assert H.votes(x)["dy"] == -1
    for k, d, ok in (("move", 1, False), ("dip", 1, False), ("day", 1, True), ("x", 1, True), ("fall", -1, True), ("flat", 0, True)): r = H.report(x, d, k); assert r["ok"] == ok and r["why"]
    u = H.read(days(1200), path(g=.0018, s=.006), dt.date(2026, 12, 28)); assert H.report(u, 1, "move")["ok"] and H.report(u, 1, "dip")["ok"]
    for k in ("move", "dip"): assert all(a["avg"] < 0 < b["avg"] for a, b in zip(H.EV[k]["no"], H.EV[k]["yes"]))
