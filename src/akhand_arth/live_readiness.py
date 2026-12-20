"""Fail-closed live-trading readiness evaluation; never submits broker orders."""

from __future__ import annotations

from pydantic import Field, model_validator

from .contracts import Contract

REQUIRED_GATES = (
    "broker_identity_verified",
    "broker_api_permissions_verified",
    "live_paper_environment_isolated",
    "secret_storage_verified",
    "fresh_market_data_verified",
    "instrument_rules_verified",
    "risk_cost_model_verified",
    "approval_binding_verified",
    "duplicate_order_protection_verified",
    "order_reconciliation_verified",
    "kill_switch_verified",
    "audit_logging_verified",
    "compliance_review_verified",
    "failure_injection_tests_passed",
)


class LiveReadinessEvidence(Contract):
    """Evidence flags supplied by an operator/release process.

    They are never self-attested by strategy agents.
    """

    broker_name: str = Field(min_length=1, max_length=80)
    account_reference: str | None = Field(default=None, min_length=1, max_length=120)
    gates: dict[str, bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def reject_unknown_gates(self) -> LiveReadinessEvidence:
        # An unrecognised key (e.g. a self-asserted "live_order_enabled") must never be
        # silently accepted as evidence; only the named release gates count.
        unknown = sorted(set(self.gates) - set(REQUIRED_GATES))
        if unknown:
            raise ValueError(f"unknown readiness gates: {', '.join(unknown)}")
        return self


class LiveReadinessReport(Contract):
    broker_name: str
    ready: bool
    mode: str = "disabled"
    passed_gates: list[str]
    missing_gates: list[str]
    live_order_submission_available: bool = False
    reason: str


def evaluate_live_readiness(evidence: LiveReadinessEvidence) -> LiveReadinessReport:
    """Return readiness only when every named gate is explicitly true.

    This is an evidence checklist, not a broker connection test. The application
    deliberately has no live order route, so even a complete checklist cannot
    activate live execution.
    """
    passed = [name for name in REQUIRED_GATES if evidence.gates.get(name) is True]
    missing = [name for name in REQUIRED_GATES if evidence.gates.get(name) is not True]
    return LiveReadinessReport(
        broker_name=evidence.broker_name,
        ready=not missing,
        passed_gates=passed,
        missing_gates=missing,
        reason=(
            "All evidence gates are marked complete, but live execution is not implemented."
            if not missing
            else "Live activation blocked: one or more mandatory evidence gates are incomplete."
        ),
    )
