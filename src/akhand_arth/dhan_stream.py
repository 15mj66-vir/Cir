"""Bridge Dhan WebSocket snapshots through data-quality gates into department events."""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import uuid4

from .data_quality import check_events
from .dhan_websocket import (
    DhanFullPacket,
    DhanWebSocketError,
    DhanWsInstrument,
)
from .event_bus import DispatchResult, EventEnvelope
from .market_data import DepthSnapshot


class EventPublisher(Protocol):
    def publish(self, event: EventEnvelope) -> DispatchResult: ...


class DhanStreamClient(Protocol):
    async def connect(self) -> None: ...

    async def receive(
        self, *, received_at: datetime | None = None
    ) -> tuple[DhanWsInstrument, DhanFullPacket, DepthSnapshot]: ...

    async def close(self) -> None: ...


class DhanStreamPump:
    """Quality-gated bridge; durability is determined by the injected event publisher.

    Use SqliteEventBus for durable local persistence and replay. InMemoryEventBus
    remains process-local and loses pending events on process exit.
    """

    def __init__(
        self,
        client: DhanStreamClient,
        bus: EventPublisher,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_age: timedelta = timedelta(seconds=5),
        event_ttl: timedelta = timedelta(seconds=15),
        initial_sequences: dict[str, int] | None = None,
    ) -> None:
        if max_age <= timedelta(0) or event_ttl <= timedelta(0):
            raise ValueError("max_age and event_ttl must be positive")
        if initial_sequences is not None and any(
            not instrument_id or isinstance(sequence, bool)
            or not isinstance(sequence, int) or sequence < 0
            for instrument_id, sequence in initial_sequences.items()
        ):
            raise ValueError(
                "initial sequence checkpoints must map instruments to "
                "non-negative integers"
            )
        self._client = client
        self._bus = bus
        self._clock = clock
        self._max_age = max_age
        self._event_ttl = event_ttl
        self._stream_id = uuid4().hex
        self._last_sequences: dict[str, int] = dict(initial_sequences or {})

    async def pump_once(self) -> DispatchResult:
        captured = self._clock()
        instrument, packet, snapshot = await self._client.receive(received_at=captured)
        now = self._clock()
        # Rebuild the canonical depth snapshot from the parsed vendor packet.
        # The injected client is a boundary: never trust that its tuple members
        # refer to the same instrument or that the snapshot matches the packet.
        canonical = packet.to_depth_snapshot(
            instrument,
            sequence_id=snapshot.metadata.sequence_id,
            received_at=snapshot.metadata.received_at,
            entitled=snapshot.metadata.entitled,
        )
        if snapshot != canonical:
            raise ValueError(
                "Dhan packet and normalized snapshot identity/content do not match"
            )

        quality = check_events(
            [snapshot],
            now,
            self._max_age,
            allow_provenance=frozenset({"vendor"}),
        )
        if not quality.eligible:
            details = "; ".join(quality.reasons)
            raise ValueError(f"Dhan snapshot rejected by data-quality gate: {details}")

        identity = hashlib.sha256(instrument.instrument_id.encode("utf-8")).hexdigest()[:24]
        sequence = snapshot.metadata.sequence_id
        previous = self._last_sequences.get(instrument.instrument_id)
        if previous is not None:
            if sequence <= previous:
                raise ValueError("Dhan sequence is duplicate or out of order")
            if sequence != previous + 1:
                raise ValueError("Dhan sequence gap detected; stream is not continuous")

        event = EventEnvelope(
            event_id=f"dhan:{self._stream_id}:{identity}:{sequence}",
            event_type="market.depth.snapshot.v1",
            schema_version=1,
            correlation_id=f"dhan:{identity}",
            source_department="Data Engineering",
            created_at=now,
            expires_at=now + self._event_ttl,
            payload={
                "instrument_id": instrument.instrument_id,
                "venue": instrument.venue.value,
                "source_id": snapshot.metadata.source_id,
                "sequence_id": sequence,
                "captured_at": snapshot.metadata.received_at.isoformat(),
                "last_price": packet.last_price,
                "last_trade_time": packet.last_trade_time.isoformat(),
                "volume": packet.volume,
                "open_interest": packet.open_interest,
                "oi_day_high": packet.oi_day_high,
                "oi_day_low": packet.oi_day_low,
                "open": packet.open_price,
                "high": packet.high_price,
                "low": packet.low_price,
                "close": packet.close_price,
                "depth": snapshot.model_dump(mode="json"),
            },
        )
        result = self._bus.publish(event)
        if result.failures:
            # A partially failed dispatch is not an accepted checkpoint. Keep the
            # sequence retryable so a durable/recovering publisher can redeliver it.
            raise DhanWebSocketError("one or more department event subscribers failed")
        self._last_sequences[instrument.instrument_id] = sequence
        return result

    async def run(
        self,
        *,
        max_messages: int | None = None,
        on_dispatch: Callable[[DispatchResult], None] | None = None,
    ) -> int:
        """Pump until cancelled or bounded; never accumulate an unbounded result list."""
        if max_messages is not None and max_messages < 1:
            raise ValueError("max_messages must be positive when provided")
        count = 0
        await self._client.connect()
        try:
            while max_messages is None or count < max_messages:
                result = await self.pump_once()
                if result.failures:
                    raise DhanWebSocketError("one or more department event subscribers failed")
                if on_dispatch is not None:
                    on_dispatch(result)
                count += 1
        finally:
            await self._client.close()
        return count


def production_data_bus_warning() -> str:
    """Describe the publisher choice required for durable local event delivery."""
    return (
        "Durable local delivery requires injecting SqliteEventBus; "
        "InMemoryEventBus is process-local. SqliteEventBus is not a distributed broker."
    )
