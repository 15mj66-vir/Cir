import asyncio
import json
import struct
from datetime import UTC, datetime

import pytest

from akhand_arth.dhan_websocket import (
    DhanFullPacket,
    DhanWebSocketClient,
    DhanWebSocketError,
    DhanWsInstrument,
    parse_full_packet,
    subscription_messages,
)
from akhand_arth.market_data import Venue

FULL_FORMAT = "<BHBIfHIfIIIIIIffff100s"
DEPTH_FORMAT = "<IIHHff"


def make_packet(
    *,
    response_code=8,
    segment=1,
    security_id=12345,
    bid_prices=(100.4, 100.3, 100.2, 100.1, 100.0),
    ask_prices=(100.6, 100.7, 100.8, 100.9, 101.0),
):
    depth = b"".join(
        struct.pack(DEPTH_FORMAT, 10, 11, 2, 3, bid, ask)
        for bid, ask in zip(bid_prices, ask_prices, strict=True)
    )
    return struct.pack(
        FULL_FORMAT,
        response_code,
        struct.calcsize(FULL_FORMAT),
        segment,
        security_id,
        100.5,
        4,
        1_700_000_000,
        100.25,
        100_000,
        40_000,
        60_000,
        12_000,
        15_000,
        5_000,
        98.0,
        99.0,
        103.0,
        97.0,
        depth,
    )


@pytest.fixture
def instrument():
    return DhanWsInstrument(
        instrument_id="NSE:RELIANCE",
        security_id="12345",
        exchange_segment="NSE_EQ",
        venue=Venue.NSE,
    )


def test_parse_full_packet_extracts_header_quote_oi_and_five_depth_levels():
    packet = parse_full_packet(make_packet())
    assert isinstance(packet, DhanFullPacket)
    assert packet.security_id == "12345"
    assert packet.exchange_segment_code == 1
    assert packet.last_price == 100.5
    assert packet.last_trade_quantity == 4
    assert packet.volume == 100_000
    assert packet.open_interest == 12_000
    assert packet.oi_day_high == 15_000
    assert len(packet.depth) == 5
    assert packet.depth[0].bid_price == pytest.approx(100.4)
    assert packet.depth[0].ask_price == pytest.approx(100.6)
    assert packet.last_trade_time.tzinfo == UTC


@pytest.mark.parametrize("raw", [b"", b"123", b"0" * 161, b"0" * 163])
def test_parser_rejects_wrong_packet_length(raw):
    with pytest.raises(DhanWebSocketError, match="exactly"):
        parse_full_packet(raw)



def test_parser_rejects_inconsistent_header_length():
    raw = bytearray(make_packet())
    raw[1:3] = struct.pack("<H", 161)
    with pytest.raises(DhanWebSocketError, match="header length"):
        parse_full_packet(bytes(raw))


def test_subscription_rejects_more_than_5000_instruments():
    instruments = [
        DhanWsInstrument(
            instrument_id=f"NSE:{index}",
            security_id=str(index),
            exchange_segment="NSE_EQ",
            venue=Venue.NSE,
        )
        for index in range(1, 5002)
    ]
    with pytest.raises(ValueError, match="5000"):
        subscription_messages(instruments)


def test_parser_rejects_unknown_response_code():
    with pytest.raises(DhanWebSocketError, match="unsupported"):
        parse_full_packet(make_packet(response_code=4))


def test_parser_rejects_non_finite_depth_values():
    with pytest.raises(DhanWebSocketError, match="invalid prices"):
        parse_full_packet(make_packet(bid_prices=(float("nan"), 100.3, 100.2, 100.1, 100.0)))


def test_subscription_messages_are_batched_in_groups_of_100(instrument):
    instruments = [
        DhanWsInstrument(
            instrument_id=f"NSE:{index}",
            security_id=str(index),
            exchange_segment="NSE_EQ",
            venue=Venue.NSE,
        )
        for index in range(1, 202)
    ]
    messages = subscription_messages(instruments)
    decoded = [json.loads(message) for message in messages]
    assert [item["InstrumentCount"] for item in decoded] == [100, 100, 1]
    assert all(item["RequestCode"] == 21 for item in decoded)
    assert decoded[0]["InstrumentList"][0] == {
        "ExchangeSegment": "NSE_EQ",
        "SecurityId": "1",
    }


def test_subscription_rejects_duplicate_instruments(instrument):
    with pytest.raises(ValueError, match="duplicate"):
        subscription_messages([instrument, instrument])


def test_instrument_mapping_rejects_unknown_or_wrong_venue():
    with pytest.raises(ValueError, match="unsupported or mismatched"):
        DhanWsInstrument("x", "123", "MCX_COMM", Venue.NSE)


class FakeSocket:
    def __init__(self, frames=()):
        self.frames = list(frames)
        self.sent = []
        self.closed = False

    async def send(self, message):
        self.sent.append(message)

    async def recv(self):
        return self.frames.pop(0)

    async def close(self):
        self.closed = True


def test_client_requires_verified_data_entitlement(instrument):
    client = DhanWebSocketClient(
        client_id="client",
        access_token="secret-token",
        instruments=[instrument],
    )
    with pytest.raises(DhanWebSocketError, match="entitlement"):
        asyncio.run(client.connect())


def test_client_redacts_credentials_from_repr(instrument):
    client = DhanWebSocketClient(
        client_id="client-id",
        access_token="secret-token",
        instruments=[instrument],
        entitlement_verified=True,
    )
    assert "secret-token" not in repr(client)
    assert "client-id" not in repr(client)


def test_client_subscribes_and_normalizes_full_packet(instrument):
    socket = FakeSocket([make_packet()])
    urls = []

    async def connector(url):
        urls.append(url)
        return socket

    client = DhanWebSocketClient(
        client_id="client-id",
        access_token="secret-token",
        instruments=[instrument],
        entitlement_verified=True,
        connector=connector,
    )
    now = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    async def run():
        await client.connect()
        result = await client.receive(received_at=now)
        await client.close()
        return result

    mapped, packet, snapshot = asyncio.run(run())
    assert mapped == instrument
    assert packet.last_price == 100.5
    assert socket.sent[0] == json.dumps(
        {
            "RequestCode": 21,
            "InstrumentCount": 1,
            "InstrumentList": [{"ExchangeSegment": "NSE_EQ", "SecurityId": "12345"}],
        },
        separators=(",", ":"),
    )
    assert snapshot.metadata.instrument_id == instrument.instrument_id
    assert snapshot.metadata.event_time == now
    assert snapshot.metadata.entitled is True
    assert snapshot.bids[0].price == pytest.approx(100.4)
    assert snapshot.asks[0].price == pytest.approx(100.6)
    assert socket.closed is True
    assert "secret-token" in urls[0]


def test_client_rejects_unsubscribed_instrument(instrument):
    socket = FakeSocket([make_packet(security_id=99999)])

    async def connector(_):
        return socket

    client = DhanWebSocketClient(
        client_id="client",
        access_token="token",
        instruments=[instrument],
        entitlement_verified=True,
        connector=connector,
    )

    async def run():
        await client.connect()
        await client.receive()

    with pytest.raises(DhanWebSocketError, match="unsubscribed"):
        asyncio.run(run())


def test_client_surfaces_sanitized_server_entitlement_disconnect(instrument):
    disconnect = struct.pack("<BHBIH", 50, 10, 1, 12345, 806)
    socket = FakeSocket([disconnect])

    async def connector(_):
        return socket

    client = DhanWebSocketClient(
        client_id="client",
        access_token="token",
        instruments=[instrument],
        entitlement_verified=True,
        connector=connector,
    )

    async def run():
        await client.connect()
        await client.receive()

    with pytest.raises(DhanWebSocketError, match="Data API entitlement required"):
        asyncio.run(run())


def test_client_closes_socket_if_subscription_fails(instrument):
    socket = FakeSocket()

    async def connector(_):
        return socket

    async def fail_send(_):
        raise RuntimeError("do not leak token")

    socket.send = fail_send
    client = DhanWebSocketClient(
        client_id="client",
        access_token="secret-token",
        instruments=[instrument],
        entitlement_verified=True,
        connector=connector,
    )

    with pytest.raises(DhanWebSocketError, match="subscription failed") as error:
        asyncio.run(client.connect())
    assert "secret-token" not in str(error.value)
    assert socket.closed is True


def test_client_sequence_is_local_receive_ordinal_not_provider_sequence(instrument):
    socket = FakeSocket([make_packet(), make_packet()])

    async def connector(_):
        return socket

    client = DhanWebSocketClient(
        client_id="client-id",
        access_token="token",
        instruments=[instrument],
        entitlement_verified=True,
        connector=connector,
    )

    async def run():
        await client.connect()
        first = await client.receive(received_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC))
        second = await client.receive(received_at=datetime(2026, 12, 20, 10, 0, 1, tzinfo=UTC))
        await client.close()
        return first[2].metadata.sequence_id, second[2].metadata.sequence_id

    assert asyncio.run(run()) == (1, 2)
