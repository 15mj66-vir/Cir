"""Orchestrate the complete approval-gated paper trade lifecycle.

Entry and exit are simulated only from caller-supplied inputs. The persistent
kill switch blocks new entries, and the FIFO accounting ledger is the sole
source of paper cash and open-position state.
"""
from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime

from .paper_accounting import PaperAccountingLedger
from .paper_execution import (
    PaperFillResult,
    simulate_approved_paper_fill,
)
from .paper_exit_execution import (
    PaperExitApproval,
    PaperExitSimulation,
    simulate_approved_paper_exit,
)
from .paper_kill_switch import (
    PaperExitProposal,
    PaperKillSwitchController,
)
from .paper_trade_approval import PaperTradeApprovalReceipt
from .strategy_registry import StrategyRegistry
from .portfolio_risk import PortfolioPosition, PortfolioRiskLimits


@dataclass(frozen=True)
class PaperEntryLifecycleResult:
    fill_result: PaperFillResult
    accounting_reconciled: bool
    cash_balance: float
    open_positions: dict[str, int]
    execution_mode: str = "paper_only"


@dataclass(frozen=True)
class PaperExitLifecycleResult:
    exit_result: PaperExitSimulation
    accounting_reconciled: bool
    cash_balance: float
    open_positions: dict[str, int]
    execution_mode: str = "paper_only"


class PaperTradeLifecycle:
    """Gate entries through kill-switch; account only explicit paper fills."""

    def __init__(
        self,
        *,
        kill_switch: PaperKillSwitchController,
        accounting: PaperAccountingLedger,
        audit_trail=None,
        strategy_registry: StrategyRegistry | None = None,
    ) -> None:
        self.kill_switch = kill_switch
        self.accounting = accounting
        self.audit_trail = audit_trail
        if (
            strategy_registry is not None
            and accounting.strategy_registry is not None
            and strategy_registry is not accounting.strategy_registry
        ):
            raise ValueError(
                "paper lifecycle and accounting must share one strategy registry"
            )
        self.strategy_registry = strategy_registry or accounting.strategy_registry
        if self.strategy_registry is not None:
            self.accounting.strategy_registry = self.strategy_registry
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_lifecycle_approvals (
                    request_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('IN_PROGRESS', 'CONSUMED'))
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.accounting.database_path,
            timeout=10.0,
            isolation_level="IMMEDIATE",
        )
        return db

    def enter(
        self,
        receipt: PaperTradeApprovalReceipt,
        *,
        reference_price: float,
        lot_size: int,
        slippage_bps: float,
        brokerage: float,
        other_costs: float,
        existing_positions: tuple[PortfolioPosition, ...],
        risk_limits: PortfolioRiskLimits,
        current_equity: float,
        peak_equity: float,
        filled_at: datetime,
        strategy_id: str | None = None,
        strategy_family: str | None = None,
        strategy_version: int = 1,
        setup_tag: str = "",
    ) -> PaperEntryLifecycleResult:
        """Simulate and account an entry only when the kill switch is ARMED."""
        if self.kill_switch.state != "ARMED":
            raise ValueError("paper kill switch is BLOCKED; new entries are disabled")
        if receipt.decision.value != "YES" or not receipt.authorized:
            raise ValueError("explicit YES paper approval is required")
        if strategy_id is not None and self.strategy_registry is None:
            raise ValueError(
                "paper entry blocked: strategy registry is required for strategy-linked entry"
            )
        if self.strategy_registry is not None:
            if not strategy_id or not strategy_family:
                raise ValueError(
                    "registry-gated paper entry requires strategy ID and family"
                )
            try:
                registered = self.strategy_registry.get_version(
                    strategy_id, strategy_version
                )
            except ValueError as exc:
                raise ValueError(
                    "paper entry blocked: strategy version is not registered"
                ) from exc
            if registered.status != "ACTIVE":
                raise ValueError(
                    "paper entry blocked: strategy version is not ACTIVE"
                )
            if registered.family != strategy_family:
                raise ValueError(
                    "paper entry blocked: strategy family does not match registry"
                )
        try:
            with self._connect() as db:
                db.execute(
                    "INSERT INTO paper_lifecycle_approvals VALUES (?, 'IN_PROGRESS')",
                    (receipt.request_id,),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("paper approval request has already been consumed") from exc
        try:
            result = simulate_approved_paper_fill(
                receipt,
                reference_price=reference_price,
                lot_size=lot_size,
                slippage_bps=slippage_bps,
                brokerage=brokerage,
                other_costs=other_costs,
                existing_positions=existing_positions,
                risk_limits=risk_limits,
                current_equity=current_equity,
                peak_equity=peak_equity,
                filled_at=filled_at,
            )
            self.accounting.record_buy(
                result.fill,
                strategy_id=strategy_id,
                strategy_family=strategy_family,
                strategy_version=strategy_version,
                planned_risk_amount=receipt.planned_risk_amount,
                setup_tag=setup_tag,
            )
            with self._connect() as db:
                db.execute(
                    "UPDATE paper_lifecycle_approvals SET status = 'CONSUMED' "
                    "WHERE request_id = ?",
                    (receipt.request_id,),
                )
        except Exception:
            with self._connect() as db:
                db.execute(
                    "DELETE FROM paper_lifecycle_approvals "
                    "WHERE request_id = ? AND status = 'IN_PROGRESS'",
                    (receipt.request_id,),
                )
            raise
        reconciliation = self.accounting.reconcile()
        if self.audit_trail is not None:
            self.audit_trail.append(
                f"lifecycle-entry:{result.fill.fill_id}",
                "PAPER_LIFECYCLE_ENTRY",
                {
                    "approval_receipt": asdict(receipt),
                    "fill": asdict(result.fill),
                    "risk_report": asdict(result.risk_report),
                    "accounting_reconciliation": asdict(reconciliation),
                },
            )
        if not reconciliation.reconciled:
            raise ValueError(
                "paper entry posted but accounting reconciliation failed: "
                + "; ".join(reconciliation.errors)
            )
        snapshot = self.accounting.snapshot()
        return PaperEntryLifecycleResult(
            fill_result=result,
            accounting_reconciled=reconciliation.reconciled,
            cash_balance=snapshot.cash_balance,
            open_positions=snapshot.positions,
        )

    def exit(
        self,
        proposal: PaperExitProposal,
        approval: PaperExitApproval,
        *,
        exit_price: float,
        brokerage: float,
        other_costs: float,
        occurred_at: datetime,
    ) -> PaperExitLifecycleResult:
        """Post an explicitly approved paper exit and reconcile the account."""
        result = simulate_approved_paper_exit(
            proposal,
            approval,
            exit_price=exit_price,
            brokerage=brokerage,
            other_costs=other_costs,
            occurred_at=occurred_at,
            accounting=self.accounting,
            audit_trail=self.audit_trail,
        )
        reconciliation = self.accounting.reconcile()
        if self.audit_trail is not None:
            self.audit_trail.append(
                f"lifecycle-exit-reconciliation:{result.exit_event_id}",
                "PAPER_LIFECYCLE_EXIT_RECONCILIATION",
                {
                    "exit_result": asdict(result),
                    "accounting_reconciliation": asdict(reconciliation),
                },
            )
        if not reconciliation.reconciled:
            raise ValueError(
                "paper exit posted but accounting reconciliation failed: "
                + "; ".join(reconciliation.errors)
            )
        snapshot = self.accounting.snapshot()
        return PaperExitLifecycleResult(
            exit_result=result,
            accounting_reconciled=reconciliation.reconciled,
            cash_balance=snapshot.cash_balance,
            open_positions=snapshot.positions,
        )
