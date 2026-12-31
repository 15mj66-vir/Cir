"""Append-only, hash-chained audit log. Tampering is detectable, not impossible."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import stat
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - exercised on Windows
    fcntl = None
    import msvcrt

from .contracts import utc_now


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self.entries: list[dict[str, Any]] = []
        self._event_entries: dict[str, dict[str, Any]] = {}
        self._write_failed = False
        self._file_observed = False
        if self._path:
            with self._process_lock():
                self._reload_locked()

    @contextmanager
    def _process_lock(self) -> Iterator[None]:
        """Serialize file-backed writers across processes using a sidecar lock."""
        if self._path is None:
            yield
            return
        lock_path = self._path.with_name(self._path.name + ".lock")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(lock_path, flags, 0o600)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            os.close(descriptor)
            raise RuntimeError("audit lock path must be a regular file")
        if os.name == "posix" and stat.S_IMODE(metadata.st_mode) & 0o077:
            os.close(descriptor)
            raise PermissionError("audit lock file must be owner-only")
        with os.fdopen(descriptor, "r+b") as handle:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            else:  # pragma: no cover - Windows
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                else:  # pragma: no cover - Windows
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    @staticmethod
    def _hash(entry: dict[str, Any]) -> str:
        body = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    def _reload_locked(self) -> None:
        """Refresh the in-memory index while holding the inter-process lock."""
        if self._path is None:
            # In-memory logs are already authoritative in this instance. Clearing
            # them here would defeat record_once idempotency and reset hash order.
            return
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(self._path, flags)
        except FileNotFoundError as exc:
            # A file that disappears after this instance has observed entries is
            # an integrity failure, not a fresh empty log. Never recreate it and
            # silently reset the audit sequence after external deletion.
            if self._file_observed or self.entries or self._event_entries:
                self._write_failed = True
                raise ValueError(
                    "audit log disappeared after initialization; reopen and verify"
                ) from exc
            self.entries = []
            self._event_entries = {}
            return
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise ValueError("audit log path must be a regular file") from exc
            raise
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError("audit log path must be a regular file")
            with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
                descriptor = -1
                lines = handle.read().splitlines()
            self._file_observed = True
        finally:
            if descriptor >= 0:
                os.close(descriptor)
        entries = [json.loads(line) for line in lines]
        previous = self.entries
        self.entries = entries
        if not self.verify():
            self.entries = previous
            raise ValueError("audit log is corrupted or was modified")
        self._event_entries = {
            entry["event_id"]: entry
            for entry in entries
            if isinstance(entry.get("event_id"), str)
        }

    def record(self, action: str, entity: str, actor: str = "system", **detail: Any) -> None:
        with self._lock, self._process_lock():
            self._ensure_writable()
            self._reload_locked()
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
            self._append_locked(entry)
            self.entries.append(entry)

    def _append_locked(self, entry: dict[str, Any]) -> None:
        if self._path:
            descriptor = -1
            try:
                flags = (
                    os.O_WRONLY
                    | os.O_APPEND
                    | os.O_CREAT
                    | getattr(os, "O_NOFOLLOW", 0)
                )
                descriptor = os.open(self._path, flags, 0o600)
                metadata = os.fstat(descriptor)
                if not stat.S_ISREG(metadata.st_mode):
                    raise ValueError("audit log path must be a regular file")
                with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
                    descriptor = -1
                    handle.write(json.dumps(entry) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                self._file_observed = True
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    self._write_failed = True
                    raise ValueError("audit log path must be a regular file") from exc
                self._write_failed = True
                raise
            except BaseException:
                self._write_failed = True
                raise
            finally:
                if descriptor >= 0:
                    os.close(descriptor)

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
        with self._lock, self._process_lock():
            self._ensure_writable()
            self._reload_locked()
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
            self._append_locked(entry)
            self.entries.append(entry)
            self._event_entries[event_id] = entry
            return True

    def verify(self) -> bool:
        prev = "0" * 64
        seen_event_ids: set[str] = set()
        for i, entry in enumerate(self.entries):
            if (
                entry["seq"] != i
                or entry["prev"] != prev
                or entry["hash"] != self._hash(entry)
            ):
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
