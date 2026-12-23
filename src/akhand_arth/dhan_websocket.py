"""Read-only DhanHQ v2 WebSocket full-packet client and parser.

Dhan's support guidance describes this feed as event-based snapshots, not a
tick-by-tick exchange event archive. This module never places or manages orders.
"""

from __future__ import annotations

import json
import math
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from .market_data import DepthLevel, DepthSnapshot, EventMetadata, Venue

DHAN_WS_URL = "wss://api-feed.dhan.co"
FULL_REQUEST_CODE = 21
FULL_RESPONSE_CODE = 8
MAX_INSTRUMENTS_PER_CONNECTION = 5000
MAX_INSTRUMENTS_PER_MESSAGE = 100
_FULL_FORMAT = "<BHBIfHIfIIIIIIffff100s"
_DEPTH_FORMAT = "<IIHHff"
_FULL_SIZE = struct.calcsize(_FULL_FORMAT)
_DEPTH_SIZE = struct.calcsize(_DEPTH_FORMAT)

_SEGMENT_VENUES = {
    "IDX_I": Venue.NSE,
    "NSE_EQ": Venue.NSE,
    "NSE_FNO": Venue.NSE,
    "NSE_CURRENCY": Venue.NSE,
    "BSE_EQ": Venue.BSE,
    "BSE_FNO": Venue.BSE,
    "BSE_CURRENCY": Venue.BSE,
    "MCX_COMM": Venue.MCX,
}
_SEGMENT_CODES = {
    0: "IDX_I",
    1: "NSE_EQ",
    2: "NSE_FNO",
    3: "NSE_CURRENCY",
    4: "BSE_EQ",
    5: "MCX_COMM",
    7: "BSE_CURRENCY",
    8: "BSE_FNO",
}


class DhanWebSocketError(RuntimeError):
    """Sanitized Dhan WebSocket error; never includes a URL, token or payload."""


@dataclass(frozen=True)
class DhanWsInstrument:
    instrument_id: str
    security_id: str
    exchange_segment: str
    venue: Venue

    def __post_init__(self) -> None:
        if not self.instrument_id.strip() or not self.security_id.isdigit():
            raise ValueError("instrument_id and numeric Dhan security_id are required")
        if _SEGMENT_VENUES.get(self.exchange_segment) is not self.venue:
            raise ValueError("unsupported or mismatched Dhan exchange segment")


@dataclass(frozen=True)
class DhanDepthLevel:
    bid_quantity: int
    ask_quantity: int
    bid_orders: int
    ask_orders: int
    bid_price: float
    ask_price: float


@dataclass(frozen=True)
class DhanFullPacket:
    exchange_segment_code: int
    security_id: str
    last_price: float
    last_trade_quantity: int
    last_trade_epoch: int
    average_price: float
    volume: int
    total_sell_quantity: int
    total_buy_quantity: int
    open_interest: int
    oi_day_high: int
    oi_day_low: int
    open_price: float
    close_price: float
    high_price: float
    low_price: float
    depth: tuple[DhanDepthLevel, ...]

    @property
    def last_trade_time(self) -> datetime:
        return datetime.fromtimestamp(self.last_trade_epoch, tz=UTC)

    def to_depth_snapshot(
        self,
        instrument: DhanWsInstrument,
        *,
        sequence_id: int,
        received_at: datetime,
        entitled: bool,
    ) -> DepthSnapshot:
        """Map depth into the shared contract; event_time is capture time, not exchange time."""
        if self.security_id != instrument.security_id:
            raise DhanWebSocketError("packet security ID does not match instrument mapping")
        expected_segment = next(
            (
                code
                for code, segment in _SEGMENT_CODES.items()
                if segment == instrument.exchange_segment
            ),
            None,
        )
        if self.exchange_segment_code != expected_segment:
            raise DhanWebSocketError("packet exchange segment does not match instrument mapping")
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        bids = [
            DepthLevel(price=item.bid_price, quantity=float(item.bid_quantity))
            for item in self.depth
            if item.bid_price > 0
        ]
        asks = [
            DepthLevel(price=item.ask_price, quantity=float(item.ask_quantity))
            for item in self.depth
            if item.ask_price > 0
        ]
        if not bids or not asks:
            raise DhanWebSocketError("full packet has an empty or one-sided depth book")
        metadata = EventMetadata(
            instrument_id=instrument.instrument_id,
            venue=instrument.venue,
            source_id="dhanhq-websocket-v2",
            sequence_id=sequence_id,
            event_time=received_at,
            received_at=received_at,
            provenance="vendor",
            entitled=entitled,
        )
        return DepthSnapshot(metadata=metadata, bids=bids, asks=asks)


def parse_full_packet(data: bytes) -> DhanFullPacket:
    """Parse one Dhan v2 full binary packet using the documented little-endian layout."""
    if not isinstance(data, bytes) or len(data) != _FULL_SIZE:
        raise DhanWebSocketError(f"full packet must be exactly {_FULL_SIZE} bytes")
    try:
        values = struct.unpack(_FULL_FORMAT, data)
    except struct.error as exc:
        raise DhanWebSocketError("malformed Dhan full packet") from exc
    if values[0] != FULL_RESPONSE_CODE:
        raise DhanWebSocketError("unsupported Dhan feed response packet")
    if values[1] != _FULL_SIZE:
        raise DhanWebSocketError("Dhan full packet header length is inconsistent")
    depth_blob = values[18]
    levels: list[DhanDepthLevel] = []
    for index in range(5):
        start = index * _DEPTH_SIZE
        fields = struct.unpack(_DEPTH_FORMAT, depth_blob[start : start + _DEPTH_SIZE])
        bid_qty, ask_qty, bid_orders, ask_orders, bid_price, ask_price = fields
        numeric = (bid_price, ask_price)
        if any(not math.isfinite(value) or value < 0 for value in numeric):
            raise DhanWebSocketError("Dhan depth packet contains invalid prices")
        levels.append(
            DhanDepthLevel(
                bid_quantity=bid_qty,
                ask_quantity=ask_qty,
                bid_orders=bid_orders,
                ask_orders=ask_orders,
                bid_price=bid_price,
                ask_price=ask_price,
            )
        )
    floats = (values[4], values[7], values[14], values[15], values[16], values[17])
    if any(not math.isfinite(value) or value < 0 for value in floats):
        raise DhanWebSocketError("Dhan packet contains invalid price values")
    if values[4] <= 0:
        raise DhanWebSocketError("Dhan packet has no valid last traded price")
    return DhanFullPacket(
        exchange_segment_code=values[2],
        security_id=str(values[3]),
        last_price=values[4],
        last_trade_quantity=values[5],
        last_trade_epoch=values[6],
        average_price=values[7],
        volume=values[8],
        total_sell_quantity=values[9],
        total_buy_quantity=values[10],
        open_interest=values[11],
        oi_day_high=values[12],
        oi_day_low=values[13],
        open_price=values[14],
        close_price=values[15],
        high_price=values[16],
        low_price=values[17],
        depth=tuple(levels),
    )


def subscription_messages(
    instruments: tuple[DhanWsInstrument, ...] | list[DhanWsInstrument],
) -> tuple[str, ...]:
    """Build v2 Full subscriptions in batches of at most 100, up to 5000 total."""
    if not instruments or len(instruments) > MAX_INSTRUMENTS_PER_CONNECTION:
        raise ValueError("one to 5000 mapped instruments are required per connection")
    identities = [(item.exchange_segment, item.security_id) for item in instruments]
    if len(set(identities)) != len(identities):
        raise ValueError("duplicate Dhan instrument subscription")
    messages: list[str] = []
    for start in range(0, len(instruments), MAX_INSTRUMENTS_PER_MESSAGE):
        batch = instruments[start : start + MAX_INSTRUMENTS_PER_MESSAGE]
        messages.append(
            json.dumps(
                {
                    "RequestCode": FULL_REQUEST_CODE,
                    "InstrumentCount": len(batch),
                    "InstrumentList": [
                        {
                            "ExchangeSegment": item.exchange_segment,
                            "SecurityId": item.security_id,
                        }
                        for item in batch
                    ],
                },
                separators=(",", ":"),
            )
        )
    return tuple(messages)


class DhanWebSocketClient:
    """Explicitly entitled, read-only Dhan v2 stream; connection is caller-managed."""

    def __init__(
        self,
        *,
        client_id: str,
        access_token: str,
        instruments: tuple[DhanWsInstrument, ...] | list[DhanWsInstrument],
        entitlement_verified: bool = False,
        connector: Callable[[str], Awaitable[Any]] | None = None,
    ) -> None:
        if not client_id.strip() or not access_token.strip():
            raise ValueError("Dhan client_id and access_token are required")
        self._client_id = client_id
        self._access_token = access_token
        self.instruments = tuple(instruments)
        self._messages = subscription_messages(self.instruments)
        self._entitled = entitlement_verified
        self._connector = connector
        self._socket: Any = None
        self._by_security = {
            (item.exchange_segment, item.security_id): item for item in self.instruments
        }
        self._sequences: dict[str, int] = {}

    def __repr__(self) -> str:
        return (
            f"DhanWebSocketClient(instruments={len(self.instruments)}, "
            f"connected={self._socket is not None})"
        )

    def _url(self) -> str:
        return (
            DHAN_WS_URL
            + "?"
            + urlencode(
                {
                    "version": "2",
                    "token": self._access_token,
                    "clientId": self._client_id,
                    "authType": "2",
                }
            )
        )

    async def connect(self) -> None:
        if not self._entitled:
            raise DhanWebSocketError("Dhan Data API entitlement has not been verified")
        if self._socket is not None:
            raise DhanWebSocketError("Dhan WebSocket is already connected")
        connector = self._connector
        if connector is None:
            try:
                from websockets.asyncio.client import connect as connector
            except ImportError as exc:
                raise DhanWebSocketError(
                    "install the optional marketdata dependencies to use Dhan WebSocket"
                ) from exc
        try:
            self._socket = await connector(self._url())
            for message in self._messages:
                await self._socket.send(message)
        except Exception as exc:
            socket, self._socket = self._socket, None
            if socket is not None:
                try:
                    await socket.close()
                # best-effort close; original error re-raised
                except Exception:  # nosec B110
                    pass
            raise DhanWebSocketError("Dhan WebSocket connection or subscription failed") from exc

    async def receive(
        self, *, received_at: datetime | None = None
    ) -> tuple[DhanWsInstrument, DhanFullPacket, DepthSnapshot]:
        if self._socket is None:
            raise DhanWebSocketError("Dhan WebSocket is not connected")
        try:
            raw = await self._socket.recv()
        except Exception as exc:
            raise DhanWebSocketError("Dhan WebSocket receive failed") from exc
        if not isinstance(raw, bytes):
            raise DhanWebSocketError("Dhan WebSocket returned a non-binary feed frame")
        if raw and raw[0] == 50:
            reason = struct.unpack("<BHBIH", raw[:10])[4] if len(raw) >= 10 else 0
            labels = {
                805: "connection limit exceeded",
                806: "Data API entitlement required",
                807: "access token expired",
                808: "invalid client ID",
                809: "authentication failed",
            }
            raise DhanWebSocketError(f"Dhan disconnected: {labels.get(reason, 'unknown reason')}")
        packet = parse_full_packet(raw)
        segment = _SEGMENT_CODES.get(packet.exchange_segment_code)
        instrument = self._by_security.get((segment, packet.security_id))
        if instrument is None:
            raise DhanWebSocketError("received packet for an unsubscribed instrument")
        self._sequences[instrument.instrument_id] = (
            self._sequences.get(instrument.instrument_id, 0) + 1
        )
        captured = received_at or datetime.now(UTC)
        snapshot = packet.to_depth_snapshot(
            instrument,
            sequence_id=self._sequences[instrument.instrument_id],
            received_at=captured,
            entitled=self._entitled,
        )
        return instrument, packet, snapshot

    async def close(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            try:
                await socket.close()
            except Exception as exc:
                raise DhanWebSocketError("Dhan WebSocket close failed") from exc
