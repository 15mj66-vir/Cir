import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import datetime as dt, numpy as np
from test_iat import E, spin, buy, price, plan
from test_both import setup, row, bars
import both as B, data as D, train as T, quant as Q
def h(E, t): return E.train.hear(t, True)["say"]
def test_words_become_rules(E):
    for t, f, v in (("सिर्फ़ पुट के सौदे लो", "side", -1), ("सिर्फ कॉल के सौदे लो", "side", 1), ("कॉल और पुट दोनों लो", "side", 0), ("कॉल मत लो", "side", -1), ("ऑप्शन सेलिंग बंद करो", "sell", False), ("ऑप्शन सेलिंग चालू करो हेज के साथ", "sell", True), ("ऑप्शन बाइंग मत करो", "buy", False), ("दिन में सिर्फ़ 1 सौदा लो", "max", 1), ("दिन में तीन सौदे लो", "max", 3), ("1 बजे के बाद सौदा मत लो", "t1", 1300), ("10 बजे से पहले सौदा मत लो", "t0", 1000), ("नुकसान 25 प्रतिशत होते ही काट दो", "cut", 25), ("लॉस शुरू होते ही तुरंत काटो", "cut", 10), ("ट्रेंड टूटते ही सौदा काट दो", "brk", True), ("जोखिम आधा करो", "risk", .25), ("जिसमें जीत की संभावना 60 प्रतिशत से ज़्यादा हो वही लो", "win", 60), ("परीक्षण वाले सौदे चालू करो", "trial", True)):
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
    setup(E, False, 95.); f = bars(False); E.S["feats"]["SBIN"] = E.arena.feats["SBIN"] = f; E.arena.q["SBIN"].update(p=95., hi=101., lo=94.8, o=100.9, vol=5e6)
def test_breakdown_is_taken_only_near_the_close(E):
    breakdown(E); got = []; E.both.take = lambda r, c, tag, quiet=False: (got.append((r["s"], c["d"], c["st"], c["form"])), (True, ""))[1]
    def now(h, m): E.clock.t = E.clock.t.replace(hour=h, minute=m); E.arena.q["SBIN"].update(at=E.clock.t.timestamp()); E.both.tick(E.clock.now())
    now(11, 0); assert not got; now(14, 35); assert got == [("SBIN", -1, T.BD, "sell")]; now(14, 40); assert len(got) == 1
    got.clear(); E.s.set("both_done", None); E.train.put(["both"], dict(sell=False), "x"); now(14, 45); assert got[0][3] == "itm"; got.clear(); E.s.set("both_done", None); E.train.put(["both"], dict(win=75, sell=False), "x"); now(14, 50); assert not got
    E.s.set("train_rules", {}); E.s.set("plan", {**E.s.get("plan"), "breadth": .3}); now(14, 55); assert not got          # weak market
def test_live_words_match_the_retest():
    n = 260; rng = np.random.default_rng(5); c = 100 * np.exp(np.cumsum(rng.normal(-.0005, .02, n))); o = c * (1 + rng.normal(0, .006, n)); h = np.maximum(o, c) * 1.008; l = np.minimum(o, c) * .992; v = rng.lognormal(12, .6, n); hit = set()
    for i in range(150, n): S = T.setups(*(x[:i] for x in (o, h, l, c)), Q.features(*(x[:i] for x in (o, h, l, c, v)))); hit |= {a for a, _ in S}; assert all(L > 0 for _, L in S)
    assert T.RT in hit
def test_unproven_setup_waits_for_his_word(E):
    setup(E, False, 100.5); got = []; E.both.take = lambda r, c, tag, quiet=False: (got.append(c["g"]), (True, ""))[1]
    def go(h, m, p): E.clock.t = E.clock.t.replace(hour=h, minute=m); E.arena.q["SBIN"].update(at=E.clock.t.timestamp(), p=p); E.both.tick(E.clock.now())
    go(9, 31, 100.5); go(9, 33, 95.); assert not got; E.s.set("both_done", None); E.train.put(["both"], dict(trial=True), "x"); go(9, 31, 100.5); go(9, 33, 95.); assert got == ["t"]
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
def test_past_numbers_are_sane(): a, b = T.run(T.BASE), T.run({**T.BASE, "cut": 10}); assert a["n"] > 150 and a["win"] > 60 and a["pnl"] > b["pnl"] and T.run({**T.BASE, "off": True})["n"] == 0
