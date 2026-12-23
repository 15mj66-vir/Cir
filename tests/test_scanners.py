import json
import random
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from akhand_arth import cli
from akhand_arth.api import Settings, create_app
from akhand_arth.costs import CostSchedule
from akhand_arth.money_making import scanner_run
from akhand_arth.money_making.ath_scanner import (
    HORIZON,
    HitModel,
    add_high_features,
    cell,
    first_high_rule,
    load_index,
    load_sector_map,
    near_high_rule,
    reached,
    with_sector,
)
from akhand_arth.money_making.engine import GuardianLimits, portfolio, walk_trade
from akhand_arth.money_making.features import Series, compute
from akhand_arth.money_making.library import StrategyDef
from akhand_arth.money_making.trade_scanner import (
    REWARDS,
    RewardTable,
    add_trade_features,
    checks,
    grade,
    grade_rule,
    outcomes,
)
from akhand_arth.paper import PortfolioLimits

ROOT = Path(__file__).resolve().parents[1]
COSTS = CostSchedule.model_validate_json((ROOT / "config/costs.stock-futures.json").read_text())
FREE = COSTS.model_copy(update=dict.fromkeys(
    ("brokerage_per_order", "buy_tax_rate", "sell_tax_rate", "exchange_rate", "slippage_rate"), 0))


def walk(seed, n=900, drift=0.0006):
    rng, x, out = random.Random(seed), 100.0, []
    for _ in range(n):
        x *= 1 + rng.gauss(drift, 0.013)
        out.append(x)
    return out


def make(closes, symbol="X", volume=5e7):
    n = len(closes)
    o = [closes[0], *closes[:-1]]
    return Series(symbol, [date(2015, 1, 1) + timedelta(days=k) for k in range(n)], o,
                  [max(a, b) * 1.005 for a, b in zip(o, closes, strict=True)],
                  [min(a, b) * 0.995 for a, b in zip(o, closes, strict=True)],
                  list(closes), [volume] * n, [volume / 2] * n)


def ready(closes, symbol="X"):
    return add_trade_features(add_high_features(compute(make(closes, symbol))))


def test_features_and_checks_ignore_the_future():
    closes, m = walk(1), walk(2)
    full, cut = ready(closes), ready(closes[:600])
    market, market_cut = ready(m), ready(m[:600])
    for i in (300, 450, 599):
        assert cell(full, i, market) == cell(cut, i, market_cut)
        assert checks(full, i, market) == checks(cut, i, market_cut)


def test_reached_looks_only_inside_the_week():
    s = ready([100.0] * 300 + [99.0] * HORIZON + [200.0] + [100.0] * 10)
    assert reached(s, 300) is True
    assert reached(s, 299) is False  # the jump is one day too late
    assert reached(s, len(s) - 2) is None


def test_model_learns_only_outcomes_known_before_the_cutoff():
    s, market = ready(walk(3)), ready(walk(4))
    cutoff = s.dates[400]
    model = HitModel(min_count=1).fit([s], market, s.dates[0], cutoff)
    assert sum(n for n, _ in model.by_distance.values()) == 400 - HORIZON - 250
    assert model.probability(None) is None
    assert HitModel().probability((0, True, True)) is None  # too little history: no number


def test_record_high_rules_run_and_need_the_sector():
    s, market = ready(walk(5)), ready(walk(6))
    model = HitModel(min_count=1).fit([s], market, s.dates[0], date.max)
    near = near_high_rule(model, market, 0.1)
    hits = [i for i in range(250, len(s)) if near(s, i)]
    assert hits and all(s.ind["since_high"][i] >= 20 for i in hits)
    assert not any(with_sector(near, lambda _: None, model, market)(s, i) for i in hits)
    both = with_sector(near, lambda _: s, model, market, 0.1)
    assert [i for i in hits if both(s, i)] == hits
    first = [i for i in range(251, len(s)) if first_high_rule(s, i)]
    assert all(s.close[i] > max(s.high[:i]) for i in first)


def test_outcomes_count_the_stop_first_and_pay_the_named_ratio():
    base = [100.0 + (k % 2) for k in range(300)]
    up = ready(base + [101.0 + 0.5 * k for k in range(200)])
    got = outcomes(up, 300, FREE)
    assert got is not None
    for r in REWARDS:
        hit, value, bars = got[r]
        assert hit and value == pytest.approx(r, abs=0.01) and bars <= REWARDS[r]
    paid = outcomes(up, 300, COSTS)
    assert paid is not None and all(paid[r][1] < got[r][1] for r in REWARDS)
    both = ready(base + [101.0] * 200)
    both.high[302], both.low[302] = 500.0, 1.0  # one bar touches everything
    lost = outcomes(both, 300, FREE)
    assert lost is not None and not any(hit for hit, *_ in lost.values())
    assert lost[2][1] == pytest.approx(-1, abs=0.01)
    assert outcomes(up, len(up) - 5, FREE) is None  # not known yet


def test_grade_needs_enough_answers():
    assert grade(dict.fromkeys("abcdefghij", True)) == "A"
    assert grade(dict.fromkeys("abcdefghij", False)) == "D"
    assert grade(dict.fromkeys("abcde", True) | {"f": None}) is None


def test_best_reward_needs_profit_and_an_edge():
    table = RewardTable(min_days=10)
    for _ in range(20):
        table.add("A", {2: (True, 1.0, 5), 10: (True, 1.5, 60)})
        table.add("D", {2: (False, -1.0, 5), 10: (False, -1.0, 60)})
    assert table.best_reward("A") == 2  # less per trade, far more per day held
    assert table.best_reward("D") is None
    assert table.best_reward(None) is None


def test_engine_target_exit_matches_in_both_modes():
    s = ready([100.0 + (k % 2) for k in range(300)] + [101.0 + 0.5 * k for k in range(200)])
    st = StrategyDef("t", "Test", "long", lambda s, i: i == 300, 1.5, 999.0, 100, target_r=3.0)
    trade = walk_trade(s, 300, st, FREE, 2_000_000)
    assert trade is not None and trade.reason == "target"
    assert trade.r == pytest.approx(3, abs=0.02)
    cache = {("X", "t"): [i == 300 for i in range(len(s))]}
    res = portfolio([s], [st], FREE, GuardianLimits(max_position_notional_fraction=2),
                    s.dates[250], s.dates[-1], lambda *_: True, {}, cache)
    assert [(t.reason, t.exit_date) for t in res.trades] == [("target", trade.exit_date)]


def test_grade_rule_fires_only_on_the_first_day():
    s, market = ready(walk(7)), ready(walk(8))
    rule = grade_rule(market, lambda _: None, "C")
    days = [i for i in range(len(s)) if rule(s, i)]
    assert days and all(b - a > 1 for a, b in zip(days, days[1:], strict=False))


@pytest.fixture
def folder(tmp_path):
    """Two sectors, stocks (one unknown to the folder), Nifty, and a sideways-then-up signal."""
    daily = tmp_path / "daily"
    daily.mkdir()

    def write(name, closes):
        s = make(closes)
        rows = ["Date,Open,High,Low,Close,Volume,Series,TOTAL_TRADES,QTY_PER_TRADE,DLV_QTY"]
        rows += [f"{s.dates[i]},{s.open[i]},{s.high[i]},{s.low[i]},{s.close[i]},5e7,EQ,,,2e7"
                 for i in range(len(s))]
        (daily / f"{name}.csv").write_text("\n".join(rows))

    for k, name in enumerate(("niftybees", "nifty 50", "nifty pharma", "nifty it")):
        write(name, walk(20 + k))
    for k in range(12):
        write(f"s{k}", walk(40 + k, drift=0.0012))
    members = {"_note": "x", "nifty pharma": [f"s{k}" for k in range(6)],
               "nifty it": [*(f"s{k}" for k in range(6, 12)), "ghost"]}
    (tmp_path / "map.json").write_text(json.dumps(members))
    return tmp_path


def test_scan_report_is_complete_and_within_the_risk_ceiling(folder, monkeypatch):
    data = scanner_run.load(folder / "daily", folder / "map.json", workers=1)
    assert "GHOST" in data.missing and "SENSEX (HDFC ETF)" in data.missing
    learned = scanner_run.learn(data, COSTS, workers=1)
    for table in (learned.stock_rewards, learned.index_rewards, learned.signal_rewards):
        table.min_days = 1
    monkeypatch.setattr(scanner_run, "trend_ema_cross", lambda s, i: s.symbol == "S3")
    r = scanner_run.report(data, learned, COSTS)
    assert r["decision"] == "CANDIDATES" and [t["name"] for t in r["trades"]] == ["S3"]
    assert r["indices"][0]["name"] == "NIFTY 50" and r["indices"][0]["plan"] is None
    assert "beats_market_6m" in r["indices"][0]["no_data"]
    for a in [*r["trades"], *r["watchlist"]]:
        p = a["plan"]
        assert p["stop"] < p["entry_near"] < p["target"] and p["planned_loss"] <= 10_000
        ratio = (p["target"] - p["entry_near"]) / (p["entry_near"] - p["stop"])
        assert ratio == pytest.approx(int(p["risk_reward"][2:]), rel=0.01)
    assert "S3" not in {a["name"] for a in r["watchlist"]}
    assert all(0 <= s["distance_pct"] < 100 for s in r["sectors"])
    monkeypatch.setattr(scanner_run, "trend_ema_cross", lambda s, i: False)
    quiet = scanner_run.report(data, learned, COSTS)
    assert quiet["decision"] == "NO TRADE" and "none today" in scanner_run.to_text(quiet)


def test_cli_saves_a_scan_the_api_can_serve(folder, tmp_path, capsys):
    token, store = "t" * 40, tmp_path / "api"
    limits = PortfolioLimits(max_open_risk=20_000, max_open_trades=2, max_daily_loss=20_000)
    app = create_app(Settings(capital=2e6, costs=COSTS, limits=limits, owner="o"), token, store)
    client = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    assert client.get("/v1/scanner/latest").status_code == 404
    assert cli.main(["scan", "--data", str(folder / "daily"), "--sectors", str(folder / "map.json"),
                     "--costs", str(ROOT / "config/costs.stock-futures.json"),
                     "--out", str(store / "scan.json"), "--workers", "1"]) == 0
    assert "SECTORS" in capsys.readouterr().out
    assert client.get("/v1/scanner/latest").json()["as_of"] == "2017-06-18"
    assert TestClient(app).get("/v1/scanner/latest").status_code == 401


def test_index_loader_skips_unusable_rows_and_real_map_has_no_duplicates(tmp_path):
    path = tmp_path / "i.csv"
    path.write_text("Date,Open,High,Low,Close,Volume\n2020-01-01,,,,10,1\n2020-01-02,1,1,1,nan,1\n"
                    "2020-01-03,1,1,1,,1\n2020-01-04,9,9,9,11,1\n")
    assert load_index(path).close == [10.0, 11.0]
    names = [s for v in load_sector_map(ROOT / "config/sector_map.json").values() for s in v]
    assert len(names) == len(set(names)) > 100
