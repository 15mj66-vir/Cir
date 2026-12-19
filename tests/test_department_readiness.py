from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.department_readiness import (
    DepartmentReadinessEvidence,
    build_department_readiness_report,
    evaluate_department_readiness,
)
from akhand_arth.department_registry import DEFAULT_DEPARTMENT_REGISTRY

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def evidence(**changes):
    values = {
        "implementation_state": "implemented",
        "orchestrator_registered": True,
        "input_scopes_verified": True,
        "output_scopes_verified": True,
        "tests_passed": True,
        "runtime_health": "healthy",
        "last_heartbeat_at": NOW - timedelta(seconds=5),
    }
    return DepartmentReadinessEvidence(**(values | changes))


def test_report_includes_all_enabled_departments_but_does_not_assume_operational():
    report = build_department_readiness_report(DEFAULT_DEPARTMENT_REGISTRY, now=NOW)

    assert report.total_departments == 20
    assert report.enabled_departments == 20
    assert report.operational_departments == 0
    assert all(row.enabled_for_intake for row in report.departments)
    assert all(row.status == "implementation_pending" for row in report.departments)


def test_fully_verified_fresh_runtime_is_operational():
    spec = DEFAULT_DEPARTMENT_REGISTRY.get("core-research")
    result = evaluate_department_readiness(spec, evidence(), now=NOW)

    assert result.status == "operational"
    assert result.blockers == ()


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"implementation_state": "in_progress"}, "implementation_pending"),
        ({"orchestrator_registered": False}, "orchestrator_pending"),
        ({"input_scopes_verified": False}, "permissions_pending"),
        ({"output_scopes_verified": False}, "permissions_pending"),
        ({"tests_passed": False}, "validation_pending"),
        ({"runtime_health": "unknown"}, "health_unverified"),
        ({"runtime_health": "degraded"}, "degraded"),
        ({"runtime_health": "unavailable"}, "unavailable"),
        (
            {"last_heartbeat_at": NOW - timedelta(minutes=2)},
            "heartbeat_stale",
        ),
        (
            {"last_heartbeat_at": NOW + timedelta(seconds=5)},
            "health_unverified",
        ),
    ],
)
def test_each_missing_readiness_gate_blocks_operational_status(changes, expected):
    spec = DEFAULT_DEPARTMENT_REGISTRY.get("core-research")
    result = evaluate_department_readiness(spec, evidence(**changes), now=NOW)

    assert result.status == expected
    assert result.blockers


def test_report_rejects_unknown_department_evidence():
    with pytest.raises(ValueError, match="unknown departments"):
        build_department_readiness_report(
            DEFAULT_DEPARTMENT_REGISTRY,
            {"not-a-department": evidence()},
            now=NOW,
        )


def test_report_rejects_naive_clock():
    with pytest.raises(ValueError, match="timezone-aware"):
        build_department_readiness_report(
            DEFAULT_DEPARTMENT_REGISTRY,
            now=datetime(2026, 12, 20, 12, 0),
        )


def test_evidence_rejects_naive_heartbeat():
    with pytest.raises(ValueError, match="timezone-aware"):
        evidence(last_heartbeat_at=datetime(2026, 12, 20, 12, 0))


def test_evidence_rejects_unknown_runtime_state():
    with pytest.raises(ValueError, match="runtime_health"):
        evidence(runtime_health="maybe")


def test_unenabled_department_cannot_become_operational():
    spec = next(
        item for item in DEFAULT_DEPARTMENT_REGISTRY.departments
        if item.department_id == "core-research"
    )
    from dataclasses import replace

    result = evaluate_department_readiness(
        replace(spec, enabled=False), evidence(), now=NOW
    )
    assert result.status == "intake_disabled"
    assert "not enabled" in result.blockers[0]
