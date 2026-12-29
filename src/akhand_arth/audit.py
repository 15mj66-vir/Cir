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
        self._event_entries: dict[str, dict[str, Any]] = {}
        self._write_failed = False
        if self._path and self._path.exists():
            lines = self._path.read_text(encoding="utf-8").splitlines()
            self.entries = [json.loads(line) for line in lines]
            if not self.verify():
                raise ValueError("audit log is corrupted or was modified")
            self._event_entries = {
                entry["event_id"]: entry
                for entry in self.entries
                if isinstance(entry.get("event_id"), str)
            }

    @staticmethod
    def _hash(entry: dict[str, Any]) -> str:
        body = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    def record(self, action: str, entity: str, actor: str = "system", **detail: Any) -> None:
        with self._lock:
            self._ensure_writable()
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
                try:
                    with self._path.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(entry) + "\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                except BaseException:
                    self._write_failed = True
                    raise
            self.entries.append(entry)

    def _ensure_writable(self) -> None:
        if self._write_failed:
            raise RuntimeError(
                "audit log write state is uncertain; reopen and verify before appending"
            )

    def record_once(
        self, event_id: str, action: str, entity: str, actor: str = "system", **detail: Any
    ) -> bool:
        """Append once and bind an event ID to exactly one immutable payload."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("audit event_id must be a non-empty string")
        normalized_detail = json.loads(json.dumps(detail, default=str))
        with self._lock:
            self._ensure_writable()
            if event_id in self._event_entries:
                existing = self._event_entries[event_id]
                if (
                    existing.get("action") != action
                    or existing.get("entity") != entity
                    or existing.get("actor", "system") != actor
                    or existing.get("detail", {}) != normalized_detail
                ):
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
                "event_id": event_id,
                "detail": normalized_detail,
                "prev": self.entries[-1]["hash"] if self.entries else "0" * 64,
            }
            entry["hash"] = self._hash(entry)
            if self._path:
                try:
                    with self._path.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(entry) + "\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                except BaseException:
                    self._write_failed = True
                    raise
            self.entries.append(entry)
            self._event_entries[event_id] = entry
            return True

    def verify(self) -> bool:
        prev = "0" * 64
        seen_event_ids: set[str] = set()
        for i, e in enumerate(self.entries):
            if e["seq"] != i or e["prev"] != prev or e["hash"] != self._hash(e):
                return False
            if "event_id" in e:
                event_id = e["event_id"]
                if (
                    not isinstance(event_id, str)
                    or not event_id.strip()
                    or event_id in seen_event_ids
                ):
                    return False
                seen_event_ids.add(event_id)
            prev = e["hash"]
        return True
