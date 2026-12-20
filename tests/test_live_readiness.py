import pytest
from pydantic import ValidationError

from akhand_arth.live_readiness import (
    REQUIRED_GATES,
    LiveReadinessEvidence,
    evaluate_live_readiness,
)


def test_live_readiness_fails_closed_when_evidence_is_missing():
    report = evaluate_live_readiness(LiveReadinessEvidence(broker_name="Dhan"))
    assert report.ready is False
    assert report.mode == "disabled"
    assert report.live_order_submission_available is False
    assert set(report.missing_gates) == set(REQUIRED_GATES)


def test_live_readiness_requires_explicit_true_for_every_gate():
    gates = {name: True for name in REQUIRED_GATES}
    gates[REQUIRED_GATES[-1]] = False
    report = evaluate_live_readiness(
        LiveReadinessEvidence(broker_name="Dhan", account_reference="masked-account", gates=gates)
    )
    assert report.ready is False
    assert report.missing_gates == [REQUIRED_GATES[-1]]


def test_complete_evidence_still_does_not_enable_live_execution():
    report = evaluate_live_readiness(
        LiveReadinessEvidence(broker_name="Dhan", gates={name: True for name in REQUIRED_GATES})
    )
    assert report.ready is True
    assert report.missing_gates == []
    assert report.mode == "disabled"
    assert report.live_order_submission_available is False
    assert "not implemented" in report.reason


def test_unknown_evidence_keys_are_rejected():
    with pytest.raises(ValidationError):
        LiveReadinessEvidence(broker_name="Dhan", gates={"live_order_enabled": True})
