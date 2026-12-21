import base64, hashlib, hmac, json, os, secrets, threading, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization as ser
import learn, market as mk, quant, strategies as st
from dhan import Dhan, DhanError
from engine import Engine, Refuse, MODES
from store import Store

HERE = os.path.dirname(os.path.abspath(__file__))
S = Store(os.environ.get("MM_DATA", os.path.join(HERE, "data")))
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
if not S.get("vapid_pub"):
    k = ec.generate_private_key(ec.SECP256R1())
    S.secret_set("vapid", b64(k.private_numbers().private_value.to_bytes(32, "big")))
    S.set("vapid_pub", b64(k.public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint)))

def notify(title, text):
    def go():
        from pywebpush import webpush, WebPushException
        for r in S.q("SELECT * FROM push"):
            try: webpush(json.loads(r["sub"]), json.dumps(dict(title=title, body=text)), vapid_private_key=S.secret_get("vapid"), vapid_claims={"sub": "mailto:owner@example.com"}, timeout=8, ttl=3600)
            except WebPushException as e:
                if e.response is not None and e.response.status_code in (404, 410): S.x("DELETE FROM push WHERE endpoint=?", r["endpoint"])
            except Exception: pass
    threading.Thread(target=go, daemon=True).start()

E = Engine(S, notify)

@asynccontextmanager
async def life(app):
    if os.environ.get("MM_LOOP", "1") == "1": threading.Thread(target=E.run, daemon=True).start()
    yield
    E.stop_flag = True
app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

@app.middleware("http")
async def headers(req, nxt):
    r = await nxt(req)
    r.headers.update({"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return r

# ---------- login ----------
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
def hpw(p, salt): return hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
tries = []
def throttle():
    now = time.time(); tries[:] = [t for t in tries if now - t < 900]
    if len(tries) >= 8: raise HTTPException(429, "बहुत बार गलत हुआ। 15 मिनट बाद कोशिश करें।")
def user(req: Request, write=True):
    c = req.cookies.get("mm")
    if not c or not S.one("SELECT 1 FROM sessions WHERE h=? AND expires>?", sha(c), time.time()): raise HTTPException(401, "लॉगिन करें")
    if write and req.headers.get("x-mm") != "1": raise HTTPException(403, "अनुमति नहीं")
def session(req, body):
    t = secrets.token_urlsafe(32); S.x("DELETE FROM sessions WHERE expires<?", time.time()); S.x("INSERT INTO sessions VALUES(?,?)", sha(t), time.time() + 30 * 86400)
    r = JSONResponse(body); https = req.headers.get("x-forwarded-proto", req.url.scheme) == "https"
    r.set_cookie("mm", t, max_age=30 * 86400, httponly=True, samesite="strict", secure=https); return r

@app.get("/api/hello")
def hello(req: Request):
    c = req.cookies.get("mm"); return dict(ready=bool(S.get("pw")), logged=bool(c and S.one("SELECT 1 FROM sessions WHERE h=? AND expires>?", sha(c), time.time())))
@app.post("/api/setup")
async def setup(req: Request):
    throttle(); d = await req.json(); want = os.environ.get("MM_SETUP", "")
    if S.get("pw"): raise HTTPException(400, "Password पहले ही बन चुका है")
    if len(want) < 16 or not hmac.compare_digest(str(d.get("key", "")), want): tries.append(time.time()); raise HTTPException(403, "यह setup link सही नहीं है")
    if len(str(d.get("password", ""))) < 10: raise HTTPException(400, "Password कम से कम 10 अक्षर का रखें")
    salt = secrets.token_hex(16); S.set("pw", dict(salt=salt, h=hpw(d["password"], salt))); S.log("Password बना"); return session(req, dict(ok=1))
@app.post("/api/login")
async def login(req: Request):
    throttle(); d = await req.json(); p = S.get("pw")
    if not p or not hmac.compare_digest(hpw(str(d.get("password", ""))[:200], p["salt"]), p["h"]): tries.append(time.time()); raise HTTPException(403, "Password गलत है")
    return session(req, dict(ok=1))
@app.post("/api/logout")
def logout(req: Request): user(req); S.x("DELETE FROM sessions"); return dict(ok=1)

# ---------- state ----------
def view(t):
    i = json.loads(t["inst"]); r = {k: t[k] for k in ("id", "symbol", "strategy", "mode", "status", "qty", "bought", "sold", "stop", "init_stop", "last", "last_at", "exit_reason", "note", "opened", "closed", "pnl", "take", "bars")}
    r.update(est="MODEL:" in t["inst"], zone=E.zone.get(t["id"]), name=i["name"], kind=i["kind"], legs=i.get("legs"), greeks=i.get("greeks"), lots=t["qty"] // i["lot"], avg=E.avg(t), sname=(st.RULES.get(t["strategy"]) or st.OPTIONS[t["strategy"]])["name"])
    if t["status"] != "closed": r["pnl"] = E.open_pnl(t)
    return r
@app.get("/api/state")
def state(req: Request):
    user(req, False); m = E.mode(); n = mk.now(); P = []
    for p in S.q("SELECT * FROM proposals WHERE status IN('new','approved') OR (status IN('blocked','expired') AND created>?) ORDER BY id DESC LIMIT 20", time.time() - 86400):
        i = json.loads(p["inst"]); R = st.RULES.get(p["strategy"]) or st.OPTIONS[p["strategy"]]
        P.append({**{k: p[k] for k in ("id", "symbol", "strategy", "ref", "stop", "qty", "risk", "reason", "status", "note", "expires", "take", "signal_date", "mode")}, "name": i["name"], "kind": i["kind"], "intra": bool(i.get("intra")), "est": "MODEL:" in p["inst"], "legs": i.get("legs"), "greeks": i.get("greeks"), "lots": p["qty"] // i["lot"], "value": p["ref"] * p["qty"], "rr": E.rr(i, p["strategy"], p["ref"], p["stop"], p["qty"]), "sname": R["name"], "when": R.get("when_text"), "test": R["test"]})
    rank = {k: j for j, k in enumerate([*st.RULES, *st.OPTIONS])}; P.sort(key=lambda p: (p["status"] not in ("new", "approved"), rank[p["strategy"]]))
    closed = S.q("SELECT * FROM trades WHERE status='closed' ORDER BY closed DESC LIMIT 100"); stats = {}
    for md in MODES:
        x = [t["pnl"] for t in closed if t["mode"] == md]; w, l = sum(v for v in x if v > 0), -sum(v for v in x if v < 0)
        stats[md] = dict(n=len(x), win=round(100 * sum(v > 0 for v in x) / len(x)) if x else None, pf=round(w / l, 2) if l else None, pnl=sum(x), q=quant.stats(x[::-1], E.capital()), equity=E.equity(md), day=E.day_pnl(md))
    d = S.get("dhan_info") or {}
    return dict(now=n.timestamp(), clock=n.strftime("%H:%M"), open=mk.is_open(n), mode=m, live_on=bool(S.get("live_on")), kill=bool(S.get("kill")), auto_live=bool(S.get("auto_live")), auto_paper=bool(S.get("auto_paper", True)), intra_on=[v["name"] for k, v in st.INTRA.items() if "expiry" not in k or mk.expiry("NIFTY", 0, E.exp_dates("NIFTY")) == n.date()], expiry={u: mk.expiry(u, 0, E.exp_dates(u)).isoformat() for u in ("NIFTY", "SENSEX")}, model=not E.data_ok(), capital=E.capital(),
        limit_hit=E.limit_hit(m), beat=E.beat, scanning=E.scanning, errors=E.err, radar=E.radar, market=S.get("market"), opt_on=[st.OPTIONS[k]["name"] for k in st.wanted(S.get("market"))] if (S.get("market") or {}).get("vix_rank") is not None else [], proposals=P, trades=[view(t) for t in E.open_trades()], closed=[view(t) for t in closed[:40]], stats=stats,
        dhan=dict(set=bool(E.dhan), ok=E.dhan_ok(), client=("••" + E.dhan.cid[-4:]) if E.dhan else None, **{k: d.get(k) for k in ("exp", "funds", "data", "ips", "error", "data_error", "ips_error", "ddpi", "segments")}), ip=E.server_ip, checks=E.live_checks(),
        phases=[dict(key=k, name=v, opts=[dict(name=st.OPTIONS[o]["name"], dirn=st.MAP[o]["dirn"], greeks=st.MAP[o]["greeks"]) for o in st.MAP if o in st.ACTIVE and k in st.MAP[o]["phases"]]) for k, v in st.PHASE.items()],
rules=[dict(key=k, name=v["name"], why=v["why"], test=v["test"], rr_ok=st.rr_ok(k), group="INTRA" if v.get("intra") else "SWING", dirn=st.MAP[k]["dirn"], greeks=st.MAP[k]["greeks"], und=v["und"], trial=v["trial"]) for k, v in st.OPTIONS.items() if k in st.ACTIVE], rejected=st.REJECTED, safe=bool(S.get("safe")), checks_run=S.get("checks"), factors=[dict(name=learn.name(k), f=v["f"], why=v["why"]) for k, v in S.get("factors", {}).items() if v.get("why")],
        blocked=[dict(name=learn.name(k.split("|")[0]), when=learn.REG.get(k.split("|")[1]), until=v["until"]) for k, v in S.get("blocked", {}).items() if v["until"] > n.date().isoformat()], conditions=S.get("conditions", {}), lessons=sorted(S.get("lessons", {}).values(), key=lambda v: -v["at"])[:40],
        log=S.q("SELECT at,level,text FROM audit ORDER BY id DESC LIMIT 40"), vapid=S.get("vapid_pub"))

# ---------- actions ----------
def do(f, *a):
    try: return dict(ok=1, msg=f(*a) or "हो गया")
    except Refuse as e: raise HTTPException(409, str(e))
    except DhanError as e: raise HTTPException(409, str(e))
@app.post("/api/proposal/{i}/{ans}")
def answer(i: int, ans: str, req: Request):
    user(req)
    if ans not in ("yes", "no"): raise HTTPException(400)
    return do(E.decide, i, ans == "yes")
@app.post("/api/trade/{i}/exit")
def exit_(i: int, req: Request): user(req); return do(E.exit_now, i)
@app.post("/api/trade/{i}/manual")
async def man(i: int, req: Request):
    user(req); d = await req.json()
    try: q, p = int(d["qty"]), float(d["price"])
    except Exception: raise HTTPException(400, "भाव और संख्या सही भरें")
    import anyio; return await anyio.to_thread.run_sync(lambda: do(E.manual, i, "BUY" if d.get("side") == "BUY" else "SELL", q, p))
@app.post("/api/set")
async def set_(req: Request):
    user(req); d = await req.json(); k, v = d.get("k"), d.get("v")
    if k == "kill": S.set("kill", bool(v)); E.alert("Kill switch चालू: नई खरीद बंद। खुले सौदों के stop चलते रहेंगे।" if v else "Kill switch बंद", "warn")
    elif k == "auto_live":
        if v:
            done = S.one("SELECT COUNT(*) c FROM trades WHERE mode='paper' AND status='closed'")["c"]
            if S.get("mode") != "live": raise HTTPException(409, "पहले Live चालू करें")
            if done < 10: raise HTTPException(409, f"पहले Paper में 10 सौदे पूरे होने दें। अभी {done} हुए हैं।")
            if d.get("confirm") != "AUTO": raise HTTPException(409, "पुष्टि के लिए AUTO लिखें")
        S.set("auto_live", bool(v)); E.alert("Live में पूरा अपने-आप: " + ("चालू। ऐप बिना पूछे असली order भेजेगा।" if v else "बंद। अब हर खरीद से पहले पूछेगा।"), "warn")
    elif k == "auto_paper": S.set("auto_paper", bool(v))
    elif k == "capital":
        try: v = float(v)
        except Exception: raise HTTPException(400, "रकम सही भरें")
        if not 50_000 <= v <= 1e8: raise HTTPException(400, "₹50,000 से ₹10 करोड़ के बीच भरें")
        S.set("capital", v); S.log(f"पूँजी ₹{v:,.0f}")
    elif k == "mode":
        if v not in MODES: raise HTTPException(400)
        if v == "live":
            if d.get("confirm") != "LIVE": raise HTTPException(409, "पुष्टि के लिए LIVE लिखें")
            import anyio
            if E.dhan: await anyio.to_thread.run_sync(E.check_dhan)
            await anyio.to_thread.run_sync(E.find_ip)
            for n, ok in E.live_checks():
                if not ok: raise HTTPException(409, "अभी चालू नहीं हो सकता: " + n + " — यह बाकी है")
        S.x("UPDATE proposals SET status='new',mode=NULL WHERE status='approved'")   # an old YES never carries into another mode
        S.set("live_on", v == "live"); S.set("auto_live", False); S.set("mode", v); S.log("Mode: " + v, "warn")
    else: raise HTTPException(400)
    return dict(ok=1)
@app.post("/api/dhan")
async def dhan_(req: Request):
    user(req); d = await req.json(); c, t = str(d.get("client", "")).strip(), str(d.get("token", "")).strip()
    if not c.isdigit() or not 6 <= len(c) <= 12 or len(t) < 50 or any(x.isspace() for x in t): raise HTTPException(400, "Client ID और पूरा token सही भरें")
    def go():
        with E.lock:
            old = (S.get("dhan_client"), S.get("dhan_token"), S.get("dhan_info")); live = E.open_trades("live")
            if live and old[0] and old[0] != c: raise Refuse("असली सौदे खुले हैं; दूसरा खाता नहीं जोड़ सकते")
            S.set("dhan_client", c); S.secret_set("dhan_token", t); E.load_dhan(); i = E.check_dhan()
            if not i["ok"]:
                if old[0]: S.set("dhan_client", old[0]); S.set("dhan_token", old[1]); S.set("dhan_info", old[2]); E.load_dhan()
                else: S.x("DELETE FROM kv WHERE k IN('dhan_client','dhan_token')"); E.dhan = None
                raise Refuse(i.get("error") or "Dhan ने मना किया")
            S.log("Dhan जुड़ा"); return "Dhan जुड़ गया" + ("" if i.get("data") else "। पर live data plan चालू नहीं है")
    import anyio; return await anyio.to_thread.run_sync(lambda: do(go))
@app.post("/api/dhan/remove")
def dhan_rm(req: Request):
    user(req)
    if E.open_trades("live"): raise HTTPException(409, "असली सौदे खुले हैं; पहले उन्हें बंद करें")
    S.x("DELETE FROM kv WHERE k IN('dhan_client','dhan_token','dhan_info')"); E.dhan = None
    if E.mode() == "live": S.set("mode", "paper"); S.set("live_on", False)
    return dict(ok=1)
@app.post("/api/recheck")
def recheck(req: Request): user(req); E.find_ip(); return dict(ok=1, info=bool(E.dhan and E.check_dhan()["ok"]))
@app.post("/api/push")
async def push(req: Request):
    user(req); d = await req.json(); ep = str(d.get("endpoint", ""))
    if not ep.startswith("https://") or not any(h in ep.split("/")[2] for h in ("googleapis.com", "mozilla.com", "windows.com", "apple.com")): raise HTTPException(400)
    S.x("INSERT OR REPLACE INTO push VALUES(?,?)", ep, json.dumps(d)); notify("Money Making", "सूचना चालू हो गई"); return dict(ok=1)

@app.get("/health")
def health(): return dict(ok=True, loop_age=round(time.time() - E.beat) if E.beat else None, scan=S.get("scan_day"), safe=bool(S.get("safe")), err=bool(E.err))
F = {"/": "index.html", "/sw.js": "sw.js", "/manifest.json": "manifest.json", "/icon.svg": "icon.svg", "/icon.png": "icon.png"}
for path, f in F.items(): app.add_api_route(path, (lambda f=f: (lambda: FileResponse(os.path.join(HERE, "web", f))))(), methods=["GET"])
