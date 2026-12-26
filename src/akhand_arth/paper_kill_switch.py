"""Fail-closed kill-switch and recovery controller for paper portfolios.

This controller blocks new paper entries after a monitor breach and emits
reviewable exit proposals from caller-supplied marks and stop levels. It never
places orders, changes positions, or treats a proposal as a simulated fill.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from .paper_continuous_monitor import PaperMonitorReport

ControllerState = Literal["ARMED", "BLOCKED"]


@dataclass(frozen=True)
class PaperPositionRiskInput:
    """One open long paper position and caller-supplied risk observations."""

    position_id: str
    asset: str
    quantity: int
    mark_price: float
    stop_price: float


@dataclass(frozen=True)
class PaperExitProposal:
    position_id: str
    asset: str
    quantity: int
    mark_price: float
    stop_price: float
    trigger: str
    proposed_reference_price: float
    action_status: str = "PROPOSED_NOT_EXECUTED"
    execution_mode: str = "paper_only"


@dataclass(frozen=True)
class PaperKillSwitchResult:
    controller_state: ControllerState
    new_entries_allowed: bool
    monitor_id: str
    reason: str
    exit_proposals: tuple[PaperExitProposal, ...]
    observed_at_utc: str
    execution_mode: str = "paper_only"


@dataclass(frozen=True)
class PaperRecoveryResult:
    controller_state: ControllerState
    new_entries_allowed: bool
    approval: str
    reason: str
    observed_at_utc: str
    execution_mode: str = "paper_only"


class PaperKillSwitchController:
    """Persistent paper-only latch with explicit, auditable recovery approval."""

    def __init__(self, database_path: str | Path, *, audit_trail=None) -> None:
        self.database_path = str(database_path)
        self.audit_trail = audit_trail
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_kill_switch_state (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    state TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    reason TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_kill_switch_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )"""
            )
            db.execute(
                """INSERT OR IGNORE INTO paper_kill_switch_state
                (singleton, state, updated_at_utc, reason)
                VALUES (1, 'ARMED', ?, 'Initial paper-only state')""",
                (datetime.now(UTC).isoformat(),),
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        return db

    @property
    def state(self) -> ControllerState:
        with self._connect() as db:
            row = db.execute(
                "SELECT state FROM paper_kill_switch_state WHERE singleton = 1"
            ).fetchone()
        return row["state"]

    @staticmethod
    def _validate_positions(
        positions: tuple[PaperPositionRiskInput, ...],
    ) -> None:
        seen: set[str] = set()
        for position in positions:
            if (
                not position.position_id.strip()
                or not position.asset.strip()
                or position.position_id in seen
            ):
                raise ValueError("position IDs and assets must be nonblank and unique")
            seen.add(position.position_id)
            if (
                isinstance(position.quantity, bool)
                or not isinstance(position.quantity, int)
                or position.quantity <= 0
            ):
                raise ValueError("position quantity must be a positive integer")
            if (
                not math.isfinite(position.mark_price)
                or not math.isfinite(position.stop_price)
                or position.mark_price <= 0
                or position.stop_price <= 0
            ):
                raise ValueError("mark and stop prices must be finite and positive")
            # A mark at or below the stop is a valid breach observation.

    def _append_event(self, event_id: str, event_type: str, payload: dict) -> None:
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        with self._connect() as db:
            try:
                db.execute(
                    """INSERT INTO paper_kill_switch_events
                    (event_id, event_type, payload_json) VALUES (?, ?, ?)""",
                    (event_id, event_type, encoded),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate kill-switch event ID") from exc
        if self.audit_trail is not None:
            self.audit_trail.append(event_id, event_type, payload)

    def evaluate(
        self,
        report: PaperMonitorReport,
        *,
        event_id: str,
        positions: tuple[PaperPositionRiskInput, ...] = (),
    ) -> PaperKillSwitchResult:
        """Latch BLOCKED on monitor breach and propose stop-triggered exits."""
        if report.execution_mode != "paper_only":
            raise ValueError("kill switch accepts paper-only monitor reports")
        if not event_id.strip():
            raise ValueError("event ID cannot be blank")
        self._validate_positions(positions)
        timestamp = datetime.now(UTC).isoformat()
        with self._connect() as db:
            row = db.execute(
                "SELECT state FROM paper_kill_switch_state WHERE singleton = 1"
            ).fetchone()
            current: ControllerState = row["state"]
            if report.status == "BLOCKED":
                current = "BLOCKED"
                reason = "Monitor reported BLOCKED; new paper entries are disabled"
                db.execute(
                    """UPDATE paper_kill_switch_state
                    SET state = 'BLOCKED', updated_at_utc = ?, reason = ?
                    WHERE singleton = 1""",
                    (timestamp, reason),
                )
            elif current == "BLOCKED":
                reason = "Kill switch remains latched; explicit recovery YES is required"
            else:
                reason = "Monitor has not reported a blocking breach"
        proposals = tuple(
            PaperExitProposal(
                position_id=item.position_id,
                asset=item.asset,
                quantity=item.quantity,
                mark_price=item.mark_price,
                stop_price=item.stop_price,
                trigger="CALLER_MARK_AT_OR_BELOW_STOP",
                proposed_reference_price=item.stop_price,
            )
            for item in positions
            if item.mark_price <= item.stop_price
        )
        result = PaperKillSwitchResult(
            controller_state=current,
            new_entries_allowed=current == "ARMED" and report.status != "BLOCKED",
            monitor_id=report.monitor_id,
            reason=reason,
            exit_proposals=proposals,
            observed_at_utc=timestamp,
        )
        self._append_event(
            event_id,
            "PAPER_KILL_SWITCH_EVALUATION",
            {"monitor_report": asdict(report), "result": asdict(result)},
        )
        return result

    def recover(
        self,
        report: PaperMonitorReport,
        *,
        event_id: str,
        approval: str,
    ) -> PaperRecoveryResult:
        """Re-arm only after a healthy monitor report and explicit YES."""
        if report.execution_mode != "paper_only":
            raise ValueError("recovery accepts paper-only monitor reports")
        if approval not in {"YES", "NO"}:
            raise ValueError("recovery approval must be explicit YES or NO")
        if not event_id.strip():
            raise ValueError("event ID cannot be blank")
        timestamp = datetime.now(UTC).isoformat()
        with self._connect() as db:
            row = db.execute(
                "SELECT state FROM paper_kill_switch_state WHERE singleton = 1"
            ).fetchone()
            current: ControllerState = row["state"]
            if report.status == "BLOCKED":
                current = "BLOCKED"
                reason = "Monitor is BLOCKED; recovery is prohibited"
            elif current == "BLOCKED" and report.status == "HEALTHY" and approval == "YES":
                current = "ARMED"
                reason = "Healthy monitor and explicit YES approval; paper entries re-armed"
            elif current == "BLOCKED":
                reason = (
                    "Recovery denied or monitor is not HEALTHY; kill switch remains latched"
                )
            else:
                reason = "Controller is already ARMED; no recovery transition required"
            db.execute(
                """UPDATE paper_kill_switch_state
                SET state = ?, updated_at_utc = ?, reason = ? WHERE singleton = 1""",
                (current, timestamp, reason),
            )
        result = PaperRecoveryResult(
            controller_state=current,
            new_entries_allowed=current == "ARMED",
            approval=approval,
            reason=reason,
            observed_at_utc=timestamp,
        )
        self._append_event(
            event_id,
            "PAPER_KILL_SWITCH_RECOVERY",
            {"monitor_report": asdict(report), "result": asdict(result)},
        )
        return result

    def list_events(self) -> tuple[dict[str, object], ...]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT event_id, event_type, payload_json
                FROM paper_kill_switch_events ORDER BY sequence"""
            ).fetchall()
        return tuple(
            {
                "event_id": row["event_id"],
                "event_type": row["event_type"],
                "payload": json.loads(row["payload_json"]),
            }
            for row in rows
        )
