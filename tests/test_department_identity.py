import pytest

from akhand_arth.department_identity import (
    DepartmentAccessController,
    DepartmentPrincipal,
    default_department_access_controller,
)
from akhand_arth.department_registry import (
    DEFAULT_DEPARTMENT_REGISTRY,
    TASK_DISPATCH,
    TASK_READ,
    TASK_SUBMIT,
    DepartmentRegistry,
)


def test_default_workload_identities_are_separated_by_least_privilege():
    access = default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY)
    access.authorize("department-api", "core-research", TASK_SUBMIT)
    access.authorize("department-api", "core-research", TASK_READ)
    access.authorize("department-worker", "core-research", TASK_DISPATCH)
    access.authorize("department-auditor", "core-research", TASK_READ)

    with pytest.raises(PermissionError, match="lacks scope"):
        access.authorize("department-api", "core-research", TASK_DISPATCH)
    with pytest.raises(PermissionError, match="lacks scope"):
        access.authorize("department-worker", "core-research", TASK_SUBMIT)


def test_principal_cannot_access_another_department():
    registry = DepartmentRegistry(
        enabled_departments=frozenset({"core-research", "market-intelligence"})
    )
    access = DepartmentAccessController(
        registry,
        (
            DepartmentPrincipal(
                principal_id="research-worker",
                department_ids=frozenset({"core-research"}),
                scopes=frozenset({TASK_DISPATCH}),
            ),
        ),
    )
    with pytest.raises(PermissionError, match="not assigned"):
        access.authorize("research-worker", "market-intelligence", TASK_DISPATCH)


def test_inactive_and_unknown_principals_are_denied():
    access = DepartmentAccessController(
        DEFAULT_DEPARTMENT_REGISTRY,
        (
            DepartmentPrincipal(
                principal_id="disabled-worker",
                department_ids=frozenset({"core-research"}),
                scopes=frozenset({TASK_DISPATCH}),
                active=False,
            ),
        ),
    )
    with pytest.raises(PermissionError, match="inactive"):
        access.authorize("disabled-worker", "core-research", TASK_DISPATCH)
    with pytest.raises(PermissionError, match="unknown"):
        access.authorize("missing", "core-research", TASK_DISPATCH)


def test_principal_cannot_dispatch_to_disabled_department():
    registry = DepartmentRegistry(enabled_departments=frozenset({"core-research"}))
    access = DepartmentAccessController(
        registry,
        (
            DepartmentPrincipal(
                principal_id="options-worker",
                department_ids=frozenset({"options-intelligence"}),
                scopes=frozenset({TASK_DISPATCH}),
            ),
        ),
    )
    with pytest.raises(PermissionError, match="disabled"):
        access.authorize("options-worker", "options-intelligence", TASK_DISPATCH)


def test_principal_manifest_rejects_live_trading_or_control_bypass_scopes():
    with pytest.raises(ValueError, match="forbidden"):
        DepartmentPrincipal(
            principal_id="unsafe",
            department_ids=frozenset({"core-research"}),
            scopes=frozenset({"broker.live.execute"}),
        )


def test_access_controller_rejects_duplicate_principals_and_unknown_departments():
    duplicate = DepartmentPrincipal(
        principal_id="duplicate",
        department_ids=frozenset({"core-research"}),
        scopes=frozenset({TASK_READ}),
    )
    with pytest.raises(ValueError, match="unique"):
        DepartmentAccessController(DEFAULT_DEPARTMENT_REGISTRY, (duplicate, duplicate))
    unknown = DepartmentPrincipal(
        principal_id="unknown-dept",
        department_ids=frozenset({"not-registered"}),
        scopes=frozenset({TASK_READ}),
    )
    with pytest.raises(ValueError, match="unknown departments"):
        DepartmentAccessController(DEFAULT_DEPARTMENT_REGISTRY, (unknown,))



def test_default_data_principals_are_limited_to_declared_department_inputs():
    access = default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY)
    access.authorize_input(
        "department-data-order-flow-microstructure",
        "order-flow-microstructure",
        "market.trade",
    )
    with pytest.raises(PermissionError, match="not declared"):
        access.authorize_input(
            "department-data-order-flow-microstructure",
            "order-flow-microstructure",
            "options.chain",
        )
    with pytest.raises(PermissionError, match="not assigned"):
        access.authorize_input(
            "department-data-order-flow-microstructure",
            "options-intelligence",
            "options.chain",
        )


def test_data_principal_cannot_access_disabled_department():
    registry = DepartmentRegistry(enabled_departments=frozenset({"core-research"}))
    access = DepartmentAccessController(
        registry,
        (
            DepartmentPrincipal(
                principal_id="department-data-options",
                department_ids=frozenset({"options-intelligence"}),
                scopes=frozenset({"data.read:options.chain"}),
            ),
        ),
    )
    with pytest.raises(PermissionError, match="disabled"):
        access.authorize_input(
            "department-data-options", "options-intelligence", "options.chain"
        )



def test_default_data_principals_are_limited_to_declared_department_outputs():
    access = default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY)
    access.authorize_output(
        "department-data-order-flow-microstructure",
        "order-flow-microstructure",
        "microstructure.feature",
    )
    with pytest.raises(PermissionError, match="not declared"):
        access.authorize_output(
            "department-data-order-flow-microstructure",
            "order-flow-microstructure",
            "risk.decision",
        )
    with pytest.raises(PermissionError, match="not assigned"):
        access.authorize_output(
            "department-data-order-flow-microstructure",
            "options-intelligence",
            "options.greeks",
        )
