"""Department-scoped worker authentication and permission checks.

Credentials are supplied by the host application (for example, from a secret
manager). This module never persists or logs bearer tokens.
"""

from __future__ import annotations

import hmac
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class DepartmentPermission(StrEnum):
    ENQUEUE = "enqueue"
    CLAIM = "claim"
    READ = "read"
    ACKNOWLEDGE = "acknowledge"
    REJECT = "reject"


@dataclass(frozen=True)
class DepartmentWorkerCredential:
    worker_id: str
    token: str
    departments: frozenset[str]
    permissions: frozenset[DepartmentPermission]

    def __post_init__(self) -> None:
        if not self.worker_id or len(self.worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if len(self.token) < 32:
            raise ValueError("worker token must contain at least 32 characters")
        if not self.departments or any(not d or len(d) > 80 for d in self.departments):
            raise ValueError("at least one valid department scope is required")
        if not self.permissions:
            raise ValueError("at least one permission is required")


@dataclass(frozen=True)
class DepartmentPrincipal:
    worker_id: str
    department_id: str
    permissions: frozenset[DepartmentPermission]


class DepartmentAuthorizationError(PermissionError):
    """Credential is invalid or lacks the requested department permission."""


class DepartmentAuthorizer:
    """Authenticate bearer tokens and enforce department + action scopes."""

    def __init__(self, credentials: Iterable[DepartmentWorkerCredential]) -> None:
        self._credentials = tuple(credentials)
        if not self._credentials:
            raise ValueError("at least one department worker credential is required")
        ids = [item.worker_id for item in self._credentials]
        if len(ids) != len(set(ids)):
            raise ValueError("worker_id values must be unique")
        for index, item in enumerate(self._credentials):
            if any(
                hmac.compare_digest(item.token.encode(), other.token.encode())
                for other in self._credentials[index + 1 :]
            ):
                raise ValueError("worker tokens must be unique")

    def authorize(
        self,
        token: str,
        department_id: str,
        permission: DepartmentPermission,
    ) -> DepartmentPrincipal:
        if not token or not department_id:
            raise DepartmentAuthorizationError("invalid worker credentials or scope")
        matched = next(
            (
                credential
                for credential in self._credentials
                if hmac.compare_digest(credential.token.encode(), token.encode())
            ),
            None,
        )
        if matched is None:
            raise DepartmentAuthorizationError("invalid worker credentials or scope")
        if department_id not in matched.departments or permission not in matched.permissions:
            raise DepartmentAuthorizationError("invalid worker credentials or scope")
        return DepartmentPrincipal(
            worker_id=matched.worker_id,
            department_id=department_id,
            permissions=matched.permissions,
        )
