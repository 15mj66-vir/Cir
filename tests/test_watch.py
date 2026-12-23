import json, os, time
from test_app import *
import app as A, watch
from fastapi.testclient import TestClient
KEY = "w" * 32
def row(mode, inst, **k):
    d = dict(proposal_id=1, symbol="NIFTY", strategy=k.pop("strategy"), mode=mode, status="open", qty=65, bought=65, buy_value=6500., atr=0, stop=90., init_stop=80., inst=json.dumps(inst), opened=time.time() - 900, last=112., last_at=time.time(), peak=112.); d.update(k)
    return A.S.x(f"INSERT INTO trades({','.join(d)}) VALUES({','.join('?' * len(d))})", *d.values()).lastrowid
def test_watch(monkeypatch):
    name = next(iter(A.st.INTRA)); inst = dict(kind="OPT", name="NIFTY 29-12 25000 CE", lot=65, legs=[dict(g=1, key="MODEL:x", label="x")], key="MODEL:x"); c = TestClient(A.app)
    monkeypatch.delenv("MM_WATCH", raising=False); assert c.get("/api/watch", headers={"X-Watch": ""}).status_code == 403
    monkeypatch.setenv("MM_WATCH", KEY); assert c.get("/api/watch").status_code == 403 and c.get("/api/watch", headers={"X-Watch": "x" * 32}).status_code == 403
    a = row("paper", inst, strategy=name); b = row("live", dict(inst, name="SECRETLIVE"), strategy=name); A.S.log("Dhan जुड़ा SECRETLOG"); old = A.S.get("lab"); A.S.set("lab", dict(open=[dict(s="TCS.NS", n="TCS", kind="Champion", d="2026-12-22", e=100., stop=95., s0=95., R=5., risk=5000, c=.004, px=98., why="x")], done=[]))
    try:
        A.W.sample(); r = c.get("/api/watch", headers={"X-Watch": KEY}); j = r.json(); assert r.status_code == 200 and "SECRETLIVE" not in r.text and "SECRETLOG" not in r.text
        t = next(x for x in j["rows"] if x["id"] == f"t{a}"); assert t["pnl"] == 780 and t["dir"] == 1 and t["tone"] == "good" and t["path"] == [100, 112]
        l = next(x for x in j["rows"] if x["name"] == "TCS"); assert l["pnl"] == -2000 and l["dir"] == -1
        assert c.post("/api/watch", headers={"X-Watch": KEY}).status_code == 405 and c.get("/api/state", headers={"X-Watch": KEY}).status_code == 401 and c.get("/watch").status_code == 200
    finally: A.S.x("DELETE FROM trades WHERE id IN(?,?)", a, b); A.S.set("lab", old)
def test_words():
    f = watch.state_of; assert f(112, 100, 101, 80, False)[1] == "good" and "stop के बहुत पास" in f(83, 100, 80, 80, False)[0] and f(95, 100, 80, 80, False)[1] == "bad" and f(95, 100, 80, 80, True)[1] == "wait"

def test_option_has_its_own_place_in_paper():
    E = A.E; name = next(iter(A.st.INTRA)); eq = dict(kind="EQ", name="X", key="NSE_EQ:1", lot=1, tick=.05); rule = next(iter(A.st.RULES)); A.S.set("mode", "paper"); keep = [t["id"] for t in E.open_trades("paper")]
    ids = [row("paper", eq, strategy=rule, symbol=f"S{i}", qty=1, bought=1, buy_value=100.) for i in range(10)]
    op = dict(kind="OPT", name="N", key="k", lot=65, legs=[dict(g=1, key="k", label="x")], ml=100., mp=300., sf=.3); p = dict(strategy=name, symbol="NIFTY", inst=json.dumps(op), ref=100., stop=70., qty=65, risk=2000)
    old = E.rr; E.rr = lambda *a: 3
    try:
        E.guard(p, "paper")
        with pytest.raises(A.Refuse, match="10 सौदे"): E.guard(dict(p, strategy=rule, symbol="NEW", inst=json.dumps(eq)), "paper")
        ids += [row("paper", op, strategy="x", symbol=f"O{i}", stop=99.) for i in range(5)]
        with pytest.raises(A.Refuse, match="5 option"): E.guard(p, "paper")
    finally: E.rr = old; A.S.x(f"DELETE FROM trades WHERE id IN({','.join(map(str, ids))})")
