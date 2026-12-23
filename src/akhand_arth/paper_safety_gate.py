"""Final paper-execution gate combining feed health, breaker, approval and risk checks."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from akhand_arth.contracts import ApprovalRecord, TradeProposal
from akhand_arth.feed_health import FeedHealth, FeedStatus
from akhand_arth.market_data_circuit_breaker import MarketDataCircuitBreaker
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import PaperExecutionEngine, PaperExecutionError, PaperFill


class PaperSafetyGateError(PaperExecutionError):
    "Raised when any final safety gate blocks paper execution."


class SQLiteSafetyAudit:
    """Append-only decision audit for gate attempts; local SQLite, single-node only."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS safety_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL,
                    proposal_hash TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    feed_status TEXT NOT NULL,
                    breaker_state TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                )"""
            )

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def record(
        self,
        *,
        proposal: TradeProposal,
        outcome: str,
        reason: str,
        feed_status: str,
        breaker_state: str,
        occurred_at: datetime,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO safety_audit
                (proposal_id, proposal_hash, outcome, reason, feed_status,
                 breaker_state, occurred_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    proposal.proposal_id,
                    proposal.digest,
                    outcome,
                    reason,
                    feed_status,
                    breaker_state,
                    occurred_at.isoformat(),
                ),
            )

    def list_events(self) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT proposal_id, proposal_hash, outcome, reason, feed_status, "
                "breaker_state, occurred_at FROM safety_audit ORDER BY event_id"
            ).fetchall()
        return [dict(row) for row in rows]


class PaperSafetyGate:
    """A fail-closed pre-submit check; live execution is not supported."""

    def __init__(
        self,
        *,
        engine: PaperExecutionEngine,
        breaker: MarketDataCircuitBreaker,
        audit: SQLiteSafetyAudit,
        max_health_age: timedelta = timedelta(seconds=2),
    ):
        if max_health_age.total_seconds() <= 0:
            raise PaperSafetyGateError("max_health_age must be positive")
        self.engine = engine
        self.breaker = breaker
        self.audit = audit
        self.max_health_age = max_health_age

    def submit(
        self,
        proposal: TradeProposal,
        approval: ApprovalRecord,
        now: datetime,
        risk_budget: RiskBudget,
        health: FeedHealth,
    ) -> PaperFill:
        if now.tzinfo is None or now.utcoffset() is None:
            raise PaperSafetyGateError("now must be timezone-aware")
        breaker_state = self.breaker.snapshot.state.value
        feed_status = health.status.value
        reason = "accepted by feed gate; downstream paper controls pending"
        try:
            if health.status is not FeedStatus.HEALTHY:
                raise PaperSafetyGateError("market feed is not HEALTHY")
            if health.checked_at.tzinfo is None or health.checked_at.utcoffset() is None:
                raise PaperSafetyGateError("feed health timestamp must be timezone-aware")
            age = now - health.checked_at
            if age < timedelta(0) or age > self.max_health_age:
                raise PaperSafetyGateError("feed health evidence is future-dated or stale")
            if not self.breaker.allows_new_proposals(health):
                raise PaperSafetyGateError("market data circuit breaker is OPEN")
            fill = self.engine.submit(proposal, approval, now, risk_budget)
        except Exception as exc:
            reason = str(exc)
            self.audit.record(
                proposal=proposal,
                outcome="BLOCKED",
                reason=reason,
                feed_status=feed_status,
                breaker_state=breaker_state,
                occurred_at=now,
            )
            raise
        self.audit.record(
            proposal=proposal,
            outcome="PAPER_SUBMITTED",
            reason=reason,
            feed_status=feed_status,
            breaker_state=breaker_state,
            occurred_at=now,
        )
        return fill
