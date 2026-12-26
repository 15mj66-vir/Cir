"""Read-only, fail-closed inspection of persisted paper-trading restart state."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .paper_accounting import PaperAccountingLedger
from .paper_audit import PaperAuditTrail
from .paper_kill_switch import PaperKillSwitchController
from .paper_trade_attribution import build_paper_trade_attribution
from .position_reconciliation import reconcile_paper_positions


@dataclass(frozen=True)
class PaperRecoveryInspection:
    status: str
    execution_mode: str
    accounting_reconciled: bool
    position_reconciled: bool
    trade_attribution_reconciled: bool
    accounting_event_count: int
    kill_switch_state: str
    audit_configured: bool
    audit_valid: bool
    audit_event_count: int
    in_progress_approval_ids: tuple[str, ...]
    consumed_approval_count: int
    consumed_exit_approval_count: int
    errors: tuple[str, ...]


def inspect_paper_recovery(
    *,
    accounting: PaperAccountingLedger,
    kill_switch: PaperKillSwitchController,
    audit_trail: PaperAuditTrail | None,
) -> PaperRecoveryInspection:
    """Inspect persisted state after restart; never mutate or auto-recover it.

    An IN_PROGRESS approval is ambiguous: accounting may or may not have been
    posted before a process crash. Such claims are surfaced for manual
    reconciliation and are never automatically released or consumed.
    """
    reconciliation = accounting.reconcile()
    position_reconciliation = reconcile_paper_positions(accounting.database_path)
    trade_attribution = build_paper_trade_attribution(accounting.database_path)
    errors = list(reconciliation.errors)
    errors.extend(
        "position reconciliation failed: " + item
        for item in position_reconciliation.errors
    )
    errors.extend(
        "trade attribution reconciliation failed: " + item
        for item in trade_attribution.errors
    )
    connection = sqlite3.connect(accounting.database_path, timeout=10.0)
    try:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' "
            "AND name = 'paper_lifecycle_approvals'"
        ).fetchone()
        if table is None:
            in_progress: tuple[str, ...] = ()
            consumed = 0
        else:
            rows = connection.execute(
                "SELECT request_id, status FROM paper_lifecycle_approvals "
                "ORDER BY request_id"
            ).fetchall()
            in_progress = tuple(
                row[0] for row in rows if row[1] == "IN_PROGRESS"
            )
            consumed = sum(row[1] == "CONSUMED" for row in rows)
            invalid_claims = tuple(
                row[0] for row in rows if row[1] not in {"IN_PROGRESS", "CONSUMED"}
            )
            if invalid_claims:
                errors.append(
                    "unknown lifecycle approval states: " + ", ".join(invalid_claims)
                )
    finally:
        connection.close()

    if in_progress:
        errors.append(
            "unresolved IN_PROGRESS approval claims require manual reconciliation: "
            + ", ".join(in_progress)
        )

    exit_claims = ()
    with sqlite3.connect(accounting.database_path, timeout=10.0) as db:
        exit_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' "
            "AND name = 'paper_exit_approval_claims'"
        ).fetchone()
        if exit_table is not None:
            exit_claims = tuple(
                db.execute(
                    "SELECT approval_id, event_id FROM paper_exit_approval_claims "
                    "ORDER BY approval_id"
                ).fetchall()
            )

    state = kill_switch.state
    if state not in {"ARMED", "BLOCKED"}:
        errors.append("kill-switch state is invalid")
    audit_configured = audit_trail is not None
    audit_valid = False
    audit_event_count = 0
    if audit_trail is None:
        errors.append("audit trail is not configured; restart integrity is unverified")
    else:
        verification = audit_trail.verify()
        audit_valid = verification.valid
        audit_event_count = verification.event_count
        if not verification.valid:
            errors.extend(
                "audit verification failed: " + item
                for item in verification.errors
            )
        for approval_id, event_id in exit_claims:
            if not audit_trail.has_event(
                f"paper-exit:{event_id}", "PAPER_EXIT_SIMULATED"
            ):
                errors.append(
                    "exit accounting claim has no matching audit outcome: "
                    + approval_id
                )

    if errors:
        status = "BLOCKED"
    elif state == "BLOCKED":
        status = "RECOVERY_REQUIRED"
    else:
        status = "READY"

    return PaperRecoveryInspection(
        status=status,
        execution_mode="paper_only",
        accounting_reconciled=reconciliation.reconciled,
        position_reconciled=position_reconciliation.reconciled,
        trade_attribution_reconciled=trade_attribution.reconciled,
        accounting_event_count=reconciliation.event_count,
        kill_switch_state=state,
        audit_configured=audit_configured,
        audit_valid=audit_valid,
        audit_event_count=audit_event_count,
        in_progress_approval_ids=in_progress,
        consumed_approval_count=consumed,
        consumed_exit_approval_count=len(exit_claims),
        errors=tuple(errors),
    )
