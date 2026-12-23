from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import ApprovalDecision
from akhand_arth.order_preview import OrderPreview
from akhand_arth.order_preview_store import PreviewLedgerError, SqliteOrderPreviewStore


def sample_preview():
    now = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    return OrderPreview(
        preview_id="persisted-preview",
        preview_hash="a" * 64,
        instrument="NSE:TEST",
        side="buy",
        entry_price=100,
        stop_price=95,
        lot_size=50,
        lots=1,
        units=50,
        max_planned_loss=10_000,
        estimated_loss=2_600,
        expires_at=now + timedelta(minutes=2),
        cost_schedule_source="fixture",
        cost_schedule_as_of="2026-12-20",
        data_quality_verified=True,
    )


def test_preview_and_decision_survive_store_restart(tmp_path):
    path = tmp_path / "preview-ledger.db"
    preview = sample_preview()
    first = SqliteOrderPreviewStore(path)
    first.save_preview(preview)
    first.close()

    reopened = SqliteOrderPreviewStore(path)
    saved = reopened.get_preview(preview.preview_id)
    assert saved is not None
    assert saved["preview_hash"] == preview.preview_hash
    assert saved["decision"] is None

    outcome = reopened.decide(
        preview.preview_id,
        preview.preview_hash,
        ApprovalDecision.YES,
        datetime(2026, 12, 20, 10, 1, tzinfo=UTC),
    )
    assert outcome["decision"] == "yes"
    reopened.close()

    final = SqliteOrderPreviewStore(path)
    saved = final.get_preview(preview.preview_id)
    assert saved["decision"] == "yes"
    assert saved["decided_at"] is not None
    final.close()


def test_preview_ledger_rejects_duplicate_id(tmp_path):
    store = SqliteOrderPreviewStore(tmp_path / "ledger.db")
    preview = sample_preview()
    store.save_preview(preview)
    with pytest.raises(PreviewLedgerError) as error:
        store.save_preview(preview)
    assert error.value.code == "duplicate_preview"
    store.close()


def test_preview_ledger_allows_exactly_one_concurrent_decision(tmp_path):
    store = SqliteOrderPreviewStore(tmp_path / "ledger.db")
    preview = sample_preview()
    store.save_preview(preview)
    now = datetime(2026, 12, 20, 10, 1, tzinfo=UTC)

    second_connection = SqliteOrderPreviewStore(tmp_path / "ledger.db")

    def decide(pair):
        ledger, decision = pair
        try:
            return ledger.decide(preview.preview_id, preview.preview_hash, decision, now)[
                "decision"
            ]
        except PreviewLedgerError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(
            pool.map(
                decide,
                [(store, ApprovalDecision.YES), (second_connection, ApprovalDecision.NO)],
            )
        )
    assert outcomes.count("already_decided") == 1
    assert outcomes.count("yes") + outcomes.count("no") == 1
    store.close()
    second_connection.close()


def test_preview_ledger_rejects_expired_and_wrong_hash(tmp_path):
    store = SqliteOrderPreviewStore(tmp_path / "ledger.db")
    preview = sample_preview()
    store.save_preview(preview)
    with pytest.raises(PreviewLedgerError) as wrong:
        store.decide(
            preview.preview_id,
            "b" * 64,
            ApprovalDecision.YES,
            datetime(2026, 12, 20, 10, 1, tzinfo=UTC),
        )
    assert wrong.value.code == "hash_mismatch"
    with pytest.raises(PreviewLedgerError) as expired:
        store.decide(
            preview.preview_id,
            preview.preview_hash,
            ApprovalDecision.YES,
            preview.expires_at,
        )
    assert expired.value.code == "expired"
    store.close()
