import sqlite3
import tempfile
from datetime import date, timedelta
from math import isclose, log
from pathlib import Path

import pytest

from akhand_arth.portfolio import (
    ASSET_UNIVERSE,
    DailyBar,
    DailyMarketStore,
    PortfolioEngineConfig,
    build_correlation_report,
    complete_case_panel,
    load_daily_csv,
    minimum_variance_weights,
    returns_panel,
    run_daily_portfolio_research,
)


def expected_sessions_for(bars):
    symbols = {bar.symbol for bar in bars}
    return {
        symbol: sorted({bar.session_date for bar in bars if bar.symbol == symbol})
        for symbol in symbols
    }


def make_bars(count: int = 80) -> list[DailyBar]:
    start = date(2025, 1, 1)
    bars = []
    for index in range(count):
        day = start + timedelta(days=index)
        first_close = 1000 + index * 2 + (index % 5) * 0.5
        second_close = 800 + index * 1.1 + (index % 7) * 0.2
        bars.extend(
            [
                DailyBar(day, "NIFTY", first_close, "INR", 1.0, "test-fixture", True),
                DailyBar(day, "GOLD", second_close, "INR", 1.0, "test-fixture", True),
            ]
        )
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
    expected = {
        "NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "GOLD", "SILVER",
        "CRUDEOIL", "USDINR", "SPX", "NASDAQ100", "DJI", "DAX",
        "FTSE100", "NIKKEI225", "HANGSENG", "VIX",
    }
    assert expected <= symbols


def test_daily_store_upsert_and_entitlement_filter():
    store = DailyMarketStore()
    bars = make_bars(4)
    store.upsert(bars)
    store.upsert(bars[:1])
    assert len(store.read()) == len(bars)
    store.upsert(
        [DailyBar(date(2025, 1, 10), "NIFTY", 100, "INR", 1, "unlicensed", False)]
    )
    assert all(bar.entitlement_verified for bar in store.read())
    assert any(
        not bar.entitlement_verified
        for bar in store.read(entitled_only=False)
    )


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
    expected = log((101 * 81) / (100 * 80))
    assert panel["SPX"][date(2025, 1, 2)] == pytest.approx(expected, rel=1e-10)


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


def test_correlation_report_integrates_with_minimum_variance_optimizer():
    panel = returns_panel(make_bars())
    report = build_correlation_report(panel, min_observations=60)
    result = minimum_variance_weights(
        report.symbols,
        report.covariance_matrix,
        max_weight=0.8,
    )
    assert set(result.weights) == set(report.symbols)
    assert sum(result.weights.values()) == pytest.approx(1.0)
    assert result.daily_variance > 0


def test_minimum_variance_rejects_infeasible_weight_cap_and_bad_matrix():
    with pytest.raises(ValueError, match="infeasible"):
        minimum_variance_weights(
            ["A", "B", "C"],
            [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            max_weight=0.2,
        )
    with pytest.raises(ValueError, match="symmetric"):
        minimum_variance_weights(["A", "B"], [[1, 0.1], [0.2, 1]])
    with pytest.raises(ValueError, match="positive semidefinite"):
        minimum_variance_weights(["A", "B"], [[1, 2], [2, 1]])



def test_integrated_daily_pipeline_produces_approved_paper_snapshot():
    bars = make_bars(80)
    snapshot = run_daily_portfolio_research(
        bars,
        ("NIFTY", "GOLD"),
        max_weight=0.8,
        allow_test_data=True,
        expected_sessions=expected_sessions_for(bars),
    )
    assert snapshot.config.capital_inr == 2_000_000
    assert snapshot.config.execution_mode == "paper"
    assert snapshot.config.approval_required is True
    assert snapshot.bar_count == len(bars)
    assert snapshot.validation.eligible is True
    assert set(snapshot.allocation.weights) == {"NIFTY", "GOLD"}
    assert sum(snapshot.allocation.weights.values()) == pytest.approx(1.0)
    assert len(snapshot.correlation.observation_dates) == 79


def test_integrated_pipeline_tracks_vix_but_excludes_it_from_allocation():
    bars = make_bars(80)
    for index in range(80):
        day = date(2025, 1, 1) + timedelta(days=index)
        bars.append(
            DailyBar(
                day, "VIX", 15 + index * 0.08 + (index % 4) * 0.1,
                "USD", 80.0, "test-fixture", True,
            )
        )
    snapshot = run_daily_portfolio_research(
        bars,
        ("NIFTY", "GOLD", "VIX"),
        max_weight=0.8,
        allow_test_data=True,
        expected_sessions=expected_sessions_for(bars),
    )
    assert "VIX" in snapshot.correlation.symbols
    assert "VIX" not in snapshot.allocation.weights


def test_integrated_pipeline_fails_closed_for_insufficient_history():
    with pytest.raises(ValueError, match="common calendar alignment"):
        run_daily_portfolio_research(
            make_bars(10),
            ("NIFTY", "GOLD"),
            allow_test_data=True,
            expected_sessions=expected_sessions_for(make_bars(10)),
        )

def test_production_research_rejects_synthetic_fixture_data_by_default():
    with pytest.raises(ValueError, match="synthetic/test source"):
        run_daily_portfolio_research(
            make_bars(80),
            ("NIFTY", "GOLD"),
        )


def test_research_revalidates_existing_rows_in_persistent_store():
    store = DailyMarketStore()
    store.upsert(make_bars(80))
    start = date(2026, 1, 1)
    production_bars = []
    for index in range(80):
        day = start + timedelta(days=index)
        production_bars.extend(
            [
                DailyBar(day, "NIFTY", 1000 + index * 2, "INR", 1, "dhanhq-history", True, True),
                DailyBar(day, "GOLD", 800 + index, "INR", 1, "licensed-vendor", True, True),
            ]
        )
    with pytest.raises(ValueError, match="persisted daily market data failed validation"):
        run_daily_portfolio_research(
            production_bars,
            ("NIFTY", "GOLD"),
            store=store,
            expected_sessions=expected_sessions_for(production_bars),
        )

def test_daily_store_round_trips_full_ohlcv_oi_and_timestamp():
    store = DailyMarketStore()
    bar = DailyBar(
        date(2026, 1, 2), "NIFTY", 103, "INR", 1, "dhanhq-history", True, True,
        open=100, high=105, low=99, volume=1000, open_interest=0,
        source_timestamp=1767292200,
    )
    store.upsert([bar])
    stored = store.read()[0]
    assert (stored.open, stored.high, stored.low, stored.close) == (100, 105, 99, 103)
    assert stored.volume == 1000
    assert stored.open_interest == 0
    assert stored.source_timestamp == 1767292200


def test_daily_store_migrates_existing_close_only_sqlite_schema(tmp_path):
    database = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(database)
    connection.execute(
        "CREATE TABLE daily_bars (session_date TEXT NOT NULL, symbol TEXT NOT NULL, "
        "close REAL NOT NULL, currency TEXT NOT NULL, fx_to_inr REAL NOT NULL, "
        "source TEXT NOT NULL, entitlement_verified INTEGER NOT NULL, "
        "adjusted INTEGER NOT NULL, PRIMARY KEY(session_date, symbol))"
    )
    connection.commit()
    connection.close()
    store = DailyMarketStore(database)
    bar = DailyBar(
        date(2026, 1, 2), "NIFTY", 103, "INR", 1, "dhanhq-history", True, True,
        open=100, high=105, low=99, volume=1000,
    )
    store.upsert([bar])
    assert store.read()[0].high == 105


def test_daily_bar_rejects_incomplete_or_invalid_ohlcv():
    with pytest.raises(ValueError, match="supplied together"):
        DailyBar(
            date(2026, 1, 2), "NIFTY", 103, "INR", 1, "vendor", True,
            open=100, high=105,
        )
    with pytest.raises(ValueError, match="high must be"):
        DailyBar(
            date(2026, 1, 2), "NIFTY", 103, "INR", 1, "vendor", True,
            open=110, high=105, low=99, volume=10,
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"capital_inr": 0},
        {"historical_frequency": "minute"},
        {"options_risk": "partial"},
        {"normal_planned_risk_fraction": 0},
        {"exceptional_planned_risk_fraction": 0.004},
        {"emergency_loss_trigger_fraction": 0.01},
        {"minimum_observations": 1},
        {"rolling_windows": ()},
        {"rolling_windows": (1, 5)},
        {"annualization_days": 0},
    ],
)
def test_portfolio_config_rejects_unsafe_or_unsupported_values(kwargs):
    with pytest.raises(ValueError):
        PortfolioEngineConfig(**kwargs)


def test_daily_bar_rejects_missing_identity_and_nonfinite_values():
    with pytest.raises(ValueError, match="symbol, currency and source"):
        DailyBar(date(2026, 1, 2), "", "100", "INR", 1, "vendor", True)
    with pytest.raises(ValueError, match="finite"):
        DailyBar(date(2026, 1, 2), "NIFTY", float("inf"), "INR", 1, "vendor", True)
    with pytest.raises(ValueError, match="positive"):
        DailyBar(date(2026, 1, 2), "NIFTY", 100, "INR", 0, "vendor", True)


def test_daily_bar_rejects_bad_open_interest_and_source_timestamp():
    with pytest.raises(ValueError, match="open interest"):
        DailyBar(
            date(2026, 1, 2), "NIFTY", 100, "INR", 1, "vendor", True,
            open=99, high=101, low=98, volume=10, open_interest=-1,
        )
    with pytest.raises(ValueError, match="source_timestamp"):
        DailyBar(
            date(2026, 1, 2), "NIFTY", 100, "INR", 1, "vendor", True,
            source_timestamp=0,
        )


def test_daily_csv_rejects_missing_required_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("date,symbol,close\\n2026-01-02,NIFTY,100\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CSV requires columns"):
        load_daily_csv(path)


def test_complete_case_panel_returns_aligned_matrix_and_rejects_empty_or_short_data():
    first = date(2026, 1, 2)
    second = date(2026, 1, 3)
    panel = {
        "NIFTY": {first: 0.01, second: 0.02},
        "GOLD": {first: -0.01, second: 0.03},
    }
    dates, symbols, matrix = complete_case_panel(panel)
    assert dates == [first, second]
    assert symbols == ["GOLD", "NIFTY"]
    assert matrix == [[-0.01, 0.01], [0.03, 0.02]]
    with pytest.raises(ValueError, match="empty"):
        complete_case_panel({})
    with pytest.raises(ValueError, match="two common return dates"):
        complete_case_panel({"A": {first: 0.1}, "B": {second: 0.2}})


def test_returns_panel_can_use_simple_returns_and_filter_adjustment_flags():
    day1, day2, day3 = date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4)
    bars = [
        DailyBar(day1, "NIFTY", 100, "INR", 1, "vendor", True, True),
        DailyBar(day2, "NIFTY", 110, "INR", 1, "vendor", True, True),
        DailyBar(day3, "NIFTY", 120, "INR", 1, "vendor", True, False),
    ]
    result = returns_panel(bars, log_returns=False)
    assert result["NIFTY"][day2] == pytest.approx(0.10)
    assert day3 not in returns_panel(bars)["NIFTY"]


def test_daily_store_can_be_closed_and_read_unfiltered():
    store = DailyMarketStore()
    bar = DailyBar(date(2026, 1, 2), "NIFTY", 100, "INR", 1, "vendor", False, False)
    store.upsert([bar])
    assert store.read(entitled_only=False, adjusted_only=False) == [bar]
    store.close()
