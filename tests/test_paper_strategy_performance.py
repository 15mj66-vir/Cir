from datetime import UTC, datetime

import pytest

from akhand_arth.strategy_registry import StrategyPromotionEvidence, StrategyRegistry
from akhand_arth.strategy_performance import (
    ClosedStrategyTrade,
    analyze_strategy_performance,
    build_strategy_performance_from_accounting,
)


def promote(registry, strategy_id, version, approval_id):
    return registry.promote_to_active(
        strategy_id=strategy_id,
        version=version,
        evidence=StrategyPromotionEvidence(
            validation_passed=True,
            sample_count=60,
            minimum_sample_count=30,
            approval_id=approval_id,
            approved_by="test-reviewer",
            evidence_sha256="a" * 64,
        ),
    )


def trade(strategy, trade_id, day, pnl, risk=100):
    return ClosedStrategyTrade(
        strategy_id=strategy,
        trade_id=trade_id,
        closed_at=datetime.fromisoformat(day).replace(tzinfo=UTC),
        net_pnl=pnl,
        planned_risk_amount=risk,
    )


def test_strategy_metrics_calculate_expectancy_r_and_drawdown():
    report = analyze_strategy_performance(
        (
            trade("breakout", "t1", "2026-01-02", 200),
            trade("breakout", "t2", "2026-01-05", -100),
            trade("breakout", "t3", "2026-02-03", 100),
            trade("breakout", "t4", "2026-02-10", 0),
        )
    )
    assert report.strategy_count == 1
    assert report.trade_count == 4
    metrics = report.strategies[0]
    assert metrics.trade_count == 4
    assert metrics.wins == 2
    assert metrics.losses == 1
    assert metrics.breakeven == 1
    assert metrics.win_rate_fraction == pytest.approx(0.5)
    assert metrics.expectancy_per_trade == pytest.approx(50)
    assert metrics.profit_factor == pytest.approx(3)
    assert metrics.average_r_multiple == pytest.approx(0.5)
    assert metrics.median_r_multiple == pytest.approx(0.5)
    assert metrics.trade_equity_max_drawdown == pytest.approx(100)
    assert metrics.max_consecutive_losses == 1
    assert metrics.positive_month_fraction == pytest.approx(1)


def test_strategy_metrics_are_separated_by_strategy_id():
    report = analyze_strategy_performance(
        (
            trade("breakout", "b1", "2026-01-01", 100),
            trade("mean-reversion", "m1", "2026-01-02", -50),
            trade("breakout", "b2", "2026-01-03", -20),
        )
    )
    assert report.strategy_count == 2
    assert report.trade_count == 3
    by_id = {item.strategy_id: item for item in report.strategies}
    assert by_id["breakout"].expectancy_per_trade == pytest.approx(40)
    assert by_id["mean-reversion"].expectancy_per_trade == pytest.approx(-50)


def test_strategy_metrics_normalize_timezone_and_order_monthly_results():
    first = ClosedStrategyTrade(
        "intraday", "later-utc", datetime.fromisoformat("2026-02-01T01:00:00+02:00"),
        100, 50,
    )
    second = trade("intraday", "earlier-utc", "2026-01-31T22:30:00", -50, 50)
    report = analyze_strategy_performance((first, second))
    metrics = report.strategies[0]
    assert metrics.monthly_returns == (("2026-01", 50.0),)
    assert metrics.trade_count == 2
    assert metrics.max_consecutive_losses == 1


def test_strategy_metrics_reject_duplicate_ids_and_invalid_risk():
    report = analyze_strategy_performance(
        (
            trade("breakout", "same", "2026-01-01", 100),
            trade("other", "same", "2026-01-02", 50),
            trade("breakout", "bad-risk", "2026-01-03", 20, 0),
        )
    )
    assert report.trade_count == 1
    assert any("duplicate closed trade identity" in item for item in report.errors)
    assert any("invalid P&L or planned risk" in item for item in report.errors)


def test_strategy_metrics_reject_naive_timestamps():
    report = analyze_strategy_performance(
        (
            ClosedStrategyTrade(
                "breakout", "naive", datetime(2026, 1, 1), 10, 5
            ),
        )
    )
    assert report.trade_count == 0
    assert any("timezone-aware" in item for item in report.errors)



def test_strategy_performance_joins_fifo_segments_to_persisted_buy_lineage(tmp_path):
    from datetime import UTC
    from types import SimpleNamespace

    from akhand_arth.paper_accounting import PaperAccountingLedger
    
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="orb-v1",
        family="breakout",
        name="ORB V1",
        definition={"window": 15},
    )
    promote(registry, "orb-v1", 1, "approval-orb-v1")
    ledger = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=50_000,
        strategy_registry=registry,
    )
    fill = SimpleNamespace(
        execution_mode="paper_only",
        live_order_submitted=False,
        fill_id="buy-orb",
        approval_request_id="approval-orb",
        asset="NIFTY",
        quantity=10,
        fill_price=100.0,
        notional=1_000.0,
        total_costs=10.0,
        slippage_cost=5.0,
        brokerage=2.5,
        other_costs=2.5,
        filled_at_utc="2026-12-26T09:00:00+00:00",
    )
    ledger.record_buy(
        fill,
        strategy_id="orb-v1",
        strategy_family="breakout",
        planned_risk_amount=100,
        setup_tag="ORB",
    )
    ledger.record_sell(
        event_id="sell-orb",
        asset="NIFTY",
        quantity=5,
        price=120,
        brokerage=2,
        other_costs=3,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    report = build_strategy_performance_from_accounting(
        ledger.database_path, strategy_registry=registry
    )
    assert report.errors == ()
    assert report.strategy_count == 1
    assert report.trade_count == 1
    metric = report.strategies[0]
    assert metric.strategy_id == "orb-v1"
    assert metric.strategy_version == 1
    assert metric.expectancy_per_trade == pytest.approx(90)
    assert metric.average_r_multiple == pytest.approx(1.8)


def test_strategy_performance_keeps_versions_as_separate_series():
    report = analyze_strategy_performance(
        (
            ClosedStrategyTrade(
                "orb", "v1-trade", datetime(2026, 1, 1, tzinfo=UTC), 100, 50, 1
            ),
            ClosedStrategyTrade(
                "orb", "v2-trade", datetime(2026, 1, 2, tzinfo=UTC), -50, 50, 2
            ),
        )
    )
    assert report.strategy_count == 2
    assert {
        (item.strategy_id, item.strategy_version) for item in report.strategies
    } == {("orb", 1), ("orb", 2)}



def test_strategy_performance_surfaces_registry_family_mismatch(tmp_path):
    from datetime import UTC
    from types import SimpleNamespace

    from akhand_arth.paper_accounting import PaperAccountingLedger
    from akhand_arth.strategy_registry import StrategyRegistry

    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="mean-revert",
        family="mean-reversion",
        name="Mean Reversion",
        definition={"lookback": 20},
    )
    promote(registry, "mean-revert", 1, "approval-mean-revert")
    ledger = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=20_000,
        strategy_registry=registry,
    )
    fill = SimpleNamespace(
        execution_mode="paper_only",
        live_order_submitted=False,
        fill_id="buy-mr",
        approval_request_id="approval-mr",
        asset="NIFTY",
        quantity=5,
        fill_price=100.0,
        notional=500.0,
        total_costs=5.0,
        slippage_cost=2.5,
        brokerage=1.25,
        other_costs=1.25,
        filled_at_utc="2026-12-26T09:00:00+00:00",
    )
    ledger.record_buy(
        fill,
        strategy_id="mean-revert",
        strategy_family="mean-reversion",
        planned_risk_amount=50,
    )
    ledger.record_sell(
        event_id="sell-mr",
        asset="NIFTY",
        quantity=5,
        price=110,
        brokerage=1,
        other_costs=1,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    import sqlite3

    with sqlite3.connect(ledger.database_path) as db:
        db.execute(
            "UPDATE paper_trade_strategy_metadata "
            "SET strategy_family = 'breakout' WHERE buy_fill_id = 'buy-mr'"
        )
    report = build_strategy_performance_from_accounting(
        ledger.database_path, strategy_registry=registry
    )
    assert report.trade_count == 0
    assert any("family mismatch" in error for error in report.errors)
