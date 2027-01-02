"""Read-only DhanHQ REST quote/depth snapshots.

This module deliberately exposes no order, portfolio mutation, or execution methods.
The REST snapshot timestamp is the local receive time: Dhan's quote response does not
provide a distinct exchange event timestamp for each depth level. Use the WebSocket
a separate WebSocket adapter for event streaming; no WebSocket adapter is implemented in this PR.
"""
from __future__ import annotations

import json
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from threading import Lock
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .market_data import DepthLevel, DepthSnapshot, EventMetadata, MarketEvent, Venue

DHAN_QUOTE_URL = "https://api.dhan.co/v2/marketfeed/quote"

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


class DhanFeedError(RuntimeError):
    """Sanitized Dhan market-data error; never includes credentials or response bodies."""


@dataclass(frozen=True)
class DhanInstrumentRef:
    security_id: str
    exchange_segment: str
    venue: Venue

    def __post_init__(self) -> None:
        if not self.security_id.isdigit():
            raise ValueError("Dhan security_id must contain digits only")
        expected = _SEGMENT_VENUES.get(self.exchange_segment)
        if expected is None or expected is not self.venue:
            raise ValueError("unsupported or mismatched Dhan exchange segment")


class DhanJsonTransport(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_seconds: float,
    ) -> Mapping[str, object]: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class UrllibDhanTransport:
    """Small stdlib-only HTTPS transport with a fixed Dhan host."""

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_seconds: float,
    ) -> Mapping[str, object]:
        if url != DHAN_QUOTE_URL:
            raise DhanFeedError("Dhan endpoint is not allowlisted")
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Accept": "application/json", "Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with build_opener(_NoRedirect).open(request, timeout=timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise DhanFeedError(f"Dhan market-data request failed with HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise DhanFeedError("Dhan market-data transport failed") from exc
        if not isinstance(body, dict):
            raise DhanFeedError("Dhan returned an invalid response object")
        return body


class DhanRestQuoteFeed:
    """One-instrument read-only REST snapshots with a local receive ordinal.

    ``sequence_id`` is generated locally for accepted snapshots; it is not a
    Dhan/exchange sequence number and must not be used to claim upstream gap-free
    continuity. A snapshot filtered by ``since`` does not consume an ordinal.
    """

    source_id = "dhanhq-rest-quote"

    def __init__(
        self,
        *,
        client_id: str,
        access_token: str,
        instruments: Mapping[str, DhanInstrumentRef],
        entitlement_verified: bool = False,
        transport: DhanJsonTransport | None = None,
        clock=time.time,
        min_request_interval_seconds: float = 1.05,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not client_id.strip() or not access_token.strip():
            raise ValueError("Dhan client_id and access_token are required")
        if (
            isinstance(min_request_interval_seconds, bool)
            or not isinstance(min_request_interval_seconds, (int, float))
            or not isfinite(min_request_interval_seconds)
            or min_request_interval_seconds < 1.0
        ):
            raise ValueError("Dhan quote REST requests must be spaced at least 1 second apart")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not isfinite(timeout_seconds)
            or not 0 < timeout_seconds <= 30
        ):
            raise ValueError("timeout_seconds must be a finite number in (0, 30]")
        if not instruments:
            raise ValueError("at least one Dhan instrument mapping is required")
        self._client_id = client_id
        self._access_token = access_token
        self._instruments = dict(instruments)
        self._entitled = entitlement_verified
        self._transport = transport or UrllibDhanTransport()
        self._clock = clock
        self._interval = min_request_interval_seconds
        self._timeout = timeout_seconds
        self._last_request = 0.0
        self._rate_lock = Lock()
        self._sequence: dict[str, int] = {}
        self._sequence_lock = Lock()
        self.venues = frozenset(item.venue for item in self._instruments.values())

    def __repr__(self) -> str:
        return (
            f"DhanRestQuoteFeed(source_id={self.source_id!r}, "
            f"instruments={len(self._instruments)})"
        )

    def _throttle(self) -> None:
        with self._rate_lock:
            now = time.monotonic()
            wait = self._interval - (now - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()

    def _next_sequence(self, instrument_id: str) -> int:
        with self._sequence_lock:
            value = self._sequence.get(instrument_id, 0) + 1
            self._sequence[instrument_id] = value
            return value

    def events(self, instrument_id: str, since: datetime) -> Iterator[MarketEvent]:
        if since.tzinfo is None or since.utcoffset() is None:
            raise DhanFeedError("since timestamp must be timezone-aware")
        instrument = self._instruments.get(instrument_id)
        if instrument is None:
            raise DhanFeedError("instrument is not mapped in the Dhan instrument master")
        self._throttle()
        payload = {instrument.exchange_segment: [int(instrument.security_id)]}
        response = self._transport.post(
            DHAN_QUOTE_URL,
            headers={
                "access-token": self._access_token,
                "client-id": self._client_id,
            },
            payload=payload,
            timeout_seconds=self._timeout,
        )
        if response.get("status") != "success":
            raise DhanFeedError("Dhan did not return a successful market-data status")
        data = response.get("data")
        segment_data = data.get(instrument.exchange_segment) if isinstance(data, dict) else None
        quote = segment_data.get(instrument.security_id) if isinstance(segment_data, dict) else None
        if not isinstance(quote, dict):
            raise DhanFeedError("Dhan response did not contain the requested instrument")
        depth = quote.get("depth")
        if not isinstance(depth, dict):
            raise DhanFeedError("Dhan response did not contain market depth")
        bids = self._levels(depth.get("buy"))
        asks = self._levels(depth.get("sell"))
        if not bids or not asks:
            raise DhanFeedError("Dhan returned a one-sided or empty order book")
        clock_value = self._clock()
        if (
            isinstance(clock_value, bool)
            or not isinstance(clock_value, (int, float))
            or not isfinite(clock_value)
        ):
            raise DhanFeedError("local receive clock returned an invalid timestamp")
        try:
            received_at = datetime.fromtimestamp(clock_value, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise DhanFeedError("local receive clock returned an invalid timestamp") from exc
        if received_at < since:
            return
        metadata = EventMetadata(
            instrument_id=instrument_id,
            venue=instrument.venue,
            source_id=self.source_id,
            sequence_id=self._next_sequence(instrument_id),
            event_time=received_at,
            received_at=received_at,
            provenance="vendor",
            entitled=self._entitled,
        )
        yield DepthSnapshot(metadata=metadata, bids=bids, asks=asks)

    @staticmethod
    def _levels(raw: object) -> list[DepthLevel]:
        if not isinstance(raw, list):
            return []
        levels: list[DepthLevel] = []
        for item in raw:
            if not isinstance(item, dict):
                raise DhanFeedError("Dhan returned a malformed depth level")
            price, quantity = item.get("price"), item.get("quantity")
            if isinstance(price, bool) or isinstance(quantity, bool):
                raise DhanFeedError("Dhan returned invalid depth values")
            if price in (None, 0, 0.0):
                continue
            try:
                numeric_price, numeric_quantity = float(price), float(quantity)
                if not isfinite(numeric_price) or not isfinite(numeric_quantity):
                    raise ValueError("depth values must be finite")
                levels.append(DepthLevel(price=numeric_price, quantity=numeric_quantity))
            except (TypeError, ValueError) as exc:
                raise DhanFeedError("Dhan returned invalid depth values") from exc
        return levels
