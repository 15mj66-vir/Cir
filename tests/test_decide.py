import datetime as dt, json, os, sys, types, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(__file__))
import decide as Z, index50 as X, data as D
from test_index50 import Store, Clock, sessions
def day(up, end=250):
    """An hour and a half beyond yesterday, a strong candle out of the box, the move, then a standstill."""
    S = sessions(); y = S[-2]; mid, rg = (y.max() + y.min()) / 2, y.max() - y.min(); s = 1 if up else -1; t = np.full(375, mid + 1.2 * rg * s); t[:120] += 1.5 * np.sin(np.arange(120)); t[120:end] += s * 2.5 * np.arange(1, end - 119); t[end:] = t[end - 1]; S[-1] = t
    if up: S[-2] = S[-2] - 0; S[-1, 0] = S[-2, -1] + 1          # opens where yesterday closed, so a CALL is still allowed
    return S
def team(monkeypatch, S, strad=.8, kind=Z.Decide):
    s = Store(); E = types.SimpleNamespace(s=s, err={}, note=lambda a, b: None, dh=types.SimpleNamespace(lot=lambda a, b: None), room=None, emergency=lambda: None, halted=lambda: None); e = dt.date(2026, 12, 29); c = Clock(0); I = types.SimpleNamespace(S={}, at={}, history=lambda a, d: X.bars(S[:-1])); E.i50 = I
    monkeypatch.setattr(D, "nse_open", lambda n=None: True); monkeypatch.setattr(D, "now", lambda: c.n)
    def chain(a, n, age=10):
        if a != "NIFTY": return None
        u = float(S[-1][max(len(I.S["NIFTY"]) - 1, 0)]); q = {}
        for K in range(int(u // 50) * 50 - 1000, int(u // 50) * 50 + 1050, 50):
            for cp in (1, -1): p = max(0, (u - K) * cp) + strad / 200 * u * np.exp(-abs(u - K) / 300); q[(float(K), cp)] = dict(p=p, bid=round(p - .1, 2), ask=round(p + .1, 2), v=1, oi=1, iv=12)
        return u, q, e, time.time()
    I.chain = chain; T = kind(E)
    def go(a, b):
        for m in range(a, b): c.n = Clock(m).n; I.S["NIFTY"] = S[-1][:m].copy(); I.at["NIFTY"] = m - 1; T.tick(c.n)
    return E, T, go
def test_put_and_call_enter_on_the_next_candle_and_leave_when_tired(monkeypatch):
    for up in (False, True):
        S = day(up); E, T, go = team(monkeypatch, S); go(100, 136); assert not T.P()          # the decision candle closes at 135; nothing before the next one passes it
        go(136, 150); p = T.P(); assert len(p) == 1, T.look; p = p[0]; assert p["side"] == (1 if up else -1) and p["b"] == 8 and (p["S"] - p["stop"]) * p["side"] > 0 and p["r0"] <= 3100 and p["label"].endswith("CALL" if up else "PUT")
        go(150, 330); q = T.P("CLOSED")[0]; assert q["xw"].startswith("मोमेंटम ख़त्म") and q["pnl"] > 0 and q["tired"] == 3 and not E.err; v = T.view(); assert v["nc"] == 1 and v["win"] == 100 and json.dumps(v)
def test_no_trade_when_dear_near_or_switched_off(monkeypatch):
    E, T, go = team(monkeypatch, day(False), 1.4); go(100, 150); assert not T.P() and "महँगा" in T.look["NIFTY"]
    S = day(False); S[-1] = S[-1] - S[-1][0] + (S[-2].max() + S[-2].min()) / 2; E, T, go = team(monkeypatch, S); go(100, 145); assert not T.P()
    E, T, go = team(monkeypatch, day(False)); E.s.set("dec_off", True); go(100, 150); assert not T.P()
def test_stop_owner_close_and_day_end(monkeypatch):
    S = day(False, 141); S[-1][141:] = S[-1][140] + 4 * np.arange(1, 235); E, T, go = team(monkeypatch, S); go(100, 170); assert T.P("CLOSED")[0]["xw"] == "stop लगा" and T.P("CLOSED")[0]["pnl"] < 0
    E, T, go = team(monkeypatch, day(False)); go(100, 150); T.close(); go(150, 151); assert T.P("CLOSED")[0]["xw"] == "आपने बंद किया"
    S = day(False, 375); E, T, go = team(monkeypatch, S); go(100, 362); assert "3:15" in T.P("CLOSED")[0]["xw"]
def test_nothing_reads_ahead():
    for seed in range(3):
        a = Z.merge(X.bars(sessions(seed=seed))); k = Z.Day(*a)
        for b in (6, 12, 18):
            z = [q.copy() for q in a]
            for q in z: q[-1, b + 1:] = np.nan
            j = Z.Day(*z); assert j.b == b and [j.decision(i) for i in range(2, b + 1)] == [k.decision(i) for i in range(2, b + 1)] and j.stop(b, 1) == k.stop(b, 1) and j.tired(b, 1) == k.tired(b, 1)
def test_fast_enters_at_the_close_trails_and_keeps_its_own_account(monkeypatch):
    for up in (False, True):
        S = day(up, 200); S[-1][200:] = S[-1][199] + (-3 if up else 3) * np.arange(1, 176); E, T, go = team(monkeypatch, S, kind=Z.Fast); go(100, 124); assert not T.P(); go(124, 132); p = T.P(); assert len(p) == 1, T.look; p = p[0]; first = p["stop"]; assert p["r0"] <= 5100 and p["side"] == (1 if up else -1) and p["book"] == "DEC5"
        go(132, 195); assert (T.P()[0]["stop"] - first) * p["side"] > 0; go(195, 300); q = T.P("CLOSED")[0]; assert q["xw"] == "stop लगा" and q["pnl"] > 0 and not E.err and json.dumps(T.view()); assert not E.s.pos("DEC", "OPEN") + E.s.pos("DEC", "CLOSED")
def test_fast_cuts_a_loss_beyond_the_plan(monkeypatch):
    E, T, go = team(monkeypatch, day(False), kind=Z.Fast); assert T.lost(dict(e=100., px=80., per=15.)) and not T.lost(dict(e=100., px=90., per=15.))
def test_the_decision_candle_is_five_minutes_only(tmp_path, monkeypatch):
    """The owner, 28 Dec 03:00: 5 minutes, not 15."""
    import engine; e = engine.Engine(str(tmp_path), live=False); e.s.set("dec_off", False); assert e.dec.off() and not e.dec5.off() and e.dec5.TF == 5
    E, T, go = team(monkeypatch, day(False)); T.old = True; go(100, 150); assert not T.P() and T.look["NIFTY"] == "नए सौदे आपने बंद किए हैं"
