from datetime import date, timedelta
from math import isclose
from pathlib import Path
import tempfile

import pytest

from akhand_arth.portfolio import (
    ASSET_UNIVERSE,
    DailyBar,
    DailyMarketStore,
    PortfolioEngineConfig,
    build_correlation_report,
    load_daily_csv,
    minimum_variance_weights,
    returns_panel,
)


def make_bars(n: int = 80) -> list[DailyBar]:
    start = date(2025, 1, 1)
    bars = []
    for i in range(n):
        day = start + timedelta(days=i)
        a = 1000 + i * 2 + (i % 5) * 0.5
        b = 800 + i * 1.1 + (i % 7) * 0.2
        bars.extend([
            DailyBar(day, "NIFTY", a, "INR", 1.0, "test-fixture", True),
            DailyBar(day, "GOLD", b, "INR", 1.0, "test-fixture", True),
        ])
    return bars


def test_user_configuration_is_locked_to_daily_paper_and_approval():
    config = PortfolioEngineConfig()
    assert config.capital_inr == 2_000_000
    assert config.normal_planned_risk_inr == 10_000
    assert config.exceptional_planned_risk_inr == 20_000
    assert config.emergency_trigger_inr == 30_000
    assert config.execution_mode == "paper"
    assert config.approval_required is True


def test_configuration_rejects_live_mode_and_missing_approval():
    with pytest.raises(ValueError):
        PortfolioEngineConfig(execution_mode="live")
    with pytest.raises(ValueError):
        PortfolioEngineConfig(approval_required=False)


def test_universe_covers_india_commodities_currency_and_global_indices():
    symbols = {item.symbol for item in ASSET_UNIVERSE}
    assert {"NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "GOLD", "SILVER",
            "CRUDEOIL", "USDINR", "SPX", "NASDAQ100", "DJI", "DAX",
            "FTSE100", "NIKKEI225", "HANGSENG", "VIX"} <= symbols


def test_daily_store_upsert_and_entitlement_filter():
    store = DailyMarketStore()
    bars = make_bars(4)
    store.upsert(bars)
    store.upsert(bars[:1])
    assert len(store.read()) == len(bars)
    store.upsert([DailyBar(date(2025, 1, 10), "NIFTY", 100, "INR", 1, "unlicensed", False)])
    assert all(x.entitlement_verified for x in store.read())
    assert any(not x.entitlement_verified for x in store.read(entitled_only=False))


def test_csv_import_requires_schema_and_rejects_duplicate_dates():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "bars.csv"
        path.write_text(
            "date,symbol,close,currency,fx_to_inr,source,entitlement_verified,adjusted\n"
            "2025-01-01,NIFTY,100,INR,1,vendor,true,true\n",
            encoding="utf-8",
        )
        assert len(load_daily_csv(path)) == 1
        path.write_text(
            "date,symbol,close,currency,fx_to_inr,source,entitlement_verified\n"
            "2025-01-01,NIFTY,100,INR,1,vendor,true\n"
            "2025-01-01,NIFTY,101,INR,1,vendor,true\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="duplicate daily bar"):
            load_daily_csv(path)


def test_returns_use_inr_converted_close_and_skip_unentitled():
    bars = [
        DailyBar(date(2025, 1, 1), "SPX", 100, "USD", 80, "vendor", True),
        DailyBar(date(2025, 1, 2), "SPX", 101, "USD", 81, "vendor", True),
        DailyBar(date(2025, 1, 3), "SPX", 102, "USD", 82, "unlicensed", False),
    ]
    panel = returns_panel(bars)
    assert len(panel["SPX"]) == 1
    assert panel["SPX"][date(2025, 1, 2)] == pytest.approx(__import__("math").log((101 * 81) / (100 * 80)), rel=1e-10)


def test_correlation_report_and_rolling_windows():
    panel = returns_panel(make_bars())
    report = build_correlation_report(panel, windows=(5, 20, 60), min_observations=60)
    assert report.symbols == ("GOLD", "NIFTY")
    assert report.pearson["NIFTY"]["NIFTY"] == 1.0
    assert -1 <= report.pearson["NIFTY"]["GOLD"] <= 1
    assert 20 in report.rolling_pearson
    assert len(report.observation_dates) == 79


def test_correlation_requires_minimum_common_observations():
    panel = returns_panel(make_bars(10))
    with pytest.raises(ValueError, match="common daily observations"):
        build_correlation_report(panel, min_observations=60)


def test_minimum_variance_weights_are_long_only_and_sum_to_one():
    result = minimum_variance_weights(
        ["LOWVOL", "HIGHVOL"],
        [[0.0001, 0.00002], [0.00002, 0.0009]],
        max_weight=0.8,
    )
    assert isclose(sum(result.weights.values()), 1.0, abs_tol=1e-8)
    assert all(0 <= value <= 0.8 for value in result.weights.values())
    assert result.daily_variance > 0
    assert result.annualized_volatility > result.daily_volatility
    assert result.iterations > 0


def test_minimum_variance_rejects_infeasible_weight_cap_and_bad_matrix():
    with pytest.raises(ValueError, match="infeasible"):
        minimum_variance_weights(["A", "B", "C"], [[1, 0, 0], [0, 1, 0], [0, 0, 1]], max_weight=0.2)
    with pytest.raises(ValueError, match="symmetric"):
        minimum_variance_weights(["A", "B"], [[1, 0.1], [0.2, 1]])
