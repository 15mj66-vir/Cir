"""26 Dec 2026 audit: tools joined to agents, one trade's 5,000 limit, rupee prices, the 20% list, names after a restart."""
import time, types
import numpy as np
from test_iat import E, Clock, arena, aq
from test_ten import load, put, breakout
import arena as AR, data as D, panel as P, lists as L, both as BO
def tools(E, v, n=6): E.ic.R = {f"t{i}": dict(st="ok", v=v, at=time.time()) for i in range(n)}
def test_tools_only_shrink(E):
    A = arena(E); aq(A, 100.); q = {}
    for v in (0., .8, -.8): tools(E, v); E._pn = None; assert A.buy("momentum", "EQ", "AAA", "AAA", 100., 95., 2., "t", A.books()) is None; p = A.P()[0]; q[v] = p["q"]; assert p["tl"]["d"] == v; p["status"] = "X"; E.s.put(p)
    assert q[.8] == q[0.] and abs(q[-.8] / q[0.] - .5) < .02
def test_silent_or_old_tools_change_nothing(E): tools(E, -.9, 3); assert P.vote(E) is None; tools(E, -.9); [r.update(at=0) for r in E.ic.R.values()]; assert P.vote(E) is None and P.size(None, 1) == 1
def test_a_tool_that_is_right_counts_for_more():
    mk = lambda g, a, b, d=1: dict(mkt="EQ", side=d, pnl=g, tl=dict(d=0, v=dict(a=a, b=b))); s = types.SimpleNamespace(pos=lambda b, st: [mk(10, .5, -.5)] * 20 + [mk(-10, -.5, .5)] * 20 + [mk(10, -.5, .5, -1)] * 5 if b == "ARENA" else []); r = P.record(s); assert r["a"] == [45, 45] and r["b"] == [0, 45] and P.weight(r["a"]) > 1.5 and P.weight(r["b"]) == .25 and P.weight(None) == 1
def test_no_agent_plans_more_than_5000(E):
    A = arena(E); aq(A, 100.)
    for k in A.R: A.buy(k, "EQ", "AAA", "AAA", 100., 95., 2., "t", A.books())
    assert A.P() and all(p["r0"] <= 5000 and p["q"] * (p["e"] - p["stop"]) + p["q"] * p["e"] * .0036 <= 5001 for p in A.P()); v = A.view()["open"][0]; assert v["ml"] <= 5000 and v["be"] > v["e"] and v["low"] <= 0 and v["mg"] is None
def test_old_commodity_price_is_still_in_rupees():
    Q = D.Quotes(); n = time.time(); Q.c = {"GC=F": dict(p=4000., prev=3900., at=n - 9e4, hi=1, lo=1), "INR=X": dict(p=90., at=n - 9.5e4)}; q, bad = Q.get("COM", "GC=F", 1500); assert q["p"] > 100000 and "डॉलर" in bad; Q.c["INR=X"]["at"] = n; q, bad = Q.get("COM", "GC=F", 1500); assert q["p"] > 100000 and bad == "भाव पुराना है"
def test_company_sieve():
    b = dict(np3=.2, roe=.2, de=.3, ocf=.9, qn=.1, loss=0); S = L.Lists.sound; assert S(b, 0) and not S({**b, "de": 3}, 0) and S({**b, "de": 9, "ocf": -1}, 1) and not S({**b, "loss": 1}, 1) and not S({**b, "np3": None}, 0) and not S(None, 1)
def test_strong_list_is_calm_and_near_the_high():
    g = np.random.default_rng(3); F = {}
    for i in range(80):
        vol = .008 if i % 2 else .03; c = 100 * np.exp(np.cumsum(g.normal(.003 if i < 40 else -.001, vol, 400))); F[f"S{i}"] = dict(c=c, h=c * 1.01, e200=D.Q.ema(c, 200), v=c)
    o = L.Lists(types.SimpleNamespace(S=dict(feats=F))); R = o.strong(); assert R and all(int(r["s"][1:]) < 40 and int(r["s"][1:]) % 2 for r in R)
def test_groups_and_weekly():
    t = np.arange(200.); C = np.array([100 * 1.01 ** t, 100 * .99 ** t, 100 + 3 * np.sin(t)]); C[0, 50] = np.nan; assert list(P.groups(C)[:2, -1]) == [1, -1] and list(P.weekly(C)[:2, -1]) == [False, True]; a = P.groups(C)[:, :150]; assert (a == P.groups(C[:, :150])).all()
def test_names_come_soon_after_a_restart(E, monkeypatch):
    B = E.both; n = [0]; monkeypatch.setattr(B, "scan", lambda *_: n.__setitem__(0, n[0] + 1)); monkeypatch.setattr(BO.D, "nse_open", lambda *a: False); monkeypatch.setattr(BO.D, "mcx_open", lambda *a: False); B.X = [dict(kind="I", no="x")] * 11; B.at = time.time(); B.tick(D.now()); assert n[0] == 1; B.X = [dict(kind="F")] * 200; B.tick(D.now()); assert n[0] == 1
def test_password_change(monkeypatch):
    import test_api as T; from fastapi.testclient import TestClient
    c = TestClient(T.app.app); assert c.post("/api/password", json=dict(old="a", new="b"), headers=T.H).status_code == 401
def test_kill_switch_does_not_wait_for_a_busy_round(E):
    import threading
    t = time.time(); done = []
    with E.lock, E.arena.lock: x = threading.Thread(target=lambda: (E.setc(paused=True), done.append(1))); x.start(); x.join(3); assert done and E.killed()
def test_his_no_is_not_overwritten(E):
    import threading
    A = arena(E); aq(A, 100.); A.buy("momentum", "EQ", "AAA", "AAA", 100., 95., 2., "t", A.books()); i = A.P()[0]["id"]
    with A.lock:
        old = A.P()[0]; x = threading.Thread(target=E.undo, args=(i,)); x.start(); time.sleep(.3); E.s.put(old)
    x.join(5); assert A.P()[0]["flag"] == "आपने नहीं कहा"
