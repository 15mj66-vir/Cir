"""Trusted runtime bootstrap for lease-bound department output publication.

Secrets and short-lived workload credentials are supplied by the deployment
environment. This module never creates production signing keys or self-issues
workload credentials.
"""

from __future__ import annotations

import os
from pathlib import Path

from .department_credentials import (
    SqliteCredentialRevocationStore,
    WorkloadCredentialManager,
)
from .department_identity import default_department_access_controller
from .department_output_access import ScopedDepartmentOutputAdapter
from .department_registry import DEFAULT_DEPARTMENT_REGISTRY

CORE_RESEARCH_OUTPUT_SCOPE = "cross-review.advisory"
CORE_RESEARCH_PRINCIPAL = "department-data-core-research"


def load_department_output_runtime(
    data_dir: str | Path,
) -> tuple[ScopedDepartmentOutputAdapter, str]:
    """Load verifier key and externally issued core-research credential.

    Required environment variables:
      AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID
      AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX (at least 64 hex characters)
      AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL (short-lived signed credential)
    """
    key_id = os.environ.get("AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID", "").strip()
    key_hex = os.environ.get("AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX", "").strip()
    token = os.environ.get("AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL", "").strip()
    if not key_id or not key_hex or not token:
        raise RuntimeError(
            "department output security is not configured: provide key ID, "
            "key hex, and externally issued workload credential"
        )
    try:
        secret = bytes.fromhex(key_hex)
    except ValueError as exc:
        raise RuntimeError("department credential key must be hexadecimal") from exc
    if len(secret) < 32:
        raise RuntimeError("department credential key must contain at least 32 bytes")

    revocations = SqliteCredentialRevocationStore(
        Path(data_dir) / "department_credential_revocations.db"
    )
    manager = WorkloadCredentialManager(
        {key_id: secret},
        key_id,
        revoked_ids=revocations,
    )
    identity = manager.authenticate(token)
    if identity.principal_id != CORE_RESEARCH_PRINCIPAL:
        revocations.close()
        raise RuntimeError("runtime credential is not assigned to core-research output")
    adapter = ScopedDepartmentOutputAdapter(
        default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY),
        manager,
        sink=None,
    )
    return adapter, token
