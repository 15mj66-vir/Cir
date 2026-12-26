"""Read-only DhanHQ historical OHLCV connector.

The adapter is transport-injected for deterministic tests. It never places orders,
and it does not infer that a token proves an active Data API subscription.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .bars import Bar
from .dhan_feed import (
    DhanFeedError,
    DhanInstrumentRef,
    DhanJsonTransport,
    UrllibDhanTransport,
)
from .market_data import Venue

IST = ZoneInfo("Asia/Kolkata")
DHAN_HISTORICAL_URL = "https://api.dhan.co/v2/charts/historical"
DHAN_INTRADAY_URL = "https://api.dhan.co/v2/charts/intraday"
_INTRADAY_INTERVALS = frozenset({1, 5, 15, 25, 60})


@dataclass(frozen=True)
class DhanHistoricalInstrument:
    security_id: str
    exchange_segment: str
    instrument_type: str
    venue: Venue

    def __post_init__(self) -> None:
        DhanInstrumentRef(
            security_id=self.security_id,
            exchange_segment=self.exchange_segment,
            venue=self.venue,
        )
        allowed = {
            "EQUITY", "FUTCOM", "FUTCUR", "FUTIDX", "FUTSTK",
            "INDEX", "OPTSTK", "OPTIDX", "OPTFUT", "OPTCUR",
        }
        if self.instrument_type not in allowed:
            raise ValueError("unsupported Dhan historical instrument type")


@dataclass(frozen=True)
class DhanHistoricalCandle:
    bar: Bar
    open_interest: float | None = None


@dataclass(frozen=True)
class DhanHistoricalBatch:
    instrument_id: str
    source_id: str
    venue: Venue
    interval_minutes: int | None
    entitlement_verified: bool
    candles: tuple[DhanHistoricalCandle, ...]


class DhanHistoricalDataFeed:
    """Fetch and validate Dhan daily or intraday historical candles."""

    source_id = "dhanhq-historical"

    def __init__(
        self,
        *,
        client_id: str,
        access_token: str,
        instruments: dict[str, DhanHistoricalInstrument],
        entitlement_verified: bool = False,
        transport: DhanJsonTransport | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        if not client_id.strip() or not access_token.strip():
            raise ValueError("Dhan client_id and access_token are required")
        if not instruments:
            raise ValueError("at least one Dhan historical instrument mapping is required")
        if not 0 < timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be in (0, 60]")
        self._client_id = client_id
        self._access_token = access_token
        self._instruments = dict(instruments)
        self._entitled = entitlement_verified
        self._transport = transport or UrllibDhanTransport()
        self._timeout = timeout_seconds

    def __repr__(self) -> str:
        return (
            f"DhanHistoricalDataFeed(source_id={self.source_id!r}, "
            f"instruments={len(self._instruments)})"
        )

    def daily(
        self,
        instrument_id: str,
        from_date: date,
        to_date: date,
        *,
        expiry_code: int = 0,
        include_oi: bool = False,
    ) -> DhanHistoricalBatch:
        self._validate_date_range(from_date, to_date)
        if expiry_code not in (0, 1, 2, 3):
            raise ValueError("expiry_code must be one of 0, 1, 2 or 3")
        instrument = self._instrument(instrument_id)
        payload = {
            "securityId": instrument.security_id,
            "exchangeSegment": instrument.exchange_segment,
            "instrument": instrument.instrument_type,
            "expiryCode": expiry_code,
            "oi": include_oi,
            "fromDate": from_date.isoformat(),
            "toDate": to_date.isoformat(),
        }
        response = self._post(DHAN_HISTORICAL_URL, payload)
        return self._batch(
            instrument_id,
            instrument,
            response,
            interval_minutes=None,
            include_oi=include_oi,
            requested_from=datetime.combine(from_date, datetime.min.time(), IST),
            requested_to=datetime.combine(to_date, datetime.max.time(), IST),
        )

    def intraday(
        self,
        instrument_id: str,
        from_time: datetime,
        to_time: datetime,
        *,
        interval_minutes: int = 1,
        include_oi: bool = False,
    ) -> DhanHistoricalBatch:
        self._validate_datetime_range(from_time, to_time)
        if interval_minutes not in _INTRADAY_INTERVALS:
            raise ValueError("interval_minutes must be one of 1, 5, 15, 25 or 60")
        instrument = self._instrument(instrument_id)
        payload = {
            "securityId": instrument.security_id,
            "exchangeSegment": instrument.exchange_segment,
            "instrument": instrument.instrument_type,
            "interval": interval_minutes,
            "oi": include_oi,
            "fromDate": from_time.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
            "toDate": to_time.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
        }
        response = self._post(DHAN_INTRADAY_URL, payload)
        return self._batch(
            instrument_id,
            instrument,
            response,
            interval_minutes=interval_minutes,
            include_oi=include_oi,
            requested_from=from_time.astimezone(IST),
            requested_to=to_time.astimezone(IST),
        )

    def _instrument(self, instrument_id: str) -> DhanHistoricalInstrument:
        instrument = self._instruments.get(instrument_id)
        if instrument is None:
            raise DhanFeedError("instrument is not mapped in the Dhan historical master")
        return instrument

    @staticmethod
    def _validate_date_range(from_date: date, to_date: date) -> None:
        if (
            not isinstance(from_date, date)
            or not isinstance(to_date, date)
            or isinstance(from_date, datetime)
            or isinstance(to_date, datetime)
        ):
            raise ValueError("daily historical range must use date values")
        if from_date > to_date:
            raise ValueError("from_date cannot be after to_date")

    @staticmethod
    def _validate_datetime_range(from_time: datetime, to_time: datetime) -> None:
        for value in (from_time, to_time):
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("intraday range timestamps must be timezone-aware")
        if from_time > to_time:
            raise ValueError("from_time cannot be after to_time")

    def _post(self, url: str, payload: dict[str, object]) -> dict[str, object]:
        try:
            response = self._transport.post(
                url,
                headers={
                    "access-token": self._access_token,
                    "client-id": self._client_id,
                },
                payload=payload,
                timeout_seconds=self._timeout,
            )
        except DhanFeedError:
            raise
        except Exception as exc:
            raise DhanFeedError("Dhan historical-data transport failed") from exc
        if response.get("status") != "success":
            raise DhanFeedError("Dhan did not return a successful historical-data status")
        data = response.get("data", response)
        if not isinstance(data, dict):
            raise DhanFeedError("Dhan returned an invalid historical-data response")
        return data

    def _batch(
        self,
        instrument_id: str,
        instrument: DhanHistoricalInstrument,
        data: dict[str, object],
        *,
        interval_minutes: int | None,
        include_oi: bool,
        requested_from: datetime,
        requested_to: datetime,
    ) -> DhanHistoricalBatch:
        timestamp_key = "timestamp" if "timestamp" in data else "start_Time"
        timestamps = data.get(timestamp_key)
        if not isinstance(timestamps, list) or not timestamps:
            raise DhanFeedError("Dhan historical response has no timestamps")

        fields = ("open", "high", "low", "close", "volume")
        arrays: dict[str, list[object]] = {}
        for field in fields:
            value = data.get(field)
            if not isinstance(value, list):
                raise DhanFeedError(f"Dhan historical response is missing {field} data")
            arrays[field] = value
        arrays["timestamps"] = timestamps

        open_interest = data.get("open_interest")
        if include_oi:
            if not isinstance(open_interest, list):
                raise DhanFeedError("Dhan historical response is missing open_interest data")
            arrays["open_interest"] = open_interest

        lengths = {len(values) for values in arrays.values()}
        if len(lengths) != 1:
            raise DhanFeedError("Dhan historical response arrays have inconsistent lengths")

        candles: list[DhanHistoricalCandle] = []
        for index, raw_timestamp in enumerate(timestamps):
            if isinstance(raw_timestamp, bool) or not isinstance(raw_timestamp, (int, float)):
                raise DhanFeedError("Dhan historical response contains an invalid timestamp")
            try:
                candle_time = datetime.fromtimestamp(float(raw_timestamp), IST)
                bar = Bar(
                    time=candle_time,
                    open=arrays["open"][index],
                    high=arrays["high"][index],
                    low=arrays["low"][index],
                    close=arrays["close"][index],
                    volume=arrays["volume"][index],
                )
                if not all(
                    math.isfinite(value)
                    for value in (bar.open, bar.high, bar.low, bar.close, bar.volume)
                ):
                    raise ValueError("OHLCV values must be finite")
                oi_value = None
                if include_oi:
                    raw_oi = arrays["open_interest"][index]
                    if isinstance(raw_oi, bool):
                        raise ValueError("open interest must be numeric")
                    oi_value = float(raw_oi)
                    if not math.isfinite(oi_value) or oi_value < 0:
                        raise ValueError("open interest must be finite and non-negative")
            except (OverflowError, TypeError, ValueError) as exc:
                raise DhanFeedError(
                    f"Dhan historical response contains an invalid candle at index {index}"
                ) from exc
            if not requested_from <= candle_time <= requested_to:
                raise DhanFeedError(
                    f"Dhan historical candle at index {index} is outside the requested range"
                )
            candles.append(DhanHistoricalCandle(bar=bar, open_interest=oi_value))

        if any(
            current.bar.time <= previous.bar.time
            for previous, current in zip(candles, candles[1:], strict=False)
        ):
            raise DhanFeedError("Dhan historical candles are not strictly chronological")

        return DhanHistoricalBatch(
            instrument_id=instrument_id,
            source_id=self.source_id,
            venue=instrument.venue,
            interval_minutes=interval_minutes,
            entitlement_verified=self._entitled,
            candles=tuple(candles),
        )


__all__ = [
    "DhanHistoricalBatch",
    "DhanHistoricalCandle",
    "DhanHistoricalDataFeed",
    "DhanHistoricalInstrument",
]
