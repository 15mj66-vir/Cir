from akhand_arth.broker_reconciliation import ReconciledOrderStatus as Status
from akhand_arth.broker_reconciliation_store import SqliteBrokerReconciliationStore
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
        __import__("akhand_arth.broker_reconciliation", fromlist=["BrokerOrderRecord"])
        .BrokerOrderRecord(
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
