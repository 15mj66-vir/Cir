import asyncio
import struct
from datetime import UTC, datetime

import pytest

from akhand_arth.dhan_stream import DhanStreamPump
from akhand_arth.dhan_websocket import DhanWsInstrument, parse_full_packet
from akhand_arth.event_bus import InMemoryEventBus
from akhand_arth.market_data import Venue


NOW = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
INSTRUMENT = DhanWsInstrument(
    instrument_id="NSE:RELIANCE",
    security_id="12345",
    exchange_segment="NSE_EQ",
    venue=Venue.NSE,
)


def packet():
    depth = b"".join(
        struct.pack("<IIHHff", 10, 11, 2, 3, bid, ask)
        for bid, ask in zip(
            (100.4, 100.3, 100.2, 100.1, 100.0),
            (100.6, 100.7, 100.8, 100.9, 101.0),
            strict=True,
        )
    )
    raw = struct.pack(
        "<BHBIfHIfIIIIIIffff100s",
        8, 162, 1, 12345, 100.5, 4, 1_700_000_000, 100.25,
        100_000, 40_000, 60_000, 12_000, 15_000, 5_000,
        98.0, 99.0, 103.0, 97.0, depth,
    )
    return parse_full_packet(raw)


class SequencedClient:
    def __init__(self):
        self._packet = packet()
        self._sequence = 0

    async def receive(self, *, received_at=None):
        self._sequence += 1
        captured = received_at or NOW
        snapshot = self._packet.to_depth_snapshot(
            INSTRUMENT,
            sequence_id=self._sequence,
            received_at=captured,
            entitled=True,
        )
        return INSTRUMENT, self._packet, snapshot


def test_failed_subscriber_delivery_does_not_advance_stream_sequence():
    bus = InMemoryEventBus(clock=lambda: NOW)
    calls = []
    delivered = []

    def fail_once(event):
        calls.append(event)
        if len(calls) == 1:
            raise RuntimeError("temporary subscriber failure")
        delivered.append(event)

    bus.subscribe("market.depth.snapshot.v1", "consumer", fail_once)
    pump = DhanStreamPump(SequencedClient(), bus, clock=lambda: NOW)

    first = asyncio.run(pump.pump_once())
    assert first.failures
    assert pump._last_sequences["NSE:RELIANCE"] == 0

    with pytest.raises(ValueError, match="sequence gap"):
        asyncio.run(pump.pump_once())

    assert delivered == []
    assert len(calls) == 1
