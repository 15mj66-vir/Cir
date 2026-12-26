from types import SimpleNamespace

import pytest

from akhand_arth.capital_allocation import CapitalAllocationConstraints
from akhand_arth.portfolio_allocation_gate import build_reconciled_capital_allocation


def fixtures(*, ready=True, batch_ids=("batch-a",), report_id="report-a"):
    report = SimpleNamespace(
        instrument_id="NIFTY-TEST",
        interval_seconds=60,
        eligible_for_signal=True,
        reasons=(),
        discrepancies=(),
        report_id=report_id,
    )
    readiness = SimpleNamespace(
        ready=ready,
        interval_seconds=60,
        assets=(
            SimpleNamespace(
                asset="NIFTY",
                instrument_id="NIFTY-TEST",
                ready=ready,
                signal_eligible=ready,
            ),
        ),
    )
    analytics = SimpleNamespace(
        assets=("NIFTY",),
        converged=True,
        reconciliation_lineage={
            "NIFTY": {
                "report_id": report_id,
                "instrument_id": "NIFTY-TEST",
                "interval_seconds": 60,
                "matched_timestamps_sha256": "abc123",
            }
        },
        dataset_lineage={"NIFTY": batch_ids},
        minimum_variance_weights={"NIFTY": 1.0},
    )
    return readiness, analytics, {"NIFTY": report}


def build(readiness, analytics, reports):
    return build_reconciled_capital_allocation(
        readiness,
        analytics,
        reports,
        CapitalAllocationConstraints(capital=2_000_000),
        planned_risk_fractions={"NIFTY": 0.001},
        liquidity_capacities={"NIFTY": 1_000_000},
        current_equity=2_000_000,
        peak_equity=2_000_000,
    )


def test_reconciled_gate_returns_paper_only_proposal_with_evidence():
    readiness, analytics, reports = fixtures()
    result = build(readiness, analytics, reports)
    assert result.readiness_passed
    assert result.analytics_converged
    assert result.execution_mode == "paper_only"
    assert result.approval_required
    assert result.reconciliation_report_ids == {"NIFTY": "report-a"}
    assert result.dataset_batch_ids == {"NIFTY": ("batch-a",)}
    assert result.allocation.allowed


def test_reconciled_gate_blocks_unready_portfolio():
    readiness, analytics, reports = fixtures(ready=False)
    with pytest.raises(ValueError, match="readiness gate"):
        build(readiness, analytics, reports)


def test_reconciled_gate_blocks_missing_dataset_lineage():
    readiness, analytics, reports = fixtures(batch_ids=())
    with pytest.raises(ValueError, match="dataset batch lineage"):
        build(readiness, analytics, reports)


def test_reconciled_gate_blocks_reconciliation_identity_mismatch():
    readiness, analytics, reports = fixtures(report_id="actual-report")
    analytics.reconciliation_lineage["NIFTY"]["report_id"] = "stale-report"
    with pytest.raises(ValueError, match="identity mismatch"):
        build(readiness, analytics, reports)


def test_reconciled_gate_blocks_nonconverged_analytics():
    readiness, analytics, reports = fixtures()
    analytics.converged = False
    with pytest.raises(ValueError, match="has not converged"):
        build(readiness, analytics, reports)
