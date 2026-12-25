"""Independent, signed Risk Guardian verdict verification.

The signing key is supplied by deployment secret management and is never stored
in source control. If the verifier key or a valid signed verdict is missing,
the caller must fail closed.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, Field

from .contracts import Contract, utc_now


class GuardianError(ValueError):
    """Risk Guardian could not prove an affirmative, current authorization."""


class GuardianVerdict(Contract):
    guardian_id: Literal["independent-risk-guardian"]
    proposal_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    approved: bool
    reasons: list[str] = Field(default_factory=list)
    assessed_at: AwareDatetime
    expires_at: AwareDatetime
    nonce: str = Field(min_length=16, max_length=128)
    signature: str = Field(pattern=r"^[a-f0-9]{64}$")

    def signing_payload(self) -> bytes:
        body = self.model_dump(mode="json", exclude={"signature"})
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def sign_verdict(verdict: GuardianVerdict, signing_key: bytes) -> GuardianVerdict:
    """Utility for the separately deployed guardian signer; keep keys out of git."""
    if len(signing_key) < 32:
        raise ValueError("guardian signing key must contain at least 32 bytes")
    signature = hmac.new(signing_key, verdict.signing_payload(), hashlib.sha256).hexdigest()
    return verdict.model_copy(update={"signature": signature})


class RiskGuardian:
    """Verify an independent service's HMAC-signed verdict for an exact proposal."""

    def __init__(
        self,
        verification_key: bytes | None,
        *,
        clock=utc_now,
        max_age: timedelta = timedelta(seconds=30),
    ) -> None:
        self._key = verification_key
        self._clock = clock
        self._max_age = max_age

    def verify(self, proposal_hash: str, verdict: GuardianVerdict) -> None:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise GuardianError("guardian verifier clock must be timezone-aware")
        if not self._key or len(self._key) < 32:
            raise GuardianError("Risk Guardian verifier key is unavailable")
        if verdict.guardian_id != "independent-risk-guardian":
            raise GuardianError("verdict did not originate from the independent Risk Guardian")
        if verdict.proposal_hash != proposal_hash:
            raise GuardianError("Risk Guardian verdict is bound to a different proposal")
        if verdict.assessed_at > now or now - verdict.assessed_at > self._max_age:
            raise GuardianError("Risk Guardian verdict is future-dated or stale")
        if not verdict.assessed_at < verdict.expires_at or now >= verdict.expires_at:
            raise GuardianError("Risk Guardian verdict has expired")
        expected = hmac.new(self._key, verdict.signing_payload(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, verdict.signature):
            raise GuardianError("Risk Guardian signature is invalid")
        if not verdict.approved:
            raise GuardianError("Risk Guardian veto: " + "; ".join(verdict.reasons or ["denied"]))
