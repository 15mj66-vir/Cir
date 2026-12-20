"""Bounded in-memory task queue with leases and retry-safe acknowledgements.

This is a single-process foundation for department workers, not a durable queue.
Use a transactional database or external broker before multi-process deployment.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
from dataclasses import dataclass
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any


class TaskStatus(StrEnum):
    QUEUED = "queued"
    LEASED = "leased"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"


TERMINAL = {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.EXPIRED}


class QueueCapacityError(RuntimeError):
    """The bounded queue has no evictable terminal record."""


class LeaseError(RuntimeError):
    """A lease is missing, expired, or belongs to another worker."""


@dataclass(frozen=True)
class TaskLease:
    task_id: str
    worker_id: str
    lease_token: str
    payload: dict[str, Any]
    attempt: int
    lease_until: datetime
    expires_at: datetime


@dataclass(frozen=True)
class TaskSnapshot:
    task_id: str
    status: TaskStatus
    attempts: int
    created_at: datetime
    expires_at: datetime
    worker_id: str | None
    lease_until: datetime | None
    last_error: str | None


@dataclass
class _TaskRecord:
    task_id: str
    fingerprint: str
    payload: dict[str, Any]
    status: TaskStatus
    created_at: datetime
    expires_at: datetime
    attempts: int = 0
    worker_id: str | None = None
    lease_token: str | None = None
    lease_until: datetime | None = None
    last_error: str | None = None


class InMemoryTaskQueue:
    """Thread-safe, bounded task queue with expiring worker leases.

    Duplicate task IDs are idempotent only when their payloads match. A worker
    must present the exact lease token to heartbeat, acknowledge, or reject a
    task. Expired leases are re-queued until max_attempts is reached.
    """

    def __init__(
        self,
        *,
        max_tasks: int = 10_000,
        max_attempts: int = 3,
        clock: Callable[[], datetime],
        token_factory: Callable[[], str] = lambda: secrets.token_urlsafe(24),
    ) -> None:
        if max_tasks < 1:
            raise ValueError("max_tasks must be positive")
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self._max_tasks = max_tasks
        self._max_attempts = max_attempts
        self._clock = clock
        self._token_factory = token_factory
        self._lock = threading.RLock()
        self._records: dict[str, _TaskRecord] = {}

    @staticmethod
    def _fingerprint(payload: dict[str, Any]) -> str:
        try:
            body = json.dumps(
                payload, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("task payload must be finite JSON data") from exc
        return hashlib.sha256(body.encode("utf-8")).hexdigest()

    @staticmethod
    def _aware(value: datetime, field: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field} must be timezone-aware")

    def _make_room(self) -> None:
        while len(self._records) >= self._max_tasks:
            evictable = next(
                (task_id for task_id, record in self._records.items()
                 if record.status in TERMINAL),
                None,
            )
            if evictable is None:
                raise QueueCapacityError("task queue capacity exhausted by active tasks")
            del self._records[evictable]

    def _sweep(self, now: datetime) -> None:
        for record in self._records.values():
            if record.status in TERMINAL:
                continue
            if record.expires_at <= now:
                record.status = TaskStatus.EXPIRED
                record.worker_id = None
                record.lease_token = None
                record.lease_until = None
                record.last_error = "task deadline expired"
            elif record.status is TaskStatus.LEASED and record.lease_until <= now:
                record.worker_id = None
                record.lease_token = None
                record.lease_until = None
                if record.attempts >= self._max_attempts:
                    record.status = TaskStatus.FAILED
                    record.last_error = "worker lease expired; retry limit reached"
                else:
                    record.status = TaskStatus.QUEUED
                    record.last_error = "worker lease expired; task re-queued"

    def enqueue(
        self, task_id: str, payload: dict[str, Any], expires_at: datetime
    ) -> bool:
        if not task_id or len(task_id) > 128:
            raise ValueError("task_id must contain 1 to 128 characters")
        if not isinstance(payload, dict):
            raise ValueError("task payload must be an object")
        self._aware(expires_at, "expires_at")
        now = self._clock()
        if expires_at <= now:
            raise ValueError("task deadline must be in the future")
        fingerprint = self._fingerprint(payload)
        with self._lock:
            self._sweep(now)
            previous = self._records.get(task_id)
            if previous is not None:
                if previous.fingerprint != fingerprint:
                    raise ValueError("task ID reused with different payload")
                return False
            self._make_room()
            self._records[task_id] = _TaskRecord(
                task_id=task_id,
                fingerprint=fingerprint,
                payload=json.loads(json.dumps(payload, allow_nan=False)),
                status=TaskStatus.QUEUED,
                created_at=now,
                expires_at=expires_at,
            )
            return True

    def claim(self, worker_id: str, lease_seconds: float = 30.0) -> TaskLease | None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = self._clock()
        with self._lock:
            self._sweep(now)
            record = next(
                (item for item in self._records.values()
                 if item.status is TaskStatus.QUEUED),
                None,
            )
            if record is None:
                return None
            lease_until = min(now + timedelta(seconds=lease_seconds), record.expires_at)
            record.status = TaskStatus.LEASED
            record.attempts += 1
            record.worker_id = worker_id
            record.lease_token = self._token_factory()
            record.lease_until = lease_until
            return TaskLease(
                task_id=record.task_id,
                worker_id=worker_id,
                lease_token=record.lease_token,
                payload=json.loads(json.dumps(record.payload)),
                attempt=record.attempts,
                lease_until=lease_until,
                expires_at=record.expires_at,
            )

    def _leased(self, task_id: str, worker_id: str, lease_token: str) -> _TaskRecord:
        now = self._clock()
        self._sweep(now)
        record = self._records.get(task_id)
        if (
            record is None
            or record.status is not TaskStatus.LEASED
            or record.worker_id != worker_id
            or record.lease_token != lease_token
            or record.lease_until is None
            or record.lease_until <= now
        ):
            raise LeaseError("lease is invalid, expired, or owned by another worker")
        return record

    def heartbeat(
        self, lease: TaskLease, lease_seconds: float = 30.0
    ) -> datetime:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = self._clock()
        with self._lock:
            record = self._leased(lease.task_id, lease.worker_id, lease.lease_token)
            record.lease_until = min(
                now + timedelta(seconds=lease_seconds), record.expires_at
            )
            return record.lease_until

    def acknowledge(self, lease: TaskLease) -> None:
        with self._lock:
            record = self._leased(lease.task_id, lease.worker_id, lease.lease_token)
            record.status = TaskStatus.SUCCEEDED
            record.worker_id = None
            record.lease_token = None
            record.lease_until = None
            record.last_error = None

    def reject(self, lease: TaskLease, reason: str, *, retryable: bool = True) -> None:
        if not reason:
            raise ValueError("a rejection reason is required")
        with self._lock:
            record = self._leased(lease.task_id, lease.worker_id, lease.lease_token)
            record.worker_id = None
            record.lease_token = None
            record.lease_until = None
            record.last_error = reason[:500]
            record.status = (
                TaskStatus.QUEUED
                if retryable and record.attempts < self._max_attempts
                else TaskStatus.FAILED
            )

    def get(self, task_id: str) -> TaskSnapshot | None:
        now = self._clock()
        with self._lock:
            self._sweep(now)
            record = self._records.get(task_id)
            if record is None:
                return None
            return TaskSnapshot(
                task_id=record.task_id,
                status=record.status,
                attempts=record.attempts,
                created_at=record.created_at,
                expires_at=record.expires_at,
                worker_id=record.worker_id,
                lease_until=record.lease_until,
                last_error=record.last_error,
            )

    def counts(self) -> dict[str, int]:
        now = self._clock()
        with self._lock:
            self._sweep(now)
            return {
                status.value: sum(r.status is status for r in self._records.values())
                for status in TaskStatus
            }
