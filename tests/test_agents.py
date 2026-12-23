"""The agents page only reads from the other app and needs the owner's login."""
from test_app import A, S
from fastapi.testclient import TestClient
import app
def test_agents_need_login_and_only_read(monkeypatch):
    c = TestClient(app.app); assert c.get("/api/agents/arena").status_code == 401 and c.get("/agents.js").status_code == 200
    seen = []; monkeypatch.setattr(app, "user", lambda *a: None); monkeypatch.setattr(app, "agents_get", lambda k, q: seen.append((k, q)) or dict(ok=1)); assert c.get("/api/agents/find?q=trading&evil=1").json() == dict(ok=1) and seen == [("find", (("q", "trading"),))]; assert c.get("/api/agents/secret").status_code == 404 and c.post("/api/agents/arena", json={}).status_code == 405
