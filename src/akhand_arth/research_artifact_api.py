"""Department-scoped, read-only HTTP access to immutable research artifacts."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .department_auth import (
    DepartmentAuthorizationError,
    DepartmentAuthorizer,
    DepartmentPermission,
)
from .research_artifacts import ResearchArtifactStore


def create_research_artifact_router(
    store: ResearchArtifactStore,
    authorizer: DepartmentAuthorizer,
) -> APIRouter:
    """Create read-only artifact endpoints protected by department READ permission."""
    router = APIRouter(prefix="/v1/departments", tags=["research-artifacts"])
    bearer = HTTPBearer(auto_error=False)
    worker_credentials = Depends(bearer)

    def principal(
        department_id: str,
        sent: HTTPAuthorizationCredentials | None,
    ):
        if sent is None:
            raise HTTPException(401, "missing or invalid worker credentials")
        try:
            return authorizer.authorize(
                sent.credentials, department_id, DepartmentPermission.READ
            )
        except DepartmentAuthorizationError as exc:
            raise HTTPException(
                403, "worker is not authorized to read this department's artifacts"
            ) from exc

    @router.get("/{department_id}/artifacts/{artifact_id}")
    def read_artifact(
        department_id: str,
        artifact_id: str,
        sent: HTTPAuthorizationCredentials | None = worker_credentials,
    ) -> dict[str, object]:
        worker = principal(department_id, sent)
        artifact = store.get(artifact_id, department_id=worker.department_id)
        if artifact is None:
            raise HTTPException(404, "artifact not found")
        return artifact.model_dump(mode="json")

    @router.get("/{department_id}/correlations/{correlation_id}/artifacts")
    def list_artifacts(
        department_id: str,
        correlation_id: str,
        sent: HTTPAuthorizationCredentials | None = worker_credentials,
    ) -> dict[str, object]:
        worker = principal(department_id, sent)
        artifacts = store.list_correlation(
            correlation_id, department_id=worker.department_id
        )
        return {
            "correlation_id": correlation_id,
            "department_id": worker.department_id,
            "artifacts": [artifact.model_dump(mode="json") for artifact in artifacts],
        }

    return router
