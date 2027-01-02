import datetime as dt, json, os, sys
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import hunter as H, index50 as X, arena as AR
from test_index50 import sessions
from test_decide import team, day
def crew(monkeypatch, S, strad=.6, patient=False):
    monkeypatch.setattr(H, "PATIENT", patient)
    E, T, go = team(monkeypatch, S, strad, H.Hunter); I = E.i50; I.book = lambda s, n, M: (lambda t: X.Book(*(np.concatenate([a, b]) for a, b in zip(X.bars(S[:-1]), X.bars(t[None])))))(np.r_[M[:len(M) // 5 * 5], np.full(375 - len(M) // 5 * 5, np.nan)]); return E, T, go
def near(up, end=375):
    """A quiet morning in the middle of yesterday's range, a spring, then the move: the older engines refuse this place."""
    S = sessions(); y = S[-2]; mid = (y.max() + y.min()) / 2; s = 1 if up else -1; t = mid + 2 * np.sin(np.arange(375) / 3); t[120:end] = mid + s * 3. * np.arange(1, end - 119); t[end:] = t[end - 1]; S[-1] = t; return S
def test_a_move_inside_yesterdays_range_is_traded_both_ways(monkeypatch):
    for up in (False, True):
        E, T, go = crew(monkeypatch, near(up)); go(60, 140); p = T.P(); assert len(p) == 1, (T.look, T.view()["seen"]); p = p[0]; assert p["side"] == (1 if up else -1) and p["book"] == "HUNT" and p["r0"] <= 5100 and p["lv"][0] in (0, 1) and abs(p["K"] - p["S"]) <= 25
        go(140, 362); q = T.P("CLOSED"); assert len(q) == 1 and "3:15" in q[0]["xw"] and q[0]["pnl"] > 5000 and not E.err          # the gain was never cut
        assert json.dumps(q[0])
        v = T.view(); assert json.dumps(v) and v["seen"] and v["by"][0][1] == 1
def test_a_loss_is_cut_before_the_plan_is_reached(monkeypatch):
    S = near(True, 128); S[-1][128:] = S[-1][127] - 1.2 * np.arange(1, 248); E, T, go = crew(monkeypatch, S); go(60, 300); q = [p for p in T.P("CLOSED") if p["side"] > 0]; assert q and q[0]["pnl"] < 0 and q[0]["pnl"] > -1.1 * q[0]["r0"]
    assert T.lost(dict(e=100., px=84., q=200)) and not T.lost(dict(e=100., px=86., q=200)) and not T.lost(dict(e=100., px=180., q=200))
def test_dear_premium_switch_and_kill(monkeypatch):
    E, T, go = crew(monkeypatch, near(True), 1.2); go(60, 140); assert not T.P() and any("महँगा" in str(r[5]) for r in T.view()["seen"])
    E, T, go = crew(monkeypatch, near(True)); E.s.set("hunt_off", True); go(60, 140); assert not T.P() and T.view()["seen"]
    E, T, go = crew(monkeypatch, near(True)); E.halted = lambda: "Kill Switch"; go(60, 140); assert not T.P()
def test_nothing_reads_ahead():
    kinds = set()
    for seed in range(4):
        S = sessions(seed=seed); o, h, l, c = X.bars(S); full = H.setups(X.Book(o, h, l, c), H.TH["NIFTY"]); kinds |= {r[1] for r in full}
        for b in (8, 20, 40, 60):
            z = [q.copy() for q in (o, h, l, c)]
            for q in z: q[-1, b + 1:] = np.nan
            assert H.setups(X.Book(*z), H.TH["NIFTY"]) == [r for r in full if r[0] <= b]
    assert kinds == {0, 1, 2, 3, 4}
def test_it_is_part_of_the_app(tmp_path):
    import engine, council; e = engine.Engine(str(tmp_path), live=False); assert not e.hunt.off() and "HUNT" in council.TEAM and "hunt" in council.LOOPS and json.dumps(e.hunt.view()) and e.hunt.lost(dict(e=100., px=84., q=200)) and X.RULE["cut"] == .75 and AR.EARLY == .75
def test_a_very_good_setup_is_taken_at_any_premium(monkeypatch):
    def far(up):
        S = near(up); s = 1 if up else -1; y = S[-2]; S[-1] += s * 1.6 * (y.max() - y.min()); return S
    for up in (False, True):
        E, T, go = crew(monkeypatch, far(up), 1.4); monkeypatch.setattr(X, "quiet", lambda k, d: (0., 0.)); go(60, 140); p = T.P(); assert len(p) == 1 and p[0]["dear"] and p[0]["lv"][0] in (0, 1), T.look
    E, T, go = crew(monkeypatch, far(True), 1.4); monkeypatch.setattr(X, "quiet", lambda k, d: (.5, 0.)); go(60, 140); assert not T.P()          # a CALL after a wild opening
    E, T, go = crew(monkeypatch, near(True), 1.4); monkeypatch.setattr(X, "quiet", lambda k, d: (0., 0.)); go(60, 140); assert not T.P()          # an ordinary place
def test_the_patient_hunter_leaves_ordinary_setups_and_takes_the_very_good(monkeypatch):
    monkeypatch.setattr(X, "quiet", lambda k, d: (0., 0.))
    for up in (False, True):
        E, T, go = crew(monkeypatch, near(up), patient=True); go(60, 140); assert not T.P() and any(H.PLAIN in str(r[5]) for r in T.view()["seen"])
        S = near(up); s = 1 if up else -1; y = S[-2]; S[-1] += s * 1.6 * (y.max() - y.min()); E, T, go = crew(monkeypatch, S, patient=True); go(60, 140); assert len(T.P()) == 1 and T.P()[0]["r0"] <= 5100
    import importlib; assert "PATIENT = True" in open(H.__file__).read()
def test_a_healthy_pullback_stays_and_a_broken_structure_goes():
    T = H.Hunter.__new__(H.Hunter)
    for d in (1, -1):
        leg = lambda a, b, n: np.linspace(a, b, n + 1)[1:]
        up = np.r_[np.full(30, 100.), leg(100, 130, 30), leg(130, 115, 20), leg(115, 145, 30), leg(145, 132, 20), leg(132, 160, 30)]; S = 1000 + d * up; p = dict(side=d, S=float(S[34]), top=float(S[34]), a=5., stop=1000 + d * 95., m=35, b=6)
        T.follow(p, S, None); assert not p.get("hit") and abs((p["stop"] - 1000) * d - 131.5) < 2          # two pullbacks passed, the stop waits behind the second
        S2 = np.r_[S, 1000 + d * leg(160, 125, 20)]; p["m"] = len(S); T.follow(p, S2, None); assert p["hit"] and "structure" in p["hw"]
def test_the_stop_follows_the_trend_and_never_steps_back():
    T = H.Hunter.__new__(H.Hunter); r = np.random.default_rng(3)
    for d in (1, -1):
        for _ in range(20):
            S = 1000 + d * np.cumsum(r.normal(.15, 2, 300)); p = dict(side=d, S=float(S[49]), top=float(S[49]), a=5., stop=float(S[49]) - d * 15, m=50, b=9); last = p["stop"]
            for m in range(50, 300):
                T.follow(p, S[:m + 1], None); p["m"] = m + 1; assert (p["stop"] - last) * d >= 0; last = p["stop"]
                if p.get("hit"): break
