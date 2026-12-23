import json, time
from test_app import *
import app as A, scanner as sc, every
from features import Series
def test_all_nse_break_goes_to_main_paper_account(monkeypatch):
    SC, V = E.sc, E.hub.every; n = clock[0]; s = next(k for k in every.ALL if k.endswith(".NS") and k[:-3] not in sc.UNI); b = s[:-3]
    r = dict(s=s, n="NEWCO", g="low_strong", px=100., lv=102., stop=97., atr=3., room=99., take=True, odds=every.ODDS["low_strong"], score=5.)
    monkeypatch.setattr(V, "day", mk.last_done(n).isoformat()); monkeypatch.setattr(V, "R", {s: r}); monkeypatch.setattr(SC, "series", lambda x: None); monkeypatch.setattr(E.hub.world, "bad", lambda x: None)
    Q = lambda px: (lambda L: {b: [(n.timestamp() - 60, px)]} if b in L else {})
    monkeypatch.setattr(SC, "quotes", Q(101.)); assert SC.wide(n) == []           # not broken yet
    monkeypatch.setattr(SC, "quotes", Q(105.)); assert SC.wide(n) == []           # ran too far
    monkeypatch.setattr(SC, "quotes", Q(102.5)); g = SC.wide(n); assert len(g) == 1 and V.live[s] == 102.5
    S.set("mode", "paper"); S.set("auto_paper", True); SC.propose(*g[0], n); p = S.one("SELECT * FROM proposals WHERE symbol=?", b); i = json.loads(p["inst"]); assert i["scan"]["all"] and p["risk"] <= .005 * E.capital() and i["key"].startswith("NSE_EQ:")
    S.x("UPDATE proposals SET expires=?", time.time() + 999); F.px = 102.5; tick(); t = tr(); assert t["symbol"] == b and t["mode"] == "paper" and t["status"] == "open" and not F.placed
    assert any(x["name"] == "पूरे NSE का Breakout" and x["live"] == 1 for x in A.by_strategy())
def test_missed_option_is_priced_again_every_hour(monkeypatch):
    S.set("mode", "paper"); d = clock[0].date().isoformat(); S.set("market", dict(vix_rank=.3, day=mk.last_done().isoformat(), regime="bull", phase="still", vix=13)); S.set("opt_day", d); S.set("opt_at", time.time()); seen = []
    monkeypatch.setattr(st, "wanted", lambda m: ["vix_low_put", "strangle", "put_butterfly"]); monkeypatch.setattr(E, "propose_option", lambda k, u, m: seen.append((k, u))); monkeypatch.setattr(E, "tick", lambda: None)
    S.x("INSERT INTO proposals(symbol,strategy,signal_date,status,created,expires,inst) VALUES('NIFTY','put_butterfly',?,'expired',1,1,'{}')", d); S.x("INSERT INTO proposals(symbol,strategy,signal_date,status,created,expires,inst) VALUES('NIFTY','vix_low_put',?,'done',1,1,'{}')", d)
    E.scan_options(); assert not seen
    S.set("opt_at", time.time() - 3700); E.scan_options(); assert seen[0][0] == "put_butterfly" and not any(k == "strangle" for k, _ in seen)
    assert [r["status"] for r in S.q("SELECT status FROM proposals")] == ["done"]   # a trade already taken is never taken again
def test_loss_forecast_blocks_entry():
    S.set("mode", "paper"); S.set("auto_paper", True); S.set("forecast_gate", True); i = prop(); tick(); assert not S.q("SELECT 1 FROM trades")
    with pytest.raises(Refuse, match="नुकसान का अनुमान"): E.guard(S.one("SELECT * FROM proposals WHERE id=?", i), "paper")
    f = E.forecast; assert f("put_butterfly")["ok"] and f("noise_break")["ok"] and not f("strangle")["ok"] and not f("gamma_blast")["ok"] and not f("vix_high_condor")["ok"] and not f("day_pullback")["ok"]
    assert not f("expiry_open_break", dict(und="SENSEX"))["ok"] and f("expiry_open_break", dict(und="NIFTY"))["ok"]
    assert f("scan_break", dict(scan=dict(all=True, new=.24, hit={"2": 36})))["ok"] and not f("scan_break", dict(scan=dict(all=True, new=.03, hit={"2": 30})))["ok"] and not f("scan_break", dict(scan=dict(all=False)))["ok"]
def test_every_market_direction_has_a_strategy():
    ok = {A.way(k) for k in st.OPTIONS if E.forecast(k)["ok"]}; assert {"up", "down", "both", "side", "any"} <= ok and A.way("noise_break") == "both" and A.way("thrust_call") == "up" and A.way("squeeze_put") == "down" and A.way("iron_fly") == "side"
def test_owner_order_cuts_only_losing_paper_trades(monkeypatch):
    from test_watch import row
    I = lambda k: dict(kind="EQ", key=k, tick=.05, lot=1, name=k); S.set("mode", "paper"); a = row("paper", I("NSE_EQ:1"), strategy="bos", qty=10, bought=10, buy_value=1050.); b = row("paper", I("NSE_EQ:2"), strategy="bos", qty=10, bought=10, buy_value=900.); c = row("live", I("NSE_EQ:3"), strategy="bos", qty=10, bought=10, buy_value=1050.)
    monkeypatch.setattr(E, "price", lambda i, s, live=False: [100.]); g = lambda i: S.one("SELECT status s FROM trades WHERE id=?", i)["s"]
    E.cut_losers(); assert g(a) == "open"
    monkeypatch.setenv("MM_CUT_LOSERS", "x1"); E.cut_losers(); assert g(a) == "closed" and g(b) == "open" and g(c) == "open" and not F.placed
    d = row("paper", I("NSE_EQ:1"), strategy="bos", qty=10, bought=10, buy_value=1050.); E.cut_losers(); assert g(d) == "open"   # one order, one time
def test_no_trade_against_the_market(monkeypatch):
    S.set("mode", "paper"); p = S.one("SELECT * FROM proposals WHERE id=?", prop()); R = lambda k: monkeypatch.setattr(E, "radar", dict(live=True, trend=dict(k=k)))
    R(-1)
    with pytest.raises(Refuse, match="नीचे जा रहा है"): E.guard(p, "paper")
    R(1); E.guard(p, "paper"); R(0); E.guard(p, "paper")
    O = dict(kind="OPT"); assert E.side("squeeze_put", O) == -1 and E.side("thrust_call", O) == 1 and E.side("iron_fly", O) == 0 and E.side("noise_break", dict(O, intra=True, up=False)) == -1
def test_pullback_never_ends_a_trend():
    """Owner's permanent rule: hold through pullbacks, trail under swing lows, leave only when the trend breaks."""
    S.set("mode", "paper"); E.decide(prop(), True); tick(); t = tr(); a = E.avg(t); F.px = 112.; tick(); s = tr()["stop"]; assert a < s < 103   # only the no-loss stop, no part-profit lock
    F.px = 106.; tick(); assert tr()["status"] == "open"                                   # half of the profit gone in a pullback: still held
    E.zone = {t["id"]: dict(level=None, choch=104., up=True, spot=106., at=time.time())}; tick(); assert tr()["stop"] == 104.
    F.px = 118.; E.zone[t["id"]]["choch"] = 110.; tick(); F.px = 111.; tick(); assert tr()["status"] == "open" and tr()["stop"] == 110.
    E.zone[t["id"]]["choch"] = 107.; tick(); assert tr()["stop"] == 110.                     # never moves back
    F.px = 109.9; tick(); t = tr(); assert t["status"] == "closed" and t["pnl"] > 0; E.zone = {}
def test_old_tight_stops_go_back_to_the_trend_once():
    S.set("mode", "paper"); E.decide(prop(), True); tick(); F.px = 112.; tick(); t = tr(); S.update("trades", t["id"], stop=111.); E.zone = {t["id"]: dict(level=None, choch=105., up=True, spot=112., at=time.time())}
    E.restart_trail(); assert tr()["stop"] == 105. and S.get("trend_rule") == 1; S.update("trades", t["id"], stop=111.); E.restart_trail(); assert tr()["stop"] == 111.; E.zone = {}
