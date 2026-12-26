import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from akhand_arth.audit import AuditLog


def test_audit_log_round_trip_and_hash_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    assert log.verify()

    reopened = AuditLog(path)
    assert reopened.verify()
    assert reopened.entries[0]["action"] == "submitted"


def test_incomplete_final_record_fails_closed_without_modifying_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_bytes(b'{"seq":0,"action":"submitted"')
    before = path.read_bytes()

    with pytest.raises(ValueError, match="incomplete final record"):
        AuditLog(path)

    assert path.read_bytes() == before


def test_complete_malformed_record_fails_closed(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_bytes(b'{"seq":0,broken}\n')

    with pytest.raises(ValueError, match="invalid complete record"):
        AuditLog(path)


def test_complete_json_non_object_fails_closed(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text('[]\n', encoding="utf-8")

    with pytest.raises(ValueError, match="JSON objects"):
        AuditLog(path)


def test_hash_chain_tampering_fails_closed(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["action"] = "altered"
    path.write_text(json.dumps(entry) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="corrupted or was modified"):
        AuditLog(path)


def test_record_once_deduplicates_identical_event_payload(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    assert log.record_once("evt-1", "filled", "paper-order", "paper", order_id="p-1")
    assert not log.record_once("evt-1", "filled", "paper-order", "paper", order_id="p-1")
    assert len(log.entries) == 1
    assert AuditLog(path).verify()


@pytest.mark.parametrize(
    "action,entity,actor,detail",
    [
        ("cancelled", "paper-order", "paper", {"order_id": "p-1"}),
        ("filled", "other-order", "paper", {"order_id": "p-1"}),
        ("filled", "paper-order", "other-actor", {"order_id": "p-1"}),
        ("filled", "paper-order", "paper", {"order_id": "p-2"}),
    ],
)
def test_record_once_rejects_event_id_rebound_to_different_payload(
    tmp_path, action, entity, actor, detail
):
    log = AuditLog(tmp_path / "audit.jsonl")
    log.record_once("evt-1", "filled", "paper-order", "paper", order_id="p-1")

    with pytest.raises(ValueError, match="different payload"):
        log.record_once("evt-1", action, entity, actor, **detail)

    assert len(log.entries) == 1
    assert log.verify()


def test_inspector_reports_valid_file_without_modifying_it(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    before = path.read_bytes()

    result = AuditLog.inspect_path(path)

    assert result["status"] == "valid"
    assert result["valid_records"] == 1
    assert path.read_bytes() == before


def test_inspector_identifies_incomplete_tail_and_preserves_bytes(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    with path.open("ab") as handle:
        handle.write(b'{"partial":')
    before = path.read_bytes()

    result = AuditLog.inspect_path(path)

    assert result["status"] == "incomplete_tail"
    assert result["valid_records"] == 1
    assert result["last_complete_offset"] < result["byte_length"]
    assert path.read_bytes() == before


def test_inspector_identifies_hash_chain_corruption(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["action"] = "tampered"
    path.write_text(json.dumps(entry) + "\n", encoding="utf-8")

    result = AuditLog.inspect_path(path)

    assert result["status"] == "corrupt"
    assert result["valid_records"] == 0


def test_inspector_reports_missing_file(tmp_path):
    result = AuditLog.inspect_path(tmp_path / "missing.jsonl")

    assert result == {
        "status": "missing",
        "valid_records": 0,
        "byte_length": 0,
        "last_complete_offset": 0,
    }


def test_independent_audit_workers_serialize_and_refresh_shared_file(tmp_path):
    path = tmp_path / "shared-audit.jsonl"

    def write_event(index):
        worker = AuditLog(path)
        return worker.record_once(
            f"worker-event-{index}", "worker_write", "paper", "worker",
            worker=index,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(write_event, range(8)))

    assert all(results)
    reopened = AuditLog(path)
    assert reopened.verify()
    assert len(reopened.entries) == 8
    assert [entry["seq"] for entry in reopened.entries] == list(range(8))
    assert len({entry["event_id"] for entry in reopened.entries}) == 8


def test_concurrent_workers_append_same_event_id_only_once(tmp_path):
    path = tmp_path / "shared-id-audit.jsonl"

    def write_same_event(_):
        worker = AuditLog(path)
        return worker.record_once(
            "shared-event", "filled", "paper-order", "paper", units=10
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(write_same_event, range(8)))

    assert sum(results) == 1
    reopened = AuditLog(path)
    assert reopened.verify()
    assert len(reopened.entries) == 1


def test_verify_rejects_sequence_and_previous_hash_mismatch():
    log = AuditLog()
    log.record("one", "paper")
    original = dict(log.entries[0])

    log.entries[0]["seq"] = 2
    assert not log.verify()
    log.entries[0] = original

    log.entries[0]["prev"] = "f" * 64
    assert not log.verify()
    log.entries[0] = original

    log.entries[0]["hash"] = None
    assert not log.verify()


def test_inspector_handles_empty_and_blank_line_files(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_bytes(b"")
    assert AuditLog.inspect_path(path)["status"] == "valid"

    path.write_bytes(b"\\n")
    result = AuditLog.inspect_path(path)
    assert result["status"] == "valid"
    assert result["valid_records"] == 0


@pytest.mark.parametrize("raw", [b"\\xff\\n", b"[]\\n", b"{broken}\\n"])
def test_inspector_rejects_invalid_complete_records(tmp_path, raw):
    path = tmp_path / "bad.jsonl"
    path.write_bytes(raw)
    result = AuditLog.inspect_path(path)
    assert result["status"] == "corrupt"
    assert result["valid_records"] == 0


def test_record_once_requires_nonblank_event_id():
    log = AuditLog()
    for event_id in ("", "   ", None):
        with pytest.raises(ValueError, match="event_id is required"):
            log.record_once(event_id, "filled", "paper-order")
    assert log.entries == []
