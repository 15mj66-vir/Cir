from akhand_arth.audit import AuditLog


def test_record_once_rejects_same_event_id_with_different_payload(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)

    assert audit.record_once("event-1", "fill", "order-1", "guardian", units=2)
    assert not audit.record_once("event-1", "fill", "order-1", "guardian", units=2)

    try:
        audit.record_once("event-1", "fill", "order-1", "guardian", units=3)
    except ValueError as exc:
        assert "different payload" in str(exc)
    else:
        raise AssertionError("conflicting retry must fail closed")

    reloaded = AuditLog(path)
    assert len(reloaded.entries) == 1
    assert reloaded.entries[0]["detail"] == {"units": 2}
    assert reloaded.verify()


def test_record_once_rejects_changed_action_for_existing_event_id():
    audit = AuditLog()
    assert audit.record_once("event-2", "fill", "order-2")
    try:
        audit.record_once("event-2", "cancelled", "order-2")
    except ValueError as exc:
        assert "different payload" in str(exc)
    else:
        raise AssertionError("changed action must fail closed")
