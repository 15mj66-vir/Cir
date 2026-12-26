"""The seven regime tools, the option checklist and momentum of every length."""
import datetime as dt, json, time
import numpy as np, pytest
import regime as G, optcheck as O, momo as M, data as D, council, wave as W
from test_iat import E, Clock
from test_ten import load, put
from test_trio import nifty
rng = np.random.default_rng(3)
def path(g, s, n=430): c = 100 * np.exp(np.cumsum(rng.normal(g, s, n))); o = np.r_[c[0], c[:-1]]; return np.maximum(o, c) * 1.003, np.minimum(o, c) * .997, c
def test_two_axes_stay_apart():
    up, dn = G.look(*path(.006, .006)), G.look(*path(-.006, .006)); assert up["st"] == 1 and dn["st"] == -1 and up["db"] > .4 > -.4 > dn["db"] and up["ts"] >= 75
    h, l, c = path(-.004, .006); r = rng.normal(-.01, .04, 25); c2 = np.r_[c, c[-1] * np.exp(np.cumsum(r))]; x = G.look(np.r_[h, c2[-25:] * 1.02], np.r_[l, c2[-25:] * .98], c2); assert x["vs"] == 2 and x["st"] == -1 and "नीचे" in G.name(x) and "तेज़" in G.name(x); json.dumps(x)
def test_nothing_from_later_candles_and_one_odd_day_changes_nothing():
    h, l, c = path(.003, .01); a, b = G.series(h[:300], l[:300], c[:300]), G.series(h, l, c)
    for k in a: assert np.allclose(a[k], b[k][:300]), k
    assert all(n >= G.HOLD for _, _, n in G.runs(b["st"], 0)[1:-1]) and G.look(h[:80], l[:80], c[:80]) is None
def test_each_tool_speaks_and_a_falling_share_is_not_bought():
    for g in (.006, -.006, 0.):
        x = G.look(*path(g, .008)); assert set(G.votes(x, 1)) == set(G.words(x)) == set(G.TOOLS) and all(v in (-1, 0, 1) for v in G.votes(x, -1).values()); r = G.report(x, 1, "move"); assert len(r["L"]) == 7 and r["ok"] == (G.grade(x) != "C")
    x = G.look(*path(-.006, .006)); assert G.grade(x) == "C" and not G.judge(x, 1, "dip")[0] and G.judge(x, -1, "fall")[0] and G.judge(x, 1, "x")[0]
def test_records_say_what_the_rule_claims():
    for k in ("move", "dip"): g = G.EV[k]["grade"]; assert all(g["A"][i]["avg"] > g["B"][i]["avg"] > g["C"][i]["avg"] for i in (0, 1)) and all(b["avg"] > a["avg"] for a, b in zip(G.EV[k]["before"], G.EV[k]["after"]))
    assert all(a["avg"] > 0 and a["avg"] > b["avg"] for a, b in [*zip(O.EV["put"], O.EV["put0"]), *zip(O.EV["call"], O.EV["call0"])]) and all(x["avg"] < 0 for x in O.EV["sell"])
def file(d, S=1000., v=.3, n=14, pcr=1., oi=9e5):
    R = []; e = (d + dt.timedelta(n)).isoformat()
    for K in range(900, 1101, 20):
        for t, cp in (("CE", 1), ("PE", -1)): R.append(dict(TckrSymb="AAA", XpryDt=e, StrkPric=str(K), OptnTp=t, ClsPric=str(O.OP.price(S, K, n / 365, v, cp)), UndrlygPric=str(S), OpnIntrst=str(oi * (pcr if cp < 0 else 1)), TtlTradgVol="500", NewBrdLotQty="100"))
    return R
def desk(E, rank=.3, **k):
    d = dt.date(2026, 12, 24); C = E.oc; C.F = dict(day=d.isoformat(), R=O.facts(file(d, **k), d)); C.N = ["AAA"]; v = np.sort(rng.uniform(.1, .5, 100)); v[-1] = np.quantile(v[:-1], rank); C.V = v[None].astype(np.float32); C.ban = (time.time() + 1e9, []); C.state = lambda s: G.look(*path(-.004, .008)); return C
def test_facts_of_the_closing_file():
    d = dt.date(2026, 12, 24); f = O.facts(file(d), d)["AAA"]; assert f["iv"] == pytest.approx(.3, abs=.01) and f["n"] == 14 and f["pcr"] == pytest.approx(1) and f["lot"] == 100 and f["oi"] > 1000
def test_put_rule_and_call_rule(E):
    C = desk(E); r = C.report("AAA", -1); assert r["ok"] and len(r["L"]) == 14 and not C.report("AAA", 1)["ok"]; json.dumps(C.view("AAA"))
    assert not desk(E, .9).report("AAA", -1)["ok"] and desk(E, .9).report("AAA", 1)["ok"] and not desk(E, pcr=1.5).report("AAA", -1)["ok"] and not desk(E, oi=100.).report("AAA", -1)["ok"]
def test_hard_reasons_stop_every_agent(E):
    C = desk(E); assert C.why("AAA", -1)[0] is None and "जानकारी" in C.why("ZZZ", -1)[0] and C.why("SENSEX", -1)[0] is None
    C.ban = (time.time() + 1e9, ["AAA"]); assert "रोक" in C.why("AAA", -1)[0]; C.ban = (time.time() + 1e9, []); E.ev = dict(AAA=[(dt.date(2026, 12, 29), "Financial Results")]); assert "नतीजे" in C.why("AAA", -1)[0]; E.ev = {}
    K = {(k, cp): dict(bid=5., ask=20., p=10., oi=1, ch=0, v=1, iv=30) for k in (1000., 980.) for cp in (1, -1)}; assert "Bid-Ask" in C.why("AAA", -1, [(1, -1, 1000.), (-1, -1, 980.)], K, 1000.)[0]
def test_evening_file_adds_one_day_and_survives_a_restart(E, tmp_path):
    C = desk(E); n = C.V.shape[1]; d = dt.date(2026, 12, 28); C.D = ["2026-12-24"]; C.add(d, O.facts(file(d, v=.4), d)); assert C.V.shape[1] == n + 1 and C.V[0, -1] == pytest.approx(.4, abs=.01) and C.F["day"] == "2026-12-28"; assert O.Check(E, str(tmp_path)).D[-1] == "2026-12-28"
def surge(n=430, k=9):
    """A steady rise, then ten sessions of a faster one: 10-session momentum begins in the best regime."""
    r = .003 + np.where(np.arange(n) < n - 90, .014, .003) * np.sin(np.arange(n) * 1.7); r[-k:] = .009; c = 100 * np.cumprod(1 + r); o = np.r_[c[0], c[:-1]]; return np.array([o, np.maximum(o, c) * 1.002, np.minimum(o, c) * .998, c, np.full(n, 4e6), c * 4e6])
def test_pace_is_measured_against_the_names_own_moves():
    c = surge()[3]; z, p = M.pace(c, 10); assert z > 2 and p > 5 and M.pace(c[:20], 10) is None and abs(M.pace(np.exp(np.cumsum(rng.normal(0, .01, 400))), 5)[0]) < 5
def test_momo_team_buys_once_with_its_own_book(E):
    X = surge(); g = [k for k in range(400, 431) if M.signal(*X[:, :k])]; assert 1 <= len(g) <= 2; X = X[:, :g[0]]; load(E, X); nifty(E, True); E.momo.evening(); p = E.s.get("momo_plan"); assert p["up"] and p["rows"][0]["k"][0] in ("M5", "M10"); put(E, p["rows"][0]["c"]); E.momo.tick(D.now()); q = E.momo.P(); assert len(q) == 1 and q[0]["r0"] <= 5000 and not E.wave.P(); assert council.side("MOMO", q[0]) == 1 and E.momo.view()["lesson"]["no"] and not E.momo.off() and not E.wave.off()
def test_reader_names_every_length_and_trades_none_that_lost(E, monkeypatch):
    c = np.exp(np.cumsum(rng.normal(0, .0003, 2500))) * 100; monkeypatch.setattr(M.D, "chart", lambda *a: dict(indicators=dict(quote=[dict(close=list(c))]))); E.room.bars = lambda s, tf="D": (list(surge()[:5]), "x"); r = E.pace.read("AAA"); assert [x["k"] for x in r["R"]] == [k for k, *_ in M.LEN] and r["R"][0]["z"] is None and all(x["z"] is not None for x in r["R"][1:]) and [x["k"] for x in r["R"] if x["on"]] == ["5d", "10d", "21d"]; json.dumps(r)
    assert all(min(e["a"]["avg"], e["b"]["avg"]) > 0 for e in M.EV["len"].values() if e["on"]) and all(max(e["a"]["avg"], e["b"]["avg"]) < 0 for k, e in M.EV["len"].items() if not e["on"] and e.get("a"))
def coil(n=430, k=30):
    """A rise, then thirty sessions in one place, then the finger is taken off the spring."""
    r = .003 + .012 * np.sin(np.arange(n) * 1.7); r[-k:] = .004 * np.sin(np.arange(k) * 2.1); r[-1] = .03; c = 100 * np.cumprod(1 + r); o = np.r_[c[0], c[:-1]]; return np.array([o, np.maximum(o, c) * 1.002, np.minimum(o, c) * .998, c, np.full(n, 4e6), c * 4e6])
def test_compression_is_seen_only_when_it_breaks_upward(E):
    X = coil(); assert M.spring(*X[:, :-1]) is None; r = M.spring(*X); assert r and r["days"] >= 12 and r["box"][1] < r["c"] and 1.5 * r["a"] <= r["c"] - r["box"][0] + 1e-6
    Y = X.copy(); Y[3, -1] = Y[3, -2] * .97; Y[2, -1] = Y[3, -1] * .998; Y[1, -1] = Y[0, -1] * 1.002; assert M.spring(*Y) is None
    load(E, X); nifty(E, False); E.momo.evening(); p = E.s.get("momo_plan"); assert not p["up"] and p["rows"][0]["k"] == ["CT"]; put(E, r["c"]); E.momo.tick(D.now()); q = E.momo.P(); assert len(q) == 1 and q[0]["r0"] <= 5000 and E.momo.view()["open"][0]["k"].startswith("कंप्रेशन")


def test_everything_the_app_reads_at_start_is_in_git():
    """27 Dec 2026: ivh.npz was left out of git by .gitignore and the live app could not start."""
    import subprocess, os, pytest
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run(["git", "ls-files"], cwd=here, capture_output=True, text=True)
    if r.returncode: pytest.skip("not a git folder")
    L = set(r.stdout.split())
    assert "ivh.npz" in L


def test_option_check_starts_without_its_file(tmp_path, monkeypatch):
    import optcheck, types
    monkeypatch.setattr(optcheck, "HERE", str(tmp_path))
    c = optcheck.Check(types.SimpleNamespace(s={}), str(tmp_path))
    assert c.rank("RELIANCE") is None and c.health()["names"] == 0
