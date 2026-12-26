import json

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
    path.write_bytes(b'{"seq":0,broken}\\n')

    with pytest.raises(ValueError, match="invalid complete record"):
        AuditLog(path)


def test_complete_json_non_object_fails_closed(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text('[]\\n', encoding="utf-8")

    with pytest.raises(ValueError, match="JSON objects"):
        AuditLog(path)


def test_hash_chain_tampering_fails_closed(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("submitted", "paper-order", order_id="p-1")
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["action"] = "altered"
    path.write_text(json.dumps(entry) + "\\n", encoding="utf-8")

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
