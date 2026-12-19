from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.department_credentials import WorkloadCredentialManager
from akhand_arth.department_data_access import (
    HmacEntitlementVerifier,
    MarketDataEntitlementGrant,
    ScopedMarketDataAdapter,
)
from akhand_arth.department_identity import default_department_access_controller
from akhand_arth.department_registry import DEFAULT_DEPARTMENT_REGISTRY
from akhand_arth.market_data import EventMetadata, TradeEvent, Venue

NOW = datetime(2026, 12, 20, 9, 15, tzinfo=UTC)
CREDENTIALS = WorkloadCredentialManager(
    {"test-key": b"t" * 32}, "test-key", clock=lambda: NOW
)
DEPARTMENT = "order-flow-microstructure"
PRINCIPAL = f"department-data-{DEPARTMENT}"
TOKEN = CREDENTIALS.issue(PRINCIPAL)


class AcceptVerifier:
    def __init__(self, accepted=True):
        self.accepted = accepted
        self.seen = []

    def verify(self, grant):
        self.seen.append(grant.grant_id)
        return self.accepted


def make_event(*, entitled=True, provenance="vendor", source="feed-a"):
    at = NOW - timedelta(milliseconds=100)
    metadata = EventMetadata(
        instrument_id="NSE:RELIANCE",
        venue=Venue.NSE,
        source_id=source,
        sequence_id=10,
        event_time=at,
        received_at=at + timedelta(milliseconds=10),
        provenance=provenance,
        entitled=entitled,
    )
    return TradeEvent(metadata=metadata, price=1500, quantity=25)


def make_grant(event=None, **changes):
    event = event or make_event()
    values = {
        "grant_id": "grant-001",
        "principal_id": PRINCIPAL,
        "department_id": DEPARTMENT,
        "input_scope": "market.trade",
        "source_id": event.metadata.source_id,
        "venue": event.metadata.venue,
        "instrument_id": event.metadata.instrument_id,
        "valid_from": NOW - timedelta(minutes=1),
        "expires_at": NOW + timedelta(minutes=5),
    }
    return MarketDataEntitlementGrant(**(values | changes))


def adapter(verifier=None):
    return ScopedMarketDataAdapter(
        default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY),
        CREDENTIALS,
        verifier,
    )


def test_scoped_market_data_requires_exact_department_input_and_verified_grant():
    event = make_event()
    verifier = AcceptVerifier()
    accepted = adapter(verifier).accept(
        workload_credential=TOKEN,
        principal_id=PRINCIPAL,
        department_id=DEPARTMENT,
        input_scope="market.trade",
        event=event,
        grant=make_grant(event),
        now=NOW,
    )
    assert accepted is event
    assert verifier.seen == ["grant-001"]


def test_missing_verifier_fails_closed():
    event = make_event()
    with pytest.raises(PermissionError, match="could not be verified"):
        adapter().accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )


def test_rejects_unverified_or_failed_provider_evidence():
    event = make_event()
    with pytest.raises(PermissionError, match="could not be verified"):
        adapter(AcceptVerifier(False)).accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )


@pytest.mark.parametrize(
    ("event", "message"),
    [
        (make_event(entitled=False), "lacks verified licensed provenance"),
        (make_event(provenance="synthetic"), "lacks verified licensed provenance"),
    ],
)
def test_rejects_synthetic_or_unentitled_market_events(event, message):
    with pytest.raises(PermissionError, match=message):
        adapter(AcceptVerifier()).accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )


def test_principal_cannot_read_another_departments_data():
    event = make_event()
    with pytest.raises(PermissionError, match="not assigned"):
        adapter(AcceptVerifier()).accept(
            workload_credential=CREDENTIALS.issue("department-data-market-intelligence"),
            principal_id="department-data-market-intelligence",
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event, principal_id="department-data-market-intelligence"),
            now=NOW,
        )


def test_department_cannot_read_an_undeclared_input_scope():
    event = make_event()
    with pytest.raises(PermissionError, match="not declared"):
        adapter(AcceptVerifier()).accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="options.chain",
            event=event,
            grant=make_grant(event, input_scope="options.chain"),
            now=NOW,
        )


def test_grant_must_match_source_instrument_and_department():
    event = make_event()
    for changes in (
        {"source_id": "other-feed"},
        {"instrument_id": "NSE:TCS"},
        {"department_id": "market-intelligence"},
        {"input_scope": "market.quote"},
    ):
        with pytest.raises(PermissionError, match="grant"):
            adapter(AcceptVerifier()).accept(
                workload_credential=TOKEN,
                principal_id=PRINCIPAL,
                department_id=DEPARTMENT,
                input_scope="market.trade",
                event=event,
                grant=make_grant(event, **changes),
                now=NOW,
            )


def test_expired_or_not_yet_valid_grants_are_rejected():
    event = make_event()
    for grant in (
        make_grant(event, valid_from=NOW - timedelta(minutes=2), expires_at=NOW),
        make_grant(event, valid_from=NOW + timedelta(seconds=1)),
    ):
        with pytest.raises(PermissionError, match="not currently valid"):
            adapter(AcceptVerifier()).accept(
                workload_credential=TOKEN,
                principal_id=PRINCIPAL,
                department_id=DEPARTMENT,
                input_scope="market.trade",
                event=event,
                grant=grant,
                now=NOW,
            )


def test_event_type_must_match_scope_adapter():
    event = make_event()
    with pytest.raises(PermissionError, match="event type"):
        adapter(AcceptVerifier()).accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.quote",
            event=event,
            grant=make_grant(event, input_scope="market.quote"),
            now=NOW,
        )


def test_unsupported_input_scopes_fail_closed():
    event = make_event()
    with pytest.raises(PermissionError, match="no market-event adapter"):
        adapter(AcceptVerifier()).accept(
            workload_credential=CREDENTIALS.issue("department-data-technical-analysis"),
            principal_id="department-data-technical-analysis",
            department_id="technical-analysis",
            input_scope="market.bar",
            event=event,
            grant=make_grant(
                event,
                principal_id="department-data-technical-analysis",
                department_id="technical-analysis",
                input_scope="market.bar",
            ),
            now=NOW,
        )


def test_naive_adapter_clock_is_rejected():
    event = make_event()
    with pytest.raises(ValueError, match="timezone-aware"):
        adapter(AcceptVerifier()).accept(
            workload_credential=TOKEN,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=datetime(2026, 12, 20, 9, 15),
        )



def test_data_ingress_rejects_missing_or_wrong_workload_identity():
    event = make_event()
    with pytest.raises(PermissionError, match="invalid workload credential"):
        adapter(AcceptVerifier()).accept(
            workload_credential="",
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )
    with pytest.raises(PermissionError, match="does not identify"):
        adapter(AcceptVerifier()).accept(
            workload_credential=CREDENTIALS.issue("department-data-market-intelligence"),
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )


def test_revoked_workload_identity_cannot_ingest_data():
    event = make_event()
    revoked_token = CREDENTIALS.issue(PRINCIPAL)
    CREDENTIALS.revoke(revoked_token)
    with pytest.raises(PermissionError, match="invalid workload credential"):
        adapter(AcceptVerifier()).accept(
            workload_credential=revoked_token,
            principal_id=PRINCIPAL,
            department_id=DEPARTMENT,
            input_scope="market.trade",
            event=event,
            grant=make_grant(event),
            now=NOW,
        )


def test_hmac_entitlement_verifier_accepts_valid_signature_and_supports_key_rotation():
    event = make_event()
    grant = make_grant(event)
    signed = HmacEntitlementVerifier.sign(
        grant, key_id="provider-key-v1", key=b"p" * 32
    )
    verifier = HmacEntitlementVerifier(
        {"provider-key-v1": b"p" * 32, "provider-key-v2": b"q" * 32}
    )
    assert verifier.verify(signed)


def test_hmac_entitlement_verifier_rejects_tampering_unknown_key_and_bad_signature():
    event = make_event()
    grant = make_grant(event)
    signed = HmacEntitlementVerifier.sign(
        grant, key_id="provider-key-v1", key=b"p" * 32
    )
    verifier = HmacEntitlementVerifier({"provider-key-v1": b"p" * 32})
    assert verifier.verify(signed)
    assert not verifier.verify(
        HmacEntitlementVerifier.sign(
            make_grant(event, instrument_id="NSE:TCS"),
            key_id="provider-key-v1",
            key=b"p" * 32,
        )
    ) is False  # A correctly signed different grant remains valid as a grant.
    tampered = MarketDataEntitlementGrant(
        **{
            **signed.__dict__,
            "instrument_id": "NSE:TCS",
        }
    )
    assert not verifier.verify(tampered)
    unknown = HmacEntitlementVerifier.sign(
        grant, key_id="unknown-key", key=b"z" * 32
    )
    assert not verifier.verify(unknown)


def test_scoped_market_data_accepts_only_issuer_signed_entitlement():
    event = make_event()
    grant = HmacEntitlementVerifier.sign(
        make_grant(event), key_id="provider-key-v1", key=b"p" * 32
    )
    verifier = HmacEntitlementVerifier({"provider-key-v1": b"p" * 32})
    accepted = adapter(verifier).accept(
        workload_credential=TOKEN,
        principal_id=PRINCIPAL,
        department_id=DEPARTMENT,
        input_scope="market.trade",
        event=event,
        grant=grant,
        now=NOW,
    )
    assert accepted is event
