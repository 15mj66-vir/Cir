"""Append-only, hash-chained audit log. Tampering is detectable, not impossible."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

from .contracts import utc_now


def sync_folder(folder: Path) -> None:
    """Make a created, replaced or removed file name durable. Windows cannot fsync a folder."""
    if os.name == "nt":
        return
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self.entries: list[dict[str, Any]] = []
        self._size = 0  # length of the file up to the last entry known to be good
        self._dirty = False  # a failed write may have left bytes after _size
        if self._path and self._path.exists():
            self._load(self._path)

    def _load(self, path: Path) -> None:
        """Read the log. Only an unfinished last line is repaired; other damage is refused."""
        raw = path.read_bytes()
        end = raw.rfind(b"\n") + 1
        good, tail = raw[:end], raw[end:]
        torn = False
        if tail:
            try:
                json.loads(tail)
            except ValueError:
                torn = True
            else:
                good = raw + b"\n"  # complete entry that only lost its newline
        try:
            entries = [json.loads(line) for line in good.splitlines()]
        except ValueError as exc:
            raise ValueError("audit log contains an invalid complete record") from exc
        if any(not isinstance(entry, dict) for entry in entries):
            raise ValueError("audit log records must be JSON objects")
        self.entries = entries
        try:
            intact = self.verify()
        except (KeyError, TypeError) as exc:
            raise ValueError("audit log is corrupted or was modified") from exc
        if not intact:
            raise ValueError("audit log is corrupted or was modified")
        self._size = len(good)
        if torn:
            digest = hashlib.sha256(tail).hexdigest()
            kept = path.with_name(f"{path.name}.torn-{len(self.entries)}-{digest[:12]}")
            self._write_file(kept, tail)
            entry = self._entry(
                "audit_recovered", "audit", "system",
                {"kept_in": kept.name, "bytes": len(tail), "sha256": digest},
            )
            good += self._line(entry)
            self.entries.append(entry)
        if good != raw:
            # The repair and its audit entry become visible together, or not at all.
            fresh = path.with_name(path.name + ".tmp")
            self._write_file(fresh, good)
            os.replace(fresh, path)
            sync_folder(path.parent)
            self._size = len(good)

    @staticmethod
    def _write_file(path: Path, data: bytes) -> None:
        with path.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        sync_folder(path.parent)

    @property
    def unhandled_recovery(self) -> dict[str, Any] | None:
        """The latest repair that no broker has answered with a kill yet."""
        for entry in reversed(self.entries):
            if entry["action"] == "audit_recovery_handled":
                return None
            if entry["action"] == "audit_recovered":
                return entry
        return None

    @staticmethod
    def _line(entry: dict[str, Any]) -> bytes:
        return (json.dumps(entry) + "\n").encode()

    def _entry(
        self, action: str, entity: str, actor: str, detail: dict[str, Any], **extra: Any
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "seq": len(self.entries),
            "time": utc_now().isoformat(),
            "actor": actor,
            "action": action,
            "entity": entity,
            "detail": json.loads(json.dumps(detail, default=str)),
            "prev": self.entries[-1]["hash"] if self.entries else "0" * 64,
            **extra,
        }
        entry["hash"] = self._hash(entry)
        return entry

    def _append(self, entry: dict[str, Any]) -> None:
        """Write the whole line or put the file back to its last good length."""
        if self._path:
            line = self._line(entry)
            with self._path.open("ab", buffering=0) as handle:
                if self._dirty:
                    handle.truncate(self._size)
                    self._dirty = False
                try:
                    if handle.write(line) != len(line):
                        raise OSError("audit entry was only partly written")
                    os.fsync(handle.fileno())
                except Exception:
                    self._dirty = True
                    handle.truncate(self._size)
                    os.fsync(handle.fileno())
                    self._dirty = False
                    raise
            self._size += len(line)
        self.entries.append(entry)

    @staticmethod
    def _hash(entry: dict[str, Any]) -> str:
        body = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    def record(self, action: str, entity: str, actor: str = "system", **detail: Any) -> None:
        with self._lock:
            self._append(self._entry(action, entity, actor, detail))

    def verify(self) -> bool:
        prev = "0" * 64
        for i, e in enumerate(self.entries):
            if e["seq"] != i or e["prev"] != prev or e["hash"] != self._hash(e):
                return False
            prev = e["hash"]
        return True

    def record_once(
        self, event_id: str, action: str, entity: str, actor: str = "system",
        **detail: Any,
    ) -> bool:
        """Append an outbox event once, even if a worker crashes before acknowledgement."""
        if not event_id.strip():
            raise ValueError("audit event_id is required")
        with self._lock:
            if any(entry.get("event_id") == event_id for entry in self.entries):
                return False
            self._append(self._entry(action, entity, actor, detail, event_id=event_id))
            return True
