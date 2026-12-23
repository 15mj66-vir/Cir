"Human-approved paper-only execution with durable local ledger."

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    TradeProposal,
)
from akhand_arth.options_risk import RiskBudget


class KillSwitchState(StrEnum):
    ARMED = "armed"
    TRIPPED = "tripped"


class PaperExecutionError(RuntimeError):
    "Paper execution safety gate rejected the operation."


@dataclass(frozen=True)
class PaperFill:
    proposal_id: str
    proposal_hash: str
    instrument: str
    side: str
    lots: int
    lot_size: float
    assumed_price: float
    assumed_at: datetime
    execution_mode: str = "paper"
    simulated: bool = True


class SQLitePaperLedger:
    "SQLite-backed durable paper ledger with atomic duplicate and kill-switch gates."

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS paper_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT OR IGNORE INTO paper_state(key, value) VALUES ('kill_switch', 'armed')"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS paper_fills ("
                "proposal_id TEXT PRIMARY KEY, proposal_hash TEXT NOT NULL, "
                "fill_json TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @property
    def kill_switch(self) -> KillSwitchState:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT value FROM paper_state WHERE key='kill_switch'"
            ).fetchone()
        return KillSwitchState(row["value"])

    def trip_kill_switch(self) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE paper_state SET value='tripped' WHERE key='kill_switch'")

    def reset_kill_switch(self, *, operator_confirmed: bool) -> None:
        if not operator_confirmed:
            raise PaperExecutionError("explicit operator confirmation required")
        with self._connect() as connection:
            connection.execute("UPDATE paper_state SET value='armed' WHERE key='kill_switch'")

    def record_fill(
        self,
        fill: PaperFill,
        *,
        lease_owner_id: str | None = None,
        fencing_token: int | None = None,
        checked_at: datetime | None = None,
        audit_event: dict | None = None,
    ) -> None:
        payload = asdict(fill)
        payload["assumed_at"] = fill.assumed_at.isoformat()
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if lease_owner_id is not None or fencing_token is not None:
                    if lease_owner_id is None or fencing_token is None or checked_at is None:
                        raise PaperExecutionError("complete execution fencing details are required")
                    from .execution_lease import SQLiteExecutionLease

                    SQLiteExecutionLease.validate_in_transaction(
                        connection,
                        owner_id=lease_owner_id,
                        fencing_token=fencing_token,
                        now=checked_at,
                    )
                state = connection.execute(
                    "SELECT value FROM paper_state WHERE key='kill_switch'"
                ).fetchone()["value"]
                if state != KillSwitchState.ARMED.value:
                    raise PaperExecutionError("kill switch is tripped")
                connection.execute(
                    "INSERT INTO paper_fills("
                    "proposal_id, proposal_hash, fill_json, created_at"
                    ") VALUES (?, ?, ?, ?)",
                    (
                        fill.proposal_id,
                        fill.proposal_hash,
                        json.dumps(payload, sort_keys=True),
                        fill.assumed_at.isoformat(),
                    ),
                )
                if audit_event is not None:
                    from .execution_audit import SQLiteExecutionAudit

                    SQLiteExecutionAudit.append_in_transaction(
                        connection,
                        occurred_at=audit_event["occurred_at"],
                        event_type="paper_fill_recorded",
                        proposal_id=fill.proposal_id,
                        payload=audit_event["payload"],
                    )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed" in str(exc) or "PRIMARY KEY" in str(exc):
                raise PaperExecutionError("proposal has already been consumed") from exc
            raise PaperExecutionError("paper ledger integrity failure") from exc

    def list_fills(self) -> list[PaperFill]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT fill_json FROM paper_fills ORDER BY created_at, proposal_id"
            ).fetchall()
        result = []
        for row in rows:
            payload = json.loads(row["fill_json"])
            payload["assumed_at"] = datetime.fromisoformat(payload["assumed_at"])
            result.append(PaperFill(**payload))
        return result


@dataclass
class PaperExecutionEngine:
    "Approval and risk gates followed by paper-only simulated fills."

    kill_switch: KillSwitchState = KillSwitchState.ARMED
    fills: list[PaperFill] = field(default_factory=list)
    consumed_proposals: set[str] = field(default_factory=set)
    ledger: SQLitePaperLedger | None = None

    def trip_kill_switch(self) -> None:
        self.kill_switch = KillSwitchState.TRIPPED
        if self.ledger is not None:
            self.ledger.trip_kill_switch()

    def reset_kill_switch(self, *, operator_confirmed: bool) -> None:
        if not operator_confirmed:
            raise PaperExecutionError("explicit operator confirmation required")
        self.kill_switch = KillSwitchState.ARMED
        if self.ledger is not None:
            self.ledger.reset_kill_switch(operator_confirmed=True)

    def submit(
        self,
        proposal: TradeProposal,
        approval: ApprovalRecord,
        now: datetime,
        risk_budget: RiskBudget,
        *,
        lease_owner_id: str | None = None,
        fencing_token: int | None = None,
        audit_context: dict | None = None,
    ) -> PaperFill:
        if now.tzinfo is None or proposal.expires_at.tzinfo is None:
            raise PaperExecutionError("timezone-aware timestamps are required")
        if self.kill_switch is KillSwitchState.TRIPPED:
            raise PaperExecutionError("kill switch is tripped")
        if self.ledger is not None and self.ledger.kill_switch is KillSwitchState.TRIPPED:
            raise PaperExecutionError("kill switch is tripped")
        if proposal.execution_mode != "paper":
            raise PaperExecutionError("only paper execution is permitted")
        if now >= proposal.expires_at:
            raise PaperExecutionError("proposal has expired")
        if proposal.estimated_loss <= 0:
            raise PaperExecutionError("estimated_loss must be positive")
        if proposal.estimated_loss > risk_budget.amount:
            raise PaperExecutionError("proposal estimated_loss exceeds the per-trade risk budget")
        if approval.decision is not ApprovalDecision.YES:
            raise PaperExecutionError("explicit YES approval is required")
        if approval.proposal_id != proposal.proposal_id:
            raise PaperExecutionError("approval proposal_id mismatch")
        if approval.proposal_hash != proposal.digest:
            raise PaperExecutionError("approval hash mismatch; proposal changed")
        if approval.approved_at.tzinfo is None or approval.approved_at > now:
            raise PaperExecutionError("approval timestamp is invalid")
        if approval.approved_at >= proposal.expires_at:
            raise PaperExecutionError("approval was recorded after proposal expiry")
        if proposal.proposal_id in self.consumed_proposals:
            raise PaperExecutionError("proposal has already been consumed")
        fill = PaperFill(
            proposal_id=proposal.proposal_id,
            proposal_hash=proposal.digest,
            instrument=proposal.instrument,
            side=proposal.side.value,
            lots=proposal.lots,
            lot_size=proposal.lot_size,
            assumed_price=proposal.entry_price,
            assumed_at=now,
        )
        if self.ledger is not None:
            self.ledger.record_fill(
                fill,
                lease_owner_id=lease_owner_id,
                fencing_token=fencing_token,
                checked_at=now,
                audit_event=(
                    {"occurred_at": now, "payload": audit_context}
                    if audit_context is not None
                    else None
                ),
            )
        self.fills.append(fill)
        self.consumed_proposals.add(proposal.proposal_id)
        return fill
