"""Web server: sign-in, the screen's data, the owner's controls. Only /api/real can send an order to his broker, and only after his password for the day and his yes to that very order."""
import base64, hashlib, hmac, json, os, secrets, shutil, threading, time
from fastapi.concurrency import run_in_threadpool
from fastapi import Body, FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.gzip import GZipMiddleware
from starlette.background import BackgroundTask
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization as sz
from engine import Engine, M
import council, room, real as RL, catalog as CT, free as FR, move as MV, voice as VO
from guests import AUDIT, V as VERDICT
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.environ.get("IAT_DATA", "/data"); SETUP = os.environ.get("IAT_SETUP", "")
def notify(t, b): threading.Thread(target=_push, args=(t, b), daemon=True).start()
GONE = MV.place(DATA); E = Engine(DATA, notify, live=os.environ.get("IAT_LIVE", "1") == "1" and not GONE); S = E.s; app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None); app.add_middleware(GZipMiddleware, minimum_size=800)
def vapid():
    k = S.get("vapid")
    if not k:
        p = ec.generate_private_key(ec.SECP256R1()); raw = p.private_numbers().private_value.to_bytes(32, "big"); pub = p.public_key().public_bytes(sz.Encoding.X962, sz.PublicFormat.UncompressedPoint); b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode(); k = dict(priv=b(raw), pub=b(pub)); S.set("vapid", k)
    return k
def _push(t, b):
    from pywebpush import webpush, WebPushException
    for r in S.q("SELECT * FROM push"):
        try: webpush(json.loads(r["j"]), json.dumps(dict(t=t, b=b), ensure_ascii=False), vapid_private_key=vapid()["priv"], vapid_claims=dict(sub="mailto:owner@example.com"), timeout=10)
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410): S.x("DELETE FROM push WHERE e=?", r["e"])
        except Exception: pass
def pw(p, salt): return hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
def h(t): return hashlib.sha256(t.encode()).hexdigest()
E2E = json.load(open(os.path.join(HERE, "e2e.json")))          # the whole app as one trader, 2018-26 (research/e2e_2026-12-27)
FAIL = {}
def ip(r): return r.client.host if r.client else "?"
def limited(r):
    a = [t for t in FAIL.get(ip(r), []) if time.time() - t < 900]; FAIL[ip(r)] = a
    if len(a) >= 8 or sum(len(v) for v in FAIL.values()) > 60: raise HTTPException(429, "बहुत बार गलत हुआ। 15 मिनट बाद कोशिश करें।")
def user(r):
    t = r.cookies.get("iat")
    if not t or not S.one("SELECT h FROM sess WHERE h=? AND exp>?", h(t), time.time()): raise HTTPException(401, "लॉगिन करें")
def same(r):
    if r.headers.get("x-iat") != "1": raise HTTPException(403, "गलत अनुरोध")
def signin(res):
    t = secrets.token_urlsafe(32); S.x("DELETE FROM sess WHERE exp<?", time.time()); S.x("INSERT INTO sess VALUES(?,?)", h(t), time.time() + 86400 * 90); res.set_cookie("iat", t, max_age=86400 * 90, httponly=True, secure=os.environ.get("IAT_HTTP") != "1", samesite="lax"); return res
@app.middleware("http")
async def head(r, nxt):
    if GONE and r.url.path != "/health": return Response(status_code=307, headers={"Location": GONE + r.url.path + (f"?{r.url.query}" if r.url.query else ""), "Cache-Control": "no-store"})
    x = await nxt(r); x.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src https://s.tradingview.com https://www.tradingview-widget.com; frame-ancestors 'none'"})
    if r.url.path in ("/", "/app.js", "/agents.js", "/intel.js", "/voice.js", "/lists.js", "/both.js", "/hedge.js", "/control.js", "/real.js", "/pre.js", "/morn.js", "/envir.js", "/chart.js", "/htf.js", "/idx50.js", "/algo.js", "/dept.js", "/anal.js", "/foot.js", "/app.css", "/sw.js"): x.headers["Cache-Control"] = "no-cache"
    return x
@app.get("/lab.json")
def lab_results(): return JSONResponse(dict(ride=S.get("ride"), gamma=S.get("gamma"), omom=S.get("omom"), probe=S.get("omom_probe"), part=S.get("omom_part"), foot=S.get("foot")))          # results of the studies on public prices; nothing of the owner
@app.get("/health")
def health():
    if GONE: return dict(ok=True, moved=True)
    ok = time.time() - E.beat < 600; return JSONResponse(dict(ok=ok, beat=int(time.time() - E.beat), day=E.H.days[-1].isoformat() if E.H.days else None, busy=E.busy, plan=bool(S.get("plan")), err={k: str(v)[:60] for k, v in E.err.items()}, train=E.train.health(), school=E.school.health(), team=council.health(E), trio=E.trio.health(), wave=E.wave.health(), momo=E.momo.health(), optcheck=E.oc.health(), omom=E.omom.health(), dec=E.dec.health(), dec5=E.dec5.health(), hunt=E.hunt.health(), greek=E.greek.health(), algo=E.algo.health(), plays=E.plays.health(), idx50=E.i50.health(), pm=E.pm.health(), live=E.dh.view(), angel={k: v for k, v in E.an.view().items() if k in ("on", "live", "ok", "err", "seen", "far", "px")}, both=E.both.health(), hedge=E.hedge.health(), chain=bool(E.optv), micro=E.ml.health(), obook=E.ob.health(), dept=E.g200.health(), anal=E.anl.health(), foot=E.foot.health(), secs=E.secs.health(), only=E.cfg()["only"], envir=E.env.health(), intel=E.ic.health(), cortex=E.cx.health(), real=dict(on=E.real.on(), open=len(E.real.P()), err=bool(E.real.err), names=bool(E.real.n.day))), 200 if ok else 503)
@app.get("/api/me")
def me(r: Request):
    try: user(r); a = True
    except HTTPException: a = False
    return dict(auth=a, new=not S.get("pw"))
@app.post("/api/setup")
async def setup(r: Request):
    same(r); limited(r); j = await r.json()
    if S.get("pw"): raise HTTPException(409, "पासवर्ड पहले से बना है")
    if not SETUP or not hmac.compare_digest(str(j.get("key", "")), SETUP): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "यह लिंक सही नहीं है। Claude का दिया पूरा लिंक खोलें।")
    if len(str(j.get("pw", ""))) < 8: raise HTTPException(400, "कम से कम 8 अक्षर रखें")
    s = secrets.token_hex(16); S.set("pw", [s, pw(j["pw"], s)]); S.log("system", "मालिक का पासवर्ड बना"); return signin(JSONResponse(dict(ok=True)))
@app.post("/api/login")
async def login(r: Request):
    same(r); limited(r); j = await r.json(); k = S.get("pw")
    if not k or not hmac.compare_digest(pw(str(j.get("pw", ""))[:200], k[0]), k[1]): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "पासवर्ड सही नहीं है")
    FAIL.pop(ip(r), None); return signin(JSONResponse(dict(ok=True)))
@app.post("/api/password")
def password(r: Request, j: dict = Body(...)):
    """A new password by the owner, who must know the old one. Every other phone and computer is signed out."""
    same(r); user(r); limited(r); k = S.get("pw"); n = str(j.get("new", ""))[:200]
    if not hmac.compare_digest(pw(str(j.get("old", ""))[:200], k[0]), k[1]): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "पुराना पासवर्ड सही नहीं है")
    if len(n) < 8: raise HTTPException(400, "नया पासवर्ड कम से कम 8 अक्षर का रखें")
    s = secrets.token_hex(16); S.set("pw", [s, pw(n, s)]); S.x("DELETE FROM sess"); S.log("owner", "पासवर्ड बदला, बाकी सब जगह से लॉगआउट"); return signin(JSONResponse(dict(ok=True)))
@app.post("/api/logout")
def logout(r: Request): same(r); user(r); S.x("DELETE FROM sess WHERE h=?", h(r.cookies["iat"])); x = JSONResponse(dict(ok=True)); x.delete_cookie("iat"); return x
@app.get("/api/state")
def state(r: Request): user(r); return JSONResponse(json.loads(json.dumps(E.state(), default=float).replace("NaN", "null")))
@app.get("/api/model")
def model(r: Request): user(r); return {k: M[k] for k in ("tour", "com", "opt", "bt", "built")} | dict(push=vapid()["pub"])
def shut(v):
    with E.lock:
        try: i = int(v)
        except (TypeError, ValueError): raise HTTPException(400, "गलत नंबर")
        p = next((p for k in ("MAIN", "OPT") for p in S.pos(k, "OPEN") if p["id"] == i), None)
        if not p: raise HTTPException(404, "यह पोज़ीशन खुली नहीं है")
        p["flag"] = 6; S.put(p); S.log("owner", f"{p['label']} बंद करने का आदेश")
@app.post("/api/do")
async def do(r: Request):
    same(r); user(r); j = await r.json(); a = j.get("a"); v = j.get("v")
    if a == "pause": E.setc(paused=bool(v)); S.log("owner", "Kill Switch 1: नई एंट्री " + ("रोकी" if v else "फिर चालू"))
    elif a == "emergency": E.setc(emergency=bool(v), **(dict(paused=True) if v else {})); S.log("owner", "Kill Switch 2: " + ("सब पोज़ीशन बंद करने का आदेश" if v else "हटाया गया"))
    elif a == "only": E.setc(only=["NIFTY", "SENSEX"] if v else None); S.log("owner", "नए सौदे " + ("सिर्फ़ NIFTY 50 और SENSEX में" if v else "सब बाज़ारों में: शेयर, index, MCX"))
    elif a == "review": E.setc(reviewed=bool(v)); S.log("owner", "Drawdown की समीक्षा की")
    elif a == "close": await run_in_threadpool(shut, v)
    else: raise HTTPException(400, "अनजान आदेश")
    return dict(ok=True)
@app.post("/api/say")
def say(r: Request, j: dict = Body(...)):
    """An order in the owner's own words. The answer is what the screen shows and speaks."""
    same(r); user(r); return out(E.voice.run(j.get("t", ""), str(j.get("id", ""))[:40]))
@app.get("/api/say")
def say_help(r: Request): user(r); return dict(help=VO.HELP)
@app.get("/api/assess")
def pre(r: Request, s: str = "", d: int = 1):
    user(r)
    try: return out(E.pre.view(s[:30], d))
    except Exception as e: raise HTTPException(503, f"अभी हिसाब नहीं बन पाया: {e if isinstance(e, ValueError) else 'भाव नहीं मिला'}")
@app.get("/api/lists")
def share_lists(r: Request): user(r); return out(E.lists.view())
@app.get("/api/names")
def names(r: Request, q: str = ""): user(r); return E.voice.names(q[:80])
@app.post("/api/push")
async def push(r: Request):
    same(r); user(r); j = await r.json(); e = str(j.get("endpoint", ""))
    if not e.startswith("https://") or len(json.dumps(j)) > 4000: raise HTTPException(400, "गलत पता")
    S.x("INSERT OR REPLACE INTO push VALUES(?,?)", e, json.dumps(j)); notify("सूचना चालू", "ख़रीद, बिक्री और रोक की ख़बर यहीं आएगी"); return dict(ok=True)
FEED = os.environ.get("IAT_FEED", "")
def feeder(r):
    """The owner's screen, or his two other apps with their shared key. The key opens reading only."""
    k = r.headers.get("x-feed", "")
    if k and any(len(f) > 20 and hmac.compare_digest(k, f) for f in FEED.split(",")): return
    user(r)
def out(x): return JSONResponse(json.loads(json.dumps(x, default=float).replace("NaN", "null").replace("Infinity", "null")))
@app.get("/api/agents/{k}")
def agents(k: str, r: Request, q: str = "", lib: str = "", dept: str = "", ok: int = 0, page: int = 0):
    feeder(r); A, L = E.arena, E.desk.lib
    if k == "arena": return out(A.view())
    if k == "desk": return out(E.desk.view())
    if k == "lib": return out(L.summary() | dict(audit=dict(v=VERDICT, rows=AUDIT)))
    if k == "find": return out(dict(n=0, rows=[]) if L.off() else L.search(q[:80], lib[:8], dept[:40], bool(ok), max(0, min(page, 700))))
    if k == "micro": return out(E.ml.view())
    if k == "cortex": return out(E.cx.view())
    if k == "check": return out(A.check())
    if k == "intel": return out(E.ic.view())
    if k == "both": return out(E.both.view())
    if k == "hedge": return out(E.hedge.view())
    if k == "pm": return out(E.pm.view())
    if k == "envir": return out(E.env.view())
    if k == "greek50": return out(E.greek.view())
    if k == "algo": return out(E.algo.view(r.query_params.get("s", "NIFTY").strip().upper()[:20]))
    if k == "algo2": return out(E.algo.view2(r.query_params.get("g") or None))
    if k == "idx50": return out(E.i50.view())
    if k == "idx50t":
        try: return out(E.i50.trades(r.query_params.get("i"), r.query_params.get("live")))
        except ValueError as e: raise HTTPException(400, str(e))
    if k == "chart":
        try: return out(dict(r=E.chartx.get(r.query_params.get("s", "NIFTY"), r.query_params.get("tf", "D")), names=E.H.names))
        except ValueError as e: raise HTTPException(400, str(e))
        except Exception: raise HTTPException(503, "इस चार्ट के भाव अभी नहीं मिले। थोड़ी देर में दोबारा करें।")
    if k == "room":
        s = r.query_params.get("s", "NIFTY").strip().upper(); d = {"-1": -1, "0": 0}.get(r.query_params.get("d"), 1)
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        return out(E.room.view(s, d, r.query_params.get("k")))
    if k == "htf":
        s = r.query_params.get("s", "NIFTY").strip().upper(); d = -1 if r.query_params.get("d") == "-1" else 1
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        return out(E.htf.view(s, d))
    if k == "foot":
        s = r.query_params.get("s", "NIFTY").strip().upper()
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        try: return out(E.foot.view(s))
        except Exception: raise HTTPException(503, "5 मिनट के भाव अभी नहीं मिले। थोड़ी देर में दोबारा करें।")
    if k == "anal":
        s = r.query_params.get("s", "NIFTY").strip().upper()
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        try: return out(E.anl.view(s))
        except ValueError as e: raise HTTPException(503, str(e))
    if k == "dept":
        s = r.query_params.get("s", "NIFTY").strip().upper(); d = -1 if r.query_params.get("d") == "-1" else 1
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        return out(dict(E.g200.view(s, d), names=E.H.names, e2e=E2E))
    if k in ("optcheck", "pace"):
        s = r.query_params.get("s", "NIFTY").strip().upper()
        if s not in E.H.names and s not in room.IDX: raise HTTPException(400, "यह नाम नहीं मिला")
        return out(E.oc.view(s) if k == "optcheck" else E.pace.read(s))
    if k == "train": return out(E.train.view())
    if k == "catalog": return out(CT.view(E.ml.R))
    raise HTTPException(404, "नहीं मिला")
def TR_kind(k):
    import train as TR
    if k not in TR.KINDS: raise HTTPException(400, "सौदे का प्रकार चुनें")
    return k
@app.post("/api/agents")
async def agents_do(r: Request):
    same(r); user(r); j = await r.json(); a = j.get("a")
    if a == "arena": S.set("arena_off", not j.get("v")); S.log("owner", "एजेंट मुकाबला: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "lib": S.set("lib_off", not j.get("v")); S.log("owner", "एजेंट लाइब्रेरी " + ("चालू" if j.get("v") else "बंद"))
    elif a == "ask_first": E.setc(ask_first=bool(j.get("v"))); S.log("owner", "सौदे से पहले पूछना " + ("चालू" if j.get("v") else "बंद"))
    elif a == "envir_gate": S.set("envir_gate", bool(j.get("v"))); S.log("owner", "कमज़ोर तेज़ी या अनिश्चित वातावरण में शेयर की नई ख़रीद पर रोक " + ("चालू" if j.get("v") else "बंद"))
    elif a == "ten_off": S.set("ten_off", not j.get("v")); S.log("owner", "10 साल वाली टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "momo_off": S.set("momo_off", not j.get("v")); S.log("owner", "Compression और 5-10 दिन Momentum टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "wave_off": S.set("wave_off", not j.get("v")); S.log("owner", "Momentum टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "idx50_off": S.set("idx50_off", not j.get("v")); S.log("owner", "NIFTY-SENSEX इंजन: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "idx50_close": return dict(ok=True, say=await run_in_threadpool(E.i50.close, j.get("id")))
    elif a == "greek_on":
        try: E.greek.turn(str(j.get("k")), bool(j.get("v")))
        except ValueError as e: raise HTTPException(400, str(e))
    elif a == "algo_on":
        try: E.algo.turn(j.get("k"), bool(j.get("v")))
        except (ValueError, TypeError) as e: raise HTTPException(400, str(e))
    elif a in ("algo_off", "algo_auto_off"): S.set(a, not j.get("v")); E.algo.vc = {}; S.log("owner", ("Algo विभाग, Paper खाता: नए सौदे " if a == "algo_off" else "Algo विभाग, अपने आप चुनाव ") + ("चालू" if j.get("v") else "बंद"))
    elif a == "algo_close": return dict(ok=True, say=await run_in_threadpool(E.algo.close, j.get("id"), "ALGO2" if j.get("b") == 2 else None))
    elif a == "greek_off": S.set("greek_off", not j.get("v")); S.log("owner", "Greeks की algo टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "greek_close": return dict(ok=True, say=await run_in_threadpool(E.greek.close, j.get("id")))
    elif a == "play_off": S.set("play_off", not j.get("v")); S.log("owner", "रणनीति टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "dec5_off": S.set("dec5_off", not j.get("v")); S.log("owner", "डिसीजन कैंडल टीम, 5 मिनट: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "hunt_off": S.set("hunt_off", not j.get("v")); S.log("owner", "Setup शिकारी टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "hunt_close": return dict(ok=True, say=await run_in_threadpool(E.hunt.close, j.get("id")))
    elif a == "dec5_close": return dict(ok=True, say=await run_in_threadpool(E.dec5.close, j.get("id")))
    elif a == "dec_off": raise HTTPException(400, "डिसीजन कैंडल अब 5 मिनट की है; 15 मिनट वाली टीम बंद है")
    elif a == "dec_close": return dict(ok=True, say=await run_in_threadpool(E.dec.close, j.get("id")))
    elif a == "omom_off": S.set("omom_off", not j.get("v")); S.log("owner", "ऑप्शन Momentum टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "trio_off": S.set("trio_off", not j.get("v")); S.log("owner", "तीन जोड़ियों वाली टीम: नए सौदे " + ("चालू" if j.get("v") else "बंद"))
    elif a == "school_off": S.set("school_off", not j.get("v")); S.log("owner", "दिन के अंदर की ट्रेनिंग " + ("चालू" if j.get("v") else "बंद"))
    elif a == "train_off": S.set("train_off", not j.get("v")); S.log("owner", "पुराने भाव पर अभ्यास " + ("चालू" if j.get("v") else "बंद"))
    elif a == "rule":
        import train as TR
        k, f = str(j.get("k", "*")), str(j.get("f", "")); v = TR.clean(f, j.get("v"))
        if k != "*" and k not in E.arena.R or v is None: raise HTTPException(400, "यह मान सीमा से बाहर है")
        E.train.put([k], {f: v}, "बटन से"); return dict(ok=True, say=TR.say(f, v))
    elif a == "deal":
        try: return out(dict(ok=True, m=await run_in_threadpool(E.deal.make, str(j.get("s", "")).upper()[:20], TR_kind(j.get("k")), int(j.get("n") or 1))))
        except ValueError as e: raise HTTPException(400, str(e))
        except HTTPException: raise
        except Exception as e: raise HTTPException(400, f"NSE से भाव नहीं आया ({type(e).__name__})। थोड़ी देर में दोबारा देखें")
    elif a == "deal_take":
        ok, w = await run_in_threadpool(E.deal.take, str(j.get("s", "")).upper()[:20], TR_kind(j.get("k")), int(j.get("n") or 1), j.get("legs"), j.get("sure") is True); S.log("owner", f"सौदा बनाएँ: {w}"[:200])
        if not ok: raise HTTPException(400, w)
        return dict(ok=True, say=w)
    elif a == "hedge":
        b = j.get("b")
        if b == "take": ok, w = await run_in_threadpool(E.hedge.take, "BANKNIFTY" if j.get("s") == "BANKNIFTY" else "NIFTY", str(j.get("code", ""))[:20])
        elif b == "close": ok, w = await run_in_threadpool(E.hedge.close, int(j.get("id") or 0))
        elif b in ("off", "kill"): S.set("hedge_" + b, bool(j.get("v"))); ok, w = True, "हेजिंग विभाग: " + (("अपने आप सौदे रुके" if j.get("v") else "अपने आप सौदे चालू") if b == "off" else ("Kill Switch चालू, सब बंद होगा" if j.get("v") else "Kill Switch हटा"))
        else: raise HTTPException(400, "अनजान आदेश")
        S.log("owner", w[:200])
        if not ok: raise HTTPException(400, w)
        return dict(ok=True, say=w)
    elif a == "kill":
        x = str(j.get("s", "")).upper().strip()[:20]; L = [y for y in (S.get("kill_syms") or []) if y != x]; S.set("kill_syms", (L + [x])[-50:] if j.get("v") and x else L); return dict(ok=True, say=f"{x} में नए सौदे {'रोक दिए' if j.get('v') else 'फिर चालू'}")
    elif a == "answer": return dict(ok=True, say=await run_in_threadpool(E.answer, int(j.get("id") or 0), bool(j.get("v"))))
    elif a == "undo": return dict(ok=True, say=await run_in_threadpool(E.undo, int(j.get("id") or 0)))
    elif a == "pick":
        try: E.desk.lib.pick(str(j.get("u", ""))[:300], bool(j.get("v")))
        except ValueError as e: raise HTTPException(400, str(e))
    else: raise HTTPException(400, "अनजान आदेश")
    return dict(ok=True)
@app.post("/api/bars16")
async def bars16(r: Request):
    """The owner's own daily prices of the sixteen markets, as CSV. {"off": true} goes back to the free source."""
    same(r); user(r)
    if int(r.headers.get("content-length") or 0) > 4000000: raise HTTPException(413, "फ़ाइल 4 MB से छोटी रखें")
    j = await r.json(); import multi as MU
    if j.get("off"): MU.bars().drop(); say = "आपकी CSV हटाई; अब मुफ़्त स्रोत के भाव"
    else:
        try: L = await run_in_threadpool(MU.load_csv, str(j.get("t", ""))[:4000000])
        except ValueError as e: raise HTTPException(400, str(e))
        n = {}
        for x in L: n[x[1]] = n.get(x[1], 0) + 1
        MU.bars().replace(L); few = [s for s, k in n.items() if k < 260]; say = f"{len(L):,} भाव, {len(n)} बाज़ार जुड़े" + (f"। {', '.join(few)} में 260 दिन से कम हैं, इसलिए वे अभी इस्तेमाल नहीं होंगे" if few else "")
    (E.ic.R.get("multi") or {}).pop("hr", None); S.log("owner", "16 बाज़ार: " + say); return dict(ok=True, say=say + "। अगले हिसाब में दिखेगा")
@app.get("/api/dhan")
def dhan_view(r: Request): user(r); return out(E.dn.view())
@app.post("/api/dhan")
def dhan_put(r: Request, j: dict = Body(...)):
    """The owner's Dhan key, typed by him on his own screen. It is checked with Dhan, kept in its own file and never sent back."""
    same(r); user(r)
    if j.get("off"): return dict(ok=True, say=E.dn.drop())
    limited(r)
    try: say = E.dn.auto(j.get("cid", ""), j.get("pin", ""), j.get("totp", "")) if j.get("auto") is True else E.dn.put(j.get("cid", ""), j.get("tok", "")); E.err.pop("MCX भाव", None); return dict(ok=True, say=say)
    except ValueError as e: FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(400, str(e))
@app.get("/api/real")
def real_view(r: Request, q: str = ""): user(r); return out(dict(rows=E.real.n.find(q[:60])) if q else E.real.view())
@app.post("/api/real")
def real_do(r: Request, j: dict = Body(...)):
    """His own orders at Dhan. Opening the day's lock and writing the fixed address need his password; each order needs the ticket he has just seen."""
    same(r); user(r); a, R = j.get("a"), E.real
    if a in ("unlock", "register", "px"):
        limited(r); k = S.get("pw")
        if not k or not hmac.compare_digest(pw(str(j.get("pw", ""))[:200], k[0]), k[1]): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "पासवर्ड सही नहीं है")
    try:
        if a == "check": return out(dict(ok=True, v=R.ticket(j)))
        if a == "unlock": w = R.unlock(True)
        elif a == "lock": w = R.unlock(False)
        elif a == "register": w = R.register()
        elif a == "px": w = R.setpx(j.get("line", ""))
        elif a == "go": w = R.go(j.get("t"))
        elif a == "close": w = R.close(j.get("id") or 0)
        elif a == "stop": w = R.tighten(j.get("id") or 0, j.get("px"))
        else: raise ValueError("अनजान आदेश")
    except (ValueError, RL.No, RL.Unknown) as e: raise HTTPException(400, str(e) or "Dhan से जवाब नहीं आया")
    return dict(ok=True, say=w)
@app.get("/api/angel")
def angel_view(r: Request): user(r); return out(E.an.view())
@app.post("/api/angel")
def angel_put(r: Request, j: dict = Body(...)):
    """The owner's Angel One sign-in, typed by him on his own screen. It is checked with Angel One, kept in its own file and never sent back."""
    same(r); user(r)
    if j.get("off"): return dict(ok=True, say=E.an.drop())
    limited(r)
    try: return dict(ok=True, say=E.an.put(j.get("key", ""), j.get("cid", ""), j.get("pin", ""), j.get("totp", ""), j.get("auto") is True, j.get("px", "")))
    except ValueError as e: FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(400, str(e))
@app.get("/api/backup")
def backup(r: Request):
    """The owner's own copy of all records, without password or sign-in data. The feed key does not open this."""
    user(r); p = E.cx.backup(); return FileResponse(p, media_type="application/octet-stream", filename=f"Intelligent-Trading-{time.strftime('%Y-%m-%d')}.db")
LINE = "curl -fsSL https://raw.githubusercontent.com/15mj66-vir/Cir/intelligent-ai-trading/deploy/india.sh | sudo bash -s -- {} {}"
@app.post("/api/move")
def move_start(r: Request):
    """The line the owner pastes on his new server. It carries a key to all his records, so it is made only on his order and dies in two hours."""
    same(r); user(r); limited(r); return dict(line=LINE.format(str(r.base_url).rstrip("/"), MV.start(S)), min=MV.TTL // 60)
def mover(r):
    limited(r); return r.headers.get("x-move", "")
@app.get("/api/move/data")
def move_data(r: Request):
    if not MV.check(S, mover(r), use=True): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "code पुराना या गलत है। ऐप से नया बनाएँ।")
    p = MV.pack(DATA, dict(IAT_FEED=FEED)); return FileResponse(p, media_type="application/gzip", background=BackgroundTask(shutil.rmtree, os.path.dirname(p), True))
@app.post("/api/move/done")
def move_done(r: Request, j: dict = Body(...)):
    """The new server says it is running. Only then does this one stop; the restart that follows finds the note and sends every visitor on."""
    if not MV.check(S, mover(r)): FAIL.setdefault(ip(r), []).append(time.time()); raise HTTPException(403, "code पुराना या गलत है")
    try: MV.done(DATA, S, j.get("url"))
    except ValueError as e: raise HTTPException(400, str(e))
    threading.Timer(1.5, lambda: os._exit(1)).start(); return dict(ok=True)
FILES = {"": ("index.html", "text/html; charset=utf-8"), "app.js": ("app.js", "text/javascript"), "agents.js": ("agents.js", "text/javascript"), "intel.js": ("intel.js", "text/javascript"), "pre.js": ("pre.js", "text/javascript"), "morn.js": ("morn.js", "text/javascript"), "envir.js": ("envir.js", "text/javascript"), "chart.js": ("chart.js", "text/javascript"), "htf.js": ("htf.js", "text/javascript"), "idx50.js": ("idx50.js", "text/javascript"), "algo.js": ("algo.js", "text/javascript"), "dept.js": ("dept.js", "text/javascript"), "anal.js": ("anal.js", "text/javascript"), "foot.js": ("foot.js", "text/javascript"), "lwc.js": ("lwc.js", "text/javascript"), "control.js": ("control.js", "text/javascript"), "both.js": ("both.js", "text/javascript"), "hedge.js": ("hedge.js", "text/javascript"), "lists.js": ("lists.js", "text/javascript"), "real.js": ("real.js", "text/javascript"), "voice.js": ("voice.js", "text/javascript"), "app.css": ("app.css", "text/css"), **{f: (f, "image/png") for f in ("app-192.png", "app-512.png", "app-mask.png")}, **{f: (f, "font/woff2") for f in ("anek-deva.woff2", "anek-latin.woff2")}, "sw.js": ("sw.js", "text/javascript"), "manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"), "icon-192.png": ("icon-192.png", "image/png"), "icon-512.png": ("icon-512.png", "image/png"), "apple-touch-icon.png": ("apple-touch-icon.png", "image/png")}
@app.post("/mcp/{key}")
async def mcp(key: str, r: Request):
    if not secrets.compare_digest(key.encode(), FR.door(S).encode()): raise HTTPException(404, "नहीं मिला")
    b = await r.body()
    if len(b) > 20000: raise HTTPException(413)
    try: m = json.loads(b)
    except ValueError: raise HTTPException(400)
    if not isinstance(m, dict): raise HTTPException(400)
    x = FR.mcp(E.ic, m)
    if x is None: return Response(status_code=202)
    if m.get("method") == "tools/call": S.set("mcp_n", (S.get("mcp_n") or 0) + 1)
    return JSONResponse(x)
@app.get("/{p}")
def files(p: str):
    if p not in FILES: raise HTTPException(404, "नहीं मिला")
    return FileResponse(os.path.join(HERE, "web", FILES[p][0]), media_type=FILES[p][1])
app.get("/")(lambda: files(""))
