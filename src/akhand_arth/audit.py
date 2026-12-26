"""Append-only, hash-chained audit log. Tampering is detectable, not impossible."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .contracts import utc_now


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self.entries: list[dict[str, Any]] = []
        if self._path is not None:
            with self._writer_lock():
                self._refresh_from_disk_locked()

    @contextmanager
    def _writer_lock(self):
        """Serialize file writers across threads and processes on supported OSes."""
        if self._path is None:
            yield
            return
        lock_path = self._path.with_name(self._path.name + ".lock")
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        locked = False
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(descriptor).st_size == 0:
                    os.write(descriptor, b"\0")
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            locked = True
            yield
        finally:
            if locked:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)

    def _refresh_from_disk_locked(self) -> None:
        """Reload and verify the latest chain while holding the cross-process lock."""
        if self._path is None:
            return
        if not self._path.exists():
            self.entries = []
            return
        raw = self._path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise ValueError(
                "audit log has an incomplete final record; manual recovery required"
            )
        try:
            entries = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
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
            with self._writer_lock():
                self._refresh_from_disk_locked()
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

    def record_once(
        self, event_id: str, action: str, entity: str, actor: str = "system",
        **detail: Any,
    ) -> bool:
        """Append once; retries bind event ID to the identical payload across workers."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("audit event_id is required")
        normalized_detail = json.loads(json.dumps(detail, default=str))
        with self._lock:
            with self._writer_lock():
                self._refresh_from_disk_locked()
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


    def verify(self) -> bool:
        """Verify sequence numbers, previous hashes, and each record digest."""
        previous = "0" * 64
        for sequence, entry in enumerate(self.entries):
            if not isinstance(entry, dict):
                return False
            if entry.get("seq") != sequence or entry.get("prev") != previous:
                return False
            digest = entry.get("hash")
            if not isinstance(digest, str) or digest != self._hash(entry):
                return False
            previous = digest
        return True

    @classmethod
    def inspect_path(cls, path: str | Path) -> dict[str, int | str]:
        """Inspect an audit file without repairing or modifying its bytes."""
        audit_path = Path(path)
        if not audit_path.exists():
            return {
                "status": "missing",
                "valid_records": 0,
                "byte_length": 0,
                "last_complete_offset": 0,
            }
        raw = audit_path.read_bytes()
        byte_length = len(raw)
        complete_end = raw.rfind(b"\\n") + 1
        has_incomplete_tail = bool(raw) and not raw.endswith(b"\\n")
        complete_bytes = raw[:complete_end]
        valid_records = 0
        entries: list[dict[str, Any]] = []
        try:
            decoded = complete_bytes.decode("utf-8")
            for line in decoded.splitlines():
                if not line:
                    continue
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise ValueError("audit log records must be JSON objects")
                entries.append(item)
                valid_records += 1
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return {
                "status": "corrupt",
                "valid_records": 0,
                "byte_length": byte_length,
                "last_complete_offset": 0,
            }
        verifier = cls()
        verifier.entries = entries
        if not verifier.verify():
            return {
                "status": "corrupt",
                "valid_records": 0,
                "byte_length": byte_length,
                "last_complete_offset": 0,
            }
        return {
            "status": "incomplete_tail" if has_incomplete_tail else "valid",
            "valid_records": valid_records,
            "byte_length": byte_length,
            "last_complete_offset": complete_end,
        }
