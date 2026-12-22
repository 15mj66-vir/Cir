"""SQLite storage: settings, proposals, trades, orders and an append-only audit log."""
import json, os, sqlite3, threading, time
from cryptography.fernet import Fernet

class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.lock = threading.RLock()
        self.path = os.path.join(folder, "mm.db"); self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, symbol TEXT, strategy TEXT, signal_date TEXT,
          ref REAL, atr REAL, stop REAL, qty INTEGER, risk REAL, reason TEXT, status TEXT, mode TEXT, note TEXT,
          created REAL, expires REAL, decided REAL, inst TEXT, take REAL, UNIQUE(symbol,strategy,signal_date));
        CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, proposal_id INTEGER, symbol TEXT, strategy TEXT, mode TEXT,
          status TEXT, qty INTEGER, bought INTEGER DEFAULT 0, buy_value REAL DEFAULT 0, sold INTEGER DEFAULT 0,
          sell_value REAL DEFAULT 0, atr REAL, stop REAL, init_stop REAL, trail_day TEXT, bars INTEGER DEFAULT 0,
          last REAL, last_at REAL, exit_reason TEXT, costs REAL DEFAULT 0, pnl REAL, opened REAL, closed REAL,
          attempts INTEGER DEFAULT 0, next_try REAL DEFAULT 0, note TEXT, inst TEXT, take REAL, peak REAL, day_ref REAL);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, trade_id INTEGER, side TEXT, cid TEXT UNIQUE, broker_id TEXT,
          qty INTEGER, price REAL, status TEXT, filled INTEGER DEFAULT 0, avg REAL DEFAULT 0, error TEXT, created REAL, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at REAL, level TEXT, text TEXT);
        CREATE TABLE IF NOT EXISTS sessions(h TEXT PRIMARY KEY, expires REAL);
        CREATE TABLE IF NOT EXISTS push(endpoint TEXT PRIMARY KEY, sub TEXT);
        """)
        if "ctx" not in [r[1] for r in self.db.execute("PRAGMA table_info(trades)")]: self.db.execute("ALTER TABLE trades ADD COLUMN ctx TEXT")
        self.db.commit()
        key = os.environ.get("MM_SECRET")
        if not key:
            p = os.path.join(folder, "secret.key")
            if not os.path.exists(p):
                fd = os.open(p, os.O_WRONLY | os.O_CREAT, 0o600); os.write(fd, Fernet.generate_key()); os.close(fd)
            key = open(p).read()
        self.f = Fernet(key.strip().encode() if isinstance(key, str) else key)

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a).fetchall()]

    def one(self, sql, *a):
        r = self.q(sql, *a)
        return r[0] if r else None

    def x(self, sql, *a):
        with self.lock:
            c = self.db.execute(sql, a); self.db.commit(); return c

    def get(self, k, d=None):
        r = self.one("SELECT v FROM kv WHERE k=?", k)
        return json.loads(r["v"]) if r else d

    def set(self, k, v):
        self.x("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v))

    def secret_set(self, k, v): self.set(k, self.f.encrypt(v.encode()).decode())
    def secret_get(self, k):
        v = self.get(k)
        return self.f.decrypt(v.encode()).decode() if v else None

    def log(self, text, level="info"):
        self.x("INSERT INTO audit(at,level,text) VALUES(?,?,?)", time.time(), level, text)

    def update(self, table, id_, **kw):
        self.x(f"UPDATE {table} SET {','.join(k+'=?' for k in kw)} WHERE id=?", *kw.values(), id_)
