"""The ten parameters of the market environment (27 Dec 2026)."""
import datetime as dt, json, time
import numpy as np, pytest
import data as D, envir as V, room as R, test_room as TR
from test_iat import E, Clock
N = 430; DAY = dt.date(2026, 12, 28).toordinal()
def path(g, s=.006, n=N, seed=1): c = 100 * np.cumprod(1 + g + np.random.default_rng(seed).normal(0, s, n)); o = np.r_[c[0], c[:-1]]; return [o, np.maximum(o, c) * 1.003, np.minimum(o, c) * .997, c]
def shares(g, m=160, seed=2):
    r = np.random.default_rng(seed); C = 100 * np.cumprod(1 + g + r.normal(0, .012, (m, N)), 1); S = (["IT", "Auto", "Metal", "FMCG", "Realty", "Power", "Capital Goods", "Pharma और Healthcare"] * m)[:m]; return V.inner(C, np.ones((m, N), bool), r.uniform(1e8, 2e8, (m, N)), S)
def world(g, last=DAY - 1): d = np.arange(last - N + 1, last + 1); return {y: (d, path(-g if y in ("^VIX", "DX-Y.NYB") else g, seed=i)[3]) for i, y in enumerate(V.WORLD)}
def facts(g=.002, gs=None, vix=None, **k): return {**dict(nf=path(g), bn=path(g, seed=3), vix=np.full(N, 14.) + np.sin(np.arange(N)) if vix is None else vix, w=world(g), day=DAY, gift=dict(lead=.5 if g > 0 else -.5, by="GIFT Nifty")), "in": shares(g if gs is None else gs), **k}
def test_all_ten_speak_and_a_strong_market_is_named():
    F = facts(themes=[dict(n="तेल", c=3, st=-1)], fo=dict(LB=80, SB=20, SC=30, LU=10), term=[12., 14.]); r = V.read(F); assert set(r) == set(V.P) and all(r.values()) and "_err" not in F and all(x["w"] for x in r.values()); j = V.judge(r); assert j["env"] == "SB" and j["s"] > .2 and not j["dn"] and V.side(j, 1) == 1 and V.side(j, -1) == -1 and V.side(j, 0) == 0; json.dumps([r, j])
    j = V.judge(V.read(facts(-.002))); assert j["env"] == "SR" and j["s"] < -.2 and V.side(j, -1) == 1 and V.side(j, 1) == -1
def test_index_up_with_most_shares_falling_is_weak():
    j = V.judge(V.read(facts(.002, -.002))); assert j["env"] == "WB" and j["con"][0].startswith("NIFTY ऊपर") and V.side(j, 1) == 1 and V.side(j, 1, True) == -1
def test_a_jump_of_fear_comes_before_everything():
    v = np.r_[np.full(N - 1, 14.), 19.]; r = V.read(facts(vix=v)); assert r["vx"]["sc"] is None and r["vx"]["x"]["k"] == "sp" and V.judge(r)["env"] == "HV"
def test_nothing_of_the_coming_day_is_used():
    F = facts(); w = world(.002, DAY + 3); F["w"] = {y: (d, np.where(d >= DAY, c * 3, c)) for y, (d, c) in w.items()}; cut = {y: (d[d < DAY], c[d < DAY]) for y, (d, c) in F["w"].items()}; assert V.read(dict(F)) == V.read(dict(F, w=cut)); assert V.upto(world(.001, DAY - 30), "^GSPC", DAY) is None          # a market silent for a month is not read
def test_missing_is_missing_not_zero():
    F = facts(gift=None); F["w"] = {}; r = V.read(F); assert r["us"] is r["az"] is r["gl"] is r["gf"] is None; j = V.judge(r); assert j["cov"] < 60 and "us" not in j["w"]; r["di"] = None; assert V.judge(r)["env"] == "HV"
def test_repeated_information_shares_its_weight():
    w = V.weights([[1, 1, 0], [1, 1, 0], [0, 0, 1]]); assert w[0] + w[1] == pytest.approx(w[2]) and sum(V.EV["w"].values()) == pytest.approx(1, abs=.01); assert ["bw", "se", V.EV["rho"]["bw"]["se"]] in V.judge(V.read(facts()))["dup"]
def test_inner_uses_the_past_only():
    r = np.random.default_rng(4); C = 100 * np.cumprod(1 + r.normal(0, .01, (80, 300)), 1); T = r.uniform(1e8, 2e8, C.shape); U = np.ones(C.shape, bool); S = ["IT"] * 40 + ["Auto"] * 40; a = V.inner(C, U, T, S); C2 = C.copy(); C2[:, 250:] *= 2; b = V.inner(C2, U, T, S)
    for k in a:
        for x, y in ([(a[k], b[k])] if not isinstance(a[k], dict) else [(a[k][s], b[k][s]) for s in a[k]]): assert np.array_equal(x[:250], y[:250]), k
    assert a["ad"][5] + a["de"][5] == 80 and a["a200"][100] == 50          # no 200-day average yet
def test_choppiness_and_term():
    assert V.chop(*path(.01, .0001)[1:]) < 38 < V.chop(np.full(30, 101.), np.full(30, 99.), np.full(30, 100.)); up = dt.date(2026, 12, 24)
    def row(e, k, t, v, q): from_ = V.DK; f = lambda x: .5 * (1 + V.math.erf(x / 2 ** .5)); T = q / 365; d = (V.math.log(100 / k) + (.06 + v * v / 2) * T) / (v * T ** .5); b = d - v * T ** .5; p = 100 * f(d) - k * V.math.exp(-.06 * T) * f(b); return dict(FinInstrmTp="IDO", TckrSymb="NIFTY", XpryDt=e, StrkPric=k, OptnTp=t, ClsPric=p if t == "CE" else p - 100 + k * V.math.exp(-.06 * T))
    R_ = [row((up + dt.timedelta(q)).isoformat(), 100., t, v, q) for q, v in ((1, .5), (5, .1), (33, .14)) for t in ("CE", "PE")]; assert V.lots(R_, 100., up) == [10., 14.] and V.lots([], 100., up) is None
def ready(E, env="WB"):
    E.env.r = dict(day=E.env.target().isoformat(), upto="2026-12-24", at=time.time(), R={k: None for k in V.P}, J=dict(env=env, n=V.ENV[env], do=V.DO[env], s=.2, conf=50, con=[])); return E.env
def test_report_and_the_owners_switch(E):
    d = ready(E); a = d.report("AAA", 1, "move"); assert a["v"] == -1 and a["ok"] and d.report("AAA", -1, "fall")["ok"]; E.s.set("envir_gate", True); assert not d.report("AAA", 1, "move")["ok"] and not d.report("AAA", 1, "dip")["ok"] and d.report("AAA", 1, "x")["ok"] and d.report("AAA", -1, "fall")["ok"]; ready(E, "SB"); assert d.report("AAA", 1, "move")["ok"] and d.report("AAA", 1, "move")["v"] == 1
    d.r["day"] = "2026-12-20"; assert d.report("AAA", 1, "move") is None; d.r = None; assert d.report("AAA", 1) is None and d.brief() is None; json.dumps(d.view()); json.dumps(d.health())
def test_the_meeting_hears_it(tmp_path, monkeypatch):
    monkeypatch.setattr(R.Room, "fear", lambda self: [12., 15.]); e = TR.eng(tmp_path, dict(UP=(*path(.002, .008), np.random.default_rng(9).uniform(1e5, 2e5, N)))); e.ctx = dict(sector={}); e.arena.ix = None; e.env = V.Dept(e); m = e.room.meet("UP", 1, "momentum"); assert m["ok"] and m["en"] is None
    e.env.r = dict(day=e.env.target().isoformat(), at=time.time(), R={}, J=dict(env="HV", n=V.ENV["HV"], do=V.DO["HV"], s=0, conf=9, con=[])); m = e.room.meet("UP", 1, "momentum"); assert m["ok"] and m["en"]["v"] == -1 and any("10 पैरामीटर" in a for a, _ in m["talk"]); e.s.set("envir_gate", True); m = e.room.meet("UP", 1, "momentum"); assert not m["ok"] and "वातावरण" in m["why"]; json.dumps(m)
def test_todays_session_can_take_its_yes_back(E, monkeypatch):
    d = ready(E, "SB"); monkeypatch.setattr(D, "nse_open", lambda n=None: True); E.arena.ix = dict(at=time.time(), rows=[dict(n="NIFTY 50", ch=-1.2, up=5, dn=45), dict(n="NIFTY 500", ch=-1.4, up=90, dn=410)]); assert d.now()["bad"] and d.report("AAA", 1, "move")["v"] == 0
def test_evidence_on_the_screen_is_the_study():
    g = V.EV["gate"]; assert all(g[k]["ab"][i]["bad"]["avg"] < g[k]["ab"][i]["rest"]["avg"] for k in ("move", "dip") for i in (0, 1)) and g["move"]["ab"][0]["lo"] < 0 < g["move"]["ab"][1]["lo"] and all(V.EV["env"]["HV"][i]["day"] > V.EV["all"][i]["day"] for i in (0, 1))
def test_the_screen_is_served():
    """Every script the page names must be in the server's list, or the screen stays empty."""
    import os, re; h = V.HERE; page = open(os.path.join(h, "web/index.html")).read(); app = open(os.path.join(h, "app.py")).read(); sw = open(os.path.join(h, "web/sw.js")).read(); J = re.findall(r'src="/([a-z0-9]+\.js)"', page); assert "envir.js" in J and all(f'"{j}": ("{j}"' in app and f'"/{j}"' in sw for j in J)
