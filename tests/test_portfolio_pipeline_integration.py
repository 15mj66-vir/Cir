"""End-to-end historical-data to portfolio-allocation integration coverage."""

from datetime import timedelta  # noqa: I001
from pathlib import Path

import akhand_arth.capital_allocation as capital_allocation
import akhand_arth.historical_data as historical_data
import akhand_arth.historical_reconciliation as historical_reconciliation
import akhand_arth.historical_store as historical_store
import akhand_arth.portfolio_allocation_gate as portfolio_allocation_gate
import akhand_arth.portfolio_analytics as portfolio_analytics
import akhand_arth.portfolio_risk_guardian as portfolio_risk_guardian
import akhand_arth.portfolio_readiness as portfolio_readiness
from akhand_arth.portfolio_risk import PortfolioPosition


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
    store: historical_store.HistoricalBarStore,
    *,
    asset: str,
    instrument_id: str,
    source: str,
    closes: tuple[float, ...],
) -> None:
    path = tmp_path / f"{asset}-{source}.csv"
    path.write_text(_csv_for_closes(closes), encoding="utf-8")
    result = historical_data.load_historical_csv(
        path,
        provenance=historical_data.HistoricalDataProvenance(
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


def test_two_source_history_flows_through_readiness_analytics_and_allocation(tmp_path, monkeypatch):
    store = historical_store.HistoricalBarStore(tmp_path / "portfolio.sqlite")
    instruments = {
        "NIFTY": ("NIFTY-TEST", (100.0, 102.0, 101.0, 104.0)),
        "BANKNIFTY": ("BANKNIFTY-TEST", (200.0, 201.0, 203.0, 202.0)),
    }
    reconciliations = {}
    captured_stress = {}
    original_stress_builder = portfolio_allocation_gate.build_covariance_stress_report

    def capture_stress(analytics, **kwargs):
        captured_stress.update(kwargs)
        return original_stress_builder(analytics, **kwargs)

    monkeypatch.setattr(
        portfolio_allocation_gate, "build_covariance_stress_report", capture_stress
    )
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
            primary = historical_data.load_historical_csv(
                primary_path,
                provenance=historical_data.HistoricalDataProvenance(
                    source_name="vendor-A", source_kind="licensed_vendor",
                    entitled=True, timezone_name="Asia/Kolkata",
                    instrument_id=instrument_id, interval=INTERVAL,
                    expected_interval=INTERVAL,
                ),
            )
            secondary = historical_data.load_historical_csv(
                secondary_path,
                provenance=historical_data.HistoricalDataProvenance(
                    source_name="vendor-B", source_kind="licensed_vendor",
                    entitled=True, timezone_name="Asia/Kolkata",
                    instrument_id=instrument_id, interval=INTERVAL,
                    expected_interval=INTERVAL,
                ),
            )
            reconciliations[asset] = historical_reconciliation.reconcile_historical_sources(
                primary, secondary
            )

        readiness = portfolio_readiness.build_backtest_readiness_report(
            store,
            {asset: value[0] for asset, value in instruments.items()},
            INTERVAL,
            primary_source="vendor-A",
            secondary_source="vendor-B",
            reconciliations=reconciliations,
        )
        assert readiness.ready

        analytics = portfolio_analytics.analyze_reconciled_store_sources(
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

        proposal = portfolio_allocation_gate.build_guarded_reconciled_capital_allocation(
            readiness,
            analytics,
            reconciliations,
            capital_allocation.CapitalAllocationConstraints(capital=2_000_000),
            planned_risk_fractions={"NIFTY": 0.001, "BANKNIFTY": 0.001},
            liquidity_capacities={"NIFTY": 1_000_000, "BANKNIFTY": 1_000_000},
            existing_positions=(PortfolioPosition("NIFTY", 100_000, 500),),
            asset_to_sector={"NIFTY": "Index", "BANKNIFTY": "Index"},
            guardian_limits=portfolio_risk_guardian.RiskGuardianLimits(
                max_sector_weight=1.0,
                max_correlated_cluster_weight=1.0,
                max_stress_loss_fraction=0.5,
                max_var_fraction=0.5,
            ),
            current_equity=2_000_000,
            peak_equity=2_000_000,
        )
        assert proposal.allocation.allowed
        assert proposal.risk_guardian_passed
        assert proposal.risk_guardian_report is not None
        expected_nifty = (
            100_000 + proposal.allocation.allocations["NIFTY"].allocation_amount
        ) / 2_000_000
        expected_banknifty = proposal.allocation.allocations["BANKNIFTY"].allocation_amount / 2_000_000
        assert captured_stress["weights"] == {
            "NIFTY": expected_nifty,
            "BANKNIFTY": expected_banknifty,
        }
        assert sum(captured_stress["weights"].values()) < 1.0
        assert proposal.execution_mode == "paper_only"
        assert proposal.approval_required
        assert set(proposal.reconciliation_report_ids) == set(instruments)
        assert all(proposal.dataset_batch_ids.values())
    finally:
        store.close()
