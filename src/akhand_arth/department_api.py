"""Authenticated HTTP endpoints for department task hand-off.

The router is opt-in: the host must inject a configured authorizer and queue.
It never starts workers or invokes trading execution.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field

from .contracts import Contract, DepartmentTaskEnvelope
from .department_auth import (
    DepartmentAuthorizationError,
    DepartmentAuthorizer,
    DepartmentPermission,
)
from .sqlite_task_queue import SQLiteTaskQueue
from .task_queue import LeaseError, QueueCapacityError, TaskLease


class LeaseActionIn(Contract):
    task_id: str = Field(min_length=1, max_length=128)
    lease_token: str = Field(min_length=16, max_length=128)
    payload: dict
    attempt: int = Field(ge=1)
    lease_until: datetime
    expires_at: datetime


class RejectIn(LeaseActionIn):
    reason: str = Field(min_length=1, max_length=500)
    retryable: bool = True


class ClaimIn(Contract):
    lease_seconds: float = Field(default=30, gt=0, le=300)


def create_department_router(
    queue: SQLiteTaskQueue, authorizer: DepartmentAuthorizer
) -> APIRouter:
    """Create an opt-in router; department identity is bound to the bearer token."""
    router = APIRouter(prefix="/v1/departments", tags=["department-tasks"])
    bearer = HTTPBearer(auto_error=False)

    def principal(
        department_id: str,
        permission: DepartmentPermission,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ):
        if sent is None:
            raise HTTPException(401, "missing or invalid worker credentials")
        try:
            return authorizer.authorize(sent.credentials, department_id, permission)
        except DepartmentAuthorizationError as exc:
            raise HTTPException(403, "worker is not authorized for this department action") from exc

    @router.post("/{department_id}/tasks", status_code=202)
    def enqueue(
        department_id: str,
        body: DepartmentTaskEnvelope,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict[str, object]:
        worker = principal(department_id, DepartmentPermission.ENQUEUE, sent)
        if body.department_id != worker.department_id:
            raise HTTPException(403, "task department does not match authenticated scope")
        try:
            created = queue.enqueue(body)
        except QueueCapacityError as exc:
            raise HTTPException(503, "department task queue is at capacity") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"accepted": True, "created": created, "task_id": body.task_id}

    @router.post("/{department_id}/claim")
    def claim(
        department_id: str,
        body: ClaimIn,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict[str, object] | None:
        worker = principal(department_id, DepartmentPermission.CLAIM, sent)
        lease = queue.claim(
            worker.worker_id, body.lease_seconds, department_id=worker.department_id
        )
        if lease is None:
            return None
        return {
            "task_id": lease.task_id,
            "lease_token": lease.lease_token,
            "payload": lease.payload,
            "attempt": lease.attempt,
            "lease_until": lease.lease_until,
            "expires_at": lease.expires_at,
        }

    @router.get("/{department_id}/tasks/{task_id}")
    def read(
        department_id: str,
        task_id: str,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict[str, object]:
        worker = principal(department_id, DepartmentPermission.READ, sent)
        snapshot = queue.get(task_id, department_id=worker.department_id)
        if snapshot is None:
            raise HTTPException(404, "task not found")
        return {
            "task_id": snapshot.task_id,
            "status": snapshot.status.value,
            "attempts": snapshot.attempts,
            "created_at": snapshot.created_at,
            "expires_at": snapshot.expires_at,
            "worker_id": snapshot.worker_id,
            "lease_until": snapshot.lease_until,
            "last_error": snapshot.last_error,
        }

    def make_lease(worker_id: str, body: LeaseActionIn) -> TaskLease:
        return TaskLease(
            task_id=body.task_id,
            worker_id=worker_id,
            lease_token=body.lease_token,
            payload=body.payload,
            attempt=body.attempt,
            lease_until=body.lease_until,
            expires_at=body.expires_at,
        )

    @router.post("/{department_id}/acknowledge")
    def acknowledge(
        department_id: str,
        body: LeaseActionIn,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict[str, Literal[True]]:
        worker = principal(department_id, DepartmentPermission.ACKNOWLEDGE, sent)
        if queue.get(body.task_id, department_id=worker.department_id) is None:
            raise HTTPException(404, "task not found")
        try:
            queue.acknowledge(make_lease(worker.worker_id, body))
        except LeaseError as exc:
            raise HTTPException(409, "lease is invalid or expired") from exc
        return {"acknowledged": True}

    @router.post("/{department_id}/reject")
    def reject(
        department_id: str,
        body: RejectIn,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> dict[str, Literal[True]]:
        worker = principal(department_id, DepartmentPermission.REJECT, sent)
        if queue.get(body.task_id, department_id=worker.department_id) is None:
            raise HTTPException(404, "task not found")
        try:
            queue.reject(
                make_lease(worker.worker_id, body), body.reason, retryable=body.retryable
            )
        except LeaseError as exc:
            raise HTTPException(409, "lease is invalid or expired") from exc
        return {"rejected": True}

    return router
