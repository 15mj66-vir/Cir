import pytest

from akhand_arth.broker_reconciliation import (
    BrokerOrderRecord,
)
from akhand_arth.broker_reconciliation import (
    ReconciledOrderStatus as Status,
)
from akhand_arth.broker_reconciliation_store import SqliteBrokerReconciliationStore
from akhand_arth.data_quality import QualityReport
from akhand_arth.paper import Order, OrderState
from akhand_arth.paper_reconciliation import PaperReconciliationAdapter


def test_paper_adapter_records_order_lifecycle_idempotently(tmp_path, make, clock):
    proposal, _ = make()
    order = Order(proposal.proposal_id, proposal, proposal.lots * proposal.lot_size)
    store = SqliteBrokerReconciliationStore(tmp_path / "paper-reconciliation.db")
    adapter = PaperReconciliationAdapter(store, lambda: clock.now)

    opened = adapter.observe(order)
    assert opened.accepted
    assert opened.record.status is Status.ACKNOWLEDGED
    assert opened.record.broker_order_id == f"paper:{order.key}"
    assert adapter.observe(order).duplicate

    order.filled = order.units / 2
    order.average = proposal.entry_price
    order.state = OrderState.PARTIAL
    partial = adapter.observe(order)
    assert partial.accepted
    assert partial.record.status is Status.PARTIALLY_FILLED
    assert partial.record.cumulative_filled_units == order.filled

    order.filled = order.units
    order.state = OrderState.FILLED
    filled = adapter.observe(order)
    assert filled.accepted
    assert filled.record.status is Status.FILLED
    assert filled.record.cumulative_filled_units == order.units
    store.close()


def test_paper_adapter_records_cancelled_partial_order(tmp_path, make, clock):
    proposal, _ = make()
    order = Order(proposal.proposal_id, proposal, proposal.lots * proposal.lot_size)
    order.filled = order.units / 2
    order.average = proposal.entry_price
    order.state = OrderState.PARTIAL
    store = SqliteBrokerReconciliationStore(tmp_path / "paper-reconciliation.db")
    adapter = PaperReconciliationAdapter(store, lambda: clock.now)

    assert adapter.observe(order).record.status is Status.PARTIALLY_FILLED
    order.state = OrderState.CANCELLED
    cancelled = adapter.observe(order)
    assert cancelled.accepted
    assert cancelled.record.status is Status.CANCELLED
    assert cancelled.record.cumulative_filled_units == order.filled
    store.close()


def test_paper_adapter_rejects_mismatched_existing_record(tmp_path, make, clock):
    proposal, _ = make()
    order = Order(proposal.proposal_id, proposal, proposal.lots * proposal.lot_size)
    store = SqliteBrokerReconciliationStore(tmp_path / "paper-reconciliation.db")
    store.register(
        BrokerOrderRecord(
            client_order_id=order.key,
            broker_order_id="not-the-paper-order",
            requested_units=order.units,
        )
    )
    adapter = PaperReconciliationAdapter(store, lambda: clock.now)
    try:
        adapter.observe(order)
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("mismatched paper order must be rejected")
    store.close()


def test_paper_broker_automatically_mirrors_submit_partial_and_full_fill(
    costs, clock, make, tmp_path
):
    from akhand_arth.paper import PaperBroker, PortfolioLimits

    ledger = SqliteBrokerReconciliationStore(tmp_path / "integrated-paper.db")
    adapter = PaperReconciliationAdapter(ledger, lambda: clock.now)
    broker = PaperBroker(
        2_000_000,
        costs,
        PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000),
        clock=clock,
        reconciliation_adapter=adapter,
    )
    proposal, approval = make()
    order = broker.submit(proposal, approval, QualityReport())
    assert ledger.get(order.key).status is Status.ACKNOWLEDGED

    broker.on_quote("X", 99.9, 100, 100)
    assert order.state is OrderState.PARTIAL
    assert ledger.get(order.key).status is Status.PARTIALLY_FILLED
    assert ledger.get(order.key).cumulative_filled_units == 100

    broker.on_quote("X", 99.9, 100, 400)
    assert order.state is OrderState.FILLED
    assert ledger.get(order.key).status is Status.FILLED
    assert ledger.get(order.key).cumulative_filled_units == order.units
    ledger.close()


def test_paper_broker_automatically_mirrors_cancelled_order(costs, clock, make, tmp_path):
    from akhand_arth.data_quality import QualityReport
    from akhand_arth.paper import PaperBroker, PortfolioLimits

    ledger = SqliteBrokerReconciliationStore(tmp_path / "integrated-cancel.db")
    adapter = PaperReconciliationAdapter(ledger, lambda: clock.now)
    broker = PaperBroker(
        2_000_000,
        costs,
        PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000),
        clock=clock,
        reconciliation_adapter=adapter,
    )
    proposal, approval = make(instrument="Y")
    order = broker.submit(proposal, approval, QualityReport())
    broker.cancel(order.key, "owner")
    saved = ledger.get(order.key)
    assert saved.status is Status.CANCELLED
    assert saved.cumulative_filled_units == 0
    ledger.close()


def test_paper_broker_recovers_reconciliation_gap_after_restart(costs, clock, make, tmp_path):
    """Paper state is authoritative for simulator recovery after a cross-DB crash."""
    from akhand_arth.audit import AuditLog
    from akhand_arth.paper import PaperBroker, PortfolioLimits
    from akhand_arth.store import SqliteStore

    paper_path = tmp_path / "paper-state.db"
    ledger_path = tmp_path / "reconciliation.db"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    paper_store = SqliteStore(paper_path)
    proposal, approval = make(instrument="RECOVERY")
    first = PaperBroker(
        2_000_000,
        costs,
        limits,
        AuditLog(tmp_path / "audit-first.jsonl"),
        clock=clock,
        store=paper_store,
    )
    order = first.submit(proposal, approval, QualityReport())
    first.on_quote("RECOVERY", 99.9, 100, 100)
    assert order.state is OrderState.PARTIAL
    paper_store.close()

    # Simulate a process restart after paper.db committed but before the
    # separate reconciliation database received the corresponding observation.
    reopened_paper = SqliteStore(paper_path)
    ledger = SqliteBrokerReconciliationStore(ledger_path)
    recovered = PaperBroker(
        2_000_000,
        costs,
        limits,
        AuditLog(tmp_path / "audit-restart.jsonl"),
        clock=clock,
        store=reopened_paper,
        reconciliation_adapter=PaperReconciliationAdapter(ledger, lambda: clock.now),
    )
    record = ledger.get(proposal.proposal_id)
    assert record is not None
    assert record.status is Status.PARTIALLY_FILLED
    assert record.cumulative_filled_units == 100
    assert recovered.orders[proposal.proposal_id].state is OrderState.PARTIAL
    reopened_paper.close()
    ledger.close()


def test_reconciliation_identity_conflict_trips_paper_kill_switch_on_restart(
    costs, clock, make, tmp_path
):
    from akhand_arth.audit import AuditLog
    from akhand_arth.paper import GateError, PaperBroker, PortfolioLimits
    from akhand_arth.store import SqliteStore

    paper_path = tmp_path / "paper-conflict.db"
    ledger_path = tmp_path / "ledger-conflict.db"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    paper_store = SqliteStore(paper_path)
    proposal, approval = make(instrument="CONFLICT")
    original = PaperBroker(
        2_000_000,
        costs,
        limits,
        AuditLog(tmp_path / "audit-original.jsonl"),
        clock=clock,
        store=paper_store,
    )
    original.submit(proposal, approval, QualityReport())
    paper_store.close()

    ledger = SqliteBrokerReconciliationStore(ledger_path)
    ledger.register(
        BrokerOrderRecord(
            client_order_id=proposal.proposal_id,
            broker_order_id="unexpected-broker-id",
            requested_units=proposal.lots * proposal.lot_size,
        )
    )
    reopened = SqliteStore(paper_path)
    with pytest.raises(GateError, match="identity mismatch"):
        PaperBroker(
            2_000_000,
            costs,
            limits,
            AuditLog(tmp_path / "audit-conflict.jsonl"),
            clock=clock,
            store=reopened,
            reconciliation_adapter=PaperReconciliationAdapter(ledger, lambda: clock.now),
        )
    saved = reopened.load()
    assert saved["killed"] is True
    assert saved["orders"][proposal.proposal_id][2] == OrderState.CANCELLED.value
    reopened.close()
    ledger.close()
