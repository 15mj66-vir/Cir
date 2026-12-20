from dataclasses import replace
from datetime import UTC, datetime
import sqlite3

import pytest

from akhand_arth.broker_event_processor import SQLiteBrokerEventProcessor
from akhand_arth.broker_order_lifecycle import NormalizedOrder
from akhand_arth.broker_order_store import SQLiteBrokerOrderStore
from akhand_arth.broker_snapshot_evidence import SQLiteBrokerSnapshotEvidenceStore
from akhand_arth.broker_snapshot_reconciliation import (
    reconcile_broker_snapshot,
    reinitialize_stream_from_verified_snapshot,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_processor(tmp_path):
    processor = SQLiteBrokerEventProcessor(
        SQLiteBrokerOrderStore(tmp_path / "broker.sqlite3")
    )
    processor.register_order(
        NormalizedOrder(
            client_order_id="client-snapshot",
            idempotency_key="idem-snapshot",
            instrument_id="NSE:TEST",
            side="buy",
            quantity=5,
        ),
        now=NOW,
    )
    processor.initialize_stream_cursor("orders", sequence=40, observed_at=NOW)
    return processor


def test_matching_snapshot_persists_verified_evidence_without_mutation(tmp_path):
    processor = make_processor(tmp_path)
    evidence_store = SQLiteBrokerSnapshotEvidenceStore(tmp_path / "evidence.sqlite3")
    report = reconcile_broker_snapshot(
        processor=processor,
        broker_orders=processor.list_orders(),
        stream_id="orders",
        broker_sequence=52,
        evidence_store=evidence_store,
        evidence_id="snapshot-001",
        evidence_source="broker-rest-snapshot",
        observed_at=NOW,
    )
    assert report.consistent
    assert report.evidence_id == "snapshot-001"
    assert evidence_store.get_verified("snapshot-001").order_count == 1
    assert processor.get_stream_sequence("orders") == 40


def test_snapshot_mismatch_fails_closed_and_does_not_reset_cursor(tmp_path):
    processor = make_processor(tmp_path)
    broker_order = replace(processor.list_orders()[0], quantity=6)
    report = reconcile_broker_snapshot(
        processor=processor,
        broker_orders=[broker_order],
        stream_id="orders",
        broker_sequence=52,
    )
    assert not report.consistent
    assert any("quantity" in issue for issue in report.issues)
    with pytest.raises(ValueError, match="inconsistent"):
        reinitialize_stream_from_verified_snapshot(
            processor=processor,
            report=report,
            confirmed_by="operator",
            confirmed_at=NOW,
            evidence_store=SQLiteBrokerSnapshotEvidenceStore(tmp_path / "evidence.sqlite3"),
        )
    assert processor.get_stream_sequence("orders") == 40


def test_verified_snapshot_requires_operator_and_audits_cursor_reset(tmp_path):
    processor = make_processor(tmp_path)
    evidence_store = SQLiteBrokerSnapshotEvidenceStore(tmp_path / "evidence.sqlite3")
    report = reconcile_broker_snapshot(
        processor=processor,
        broker_orders=processor.list_orders(),
        stream_id="orders",
        broker_sequence=52,
        evidence_store=evidence_store,
        evidence_id="snapshot-002",
        evidence_source="broker-rest-snapshot",
        observed_at=NOW,
    )
    reinitialize_stream_from_verified_snapshot(
        processor=processor,
        report=report,
        confirmed_by="authorized-operator",
        confirmed_at=NOW,
        evidence_store=evidence_store,
    )
    assert processor.get_stream_sequence("orders") == 52
    with sqlite3.connect(processor.store.database_path) as db:
        row = db.execute(
            "SELECT previous_sequence, new_sequence, confirmed_by "
            "FROM broker_stream_recovery_audit"
        ).fetchone()
    assert row == (40, 52, "authorized-operator")


def test_snapshot_rejects_duplicate_or_missing_orders(tmp_path):
    processor = make_processor(tmp_path)
    order = processor.list_orders()[0]
    duplicate = reconcile_broker_snapshot(processor=processor, broker_orders=[order, order])
    assert not duplicate.consistent
    assert any("duplicate broker snapshot" in issue for issue in duplicate.issues)
    missing = reconcile_broker_snapshot(processor=processor, broker_orders=[])
    assert not missing.consistent
    assert any("missing from broker snapshot" in issue for issue in missing.issues)


def test_snapshot_evidence_detects_tampering(tmp_path):
    processor = make_processor(tmp_path)
    evidence_store = SQLiteBrokerSnapshotEvidenceStore(tmp_path / "evidence.sqlite3")
    evidence = evidence_store.persist(
        evidence_id="tamper-test",
        source="broker-rest-snapshot",
        observed_at=NOW,
        orders=processor.list_orders(),
        stream_id="orders",
        sequence=52,
    )
    with sqlite3.connect(evidence_store.database_path) as db:
        db.execute(
            "UPDATE broker_snapshot_evidence SET snapshot_json='[]' WHERE evidence_id=?",
            (evidence.evidence_id,),
        )
    with pytest.raises(ValueError, match="digest verification failed"):
        evidence_store.get_verified("tamper-test")


def test_cursor_recovery_rechecks_local_state_after_snapshot(tmp_path):
    processor = make_processor(tmp_path)
    evidence_store = SQLiteBrokerSnapshotEvidenceStore(tmp_path / "evidence.sqlite3")
    report = reconcile_broker_snapshot(
        processor=processor,
        broker_orders=processor.list_orders(),
        stream_id="orders",
        broker_sequence=52,
        evidence_store=evidence_store,
        evidence_id="snapshot-stale-local-state",
        evidence_source="broker-rest-snapshot",
        observed_at=NOW,
    )
    processor.register_order(
        NormalizedOrder(
            client_order_id="client-added-after-snapshot",
            idempotency_key="idem-added-after-snapshot",
            instrument_id="NSE:OTHER",
            side="buy",
            quantity=1,
        ),
        now=NOW,
    )
    with pytest.raises(ValueError, match="local broker order state changed"):
        reinitialize_stream_from_verified_snapshot(
            processor=processor,
            report=report,
            confirmed_by="operator",
            confirmed_at=NOW,
            evidence_store=evidence_store,
        )
    assert processor.get_stream_sequence("orders") == 40
