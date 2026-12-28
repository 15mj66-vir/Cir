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


def test_record_once_rejects_changed_entity_for_existing_event_id():
    audit = AuditLog()
    assert audit.record_once("event-3", "fill", "order-3")
    try:
        audit.record_once("event-3", "fill", "different-order")
    except ValueError as exc:
        assert "different payload" in str(exc)
    else:
        raise AssertionError("changed entity must fail closed")


def test_record_once_rejects_changed_actor_for_existing_event_id():
    audit = AuditLog()
    assert audit.record_once("event-4", "fill", "order-4", "guardian-a")
    try:
        audit.record_once("event-4", "fill", "order-4", "guardian-b")
    except ValueError as exc:
        assert "different payload" in str(exc)
    else:
        raise AssertionError("changed actor must fail closed")
