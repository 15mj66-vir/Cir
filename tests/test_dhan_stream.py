import asyncio
import struct
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.dhan_stream import DhanStreamPump
from akhand_arth.dhan_websocket import DhanWebSocketError, DhanWsInstrument, parse_full_packet
from akhand_arth.event_bus import InMemoryEventBus
from akhand_arth.market_data import Venue
from akhand_arth.sqlite_event_bus import SqliteEventBus


def make_packet():
    depth = b"".join(
        struct.pack("<IIHHff", 10, 11, 2, 3, bid, ask)
        for bid, ask in zip(
            (100.4, 100.3, 100.2, 100.1, 100.0),
            (100.6, 100.7, 100.8, 100.9, 101.0),
            strict=True,
        )
    )
    return struct.pack(
        "<BHBIfHIfIIIIIIffff100s",
        8, 162, 1, 12345, 100.5, 4, 1_700_000_000, 100.25,
        100_000, 40_000, 60_000, 12_000, 15_000, 5_000,
        98.0, 99.0, 103.0, 97.0, depth,
    )


NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
INSTRUMENT = DhanWsInstrument(
    instrument_id="NSE:RELIANCE",
    security_id="12345",
    exchange_segment="NSE_EQ",
    venue=Venue.NSE,
)


class FakeStreamClient:
    def __init__(self, snapshot_time=NOW, entitled=True):
        self.packet = parse_full_packet(make_packet())
        self.snapshot = self.packet.to_depth_snapshot(
            INSTRUMENT,
            sequence_id=1,
            received_at=snapshot_time,
            entitled=entitled,
        )
        self.connected = False
        self.closed = False

    async def connect(self):
        self.connected = True

    async def receive(self, *, received_at=None):
        return INSTRUMENT, self.packet, self.snapshot

    async def close(self):
        self.closed = True


def test_pump_publishes_only_quality_approved_depth_events():
    client = FakeStreamClient()
    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "technical-analysis", received.append)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    result = asyncio.run(pump.pump_once())

    assert result.delivered_to == ("technical-analysis",)
    assert result.failures == ()
    assert received[0].source_department == "Data Engineering"
    assert received[0].payload["instrument_id"] == "NSE:RELIANCE"
    assert received[0].payload["last_price"] == 100.5
    assert received[0].payload["open_interest"] == 12_000
    assert received[0].payload["depth"]["bids"][0]["price"] == pytest.approx(100.4)


@pytest.mark.parametrize(
    "snapshot_time, entitled, expected",
    [
        (NOW - timedelta(seconds=10), True, "stale data"),
        (NOW, False, "data entitlement not verified"),
    ],
)
def test_pump_rejects_stale_or_unentitled_data(snapshot_time, entitled, expected):
    client = FakeStreamClient(snapshot_time=snapshot_time, entitled=entitled)
    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    with pytest.raises(ValueError, match=expected):
        asyncio.run(pump.pump_once())
    assert received == []


def test_run_connects_and_closes_after_bounded_message_batch():
    client = FakeStreamClient()
    bus = InMemoryEventBus(clock=lambda: NOW)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    count = asyncio.run(pump.run(max_messages=1))

    assert client.connected is True
    assert client.closed is True
    assert count == 1


def test_run_closes_client_when_quality_gate_fails():
    client = FakeStreamClient(snapshot_time=NOW - timedelta(seconds=10))
    pump = DhanStreamPump(client, InMemoryEventBus(clock=lambda: NOW), clock=lambda: NOW)

    with pytest.raises(ValueError, match="stale data"):
        asyncio.run(pump.run(max_messages=1))
    assert client.closed is True



def test_stream_sessions_use_distinct_event_ids_for_reconnects():
    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    for _ in range(2):
        pump = DhanStreamPump(FakeStreamClient(), bus, clock=lambda: NOW)
        asyncio.run(pump.pump_once())
    assert len(received) == 2
    assert received[0].event_id != received[1].event_id


def test_run_stops_and_closes_when_a_department_subscriber_fails():
    client = FakeStreamClient()
    bus = InMemoryEventBus(clock=lambda: NOW)

    def failing(_):
        raise RuntimeError("subscriber unavailable")

    bus.subscribe("market.depth.snapshot.v1", "broken", failing)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)
    with pytest.raises(DhanWebSocketError, match="subscribers failed"):
        asyncio.run(pump.run(max_messages=1))
    assert client.closed is True


def test_run_reports_dispatch_results_without_accumulating_them():
    client = FakeStreamClient()
    bus = InMemoryEventBus(clock=lambda: NOW)
    results = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", lambda _: None)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    count = asyncio.run(pump.run(max_messages=1, on_dispatch=results.append))

    assert count == 1
    assert len(results) == 1
    assert results[0].failures == ()



def test_dhan_stream_pump_supports_durable_sqlite_event_bus(tmp_path):
    bus = SqliteEventBus(tmp_path / "market-events.sqlite3", clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "strategy-engine", received.append)
    pump = DhanStreamPump(FakeStreamClient(), bus, clock=lambda: NOW)

    result = asyncio.run(pump.pump_once())

    assert result.delivered_to == ("strategy-engine",)
    assert received[0].payload["open_interest"] == 12_000
    assert bus.pending_count() == 0


def test_pump_rejects_non_positive_event_windows():
    client = FakeStreamClient()
    bus = InMemoryEventBus(clock=lambda: NOW)
    with pytest.raises(ValueError, match="must be positive"):
        DhanStreamPump(client, bus, max_age=timedelta(0))
    with pytest.raises(ValueError, match="must be positive"):
        DhanStreamPump(client, bus, event_ttl=timedelta(0))


def test_run_requires_positive_message_limit():
    client = FakeStreamClient()
    pump = DhanStreamPump(client, InMemoryEventBus(clock=lambda: NOW), clock=lambda: NOW)

    with pytest.raises(ValueError, match="must be positive"):
        asyncio.run(pump.run(max_messages=0))


def test_production_bus_warning_describes_current_durable_option():
    from akhand_arth.dhan_stream import production_data_bus_warning

    warning = production_data_bus_warning()
    assert "SqliteEventBus" in warning
    assert "InMemoryEventBus" in warning
    assert "not a distributed broker" in warning


def test_dhan_pump_event_survives_restart_and_replays_to_late_department(tmp_path):
    database = tmp_path / "dhan-market-events.sqlite3"
    first_bus = SqliteEventBus(database, clock=lambda: NOW)
    pump = DhanStreamPump(FakeStreamClient(), first_bus, clock=lambda: NOW)

    published = asyncio.run(pump.pump_once())

    assert published.delivered_to == ()
    assert first_bus.pending_count() == 0

    restarted_bus = SqliteEventBus(database, clock=lambda: NOW)
    received = []
    replay = restarted_bus.subscribe(
        "market.depth.snapshot.v1", "risk-engine", received.append
    )

    assert len(replay) == 1
    assert replay[0].delivered_to == ("risk-engine",)
    assert received[0].payload["instrument_id"] == "NSE:RELIANCE"
    assert received[0].payload["last_price"] == 100.5
    assert restarted_bus.pending_count() == 0


@pytest.mark.parametrize(
    "tamper",
    ["instrument", "venue", "source", "provenance", "depth"],
)
def test_pump_rejects_snapshot_that_does_not_match_vendor_packet(tamper):
    client = FakeStreamClient()
    snapshot = client.snapshot
    if tamper in {"instrument", "venue", "source", "provenance"}:
        changes = {
            "instrument": {"instrument_id": "NSE:FAKE"},
            "venue": {"venue": Venue.BSE},
            "source": {"source_id": "untrusted-feed"},
            "provenance": {"provenance": "synthetic"},
        }[tamper]
        metadata = snapshot.metadata.model_copy(update=changes)
        client.snapshot = snapshot.model_copy(update={"metadata": metadata})
    else:
        client.snapshot = snapshot.model_copy(update={"bids": []})

    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    with pytest.raises(ValueError, match="packet and normalized snapshot"):
        asyncio.run(pump.pump_once())
    assert received == []


def test_pump_rejects_packet_for_a_different_security_id():
    client = FakeStreamClient()
    client.packet = client.packet.__class__(
        **{**client.packet.__dict__, "security_id": "99999"}
    )
    pump = DhanStreamPump(
        client, InMemoryEventBus(clock=lambda: NOW), clock=lambda: NOW
    )

    with pytest.raises(DhanWebSocketError, match="security ID"):
        asyncio.run(pump.pump_once())


class SequencedFakeStreamClient(FakeStreamClient):
    def __init__(self, sequences):
        super().__init__()
        self.sequences = iter(sequences)

    async def receive(self, *, received_at=None):
        sequence = next(self.sequences)
        snapshot = self.packet.to_depth_snapshot(
            INSTRUMENT,
            sequence_id=sequence,
            received_at=received_at or NOW,
            entitled=True,
        )
        return INSTRUMENT, self.packet, snapshot


@pytest.mark.parametrize(
    "sequences,expected",
    [
        ([1, 1], "duplicate or out of order"),
        ([1, 3], "sequence gap"),
    ],
)
def test_pump_rejects_duplicate_or_missing_dhan_stream_sequences(sequences, expected):
    client = SequencedFakeStreamClient(sequences)
    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    first = asyncio.run(pump.pump_once())
    assert first.delivered_to == ("consumer",)

    with pytest.raises(ValueError, match=expected):
        asyncio.run(pump.pump_once())
    assert len(received) == 1


def test_pump_accepts_contiguous_sequences_per_instrument():
    client = SequencedFakeStreamClient([4, 5, 6])
    bus = InMemoryEventBus(clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    pump = DhanStreamPump(client, bus, clock=lambda: NOW)

    for _ in range(3):
        result = asyncio.run(pump.pump_once())
        assert result.delivered_to == ("consumer",)
    assert [event.payload["sequence_id"] for event in received] == [4, 5, 6]



def test_subscriber_failure_does_not_advance_local_sequence_checkpoint():
    from akhand_arth.event_bus import DeliveryFailure, DispatchResult

    class FailOncePublisher:
        def __init__(self):
            self.calls = 0
            self.accepted = []

        def publish(self, event):
            self.calls += 1
            if self.calls == 1:
                return DispatchResult(
                    event.event_id, (), (DeliveryFailure("risk-engine", "temporary failure"),)
                )
            self.accepted.append(event)
            return DispatchResult(event.event_id, ("risk-engine",), ())

    client = SequencedFakeStreamClient([8, 8])
    publisher = FailOncePublisher()
    pump = DhanStreamPump(client, publisher, clock=lambda: NOW)

    with pytest.raises(DhanWebSocketError, match="subscribers failed"):
        asyncio.run(pump.pump_once())

    result = asyncio.run(pump.pump_once())
    assert result.delivered_to == ("risk-engine",)
    assert publisher.calls == 2
    assert publisher.accepted[0].payload["sequence_id"] == 8


def test_publish_failure_does_not_advance_local_sequence_checkpoint():
    class FailOncePublisher:
        def __init__(self):
            self.calls = 0
            self.accepted = []

        def publish(self, event):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary outbox failure")
            self.accepted.append(event)
            from akhand_arth.event_bus import DispatchResult
            return DispatchResult(event.event_id, (), ())

    client = SequencedFakeStreamClient([7, 7])
    publisher = FailOncePublisher()
    pump = DhanStreamPump(client, publisher, clock=lambda: NOW)

    with pytest.raises(RuntimeError, match="temporary outbox failure"):
        asyncio.run(pump.pump_once())

    # Retrying the same sequence after a failed publish must remain admissible.
    result = asyncio.run(pump.pump_once())
    assert result.event_id == publisher.accepted[0].event_id
    assert publisher.calls == 2
    assert publisher.accepted[0].payload["sequence_id"] == 7



@pytest.mark.parametrize(
    "initial,sequence,expected",
    [
        (8, 9, None),
        (8, 8, "duplicate or out of order"),
        (8, 10, "sequence gap"),
    ],
)
def test_reconnected_pump_can_resume_from_explicit_local_checkpoint(
    initial, sequence, expected
):
    client = SequencedFakeStreamClient([sequence])
    bus = InMemoryEventBus(clock=lambda: NOW)
    pump = DhanStreamPump(
        client, bus, clock=lambda: NOW,
        initial_sequences={INSTRUMENT.instrument_id: initial},
    )
    if expected:
        with pytest.raises(ValueError, match=expected):
            asyncio.run(pump.pump_once())
    else:
        result = asyncio.run(pump.pump_once())
        assert result.event_id.endswith(f":{sequence}")


@pytest.mark.parametrize("checkpoint", [-1, True, 1.5])
def test_reconnected_pump_rejects_invalid_sequence_checkpoint(checkpoint):
    with pytest.raises(ValueError, match="non-negative integers"):
        DhanStreamPump(
            FakeStreamClient(), InMemoryEventBus(clock=lambda: NOW),
            initial_sequences={INSTRUMENT.instrument_id: checkpoint},
        )

def test_reconnected_pump_rejects_empty_instrument_checkpoint_key():
    with pytest.raises(ValueError, match="non-negative integers"):
        DhanStreamPump(
            FakeStreamClient(), InMemoryEventBus(clock=lambda: NOW),
            initial_sequences={"": 0},
        )
