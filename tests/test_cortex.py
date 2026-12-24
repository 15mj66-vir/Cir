"""The inside of the agents: permissions, messages, negotiation, graph, exams, seal, backup and the inventor."""
import datetime as dt, json, os, sys, threading, time
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import arena as AR, cortex as CX, data as D, engine as EN, evolve as EV, quant as Q
@pytest.fixture
def E(tmp_path): return EN.Engine(str(tmp_path), live=False)
def add(E, k="momentum", R=1., reg="तेज़ी", **z):
    p = dict(agent=k, mkt="EQ", sym="AAA", label="AAA", e=100., q=10, stop=95., s0=95., best=101., atr=2., px=100 + 5 * R, fee=1., day="2026-12-01", xd="2026-12-02", R=R, r0=50., pnl=50. * R, xw="x", why="y", reg=reg, unit="शेयर"); p.update(z); return E.s.addpos(p, "ARENA", "CLOSED")

def test_a_real_order_is_never_permitted(E): assert all(E.cx.may(k, a) for k in E.arena.R for a in ("live_order", "order", "raise_limit", "", "transfer")) and all(E.cx.may(k, "paper_sell") is None for k in E.arena.R)
def test_an_agent_stays_in_its_market(E):
    m = E.cx.may; assert m("momentum", "paper_buy", "EQ", "AAA") is None and m("momentum", "paper_buy", "COM", "GC=F") and m("c_d55_long", "paper_buy", "EQ", "AAA") and m("nobody", "paper_buy", "EQ", "AAA"); B = E.arena.books()
    assert "अनुमति नहीं" in E.arena.buy("momentum", "COM", "GC=F", "सोना", 100., 95., 2., "", B) and not E.arena.P()
def test_failed_exam_stops_buying_but_not_leaving(E):
    E.cx.X = dict(exam=dict(rows=dict(momentum=dict(ok=3, n=4, c=[dict(n="जाँच", ok=False)])))); B = E.arena.books(); assert "परीक्षा" in E.arena.buy("momentum", "EQ", "AAA", "AAA", 100., 95., 2., "", B); assert E.arena.buy("nr7", "EQ", "AAA", "AAA", 100., 95., 2., "", B) is None
    p = E.arena.P()[0]; E.cx.X["exam"]["rows"]["nr7"] = dict(ok=0, n=4, c=[]); E.arena.sell(p, 94., "stop"); assert not E.arena.P()
def test_every_agent_passes_its_exam_and_the_exam_buys_nothing(E):
    x = E.cx.exam(); bad = {k: r for k, r in x["rows"].items() if r["ok"] < r["n"]}; assert not bad and set(x["rows"]) == set(E.arena.R) and x["inj"]["caught"] == x["inj"]["of"] and not x["inj"]["wrong"] and not E.arena.P()
def test_exam_finds_a_corrupt_memory_and_a_bad_plan(E, monkeypatch):
    b = E.arena.books; monkeypatch.setattr(E.arena, "books", lambda: {k: {**v, "eq": v["eq"] + (500 if k == "nr7" else 0)} for k, v in b().items()}); E.s.set("arena_plan", dict(x=dict(vcp=[dict(s="A", c=100., a=90.)]))); r = E.cx.exam()["rows"]; f = lambda k: [c["n"] for c in r[k]["c"] if not c["ok"]]; assert f("nr7") == ["याददाश्त"] and f("vcp") == ["योजना"]
def test_messages_carry_all_fields_and_expire(E):
    i = E.cx.send("scout", "judge", "t1", "answer", "हाँ", ref="AAA", ev="volume 2", conf=.8, ttl=60); m = E.cx.inbox("judge", "t1")[0]; assert m["id"] == i and all(m[k] is not None for k in ("frm", "dst", "task", "at", "exp", "ref", "ev", "conf", "risk", "ver")); E.s.x("UPDATE msgs SET exp=?", time.time() - 1); assert not E.cx.inbox("judge")
    for bad in (("बाहरी", "judge", .5), ("scout", "बाहरी", .5), ("scout", "judge", 2)):
        with pytest.raises(ValueError): E.cx.send(bad[0], bad[1], "t", "x", "y", conf=bad[2])
def test_a_veto_travels_as_a_message(E):
    E.cx.talk("t2", "AAA", [["खोजी", 1, "x"], ["चार्ट", 1, "x"], ["ख़बर", -9, "नतीजे"]], "rejected", "रोका"); assert [m["kind"] for m in E.s.q("SELECT * FROM msgs WHERE dst='judge' AND risk=1")] == ["veto"] and E.cx.inbox(CX.OWNER)[0]["kind"] == "decision"
def test_negotiation_only_shrinks(E):
    for _ in range(30): add(E, R=-1.)
    B = E.arena.books(); G = E.cx.bids(B); assert G and all(0 <= x["got"] <= 1 for x in G) and sum(x["ask"] and x["got"] for x in G) <= 3.3 and all(x["k"] != "chief" for x in G)
def test_agent_knows_the_market_it_is_bad_in(E, monkeypatch):
    monkeypatch.setattr(E.cx, "regime", lambda: "मंदी"); [add(E, R=-1., reg="मंदी") for _ in range(9)]; [add(E, R=2., reg="तेज़ी") for _ in range(9)]; assert E.cx.self_view("momentum")["k"] == .5; monkeypatch.setattr(E.cx, "regime", lambda: "तेज़ी"); assert E.cx.self_view("momentum")["k"] == 1
def test_contradiction_is_settled_by_evidence(E):
    f = E.cx.fact; f("A", "r", "b", .5, 100, "x"); f("A", "r", "b", -.2, 10, "y"); q = lambda s: E.s.q("SELECT v FROM edges WHERE st=?", s); assert q("active")[0]["v"] == .5 and q("disputed")[0]["v"] == -.2
    f("A", "r", "b", -.3, 300, "z"); assert q("active")[0]["v"] == -.3 and q("superseded")[0]["v"] == .5 and len(q("active")) == 1
def test_graph_says_who_stops_with_a_source(E): i = E.cx.impact("src:book"); assert "ag:" + E.arena.R["micro"]["n"] in i and "ag:" + E.arena.R["c_d55_long"]["n"] not in i and len(E.cx.impact("src:eod")) > 30
def test_seal_shows_a_changed_and_a_missing_record(E):
    for i in range(5): E.s.log("x", f"n{i}")
    E.cx.seal(); E.s.log("x", "n9"); E.cx.seal(); assert E.cx.verify()["ok"]; k = E.s.q("SELECT id,text FROM audit")[2]; E.s.x("UPDATE audit SET text='बदला' WHERE id=?", k["id"]); assert not E.cx.verify()["ok"]; E.s.x("UPDATE audit SET text=? WHERE id=?", k["text"], k["id"]); assert E.cx.verify()["ok"]; E.s.x("DELETE FROM audit WHERE id=?", k["id"]); assert not E.cx.verify()["ok"]
def test_backup_restores_a_lost_server(E, tmp_path):
    add(E, R=2.); E.arena.buy("nr7", "EQ", "BBB", "BBB", 100., 95., 2., "", E.arena.books()); E.s.set("pw", ["salt", "hash"]); E.s.x("INSERT INTO sess VALUES('h',9e9)"); p = E.cx.backup(); r = E.cx.restore_test(p); assert r["ok"] and r["n"] == 2
    d = tmp_path / "new"; d.mkdir(); os.replace(p, d / "iat.db"); F = EN.Engine(str(d), live=False); a, b = F.arena.books(), E.arena.books(); assert all(abs(a[k]["eq"] - b[k]["eq"]) < .01 for k in b) and F.arena.P()[0]["sym"] == "BBB" and not F.s.get("pw") and not F.s.q("SELECT * FROM sess")
def test_causes_of_a_loss():
    b = dict(mkt="EQ", e=100., s0=95., q=10, r0=50., R=-1., best=101., fee=1., side=1); c = CX.cause; assert c({**b, "ix0": 100, "ix1": 97}) == "market" and c({**b, "R": -1.8}) == "gap" and c({**b, "best": 107.}) == "giveback" and c({**b, "ext": 4.}) == "chase" and c({**b, "fee": 30.}) == "cost" and c(b) == "nofollow" and c({**b, "best": 103.}) == "normal" and c({**b, "R": 1.}) is None
def test_information_and_lead_know_signal_from_noise():
    g = np.random.default_rng(0); x = g.normal(size=2000); assert CX.mutual(x, (x + g.normal(size=2000) > 0) * 1.) > .15 and CX.mutual(x, (g.normal(size=2000) > 0) * 1.) < .01; n = g.normal(size=400); y = np.r_[0, n[:-1]] * .5 + g.normal(size=400); assert CX.leads(n, y)["p"] < .01 and CX.leads(g.normal(size=400), y)["p"] > .01
def test_common_driver_is_not_called_a_cause():
    g = np.random.default_rng(1); z = g.normal(size=600); x = z + .3 * g.normal(size=600); y = np.r_[0, z[:-1]] + .3 * g.normal(size=600); assert CX.leads(x, y)["p"] < .01 < CX.leads(x, y, z)["p"]
def test_exchanges_that_disagree_are_quarantined(E):
    x = lambda s, c: dict(ISIN="I" + s, TckrSymb=s, ClsPric=c, TtlTrfVal=1e8); d = D.now().date(); E.cx.recon([x("A", 100), x("B", 100), {**x("A", 80), "SctySrs": "BL"}], [x("A", 100.5), x("B", 90)], d); assert E.cx.may("nr7", "paper_buy", "EQ", "A") is None and "मेल नहीं" in E.cx.may("nr7", "paper_buy", "EQ", "B")
def test_router_keeps_heavy_work_out_of_market_hours(monkeypatch):
    r = CX.Router(); monkeypatch.setattr(CX.os, "getloadavg", lambda: (0, 0, 0)); monkeypatch.setattr(D, "nse_open", lambda n=None: True); assert not r.go("a", True) and r.go("b") and not r.go("b", beat=500); monkeypatch.setattr(D, "nse_open", lambda n=None: False); assert r.go("a", True); monkeypatch.setattr(CX.os, "getloadavg", lambda: (99, 0, 0)); assert not r.go("a", True)
def test_whole_step_and_view_under_load(E):
    E.cx.step(); assert not E.cx.err; v = E.cx.view(); json.dumps(v, default=float); assert len(v["cards"]) == len(E.arena.R) and all((c["rel"] is None or 0 <= c["rel"] <= 100) and c["stage"] < 4 for c in v["cards"]); bad = []
    def go():
        try:
            for _ in range(5): E.cx.view(); E.cx.send("scout", "judge", "l", "x", "y"); E.arena.view()
        except Exception as e: bad.append(e)
    T = [threading.Thread(target=go) for _ in range(20)]; t = time.time(); [x.start() for x in T]; [x.join() for x in T]; assert not bad and time.time() - t < 60 and len(E.cx.inbox("judge", "l")) == 100
def panel(edge=0., m=160, n=430, seed=2):
    g = np.random.default_rng(seed); s = g.normal(size=(m, 1)); r = g.normal(0, .02, (m, n)) + edge * s; c = 100 * np.exp(np.cumsum(r, 1)); v = np.full((m, n), 1e6); return np.stack([c, c * 1.01, c * .99, c, v, v * c]), np.ones((m, n), bool)
def test_formulas_are_data_not_code():
    g = np.random.default_rng(0); assert all(EV.valid(EV.child(g, EV.grow(g, 3), EV.grow(g, 3))) or True for _ in range(50)) and not EV.valid("__import__('os')") and not EV.valid(["exec", "r5"]) and not EV.valid(("add", "r5")) and EV.valid(["add", "r5", ["neg", "vol"]])
    T = "r5"
    for _ in range(20): T = ("neg", T)
    assert not EV.valid(T)
def test_inventor_rejects_noise_and_finds_a_real_edge():
    a = EV.lab(*panel(0.), nulls=4, pop=30, gens=3); b = EV.lab(*panel(.004), nulls=4, pop=30, gens=3); assert not a["ok"] and b["ok"] and len(EV.today(b["T"], *panel(.004))) == EV.TOP
def test_inventor_cannot_see_the_future():
    X, U = panel(.001); F, _ = EV.terms(X, U); Y = X.copy(); Y[:, :, 400:] *= 3; G, _ = EV.terms(Y, U); assert all(np.allclose(F[k][:, :400], G[k][:, :400], equal_nan=True) for k in F)
def test_cortex_has_no_way_to_an_order(): s = open(CX.__file__).read() + open(EV.__file__).read(); assert not any(w in s for w in ("requests", "Paper(", ".place(", "eval(", "exec(", "addpos", "import broker"))

def test_lead_check_reports_every_market(E):
    g = np.random.default_rng(2); D_ = [(dt.date(2025, 1, 1) + dt.timedelta(k)).isoformat() for k in range(300)]; W = {k: dict(zip(D_, 100 * np.exp(np.cumsum(g.normal(0, .01, 300))))) for k in ("ES=F", "CL=F", "^NSEI")}; E.ml.feed.world = W; r = E.cx.causes()["rows"]; assert {x["n"] for x in r} == {"अमेरिका (S&P)", "कच्चा तेल"} and all(0 < x["p"] <= 1 for x in r)
