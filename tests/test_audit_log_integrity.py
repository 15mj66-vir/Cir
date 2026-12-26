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


def test_incomplete_final_record_is_kept_as_evidence_and_flagged(tmp_path):
    path = tmp_path / "audit.jsonl"
    torn = b'{"seq":0,"action":"submitted"'
    path.write_bytes(torn)

    log = AuditLog(path)

    # PaperBroker starts killed on this flag, so stops keep working but no trade opens.
    assert log.unhandled_recovery and log.verify()
    assert (tmp_path / log.unhandled_recovery["detail"]["kept_in"]).read_bytes() == torn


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
