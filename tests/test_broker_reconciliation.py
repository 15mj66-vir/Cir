from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.broker_reconciliation import (
    BrokerOrderEvent,
    BrokerOrderRecord,
    apply_broker_event,
    mark_observation_timeout,
    request_cancel,
)
from akhand_arth.broker_reconciliation import (
    ReconciledOrderStatus as Status,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def order(**changes):
    body = {
        "client_order_id": "client-1",
        "requested_units": 100,
    }
    return BrokerOrderRecord(**(body | changes))


def event(event_id="evt-1", status=Status.ACKNOWLEDGED, filled=0, price=0, **changes):
    body = {
        "event_id": event_id,
        "broker_order_id": "broker-1",
        "status": status,
        "cumulative_filled_units": filled,
        "average_fill_price": price,
        "event_at": NOW,
    }
    return BrokerOrderEvent(**(body | changes))


def test_acknowledgement_and_partial_fill_are_reconciled():
    acknowledged = apply_broker_event(order(), event())
    assert acknowledged.accepted
    assert acknowledged.record.status is Status.ACKNOWLEDGED
    partial = apply_broker_event(
        acknowledged.record,
        event("evt-2", Status.PARTIALLY_FILLED, 40, 101, event_at=NOW + timedelta(seconds=1)),
    )
    assert partial.accepted
    assert partial.record.cumulative_filled_units == 40
    assert partial.record.average_fill_price == 101


def test_duplicate_event_is_idempotent():
    current = apply_broker_event(order(), event())
    repeated = apply_broker_event(current.record, event(), seen_event_ids=frozenset({"evt-1"}))
    assert repeated.accepted and repeated.duplicate
    assert repeated.record == current.record


def test_filled_requires_exact_requested_quantity():
    result = apply_broker_event(
        order(),
        event(status=Status.FILLED, filled=99, price=100),
    )
    assert not result.accepted
    assert result.requires_kill_switch


@pytest.mark.parametrize(
    "bad_event,reason",
    [
        (event(status=Status.PARTIALLY_FILLED, filled=0), "partial-fill status"),
        (event(status=Status.FILLED, filled=101, price=100), "fills above requested"),
        (
            event(status=Status.ACKNOWLEDGED, filled=0, event_at=NOW - timedelta(seconds=1)),
            "timestamp moved backwards",
        ),
    ],
)
def test_contradictory_broker_observations_fail_closed(bad_event, reason):
    prior = order(
        broker_order_id="broker-1",
        status=Status.ACKNOWLEDGED,
        last_event_at=NOW,
    )
    result = apply_broker_event(prior, bad_event)
    assert not result.accepted
    assert result.requires_kill_switch
    assert reason in result.reason


def test_broker_order_id_mismatch_requires_kill_switch():
    result = apply_broker_event(order(broker_order_id="known"), event())
    assert not result.accepted
    assert result.requires_kill_switch


def test_timeout_is_unknown_and_requires_reconciliation_not_retry():
    timed_out = mark_observation_timeout(order())
    assert timed_out.status is Status.UNKNOWN
    assert timed_out.reconciliation_required is True
    assert (
        mark_observation_timeout(
            order(status=Status.FILLED, cumulative_filled_units=100, average_fill_price=100)
        ).status
        is Status.FILLED
    )


def test_cancel_request_is_not_cancel_confirmation():
    pending = request_cancel(order())
    assert pending.status is Status.CANCEL_PENDING
    assert pending.reconciliation_required is True
    cancelled = apply_broker_event(
        pending,
        event(status=Status.CANCELLED),
    )
    assert cancelled.accepted
    assert cancelled.record.status is Status.CANCELLED


def test_cancel_race_can_still_report_fill():
    pending = request_cancel(order(broker_order_id="broker-1"))
    filled = apply_broker_event(
        pending,
        event(status=Status.FILLED, filled=100, price=100),
    )
    assert filled.accepted
    assert filled.record.status is Status.FILLED


def test_order_record_rejects_overfill_and_invalid_average():
    with pytest.raises(ValidationError):
        order(cumulative_filled_units=101, average_fill_price=100)
    with pytest.raises(ValidationError):
        order(cumulative_filled_units=20, average_fill_price=0)
