import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, numpy as np
from test_iat import E, spin, buy, price, plan
from test_both import setup, row, bars
import both as B, data as D, train as T, quant as Q
def h(E, t): return E.train.hear(t, True)["say"]
def test_words_become_rules(E):
    for t, f, v in (("सिर्फ़ पुट के सौदे लो", "side", -1), ("सिर्फ कॉल के सौदे लो", "side", 1), ("कॉल और पुट दोनों लो", "side", 0), ("कॉल मत लो", "side", -1), ("ऑप्शन सेलिंग बंद करो", "csn", False), ("ऑप्शन सेलिंग चालू करो हेज के साथ", "psh", True), ("ऑप्शन बाइंग मत करो", "cbh", False), ("नेकेड कॉल सेलिंग चालू करो", "csn", True), ("नेकेड फ्यूचर बेचना चालू करो", "fsn", True), ("फ्यूचर बाइंग बंद करो", "fbh", False), ("एक सौदे में नुकसान 1500 से ज़्यादा मत होने दो", "cap", 1500), ("दिन में सिर्फ़ 1 सौदा लो", "max", 1), ("दिन में तीन सौदे लो", "max", 3), ("1 बजे के बाद सौदा मत लो", "t1", 1300), ("10 बजे से पहले सौदा मत लो", "t0", 1000), ("नुकसान 25 प्रतिशत होते ही काट दो", "cut", 25), ("लॉस शुरू होते ही तुरंत काटो", "cut", 10), ("ट्रेंड टूटते ही सौदा काट दो", "brk", True), ("जोखिम आधा करो", "risk", .25), ("जिसमें जीत की संभावना 60 प्रतिशत से ज़्यादा हो वही लो", "win", 60), ("परीक्षण वाले सौदे चालू करो", "trial", True), ("मार्केट की दिशा के साथ ही सौदा लो", "mkt", True), ("बाज़ार के खिलाफ सौदा मत लो", "mkt", True)):
        E.s.set("train_rules", {}); w = h(E, t); assert E.train.rules().get("*", {}).get(f, "नहीं") == v, (t, E.train.rules(), w)
def test_one_agent_two_rules_and_undo(E):
    h(E, "मौका शिकारी को बंद करो"); assert E.train.rule("hunter")["off"] and not E.train.rule("both")["off"]; h(E, "दोनों तरफ़ वाला एजेंट दिन में 1 सौदा ले और 1 बजे के बाद सौदा मत ले"); r = E.train.rule("both"); assert r["max"] == 1 and r["t1"] == 1300 and E.train.rule("fno")["max"] == T.BASE["max"]; E.train.undo(); assert E.train.rule("both")["max"] == T.BASE["max"] and E.train.rule("hunter")["off"]; h(E, "सब एजेंटों के नियम हटाओ"); assert E.train.rules() == {}
def test_risk_never_goes_up(E): w = h(E, "जोखिम 2 प्रतिशत करो"); assert "0.5%" in w and E.train.rules() == {} and T.clean("risk", .6) is None and T.clean("cut", 101) is None and T.clean("zzz", 1) is None
def test_unknown_order_is_said_so(E): assert "नहीं बदल पाया" in h(E, "चाँद देखकर काम करो") and E.train.rules() == {} and E.s.get("train_log")[0]["ok"] is False
def test_plan_of_days(E): assert "20 दिन" in h(E, "एजेंटों को 20 दिन की ट्रेनिंग दो") and E.s.get("train_plan")["days"] == 20; h(E, "2 महीने की ट्रेनिंग दो"); assert E.s.get("train_plan")["days"] == 60 and E.train.view()["plan"]["day"] == 1
def test_voice_reaches_training(E): assert "दिन में ज़्यादा से ज़्यादा 1" in E.voice.run("एजेंट दिन में 1 सौदा लें")["say"]; assert "रोक दिए" in E.voice.run("एजेंट बंद करो")["say"] and E.arena.off(); assert E.voice.run("#train:सिर्फ पुट के सौदे लो")["go"] == "control"
def test_rules_stop_real_entries(E):
    setup(E, False, 95.); r = row(E); c = r["C"][0]; E.train.put(["both"], dict(side=1), "x"); assert E.both.enter(r, c)[0] is None; E.train.put(["both"], dict(side=0, off=True), "x"); assert "रोका" in E.both.enter(r, c)[1]; E.s.set("train_rules", {}); assert E.both.enter(r, c)[0]
def test_no_trade_on_an_estimate(E):
    E.vix = 14.; r = dict(s="SENSEX", n="SENSEX", kind="I"); c = dict(st="नीचे टूटा", d=-1, side="PUT", k="x", g="g"); E.arena.fo = dict(L={}); assert "असली भाव" in E.both.enter(r, c)[1] and "असली भाव" in E.both.enter(dict(s="GC=F", n="Gold", kind="M"), c)[1]; assert "असली भाव" in E.arena.buy("c_supertrend_long", "COM", "GC=F", "सोना", 100., 95., 2., "x", E.arena.books())
def test_bankex_is_monthly(): X = B.Both.expiry; assert X("BANKEX", dt.date(2027, 1, 1)) == dt.date(2027, 1, 28) and X("SENSEX", dt.date(2027, 1, 1)) == dt.date(2027, 1, 7)
def test_hedged_sale_accounts(E):
    C = setup(E, False, 95.); r = row(E); pid, w = E.both.enter(r, dict(st="नीचे टूटा", d=-1, side="CALL बिक्री", sell=True, form="sell", k="नीचे टूटा|SELL|S", win=70, avg=.03)); assert pid, w
    p = next(p for p in E.s.pos("ARENA", "OPEN") if p["id"] == pid); a, b = p["legs"]; assert a[0] == -1 and b[0] == 1 and a[1] == b[1] == 1 and b[2] > a[2] > 95 and p["e"] < 0 and p["ml"] <= 10000 and p["mg"] > 0 and abs(E.arena.pnl(p) + p["fee"]) < 1e-6
    p["px"] = 0.; assert abs(E.arena.pnl(p) - p["mg"]) < 1; p["px"] = -(b[2] - a[2]); assert abs(E.arena.pnl(p) + p["ml"]) < 1 and "बिक्री" in p["label"] and abs(p["pre"]["ml"] - p["ml"]) < 2
def breakdown(E):
    E.train.regime = lambda: 0; setup(E, False, 95.); f = bars(False); E.S["feats"]["SBIN"] = E.arena.feats["SBIN"] = f; E.arena.q["SBIN"].update(p=95., hi=101., lo=94.8, o=100.9, vol=5e6)
def test_breakdown_is_taken_only_near_the_close(E):
    breakdown(E); got = []; E.both.take = lambda r, c, tag, quiet=False: (got.append((r["s"], c["d"], c["st"], c["form"])), (True, ""))[1]
    def now(h, m): E.clock.t = E.clock.t.replace(hour=h, minute=m); E.arena.q["SBIN"].update(at=E.clock.t.timestamp()); E.both.tick(E.clock.now())
    now(11, 0); assert not got; now(14, 35); assert got == [("SBIN", -1, T.BD, "sell")]; now(14, 40); assert len(got) == 1
    got.clear(); E.s.set("both_done", None); E.train.put(["both"], dict(sell=False), "x"); now(14, 45); assert not got          # the bought form lost over ten years and is out of the plan
    E.s.set("train_rules", {}); E.s.set("plan", {**E.s.get("plan"), "breadth": .3}); now(14, 55); assert not got          # weak market
def test_live_words_match_the_retest():
    n = 260; rng = np.random.default_rng(5); c = 100 * np.exp(np.cumsum(rng.normal(-.0005, .02, n))); o = c * (1 + rng.normal(0, .006, n)); h = np.maximum(o, c) * 1.008; l = np.minimum(o, c) * .992; v = rng.lognormal(12, .6, n); hit = set()
    for i in range(150, n): S = T.setups(*(x[:i] for x in (o, h, l, c)), Q.features(*(x[:i] for x in (o, h, l, c, v)))); hit |= {a for a, _ in S}; assert all(L > 0 for _, L in S)
    assert T.RT in hit
def test_unproven_setup_waits_for_his_word(E):
    setup(E, False, 100.5); got = []; E.both.take = lambda r, c, tag, quiet=False: (got.append(c["g"]), (True, ""))[1]
    def go(h, m, p): E.clock.t = E.clock.t.replace(hour=h, minute=m); E.arena.q["SBIN"].update(at=E.clock.t.timestamp(), p=p); E.both.tick(E.clock.now())
    go(9, 31, 100.5); go(9, 33, 95.); assert not got; E.s.set("both_done", None); E.train.put(["both"], dict(trial=True), "x"); go(9, 31, 100.5); go(9, 33, 95.); assert not got          # half or less never, not even as a trial
def test_tidy_closes_estimates_once(E):
    b = dict(agent="both", mkt="OPT", sym="BANKEX", label="x", legs=[[1, 1, 1.], [-1, 1, 2.]], dir=1, exp="2027-01-07", e=1., q=1, px=1., fee=0., ml=1., r0=1., day="2026-12-24", at=1, why="परीक्षण", est=True); E.s.addpos(b, "ARENA", "OPEN"); E.both.tidy(); assert "अनुमानित" in E.s.pos("ARENA", "OPEN")[0]["flag"]
def test_practice_runs_day_by_day_and_restarts(E):
    E.arena.Td = {T.DAYS[1]: [("vcp", "AAA", 1.5)]}
    for _ in range(60): E.train.step()
    v = E.train.view(); assert v["run"]["i"] == 60 and v["run"]["n"] > 0 and any(a["k"] == "vcp" and a["tr"][0] == 1 for a in v["ag"]) and not E.s.pos("ARENA", "OPEN"); E.train.put(["*"], dict(max=3), "x"); assert E.train.view()["run"]["i"] == 0
def test_practice_never_looks_ahead():
    Z = T.Z
    for i in range(0, len(Z["d"]), 997): assert Z["pd"][Z["o"][i]] > Z["d"][i]
def test_unproven_agents_do_not_trade(E):
    for k in ("oi", "opt", "fno", "vcp", "choch"): assert E.train.may(k, "EQ")
    for k in ("momentum", "hunter", "chief", "both"): assert E.train.may(k, "EQ") is None
    E.train.put(["opt"], dict(trial=True), "x"); assert E.train.may("opt", "OPT", 1) is None
def test_past_numbers_are_sane(): a, b = T.run({**T.BASE, "cap": 10000}), T.run({**T.BASE, "cap": 10000, "cut": 10}); assert a["n"] > 150 and a["win"] > 60 and a["pnl"] > b["pnl"] and T.run({**T.BASE, "off": True})["n"] == 0

def test_nothing_at_half_or_less(E):
    for k in ("momentum", "hunter", "chief", "ml"): assert E.train.may(k, "EQ") is None
    E.setc(pop=50)
    for k in E.arena.R: assert (E.train.may(k, "EQ") is None) == (k == "both"), k
    E.train.put(["*"], dict(trial=True), "x"); assert E.train.may("momentum", "EQ") and E.lowpop("momentum"); spin(E, 100., 4); assert not E.open() and T.clean("win", 40) is None

import pytest
@pytest.fixture(autouse=True)
def wide(E, request): E.s.set("train_rules", {"*": dict(cap=10000)}) if request.node.name in NEEDCAP else None
NEEDCAP = ("test_hedged_sale_accounts",)
def book(S=100., n=16):
    C = {}
    for i in range(-n, n + 1):
        K = S + i
        for cp in (1, -1): p = OP.price(S, K, 20 / 365, .3, cp); C[float(K), cp] = dict(bid=round(p * .99, 2), ask=round(p * 1.01 + .01, 2))
    a, b = C[S, 1], C[S, -1]; C[0., 0] = dict(bid=S + a["bid"] - b["ask"], ask=S + a["ask"] - b["bid"]); return C
import opt as OP, deal
def desk(E, cap=2000, lot=500):
    E.arena.fo = dict(L=dict(SBIN=lot)); e = D.now().date() + dt.timedelta(20); E.both.chain = lambda s: dict(C=book(), S=100., e=e, got=0); E.train.put(["*"], dict(cap=cap, **{k: True for k in T.KINDS}), "x"); f = dict(bars(False)); f["d"] = [730000 + i for i in range(len(f["c"]))]; E.both.feats = lambda s, n: f
    return E.deal
def test_every_kind_of_trade_is_laid_out(E):
    d = desk(E)
    for k in T.KINDS:
        m = d.make("SBIN", k); r = m["r"]; assert r["plan"] > 0 and r["words"], k
        if k.endswith("h") or k in T.BOTHWAY: assert r["ml"] and not r["uL"] and len(r["legs"]) in (2, 4), k
        else: assert len(r["legs"]) == 1, k
        if m["ok"]: assert r["plan"] <= 2000
    assert d.make("SBIN", "csn")["r"]["uL"] and d.make("SBIN", "fsn")["r"]["uL"]
def test_hedge_brings_the_loss_inside_his_limit(E): d = desk(E); assert all(d.make("SBIN", k)["ok"] and d.make("SBIN", k)["r"]["ml"] <= 2000 for k in ("cbh", "pbh", "csh", "psh"))
def test_naked_kinds_start_off(): assert all(not T.BASE[k] for k in T.RISKY) and all(T.BASE[k] for k in T.KINDS if k not in T.RISKY)
def naked(E, k, cap=9000):
    d = desk(E, cap); E.shield.assess = lambda r, rec=None: []; E.clock.t = E.clock.t.replace(hour=11, minute=0); ok, w = d.take("SBIN", k); assert ok, w; return d, next(p for p in E.s.pos("ARENA", "OPEN") if p.get("kind") == k)
def test_no_naked_trade_stays_overnight(E):
    for k in ("csn", "psn", "fbn", "fsn", "cbn"):
        d, p = naked(E, k); why = d.night(p, book(), D.now().replace(hour=15, minute=1))
        if why is None: assert not p["naked"] and len(p["legs"]) == 2 and p["ml"] <= 9000, k
        else: assert "रात" in why
        p["status"] = "CLOSED"; p.update(pnl=0., R=0., xd=p["day"]); E.s.put(p)
    d, p = naked(E, "csn"); assert d.night(p, {}, D.now()) and p["naked"]
def test_take_obeys_switch_limit_and_clock(E):
    d = desk(E, 1000); E.clock.t = E.clock.t.replace(hour=11, minute=0); assert "सीमा" in d.take("SBIN", "csn")[1]; E.train.put(["*"], dict(csn=False), "x"); assert "बटन" in d.take("SBIN", "csn")[1]; E.clock.t = E.clock.t.replace(hour=14, minute=56); assert "2:55" in d.take("SBIN", "fbn")[1]; E.clock.t = E.clock.t.replace(hour=20); assert "बंद" in d.take("SBIN", "csh")[1]
def test_risk_desk(E):
    E.deal; b = E.both.book(); G = E.shield.gate; assert G("SBIN", 1, 2000, 2000, b) is None and "सीमा" in G("SBIN", 1, 10500, 10500, b) and "1.5%" in G("SBIN", 1, 5000, 5000, {**b, "day": -26000}) and "margin" in G("SBIN", 1, 5000, 5e6, b); E.s.set("kill_syms", ["SBIN"]); assert "रोके" in G("SBIN", 1, 100, 100, b); E.s.set("kill_syms", [])
    assert len(E.shield.tools()["L"]) == 20; E.s.set("train_rules", {}); naked(E, "csh", 2000); x = {t["id"]: t for t in E.shield.tools()["L"]}; assert x["T-434"]["v"] != "—" and x["T-098"]["v"] != "—"
def test_strategy_follows_the_market_state():
    f = dict(c=np.array([110.]), e20=np.array([105.]), e50=np.array([100.])); assert T.regime(f) == 1 and T.regime(f, 104.) == 0 and T.regime(dict(c=np.array([90.]), e20=np.array([95.]), e50=np.array([100.]))) == -1 and all(set(p[3]) <= {1, 0, -1} for p in T.PLAN)
def test_a_trade_likely_to_lose_is_never_entered(E):
    A = E.shield.assess; good = dict(pop=70, ev=50, uL=False); assert A(good, dict(ok=True)) == [] and A({**good, "pop": 50}) and A({**good, "ev": -1}) and A({**good, "uL": True}) and A(good, dict(ok=False))
    d = desk(E); E.clock.t = E.clock.t.replace(hour=11, minute=0); ok, w = d.take("SBIN", "cbh"); assert not ok and "जोखिम" in w and not E.s.pos("ARENA", "OPEN")
    ok, w = d.take("SBIN", "cbh", sure=True); assert ok, w
def test_the_limit_never_goes_above_five_thousand(E): assert T.clean("cap", 5001) is None and T.clean("cap", 5000) == 5000 and T.BASE["cap"] == 5000 and "5,000" in h(E, "एक सौदे में नुकसान 8000 रखो") and E.train.rule("both")["cap"] == 5000
def test_the_old_limit_is_lifted_once(E):
    E.s.set("cap5000", None); E.s.set("train_rules", {"*": dict(cap=2000, max=1), "both": dict(cap=1500), "fno": dict(cap=2000)}); T.Train(E); assert E.s.get("train_rules") == {"*": dict(max=1), "both": dict(cap=1500)}; h(E, "एक सौदे में नुकसान 2000 रखो"); T.Train(E); assert E.train.rule("fno")["cap"] == 2000
def test_practice_finds_trades_at_five_thousand(): r = T.run(T.BASE); assert r["n"] >= 15 and r["win"] > 60
def test_two_sided_trade_is_not_closed_for_a_trend_it_never_had(E):
    d = desk(E); E.shield.assess = lambda r, rec=None: []; E.clock.t = E.clock.t.replace(hour=11, minute=0); A = E.arena; A.chain = lambda s, e=None, lo=5: dict(C=book(), S=100., e=e, got=0)
    for k in ("ic", "ifl"):
        ok, w = d.take("SBIN", k, sure=True); assert ok, w; A.option(D.now(), A.books()); p = next(p for p in E.s.pos("ARENA", "OPEN") if p.get("kind") == k); assert p["dir"] == 0; p["status"] = "CLOSED"; p.update(pnl=0., R=0., xd=p["day"]); E.s.put(p)
def test_five_steps_before_entry(E):
    d = desk(E); m = d.make("SBIN", "csh"); L = m["r"]["steps"]; assert len(L) == 5 and "पुरानी जाँच" in L[3]["w2"] and L[4]["ok"] == all(x["ok"] for x in L[:4]); c = d.make("SBIN", "cbh")["r"]; assert not c["steps"][1]["ok"] and any("मेल नहीं" in b for b in c["bad"])
    s = d.make("SBIN", "sdl")["r"]; assert not s["uL"] and s["steps"][3]["w2"].startswith("इस तरह") and all(x["steps"] for x in d.make("SBIN", "csn")["alt"])
def test_compression_by_time_or_by_size_without_a_candle_limit():
    n = 700; c = 100 + .3 * np.sin(np.arange(n)); x = T.box(Q.features(c, c + .5, c - .5, c, np.full(n, 1e6))); assert x["on"] and x["by"] == "समय" and x["days"] > 600; c = np.linspace(80, 200, n); y = T.box(Q.features(c, c + .5, c - .5, c, np.full(n, 1e6))); assert not y["on"], y
def test_new_words(E):
    for t, f, v in (("स्ट्रैडल बंद करो", "sdl", False), ("स्ट्रैंगल बंद करो", "sgl", False), ("बटरफ्लाई बंद करो", "ifl", False)): E.s.set("train_rules", {}); w = h(E, t); assert E.train.rules()["*"].get(f) == v, w
def test_a_share_that_can_lock_at_its_limit_is_not_bought(E):
    E.s.set("bands", {"BBB": 5., "CCC": 10.}); B = E.arena.books(); assert "circuit" in E.arena.buy("nr7", "EQ", "BBB", "BBB", 100., 95., 2., "", B, dry=True) and E.arena.buy("nr7", "EQ", "CCC", "CCC", 100., 95., 2., "", B, dry=True) is None and E.tight("AAA") is None
    E.s.set("bands", {"AAA": 5.}); spin(E, 100., 4); assert not E.open()
def test_no_new_trade_when_the_index_is_down_ten_percent(E):
    assert E.halted() is None; q = E.both.quote; E.both.quote = lambda s: dict(p=89., prev=100.) if s == "NIFTY" else q(s); assert E.halted() and "10%" in E.shield.gate("SBIN", 1, 2000, 2000, E.both.book())
