"""Takes the whole app, with its records, to another server of the owner. He starts it from his own screen; the link works a few times and for two hours."""
import hashlib, hmac, io, json, os, re, secrets, shutil, sqlite3, tarfile, tempfile, time
TTL, USES = 7200, 5
SKIP = {"iat.db", "bars16.db", "moved.json", "dhan_names.db"}
def _h(t): return hashlib.sha256(t.encode()).hexdigest()
def place(folder):
    """Where the app has gone, or None while it still lives here."""
    if os.environ.get("IAT_STAY") == "1": return None
    try: u = json.load(open(os.path.join(folder, "moved.json")))["url"]
    except (OSError, ValueError, KeyError, TypeError): return None
    return u if good(u) else None
def good(u): return bool(re.fullmatch(r"https://[a-z0-9.-]{4,120}", str(u)))
def start(s):
    t = secrets.token_urlsafe(32); s.set("move", dict(h=_h(t), exp=time.time() + TTL, n=0)); s.log("owner", "ऐप को दूसरे server पर ले जाने का code बनाया"); return t
def check(s, t, use=False):
    m = s.get("move") or {}
    if not m or time.time() > m["exp"] or m["n"] >= USES + (not use) or not hmac.compare_digest(m["h"], _h(str(t))): return False
    if use: m["n"] += 1; s.set("move", m)
    return True
def _copy(src, dst):
    a = sqlite3.connect(src); b = sqlite3.connect(dst)
    try: a.backup(b); b.execute("PRAGMA journal_mode=DELETE"); b.commit()
    finally: a.close(); b.close()
def pack(folder, env):
    """One file with everything: records, password, broker sign-in, price history. Phones ask again for notices, because those belong to the old address."""
    w = tempfile.mkdtemp(prefix="iat-move-"); out = os.path.join(w, "iat.tar.gz")
    try:
        with tarfile.open(out, "w:gz", compresslevel=3) as z:
            for f in ("iat.db", "bars16.db"):
                p = os.path.join(folder, f)
                if not os.path.exists(p): continue
                q = os.path.join(w, f); _copy(p, q)
                if f == "iat.db":
                    c = sqlite3.connect(q); c.executescript("DELETE FROM sess; DELETE FROM push; DELETE FROM kv WHERE k='move';"); c.close()
                z.add(q, f); os.remove(q)
            for r, D, F in os.walk(folder):
                D[:] = [d for d in D if d not in ("backup", "lost+found")]
                for f in F:
                    if f in SKIP or f.endswith((".tmp", "-wal", "-shm", "-journal")): continue
                    p = os.path.join(r, f)
                    try: z.add(p, os.path.relpath(p, folder), recursive=False)
                    except FileNotFoundError: pass
            b = "".join(f"{k}={v}\n" for k, v in env.items() if v and "\n" not in v).encode(); i = tarfile.TarInfo("server.env"); i.size = len(b); i.mode = 0o600; i.mtime = int(time.time()); z.addfile(i, io.BytesIO(b))
        return out
    except BaseException: shutil.rmtree(w, ignore_errors=True); raise
def done(folder, s, url):
    if not good(url): raise ValueError("पता सही नहीं है")
    s.log("system", f"ऐप {url} पर चला गया। यहाँ का काम बंद।"); s.x("DELETE FROM kv WHERE k='move'"); p = os.path.join(folder, "moved.json"); t = p + ".tmp"
    with open(t, "w") as f: json.dump(dict(url=url, at=time.time()), f); f.flush(); os.fsync(f.fileno())
    os.replace(t, p)
