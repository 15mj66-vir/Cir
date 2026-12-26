"""Paper execution behind every mandatory gate. There is no live broker code here."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum

from pydantic import Field

from .audit import AuditLog
from .audit_outbox import AuditOutboxError, SqliteAuditOutbox
from .contracts import (
    MAX_RISK_FRACTION,
    ApprovalDecision,
    ApprovalRecord,
    Contract,
    RiskRequest,
    Side,
    TradeProposal,
    utc_now,
)
from .costs import CostSchedule
from .data_quality import QualityReport
from .emergency_kill_latch import EmergencyKillLatch
from .guardian_nonce_ledger import GuardianNonceLedger, GuardianNonceLedgerError
from .guardian_verifier import GuardianVerdictVerifier, GuardianVerificationError
from .instruments import InstrumentMaster
from .risk import evaluate_risk
from .store import SqliteStore

IST = timezone(timedelta(hours=5, minutes=30))


class OrderState(StrEnum):
    OPEN = "open"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"


WORKING = {OrderState.OPEN, OrderState.PARTIAL}


class GateError(RuntimeError):
    """A pre-trade gate said no."""


class PortfolioLimits(Contract):
    """The owner chooses these; there are deliberately no defaults."""

    max_open_risk: float = Field(gt=0)
    max_open_trades: int = Field(gt=0)
    max_daily_loss: float = Field(gt=0)


@dataclass
class Order:
    key: str
    proposal: TradeProposal
    units: float
    state: OrderState = OrderState.OPEN
    filled: float = 0.0
    average: float = 0.0


@dataclass
class Position:
    proposal: TradeProposal
    units: float
    average: float
    stop: float


class PaperBroker:
    def __init__(
        self,
        capital: float,
        costs: CostSchedule,
        limits: PortfolioLimits,
        audit: AuditLog | None = None,
        clock: Callable[[], datetime] = utc_now,
        max_approval_age: timedelta = timedelta(minutes=5),
        store: SqliteStore | None = None,
        instruments: InstrumentMaster | None = None,
        guardian_verifier: GuardianVerdictVerifier | None = None,
        guardian_nonce_ledger: GuardianNonceLedger | None = None,
        audit_outbox: SqliteAuditOutbox | None = None,
        emergency_kill_latch: EmergencyKillLatch | None = None,
    ) -> None:
        self.capital, self.costs, self.limits = capital, costs, limits
        self.audit, self._clock, self._max_age = audit or AuditLog(), clock, max_approval_age
        self.orders: dict[str, Order] = {}
        self.positions: dict[str, Position] = {}
        self.realised_today = 0.0
        self._day = self._today()
        self._killed = False
        self._store, self._instruments = store, instruments
        if (guardian_verifier is None) != (guardian_nonce_ledger is None):
            raise ValueError("Guardian verifier and nonce ledger must be configured together")
        if guardian_verifier is not None and store is None:
            raise ValueError("Guardian-protected paper execution requires durable SqliteStore")
        if guardian_nonce_ledger is not None and guardian_nonce_ledger._db is not store.connection:
            raise ValueError("Guardian nonce ledger must share the paper store connection")
        if audit_outbox is not None and (
            store is None or audit_outbox.connection is not store.connection
        ):
            raise ValueError("audit outbox must share the paper store connection")
        self._guardian_verifier = guardian_verifier
        self._guardian_nonce_ledger = guardian_nonce_ledger
        self._audit_outbox = audit_outbox
        self._emergency_kill_latch = emergency_kill_latch
        self.notices: list[str] = []
        saved = store.load() if store else None
        if saved:
            self._restore(saved)
        if emergency_kill_latch is not None:
            try:
                tripped = emergency_kill_latch.tripped
            except Exception as exc:
                self._killed = True
                raise GateError(
                    f"emergency kill latch unavailable; trading disabled: {exc}"
                ) from exc
        else:
            tripped = False
        self._recover_safety(tripped)

    def _recover_safety(self, tripped: bool) -> None:
        """Start killed after an interrupted kill or a repaired audit log. Stops keep working."""
        recovery = self.audit.unhandled_recovery
        if recovery:
            reason = f"unfinished audit entry moved to {recovery['detail']['kept_in']}"
        elif tripped and (
            not self._killed or any(o.state in WORKING for o in self.orders.values())
        ):
            reason = "an earlier kill was not fully saved"
        else:
            return
        self.notices.append(f"kill switch is on: {reason}")
        try:
            self.kill("system", reason)
            if recovery:
                self.audit.record("audit_recovery_handled", "audit")
        except Exception as exc:  # start anyway, killed, so open positions keep their stops
            self._killed = True
            self.notices.append(f"startup safety record failed: {exc}")

    # --- storage ----------------------------------------------------------
    def _state_payload(self, extra_order: Order | None = None) -> dict:
        orders = {
            k: [o.proposal.model_dump(mode="json"), o.units, o.state, o.filled, o.average]
            for k, o in self.orders.items()
        }
        if extra_order is not None:
            o = extra_order
            orders[o.key] = [
                o.proposal.model_dump(mode="json"), o.units, o.state, o.filled, o.average
            ]
        positions = {k: [p.units, p.average, p.stop] for k, p in self.positions.items()}
        return {
            "orders": orders, "positions": positions, "killed": self._killed,
            "day": self._day.isoformat(), "realised_today": self.realised_today,
        }

    def _save(self) -> None:
        if self._store:
            self._store.save(self._state_payload())

    def _persist_lifecycle_events(self, events: list[dict[str, object]]) -> None:
        """Persist one state snapshot and ordered audit intents in one SQLite commit."""
        if not events:
            return
        if self._store is not None and self._audit_outbox is not None:
            try:
                with self._store.transaction():
                    self._store.save_in_transaction(self._state_payload())
                    for event in events:
                        self._audit_outbox.enqueue_in_transaction(
                            event, created_at=self._clock()
                        )
            except Exception as exc:
                action = str(events[0]["action"])
                raise GateError(
                    f"durable {action} audit transaction failed: {exc}"
                ) from exc
            return
        self._save()
        for event in events:
            self.audit.record(
                str(event["action"]), str(event["entity"]),
                str(event.get("actor", "system")), **event.get("detail", {})
            )

    def _persist_lifecycle_event(
        self, action: str, entity: str, actor: str = "system", **detail: object
    ) -> None:
        """Persist one paper-state mutation with its durable audit intent."""
        self._persist_lifecycle_events(
            [{"action": action, "entity": entity, "actor": actor, "detail": detail}]
        )

    def _restore(self, saved: dict) -> None:
        for key, (proposal, units, state, filled, average) in saved["orders"].items():
            parsed = TradeProposal.model_validate(proposal)
            self.orders[key] = Order(key, parsed, units, OrderState(state), filled, average)
        for key, (units, average, stop) in saved["positions"].items():
            self.positions[key] = Position(self.orders[key].proposal, units, average, stop)
        self._killed = saved["killed"]
        self._day = date.fromisoformat(saved["day"])
        self.realised_today = saved["realised_today"]

    # --- controls ---------------------------------------------------------
    @property
    def killed(self) -> bool:
        return self._killed

    def _cancel_working(self) -> tuple[dict[str, OrderState], list[str]]:
        previous = {k: o.state for k, o in self.orders.items() if o.state in WORKING}
        for key in previous:
            self.orders[key].state = OrderState.CANCELLED
        return previous, list(previous)

    def _cancel_events(self, keys: list[str], actor: str) -> list[dict[str, object]]:
        return [
            {
                "action": "cancelled", "entity": key, "actor": actor,
                "detail": {"filled": self.orders[key].filled},
            }
            for key in keys
        ]

    def kill(self, actor: str, reason: str) -> list[str]:
        """Fail closed: the switch stays on in memory and in the latch if a save fails."""
        self._killed = True
        latch_error = None
        if self._emergency_kill_latch:
            try:
                self._emergency_kill_latch.trip(actor, reason)
            except Exception as exc:
                latch_error = str(exc)
        previous_states, cancelled = self._cancel_working()
        detail: dict[str, object] = {"reason": reason, "cancelled": cancelled}
        if latch_error:
            detail["latch_error"] = latch_error
        events = [
            {"action": "kill", "entity": "global", "actor": actor, "detail": detail},
            *self._cancel_events(cancelled, actor),
        ]
        try:
            self._persist_lifecycle_events(events)
        except Exception as exc:
            # SQLite rolled back the cancellation snapshot, so restore working-order
            # memory, but never reopen the kill switch after a failed kill attempt.
            for key, state in previous_states.items():
                self.orders[key].state = state
            durable = self._emergency_kill_latch is not None and latch_error is None
            after = "stays on after a restart" if durable else "MAY TURN OFF after a restart"
            raise GateError(f"kill switch is on and {after}; saving failed: {exc}") from exc
        return cancelled

    def resume(self, actor: str) -> None:
        """Save first and clear the latch last, so an interrupted resume stays killed."""
        previous_killed = self._killed
        # Orders still working here belong to a kill that was never saved; do not revive them.
        previous_states, cancelled = self._cancel_working() if previous_killed else ({}, [])
        self._killed = False
        try:
            self._persist_lifecycle_events([
                *self._cancel_events(cancelled, actor),
                {"action": "resume", "entity": "global", "actor": actor, "detail": {}},
            ])
        except Exception:
            self._killed = previous_killed
            for key, state in previous_states.items():
                self.orders[key].state = state
            raise
        if self._emergency_kill_latch:
            try:
                self._emergency_kill_latch.reset(actor)
            except Exception as exc:
                self._killed = True
                raise GateError(f"kill switch stays on; its latch was not cleared: {exc}") from exc
        self.notices.clear()

    def _today(self) -> date:
        """The trading day in India; a UTC day would roll over at 5:30 am."""
        return self._clock().astimezone(IST).date()

    def _roll_day(self) -> None:
        if self._today() != self._day:
            self._day, self.realised_today = self._today(), 0.0

    # --- entry ------------------------------------------------------------
    def _problems(
        self, p: TradeProposal, a: ApprovalRecord, quality: QualityReport
    ) -> list[str]:
        now, out = self._clock(), []
        if self._killed:
            out.append("kill switch is on")
        if a.decision is not ApprovalDecision.YES:
            out.append("human did not approve")
        if (a.proposal_id, a.proposal_hash) != (p.proposal_id, p.digest):
            out.append("approval is for a different proposal")
        if now >= p.expires_at:
            out.append("proposal expired")
        if not timedelta(0) <= now - a.approved_at <= self._max_age:
            out.append("approval is too old or dated in the future")
        out += quality.reasons
        if self._instruments:
            prices = [p.entry_price, p.stop_price]
            today = now.astimezone(IST).date()
            out += self._instruments.problems(p.instrument, p.lot_size, prices, today)
        # Recalculate here: never trust the size or loss written in the proposal.
        risk = evaluate_risk(
            RiskRequest(
                capital=self.capital,
                risk_fraction=MAX_RISK_FRACTION,
                entry_price=p.entry_price,
                stop_price=p.stop_price,
                side=p.side,
                quantity_multiplier=p.lot_size,
                estimated_round_trip_cost=self.costs.fixed_round_trip,
                estimated_cost_per_unit=self.costs.planned_per_unit(p.entry_price, p.stop_price),
            )
        )
        if not risk.allowed or p.lots > risk.quantity:
            out.append(f"size {p.lots} exceeds the {risk.quantity} lots allowed by the 0.5% rule")
        live = [pos.proposal for pos in self.positions.values()]
        live += [o.proposal for o in self.orders.values() if o.state in WORKING]
        active = {x.proposal_id: x for x in live}
        if any(x.instrument == p.instrument for x in active.values()):
            out.append("a trade in this instrument is already active")
        if len(active) >= self.limits.max_open_trades:
            out.append("maximum open trades reached")
        planned = self.planned_loss(p)
        if sum(self.planned_loss(x) for x in active.values()) + planned > self.limits.max_open_risk:
            out.append("portfolio open-risk limit reached")
        if -self.realised_today >= self.limits.max_daily_loss:
            out.append("daily loss limit reached")
        return out

    def planned_loss(self, p: TradeProposal) -> float:
        per_unit = abs(p.entry_price - p.stop_price)
        per_unit += self.costs.planned_per_unit(p.entry_price, p.stop_price)
        return per_unit * p.lots * p.lot_size + self.costs.fixed_round_trip

    def submit(
        self, proposal: TradeProposal, approval: ApprovalRecord, quality: QualityReport,
        *, guardian_verdict: dict | None = None,
    ) -> Order:
        """Idempotent: sending the same proposal again returns the first order."""
        self._roll_day()
        known = self.orders.get(proposal.proposal_id)
        if known:
            if known.proposal.digest != proposal.digest:
                raise GateError("proposal id was already used for a different proposal")
            return known
        problems = self._problems(proposal, approval, quality)
        if problems:
            self.audit.record("denied", proposal.proposal_id, approval.approver, reasons=problems)
            raise GateError("; ".join(problems))

        verified = None
        if self._guardian_verifier is not None:
            if guardian_verdict is None:
                raise GateError("signed Risk Guardian verdict is required")
            try:
                verified = self._guardian_verifier.verify(guardian_verdict, proposal)
            except GuardianVerificationError as exc:
                raise GateError(f"Risk Guardian verification failed: {exc}") from exc
        elif guardian_verdict is not None:
            raise GateError("Guardian verdict supplied but Guardian verification is not configured")

        order = Order(proposal.proposal_id, proposal, proposal.lots * proposal.lot_size)
        audit_event = {
            "action": "submitted",
            "entity": order.key,
            "actor": approval.approver,
            "detail": {
                "proposal": proposal.model_dump(mode="json"),
                "proposal_hash": proposal.digest,
                "guardian_id": verified.guardian_id if verified else None,
            },
        }
        if verified is not None or self._audit_outbox is not None:
            # Guardian nonce, paper state and audit intent share one SQLite commit.
            try:
                with self._store.transaction():
                    if verified is not None:
                        self._guardian_nonce_ledger.consume_in_transaction(
                            verified.guardian_id, verified.nonce, verified.proposal_hash,
                            consumed_at=self._clock(),
                        )
                    self._store.save_in_transaction(self._state_payload(order))
                    if self._audit_outbox is not None:
                        self._audit_outbox.enqueue_in_transaction(
                            audit_event, event_id=f"paper:submitted:{order.key}",
                            created_at=self._clock(),
                        )
            except GuardianNonceLedgerError as exc:
                raise GateError(f"Risk Guardian nonce rejected: {exc}") from exc
            except AuditOutboxError as exc:
                raise GateError(f"durable audit enqueue failed: {exc}") from exc
        elif self._store:
            self._store.save(self._state_payload(order))

        # Publish the committed order to memory before any external/file audit work.
        self.orders[order.key] = order
        if self._audit_outbox is None:
            self.audit.record(
                "submitted", order.key, approval.approver,
                proposal=proposal.model_dump(mode="json"), proposal_hash=proposal.digest,
                guardian_id=verified.guardian_id if verified else None,
            )
        return order

    def drain_audit_outbox(self, *, limit: int = 100) -> int:
        """Deliver leased durable audit events; retries are deduplicated by event ID."""
        if self._audit_outbox is None:
            return 0
        delivered = 0
        for item in self._audit_outbox.claim(limit=limit):
            event = item["event"]
            try:
                self.audit.record_once(
                    item["event_id"], event["action"], event["entity"],
                    event.get("actor", "system"), **event.get("detail", {}),
                )
                self._audit_outbox.acknowledge(
                    item["event_id"], lease_token=item["lease_token"]
                )
                delivered += 1
            except Exception as exc:
                self._audit_outbox.release(
                    item["event_id"], item["lease_token"], type(exc).__name__
                )
                raise
        return delivered

    def on_quote(self, instrument: str, bid: float, ask: float, available: float) -> None:
        """Check stops first, then fill limit orders at no worse than the entry price."""
        if not 0 < bid < ask or available <= 0:
            raise ValueError("invalid quote")
        self._roll_day()
        for key, pos in list(self.positions.items()):
            if pos.proposal.instrument != instrument:
                continue
            long = pos.proposal.side is Side.BUY
            if (bid <= pos.stop) if long else (ask >= pos.stop):
                self._close(key, bid if long else ask, "stop")
        # A failed kill transaction can leave the durable order snapshot working.
        # The in-process kill latch must still prevent any such order from filling.
        if self._killed:
            return
        for order in self.orders.values():
            p = order.proposal
            if p.instrument != instrument or order.state not in WORKING:
                continue
            if self._clock() >= p.expires_at:
                self.cancel(order.key, "system")
                continue
            price = ask if p.side is Side.BUY else bid
            marketable = price <= p.entry_price if p.side is Side.BUY else price >= p.entry_price
            beyond_stop = price <= p.stop_price if p.side is Side.BUY else price >= p.stop_price
            if not marketable:
                continue
            if beyond_stop:
                self.cancel(order.key, "system")
                continue
            size = min(order.units - order.filled, available)
            size -= size % p.lot_size
            if size <= 0:
                continue
            previous_filled, previous_average, previous_state = (
                order.filled, order.average, order.state
            )
            previous_position = self.positions.get(order.key)
            available -= size
            order.average = (order.average * order.filled + price * size) / (order.filled + size)
            order.filled += size
            order.state = OrderState.FILLED if order.filled >= order.units else OrderState.PARTIAL
            stop = previous_position.stop if previous_position else p.stop_price
            self.positions[order.key] = Position(p, order.filled, order.average, stop)
            try:
                self._persist_lifecycle_event(
                    "fill", order.key, price=price, units=size, state=order.state.value
                )
            except Exception:
                order.filled, order.average, order.state = (
                    previous_filled, previous_average, previous_state
                )
                if previous_position is None:
                    self.positions.pop(order.key, None)
                else:
                    self.positions[order.key] = previous_position
                available += size
                raise

    def cancel(self, key: str, actor: str) -> None:
        order = self.orders[key]
        if order.state in WORKING:
            previous_state = order.state
            order.state = OrderState.CANCELLED
            try:
                self._persist_lifecycle_event("cancelled", key, actor, filled=order.filled)
            except Exception:
                order.state = previous_state
                raise

    # --- exit -------------------------------------------------------------
    def trail_stop(self, key: str, close: float, atr_value: float, multiple: float) -> float:
        """Move the stop only in the trade's favour."""
        if atr_value <= 0 or multiple <= 0:
            raise ValueError("ATR and multiple must be positive")
        pos = self.positions[key]
        if pos.proposal.side is Side.BUY:
            new = max(pos.stop, close - multiple * atr_value)
        else:
            new = min(pos.stop, close + multiple * atr_value)
        if new != pos.stop:
            previous_stop = pos.stop
            pos.stop = new
            try:
                self._persist_lifecycle_event("stop_moved", key, old=previous_stop, new=new)
            except Exception:
                pos.stop = previous_stop
                raise
        return new

    def close(self, key: str, price: float, actor: str) -> float:
        """Manual exit. Allowed while the kill switch is on because it reduces risk."""
        return self._close(key, price, "manual", actor)

    def _close(self, key: str, price: float, reason: str, actor: str = "system") -> float:
        self._roll_day()
        self.cancel(key, actor)  # a partly filled entry must not refill after the exit
        pos = self.positions.pop(key)
        long = pos.proposal.side is Side.BUY
        price *= 1 + (-1 if long else 1) * self.costs.slippage_rate
        buy, sell = (pos.average, price) if long else (price, pos.average)
        fees = self.costs.fees_per_unit(buy, sell) * pos.units + self.costs.fixed_round_trip
        net = (sell - buy) * pos.units - fees
        previous_realised = self.realised_today
        self.realised_today += net
        try:
            self._persist_lifecycle_event(
                "closed", key, actor, reason=reason, price=price, net_pnl=net
            )
        except Exception:
            self.positions[key] = pos
            self.realised_today = previous_realised
            raise
        return net

    def reconcile(self, external_units: dict[str, float]) -> list[str]:
        """Compare signed units per instrument. A mismatch turns the kill switch on."""
        ours: dict[str, float] = {}
        for pos in self.positions.values():
            sign = 1 if pos.proposal.side is Side.BUY else -1
            name = pos.proposal.instrument
            ours[name] = ours.get(name, 0.0) + sign * pos.units
        names = sorted(ours.keys() | external_units.keys())
        wrong = [n for n in names if ours.get(n, 0.0) != external_units.get(n, 0.0)]
        if wrong:
            # Persist the protective kill before recording the mismatch detail.
            self.kill("system", f"position mismatch: {', '.join(wrong)}")
        self._persist_lifecycle_event("reconciled", "positions", mismatches=wrong)
        return wrong
