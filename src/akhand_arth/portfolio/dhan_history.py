"""Read-only DhanHQ daily historical candles.

Uses the documented POST /charts/historical endpoint. It never places orders and
never treats authentication as proof of data entitlement or corporate-action adjustment.
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from .data import DailyBar

DHAN_HISTORICAL_URL = "https://api.dhan.co/v2/charts/historical"
IST = ZoneInfo("Asia/Kolkata")
_ALLOWED_SEGMENTS = {
    "IDX_I", "NSE_EQ", "NSE_FNO", "BSE_EQ", "BSE_FNO", "MCX_COMM",
    "NSE_CURRENCY", "BSE_CURRENCY",
}
_ALLOWED_INSTRUMENTS = {
    "INDEX", "FUTIDX", "OPTIDX", "EQUITY", "FUTSTK", "OPTSTK",
    "FUTCOM", "OPTFUT", "FUTCUR", "OPTCUR",
}


class DhanHistoricalError(RuntimeError):
    """Sanitized historical-data error; credentials and raw bodies are never exposed."""


@dataclass(frozen=True)
class DhanHistoricalInstrument:
    symbol: str
    security_id: str
    exchange_segment: str
    instrument: str
    currency: str = "INR"
    expiry_code: int = 0

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.security_id.isdigit():
            raise ValueError("symbol and numeric Dhan security_id are required")
        if self.exchange_segment not in _ALLOWED_SEGMENTS:
            raise ValueError("unsupported Dhan exchange segment")
        if self.instrument not in _ALLOWED_INSTRUMENTS:
            raise ValueError("unsupported Dhan instrument type")
        if self.expiry_code not in (0, 1, 2):
            raise ValueError("expiry_code must be one of documented values 0, 1, 2")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter code")


@dataclass(frozen=True)
class HistoricalCandle:
    session_date: date
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    source_timestamp: int
    open_interest: float | None = None

    def __post_init__(self) -> None:
        values = (self.open, self.high, self.low, self.close, self.volume)
        if any(not isfinite(value) for value in values):
            raise ValueError("OHLCV values must be finite")
        if min(self.open, self.high, self.low, self.close) <= 0:
            raise ValueError("OHLC prices must be positive")
        if self.volume < 0:
            raise ValueError("volume cannot be negative")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be at least open, close and low")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be at most open, close and high")
        if self.open_interest is not None and (
            not isfinite(self.open_interest) or self.open_interest < 0
        ):
            raise ValueError("open interest must be finite and non-negative")

    def to_portfolio_bar(
        self,
        *,
        currency: str,
        fx_to_inr: float,
        source: str,
        entitlement_verified: bool,
        corporate_action_adjusted: bool | None = None,
    ) -> DailyBar:
        """Convert to the current close-return contract without claiming adjustment."""
        return DailyBar(
            session_date=self.session_date,
            symbol=self.symbol,
            close=self.close,
            currency=currency,
            fx_to_inr=fx_to_inr,
            source=source,
            entitlement_verified=entitlement_verified,
            adjusted=corporate_action_adjusted,
            open=self.open,
            high=self.high,
            low=self.low,
            volume=self.volume,
            open_interest=self.open_interest,
            source_timestamp=self.source_timestamp,
        )


class DhanHistoricalTransport(Protocol):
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


class UrllibDhanHistoricalTransport:
    """HTTPS-only transport pinned to Dhan's documented historical endpoint."""

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_seconds: float,
    ) -> Mapping[str, object]:
        if url != DHAN_HISTORICAL_URL:
            raise DhanHistoricalError("Dhan historical endpoint is not allowlisted")
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                **headers,
            },
            method="POST",
        )
        try:
            with build_opener(_NoRedirect).open(
                request, timeout=timeout_seconds
            ) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise DhanHistoricalError(
                f"Dhan historical request failed with HTTP {exc.code}"
            ) from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise DhanHistoricalError("Dhan historical transport failed") from exc
        if not isinstance(body, dict):
            raise DhanHistoricalError("Dhan returned an invalid response object")
        return body


@dataclass(frozen=True)
class DhanHistoricalInstrumentRegistry:
    instruments: dict[str, DhanHistoricalInstrument]
    source_as_of: date
    source_file_sha256: str

    @classmethod
    def from_csv(
        cls,
        path: str | Path,
    ) -> DhanHistoricalInstrumentRegistry:
        """Load a canonical mapping with a source_as_of date on every row."""
        required = {
            "symbol", "security_id", "exchange_segment", "instrument",
            "currency", "expiry_code", "source_as_of",
        }
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError("instrument CSV is missing required mapping columns")
            records = list(reader)
        if not records:
            raise ValueError("instrument registry CSV is empty")
        source_dates = {date.fromisoformat(row["source_as_of"]) for row in records}
        if len(source_dates) != 1:
            raise ValueError("all instrument rows must share one source_as_of date")
        instruments = [
            DhanHistoricalInstrument(
                symbol=row["symbol"].strip().upper(),
                security_id=row["security_id"].strip(),
                exchange_segment=row["exchange_segment"].strip(),
                instrument=row["instrument"].strip().upper(),
                currency=row["currency"].strip().upper(),
                expiry_code=int(row["expiry_code"]),
            )
            for row in records
        ]
        mapping = {item.symbol: item for item in instruments}
        if len(mapping) != len(instruments):
            raise ValueError("instrument registry must contain unique symbols")
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cls(mapping, source_dates.pop(), digest)

    def require_current(self, as_of: date, max_age_days: int = 1) -> None:
        """Reject stale security-master snapshots before resolving broker IDs."""
        if max_age_days < 0:
            raise ValueError("max_age_days cannot be negative")
        age = (as_of - self.source_as_of).days
        if age < 0 or age > max_age_days:
            raise DhanHistoricalError("Dhan instrument registry is stale for requested session")

    def get(self, symbol: str) -> DhanHistoricalInstrument:
        try:
            return self.instruments[symbol.strip().upper()]
        except KeyError as exc:
            raise DhanHistoricalError(
                "symbol is not present in the dated Dhan instrument registry"
            ) from exc


class DhanHistoricalDailyClient:
    """Fetch Dhan daily candles in bounded, non-overlapping date windows."""

    source_id = "dhanhq-historical-daily"

    def __init__(
        self,
        *,
        client_id: str,
        access_token: str,
        entitlement_verified: bool = False,
        transport: DhanHistoricalTransport | None = None,
        timeout_seconds: float = 20.0,
        max_days_per_request: int = 365,
        min_request_interval_seconds: float = 0.12,
        monotonic=time.monotonic,
        sleep=time.sleep,
    ) -> None:
        if not client_id.strip() or not access_token.strip():
            raise ValueError("Dhan client_id and access_token are required")
        if not 0 < timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be in (0, 60]")
        if not 1 <= max_days_per_request <= 365:
            raise ValueError("max_days_per_request must be between 1 and 365")
        if min_request_interval_seconds < 0:
            raise ValueError("request interval cannot be negative")
        self._client_id = client_id
        self._access_token = access_token
        self.entitlement_verified = entitlement_verified
        self._transport = transport or UrllibDhanHistoricalTransport()
        self._timeout = timeout_seconds
        self._max_days = max_days_per_request
        self._interval = min_request_interval_seconds
        self._monotonic = monotonic
        self._sleep = sleep
        self._last_request: float | None = None
        self._lock = Lock()

    def __repr__(self) -> str:
        return (
            f"DhanHistoricalDailyClient(source_id={self.source_id!r}, "
            f"entitlement_verified={self.entitlement_verified})"
        )

    def _throttle(self) -> None:
        with self._lock:
            now = self._monotonic()
            if self._last_request is not None:
                wait = self._interval - (now - self._last_request)
                if wait > 0:
                    self._sleep(wait)
            self._last_request = self._monotonic()

    @staticmethod
    def _parse_response(
        response: Mapping[str, object],
        instrument: DhanHistoricalInstrument,
        *,
        require_open_interest: bool = False,
    ) -> list[HistoricalCandle]:
        if response.get("status") != "success":
            raise DhanHistoricalError("Dhan did not return successful historical-data status")
        data = response.get("data")
        if not isinstance(data, dict):
            raise DhanHistoricalError("Dhan historical response has no data object")
        fields = ("open", "high", "low", "close", "volume", "timestamp")
        arrays: dict[str, list[object]] = {}
        for field in fields:
            value = data.get(field)
            if not isinstance(value, list):
                raise DhanHistoricalError(f"Dhan historical response is missing {field} array")
            arrays[field] = value
        lengths = {len(value) for value in arrays.values()}
        if len(lengths) != 1:
            raise DhanHistoricalError("Dhan historical OHLCV arrays have mismatched lengths")
        oi_raw = data.get("open_interest")
        if require_open_interest and oi_raw is None:
            raise DhanHistoricalError("Dhan response omitted requested open-interest data")
        if oi_raw is not None:
            if not isinstance(oi_raw, list) or len(oi_raw) != len(arrays["timestamp"]):
                raise DhanHistoricalError("Dhan open-interest array length does not match candles")
        candles: list[HistoricalCandle] = []
        seen: set[date] = set()
        for index, raw_timestamp in enumerate(arrays["timestamp"]):
            try:
                timestamp = int(raw_timestamp)
                if timestamp <= 0:
                    raise ValueError("timestamp must be positive")
                session_date = datetime.fromtimestamp(timestamp, tz=IST).date()
                oi_value = None if oi_raw is None else float(oi_raw[index])
                candle = HistoricalCandle(
                    session_date=session_date,
                    symbol=instrument.symbol,
                    open=float(arrays["open"][index]),
                    high=float(arrays["high"][index]),
                    low=float(arrays["low"][index]),
                    close=float(arrays["close"][index]),
                    volume=float(arrays["volume"][index]),
                    source_timestamp=timestamp,
                    open_interest=oi_value,
                )
            except (TypeError, ValueError, OverflowError, OSError) as exc:
                raise DhanHistoricalError(
                    f"Dhan historical candle {index} failed schema validation"
                ) from exc
            if candle.session_date in seen:
                raise DhanHistoricalError(
                    f"Dhan returned duplicate daily candle for {candle.session_date}"
                )
            if candles and candle.session_date < candles[-1].session_date:
                raise DhanHistoricalError("Dhan returned out-of-order daily candles")
            seen.add(candle.session_date)
            candles.append(candle)
        return candles

    def fetch_daily(
        self,
        instrument: DhanHistoricalInstrument,
        from_date: date,
        to_date: date,
        *,
        include_open_interest: bool = False,
    ) -> list[HistoricalCandle]:
        """Fetch inclusive [from_date, to_date]; Dhan's API toDate is non-inclusive."""
        if from_date > to_date:
            raise ValueError("from_date must not be after to_date")
        output: list[HistoricalCandle] = []
        cursor = from_date
        while cursor <= to_date:
            chunk_exclusive_end = min(
                cursor + timedelta(days=self._max_days),
                to_date + timedelta(days=1),
            )
            self._throttle()
            payload = {
                "securityId": instrument.security_id,
                "exchangeSegment": instrument.exchange_segment,
                "instrument": instrument.instrument,
                "expiryCode": instrument.expiry_code,
                "oi": include_open_interest,
                "fromDate": cursor.isoformat(),
                "toDate": chunk_exclusive_end.isoformat(),
            }
            response = self._transport.post(
                DHAN_HISTORICAL_URL,
                headers={
                    "access-token": self._access_token,
                    "client-id": self._client_id,
                },
                payload=payload,
                timeout_seconds=self._timeout,
            )
            chunk = self._parse_response(
                response, instrument, require_open_interest=include_open_interest
            )
            output.extend(
                candle for candle in chunk
                if cursor <= candle.session_date < chunk_exclusive_end
            )
            cursor = chunk_exclusive_end
        output.sort(key=lambda candle: candle.session_date)
        dates = [candle.session_date for candle in output]
        if len(dates) != len(set(dates)):
            raise DhanHistoricalError("overlapping Dhan chunks returned duplicate sessions")
        return output

    def fetch_symbol_daily(
        self,
        registry: DhanHistoricalInstrumentRegistry,
        symbol: str,
        from_date: date,
        to_date: date,
        *,
        as_of: date,
        include_open_interest: bool = False,
    ) -> list[HistoricalCandle]:
        """Resolve only from a fresh dated security master, then fetch the series."""
        if to_date > as_of:
            raise ValueError("to_date cannot be after the requested as_of session")
        registry.require_current(as_of)
        instrument = registry.get(symbol)
        return self.fetch_daily(
            instrument,
            from_date,
            to_date,
            include_open_interest=include_open_interest,
        )

    def to_daily_bars(
        self,
        candles: list[HistoricalCandle],
        instrument: DhanHistoricalInstrument,
        *,
        fx_to_inr: float | None = None,
        corporate_action_adjusted: bool | None = None,
    ) -> list[DailyBar]:
        """Convert candles to optimizer input; adjustment is opt-in, never assumed."""
        if fx_to_inr is None:
            if instrument.currency != "INR":
                raise ValueError("point-in-time FX conversion to INR is required")
            fx_to_inr = 1.0
        if corporate_action_adjusted is None:
            corporate_action_adjusted = instrument.instrument in {
                "INDEX", "FUTIDX", "FUTCOM", "FUTSTK", "FUTCUR",
                "OPTIDX", "OPTSTK", "OPTFUT", "OPTCUR",
            }
        return [
            candle.to_portfolio_bar(
                currency=instrument.currency,
                fx_to_inr=fx_to_inr,
                source=self.source_id,
                entitlement_verified=self.entitlement_verified,
                corporate_action_adjusted=corporate_action_adjusted,
            )
            for candle in candles
        ]
