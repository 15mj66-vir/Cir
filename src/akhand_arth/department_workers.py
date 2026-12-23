"""Bounded synchronous runtime for registered department task handlers.

Workers process one claimed task at a time. Delivery is at-least-once: handlers
must be idempotent using the stable task_id before performing side effects.
This runtime does not call brokers, LLMs, or trading execution services.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Event, Lock, Thread
from typing import Any

from .sqlite_task_queue import SQLiteTaskQueue
from .task_queue import LeaseError

TaskHandler = Callable[[str, Mapping[str, Any]], Mapping[str, Any] | None]


@dataclass(frozen=True)
class WorkerResult:
    task_id: str
    state: str
    attempt: int
    output: Mapping[str, Any] | None = None
    error_type: str | None = None


class DepartmentWorker:
    """A single-department worker over the durable SQLite queue."""

    def __init__(
        self,
        queue: SQLiteTaskQueue,
        *,
        worker_id: str,
        department_id: str,
        handler: TaskHandler,
        lease_seconds: float = 30.0,
    ) -> None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if not department_id or len(department_id) > 80:
            raise ValueError("department_id must contain 1 to 80 characters")
        if lease_seconds <= 0 or lease_seconds > 300:
            raise ValueError("lease_seconds must be greater than 0 and at most 300")
        if not callable(handler):
            raise TypeError("handler must be callable")
        self._queue = queue
        self.worker_id = worker_id
        self.department_id = department_id
        self._handler = handler
        self._lease_seconds = lease_seconds
        self._heartbeat_interval = lease_seconds / 3

    def run_once(self) -> WorkerResult | None:
        """Claim and process one task; return None when this department is idle."""
        lease = self._queue.claim(
            self.worker_id, self._lease_seconds, department_id=self.department_id
        )
        if lease is None:
            return None
        heartbeat_stop = Event()
        heartbeat_errors: list[Exception] = []

        def maintain_lease() -> None:
            while not heartbeat_stop.wait(self._heartbeat_interval):
                try:
                    self._queue.heartbeat(lease, self._lease_seconds)
                except Exception as exc:
                    heartbeat_errors.append(exc)
                    heartbeat_stop.set()
                    return

        heartbeat_thread = Thread(
            target=maintain_lease,
            name=f"lease-heartbeat:{self.worker_id}",
            daemon=True,
        )
        heartbeat_thread.start()
        try:
            output = self._handler(lease.task_id, lease.payload)
            if output is not None and not isinstance(output, Mapping):
                raise TypeError("department handler output must be a mapping or None")
            if output is not None:
                # Ensure handler output is JSON-compatible before marking success.
                import json

                json.dumps(dict(output), allow_nan=False)
        except Exception as exc:
            heartbeat_stop.set()
            heartbeat_thread.join(timeout=self._lease_seconds)
            if heartbeat_errors:
                return WorkerResult(
                    task_id=lease.task_id,
                    state="lease_lost",
                    attempt=lease.attempt,
                    error_type=type(heartbeat_errors[0]).__name__,
                )
            try:
                # Deterministic contract/programming failures will not heal on retry.
                # Only unexpected operational exceptions receive another attempt.
                retryable = not isinstance(exc, (ValueError, TypeError, KeyError))
                self._queue.reject(
                    lease,
                    f"handler failed: {type(exc).__name__}",
                    retryable=retryable,
                )
            except LeaseError:
                # A stale worker must never overwrite the new owner's task state.
                return WorkerResult(
                    task_id=lease.task_id,
                    state="lease_lost",
                    attempt=lease.attempt,
                    error_type=type(exc).__name__,
                )
            return WorkerResult(
                task_id=lease.task_id,
                state="rejected",
                attempt=lease.attempt,
                error_type=type(exc).__name__,
            )

        heartbeat_stop.set()
        heartbeat_thread.join(timeout=self._lease_seconds)
        if heartbeat_errors:
            return WorkerResult(
                task_id=lease.task_id,
                state="lease_lost",
                attempt=lease.attempt,
                error_type=type(heartbeat_errors[0]).__name__,
            )
        try:
            self._queue.acknowledge(lease)
        except LeaseError as exc:
            return WorkerResult(
                task_id=lease.task_id,
                state="lease_lost",
                attempt=lease.attempt,
                error_type=type(exc).__name__,
            )
        return WorkerResult(
            task_id=lease.task_id,
            state="succeeded",
            attempt=lease.attempt,
            output=dict(output) if output is not None else None,
        )

    def run_until_idle(self, *, max_tasks: int = 100) -> list[WorkerResult]:
        """Drain at most max_tasks tasks, never an unbounded worker loop."""
        if max_tasks < 1 or max_tasks > 10_000:
            raise ValueError("max_tasks must be between 1 and 10000")
        results: list[WorkerResult] = []
        for _ in range(max_tasks):
            result = self.run_once()
            if result is None:
                break
            results.append(result)
        return results


class DepartmentDispatcher:
    """Dispatch registered handlers to independent, department-scoped workers."""

    def __init__(
        self,
        queue: SQLiteTaskQueue,
        handlers: Mapping[str, TaskHandler],
        *,
        worker_prefix: str = "department-worker",
        lease_seconds: float = 30.0,
    ) -> None:
        if not handlers:
            raise ValueError("at least one department handler is required")
        if any(not key or len(key) > 80 for key in handlers):
            raise ValueError("department handler keys must use valid department_id values")
        self._workers = {
            department_id: DepartmentWorker(
                queue,
                worker_id=f"{worker_prefix}:{department_id}",
                department_id=department_id,
                handler=handler,
                lease_seconds=lease_seconds,
            )
            for department_id, handler in handlers.items()
        }

    def run_department(self, department_id: str, *, max_tasks: int = 100) -> list[WorkerResult]:
        worker = self._workers.get(department_id)
        if worker is None:
            raise KeyError(f"no handler registered for department: {department_id}")
        return worker.run_until_idle(max_tasks=max_tasks)

    def run_cycle(self, *, max_tasks_per_department: int = 100) -> dict[str, list[WorkerResult]]:
        """Run one bounded cycle over each registered department in registry order."""
        return {
            department_id: worker.run_until_idle(max_tasks=max_tasks_per_department)
            for department_id, worker in self._workers.items()
        }

@dataclass
class _SupervisorState:
    state: str = "configured"
    processed: int = 0
    error_type: str | None = None


class DepartmentWorkerSupervisor:
    """Opt-in, in-process supervisor with bounded work and graceful stop.

    Constructing the supervisor does not start threads. Call start() explicitly.
    Each department gets one worker thread and a hard per-start task budget.
    """

    def __init__(
        self,
        queue: SQLiteTaskQueue,
        handlers: Mapping[str, TaskHandler],
        *,
        worker_prefix: str = "supervised-worker",
        lease_seconds: float = 30.0,
        idle_poll_seconds: float = 0.25,
        max_tasks_per_department: int = 1000,
    ) -> None:
        if not handlers:
            raise ValueError("at least one department handler is required")
        if not 0 < idle_poll_seconds <= 5:
            raise ValueError("idle_poll_seconds must be greater than 0 and at most 5")
        if not 1 <= max_tasks_per_department <= 10_000:
            raise ValueError("max_tasks_per_department must be between 1 and 10000")
        if not worker_prefix or len(worker_prefix) > 80:
            raise ValueError("worker_prefix must contain 1 to 80 characters")
        self._workers = {
            department_id: DepartmentWorker(
                queue,
                worker_id=f"{worker_prefix}:{department_id}",
                department_id=department_id,
                handler=handler,
                lease_seconds=lease_seconds,
            )
            for department_id, handler in handlers.items()
        }
        self._idle_poll_seconds = idle_poll_seconds
        self._max_tasks_per_department = max_tasks_per_department
        self._stop_event = Event()
        self._lock = Lock()
        self._states = {
            department_id: _SupervisorState()
            for department_id in self._workers
        }
        self._threads: dict[str, Thread] = {}
        self._started = False

    def start(self) -> None:
        """Start each configured department exactly once."""
        with self._lock:
            if self._started:
                raise RuntimeError("supervisor has already been started")
            self._started = True
            for department_id in self._workers:
                self._states[department_id].state = "starting"
                thread = Thread(
                    target=self._run_department,
                    args=(department_id,),
                    name=f"department-supervisor:{department_id}",
                    daemon=True,
                )
                self._threads[department_id] = thread
                thread.start()

    def _run_department(self, department_id: str) -> None:
        worker = self._workers[department_id]
        with self._lock:
            self._states[department_id].state = "running"
        try:
            while not self._stop_event.is_set():
                with self._lock:
                    processed = self._states[department_id].processed
                if processed >= self._max_tasks_per_department:
                    with self._lock:
                        self._states[department_id].state = "task_limit_reached"
                    return
                result = worker.run_once()
                if result is None:
                    self._stop_event.wait(self._idle_poll_seconds)
                    continue
                with self._lock:
                    self._states[department_id].processed += 1
        except Exception as exc:
            with self._lock:
                self._states[department_id].state = "failed"
                self._states[department_id].error_type = type(exc).__name__
            return
        finally:
            with self._lock:
                if self._states[department_id].state in {"running", "starting", "stopping"}:
                    self._states[department_id].state = "stopped"

    def stop(self, *, timeout_seconds: float = 5.0) -> bool:
        """Request graceful stop and wait up to timeout_seconds for active handlers."""
        if not 0 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 0 and 60")
        self._stop_event.set()
        with self._lock:
            for state in self._states.values():
                if state.state in {"configured", "starting", "running"}:
                    state.state = "stopping" if self._started else "stopped"
            threads = list(self._threads.values())
        for thread in threads:
            thread.join(timeout_seconds)
        with self._lock:
            return all(not thread.is_alive() for thread in threads)

    def snapshot(self) -> dict[str, dict[str, Any]]:
        """Return operational metadata only; never expose task payloads or lease tokens."""
        with self._lock:
            return {
                department_id: {
                    "state": state.state,
                    "processed": state.processed,
                    "error_type": state.error_type,
                }
                for department_id, state in self._states.items()
            }

