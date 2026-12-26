"""Append-only, hash-chained audit log. Tampering is detectable, not impossible."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

from .contracts import utc_now


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self.entries: list[dict[str, Any]] = []
        if self._path and self._path.exists():
            raw = self._path.read_bytes()
            if raw and not raw.endswith(b"\n"):
                raise ValueError(
                    "audit log has an incomplete final record; manual recovery required"
                )
            try:
                lines = raw.decode("utf-8").splitlines()
                entries = [json.loads(line) for line in lines]
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("audit log contains an invalid complete record") from exc
            if any(not isinstance(entry, dict) for entry in entries):
                raise ValueError("audit log records must be JSON objects")
            self.entries = entries
            if not self.verify():
                raise ValueError("audit log is corrupted or was modified")

    @staticmethod
    def _hash(entry: dict[str, Any]) -> str:
        body = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    def record(self, action: str, entity: str, actor: str = "system", **detail: Any) -> None:
        with self._lock:
            entry: dict[str, Any] = {
                "seq": len(self.entries),
                "time": utc_now().isoformat(),
                "actor": actor,
                "action": action,
                "entity": entity,
                "detail": json.loads(json.dumps(detail, default=str)),
                "prev": self.entries[-1]["hash"] if self.entries else "0" * 64,
            }
            entry["hash"] = self._hash(entry)
            if self._path:
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            self.entries.append(entry)

    @classmethod
    def inspect_path(cls, path: str | Path) -> dict[str, Any]:
        """Read-only audit-file inspection; never repairs or rewrites the source."""
        source = Path(path)
        if not source.exists():
            return {
                "status": "missing",
                "valid_records": 0,
                "byte_length": 0,
                "last_complete_offset": 0,
            }
        raw = source.read_bytes()
        complete_end = raw.rfind(b"\n") + 1
        has_partial_tail = bool(raw) and not raw.endswith(b"\n")
        complete_bytes = raw[:complete_end]
        try:
            decoded = complete_bytes.decode("utf-8")
            entries = [json.loads(line) for line in decoded.splitlines()]
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {
                "status": "corrupt",
                "valid_records": 0,
                "byte_length": len(raw),
                "last_complete_offset": complete_end,
            }
        if any(not isinstance(entry, dict) for entry in entries):
            return {
                "status": "corrupt",
                "valid_records": 0,
                "byte_length": len(raw),
                "last_complete_offset": complete_end,
            }
        previous = "0" * 64
        for index, entry in enumerate(entries):
            if (
                not all(key in entry for key in ("seq", "prev", "hash"))
                or entry["seq"] != index
                or entry["prev"] != previous
                or not isinstance(entry["hash"], str)
                or entry["hash"] != cls._hash(entry)
            ):
                return {
                    "status": "corrupt",
                    "valid_records": index,
                    "byte_length": len(raw),
                    "last_complete_offset": complete_end,
                }
            previous = entry["hash"]
        return {
            "status": "incomplete_tail" if has_partial_tail else "valid",
            "valid_records": len(entries),
            "byte_length": len(raw),
            "last_complete_offset": complete_end,
        }

    def verify(self) -> bool:
        prev = "0" * 64
        for i, entry in enumerate(self.entries):
            if not isinstance(entry, dict):
                return False
            if not all(key in entry for key in ("seq", "prev", "hash")):
                return False
            if (
                entry["seq"] != i
                or entry["prev"] != prev
                or not isinstance(entry["hash"], str)
                or entry["hash"] != self._hash(entry)
            ):
                return False
            prev = entry["hash"]
        return True

    def record_once(
        self, event_id: str, action: str, entity: str, actor: str = "system",
        **detail: Any,
    ) -> bool:
        """Append once; retries must bind the event ID to the identical payload."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("audit event_id is required")
        normalized_detail = json.loads(json.dumps(detail, default=str))
        with self._lock:
            existing = next(
                (entry for entry in self.entries if entry.get("event_id") == event_id),
                None,
            )
            if existing is not None:
                same_payload = (
                    existing.get("action") == action
                    and existing.get("entity") == entity
                    and existing.get("actor", "system") == actor
                    and existing.get("detail", {}) == normalized_detail
                )
                if not same_payload:
                    raise ValueError(
                        "audit event_id is already bound to a different payload"
                    )
                return False
            entry: dict[str, Any] = {
                "seq": len(self.entries),
                "time": utc_now().isoformat(),
                "actor": actor,
                "action": action,
                "entity": entity,
                "detail": normalized_detail,
                "prev": self.entries[-1]["hash"] if self.entries else "0" * 64,
                "event_id": event_id,
            }
            entry["hash"] = self._hash(entry)
            if self._path:
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            self.entries.append(entry)
            return True
