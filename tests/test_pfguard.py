import datetime as dt, os, re, sys, types
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intel as IC, pfguard as PG, pfmath as PF, engine as EN, data as D
from test_iat import E, buy, spin      # noqa: F401  the same small market as the engine's own tests
G = lambda s: np.random.default_rng(s)
def test_never_orders_or_moves_a_limit():
    for f in (PG, PF): assert not re.search(r"\.buy\(|addpos|\.send\(|setc\(|\.place\(|RK\.\w+\s*=[^=]", open(f.__file__).read())
def test_shares_add_up_and_the_market_part_is_found():
    m = G(1).normal(0, .01, 300); a, b = 1.2 * m + G(2).normal(0, .005, 300), .8 * m + G(3).normal(0, .005, 300); B = PF.book([dict(n="A", r=a, d=1e6), dict(n="B", r=b, d=5e5)], m, 2e6); assert abs(sum(x for _, x in B["share"]) - 1) < 1e-9 and B["share"][0][0] == "A" and 1.5e6 < B["beta"] < 1.7e6 and .5 < B["corr"] < .95
    y = 1e6 * a[-250:] + 5e5 * b[-250:]; assert B["loss"] == pytest.approx(-np.quantile(y, .05))
def test_opposite_trades_cancel(): m = G(4).normal(0, .01, 300); B = PF.book([dict(n="A", r=m, d=1e6), dict(n="N", r=m, d=-1e6)], m, 2e6); assert B["loss"] < 1 and abs(B["beta"]) < 1
def test_option_gamma_and_known_largest_loss():
    m = np.r_[np.zeros(200), np.full(50, -.05)]; m[0] = .001; B = PF.book([dict(n="N", r=m, d=1e6, g=0, lo=4000)], m, 2e6); assert B["worst"] == 4000
    u = PF.book([dict(n="N", r=m, d=0, g=1e7)], m, 2e6); assert u["worst"] <= 0 and u["gamma"] == pytest.approx(500)
def test_no_history_is_never_called_safe(): m = G(5).normal(0, .01, 300); a = PF.book([dict(n="X", r=None, d=1e6)], m, 2e6); b = PF.book([dict(n="X", r=m, d=1e6)], m, 2e6); assert a["miss"] == ["X"] and a["loss"] > b["loss"]
def test_hedge_is_whole_lots_or_nothing():
    m = G(6).normal(0, .01, 300); B = PF.book([dict(n="A", r=m, d=3.1e6)], m, 2e6); H = PF.hedge(B, 1.6e6); assert H["lots"] == 2 and H["ideal"] > 99 and H["real"] > 90; assert PF.hedge(PF.book([dict(n="A", r=m, d=5e5)], m, 2e6), 1.6e6)["lots"] == 0
def test_guardian_refuses_only_what_makes_it_worse():
    m = G(7).normal(0, .01, 300); f = lambda *d: PF.book([dict(n=str(i), r=m, d=x) for i, x in enumerate(d)], m, 2e6); assert PF.why(f(3e6), None) and PF.why(f(1e6), None) is None and PF.why(f(3e6, -5e5), f(3e6)) is None and PF.why(f(3e6, 5e5), f(3e6))
def nifty(E, s=.01): c = 25000 * np.exp(np.cumsum(G(8).normal(0, s, 400))); E.nf = dict(c=c, d=[D.now().toordinal() - 400 + i for i in range(400)]); return c
def test_engine_asks_the_guardian(E):
    nifty(E); p = buy(E); assert p; A = E.account(); assert E.pfg.why(dict(sym="ZZZ", mkt="EQ", entry=100.), 100, A["eq"]) is None and "Portfolio Guardian" in E.pfg.why(dict(sym="ZZZ", mkt="EQ", entry=100.), 40000, A["eq"])
def test_veto_reaches_the_order_path(E, monkeypatch): monkeypatch.setattr(E.pfg, "why", lambda *a: "Portfolio Guardian: रोका"); spin(E, 100., 4); assert not E.s.q("SELECT * FROM orders") and any(x["act"] == "VETO" and "Portfolio Guardian" in x["why"] for x in E.s.get("dec"))
def test_a_fault_in_the_guardian_is_shown(E, monkeypatch): monkeypatch.setattr(E.pfg, "why", lambda *a: 1 / 0); assert buy(E) and "Portfolio Guardian" in E.err
def test_option_legs_become_rupees(E):
    c = nifty(E); S = c[-1]; K = round(S / 50) * 50; e = (D.now().date() + dt.timedelta(7)).isoformat(); a = E.pfg.item(dict(sym="NIFTY", mkt="OPT", legs=[[1, 1, K]], q=65, S=S, S0=S, exp=e, naked=True)); b = E.pfg.item(dict(sym="NIFTY", mkt="OPT", legs=[[1, 1, K], [-1, 1, K + 200]], q=65, S0=S, exp=e, ml=5000)); f = E.pfg.item(dict(sym="NIFTY", mkt="OPT", legs=[[-1, 0, 0]], q=65, S=S, S0=S, exp=e, naked=True))
    assert .4 * S * 65 < a["d"] < .7 * S * 65 and a["th"] < 0 < a["ve"] and a["lo"] is None and 0 < b["d"] < a["d"] and b["lo"] == 5000 and f["d"] == pytest.approx(-65 * S)
def test_card_speaks_with_and_without_trades(E):
    c = nifty(E); F = types.SimpleNamespace(E=E, c=c); z = PG.t_pfg(F); assert "कोई खुला सौदा नहीं" in z[1]; buy(E); E.s.addpos(dict(agent="both", mkt="OPT", sym="NIFTY", legs=[[1, 1, 25000], [-1, 1, 25200]], q=65, S0=c[-1], exp=(D.now().date() + dt.timedelta(7)).isoformat(), ml=5000, e=80, px=80), "ARENA", "OPEN"); z = PG.t_pfg(F); assert "₹" in z[1] and any(r[0].startswith("Delta") for r in z[2]) and any("एजेंटों" in r[0] for r in z[2]); assert not any("nan" in str(r) for r in z[2])
def test_registered_once(): assert [t[0] for t in IC.TOOLS].count("pfg") == 1
def test_an_old_trade_without_its_own_price(E):
    nifty(E); e = (D.now().date() + dt.timedelta(7)).isoformat(); z = E.pfg.item(dict(sym="SENSEX", mkt="OPT", legs=[[1, 1, 80000], [-1, 1, 80500]], q=20, exp=e, ml=5000)); assert np.isfinite(z["d"]) and z["d"] > 0 and z["r"] is None
