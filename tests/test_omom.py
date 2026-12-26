import sys, os, datetime as dt
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import omom as O, opt, data as D
from test_iat import E, Clock
G0 = {1: np.zeros((5, 375), int), -1: np.zeros((5, 375), int)}
V0 = np.full(375, 1000.)
def path(up=True, stop=80):
    """Flat for half an hour, then five points a minute until `stop`, then back."""
    s = 1 if up else -1; r = np.zeros(375); r[:30] = .3 * s * (-1) ** np.arange(30); r[30:stop] = 5 * s; r[stop:stop + 40] = -5 * s; return 24000 + np.cumsum(r)
def book(S, iv=.13):
    K = np.array([k for k in range(23500, 24551, 50) for _ in (0, 1)], np.float32); cp = np.array([1, -1] * (len(K) // 2), np.int8); T = lambda i: (4 * 375 - i) / 375 / 250
    return K, cp, np.array([[opt.price(float(S[i]), float(k), T(i), iv, int(c)) for i in range(375)] for k, c in zip(K, cp)], np.float32)
def test_signal_is_known_only_after_the_candles_and_both_ways():
    for up in (True, False):
        g = O.signals(path(up), "r5_5"); assert g[0] == (54, 1 if up else -1, 30); X = path(up); X[55:] = 1; assert O.signals(X, "r5_5")[0] == g[0]          # the later prices change nothing
    assert O.signals(path(), "m5")[0][1] == 1 and not O.signals(np.full(375, 24000.), "r5_5")
def test_force_fades_before_the_turn():
    S = path(); assert O.turned(S, 54, 1, 5) == 84; S = S.copy(); S[60:] = S[59] + .4 * np.arange(1, 316); V = V0.copy(); V[60:] = 300
    w = O.pulse(S, V, 54, 1, 30, 5, 80).sum(0); assert not (w[:3] >= 2).any() and (w >= 2)[8:].all()          # nothing has turned, yet the candle, the speed and the volume are gone
    assert O.strong(path(), np.r_[V0[:30], V0[30:] * 3], 54, 1, 30, 5) and not O.strong(path(), V0[::1] * np.r_[np.full(30, 3), np.ones(345)], 54, 1, 30, 5)
def test_captured_move_wins_and_false_start_loses_with_its_reason():
    S = path(stop=120); K, cp, C = book(S); L = [("2026-01-06", K, cp, C, S, V0, G0)]; R = O.trades(L); v = R[("r5_5", "any", 0, "flip")]; assert v[0][1] == 1 and v[0][2] > .2 and v[0][4] > 0
    p = path(False, 120); L2 = [("2026-01-06", *book(p), p, V0, G0)]; assert O.trades(L2)[("r5_5", "any", 0, "flip")][0][1] == -1 and O.trades(L2)[("r5_5", "any", 0, "flip")][0][2] > .2
    q = path(stop=55); L3 = [("2026-01-06", *book(q), q, V0, G0)]; v = [x for x in O.trades(L3)[("r5_5", "any", 0, "flip")] if x[5] == 55]; assert v[0][2] < 0; w = O.why(v); assert w["turn"] == 100 and O.whole(L3, "r5_5")["win"] >= 50
def test_indicators_use_the_past_only_and_know_the_sides():
    S = path(stop=120); K, cp, C = book(S); o = np.full(C.shape, 1e5); o[cp < 0] += 300 * np.arange(375); oi = O.positions(cp, o); iv = np.linspace(12, 20, 375); g = O.gauges(S, V0, oi, iv); u, d = O.votes(S, g, 1), O.votes(S, g, -1); assert u[0, 100] == u[2, 100] == u[3, 100] == u[4, 100] == 1 and d[0, 100] == d[3, 100] == -1 and u[1, 110] == -1          # a tired RSI speaks against the side
    Z = S.copy(); Z[101:] = 1; h = O.gauges(Z, V0, oi, iv); assert all(np.array_equal(np.nan_to_num(g[k][:101]), np.nan_to_num(h[k][:101])) for k in g)
def test_costs_always_lower_the_result():
    for e, x in ((100, 100), (20, 30), (5, 4)): assert O.net(e, x) < x / e - 1
def test_fetch_joins_moving_strikes(tmp_path):
    class Dn:
        n = 0
        def past(s, y, k, cp, a, b, more=True):
            Dn.n += 1; T = [dt.datetime(2026, 1, 6, 9, 15, tzinfo=D.IST).timestamp() + 60 * i for i in range(375)]; K = [24000 + 50 * k + (50 if i > 100 else 0) for i in range(375)]; return [T, *[[100. + k + cp] * 375] * 4, [5.] * 375, K, [24010. + (50 if i > 100 else 0) for i in range(375)], [1000.] * 375, [13.] * 375]
    a = O.fetch(Dn(), dt.date(2026, 1, 5), dt.date(2026, 1, 7), str(tmp_path)); n = Dn.n; b = O.fetch(Dn(), dt.date(2026, 1, 5), dt.date(2026, 1, 7), str(tmp_path)); assert Dn.n == n and len(a) == 1 == len(b); d, K, cp, C, S, V, o, I = b[0]; assert d == "2026-01-06" and len(K) == 28 and V[0] == 130 and np.isfinite(S).all() and I[5] == 13 and np.nanmax(o) == 1000
def test_study_reports(tmp_path, monkeypatch):
    days = [str(dt.date(2023, 1, 2) + dt.timedelta(i)) for i in range(0, 1200, 4)]; B = [(p, *book(p)) for p in (path(stop=120), path(False, 120), path(stop=55))]; P = [(d, B[i % 3][1], B[i % 3][2], B[i % 3][3], B[i % 3][0], np.r_[V0[:30], V0[30:] * 3], np.full_like(B[i % 3][3], 1e5), np.full(375, 13.)) for i, d in enumerate(days)]
    monkeypatch.setattr(O, "probe", lambda dn, l: (27, True, [])); monkeypatch.setattr(O, "fetch", lambda dn, a, b, f, more=True: [p for p in P if str(a) <= p[0] <= str(b)]); g = O.study(None, dt.date(2026, 12, 24), str(tmp_path), lambda: False, lambda *a: None)
    assert g["best"] and g["own"] and g["whole"]["r5_5"]["n"] and g["exits"]["r5_5"]["any"]["fade"]["n"] and set(g["ownwhy"]) == {"n", "turn", "decay", "cost"} and g["plays"]["tried"] and g["plays"]["fact"]["vwap"][0] and set(g["plays"]["pick"]) <= set("up down side high low".split()) and O.study(None, dt.date(2026, 12, 24), str(tmp_path), lambda: True, lambda *a: None) is None
# ---------- the team ----------
def live(E, S, i, monkeypatch, vol=1000.):
    n = dt.datetime(2026, 12, 28, 9, 15, 20, tzinfo=D.IST) + dt.timedelta(minutes=i + 1); E.clock.t = n; e = dt.date(2026, 12, 29); E.O.known = [e]; E.every = lambda *a: False; x = float(S[i]); C = {}
    for K in range(23000, 25001, 50):
        for cp in (1, -1): p = opt.price(x, K, 1.5 / 250, .13, cp); C[(float(K), cp)] = dict(p=p, bid=round(p - .1, 2), ask=round(p + .1, 2), v=vol * i, oi=1, ch=0, iv=13)
    monkeypatch.setattr(E.O, "chain", lambda e, age=60: dict(C=C, S=x, at=n.timestamp(), got=n.timestamp())); monkeypatch.setattr(E.omom, "minutes", lambda: S[:i + 1].copy()); E.omom.tick(n)
def test_buys_call_up_put_down_and_leaves_when_it_turns(E, monkeypatch):
    E.s.set("omom_off", False); E.s.set("play_off", False); E.s.set("omom", None)
    for up in (True, False):
        S = path(up, 120)
        for i in range(40, 56): live(E, S, i, monkeypatch)
        p = E.omom.P()[0]; assert p["side"] == (1 if up else -1) and p["label"].endswith("CALL" if up else "PUT") and p["r0"] <= 5000 and p["room"]
        for i in range(56, 130): live(E, S, i, monkeypatch)
        c = E.omom.P("CLOSED")[-1]; assert c["pnl"] > 0 and not [q for q in E.omom.P() if q["side"] == p["side"]] and ("दम घटा" in c["xw"] or "पलटा" in c["xw"]); r = E.omom.view()["read"]; assert r and r["g"]["vwap"] and len(r["votes"]) == 5 and c["gk0"]["delta"] * p["side"] > 0
        [E.s.put(dict(q, status="CLOSED", pnl=0., day="2026-12-27")) for q in E.omom.P()]; E.s.set("omom_last", None); E.omom.vd = None
def test_moods_and_factors_from_the_past_only():
    import plays as P
    up = path(stop=150); g = O.gauges(up, V0, None, None); assert P.moods(up, g)[110] == "up"; dn = path(False, 150); assert P.moods(dn, O.gauges(dn, V0, None, None))[110] == "down"
    fl = 24000 + 6 * np.sin(np.arange(375) / 4); assert "side" in P.moods(fl, O.gauges(fl, V0, None, None)) and "up" not in P.moods(fl, O.gauges(fl, V0, None, None))
    Z = up.copy(); Z[131:] = 1; assert list(P.moods(Z, O.gauges(Z, V0, None, None))[:131]) == list(P.moods(up, g)[:131]); a, b = P.facts(up, g, 23990., 23900.), P.facts(Z, O.gauges(Z, V0, None, None), 23990., 23900.); assert all((a[k][:131] == b[k][:131]).all() for k in a) and a["gap"][0] == 1 == a["prev"][0]
def test_strategies_gain_where_they_should():
    import plays as P
    for k, S, s, good in (("debit", path(stop=150), 1, True), ("debit", path(False, 150), 1, False), ("fly", 24000 + 4 * np.sin(np.arange(375) / 4), 0, True), ("credit", path(False, 150), -1, True)):
        K, cp, C = book(S); M = np.full(375, "side", dtype="<U4"); r = P.trade(K, cp, C, S, 60, k, s, "end", M); assert (r[2] > (-8 if k == "fly" else 0)) == good and r[2] >= -r[3] - 15, (k, r)
    assert P.room(P.legs("condor", 0, 24000.), -40.) == (60., 40.) and P.room(P.legs("buy", 1, 24000.), 100.) == (100., None)
def test_strategy_team_trades_the_state_and_leaves_when_it_changes(E, monkeypatch):
    E.s.set("omom_off", False); E.s.set("play_off", False); E.s.set("omom", None); S = path(stop=150)
    for i in range(60, 75): live(E, S, i, monkeypatch); E.plays.tick(D.now(), S[:i + 1], E.omom.flow(i + 1))
    O_ = E.plays.P(); assert len(O_) == 1 and O_[0]["mood"] == "up" and O_[0]["r0"] <= 5000 and O_[0]["win"] >= 2 * O_[0]["r0"] * .99 and len(O_[0]["legs"]) == 2 and O_[0]["room"]
    for i in range(75, 330): live(E, S, i, monkeypatch); E.plays.tick(D.now(), S[:i + 1], E.omom.flow(i + 1))
    c = [p for p in E.plays.P("CLOSED") if p["mood"] == "up"][0]; assert c["xw"] and abs(c["pnl"]) < 20000 and E.plays.view()["now"]
def test_no_trade_without_the_room_or_when_off_or_killed(E, monkeypatch):
    S = path(); go = lambda: [live(E, S, i, monkeypatch) for i in range(40, 57)]
    monkeypatch.setattr(E.room, "why", lambda *a: "ना"); go(); assert not E.omom.P() and E.omom.look
    monkeypatch.setattr(E.room, "why", lambda *a: None); E.s.set("omom_last", None); E.s.set("omom_off", True); go(); assert not E.omom.P(); E.s.set("omom_off", False); E.setc(paused=True); go(); assert not E.omom.P(); E.setc(paused=False); go(); assert E.omom.P()
def test_momentum_is_traded_everywhere_since_his_order_of_2_40(E): assert E.s.get("wave_off") is False and E.s.get("momo_off") is False and E.s.get("idx50_off") is False and E.s.get("omom_off") is True and E.s.get("play_off") is True          # the older option teams passed nothing on real prices; index50.py trades in their place
def test_a_day_sent_twice_counts_once(tmp_path, monkeypatch):
    p = path(stop=120); B = book(p); calls = []; day = lambda d: (str(d), *B, p, V0, np.full_like(B[2], 1e5), np.full(375, 13.))
    def f(dn, a, b, folder, more=True): calls.append(a); return [day(a), day(a + dt.timedelta(1))]
    monkeypatch.setattr(O, "probe", lambda dn, l: (0, True, [])); monkeypatch.setattr(O, "fetch", f); g = O.study(None, dt.date(2026, 12, 24), str(tmp_path), lambda: False, lambda *a: None); n = g["best"]["a"]["n"]; assert g["days"] > 1200 and len(calls) < .7 * g["days"] and g["whole"]["r5_5"]["n"] % g["days"] == 0
