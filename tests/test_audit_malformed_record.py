import json

import pytest

from akhand_arth.audit import AuditLog


@pytest.mark.parametrize(
    "record",
    [
        {},
        {"seq": True, "prev": "0" * 64, "hash": "0" * 64},
        {"seq": 0, "prev": None, "hash": "0" * 64},
        {"seq": 0, "prev": "0" * 64},
        [],
        "not-an-audit-object",
    ],
)
def test_audit_log_rejects_malformed_json_record_without_leaking_type_error(
    tmp_path, record
):
    path = tmp_path / "malformed-audit.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)


@pytest.mark.parametrize("raw", ["{", '{"seq":', "  \n"])
def test_audit_log_rejects_invalid_json_without_rewriting_file(tmp_path, raw):
    path = tmp_path / "invalid-json-audit.jsonl"
    original = raw.encode("utf-8")
    path.write_bytes(original)

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)

    assert path.read_bytes() == original


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_audit_log_rejects_non_standard_json_constant_without_rewriting_file(
    tmp_path, constant
):
    path = tmp_path / "non-standard-audit.jsonl"
    original = (
        b'{"seq":0,"prev":"'
        + b"0" * 64
        + b'","hash":"'
        + b"0" * 64
        + b'","detail":{"value":'
        + constant.encode("ascii")
        + b"}}\n"
    )
    path.write_bytes(original)

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)

    assert path.read_bytes() == original


def test_audit_log_record_rejects_non_finite_detail_without_appending(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)

    with pytest.raises(ValueError, match="Out of range float values"):
        audit.record("test", "entity", value=float("nan"))

    assert audit.entries == []
    assert not path.exists()


def test_audit_log_round_trips_finite_numeric_detail(tmp_path):
    path = tmp_path / "finite-audit.jsonl"
    audit = AuditLog(path)
    audit.record("test", "entity", price=123.45, quantity=2)

    reopened = AuditLog(path)

    assert reopened.verify()
    assert len(reopened.entries) == 1
    assert reopened.entries[0]["detail"] == {"price": 123.45, "quantity": 2}


def test_audit_log_accepts_empty_file_as_empty_log(tmp_path):
    path = tmp_path / "empty-audit.jsonl"
    path.write_bytes(b"")

    audit = AuditLog(path)

    assert audit.entries == []
    assert audit.verify()


def test_audit_log_rejects_invalid_utf8_without_rewriting_file(tmp_path):
    path = tmp_path / "invalid-utf8-audit.jsonl"
    original = b'{"seq":0,"prev":"\xff","hash":"0000"}\n'
    path.write_bytes(original)

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)

    assert path.read_bytes() == original


def test_audit_log_rejects_excessive_json_nesting_without_rewriting_file(tmp_path):
    path = tmp_path / "deeply-nested-audit.jsonl"
    original = ("[" * 1500 + "0" + "]" * 1500 + "\n").encode("ascii")
    path.write_bytes(original)

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)

    assert path.read_bytes() == original


@pytest.mark.parametrize("missing_field", ["time", "actor", "action", "entity", "detail"])
def test_audit_log_verify_rejects_missing_record_schema_fields(missing_field):
    audit = AuditLog()
    audit.record("test", "entity")
    malformed = dict(audit.entries[0])
    del malformed[missing_field]
    audit.entries = [malformed]

    assert audit.verify() is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("seq", 0.0),
        ("time", 1),
        ("actor", None),
        ("action", []),
        ("entity", {}),
        ("detail", []),
        ("prev", 7),
        ("hash", None),
    ],
)
def test_audit_log_verify_rejects_invalid_record_field_types(field, value):
    audit = AuditLog()
    audit.record("test", "entity")
    malformed = dict(audit.entries[0])
    malformed[field] = value
    audit.entries = [malformed]

    assert audit.verify() is False


@pytest.mark.parametrize("event_id", ["", "   ", None, 7])
def test_audit_log_verify_rejects_invalid_event_id(event_id):
    audit = AuditLog()
    audit.record("test", "entity")
    malformed = dict(audit.entries[0])
    malformed["event_id"] = event_id
    malformed["hash"] = AuditLog._hash(malformed)
    audit.entries = [malformed]

    assert audit.verify() is False


def test_audit_log_verify_rejects_duplicate_event_ids():
    audit = AuditLog()
    audit.record("first", "entity")
    audit.record("second", "entity")
    previous = "0" * 64
    for entry in audit.entries:
        entry["event_id"] = "duplicate-event"
        entry["prev"] = previous
        entry["hash"] = AuditLog._hash(entry)
        previous = entry["hash"]

    assert audit.verify() is False


@pytest.mark.parametrize(
    "raw",
    [
        (
            '{"seq":0,"seq":1,'
            '"time":"t","actor":"a","action":"x","entity":"e","detail":{},'
            '"prev":"' + "0" * 64 + '","hash":"' + "0" * 64 + '"}'
        ),
        (
            '{"seq":0,"time":"t","actor":"a","action":"x","entity":"e",'
            '"detail":{"price":1,"price":2},'
            '"prev":"' + "0" * 64 + '","hash":"' + "0" * 64 + '"}'
        ),
    ],
)
def test_audit_log_rejects_duplicate_json_keys_without_rewriting_file(tmp_path, raw):
    path = tmp_path / "duplicate-key-audit.jsonl"
    original = (raw + "\n").encode("utf-8")
    path.write_bytes(original)

    with pytest.raises(ValueError, match="audit log is corrupted or was modified"):
        AuditLog(path)

    assert path.read_bytes() == original
