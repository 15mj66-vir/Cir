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
