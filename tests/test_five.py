import json, time
import numpy as np, pytest
from test_app import *
import app as A, five, every, market as mk
V = A.E.hub.pivot
def setup_(px=100., atr=4., stop=92.):
    S.set("mode", "paper"); S.set("five", None); V.day = mk.last_done().isoformat()
    V.R = {s + ".NS": dict(s=s + ".NS", t=s, px=px, atr=atr, stop=stop, pivot=102., depth=[20., 9.]) for s in five.PICK}
    for i, s in enumerate(five.PICK): every.ALL.setdefault(s + ".NS", [s, s, str(90000 + i)])
def test_places_five_once():
    setup_(); assert five.place(E) == 5 and five.place(E) == 0
    P = S.q("SELECT * FROM proposals WHERE strategy='vcp_five' ORDER BY id"); assert [p["symbol"] for p in P] == list(five.PICK)[:5] and all(p["risk"] <= .005 * E.capital() + 1 and p["status"] == "new" for p in P)
def test_missing_share_is_replaced_and_live_mode_never():
    setup_(); V.R.pop("QPOWER.NS"); assert five.place(E) == 5; assert S.one("SELECT 1 FROM proposals WHERE strategy='vcp_five' AND symbol='LODHA'")
    setup_(); S.set("mode", "live"); S.x("DELETE FROM proposals"); assert five.place(E) == 0
def test_free_of_gates_but_not_of_kill_or_real_money(monkeypatch):
    setup_(); five.place(E); p = S.one("SELECT * FROM proposals WHERE strategy='vcp_five'"); monkeypatch.setattr(type(V), "why", lambda self, n=None: "कमज़ोर"); monkeypatch.setattr(E, "limit_hit", lambda m: True); S.set("safe", True)
    E.guard(p, "paper")
    with pytest.raises(Refuse): E.guard(p, "live")
    S.set("kill", True)
    with pytest.raises(Refuse): E.guard(p, "paper")
def one():
    i = dict(kind="EQ", key="NSE_EQ:1", tick=.05, lot=1, name="X", free=1, wide=1)
    return dict(id=1, symbol="X", strategy="vcp_five", mode="paper", inst=json.dumps(i), bought=100, sold=0, buy_value=10000., sell_value=0, costs=20., init_stop=92., stop=92., atr=4., peak=100., last=100., bars=0, day_ref=99.9, take=None, opened=time.time()), i
def test_dip_after_buying_is_left_alone_then_stop_climbs(monkeypatch):
    t, i = one(); monkeypatch.setattr(S, "update", lambda *a, **k: None); n = mk.now()
    E.follow(t, i, 97.); assert t["stop"] == 92. and E.exit_reason(t, i, 97., n) is None
    t["peak"] = 106.; E.follow(t, i, 105.); assert t["stop"] == 92.
    t["peak"] = 108.; E.follow(t, i, 107.); assert t["stop"] == pytest.approx(100.35); assert E.exit_reason(t, i, 100.3, n)
    t, i = one(); assert E.exit_reason(t, i, 91.9, n) == "Stop-loss"
def test_weak_momentum_ends_the_trade_at_the_close():
    t, i = one(); t["bars"] = 2; E.bars["X"] = type("B", (), dict(ind={}, dates=[], close=[98.] * 80))()
    late = dt.datetime(2026, 12, 24, 15, 12, tzinfo=mk.IST); assert "Momentum" in E.exit_reason(t, i, 97., late) and E.exit_reason(t, i, 99., late) is None and E.exit_reason(t, i, 97., late.replace(hour=11)) is None; E.bars.pop("X")
def test_buys_at_market_price():
    setup_(); S.set("auto_paper", True); five.place(E); S.x("UPDATE proposals SET expires=?", time.time() + 999); F.px = 105.; tick(); T = S.q("SELECT * FROM trades WHERE strategy='vcp_five'")
    assert T and all(t["status"] == "open" and t["bought"] > 0 and (E.avg(t) - t["init_stop"]) * t["bought"] <= .005 * E.capital() for t in T) and not F.placed
    assert len(T) == 5
def test_status_lines(capsys):
    setup_(); S.set("auto_paper", True); five.place(E); E._five = None; five.tell(E); assert capsys.readouterr().out.count("order new") == 5
    S.x("UPDATE proposals SET expires=?", time.time() + 999); tick(); five.tell(E); assert capsys.readouterr().out.count(" open qty") == 5; five.tell(E); assert not capsys.readouterr().out

def test_loss_is_at_most_one_percent_of_the_money_invested():
    setup_(px=100., stop=92.); S.set("auto_paper", True); five.place(E); S.x("UPDATE proposals SET expires=?", time.time() + 999); F.px = 100.; tick(); t = S.one("SELECT * FROM trades WHERE symbol='MEESHO'")
    q = t["bought"]; assert 99 < t["stop"] < 99.6 and json.loads(t["inst"])["pat"] == 92. and q < .005 * E.capital() / 7.9   # tighter stop, not more shares
    F.px = t["stop"] + .15; tick(); assert S.one("SELECT status s FROM trades WHERE id=?", t["id"])["s"] == "open"
    F.px = t["stop"] + .05; tick(); x = S.one("SELECT * FROM trades WHERE id=?", t["id"]); assert x["status"] == "closed" and x["exit_reason"] == "Stop-loss" and -.0115 * t["buy_value"] < x["pnl"] < -.008 * t["buy_value"]
def test_nearer_pattern_stop_is_kept(): assert five.cap(99.5, 100., 100, lambda s: 20) == 99.5 and five.cap(90., 100., 100, lambda s: 20) == pytest.approx(99.25, abs=.01)
