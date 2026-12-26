"""Persistent continuous health monitoring for paper portfolio dashboards."""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from .paper_risk_dashboard import PaperPortfolioRiskDashboard

HealthStatus = Literal["HEALTHY", "WARNING", "BLOCKED"]


@dataclass(frozen=True)
class PaperMonitorLimits:
    emergency_drawdown_fraction: float = 0.015
    warning_drawdown_fraction: float = 0.01
    minimum_cash_fraction: float = 0.10
    maximum_utilization_fraction: float = 0.90


@dataclass(frozen=True)
class PaperMonitorReport:
    monitor_id: str
    observed_at_utc: str
    status: HealthStatus
    previous_status: HealthStatus | None
    transition: str
    alerts: tuple[str, ...]
    total_equity: float
    cash_fraction: float
    capital_utilization_fraction: float
    current_drawdown_fraction: float
    risk_allowed: bool
    guardian_allowed: bool
    accounting_reconciled: bool
    execution_mode: str = "paper_only"


class PaperContinuousMonitor:
    """Persist dashboard health checks and state transitions in SQLite.

    The monitor is passive: it records observations and alerts only. It does
    not schedule itself, fetch prices, change positions or submit orders.
    """

    def __init__(
        self,
        database_path: str | Path,
        *,
        limits: PaperMonitorLimits = PaperMonitorLimits(),
    ) -> None:
        self.database_path = str(database_path)
        self.limits = limits
        for name, value in (
            ("emergency drawdown", limits.emergency_drawdown_fraction),
            ("warning drawdown", limits.warning_drawdown_fraction),
            ("minimum cash", limits.minimum_cash_fraction),
            ("maximum utilization", limits.maximum_utilization_fraction),
        ):
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} limit must be within [0, 1]")
        if limits.warning_drawdown_fraction > limits.emergency_drawdown_fraction:
            raise ValueError("warning drawdown cannot exceed emergency drawdown")
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_monitor_reports (
                    monitor_id TEXT PRIMARY KEY,
                    observed_at_utc TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_monitor_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    monitor_id TEXT NOT NULL UNIQUE,
                    previous_status TEXT,
                    current_status TEXT NOT NULL,
                    transition TEXT NOT NULL,
                    alerts_json TEXT NOT NULL
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        return db

    def evaluate(
        self,
        dashboard: PaperPortfolioRiskDashboard,
        *,
        monitor_id: str,
        observed_at: datetime,
    ) -> PaperMonitorReport:
        """Evaluate one new observation and persist its health transition."""
        if not monitor_id.strip():
            raise ValueError("monitor ID cannot be blank")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("monitor timestamp must be timezone-aware")
        numeric = (
            dashboard.total_equity,
            dashboard.cash_fraction,
            dashboard.capital_utilization_fraction,
            dashboard.current_drawdown_fraction,
        )
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("dashboard metrics must be finite")
        if dashboard.execution_mode != "paper_only":
            raise ValueError("continuous monitor accepts paper-only dashboards")

        alerts = list(dashboard.alerts)
        blocked = (
            not dashboard.accounting_reconciled
            or not dashboard.risk_allowed
            or not dashboard.guardian_allowed
        )
        if dashboard.current_drawdown_fraction >= self.limits.emergency_drawdown_fraction:
            blocked = True
            alerts.append(
                "Emergency drawdown threshold reached; new paper risk must remain blocked"
            )
        elif dashboard.current_drawdown_fraction >= self.limits.warning_drawdown_fraction:
            alerts.append("Drawdown entered warning band")
        if dashboard.cash_fraction < self.limits.minimum_cash_fraction:
            alerts.append("Cash reserve is below configured minimum")
        if dashboard.capital_utilization_fraction > self.limits.maximum_utilization_fraction:
            alerts.append("Capital utilization exceeds configured monitoring threshold")

        status: HealthStatus = (
            "BLOCKED" if blocked else "WARNING" if alerts else "HEALTHY"
        )
        timestamp = observed_at.astimezone(UTC).isoformat()
        with self._connect() as db:
            previous = db.execute(
                """SELECT status FROM paper_monitor_reports
                ORDER BY observed_at_utc DESC LIMIT 1"""
            ).fetchone()
            previous_status = previous["status"] if previous else None
            transition = (
                "INITIAL" if previous_status is None
                else "UNCHANGED" if previous_status == status
                else f"{previous_status}_TO_{status}"
            )
            report = PaperMonitorReport(
                monitor_id=monitor_id,
                observed_at_utc=timestamp,
                status=status,
                previous_status=previous_status,
                transition=transition,
                alerts=tuple(dict.fromkeys(alerts)),
                total_equity=dashboard.total_equity,
                cash_fraction=dashboard.cash_fraction,
                capital_utilization_fraction=dashboard.capital_utilization_fraction,
                current_drawdown_fraction=dashboard.current_drawdown_fraction,
                risk_allowed=dashboard.risk_allowed,
                guardian_allowed=dashboard.guardian_allowed,
                accounting_reconciled=dashboard.accounting_reconciled,
            )
            payload = json.dumps(
                asdict(report), sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            try:
                db.execute(
                    "INSERT INTO paper_monitor_reports VALUES (?, ?, ?, ?)",
                    (monitor_id, timestamp, status, payload),
                )
                if transition != "UNCHANGED":
                    db.execute(
                        """INSERT INTO paper_monitor_events
                        (monitor_id, previous_status, current_status, transition, alerts_json)
                        VALUES (?, ?, ?, ?, ?)""",
                        (
                            monitor_id, previous_status, status, transition,
                            json.dumps(report.alerts),
                        ),
                    )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate monitor ID or timestamp") from exc
        return report

    def list_reports(self) -> tuple[PaperMonitorReport, ...]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT report_json FROM paper_monitor_reports
                ORDER BY observed_at_utc, monitor_id"""
            ).fetchall()
        return tuple(
            PaperMonitorReport(**{
                **json.loads(row["report_json"]),
                "alerts": tuple(json.loads(row["report_json"])["alerts"]),
            })
            for row in rows
        )

    def list_transitions(self) -> tuple[dict[str, object], ...]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT monitor_id, previous_status, current_status,
                transition, alerts_json FROM paper_monitor_events ORDER BY sequence"""
            ).fetchall()
        return tuple(
            {
                "monitor_id": row["monitor_id"],
                "previous_status": row["previous_status"],
                "current_status": row["current_status"],
                "transition": row["transition"],
                "alerts": tuple(json.loads(row["alerts_json"])),
            }
            for row in rows
        )
