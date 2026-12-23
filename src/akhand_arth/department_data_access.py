"""Fail-closed department-scoped market-data ingress adapter.

The adapter only accepts event types covered by an explicitly declared input
scope and a provider entitlement grant accepted by an injected verifier.
No verifier is configured by default, so unverified data is rejected.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from dataclasses import replace as dataclass_replace
from datetime import UTC, datetime
from typing import Protocol

from .department_credentials import WorkloadCredentialManager
from .department_identity import DepartmentAccessController
from .market_data import (
    DepthSnapshot,
    MarketEvent,
    QuoteEvent,
    TradeEvent,
    Venue,
)


@dataclass(frozen=True, slots=True)
class MarketDataEntitlementGrant:
    grant_id: str
    principal_id: str
    department_id: str
    input_scope: str
    source_id: str
    venue: Venue
    instrument_id: str
    valid_from: datetime
    expires_at: datetime
    key_id: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        if any(
            not value.strip()
            for value in (
                self.grant_id,
                self.principal_id,
                self.department_id,
                self.input_scope,
                self.source_id,
                self.instrument_id,
            )
        ):
            raise ValueError("entitlement grant identifiers must be non-empty")
        for value in (self.valid_from, self.expires_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("entitlement grant timestamps must be timezone-aware")
        if self.expires_at <= self.valid_from:
            raise ValueError("entitlement grant expiry must follow its start")


class EntitlementVerifier(Protocol):
    """Provider-specific verifier for signed/licensed entitlement evidence."""

    def verify(self, grant: MarketDataEntitlementGrant) -> bool: ...


class HmacEntitlementVerifier:
    """Verify provider-issued entitlement grants using a rotatable HMAC key ring.

    The HMAC is an integrity/authenticity envelope for a provider grant. It is
    not proof that a provider has issued a licence unless the key is controlled
    by that provider or its authorized entitlement issuer.
    """

    def __init__(self, keys: dict[str, bytes]) -> None:
        if not keys or any(not key_id.strip() or len(key) < 32 for key_id, key in keys.items()):
            raise ValueError("entitlement verifier needs named keys of at least 32 bytes")
        self._keys = dict(keys)

    @staticmethod
    def _payload(grant: MarketDataEntitlementGrant) -> bytes:
        body = {
            "grant_id": grant.grant_id,
            "principal_id": grant.principal_id,
            "department_id": grant.department_id,
            "input_scope": grant.input_scope,
            "source_id": grant.source_id,
            "venue": grant.venue.value,
            "instrument_id": grant.instrument_id,
            "valid_from": grant.valid_from.isoformat(),
            "expires_at": grant.expires_at.isoformat(),
            "key_id": grant.key_id,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()

    @classmethod
    def sign(
        cls,
        grant: MarketDataEntitlementGrant,
        *,
        key_id: str,
        key: bytes,
    ) -> MarketDataEntitlementGrant:
        """Issuer helper; production keys must remain with the entitlement issuer."""
        if not key_id.strip() or len(key) < 32:
            raise ValueError("signing requires a named key of at least 32 bytes")
        unsigned = dataclass_replace(grant, key_id=key_id, signature="")
        signature = hmac.new(key, cls._payload(unsigned), hashlib.sha256).hexdigest()
        return dataclass_replace(unsigned, signature=signature)

    def verify(self, grant: MarketDataEntitlementGrant) -> bool:
        key = self._keys.get(grant.key_id)
        if key is None or len(grant.signature) != 64:
            return False
        expected = hmac.new(key, self._payload(grant), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, grant.signature)


_SCOPE_EVENT_TYPES: dict[str, tuple[type[MarketEvent], ...]] = {
    "market.trade": (TradeEvent,),
    "market.quote": (QuoteEvent,),
    "futures.quote": (QuoteEvent,),
    "market.depth": (DepthSnapshot,),
    "market.event": (TradeEvent, QuoteEvent, DepthSnapshot),
    "historical.market-event": (TradeEvent, QuoteEvent, DepthSnapshot),
    "vendor.event": (TradeEvent, QuoteEvent, DepthSnapshot),
    "broker.event": (TradeEvent, QuoteEvent, DepthSnapshot),
    "canonical.market-event": (TradeEvent, QuoteEvent, DepthSnapshot),
}


class ScopedMarketDataAdapter:
    """Validate department access, grant evidence, event type and event identity."""

    def __init__(
        self,
        access: DepartmentAccessController,
        credentials: WorkloadCredentialManager,
        verifier: EntitlementVerifier | None = None,
    ) -> None:
        self._access = access
        self._credentials = credentials
        self._verifier = verifier

    def accept(
        self,
        *,
        workload_credential: str,
        principal_id: str,
        department_id: str,
        input_scope: str,
        event: MarketEvent,
        grant: MarketDataEntitlementGrant,
        now: datetime | None = None,
    ) -> MarketEvent:
        """Return an event only when every policy and entitlement check passes."""
        current = now or datetime.now(UTC)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("now must be timezone-aware")

        identity = self._credentials.authenticate(workload_credential)
        if identity.principal_id != principal_id:
            raise PermissionError("workload credential does not identify the requested principal")
        self._access.authorize_input(principal_id, department_id, input_scope)

        allowed_types = _SCOPE_EVENT_TYPES.get(input_scope)
        if allowed_types is None:
            raise PermissionError(
                f"no market-event adapter is defined for input scope: {input_scope}"
            )
        if not isinstance(event, allowed_types):
            raise PermissionError("event type does not match the authorized input scope")

        metadata = event.metadata
        if grant.principal_id != principal_id:
            raise PermissionError("entitlement grant belongs to a different principal")
        if grant.department_id != department_id or grant.input_scope != input_scope:
            raise PermissionError("entitlement grant does not cover this department input scope")
        if (
            grant.source_id != metadata.source_id
            or grant.venue != metadata.venue
            or grant.instrument_id != metadata.instrument_id
        ):
            raise PermissionError(
                "entitlement grant does not cover this event source or instrument"
            )
        if not grant.valid_from <= current < grant.expires_at:
            raise PermissionError("entitlement grant is not currently valid")
        if metadata.provenance not in {"exchange", "vendor"} or not metadata.entitled:
            raise PermissionError("market event lacks verified licensed provenance")
        if self._verifier is None or not self._verifier.verify(grant):
            raise PermissionError("provider entitlement evidence could not be verified")
        return event
