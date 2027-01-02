import datetime as dt, json, os, sys, types
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import index50 as X, data as D
def sessions(n=30, seed=1):
    r = np.random.default_rng(seed); s = 24000 + np.cumsum(r.normal(0, 4, (n, 375)).ravel()).reshape(n, 375); return s
def falling():
    """A quiet month, then a day that rests for an hour and a half below yesterday and breaks down."""
    S = sessions(); y = S[-2]; mid, rg = (y.max() + y.min()) / 2, y.max() - y.min(); t = np.full(375, mid - 1.05 * rg); t[:90] += .8 * (-1) ** np.arange(90); t[90:] -= 3. * np.arange(1, 286); S[-1] = t; return S
TH = X.EV["th"]["NIFTY"]
def test_a_signal_never_reads_what_comes_later():
    for seed in range(4):
        o, h, l, c = X.bars(sessions(seed=seed)); A = X.fire(X.Book(o, h, l, c), TH)
        for b in (12, 30, 50):
            z = [q.copy() for q in (o, h, l, c)]
            for q in z: q[-1, b + 1:] = np.nan
            assert [r[:5] for r in X.fire(X.Book(*z), TH)] == [r[:5] for r in A if r[0] <= b]
def test_the_rule_needs_all_of_its_parts():
    k = X.Book(*X.bars(falling())); f = [r for r in X.fire(k, TH) if r[1] < 0 and r[0] >= 18 and r[4] / r[5] > 2]; assert f
    b, s, w, stop, dist, a = f[0]; x = k.c[k.d, b]; assert X.passes(k, x, s, dist, a, .8) is None and "महँगा" in X.passes(k, x, s, dist, a, 1.4) and "premium" in X.passes(k, x, s, dist, a, None)
    assert "दायरे" in X.passes(k, (k.PH + k.PL) / 2, s, dist, a, .8) and X.passes(k, x, s, a, a, .8) is None and X.RULE["most"] == 3          # a near stop no longer stops a trade: the owner, 2 Jan 2027
def test_size_keeps_the_plan():
    for e, d in ((150, 50), (300, 180), (40, 200)):
        N, per = X.size(e, d, 65); assert N * (per * 65 + X.FEE / 3) <= X.RULE["plan"] and per > min(.65 * d, e)
    assert X.size(400, 400, 65)[0] == 0
class Clock:
    def __init__(self, m): self.n = dt.datetime(2026, 12, 28, 9, 15, tzinfo=D.IST) + dt.timedelta(minutes=m)
class Store(dict):
    def __init__(self): super().__init__(); self.p = []; self.words = []
    def set(self, k, v): self[k] = v
    def log(self, k, t): self.words.append(t)
    def pos(self, b, st): return [dict(p) for p in self.p if p["book"] == b and p["status"] == st]
    def addpos(self, p, b, st): self.p.append(dict(json.loads(json.dumps(p)), book=b, status=st, id=len(self.p) + 1))
    def put(self, p): i = p["id"] - 1; self.p[i] = {**self.p[i], **p}
def engine(monkeypatch, S, strad=.8, wide=40):
    s = Store(); E = types.SimpleNamespace(s=s, err={}, dn=types.SimpleNamespace(on=lambda: False), O=None, dh=types.SimpleNamespace(lot=lambda a, b: None), room=None, emergency=lambda: None, halted=lambda: None); I = X.Index50(E); e = dt.date(2026, 12, 29); now = Clock(0)
    import council; monkeypatch.setattr(council, "held", lambda E: []); monkeypatch.setattr(D, "nse_open", lambda n=None: True); monkeypatch.setattr(D, "now", lambda: now.n)
    I.history = lambda a, d: X.bars(S[:-1])
    def minutes(a, n): m = int((n.hour * 60 + n.minute) - 555); I.at[a] = m - 1; return S[-1][:m].copy() if m else None
    def chain(a, n, age=10):
        m = int(n.hour * 60 + n.minute - 555); u = float(S[-1][m - 1]); st = X.IDX[a]["step"]; C = {}
        for K in range(int(u // st) * st - wide * st, int(u // st) * st + (wide + 1) * st, st):
            for cp in (1, -1): v = max(0, (u - K) * cp) + strad / 200 * u * np.exp(-abs(u - K) / (3 * st)); C[float(K), cp] = dict(p=v, bid=v - .1, ask=v + .1, oi=1e5 + K % 7, v=1e4, iv=12)
        I.ch[a] = (u, C, e, __import__("time").time()); return I.ch[a]
    I.minutes, I.chain = minutes, chain; return I, now
def test_a_put_is_bought_trailed_and_closed_before_the_evening(monkeypatch):
    S = falling(); I, now = engine(monkeypatch, S); seen = []
    for m in range(5, 375):
        now.n = Clock(m).n; I.tick(now.n)
        if I.P(): seen.append(I.P()[0]["stop"])
        assert len([p for p in I.P() if p["sym"] == "NIFTY"]) <= 1
    A = [p for p in I.s.p if p["sym"] == "NIFTY"]; assert A and all(p["side"] < 0 and p["status"] == "CLOSED" for p in A) and A[0]["r0"] <= X.RULE["plan"] * 1.02
    assert I.s.p[0]["pnl"] > 0 and I.s.p[0]["xw"].startswith("3:15") and seen == sorted(seen, reverse=True)          # the stop of a PUT only comes down
    assert len(I.s.p[0]["talk"]) >= 12 and len(A) <= 2; v = I.view(); json.dumps(v, default=float); assert v["nc"] == len(I.s.p)
def test_the_loss_ends_at_the_plan_when_the_market_turns(monkeypatch):
    S = falling(); I, now = engine(monkeypatch, S); m = 5
    while not I.P() and m < 300: now.n = Clock(m).n; I.tick(now.n); m += 1
    assert I.P(); S[-1][m - 1:] = S[-1][m - 2] + 4. * np.arange(1, 376 - m + 1)
    while I.P() and m < 375: now.n = Clock(m).n; I.tick(now.n); m += 1
    assert all(p["status"] == "CLOSED" and -5000 < p["pnl"] < 0 for p in I.s.p if p["at"]) and len(I.s.p) <= 2
def test_nothing_is_bought_when_dear_off_old_or_without_a_chain(monkeypatch):
    def day(I, now): [(setattr(now, "n", Clock(m).n), I.tick(now.n)) for m in range(5, 300)]; return I.s.p
    I, now = engine(monkeypatch, falling(), strad=1.6); assert not day(I, now)
    I, now = engine(monkeypatch, falling()); I.s.set("idx50_off", True); assert not day(I, now)
    I, now = engine(monkeypatch, falling()); f = I.minutes; I.minutes = lambda a, n: (f(a, n), I.at.__setitem__(a, I.at[a] - 9))[0]; assert not day(I, now)
    I, now = engine(monkeypatch, falling()); I.chain = lambda *a: (_ for _ in ()).throw(ValueError("x")); assert not day(I, now) and "Dhan" in I.look["SENSEX"]
def test_a_colleague_on_the_other_side_stops_it(monkeypatch):
    I, now = engine(monkeypatch, falling()); import council; monkeypatch.setattr(council, "held", lambda E: [("हेज", "NIFTY", 1), ("हेज", "SENSEX", 1)])
    for m in range(5, 300): now.n = Clock(m).n; I.tick(now.n)
    assert not I.s.p
def test_a_price_that_stops_coming_does_not_forget_the_stop(monkeypatch):
    S = falling(); I, now = engine(monkeypatch, S); m = 5
    while not I.P(): now.n = Clock(m).n; I.tick(now.n); m += 1
    good = I.chain; S[-1][m - 1:] = S[-1][m - 2] + 400; I.chain = lambda *a, **k: (_ for _ in ()).throw(ValueError("x"))
    for m in range(m, m + 3): now.n = Clock(m).n; I.tick(now.n)
    assert I.P() and all(p.get("hit") for p in I.P()); I.chain = good; now.n = Clock(m + 1).n; I.tick(now.n); assert I.s.p[0]["status"] == "CLOSED"
def test_he_is_told_and_his_word_closes_it(monkeypatch):
    I, now = engine(monkeypatch, falling()); N = []; I.E.note = lambda a, b: N.append(a); m = 5
    while not I.P(): now.n = Clock(m).n; I.tick(now.n); m += 1
    assert "ख़रीदा" in N[0]; r = I.hear("निफ्टी इंजन का हाल क्या है"); assert "खुला है" in r["say"] and I.P() and not I.off()
    assert I.hear("इंजन के नए सौदे बंद करो")["say"].startswith("NIFTY") and I.off() and not I.P()[0].get("flag"); I.hear("इंजन चालू करो"); assert not I.off()
    n = len(I.P()); I.hear("इंजन का सौदा बेच दो"); I.s.set("idx50_off", True); now.n = Clock(m).n; I.tick(now.n); assert not I.P() and all(p["xw"] == "आपने बंद किया" for p in I.s.p) and sum("बेचा" in x for x in N) == n
    I.E.note = lambda a, b: 1 / 0; I.tell("a", "b")
def test_nothing_is_carried_overnight_without_a_price(monkeypatch):
    I, now = engine(monkeypatch, falling(), wide=8)
    for m in range(5, 375): now.n = Clock(m).n; I.tick(now.n)
    assert I.s.p and not I.P() and any("index से" in p["xw"] for p in I.s.p)
def test_it_can_send_no_order(): t = open(X.__file__).read(); assert "real" not in t.replace("real one-minute", "").replace("real minute", "") and ".place" not in t
def test_files_are_in_git():
    import subprocess; h = os.path.dirname(X.__file__); r = subprocess.run(["git", "ls-files"], cwd=h, capture_output=True, text=True)
    if r.returncode: pytest.skip("not a git folder")
    assert {"index50.py", "index50.json", "omom_ev.json", "web/idx50.js"} <= set(r.stdout.split())
from test_iat import E          # noqa: the whole engine, to hear the words as the microphone gives them
def test_the_microphone_reaches_the_engine(E):
    from voice import norm
    V = E.voice; assert "रोक दिए" in V.hear(norm("निफ्टी वाले इंजन के नए सौदे रोक दो"))["say"] and E.i50.off() and "चालू" in V.hear(norm("इंजन चालू करो"))["say"] and not E.i50.off()
    assert "खुला नहीं" in V.hear(norm("इंजन का हाल बताओ"))["say"]
def test_every_trade_has_a_chart(monkeypatch):
    I, now = engine(monkeypatch, falling()); L = I.trades(); assert len(L) == X.EV["acc"]["n"] and sum(t[5] for t in L) == pytest.approx(X.EV["acc"]["total"], abs=400)
    for j in (0, len(L) // 2, len(L) - 1): t = I.trades(j); assert len(t["c"]) == 75 and t["a"] < t["z"] and (t["stop"][0][1] - t["x0"]) * t["sd"] < 0 and all((b[1] - a[1]) * t["sd"] >= 0 for a, b in zip(t["stop"], t["stop"][1:]))
    with pytest.raises(ValueError): I.trades(len(L))
    for m in range(5, 375): now.n = Clock(m).n; I.tick(now.n)
    t = I.trades(live=1); json.dumps(t, default=float); assert t["z"] > t["a"] and len(t["c"]) >= 70 and len(t["stop"]) > 3
