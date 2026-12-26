"""Portfolio department and the Portfolio Guardian. No network."""
import json, os, re, sys, types, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_app import A, E, S, clock, clean, mk
import numpy as np, pytest, folio as FO, pfmath as PF, strategies as st
from engine import Refuse
G = lambda s: np.random.default_rng(s)
def feed(monkeypatch, k=.01, names=("RELIANCE", "TCS", "INFY", "SBIN")):
    m = G(1).normal(0, k, 300); B = {}; rows = {}
    for i, s in enumerate(("^NSEI",) + names):
        r = m if s == "^NSEI" else (.8 + .1 * i) * m + G(9 + i).normal(0, .004 * i, 300); c = (25000 if s == "^NSEI" else 1000) * np.exp(np.cumsum(r)); B[s] = dict(c=c, ser=types.SimpleNamespace(volume=np.full(300, 1e6), dates=list(range(740000, 740300)), close=c)); rows[s] = dict(kind="I" if s == "^NSEI" else "S")
    monkeypatch.setattr(E.sc, "B", B); monkeypatch.setattr(E.sc, "rows", rows); return B
def trade(monkeypatch, *L): monkeypatch.setattr(E, "open_trades", lambda mode=None: [dict(id=i, symbol=s, inst=json.dumps(inst), qty=q, bought=q, sold=0, last=px, buy_value=q * px, init_stop=px * .9, stop=px * .9, atr=1, strategy="bos") for i, (s, inst, q, px) in enumerate(L)])
EQ = dict(kind="EQ", key="NSE_EQ:1", name="X", lot=1)
def opt(**k): return dict(dict(kind="OPT", und="NIFTY", lot=65, ml=60., expiry=(mk.now().date() + dt.timedelta(7)).isoformat(), legs=[dict(g=1, label="खरीदें NIFTY 25000 CE"), dict(g=-1, label="बेचें NIFTY 25200 CE")], greeks=dict(iv=13., delta=20., gamma=.01, theta=-300., vega=100.)), **k)
def test_never_orders(): t = open(FO.__file__).read(); assert not re.search(r"\.fill\(|\.enter\(|\.place\(|begin_exit|INSERT|UPDATE", t)
def test_minimum_variance_is_the_minimum():
    V = FO.shrink(G(2).normal(size=(6, 400)) * np.arange(1, 7)[:, None] + G(3).normal(size=400)); w = FO.minvar(V, 1.); v = w @ V @ w; assert abs(w.sum() - 1) < 1e-9 and w.min() >= 0 and all(v <= u @ V @ u + 1e-9 for u in G(4).dirichlet(np.ones(6), 3000)); c = FO.minvar(V, .25); assert c.max() <= .25 + 1e-6 and abs(c.sum() - 1) < 1e-9
def test_book_of_shares(monkeypatch):
    feed(monkeypatch); trade(monkeypatch, ("RELIANCE", EQ, 400, 1000.), ("TCS", EQ, 200, 1000.)); v = E.folio.view(); b = v["book"]; assert b["n"] == 2 and b["share"][0][0] == "RELIANCE" and sum(x for _, x in b["share"]) in (99, 100, 101) and 0 < b["loss"] < v["limit"] and 5e5 < b["beta"] < 7e5 and b["lots"] == 0 and len(v["best"]["rows"]) >= 3; json.dumps(v)
def test_option_spread(monkeypatch):
    k = round(feed(monkeypatch)["^NSEI"]["c"][-1] / 50) * 50; monkeypatch.setattr(E, "spot", {}); opt_ = lambda: opt(legs=[dict(g=1, label=f"खरीदें NIFTY {k} CE"), dict(g=-1, label=f"बेचें NIFTY {k + 200} CE")]); a = E.folio.item("NIFTY", opt_(), 130, 80.); assert a["lo"] == 7800 and 0 < a["d"] < 130 * 26000; f = E.folio.item("NIFTY", opt(legs=[dict(g=1, label="खरीदें NIFTY 25000 CE (29-12)")]), 65, 80.); assert f["th"] == -300; trade(monkeypatch, ("NIFTY", opt_(), 130, 80.)); assert E.folio.view()["book"]["loss"] <= 7800
def test_guardian_stops_only_the_trade_that_is_too_much(monkeypatch):
    feed(monkeypatch, .015); p = lambda q: dict(symbol="SBIN", inst=json.dumps(EQ), qty=q, ref=1000.); trade(monkeypatch, ("RELIANCE", EQ, 700, 1000.)); assert E.folio.why(p(50), "paper") is None and "Portfolio Guardian" in E.folio.why(p(900), "paper")
def test_guard_uses_it_and_survives_its_fault(monkeypatch):
    E.err.pop("folio", None); src = open(os.path.join(os.path.dirname(FO.__file__), "engine.py")).read(); assert "raise Refuse(w)" in src
    for n in ("vcp", "pivot"): pass
    monkeypatch.setattr(E, "forecast", lambda *a, **k: dict(ok=True, why=None)); monkeypatch.setattr(E, "rr", lambda *a: 3.); p = dict(symbol="SBIN", strategy="bos", inst=json.dumps(EQ), qty=10, ref=1000., stop=950., risk=500., mode="paper"); monkeypatch.setattr(st, "rr_ok", lambda k: True); trade(monkeypatch); monkeypatch.setattr(E.hub.vcp, "has", lambda s: True)
    monkeypatch.setattr(E.folio, "why", lambda *a: "Portfolio Guardian: रोका")
    with pytest.raises(Refuse, match="Portfolio Guardian"): E.guard(p, "paper")
    monkeypatch.setattr(E.folio, "why", lambda *a: 1 / 0); E.guard(p, "paper"); assert "folio" in E.err; monkeypatch.setattr(E.folio, "why", lambda *a: None); E.guard(p, "paper"); assert "folio" not in E.err
def test_screen_without_prices(monkeypatch): monkeypatch.setattr(E.sc, "B", {}); monkeypatch.setattr(E.sc, "rows", {}); v = E.folio.view(); assert not v["ready"] and v["book"] is None and v["best"] is None
def test_the_hedging_department_can_stop_an_index_option(monkeypatch):
    monkeypatch.setattr(E, "forecast", lambda *a, **k: dict(ok=True, why=None)); monkeypatch.setattr(E, "rr", lambda *a: 3.); monkeypatch.setattr(st, "rr_ok", lambda k: True); monkeypatch.setattr(E, "side", lambda *a: 1); trade(monkeypatch); seen = []; k = next(iter(st.ACTIVE)); p = dict(symbol="NIFTY", strategy=k, inst=json.dumps(opt()), qty=65, ref=80., stop=40., risk=500., mode="paper")
    monkeypatch.setattr(E.hedge, "veto", lambda s, d: seen.append((s, d)) or "हेजिंग विभाग: उलटी तरफ़"); monkeypatch.setattr(E, "factor", lambda k: 1)
    with pytest.raises(Refuse, match="हेजिंग विभाग"): E.guard(p, "paper")
    assert seen == [("NIFTY", 1)]
def test_a_share_with_missing_days_is_still_matched_by_date(monkeypatch):
    B = feed(monkeypatch); x = B["TCS"]; keep = [i for i in range(300) if i % 17]; x["ser"].dates = [x["ser"].dates[i] for i in keep]; x["ser"].close = x["c"][keep]; R = E.folio.moves(["NIFTY", "TCS"]); assert len(R["NIFTY"]) == len(R["TCS"]) and np.corrcoef(R["NIFTY"], R["TCS"])[0, 1] > .6
