import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, pytest
from test_iat import E, spin, buy, price, plan
import broker, risk as RK, voice as V
def ask(e, t): return e.voice.run(t)
def real(e): e.S["RS"] = np.ones((1, 80)) * .9; f = dict(e.S["feats"]["AAA"]); f["v"] = f["v"] * 5; e.S["feats"]["RELIANCE"] = f; e.H.names = ["RELIANCE"]; q = dict(e.Q.c["AAA.NS"]); e.Q.c["RELIANCE.NS"] = q
@pytest.mark.parametrize("t,s", [("रिलायंस ख़रीदो", "RELIANCE"), ("reliance buy करो", "RELIANCE"), ("टाटा स्टील खरीद लो", "TATASTEEL"), ("एसबीआई के 10 शेयर खरीदो", "SBIN"), ("SBIN खरीदो", "SBIN"), ("आईसीआईसीआई बैंक खरीदो", "ICICIBANK"), ("एचडीएफसी लाइफ खरीदो", "HDFCLIFE"), ("इंफोसिस के शेयर खरीदो", "INFY"), ("सन फार्मा खरीदो", "SUNPHARMA"), ("सुजलॉन एनर्जी खरीदो", "SUZLON"), ("भारत फोर्ज खरीदो", "BHARATFORG"), ("अंबुजा सीमेंट खरीदो", "AMBUJACEM"), ("महिंद्रा एंड महिंद्रा खरीदो", "M&M")])
def test_names(t, s): assert V.find(V.norm(t))[0] == s
def test_unknown_name_never_picks_one():
    for t in ("टाटा खरीदो", "अडानी खरीदो", "बजाज खरीदो", "xyzqwk खरीदो", "भारत खरीदो"): assert V.find(V.norm(t))[0] is None, t
def test_group_name_offers_choices(): assert len(V.find(V.norm("टाटा खरीदो"))[1]) == 4
def test_numbers(): assert [v for v, _ in V.numbers(V.norm("एक लाख रुपये"))] == [100000] and [v for v, _ in V.numbers(V.norm("१० शेयर"))] == [10] and [v for v, _ in V.numbers(V.norm("1,25,000 का"))] == [125000]
def test_buy_order_passes_the_guardian_and_fills(E):
    real(E); r = ask(E, "रिलायंस ख़रीदो"); assert "order लगा दिया" in r["say"], r; p = E.s.pos("MAIN", "OPENING")[0]; assert p["sym"] == "RELIANCE" and p["strat"] == "owner" and p["risk"] <= RK.TRADE + 1 and p["stop"] < p["entry"]
    assert "पहले से" in ask(E, "रिलायंस ख़रीदो")["say"] and len(E.s.q("SELECT * FROM orders")) == 1
def test_quantity_never_goes_above_the_limit(E):
    real(E); r = ask(E, "रिलायंस के 5000 शेयर ख़रीदो"); p = E.s.pos("MAIN", "OPENING")[0]; assert p["qty"] < 5000 and p["risk"] <= RK.TRADE + 1 and "5,000 कहा था" in r["say"]
def test_small_quantity_is_kept(E): real(E); ask(E, "रिलायंस के 60 शेयर ख़रीदो"); assert E.s.pos("MAIN", "OPENING")[0]["qty"] == 60
def test_kill_switch_beats_the_voice(E): real(E); E.setc(paused=True); assert "नहीं ख़रीदा" in ask(E, "रिलायंस ख़रीदो")["say"] and not E.open()
def test_repeat_id_buys_once(E): real(E); a = E.voice.run("रिलायंस ख़रीदो", "x1"); assert E.voice.run("रिलायंस ख़रीदो", "x1") == a and len(E.open()) == 1
@pytest.mark.parametrize("t", ["रिलायंस मत ख़रीदो", "क्या रिलायंस ख़रीदना चाहिए", "अगर गिरे तो रिलायंस ख़रीदो", "कल रिलायंस ख़रीदो", "रिलायंस ख़रीदूँ या नहीं", "रिलायंस कैसा है", "टाटा ख़रीदो", "आज क्या ख़रीदा", "रिलायंस क्यों ख़रीदा", "निफ्टी का कॉल ख़रीदो", "नमस्ते"])
def test_these_words_never_trade(E, t): real(E); r = ask(E, t); assert r["say"] and not E.open() and not E.s.q("SELECT * FROM orders"), (t, r)
def test_sell_only_what_is_named(E):
    p = buy(E); p["sym"] = p["label"] = "RELIANCE"; E.s.put(p)
    for t in ("रिलायंस मत बेचो", "रिलायंस बेचना चाहिए क्या", "टाटा स्टील बेच दो"): ask(E, t); assert E.s.pos("MAIN", "OPEN")[0].get("flag") is None, t
    assert "आदेश दे दिया" in ask(E, "रिलायंस बेच दो")["say"] and E.s.pos("MAIN", "OPEN")[0]["flag"] == 6
def test_close_all_asks_first(E):
    buy(E); r = ask(E, "सब सौदे बंद करो"); assert r["opts"] and not E.cfg()["emergency"]; ask(E, "नहीं"); ask(E, "हाँ"); assert not E.cfg()["emergency"]
    ask(E, "सब बेच दो"); ask(E, "हाँ"); assert E.cfg()["emergency"] and E.cfg()["paused"]; ask(E, "फिर से चालू करो"); assert not E.cfg()["paused"] and not E.cfg()["emergency"]
def test_pause_and_resume(E):
    for t in ("नई ख़रीद रोक दो", "ट्रेडिंग बंद करो", "नई एंट्री रोको", "ट्रेड मत लो"): E.setc(paused=False); ask(E, t); assert E.cfg()["paused"], t
    ask(E, "नई एंट्री चालू करो"); assert not E.cfg()["paused"]; ask(E, "एजेंट बंद करो"); assert E.arena.off() and not E.cfg()["paused"]; ask(E, "एजेंट चालू करो"); assert not E.arena.off()
def test_stop_only_goes_up(E):
    p = buy(E); p["sym"] = p["label"] = "RELIANCE"; E.s.put(p); s = p["stop"]; ask(E, "रिलायंस का स्टॉप 50 करो"); assert E.open()[0]["stop"] == s; ask(E, "रिलायंस का स्टॉप 500 करो"); assert E.open()[0]["stop"] == s; ask(E, "रिलायंस का स्टॉप 98 करो"); assert E.open()[0]["stop"] == 98
def test_skip_today(E): real(E); E.s.set("plan", plan(E, s="RELIANCE")); ask(E, "रिलायंस मत ख़रीदो"); spin(E, 100., 4); assert not E.open()
def test_every_example_is_understood(E):
    real(E)
    for t in [h[0].replace("…", "रिलायंस") for g in V.HELP for h in g[1]]: assert "समझ नहीं आया" not in ask(E, t)["say"], t
def test_paper_never_waits_but_any_other_mode_does(E, monkeypatch):
    A = E.account(); A["dd"] = .05; A["reviewed"] = False; assert not RK.halts(A); real(E)
    monkeypatch.setattr(broker, "MODE", "real"); assert any("समीक्षा" in x for x in RK.halts(A)); ask(E, "रिलायंस ख़रीदो"); spin(E, 100., 4); assert not E.open() and not E.s.q("SELECT * FROM orders") and any(d["act"] == "मंज़ूरी चाहिए" for d in E.s.get("dec"))
def test_paper_entry_is_taken_alone_and_announced(E): buy(E); assert any("AAA" in x["say"] for x in E.s.get("arena_ev"))
def test_route_needs_login():
    import test_api as T; c = T.TestClient(T.app.app); assert c.post("/api/say", json=dict(t="हाल"), headers=T.H).status_code == 401 and c.get("/api/say").status_code == 401
def test_help_names_no_share(): assert not any(V.find(V.norm(h[0]))[0] for g in V.HELP for h in g[1])
def test_top_and_bottom(E):
    x = E.S["feats"]["AAA"]; E.S["feats"] = {n: {**x, "c": np.array([100., 100 + k])} for n, k in (("SBIN", 5), ("ITC", 2), ("WIPRO", -4), ("INFY", -1))}
    u = ask(E, "सबसे ऊपर कौन से शेयर हैं")["lists"]; assert len(u) == 1 and [r["s"] for r in u[0]["rows"]] == ["SBIN", "ITC"]
    d = ask(E, "सबसे ज्यादा गिरे हुए शेयर बताओ")["lists"]; assert [r["s"] for r in d[0]["rows"]] == ["WIPRO", "INFY"]
    assert len(ask(E, "सबसे ऊपर और सबसे नीचे के शेयर")["lists"]) == 2 and "lists" not in ask(E, "रिलायंस गिर रहा है क्या")
def test_search_box(E): r = E.voice.names("टाटा स्ट ख़रीदो"); assert r["rest"] == "ख़रीदो"; assert E.voice.names("tata ste ख़रीदो")["rows"][0]["s"] == "TATASTEEL" and not E.voice.names(" ख़रीदो")["rows"]
def test_lists(E):
    import lists as LS; f = E.S["feats"]["AAA"]; mk = lambda *c: {**f, "c": np.array(c, float), "h": np.array(c, float), "l": np.array(c, float)}
    E.S["feats"] = dict(RELIANCE=mk(100, 102), TCS=mk(100, 95)); E.s.set("lists", dict(at=E.clock.t.timestamp(), x=dict(RELIANCE=dict(hi=102, hid="2026-12", lo=10, lod="2005-01", b=25, bd="2023-12", m=200, last=102), TCS=dict(hi=300, hid="2024-01", lo=94, lod="2026-12", b=200, bd="2023-12", m=200, last=95))))
    a = ask(E, "ऑल टाइम हाई पर कौन से शेयर हैं"); assert a["lists"][0]["rows"][0]["s"] == "RELIANCE" and "नया हाई" in a["say"]; assert ask(E, "ऑल टाइम लो पर कौन से शेयर हैं")["lists"][0]["rows"][0]["s"] == "TCS"
    assert [r["s"] for r in ask(E, "लार्ज कैप के मल्टीबैगर दिखाओ")["lists"][0]["rows"]] == ["RELIANCE"]; assert ask(E, "स्मॉल कैप के मल्टीबैगर")["sel"] == dict(u="S", g="mb", o="up") and ask(E, "यूनिकॉर्न शेयर दिखाओ")["sel"]["u"] == "U"
    E.s.set("lists", dict(at=1, x=dict(RELIANCE=dict(hi=900, hid="2020-01", lo=10, lod="2005-01", b=25, bd="2023-12", m=200, last=510)))); assert "hi" not in E.lists.rows()[0][0]      # a split seen by one feed only
def test_cap_files():
    import collections, lists as LS; c = collections.Counter(v[0] for v in LS.CAP.values()); assert c["L"] == 100 and c["M"] > 140 and c["S"] > 240 and set(LS.UNI) <= set(V.NAMES)
