"""Option desk: synthetic expiry day with a Black-Scholes chain."""
import datetime as dt, time, pytest
from test_iat import E  # fixture
import data as D, engine as EN, opt, risk as RK
DAY = dt.date(2026, 12, 29)
def day(d, o=25000., lo=24900., hi=25160.): return [(dt.datetime.combine(d, dt.time(9, 15), D.IST) + dt.timedelta(minutes=5 * i), o + (i % 7) * 20, hi if i == 40 else o + (i % 7) * 20 + 12, lo if i == 20 else o + (i % 7) * 20 - 12, o + ((i + 1) % 7) * 20) for i in range(75)]
def past():
    R, d = [], DAY - dt.timedelta(days=45)
    while d < DAY: R += day(d) if d.weekday() < 5 else []; d += dt.timedelta(days=1)
    return R
def today(shift=200.):
    """Rises for an hour, comes back to the day's average price and turns up on candle 14 (closed at 10:30)."""
    C = [25000 + shift + 8 * i for i in range(13)]; R = []; o = 25000 + shift - 4
    for i, c in enumerate(C): R.append((o, max(o, c) + 2, min(o, c) - 2, c)); o = c
    R.append((o, o + 1, o - 30, o - 25)); o -= 25; R.append((o, o + 14, o - 40, o + 12)); return [(dt.datetime.combine(DAY, dt.time(9, 15), D.IST) + dt.timedelta(minutes=5 * i), *x) for i, x in enumerate(R)]
class Chain:
    known = [DAY, DAY + dt.timedelta(days=7)]; S = 25304.; v = .14; dead = False; spread = .4
    def expiries(self, today=False): return self.known
    def chain(self, e, age=60):
        if self.dead: raise OSError("NSE down")
        T = opt.years(e); C = {}
        for k in range(24000, 26600, 50):
            for cp in (1, -1): p = max(.05, opt.price(self.S, k, T, self.v, cp)); C[(float(k), cp)] = dict(p=p, bid=max(.05, p - self.spread / 2), ask=p + self.spread / 2, oi=1e5, ch=0, v=1e5, iv=14.)
        return dict(C=C, S=self.S, at=D.now().timestamp(), got=D.now().timestamp())
@pytest.fixture
def O(E, monkeypatch):
    E.O = Chain(); E.day = today(); monkeypatch.setattr(D, "candles", lambda: past() + E.day); monkeypatch.setattr(time, "time", lambda: E.clock.t.timestamp()); at(E, 10, 31); return E
def at(e, h, m, s=5): e.clock.t = dt.datetime.combine(DAY, dt.time(h, m, s), D.IST); t = e.clock.t.timestamp(); e.Q.c["^INDIAVIX"] = dict(p=14., at=t, prev=14., got=t); e.Q.c["^NSEI"] = dict(p=e.O.S, at=t, prev=25000., got=t)
def go(e): e.opt.tick(D.now()); return e.s.pos("OPT", "OPEN")
def test_entry_is_always_hedged_and_loss_is_known(O):
    p, = go(O); q, h = p["legs"]; assert q[0] == 1 and h[0] == -1 and q[1] == h[1] == 1 and h[2] - q[2] == opt.WING and p["full"] < RK.limits()["day"] and p["risk"] <= 1000
    assert len(O.s.q("SELECT * FROM orders WHERE pid=?", p["id"])) == 2 and p["px"][0] > p["px"][1]
def test_only_one_trade_a_day(O): p, = go(O); O.opt.shut(p, [10., 5.], "x"); assert not go(O)
def test_loss_at_the_stop_stays_within_1000_rupees(O):
    p, = go(O); O.O.S -= 8; at(O, 10, 32)
    while go(O): O.O.S -= 2
    c = O.s.pos("OPT", "CLOSED")[0]; assert -1000 < c["pnl"] <= -opt.STOP and c["xw"] == "तय नुकसान पर बाहर"; assert abs(O.account()["eq"] - 2e6 - c["pnl"]) < 1
def test_worst_gap_never_exceeds_the_hedge(O): p, = go(O); O.O.S = 24000.; at(O, 10, 33); go(O); c = O.s.pos("OPT", "CLOSED")[0]; assert -c["pnl"] <= c["full"] + 60
def test_no_trade_without_50_points(O):
    O.day = today(-190.); O.O.S = 24914.   # yesterday's high and low are close: no room
    cx, b, rem = (O.opt.candles(), O.opt.today())[1]; c = b[-1][3]; assert O.opt.gate(1, dict(ph=c + 45, pl=c - 500), b, 200)["ok"] is False and O.opt.gate(1, dict(ph=c + 35, pl=0), b, 200)["least"] is False and O.opt.gate(1, dict(ph=c + 300, pl=0), b, 45)["ok"] is False and O.opt.gate(1, dict(ph=c + 60, pl=0), b, 200)["ok"] is True
def test_gate_blocks_the_entry(O, monkeypatch): monkeypatch.setattr(O.opt, "gate", lambda *a: dict(exp=45, usual=45, room=None, ok=False, least=True)); assert not go(O)
def test_no_trade_on_a_normal_day(O): O.O.known = [DAY + dt.timedelta(days=7)]; assert not go(O)
def test_late_signal_is_not_chased(O): at(O, 11, 20); O.day = O.day + [(O.day[-1][0] + dt.timedelta(minutes=5 * i), 25310., 25312., 25308., 25311.) for i in range(1, 9)]; assert not go(O)
def test_kill_switch_and_day_limit_block(O, monkeypatch):
    O.setc(paused=True); assert not go(O) and "Kill" in O.s.get("dec")[0]["why"]; O.setc(paused=False); a = O.account(); monkeypatch.setattr(O, "account", lambda: {**a, "day": -4000.}); assert not go(O) and "सीमा" in O.s.get("dec")[0]["why"]
def test_emergency_closes(O): go(O); O.setc(emergency=True, paused=True); at(O, 10, 40); assert not go(O) and O.s.pos("OPT", "CLOSED")
def test_square_off_before_close(O): go(O); O.O.S += 60; at(O, 15, 14, 30); assert not go(O) and O.s.pos("OPT", "CLOSED")[0]["xw"] == "दिन पूरा"
def test_wide_quotes_are_refused(O): O.O.spread = 12.; assert not go(O) and "Bid-Ask" in O.s.get("dec")[0]["why"]
def test_stop_works_when_the_chain_is_down(O): go(O); O.O.dead = True; O.O.S = 25200.; at(O, 10, 36); go(O); c = O.s.pos("OPT", "CLOSED"); assert c and c[0]["est"] and c[0]["pnl"] < 0
def test_restart_keeps_the_trade(O, tmp_path): p, = go(O); e = EN.Engine(O.s.path if hasattr(O.s, "path") else str(tmp_path), live=False); assert e.s.pos("OPT", "OPEN")[0]["legs"] == [list(x) for x in p["legs"]]
def test_greeks_match_finite_differences():
    S, K, T, v = 25000., 25100., 5 / 365, .13
    for cp in (1, -1):
        g = opt.greeks(S, K, T, v, cp); f = lambda s=S, t=T, w=v, r=.06: opt.price(s, K, t, w, cp, r); assert abs(g["delta"] - (f(S + 1) - f(S - 1)) / 2) < 1e-4 and abs(g["gamma"] - (f(S + 5) - 2 * f() + f(S - 5)) / 25) < 1e-5 and abs(g["vega"] - (f(w=v + .005) - f(w=v - .005))) < 1e-2 and abs(g["theta"] - (f(t=T - 1e-5) - f(t=T + 1e-5)) / 2e-5 / 365) < .05 and abs(g["rho"] - (f(r=.065) - f(r=.055))) < 1e-2
        d = lambda s=S, t=T, w=v: opt.greeks(s, K, t, w, cp); assert abs(g["vanna"] - (d(w=v + .005)["delta"] - d(w=v - .005)["delta"])) < 1e-4 and abs(g["vomma"] - (d(w=v + .005)["vega"] - d(w=v - .005)["vega"])) < 1e-2 and abs(g["charm"] - (d(t=T - 1e-5)["delta"] - d(t=T + 1e-5)["delta"]) / 2e-5 / 365) < 1e-3
        assert abs(opt.iv(f(), S, K, T, cp) - v) < 1e-4
