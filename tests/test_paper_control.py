import json, time
from test_app import *
from test_watch import row
import app as A
from fastapi.testclient import TestClient
def client():
    c = TestClient(A.app); c.headers["x-mm"] = "1"
    A.S.x("INSERT INTO sessions VALUES(?,?)", A.sha("tok"), time.time() + 999); c.cookies.set("mm", "tok"); return c
INST = dict(kind="EQ", key="NSE_EQ:3506", tick=.05, lot=1, name="TITAN")
def test_start_stop_and_autonomous_trade():
    c = client(); S.set("mode", "paper"); prop(); assert c.post("/api/paper/stop").status_code == 200
    tick(); assert not S.q("SELECT 1 FROM trades")
    assert not c.get("/api/state").json()["running"]
    assert c.post("/api/paper/start").status_code == 200 and c.get("/api/state").json()["running"]
    tick(); t = tr(); assert t["mode"] == "paper" and t["status"] == "open" and not F.placed   # nobody pressed yes, nothing reached the broker
    F.px = 80.; tick(); t = tr(); assert t["status"] == "closed" and not F.placed
def test_stop_keeps_exits_running():
    c = client(); S.set("mode", "paper"); prop(); c.post("/api/paper/start"); tick(); c.post("/api/paper/stop"); assert tr()["status"] == "open"
    F.px = 80.; tick(); assert tr()["status"] == "closed"
def test_close_all_only_touches_paper():
    c = client(); S.set("mode", "paper"); a = row("paper", INST, strategy="rsi40", symbol="TITAN"); b = row("live", INST, strategy="rsi40", symbol="TITAN")
    r = c.post("/api/paper/close"); assert r.status_code == 200, r.text
    st_ = lambda i: S.one("SELECT status s FROM trades WHERE id=?", i)["s"]; assert st_(a) == "closed" and st_(b) == "open" and S.get("kill") and not F.placed
def test_refused_outside_paper_and_without_login():
    assert TestClient(A.app).post("/api/paper/start").status_code == 401
    c = client(); live()
    for w in ("start", "stop", "close"): assert c.post("/api/paper/" + w).status_code == 409
def test_by_strategy():
    c = client(); S.set("mode", "paper"); row("paper", INST, strategy="rsi40", status="closed", pnl=500.); row("paper", INST, strategy="rsi40", status="closed", pnl=-200.); row("paper", INST, strategy="bos", bought=10, qty=10, buy_value=1000., last=90.); row("live", INST, strategy="bos", status="closed", pnl=9999.)
    S.set("lab", dict(open=[dict(s="TCS.NS", n="TCS", d="2026-12-22", why="x", stop=95., s0=95., kind="Champion", px=98., e=100., R=5., risk=5000)], done=[]))
    B = {r["name"]: r for r in c.get("/api/state").json()["by"]}
    x = B[st.RULES["rsi40"]["name"]]; assert (x["n"], x["wins"], x["pnl"]) == (2, 1, 300)
    y = B[st.RULES["bos"]["name"]]; assert (y["n"], y["live"], y["pnl"]) == (0, 1, -100) and B["Champion"]["pnl"] == -2000
def test_live_rows_on_home():
    c = client(); S.set("mode", "paper"); a = row("paper", INST, strategy="rsi40", bought=10, qty=10, buy_value=1000., last=110.); row("live", INST, strategy="rsi40")
    L = c.get("/api/state").json()["lines"]; r = [x for x in L if x["id"] == f"t{a}"][0]; assert r["pnl"] == 100 and "path" in r and "dir" in r and len([x for x in L if x["id"].startswith("t")]) == 1
    live(); assert c.get("/api/state").json()["lines"] == []
