from dataclasses import replace

import pytest

from akhand_arth.department_registry import (
    DEFAULT_DEPARTMENT_REGISTRY,
    TASK_DISPATCH,
    TASK_READ,
    TASK_SUBMIT,
    DepartmentRegistry,
    DepartmentSpec,
)


def test_catalogue_contains_exactly_twenty_unique_departments():
    departments = DEFAULT_DEPARTMENT_REGISTRY.departments
    assert len(departments) == 20
    assert len({item.department_id for item in departments}) == 20
    assert all(item.owner and item.name for item in departments)
    assert all(item.input_scopes and item.output_scopes for item in departments)


def test_all_twenty_departments_are_enabled_for_task_intake():
    assert len(DEFAULT_DEPARTMENT_REGISTRY.enabled_ids) == 20
    assert DEFAULT_DEPARTMENT_REGISTRY.enabled_ids == frozenset(
        item.department_id for item in DEFAULT_DEPARTMENT_REGISTRY.departments
    )
    for department_id in DEFAULT_DEPARTMENT_REGISTRY.enabled_ids:
        DEFAULT_DEPARTMENT_REGISTRY.require_access(department_id, TASK_SUBMIT)


def test_enabled_department_must_have_explicit_permission():
    registry = DepartmentRegistry(enabled_departments=frozenset({"market-intelligence"}))
    registry.require_access("market-intelligence", TASK_DISPATCH)
    with pytest.raises(ValueError, match="lacks permission"):
        registry.require_access("market-intelligence", "broker.live.execute")


def test_unknown_department_is_rejected():
    with pytest.raises(ValueError, match="not registered"):
        DEFAULT_DEPARTMENT_REGISTRY.require_access("unlisted-team", TASK_READ)


@pytest.mark.parametrize(
    "forbidden",
    [
        "broker.order.place",
        "broker.order.modify",
        "broker.order.cancel",
        "broker.live.execute",
        "trade.approve",
        "risk.override",
        "kill_switch.disable",
    ],
)
def test_department_spec_cannot_grant_live_or_control_bypass_permissions(forbidden):
    with pytest.raises(ValueError, match="forbidden"):
        DepartmentSpec(
            department_id="unsafe-team",
            name="Unsafe",
            owner="owner.unsafe",
            input_scopes=("task.envelope",),
            output_scopes=("task.result",),
            dependencies=(),
            permissions=frozenset({forbidden}),
        )


def test_registry_rejects_non_twenty_catalogue_and_unknown_enabled_ids():
    with pytest.raises(ValueError, match="exactly 20"):
        DepartmentRegistry(specs=DEFAULT_DEPARTMENT_REGISTRY.departments[:19])
    with pytest.raises(ValueError, match="unknown departments"):
        DepartmentRegistry(enabled_departments=frozenset({"not-in-catalogue"}))


def test_registry_rejects_unknown_department_dependencies():
    specs = list(DEFAULT_DEPARTMENT_REGISTRY.departments)
    specs[0] = replace(specs[0], dependencies=("missing-department",))
    with pytest.raises(ValueError, match="unknown dependencies"):
        DepartmentRegistry(specs=tuple(specs))


def test_registry_rejects_self_dependency():
    specs = list(DEFAULT_DEPARTMENT_REGISTRY.departments)
    specs[0] = replace(specs[0], dependencies=(specs[0].department_id,))
    with pytest.raises(ValueError, match="depend on itself"):
        DepartmentRegistry(specs=tuple(specs))


def test_registry_rejects_dependency_cycles():
    specs = list(DEFAULT_DEPARTMENT_REGISTRY.departments)
    core = specs[0]
    security = next(item for item in specs if item.department_id == "security-governance")
    specs[0] = replace(core, dependencies=("security-governance",))
    specs[-1] = replace(security, dependencies=("core-research",))
    with pytest.raises(ValueError, match="contains a cycle"):
        DepartmentRegistry(specs=tuple(specs))
