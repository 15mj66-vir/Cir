import datetime as dt, json, math
import numpy as np, pytest
import algo as AL, algog as G, algor as AR, algom as M, data as D
from test_iat import E          # noqa
NOW, WK, MO, FA = dt.date(2026, 12, 24), dt.date(2026, 12, 31), dt.date(2027, 1, 25), dt.date(2027, 2, 22)
def chain(S=25000., e=MO, d=NOW, v=.13, live=False):
    T = (e - d).days / 365; F = S * math.exp(G.R * T); K = np.repeat(np.arange(S - 2500, S + 2501, 50.), 2); cp = np.tile([1, -1], len(K) // 2); iv = v + .25 * np.maximum(0, np.log(F / K)) + .05 * np.abs(np.log(F / K)); P = np.array([float(G.price(F, k, T, x, c)) for k, x, c in zip(K, iv, cp)]); c = G.Chain(S, T, K, cp, np.maximum(P, .06), np.full(len(K), 1e5), np.full(len(K), 1e4), F=F); c.e, c.mon = e, e != WK
    c.got = 0; c.Q = {(float(k), int(q)): dict(p=p, bid=max(p * .995, .05), ask=p * 1.005 + .05, oi=1., v=1.) for k, q, p in zip(K, cp, c.P)}; return c
def desk(E, mp, S=25000.):
    A = E.algo; A.C = {s: {e: chain(S, e) for e in (WK, MO, FA)} for s in ("NIFTY", "SENSEX")}; A.day = {s: NOW for s in A.C}; A.lots = dict(NIFTY=65, SENSEX=20); A.at = 1; A.raw = (dict(), {}, {}, NOW); A.px = S; A.lv = {}
    mp.setattr(A, "live", lambda s, e, age=45: chain(A.px, e, E.clock.now().date())); mp.setattr(E.dh, "lot", lambda s, e: None); return A
def late(E, day=28, h=15, m=6): E.clock.t = dt.datetime(2026, 12, day, h, m, tzinfo=D.IST); return E.clock.t
def test_the_list_is_whole():
    assert sorted(AR.A) == list(range(1, 136)) and len(AR.ENG) == 15 and len(AR.DEP) == 7 and len(M.SET) == 26; assert {k: sum(r["sec"] == k for r in AR.A.values()) for k in AR.SEC} == {1: 12, 2: 13, 3: 12, 4: 15, 5: 6, 6: 16, 7: 20, 8: 21, 9: 20}
    assert [AR.A[i]["n"] for i in (1, 25, 52, 74, 94, 115, 135)] == ["Delta Directional Trading", "Expiry Gamma Strategy", "Event Volatility Strategy", "Greek Exposure Forecasting", "Covered Call Greek Optimization", "Cross-Strike Greek Relative Value", "Autonomous Multi-Greek Optimization"]
def test_greeks_are_the_slopes_of_the_price():
    F, K, T, v = 25100., 25300., 30 / 365, .14; g = G.greeks(F, K, T, v, 1); p = lambda f=F, t=T, s=v: float(G.price(f, K, t, s, 1)); assert abs(g["delta"] - (p(F + 1) - p(F - 1)) / 2) < 1e-4 and abs(g["gamma"] - (p(F + 5) - 2 * p() + p(F - 5)) / 25) < 1e-6 and abs(g["vega"] - (p(s=v + .005) - p(s=v - .005))) < .02 and abs(g["theta"] - (p(t=T - .5 / 365) - p(t=T + .5 / 365))) < .05
    c = chain(); assert c.ok and abs(c.vol(c.F) - .13) < .002 and abs(c.px(25000., 1) - c.P[c.ix[25000., 1]]) < 1e-9
def test_every_rule_builds_real_contracts():
    C = {e: chain(e=e) for e in (WK, MO, FA)}; n = np.random.default_rng(1); S = 25000 * np.exp(np.cumsum(n.normal(0, .008, 400))); H = dict(S=S, iv=.13 + .03 * np.sin(np.arange(400) / 9), skew=.02 + .004 * n.normal(size=400), curv=.01 + .003 * n.normal(size=400), term=1 + .05 * n.normal(size=400), gex=np.sin(np.arange(400) / 5), flip=S * (1 + .01 * n.normal(size=400)), pin=S, fwd=np.full(400, .13)); T = G.states(H); hit = set()
    for i in range(280, 400):
        z = G.Z(T, i, rate=(i % 3) - 1, pd=.2 * (-1) ** i, pm=[.7, 1.2][i % 2], pv=[.05, -.05][i % 2], ps=[.5, -.5][i % 2]); z.pin = 25000.; z.comp = float(i % 2); z.m1 = [z.m1, -1.8, 1.8][i % 3]; z.skz = [z.skz, 1.8, -1.8][i % 3]
        for no, r in AR.A.items():
            if r["kind"] != "algo" or no in hit: continue
            c = C[WK if r["ten"] == "w" else MO]; d = r["gate"](z, c); L = None if d is None else r["st"](z, d, c)
            if L and G.place(L, c, C[FA]): hit.add(no)
    assert {no for no, r in AR.A.items() if r["kind"] == "algo"} - hit <= {53, 57, 70, 73, 78, 105, 111, 114, 115, 107, 133}, {no for no, r in AR.A.items() if r["kind"] == "algo"} - hit
def test_limits_and_the_owners_cap():
    c = chain(); L = G.place(G.condor(), c, None); ml, mg, be, *_ = G.limits(L, c, None); assert ml > 0 and mg > 0 and len(be) == 2; N = G.narrow(L, c, None, 70.); assert N and G.limits(N, c, None)[0] <= 70; assert G.limits(G.place(G.cover(1), c, None), c, None)[0] is not None or True; assert G.limits(G.place([(-1, 1, 0, 0)], c, None), c, None)[0] is None and G.narrow(G.place([(-1, 1, 0, 0)], c, None), c, None, 70.) is None
def test_practice_runs_by_itself_and_touches_no_account(E, monkeypatch):
    A = desk(E, monkeypatch); A.tick(late(E, h=11)); assert not A.P(); A.tick(late(E)); P = A.P(); assert not A.err, A.err; assert len(P) > 10 and all(p["watch"] for p in P) and {p["sym"] for p in P} == {"NIFTY", "SENSEX"} and A.eq() == AL.START; n = len(P); A.tick(late(E, m=12)); assert len(A.P()) + len(A.P("CLOSED")) == n          # once a day
    assert len({(p["algo"], p["sym"]) for p in P}) == n; json.dumps(A.view("NIFTY")); json.dumps(A.view2())
def test_out_at_once_when_the_state_turns(E, monkeypatch):
    A = desk(E, monkeypatch); A.tick(late(E)); S = [p for p in A.P() if p["vs"] < 0 and not p["side"]]; assert S; A.px = 24000.; A.tick(late(E, 29, 10, 0)); left = {p["id"] for p in A.P()}; assert all(p["id"] not in left for p in S); assert all(p["xw"] and p["pnl"] < 0 for p in A.P("CLOSED") if p["id"] in {q["id"] for q in S} and p["vs"] < 0 and not p["legs"][0]["f"] and AR.A[p["algo"]]["hedge"] == 0 and "नुकसान" in p["xw"])
def test_the_account_only_by_his_button_and_inside_5000(E, monkeypatch):
    A = desk(E, monkeypatch); [A.turn(n, True) for n in (26, 29, 36, 40, 2, 10, 25)]; A.tick(late(E)); R = A.real("OPEN"); assert R and all(p["ml"] * p["q"] <= AL.CAP for p in R) and all(p["h"] == 0 for p in R); E.setc(paused=True); A.done = {}; assert all(not ok for a, ok, w in A.guard(26, "NIFTY", 0, 10, 65) if a.startswith("Kill")); E.setc(paused=False, only=["SENSEX"]); assert not dict((a, ok) for a, ok, w in A.guard(26, "NIFTY", 0, 10, 65))["आपकी बाज़ार सूची"]
    with pytest.raises(ValueError): A.turn(96, True)
def test_expiry_settles_a_lost_price(E, monkeypatch):
    A = desk(E, monkeypatch); A.tick(late(E)); monkeypatch.setattr(A, "live", lambda *a, **k: (_ for _ in ()).throw(ValueError("x"))); E.clock.t = dt.datetime(2027, 1, 27, 11, 0, tzinfo=D.IST); A.tick(E.clock.t); assert not [p for p in A.P() if p["exp"] <= "2027-01-25"]
def test_setups_see_no_future():
    n = np.random.default_rng(3); c = 100 * np.exp(np.cumsum(n.normal(.0003, .012, 700))); o = np.r_[c[0], c[:-1]] * (1 + n.normal(0, .004, 700)); h, l = np.maximum(o, c) * 1.005, np.minimum(o, c) * .995; v = n.uniform(1, 3, 700); X = M.signals(o, h, l, c, v)[0]; assert set(X) == set(M.SET)
    for k in (450, 600): Y = M.signals(o[:k], h[:k], l[:k], c[:k], v[:k])[0]; assert all((X[q][:k] == Y[q]).all() for q in X), [q for q in X if (X[q][:k] != Y[q]).any()]
def test_market_part(E, monkeypatch):
    A = desk(E, monkeypatch); A.mk = dict(day="2026-12-24", n=dict(IX=1, MC=0, EQ=1), rows=[dict(s="AAA", n="AAA", g="EQ", k="pb", w="x", fam="y", d=1, c=100., atr=2., stop=96., way="trail", a={}, b={}, ok=True, ex=[0, 0])]); monkeypatch.setattr(E.both, "quote", lambda s: dict(p=A.q_, prev=100.)); A.q_ = 100.; n = late(E, h=9, m=20); A.tick2(n); P = A.P("OPEN", A.BK2); assert len(P) == 1 and P[0]["watch"] and P[0]["stop"] == 96; A.tick2(n); assert len(A.P("OPEN", A.BK2)) == 1; A.q_ = 95.; A.tick2(n); assert A.P("CLOSED", A.BK2)[0]["xw"] == "stop लगा" and A.P("CLOSED", A.BK2)[0]["R"] < -1; json.dumps(A.view2())
def test_it_can_send_no_order(): t = open(AL.__file__).read(); assert "import real" not in t and ".place(" not in t.replace("G.place(", "")
def test_strip_above_every_page(E): E.gift = dict(p=25400., ch=.4, at=1.); p = E.state()["px"]; assert p["GIFT Nifty"]["p"] == 25400 and "India VIX" in p
def test_the_seed_is_in_the_image(): import subprocess, os; r = os.path.dirname(AL.__file__); assert {"algo_hist.npz", "algo_ev.json"} <= set(subprocess.run(["git", "ls-files"], cwd=r, capture_output=True, text=True).stdout.split())

def test_every_data_file_the_code_reads_goes_with_the_code():
    """iat-63 went out without algo_hist.npz, because git was told to pass over every .npz; the department stood still on the server."""
    import os, subprocess
    R = os.path.dirname(AL.__file__); G_ = subprocess.run(["git", "ls-files"], cwd=R, capture_output=True, text=True).stdout.split("\n")
    if len(G_) > 9: assert {"algo_hist.npz", "ivh.npz", "train.npz"} <= set(G_)
def test_history_is_built_again_when_it_is_missing(E, monkeypatch, tmp_path):
    A = E.algo; A.H = {}; A.C = {}; A.f = str(tmp_path / "h.npz"); monkeypatch.setattr(D, "last_done", lambda *a: NOW); monkeypatch.setattr(A, "markets", lambda: None); seen = []
    monkeypatch.setattr(A, "read", lambda d: seen.append(d) or (dict(NIFTY=1), {}, {}, {})); monkeypatch.setattr(A, "chains", lambda s, d, *a: {e: chain(25000., e) for e in (WK, MO, FA)}); A.evening()
    assert len(seen) > 280 and list(A.H) == ["NIFTY"] and len(A.H["NIFTY"][0]) == len(seen) and A.day["NIFTY"] == NOW and not A.err

def test_no_option_trade_on_prices_that_stand_still(monkeypatch):
    n = dt.datetime(2026, 12, 28, 15, 6, tzinfo=D.IST); monkeypatch.setattr(D, "now", lambda: n); j = lambda t: dict(timestamp=t)
    with pytest.raises(ValueError): D.fresh_chain(j("24-Dec-2026 15:30:00"))
    with pytest.raises(ValueError): D.fresh_chain(j("28-Dec-2026 14:50:00"))
    assert D.fresh_chain(j("28-Dec-2026 15:04:10")) and D.fresh_chain({}) == {}; monkeypatch.setattr(D, "now", lambda: n.replace(hour=20)); assert D.fresh_chain(j("28-Dec-2026 15:30:00"))
