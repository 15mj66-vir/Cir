import json, os, sqlite3, threading, time
class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True); self.l = threading.RLock(); self.d = sqlite3.connect(os.path.join(folder, "iat.db"), check_same_thread=False); self.d.row_factory = sqlite3.Row
        self.d.executescript("""PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,key TEXT UNIQUE,pid INTEGER,mkt TEXT,sym TEXT,side INTEGER,qty REAL,why TEXT,status TEXT,filled REAL,value REAL,fees REAL,at REAL,note TEXT);
        CREATE TABLE IF NOT EXISTS fills(id INTEGER PRIMARY KEY,oid INTEGER,pid INTEGER,side INTEGER,qty REAL,price REAL,fee REAL,at REAL);
        CREATE TABLE IF NOT EXISTS pos(id INTEGER PRIMARY KEY,book TEXT,status TEXT,sym TEXT,j TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,at REAL,kind TEXT,text TEXT);
        CREATE TABLE IF NOT EXISTS eq(at REAL PRIMARY KEY,v REAL);
        CREATE TABLE IF NOT EXISTS sess(h TEXT PRIMARY KEY,exp REAL);
        CREATE TABLE IF NOT EXISTS push(e TEXT PRIMARY KEY,j TEXT);"""); self.d.commit()
    def q(self, s, *a):
        with self.l: return [dict(r) for r in self.d.execute(s, a)]
    def one(self, s, *a): r = self.q(s, *a); return r[0] if r else None
    def x(self, s, *a):
        with self.l: c = self.d.execute(s, a); self.d.commit(); return c.lastrowid
    def get(self, k, d=None): r = self.one("SELECT v FROM kv WHERE k=?", k); return json.loads(r["v"]) if r else d
    def set(self, k, v): self.x("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v, ensure_ascii=False))
    def log(self, kind, text):
        with self.l:
            r = self.one("SELECT text FROM audit ORDER BY id DESC LIMIT 1")
            if not r or r["text"] != text: self.x("INSERT INTO audit(at,kind,text) VALUES(?,?,?)", time.time(), kind, text)
    def pos(self, book="MAIN", status="OPEN"): return [dict(json.loads(r["j"]), id=r["id"], status=r["status"]) for r in self.q("SELECT * FROM pos WHERE book=? AND status=? ORDER BY id", book, status)]
    def addpos(self, p, book="MAIN", status="OPENING"):
        if getattr(self, "room", None) and not p.get("watch"): p = self.room(p, book)          # no trade without a chart report (room.py); what is only watched is no trade
        return self.x("INSERT INTO pos(book,status,sym,j) VALUES(?,?,?,?)", book, status, p["sym"], json.dumps(p, ensure_ascii=False))
    def put(self, p): self.x("UPDATE pos SET status=?,j=? WHERE id=?", p["status"], json.dumps({k: v for k, v in p.items() if k not in ("id", "status")}, ensure_ascii=False), p["id"])
