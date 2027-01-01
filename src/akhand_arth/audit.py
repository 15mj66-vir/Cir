"""Append-only, hash-chained audit log. Tampering is detectable, not impossible."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

from .contracts import utc_now


def _reject_non_finite_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant in audit record: {value}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key in audit record: {key}")
        result[key] = value
    return result


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self.entries: list[dict[str, Any]] = []
        if self._path and self._path.exists():
            try:
                lines = self._path.read_text(encoding="utf-8").splitlines()
                self.entries = [
                    json.loads(
                        line,
                        parse_constant=_reject_non_finite_constant,
                        object_pairs_hook=_reject_duplicate_keys,
                    )
                    for line in lines
                ]
            except (
                UnicodeDecodeError,
                json.JSONDecodeError,
                RecursionError,
                ValueError,
            ) as exc:
                raise ValueError("audit log is corrupted or was modified") from exc
            if not self.verify():
                raise ValueError("audit log is corrupted or was modified")

    @staticmethod
    def _hash(entry: dict[str, Any]) -> str:
        body = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(
            json.dumps(body, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()

    def record(self, action: str, entity: str, actor: str = "system", **detail: Any) -> None:
        with self._lock:
            entry: dict[str, Any] = {
                "seq": len(self.entries),
                "time": utc_now().isoformat(),
                "actor": actor,
                "action": action,
                "entity": entity,
                "detail": json.loads(json.dumps(detail, default=str, allow_nan=False)),
                "prev": self.entries[-1]["hash"] if self.entries else "0" * 64,
            }
            entry["hash"] = self._hash(entry)
            if self._path:
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry, allow_nan=False) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            self.entries.append(entry)

    def verify(self) -> bool:
        prev = "0" * 64
        seen_event_ids: set[str] = set()
        required = {"seq", "time", "actor", "action", "entity", "detail", "prev", "hash"}
        for i, entry in enumerate(self.entries):
            if not isinstance(entry, dict) or not required.issubset(entry):
                return False
            if type(entry["seq"]) is not int:
                return False
            if any(
                not isinstance(entry[key], str)
                for key in ("time", "actor", "action", "entity", "prev", "hash")
            ):
                return False
            if not isinstance(entry["detail"], dict):
                return False
            try:
                calculated_hash = self._hash(entry)
            except (TypeError, ValueError, RecursionError):
                return False
            if entry["seq"] != i or entry["prev"] != prev or entry["hash"] != calculated_hash:
                return False
            if "event_id" in entry:
                event_id = entry["event_id"]
                if (
                    not isinstance(event_id, str)
                    or not event_id.strip()
                    or event_id in seen_event_ids
                ):
                    return False
                seen_event_ids.add(event_id)
            prev = entry["hash"]
        return True
