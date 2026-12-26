"""End-to-end historical-data to portfolio-allocation integration coverage."""

from datetime import timedelta
from pathlib import Path

from akhand_arth.capital_allocation import CapitalAllocationConstraints
from akhand_arth.historical_data import (
    HistoricalDataProvenance,
    load_historical_csv,
)
from akhand_arth.historical_reconciliation import reconcile_historical_sources
from akhand_arth.historical_store import HistoricalBarStore
from akhand_arth.portfolio_allocation_gate import build_reconciled_capital_allocation
from akhand_arth.portfolio_analytics import analyze_reconciled_store_sources
from akhand_arth.portfolio_readiness import build_backtest_readiness_report


INTERVAL = timedelta(minutes=1)


def _csv_for_closes(closes: tuple[float, ...]) -> str:
    lines = ["time,open,high,low,close,volume"]
    for index, close in enumerate(closes):
        stamp = f"2026-12-01T09:{15 + index:02d}:00+05:30"
        open_price = closes[index - 1] if index else close
        high = max(open_price, close) + 1
        low = min(open_price, close) - 1
        lines.append(
            f"{stamp},{open_price},{high},{low},{close},{100 + index}"
        )
    return "\n".join(lines) + "\n"


def _ingest_asset_source(
    tmp_path: Path,
    store: HistoricalBarStore,
    *,
    asset: str,
    instrument_id: str,
    source: str,
    closes: tuple[float, ...],
) -> None:
    path = tmp_path / f"{asset}-{source}.csv"
    path.write_text(_csv_for_closes(closes), encoding="utf-8")
    result = load_historical_csv(
        path,
        provenance=HistoricalDataProvenance(
            source_name=source,
            source_kind="licensed_vendor",
            entitled=True,
            timezone_name="Asia/Kolkata",
            instrument_id=instrument_id,
            interval=INTERVAL,
            expected_interval=INTERVAL,
        ),
    )
    assert result.report.eligible_for_signal
    store.ingest(result)


def test_two_source_history_flows_through_readiness_analytics_and_allocation(tmp_path):
    store = HistoricalBarStore(tmp_path / "portfolio.sqlite")
    instruments = {
        "NIFTY": ("NIFTY-TEST", (100.0, 102.0, 101.0, 104.0)),
        "BANKNIFTY": ("BANKNIFTY-TEST", (200.0, 201.0, 203.0, 202.0)),
    }
    reconciliations = {}
    try:
        for asset, (instrument_id, closes) in instruments.items():
            _ingest_asset_source(
                tmp_path, store, asset=asset, instrument_id=instrument_id,
                source="vendor-A", closes=closes,
            )
            _ingest_asset_source(
                tmp_path, store, asset=asset, instrument_id=instrument_id,
                source="vendor-B", closes=closes,
            )
            primary_path = tmp_path / f"{asset}-vendor-A.csv"
            secondary_path = tmp_path / f"{asset}-vendor-B.csv"
            primary = load_historical_csv(
                primary_path,
                provenance=HistoricalDataProvenance(
                    source_name="vendor-A", source_kind="licensed_vendor",
                    entitled=True, timezone_name="Asia/Kolkata",
                    instrument_id=instrument_id, interval=INTERVAL,
                    expected_interval=INTERVAL,
                ),
            )
            secondary = load_historical_csv(
                secondary_path,
                provenance=HistoricalDataProvenance(
                    source_name="vendor-B", source_kind="licensed_vendor",
                    entitled=True, timezone_name="Asia/Kolkata",
                    instrument_id=instrument_id, interval=INTERVAL,
                    expected_interval=INTERVAL,
                ),
            )
            reconciliations[asset] = reconcile_historical_sources(primary, secondary)

        readiness = build_backtest_readiness_report(
            store,
            {asset: value[0] for asset, value in instruments.items()},
            INTERVAL,
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations=reconciliations,
        )
        assert readiness.ready

        analytics = analyze_reconciled_store_sources(
            store,
            {asset: value[0] for asset, value in instruments.items()},
            INTERVAL,
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations=reconciliations,
        )
        assert analytics.converged
        assert set(analytics.dataset_lineage) == set(instruments)
        assert set(analytics.reconciliation_lineage) == set(instruments)

        proposal = build_reconciled_capital_allocation(
            readiness,
            analytics,
            reconciliations,
            CapitalAllocationConstraints(capital=2_000_000),
            planned_risk_fractions={"NIFTY": 0.001, "BANKNIFTY": 0.001},
            liquidity_capacities={"NIFTY": 1_000_000, "BANKNIFTY": 1_000_000},
            current_equity=2_000_000,
            peak_equity=2_000_000,
        )
        assert proposal.allocation.allowed
        assert proposal.execution_mode == "paper_only"
        assert proposal.approval_required
        assert set(proposal.reconciliation_report_ids) == set(instruments)
        assert all(proposal.dataset_batch_ids.values())
    finally:
        store.close()
