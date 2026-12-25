from datetime import datetime, timedelta, timezone

import pytest

from akhand_arth.risk_guardian import (
    GuardianError,
    GuardianVerdict,
    RiskGuardian,
    sign_verdict,
)

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
KEY = b"test-only-independent-risk-guardian-key-32-bytes"


def verdict(**overrides):
    values = {
        "guardian_id": "independent-risk-guardian",
        "proposal_hash": "a" * 64,
        "approved": True,
        "reasons": [],
        "assessed_at": NOW,
        "expires_at": NOW + timedelta(seconds=20),
        "nonce": "nonce-1234567890123456",
        "signature": "0" * 64,
    }
    values.update(overrides)
    return sign_verdict(GuardianVerdict(**values), KEY)


def test_valid_signed_verdict_is_accepted():
    RiskGuardian(KEY, clock=lambda: NOW).verify("a" * 64, verdict())


def test_verdict_for_another_proposal_is_rejected():
    with pytest.raises(GuardianError, match="different proposal"):
        RiskGuardian(KEY, clock=lambda: NOW).verify("b" * 64, verdict())


def test_missing_key_fails_closed():
    with pytest.raises(GuardianError, match="unavailable"):
        RiskGuardian(None, clock=lambda: NOW).verify("a" * 64, verdict())


def test_stale_verdict_is_rejected():
    old = NOW - timedelta(minutes=2)
    item = verdict(
        assessed_at=old,
        expires_at=old + timedelta(seconds=20),
    )
    with pytest.raises(GuardianError, match="stale"):
        RiskGuardian(KEY, clock=lambda: NOW).verify("a" * 64, item)


def test_veto_is_rejected():
    item = verdict(approved=False, reasons=["risk limit breached"])
    with pytest.raises(GuardianError, match="veto"):
        RiskGuardian(KEY, clock=lambda: NOW).verify("a" * 64, item)


def test_signature_tampering_is_rejected():
    item = verdict().model_copy(update={"reasons": ["edited"]})
    with pytest.raises(GuardianError, match="signature"):
        RiskGuardian(KEY, clock=lambda: NOW).verify("a" * 64, item)
