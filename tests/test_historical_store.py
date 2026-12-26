from datetime import datetime, timedelta
from pathlib import Path

import pytest

from akhand_arth.historical_data import HistoricalDataProvenance, load_historical_csv
from akhand_arth.historical_reconciliation import reconcile_historical_sources
from akhand_arth.historical_store import HistoricalBarStore, HistoricalStoreError
from akhand_arth.portfolio_analytics import analyze_reconciled_store_sources
from akhand_arth.portfolio_backtest import (
    backtest_reconciled_store_sources,
    load_price_observations_from_store,
)
from akhand_arth.portfolio_data_quality_dashboard import (
    build_portfolio_data_quality_dashboard,
)
from akhand_arth.portfolio_readiness import build_backtest_readiness_report


def make_result(
    tmp_path: Path, rows: str, *, entitled=True, source_name="vendor-A", instrument_id="NIFTY-TEST"
):
    path = tmp_path / "bars.csv"
    path.write_text(
        "time,open,high,low,close,volume\n" + rows,
        encoding="utf-8",
    )
    provenance = HistoricalDataProvenance(
        source_name=source_name,
        source_kind="licensed_vendor",
        entitled=entitled,
        timezone_name="Asia/Kolkata",
        instrument_id=instrument_id,
        interval=timedelta(minutes=1),
        expected_interval=timedelta(minutes=1),
    )
    return load_historical_csv(path, provenance=provenance)


def test_ingest_is_idempotent_and_persists_provenance(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    first = store.ingest(result)
    second = store.ingest(result)
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert second["unchanged"] == 2
    assert len(store.load("NIFTY-TEST", timedelta(minutes=1))) == 2
    signal_rows = store.load_signal_eligible(
        "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
    )
    assert all(row["batch_ids"] == (first["batch_id"],) for row in signal_rows)
    observations = load_price_observations_from_store(
        store, "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
    )
    assert all(item.dataset_batch_ids == (first["batch_id"],) for item in observations)
    store.close()


def test_unentitled_history_can_be_stored_for_research_but_not_signal(tmp_path):
    result = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n", entitled=False
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    stored = store.ingest(result)
    assert stored["eligible_for_signal"] is False
    store.close()


def test_signal_read_exposes_multiple_eligible_batch_versions(tmp_path):
    rows = "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
    first_result = make_result(tmp_path, rows, entitled=True)
    first_store = HistoricalBarStore(tmp_path / "history.sqlite")
    first_batch = first_store.ingest(first_result)
    first_store.close()

    second_path = tmp_path / "second.csv"
    second_path.write_text(
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
        encoding="utf-8",
    )
    second_provenance = HistoricalDataProvenance(
        source_name="vendor-A", source_kind="licensed_vendor", entitled=True,
        timezone_name="UTC", instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1), expected_interval=timedelta(minutes=1),
    )
    second_result = load_historical_csv(second_path, provenance=second_provenance)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    second_batch = store.ingest(second_result)
    rows_loaded = store.load_signal_eligible(
        "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
    )
    assert first_batch["batch_id"] != second_batch["batch_id"]
    assert rows_loaded[0]["batch_ids"] == tuple(sorted((
        first_batch["batch_id"], second_batch["batch_id"]
    )))
    store.close()


def test_ineligible_reimport_version_blocks_signal_read(tmp_path):
    rows = "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
    entitled = make_result(tmp_path, rows, entitled=True)
    unentitled = make_result(tmp_path, rows, entitled=False)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    first = store.ingest(entitled)
    second = store.ingest(unentitled)
    assert first["batch_id"] != second["batch_id"]
    with pytest.raises(HistoricalStoreError, match="ineligible dataset version"):
        store.load_signal_eligible(
            "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
        )
    store.close()


def test_conflicting_reingestion_rolls_back(tmp_path):
    first = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
    )
    second = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,104,99,103,10\n"
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(first)
    with pytest.raises(HistoricalStoreError, match="conflicting historical bar"):
        store.ingest(second)
    bars = store.load("NIFTY-TEST", timedelta(minutes=1))
    assert len(bars) == 1
    assert bars[0]["close"] == 101
    store.close()


def test_research_ineligible_history_is_rejected(tmp_path):
    result = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,nan,102,99,101,10\n"
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    with pytest.raises(HistoricalStoreError, match="research-ineligible"):
        store.ingest(result)
    store.close()


def test_backfill_planner_groups_missing_windows_without_filling(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:18:00+05:30,101,103,100,102,12\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(result)
    windows = store.plan_backfill(
        "NIFTY-TEST",
        timedelta(minutes=1),
        start=datetime.fromisoformat("2026-12-01T09:15:00+05:30"),
        end=__import__("datetime").datetime.fromisoformat("2026-12-01T09:18:00+05:30"),
    )
    assert windows == [
        (
            __import__("datetime").datetime.fromisoformat("2026-12-01T09:16:00+05:30"),
            __import__("datetime").datetime.fromisoformat("2026-12-01T09:17:00+05:30"),
        )
    ]
    store.close()


def test_backfill_requires_aware_dates_and_bounds(tmp_path):
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    with pytest.raises(ValueError, match="start must be timezone-aware"):
        store.plan_backfill(
            "NIFTY-TEST", timedelta(minutes=1),
            start=datetime(2026, 12, 1, 9, 15),
            end=__import__("datetime").datetime.fromisoformat("2026-12-01T09:20:00+05:30"),
        )
    store.close()


def test_signal_eligible_store_adapter_feeds_portfolio_backtest(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,103,14\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(result)
    observations = load_price_observations_from_store(
        store, "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
    )
    assert len(observations) == 3
    assert [item.close for item in observations] == [101, 102, 103]
    store.close()


def test_signal_eligible_store_adapter_rejects_unentitled_source(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
        entitled=False,
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(result)
    with pytest.raises(HistoricalStoreError, match="not fully eligible for signal"):
        load_price_observations_from_store(
            store, "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
        )
    store.close()


def test_reconciled_sources_orchestrator_runs_portfolio_backtest(tmp_path):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A")
    secondary = make_result(tmp_path, rows, source_name="vendor-B")
    reconciliation = reconcile_historical_sources(primary, secondary)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(primary)
    store.ingest(secondary)
    result = backtest_reconciled_store_sources(
        store,
        {"NIFTY": "NIFTY-TEST"},
        timedelta(minutes=1),
        primary_source="vendor-A",
        secondary_source="vendor-B",
        reconciliations={"NIFTY": reconciliation},
        beginning_weights={"NIFTY": 1.0},
        initial_capital=100_000,
    )
    assert result.portfolio_return == pytest.approx(0.04)
    lineage = result.reconciliation_lineage["NIFTY"]
    assert lineage["report_id"] == reconciliation.report_id
    assert lineage["instrument_id"] == "NIFTY-TEST"
    assert lineage["interval_seconds"] == 60
    assert lineage["primary_source"] == "vendor-A"
    assert lineage["secondary_source"] == "vendor-B"
    assert lineage["matched_bars"] == 3
    assert len(lineage["matched_timestamps_sha256"]) == 64
    store.close()


def test_reconciled_sources_orchestrator_blocks_discrepant_sources(tmp_path):
    primary = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n",
        source_name="vendor-A",
    )
    secondary = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,106,101,105,14\n",
        source_name="vendor-B",
    )
    reconciliation = reconcile_historical_sources(primary, secondary)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(primary)
    store.ingest(secondary)
    with pytest.raises(ValueError, match="not signal-eligible"):
        backtest_reconciled_store_sources(
            store,
            {"NIFTY": "NIFTY-TEST"},
            timedelta(minutes=1),
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations={"NIFTY": reconciliation},
            beginning_weights={"NIFTY": 1.0},
            initial_capital=100_000,
        )
    store.close()


def test_reconciled_sources_orchestrator_rejects_report_for_other_instrument(
    tmp_path,
):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A", instrument_id="OTHER")
    secondary = make_result(tmp_path, rows, source_name="vendor-B", instrument_id="OTHER")
    reconciliation = reconcile_historical_sources(primary, secondary)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    with pytest.raises(ValueError, match="instrument or interval does not match"):
        backtest_reconciled_store_sources(
            store,
            {"NIFTY": "NIFTY-TEST"},
            timedelta(minutes=1),
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations={"NIFTY": reconciliation},
            beginning_weights={"NIFTY": 1.0},
            initial_capital=100_000,
        )
    store.close()


def test_readiness_report_passes_only_when_both_sources_and_report_align(tmp_path):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A")
    secondary = make_result(tmp_path, rows, source_name="vendor-B")
    reconciliation = reconcile_historical_sources(primary, secondary)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(primary)
    store.ingest(secondary)
    report = build_backtest_readiness_report(
        store,
        {"NIFTY": "NIFTY-TEST"},
        timedelta(minutes=1),
        primary_source="vendor-A",
        secondary_source="vendor-B",
        reconciliations={"NIFTY": reconciliation},
        expected_timestamps={"NIFTY": [
            datetime.fromisoformat("2026-12-01T09:15:00+05:30"),
            datetime.fromisoformat("2026-12-01T09:16:00+05:30"),
            datetime.fromisoformat("2026-12-01T09:17:00+05:30"),
        ]},
    )
    assert report.ready
    assert report.assets[0].source_agreement
    assert report.assets[0].expected_bars == 3
    assert report.to_dict()["ready"] is True
    dashboard = build_portfolio_data_quality_dashboard(report)
    assert dashboard.total_assets == 1
    assert dashboard.ready_assets == 1
    assert dashboard.assets[0].primary_coverage_fraction == pytest.approx(1.0)
    assert dashboard.to_dict()["ready"] is True
    store.close()


def test_readiness_report_blocks_missing_expected_timestamp(tmp_path):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A")
    secondary = make_result(tmp_path, rows, source_name="vendor-B")
    reconciliation = reconcile_historical_sources(primary, secondary)
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(primary)
    store.ingest(secondary)
    report = build_backtest_readiness_report(
        store,
        {"NIFTY": "NIFTY-TEST"},
        timedelta(minutes=1),
        primary_source="vendor-A",
        secondary_source="vendor-B",
        reconciliations={"NIFTY": reconciliation},
        expected_timestamps={"NIFTY": [
            datetime.fromisoformat("2026-12-01T09:15:00+05:30"),
            datetime.fromisoformat("2026-12-01T09:16:00+05:30"),
            datetime.fromisoformat("2026-12-01T09:17:00+05:30"),
            datetime.fromisoformat("2026-12-01T09:18:00+05:30"),
        ]},
    )
    assert not report.ready
    assert len(report.assets[0].missing_primary_timestamps) == 1
    assert "expected timestamp coverage is incomplete" in report.assets[0].reasons
    dashboard = build_portfolio_data_quality_dashboard(report)
    assert dashboard.blocked_assets == 1
    assert dashboard.missing_primary_bars == 1
    assert dashboard.assets[0].primary_coverage_fraction == pytest.approx(0.75)
    assert not dashboard.ready
    store.close()



def test_reconciliation_report_identity_changes_with_evidence_scope(tmp_path):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A")
    secondary = make_result(tmp_path, rows, source_name="vendor-B")
    report = reconcile_historical_sources(primary, secondary)
    original_id = report.report_id
    report.matched_timestamps.pop()
    assert report.report_id != original_id



def test_reconciled_store_sources_feed_covariance_with_audit_lineage(tmp_path):
    rows_a = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
        "2026-12-01T09:18:00+05:30,103,105,102,103,16\n"
    )
    rows_b = (
        "2026-12-01T09:15:00+05:30,200,202,199,200,10\n"
        "2026-12-01T09:16:00+05:30,201,203,200,202,12\n"
        "2026-12-01T09:17:00+05:30,202,204,201,204,14\n"
        "2026-12-01T09:18:00+05:30,203,205,202,203,16\n"
    )
    p1 = make_result(tmp_path, rows_a, source_name="vendor-A", instrument_id="NIFTY-TEST")
    s1 = make_result(tmp_path, rows_a, source_name="vendor-B", instrument_id="NIFTY-TEST")
    p2 = make_result(tmp_path, rows_b, source_name="vendor-A", instrument_id="BANK-TEST")
    s2 = make_result(tmp_path, rows_b, source_name="vendor-B", instrument_id="BANK-TEST")
    reports = {
        "NIFTY": reconcile_historical_sources(p1, s1),
        "BANK": reconcile_historical_sources(p2, s2),
    }
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    for result in (p1, s1, p2, s2):
        store.ingest(result)
    result = analyze_reconciled_store_sources(
        store,
        {"NIFTY": "NIFTY-TEST", "BANK": "BANK-TEST"},
        timedelta(minutes=1),
        primary_source="vendor-A",
        secondary_source="vendor-B",
        reconciliations=reports,
    )
    assert result.converged
    assert set(result.reconciliation_lineage) == {"BANK", "NIFTY"}
    assert result.reconciliation_lineage["NIFTY"]["report_id"] == reports["NIFTY"].report_id
    assert result.dataset_lineage["NIFTY"]
    assert len(result.reconciliation_lineage["BANK"]["matched_timestamps_sha256"]) == 64
    store.close()


def test_reconciled_covariance_blocks_report_with_wrong_timestamp_scope(tmp_path):
    rows = (
        "2026-12-01T09:15:00+05:30,100,102,99,100,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:17:00+05:30,102,104,101,104,14\n"
        "2026-12-01T09:18:00+05:30,103,105,102,103,16\n"
    )
    primary = make_result(tmp_path, rows, source_name="vendor-A")
    secondary = make_result(tmp_path, rows, source_name="vendor-B")
    report = reconcile_historical_sources(primary, secondary)
    report.matched_timestamps.pop()
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(primary)
    store.ingest(secondary)
    with pytest.raises(ValueError, match="stored timestamps do not match reconciliation report"):
        analyze_reconciled_store_sources(
            store,
            {"NIFTY": "NIFTY-TEST"},
            timedelta(minutes=1),
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations={"NIFTY": report},
        )
    store.close()
