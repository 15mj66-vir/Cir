from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import Side, TradeProposal
from akhand_arth.guardian_verifier import (
    GuardianVerificationError,
    GuardianVerdictVerifier,
    sign_guardian_payload,
)

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
KEY = b"test-only-guardian-key-material-32-bytes-minimum"
GUARDIAN = "risk-guardian-primary"


def make_proposal():
    return TradeProposal(
        proposal_id="guardian-test-1",
        instrument="NIFTY-DEC-FUT",
        side=Side.BUY,
        entry_price=100,
        stop_price=95,
        lots=1,
        lot_size=25,
        estimated_loss=150,
        strategy="test",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
    )


def make_verdict(proposal, **changes):
    payload = {
        "guardian_id": GUARDIAN,
        "nonce": "nonce-guardian-123456",
        "proposal_hash": proposal.digest,
        "decision": "allow",
        "veto": False,
        "issued_at": NOW.isoformat(),
        "expires_at": (NOW + timedelta(seconds=30)).isoformat(),
    }
    payload.update(changes)
    return {**payload, "signature": sign_guardian_payload(payload, KEY)}


def verifier():
    return GuardianVerdictVerifier({GUARDIAN: KEY}, clock=lambda: NOW)


def test_valid_signed_verdict_is_bound_to_proposal():
    proposal = make_proposal()
    result = verifier().verify(make_verdict(proposal), proposal)
    assert result.guardian_id == GUARDIAN
    assert result.proposal_hash == proposal.digest


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"decision": "deny"}, "denied or vetoed"),
        ({"veto": True}, "denied or vetoed"),
        ({"proposal_hash": "0" * 64}, "different proposal"),
        ({"nonce": "short"}, "nonce"),
        ({"guardian_id": "unknown-guardian"}, "not trusted"),
    ],
)
def test_denied_or_invalid_verdicts_fail_closed(changes, match):
    proposal = make_proposal()
    with pytest.raises(GuardianVerificationError, match=match):
        verifier().verify(make_verdict(proposal, **changes), proposal)


def test_signature_tampering_is_rejected():
    proposal = make_proposal()
    verdict = make_verdict(proposal)
    verdict["decision"] = "deny"
    with pytest.raises(GuardianVerificationError, match="denied or vetoed"):
        verifier().verify(verdict, proposal)


def test_expired_verdict_is_rejected():
    proposal = make_proposal()
    verdict = make_verdict(
        proposal,
        issued_at=(NOW - timedelta(minutes=2)).isoformat(),
        expires_at=(NOW - timedelta(seconds=1)).isoformat(),
    )
    with pytest.raises(GuardianVerificationError, match="expired"):
        verifier().verify(verdict, proposal)


def test_old_verdict_is_rejected():
    proposal = make_proposal()
    verdict = make_verdict(
        proposal,
        issued_at=(NOW - timedelta(seconds=61)).isoformat(),
    )
    with pytest.raises(GuardianVerificationError, match="too old"):
        verifier().verify(verdict, proposal)


def test_missing_or_weak_key_configuration_is_rejected():
    with pytest.raises(GuardianVerificationError, match="explicit Guardian"):
        GuardianVerdictVerifier({})
    with pytest.raises(GuardianVerificationError, match="explicit Guardian"):
        GuardianVerdictVerifier({GUARDIAN: b"weak"})
