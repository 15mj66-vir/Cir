"""Authenticated Risk Guardian verdict verification for paper execution.

Verdicts use HMAC-SHA256 over a canonical JSON payload. The verifier is
fail-closed: unknown Guardian IDs, missing keys, malformed fields, bad
signatures, vetoes, mismatched proposal hashes, and expired verdicts reject.
Keys must be provisioned by the runtime secret manager; never hard-code them.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .contracts import TradeProposal


class GuardianVerificationError(ValueError):
    """A Risk Guardian verdict cannot authorize the requested proposal."""


@dataclass(frozen=True)
class VerifiedGuardianVerdict:
    """A successfully authenticated, proposal-bound, non-veto Guardian verdict."""

    guardian_id: str
    nonce: str
    proposal_hash: str
    issued_at: datetime
    expires_at: datetime


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def sign_guardian_payload(payload: dict[str, Any], secret: bytes) -> str:
    """Create a signature for trusted Guardian-side use and deterministic tests."""
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise GuardianVerificationError("Guardian HMAC key must contain at least 32 bytes")
    return hmac.new(secret, _canonical(payload), hashlib.sha256).hexdigest()


class GuardianVerdictVerifier:
    """Verify HMAC-signed verdicts against explicitly provisioned Guardian keys."""

    def __init__(
        self,
        keys: dict[str, bytes],
        *,
        clock=lambda: datetime.now(UTC),
        max_age_seconds: int = 60,
    ) -> None:
        if not keys or any(
            not guardian_id.strip() or not isinstance(key, bytes) or len(key) < 32
            for guardian_id, key in keys.items()
        ):
            raise GuardianVerificationError("explicit Guardian IDs and 32-byte keys are required")
        if max_age_seconds <= 0:
            raise GuardianVerificationError("max_age_seconds must be positive")
        self._keys = dict(keys)
        self._clock = clock
        self._max_age_seconds = max_age_seconds

    def verify(
        self, verdict: dict[str, Any], proposal: TradeProposal
    ) -> VerifiedGuardianVerdict:
        required = {
            "guardian_id", "nonce", "proposal_hash", "decision",
            "veto", "issued_at", "expires_at",
        }
        if not isinstance(verdict, dict) or set(verdict) != required | {"signature"}:
            raise GuardianVerificationError("Guardian verdict schema is invalid")
        guardian_id = verdict["guardian_id"]
        key = self._keys.get(guardian_id) if isinstance(guardian_id, str) else None
        if key is None:
            raise GuardianVerificationError("Guardian identity is not trusted")
        nonce = verdict["nonce"]
        if not isinstance(nonce, str) or len(nonce) < 16:
            raise GuardianVerificationError("Guardian nonce is invalid")
        if verdict["proposal_hash"] != proposal.digest:
            raise GuardianVerificationError("Guardian verdict is for a different proposal")
        if verdict["decision"] != "allow" or verdict["veto"] is not False:
            raise GuardianVerificationError("Risk Guardian denied or vetoed this proposal")
        signature = verdict["signature"]
        if not isinstance(signature, str) or len(signature) != 64:
            raise GuardianVerificationError("Guardian signature is malformed")
        payload = {name: value for name, value in verdict.items() if name != "signature"}
        expected = sign_guardian_payload(payload, key)
        if not hmac.compare_digest(signature, expected):
            raise GuardianVerificationError("Guardian signature is invalid")
        try:
            issued = datetime.fromisoformat(verdict["issued_at"])
            expires = datetime.fromisoformat(verdict["expires_at"])
        except (TypeError, ValueError) as exc:
            raise GuardianVerificationError("Guardian timestamps are invalid") from exc
        if any(value.tzinfo is None or value.utcoffset() is None for value in (issued, expires)):
            raise GuardianVerificationError("Guardian timestamps must be timezone-aware")
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise GuardianVerificationError("Verifier clock must be timezone-aware")
        if issued > now or expires <= now or expires <= issued:
            raise GuardianVerificationError("Guardian verdict is expired or not yet valid")
        if (now - issued).total_seconds() > self._max_age_seconds:
            raise GuardianVerificationError("Guardian verdict is too old")
        return VerifiedGuardianVerdict(
            guardian_id=guardian_id,
            nonce=nonce,
            proposal_hash=proposal.digest,
            issued_at=issued.astimezone(UTC),
            expires_at=expires.astimezone(UTC),
        )
