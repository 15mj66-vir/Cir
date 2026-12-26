"""Tamper-evident audit trail joining paper approval, fill and accounting evidence.

The trail is an independent SQLite journal. It never submits broker orders.
Events are hash-chained; verification detects altered, removed or reordered rows.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from .paper_accounting import PaperAccountingLedger
from .paper_continuous_monitor import PaperMonitorReport
from .paper_execution import PaperSimulatedFill
from .paper_performance import PaperPerformanceReport
from .paper_risk_dashboard import PaperPortfolioRiskDashboard
from .paper_trade_approval import PaperTradeApprovalReceipt, PaperTradeApprovalRequest
from .portfolio_allocation_gate import GatedCapitalAllocation


@dataclass(frozen=True)
class PaperAuditVerification:
    valid: bool
    event_count: int
    last_hash: str
    errors: tuple[str, ...]


class PaperAuditTrail:
    """Append-only, hash-chained evidence journal for the paper workflow."""

    GENESIS = "0" * 64

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_audit_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _canonical(payload: dict[str, object]) -> str:
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        )

    def append(self, event_id: str, event_type: str, payload: dict[str, object]) -> str:
        """Append one unique event and return its SHA-256 chain hash."""
        if not event_id.strip() or not event_type.strip():
            raise ValueError("audit event identity cannot be blank")
        payload_json = self._canonical(payload)
        with self._connect() as db:
            previous = db.execute(
                "SELECT event_hash FROM paper_audit_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else self.GENESIS
            material = self._canonical(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "payload_json": payload_json,
                    "previous_hash": previous_hash,
                }
            )
            event_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
            try:
                db.execute(
                    """INSERT INTO paper_audit_events
                    (event_id, event_type, payload_json, previous_hash, event_hash)
                    VALUES (?, ?, ?, ?, ?)""",
                    (event_id, event_type, payload_json, previous_hash, event_hash),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate audit event ID or hash") from exc
        return event_hash

    def record_guarded_proposal(
        self,
        proposal: GatedCapitalAllocation,
        request: PaperTradeApprovalRequest,
    ) -> str:
        """Record full source, reconciliation and Guardian lineage before approval."""
        if (
            proposal.execution_mode != "paper_only"
            or not proposal.approval_required
            or not proposal.allocation.allowed
            or not proposal.risk_guardian_passed
            or proposal.risk_guardian_report is None
            or not proposal.risk_guardian_report.allowed
        ):
            raise ValueError("only fully cleared guarded paper proposals are auditable")
        if request.asset not in proposal.allocation.allocations:
            raise ValueError("approval request asset is absent from guarded proposal")
        item = proposal.allocation.allocations[request.asset]
        if (
            request.allocation_amount != item.allocation_amount
            or request.planned_risk_amount != item.planned_risk_amount
        ):
            raise ValueError("approval request does not match guarded allocation")
        guardian = proposal.risk_guardian_report
        payload = {
            "request_id": request.request_id,
            "proposal_fingerprint": request.proposal_fingerprint,
            "asset": request.asset,
            "allocation_amount": request.allocation_amount,
            "planned_risk_amount": request.planned_risk_amount,
            "capital": proposal.allocation.capital,
            "reconciliation_report_ids": dict(
                sorted(proposal.reconciliation_report_ids.items())
            ),
            "reconciliation_lineage": {
                key: dict(value)
                for key, value in sorted(proposal.reconciliation_lineage.items())
            },
            "dataset_batch_ids": {
                key: list(value)
                for key, value in sorted(proposal.dataset_batch_ids.items())
            },
            "guardian": {
                "allowed": guardian.allowed,
                "vetoes": list(guardian.vetoes),
                "warnings": list(guardian.warnings),
                "scaling_factors": dict(sorted(guardian.scaling_factors.items())),
                "sector_weights": dict(sorted(guardian.sector_weights.items())),
                "correlated_clusters": [list(item) for item in guardian.correlated_clusters],
            },
        }
        return self.append(
            f"proposal:{request.request_id}", "GUARDED_PROPOSAL", payload
        )

    def record_approval(self, receipt: PaperTradeApprovalReceipt) -> str:
        """Record a user's YES/NO receipt against a prior guarded proposal."""
        if receipt.execution_mode != "paper_only" or receipt.executed:
            raise ValueError("only non-executed paper approval receipts are auditable")
        with self._connect() as db:
            row = db.execute(
                """SELECT payload_json FROM paper_audit_events
                WHERE event_id = ? AND event_type = 'GUARDED_PROPOSAL'""",
                (f"proposal:{receipt.request_id}",),
            ).fetchone()
        if row is None:
            raise ValueError("approval has no prior guarded proposal audit")
        proposal = json.loads(row["payload_json"])
        if (
            proposal.get("proposal_fingerprint") != receipt.proposal_fingerprint
            or proposal.get("asset") != receipt.asset
            or proposal.get("allocation_amount") != receipt.allocation_amount
            or proposal.get("planned_risk_amount") != receipt.planned_risk_amount
        ):
            raise ValueError("approval receipt does not match guarded proposal")
        return self.append(
            f"approval:{receipt.request_id}",
            "APPROVAL",
            asdict(receipt),
        )

    def record_fill(self, fill: PaperSimulatedFill) -> str:
        """Record a simulated fill bound to the same approval and fingerprint."""
        if fill.execution_mode != "paper_only" or fill.live_order_submitted:
            raise ValueError("live fills cannot enter the paper audit trail")
        if not fill.fill_id or not fill.approval_request_id:
            raise ValueError("paper fill identity is incomplete")
        with self._connect() as db:
            row = db.execute(
                """SELECT payload_json FROM paper_audit_events
                WHERE event_id = ? AND event_type = 'APPROVAL'""",
                (f"approval:{fill.approval_request_id}",),
            ).fetchone()
        if row is None:
            raise ValueError("paper fill has no prior audited approval")
        approval = json.loads(row["payload_json"])
        with self._connect() as db:
            proposal_row = db.execute(
                """SELECT payload_json FROM paper_audit_events
                WHERE event_id = ? AND event_type = 'GUARDED_PROPOSAL'""",
                (f"proposal:{fill.approval_request_id}",),
            ).fetchone()
        if proposal_row is None:
            raise ValueError("paper fill has no prior guarded proposal lineage")
        proposal = json.loads(proposal_row["payload_json"])
        if (
            approval.get("decision") != "YES"
            or not approval.get("authorized")
            or approval.get("executed")
            or approval.get("proposal_fingerprint") != fill.proposal_fingerprint
            or approval.get("asset") != fill.asset
            or proposal.get("proposal_fingerprint") != fill.proposal_fingerprint
            or proposal.get("asset") != fill.asset
        ):
            raise ValueError("paper fill does not match an audited YES approval")
        return self.append(f"fill:{fill.fill_id}", "PAPER_FILL", asdict(fill))

    def record_accounting_reconciliation(
        self, *, reconciliation_id: str, ledger: PaperAccountingLedger
    ) -> str:
        """Record a reconciliation result; reject the snapshot if it fails."""
        report = ledger.reconcile()
        if not report.reconciled:
            raise ValueError(
                "paper accounting reconciliation failed: " + "; ".join(report.errors)
            )
        return self.append(
            f"accounting:{reconciliation_id}",
            "ACCOUNTING_RECONCILIATION",
            asdict(report),
        )

    def has_event(self, event_id: str, event_type: str) -> bool:
        """Check whether one exact event identity and type exist in the journal."""
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM paper_audit_events WHERE event_id = ? AND event_type = ?",
                (event_id, event_type),
            ).fetchone()
        return row is not None

    def verify(self) -> PaperAuditVerification:
        """Verify sequence continuity, canonical payloads and the full hash chain."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM paper_audit_events ORDER BY sequence"
            ).fetchall()
        errors: list[str] = []
        previous_hash = self.GENESIS
        expected_sequence = 1
        for row in rows:
            if row["sequence"] != expected_sequence:
                errors.append("audit sequence is not contiguous")
            try:
                payload = json.loads(row["payload_json"])
                canonical_payload = self._canonical(payload)
                material = self._canonical(
                    {
                        "event_id": row["event_id"],
                        "event_type": row["event_type"],
                        "payload_json": canonical_payload,
                        "previous_hash": previous_hash,
                    }
                )
            except (TypeError, ValueError, json.JSONDecodeError):
                errors.append(f"invalid audit payload at sequence {expected_sequence}")
                expected_sequence += 1
                previous_hash = row["event_hash"]
                continue
            calculated = hashlib.sha256(material.encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous_hash:
                errors.append(f"broken previous hash at sequence {expected_sequence}")
            if row["event_hash"] != calculated:
                errors.append(f"event hash mismatch at sequence {expected_sequence}")
            previous_hash = row["event_hash"]
            expected_sequence += 1
        return PaperAuditVerification(
            valid=not errors,
            event_count=len(rows),
            last_hash=previous_hash,
            errors=tuple(errors),
        )


    def record_daily_performance_reconciliation(
        self, *, reconciliation_id: str, ledger: PaperAccountingLedger
    ) -> str:
        """Audit daily cash/P&L buckets and trade-level realized attribution."""
        daily = ledger.daily_reconciliation()
        attribution = ledger.trade_pnl_attribution()
        if any(not item.reconciled for item in daily):
            raise ValueError("daily paper reconciliation contains failed buckets")
        return self.append(
            f"daily-performance:{reconciliation_id}",
            "DAILY_PERFORMANCE_RECONCILIATION",
            {
                "daily_buckets": [asdict(item) for item in daily],
                "trade_pnl_attribution": [asdict(item) for item in attribution],
            },
        )


    def record_performance_report(
        self, *, report_id: str, report: PaperPerformanceReport
    ) -> str:
        """Persist portfolio-level return, drawdown and risk-adjusted metrics."""
        if not report_id.strip():
            raise ValueError("performance report ID cannot be blank")
        if report.observation_count < 0 or report.closed_trade_count < 0:
            raise ValueError("performance report counts cannot be negative")
        optional_metrics = (
            report.win_rate_fraction,
            report.profit_factor,
            report.average_win,
            report.average_loss,
            report.sharpe_ratio,
            report.sortino_ratio,
            report.calmar_ratio,
            report.benchmark_return_fraction,
            report.excess_return_fraction,
        )
        numeric_values = (
            report.initial_equity,
            report.ending_equity,
            report.total_return_fraction,
            report.max_drawdown_fraction,
            report.gross_profit,
            report.gross_loss,
            *report.daily_returns,
            *report.weekly_returns,
            *report.monthly_returns,
        )
        if any(not math.isfinite(value) for value in numeric_values) or any(
            value is not None and not math.isfinite(value)
            for value in optional_metrics
        ):
            raise ValueError("performance report contains non-finite values")
        return self.append(
            f"performance:{report_id}",
            "PORTFOLIO_PERFORMANCE",
            asdict(report),
        )


    def record_risk_dashboard(
        self, *, dashboard_id: str, dashboard: PaperPortfolioRiskDashboard
    ) -> str:
        """Persist a validated paper risk dashboard as hash-chained evidence."""
        if not dashboard_id.strip():
            raise ValueError("risk dashboard ID cannot be blank")
        if not dashboard.accounting_reconciled:
            raise ValueError("unreconciled risk dashboard cannot be audited")
        if dashboard.execution_mode != "paper_only":
            raise ValueError("risk dashboard must be paper-only")
        return self.append(
            f"risk-dashboard:{dashboard_id}",
            "PAPER_PORTFOLIO_RISK_DASHBOARD",
            asdict(dashboard),
        )


    def record_monitor_report(self, report: PaperMonitorReport) -> str:
        """Anchor a paper monitor health observation in the audit hash chain."""
        if report.execution_mode != "paper_only":
            raise ValueError("monitor report must be paper-only")
        if report.status == "HEALTHY" and (
            not report.accounting_reconciled
            or not report.risk_allowed
            or not report.guardian_allowed
        ):
            raise ValueError("healthy monitor report contradicts risk evidence")
        return self.append(
            f"monitor:{report.monitor_id}",
            "PAPER_CONTINUOUS_MONITOR",
            asdict(report),
        )
