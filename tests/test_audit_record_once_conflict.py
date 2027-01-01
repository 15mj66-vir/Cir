import errno
import os
import stat
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import pytest

from akhand_arth.audit import AuditLog


def _record_once_in_process(args):
    path, event_id = args
    return AuditLog(path).record_once(event_id, "fill", "shared-order", "guardian", units=5)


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


def test_record_once_concurrent_same_event_id_appends_exactly_once(tmp_path):
    path = tmp_path / "concurrent-audit.jsonl"
    audit = AuditLog(path)

    def append(_):
        return audit.record_once(
            "event-concurrent", "fill", "order-7", "guardian", units=5
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(append, range(32)))

    assert results.count(True) == 1
    assert results.count(False) == 31
    assert len(audit.entries) == 1
    assert audit.verify()

    reloaded = AuditLog(path)
    assert len(reloaded.entries) == 1
    assert reloaded.entries[0]["event_id"] == "event-concurrent"
    assert reloaded.verify()


def test_record_once_index_rebuilds_after_restart_and_rejects_conflict(tmp_path):
    path = tmp_path / "indexed-audit.jsonl"
    first = AuditLog(path)
    for number in range(20):
        assert first.record_once(
            f"event-{number}", "fill", f"order-{number}", units=number
        )

    restarted = AuditLog(path)
    assert len(restarted._event_entries) == 20
    assert restarted._event_entries["event-0"]["entity"] == "order-0"
    try:
        restarted.record_once("event-0", "fill", "order-0", units=999)
    except ValueError as exc:
        assert "different payload" in str(exc)
    else:
        raise AssertionError("conflicting retry after restart must fail closed")
    assert len(restarted.entries) == 20
    assert restarted.verify()


def test_record_once_blocks_followup_append_after_fsync_failure(tmp_path, monkeypatch):
    path = tmp_path / "uncertain-audit.jsonl"
    audit = AuditLog(path)

    def fail_fsync(_fd):
        raise OSError("simulated fsync failure")

    monkeypatch.setattr("akhand_arth.audit.os.fsync", fail_fsync)
    with pytest.raises(OSError, match="fsync failure"):
        audit.record_once("event-uncertain", "fill", "order-uncertain")

    before = path.read_bytes()
    assert audit.entries == []
    assert audit._write_failed is True
    with pytest.raises(RuntimeError, match="reopen and verify"):
        audit.record_once("event-next", "fill", "order-next")
    with pytest.raises(RuntimeError, match="reopen and verify"):
        audit.record("another", "order")
    assert path.read_bytes() == before


def test_audit_log_rejects_partial_trailing_jsonl_record_on_restart(tmp_path):
    path = tmp_path / "partial-audit.jsonl"
    audit = AuditLog(path)
    assert audit.record_once("event-complete", "fill", "order-1", units=1)
    with path.open("ab") as handle:
        handle.write(b'{"seq":1,"event_id":"event-partial"')
        handle.flush()

    # A torn final append is ambiguous: do not silently truncate or append past it.
    with pytest.raises(ValueError):
        AuditLog(path)


def test_record_once_is_idempotent_across_processes(tmp_path):
    path = tmp_path / "multiprocess-audit.jsonl"
    # Each worker constructs its own AuditLog instance and therefore starts with
    # an independent in-memory event index. The sidecar lock must refresh that
    # index under the process lock before checking and appending.
    arguments = [(str(path), "one-shared-event") for _ in range(16)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_record_once_in_process, arguments))

    assert results.count(True) == 1
    assert results.count(False) == 15
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    reloaded = AuditLog(path)
    assert len(reloaded.entries) == 1
    assert reloaded.entries[0]["event_id"] == "one-shared-event"
    assert reloaded.verify()


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits are platform-specific")
def test_audit_process_lock_file_is_owner_only(tmp_path):
    path = tmp_path / "private-audit.jsonl"
    audit = AuditLog(path)
    assert audit.record_once("private-lock-event", "fill", "order-private")
    lock_path = tmp_path / "private-audit.jsonl.lock"
    assert lock_path.is_file()
    assert stat.S_IMODE(lock_path.stat().st_mode) == 0o600


def test_in_memory_audit_preserves_event_index_and_hash_chain():
    audit = AuditLog()
    assert audit.record_once("memory-event", "fill", "order-memory", units=2)
    audit.record("checkpoint", "order-memory")
    assert not audit.record_once("memory-event", "fill", "order-memory", units=2)

    with pytest.raises(ValueError, match="different payload"):
        audit.record_once("memory-event", "cancel", "order-memory", units=2)

    assert [entry["seq"] for entry in audit.entries] == [0, 1]
    assert audit.entries[0]["event_id"] == "memory-event"
    assert audit.verify()


@pytest.mark.skipif(os.name != "posix", reason="symlink semantics are platform-specific")
def test_audit_log_rejects_symlink_path(tmp_path):
    target = tmp_path / "target.jsonl"
    target.write_text("", encoding="utf-8")
    link = tmp_path / "audit.jsonl"
    link.symlink_to(target)

    with pytest.raises(ValueError, match="regular file"):
        AuditLog(link)

    assert target.read_text(encoding="utf-8") == ""


@pytest.mark.skipif(
    os.name != "posix" or not hasattr(os, "O_NOFOLLOW"),
    reason="requires POSIX O_NOFOLLOW semantics",
)
def test_audit_append_refuses_symlink_substitution(tmp_path, monkeypatch):
    target = tmp_path / "target.jsonl"
    target.write_text("", encoding="utf-8")
    link = tmp_path / "audit.jsonl"
    audit = AuditLog(tmp_path / "initial.jsonl")
    link.symlink_to(target)
    audit._path = link
    # Model a path substitution after the reload check but before append.
    monkeypatch.setattr(audit, "_reload_locked", lambda: None)

    with pytest.raises(ValueError, match="regular file"):
        audit.record_once("event-symlink-race", "fill", "order-1")

    assert target.read_text(encoding="utf-8") == ""
    assert audit._write_failed is True

def _append_unique_audit_event(args):
    path, index = args
    audit = AuditLog(path)
    if index % 2:
        audit.record("checkpoint", f"entity-{index}", actor="worker")
        return ("record", index)
    audit.record_once(f"unique-event-{index}", "fill", f"entity-{index}", actor="worker")
    return ("record_once", index)


def test_mixed_multiprocess_appends_preserve_one_contiguous_hash_chain(tmp_path):
    path = tmp_path / "mixed-process-audit.jsonl"
    arguments = [(str(path), index) for index in range(24)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_append_unique_audit_event, arguments))

    assert len(results) == 24
    reloaded = AuditLog(path)
    assert len(reloaded.entries) == 24
    assert [entry["seq"] for entry in reloaded.entries] == list(range(24))
    assert reloaded.verify()
    event_ids = [
        entry["event_id"] for entry in reloaded.entries if "event_id" in entry
    ]
    assert len(event_ids) == 12
    assert len(set(event_ids)) == 12

def test_audit_log_fails_closed_if_existing_file_disappears(tmp_path):
    path = tmp_path / "disappearing-audit.jsonl"
    audit = AuditLog(path)
    assert audit.record_once("before-delete", "fill", "order-1")

    path.unlink()

    with pytest.raises(ValueError, match="disappeared after initialization"):
        audit.record_once("after-delete", "fill", "order-2")

    assert not path.exists()
    assert audit._write_failed is True
    with pytest.raises(RuntimeError, match="reopen and verify"):
        audit.record("must-not-recreate", "order-3")
def test_empty_observed_audit_file_cannot_be_deleted_and_recreated(tmp_path):
    path = tmp_path / "empty-audit.jsonl"
    path.touch()
    audit = AuditLog(path)
    assert path.exists()
    assert path.read_bytes() == b""

    path.unlink()

    with pytest.raises(ValueError, match="disappeared after initialization"):
        audit.record_once("after-empty-delete", "fill", "order-1")

    assert not path.exists()
    assert audit._write_failed is True
    with pytest.raises(RuntimeError, match="reopen and verify"):
        audit.record("another", "order")
    assert not path.exists()


@pytest.mark.skipif(
    os.name != "posix" or not hasattr(os, "O_NOFOLLOW"),
    reason="requires POSIX O_NOFOLLOW semantics",
)
def test_audit_process_lock_refuses_symlink_substitution(tmp_path):
    target = tmp_path / "lock-target"
    target.write_bytes(b"protected")
    path = tmp_path / "audit.jsonl"
    lock_path = tmp_path / "audit.jsonl.lock"
    lock_path.symlink_to(target)

    with pytest.raises(OSError) as exc_info:
        AuditLog(path)

    assert exc_info.value.errno == errno.ELOOP
    assert target.read_bytes() == b"protected"
    assert not path.exists()

def _record_conflicting_audit_event(args):
    path, event_id, entity = args
    try:
        AuditLog(path).record_once(event_id, "fill", entity, actor="worker", units=1)
    except ValueError:
        return "conflict"
    return "appended"


def test_record_once_conflicting_cross_process_payload_fails_closed(tmp_path):
    path = tmp_path / "conflicting-process-audit.jsonl"
    event_id = "one-event-two-payloads"
    arguments = [
        (str(path), event_id, "order-a"),
        (str(path), event_id, "order-b"),
    ]

    with ProcessPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_record_conflicting_audit_event, arguments))

    assert results.count("appended") == 1
    assert results.count("conflict") == 1

    reloaded = AuditLog(path)
    assert len(reloaded.entries) == 1
    assert reloaded.entries[0]["event_id"] == event_id
    assert reloaded.entries[0]["entity"] in {"order-a", "order-b"}
    assert reloaded.verify()


def test_record_once_in_memory_duplicate_retry_is_idempotent():
    audit = AuditLog()

    assert audit.record_once("event-memory", "fill", "order-memory", "guardian", units=2)
    assert not audit.record_once("event-memory", "fill", "order-memory", "guardian", units=2)

    assert len(audit.entries) == 1
    assert audit.entries[0]["event_id"] == "event-memory"
    assert audit.verify()
