import os, sys, tempfile
os.environ.update(IAT_DATA=tempfile.mkdtemp(), IAT_SETUP="k" * 24, IAT_LIVE="0", IAT_HTTP="1"); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient
import app
H = {"x-iat": "1"}
def test_auth_and_controls():
    c = TestClient(app.app); assert c.get("/api/state").status_code == 401 and c.post("/api/do", json=dict(a="pause", v=True), headers=H).status_code == 401 and c.get("/").status_code == 200 and c.get("/health").status_code == 200
    assert c.post("/api/setup", json=dict(key="bad", pw="longenough"), headers=H).status_code == 403 and c.post("/api/setup", json=dict(key="k" * 24, pw="short"), headers=H).status_code == 400 and c.post("/api/setup", json=dict(key="k" * 24, pw="longenough"), headers=H).status_code == 200
    s = c.get("/api/state").json(); assert s["acc"]["eq"] == 2e6; assert c.post("/api/do", json=dict(a="pause", v=True)).status_code == 403; assert c.post("/api/do", json=dict(a="pause", v=True), headers=H).status_code == 200 and c.get("/api/state").json()["halts"]
    assert c.post("/api/setup", json=dict(key="k" * 24, pw="another-one"), headers=H).status_code == 409; d = TestClient(app.app); assert d.post("/api/login", json=dict(pw="wrong"), headers=H).status_code == 403 and d.post("/api/login", json=dict(pw="longenough"), headers=H).status_code == 200 and d.get("/api/model").status_code == 200
    assert c.get("/engine.py").status_code == 404 and c.get("/..%2fengine.py").status_code == 404
def test_agent_feed(monkeypatch):
    monkeypatch.setattr(app, "FEED", "f" * 32); c = TestClient(app.app); assert c.get("/api/agents/arena").status_code == 401 and c.get("/api/agents/arena", headers={"x-feed": "bad"}).status_code == 401
    F = {"x-feed": "f" * 32}
    for k in ("arena", "desk", "lib", "find?q=trading", "check"): assert c.get("/api/agents/" + k, headers=F).status_code == 200, k
    assert c.get("/api/state", headers=F).status_code == 401 and c.post("/api/agents", json=dict(a="arena", v=False), headers={**H, **F}).status_code == 401

def test_every_page_of_the_menu_has_an_address():
    import re, os; t = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.js")).read(); f = lambda x: set(re.findall(r'"(\w+)"', x)); PG = f(re.search(r"PG=\[(.*?)\]", t)[1]); SUB = f(re.search(r"SUB=\[(.*?)\]", t)[1]); assert SUB <= PG and {"home", "intel", "agents", "trade", "more"} <= PG
