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
