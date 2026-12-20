import pytest

from akhand_arth.department_auth import (
    DepartmentAuthorizationError,
    DepartmentAuthorizer,
    DepartmentPermission,
    DepartmentWorkerCredential,
)


def credential(
    worker_id="market-worker",
    token="a" * 40,
    departments=frozenset({"market-intelligence"}),
    permissions=frozenset({DepartmentPermission.CLAIM, DepartmentPermission.READ}),
):
    return DepartmentWorkerCredential(worker_id, token, departments, permissions)


def test_worker_authenticates_only_with_scoped_department_permission():
    authorizer = DepartmentAuthorizer([credential()])
    principal = authorizer.authorize(
        "a" * 40, "market-intelligence", DepartmentPermission.CLAIM
    )
    assert principal.worker_id == "market-worker"
    assert principal.department_id == "market-intelligence"


@pytest.mark.parametrize(
    ("token", "department", "permission"),
    [
        ("wrong" * 8, "market-intelligence", DepartmentPermission.CLAIM),
        ("a" * 40, "quant-research", DepartmentPermission.CLAIM),
        ("a" * 40, "market-intelligence", DepartmentPermission.ACKNOWLEDGE),
    ],
)
def test_invalid_token_department_or_permission_is_denied(token, department, permission):
    authorizer = DepartmentAuthorizer([credential()])
    with pytest.raises(DepartmentAuthorizationError):
        authorizer.authorize(token, department, permission)


def test_worker_can_have_multiple_explicit_department_scopes():
    authorizer = DepartmentAuthorizer(
        [
            credential(
                departments=frozenset({"market-intelligence", "quant-research"}),
                permissions=frozenset({DepartmentPermission.READ}),
            )
        ]
    )
    assert authorizer.authorize(
        "a" * 40, "quant-research", DepartmentPermission.READ
    ).worker_id == "market-worker"


def test_worker_credentials_require_long_tokens_and_nonempty_scopes():
    with pytest.raises(ValueError, match="32 characters"):
        credential(token="short")
    with pytest.raises(ValueError, match="department scope"):
        credential(departments=frozenset())
    with pytest.raises(ValueError, match="permission"):
        credential(permissions=frozenset())


def test_authorizer_rejects_duplicate_worker_ids_and_tokens():
    with pytest.raises(ValueError, match="unique"):
        DepartmentAuthorizer([credential(), credential(worker_id="another-worker")])
    with pytest.raises(ValueError, match="tokens must be unique"):
        DepartmentAuthorizer(
            [credential(), credential(worker_id="another-worker", token="a" * 40)]
        )


def test_authorizer_requires_explicit_credentials():
    with pytest.raises(ValueError, match="at least one"):
        DepartmentAuthorizer([])
