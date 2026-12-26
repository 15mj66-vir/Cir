"""The move to another server: everything goes, nobody else can take it, and the old place sends visitors on."""
import json, os, sqlite3, sys, tarfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import move as MV, pytest
from store import Store
def test_pack_and_done(tmp_path):
    d = str(tmp_path / "a"); s = Store(d); s.set("pw", ["a", "b"]); s.x("INSERT INTO sess VALUES('x',1)"); s.log("owner", "एक बात"); t = MV.start(s)
    (tmp_path / "a/angel.json").write_text('{"key":1}'); (tmp_path / "a/tape").mkdir(); (tmp_path / "a/tape/1.bin").write_text("t"); (tmp_path / "a/x.tmp").write_text("no"); (tmp_path / "a/backup").mkdir(); (tmp_path / "a/backup/z.db").write_text("no")
    p = MV.pack(d, dict(IAT_FEED="f" * 30, NO="")); o = tmp_path / "b"; tarfile.open(p).extractall(o, filter="data"); c = sqlite3.connect(o / "iat.db"); K = [r[0] for r in c.execute("SELECT k FROM kv")]
    assert "pw" in K and "move" not in K and c.execute("SELECT COUNT(*) FROM sess").fetchone()[0] == 0 and c.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 2
    assert (o / "angel.json").exists() and (o / "tape/1.bin").exists() and not (o / "x.tmp").exists() and not (o / "backup").exists() and (o / "server.env").read_text() == "IAT_FEED=" + "f" * 30 + "\n"
    assert MV.place(d) is None and MV.check(s, t) and not MV.check(s, "wrong")
    for u in ("http://a.in", "https://a.in/x", "javascript:1", None): pytest.raises(ValueError, MV.done, d, s, u)
    MV.done(d, s, "https://1-2-3-4.sslip.io"); assert MV.place(d) == "https://1-2-3-4.sslip.io" and not MV.check(s, t)
    os.environ["IAT_STAY"] = "1"; assert MV.place(d) is None; del os.environ["IAT_STAY"]
def test_key_dies(tmp_path):
    s = Store(str(tmp_path)); t = MV.start(s); assert all(MV.check(s, t, use=True) for _ in range(MV.USES)) and not MV.check(s, t, use=True) and MV.check(s, t)
    m = s.get("move"); s.set("move", m | dict(exp=time.time() - 1)); assert not MV.check(s, t); assert t not in json.dumps(m)
def test_routes(monkeypatch):
    import test_api; app = test_api.app; from fastapi.testclient import TestClient
    c = TestClient(app.app); H = {"x-iat": "1"}; app.FAIL.clear(); assert c.post("/api/move", headers=H).status_code == 401 and c.get("/api/move/data").status_code == 403 and c.post("/api/move/done", json=dict(url="https://a.in")).status_code == 403
    app.FAIL.clear(); monkeypatch.setattr(app, "GONE", "https://new.in"); r = c.get("/api/agents/arena?x=1", follow_redirects=False); assert r.status_code == 307 and r.headers["location"] == "https://new.in/api/agents/arena?x=1" and c.get("/health").json() == dict(ok=True, moved=True)
