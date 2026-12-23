"""Read-only reconciliation between the durable paper ledger and audit chain."""
from __future__ import annotations

from dataclasses import dataclass

from akhand_arth.execution_audit import SQLiteExecutionAudit
from akhand_arth.paper_execution import SQLitePaperLedger


@dataclass(frozen=True)
class ExecutionReconciliationReport:
    """Evidence-only reconciliation result; never repairs or submits orders."""

    consistent: bool
    ledger_fill_count: int
    audited_fill_count: int
    issues: tuple[str, ...]


def reconcile_paper_execution(
    *,
    ledger: SQLitePaperLedger,
    audit: SQLiteExecutionAudit,
) -> ExecutionReconciliationReport:
    """Compare durable simulated fills with their hash-chained audit events."""
    issues: list[str] = []
    if ledger.database_path == ":memory:" or audit.database_path == ":memory:":
        issues.append("reconciliation requires file-backed ledger and audit stores")
    if ledger.database_path != audit.database_path:
        issues.append("ledger and audit stores do not share the same database path")
    if not audit.verify():
        issues.append("audit hash-chain integrity verification failed")

    fills = ledger.list_fills()
    events = audit.list_events()
    audited = [
        event for event in events
        if event["event_type"] == "paper_fill_recorded"
    ]
    fill_by_id = {fill.proposal_id: fill for fill in fills}
    event_by_id: dict[str, list[dict]] = {}
    for event in audited:
        event_by_id.setdefault(event["proposal_id"], []).append(event)

    for proposal_id, fill in fill_by_id.items():
        matching = event_by_id.get(proposal_id, [])
        if not matching:
            issues.append(f"paper fill {proposal_id} has no audit event")
            continue
        if len(matching) != 1:
            issues.append(f"paper fill {proposal_id} has {len(matching)} audit events")
            continue
        payload = matching[0]["payload"]
        expected = {
            "proposal_hash": fill.proposal_hash,
            "instrument": fill.instrument,
            "side": fill.side,
            "lots": fill.lots,
            "lot_size": fill.lot_size,
            "assumed_price": fill.assumed_price,
            "simulated": fill.simulated,
            "execution_mode": fill.execution_mode,
        }
        for field, value in expected.items():
            if payload.get(field) != value:
                issues.append(
                    f"paper fill {proposal_id} audit field mismatch: {field}"
                )

    for proposal_id, matching in event_by_id.items():
        if proposal_id not in fill_by_id:
            issues.append(f"audit fill event {proposal_id} has no ledger fill")
        elif len(matching) > 1:
            # The duplicate is already reported from the ledger-side comparison.
            continue

    return ExecutionReconciliationReport(
        consistent=not issues,
        ledger_fill_count=len(fills),
        audited_fill_count=len(audited),
        issues=tuple(issues),
    )
