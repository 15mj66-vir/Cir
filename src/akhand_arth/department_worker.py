"""Continuously poll the durable department queue and run advisory tasks.

This is a single-process worker for the SQLite ledger, not a distributed broker.
"""

from __future__ import annotations

import logging
import os
import signal
from threading import Event
from typing import NoReturn

from .agents import initial_cohort
from .department_router import DepartmentRouter
from .department_runtime import CORE_RESEARCH_OUTPUT_SCOPE, load_department_output_runtime
from .department_task_store import SqliteDepartmentTaskStore
from .orchestration import AdvisoryOrchestrator

logger = logging.getLogger(__name__)


class DepartmentTaskWorker:
    """Gracefully stoppable polling worker with bounded retry and lease settings."""

    def __init__(
        self,
        store: SqliteDepartmentTaskStore,
        router: DepartmentRouter,
        *,
        poll_seconds: float = 1.0,
        lease_seconds: int = 30,
        max_attempts: int = 3,
        worker_id: str = "department-worker",
    ) -> None:
        if not 0.05 <= poll_seconds <= 60:
            raise ValueError("poll_seconds must be between 0.05 and 60")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600")
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        self.store = store
        self.router = router
        self.poll_seconds = poll_seconds
        self.lease_seconds = lease_seconds
        if not worker_id.strip():
            raise ValueError("worker_id must be non-empty")
        self.worker_id = worker_id
        self.max_attempts = max_attempts
        self.completed = 0
        self.failed = 0
        self.idle_polls = 0
        self.last_error: str | None = None

    def run_once(self) -> bool:
        """Attempt one queue item; return False only when the queue is idle."""
        try:
            self.store.record_worker_heartbeat(
                self.worker_id,
                self.router.registered_department_ids,
                status="running",
                now=self.router.current_time(),
            )
            result = self.router.dispatch_next(
                self.store,
                lease_seconds=self.lease_seconds,
                max_attempts=self.max_attempts,
                worker_id=self.worker_id,
            )
        except Exception as exc:
            self.failed += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                self.store.record_worker_heartbeat(
                    self.worker_id,
                    self.router.registered_department_ids,
                    status="degraded",
                    last_error=self.last_error,
                    now=self.router.current_time(),
                )
            except Exception:
                logger.exception("Could not persist degraded worker heartbeat")
            logger.exception("Department task attempt failed")
            return True

        if result is None:
            self.idle_polls += 1
            return False

        self.completed += 1
        self.last_error = None
        logger.info(
            "Department task completed: department=%s task_id=%s correlation_id=%s",
            result.department_id,
            result.task_id,
            result.correlation_id,
        )
        return True

    def run_forever(self, stop_event: Event | None = None) -> None:
        """Poll until stopped; finish an in-flight dispatch before returning."""
        stopping = stop_event if stop_event is not None else Event()
        logger.info(
            "Department worker started: poll=%.2fs lease=%ss max_attempts=%s",
            self.poll_seconds,
            self.lease_seconds,
            self.max_attempts,
        )
        while not stopping.is_set():
            self.run_once()
            if stopping.wait(self.poll_seconds):
                break
        try:
            self.store.record_worker_heartbeat(
                self.worker_id,
                self.router.registered_department_ids,
                status="stopped",
                now=self.router.current_time(),
                last_error=self.last_error,
            )
        except Exception:
            logger.exception("Could not persist worker shutdown heartbeat")
        logger.info(
            "Department worker stopped: completed=%s failed=%s idle_polls=%s",
            self.completed,
            self.failed,
            self.idle_polls,
        )


def _positive_int_env(name: str, default: int, maximum: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}")
    return value


def main() -> NoReturn:
    """Run the standalone worker against the API's shared data directory."""
    logging.basicConfig(
        level=os.environ.get("AKHAND_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    folder = os.environ.get("AKHAND_DATA_DIR")
    if not folder:
        raise ValueError("AKHAND_DATA_DIR is required")
    poll_seconds = float(os.environ.get("AKHAND_WORKER_POLL_SECONDS", "1"))
    lease_seconds = _positive_int_env("AKHAND_WORKER_LEASE_SECONDS", 30, 3600)
    max_attempts = _positive_int_env("AKHAND_WORKER_MAX_ATTEMPTS", 3, 20)

    store = SqliteDepartmentTaskStore(os.path.join(folder, "department_tasks.db"))
    output_adapter, output_credential = load_department_output_runtime(folder)
    router = DepartmentRouter(
        {"core-research": AdvisoryOrchestrator(initial_cohort())},
        output_adapter=output_adapter,
        output_credential=output_credential,
        output_scopes={"core-research": CORE_RESEARCH_OUTPUT_SCOPE},
    )
    stop_event = Event()

    def request_stop(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; stopping after current task", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        worker = DepartmentTaskWorker(
            store,
            router,
            poll_seconds=poll_seconds,
            lease_seconds=lease_seconds,
            max_attempts=max_attempts,
        )
        worker.run_forever(stop_event)
    finally:
        store.close()
    raise SystemExit(0)


if __name__ == "__main__":
    main()
