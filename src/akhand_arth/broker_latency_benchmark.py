"""Safe read-only HTTP latency measurements for broker API evaluation.

This module never places, modifies, or cancels orders. Configure only documented
read-only endpoints or broker-approved UAT health/read endpoints.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class LatencySample:
    """One read-only request observation."""

    elapsed_ms: float
    status_code: int | None
    error: str | None


@dataclass(frozen=True)
class LatencySummary:
    """Percentile and reliability summary for one endpoint."""

    sample_count: int
    success_count: int
    error_count: int
    p50_ms: float | None
    p90_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    max_ms: float | None


def percentile(values: list[float], percent: float) -> float | None:
    """Return an interpolated percentile, or None for an empty sample."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarize(samples: list[LatencySample]) -> LatencySummary:
    """Summarize successful HTTP responses and retain all failed attempts."""
    successful = [
        sample.elapsed_ms
        for sample in samples
        if sample.status_code is not None and 200 <= sample.status_code < 400
    ]
    return LatencySummary(
        sample_count=len(samples),
        success_count=len(successful),
        error_count=len(samples) - len(successful),
        p50_ms=percentile(successful, 50),
        p90_ms=percentile(successful, 90),
        p95_ms=percentile(successful, 95),
        p99_ms=percentile(successful, 99),
        max_ms=max(successful) if successful else None,
    )


def measure_read_only_get(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    runs: int = 40,
    timeout_seconds: float = 5,
    interval_seconds: float = 0.25,
    request_get: Callable[..., object] | None = None,
) -> tuple[LatencySample, ...]:
    """Measure a documented read-only GET endpoint; never send an order request."""
    if not url.startswith("https://"):
        raise ValueError("only HTTPS endpoints are allowed")
    if runs < 1 or runs > 500:
        raise ValueError("runs must be between 1 and 500")
    if timeout_seconds <= 0 or interval_seconds < 0:
        raise ValueError("timeout must be positive and interval non-negative")

    def default_get(target: str, *, request_headers: dict[str, str], timeout: float):
        request = Request(target, headers=request_headers, method="GET")
        # HTTPS enforced above
        with urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310
            response.read(1)
            return response.status

    get = request_get or default_get
    observations: list[LatencySample] = []
    for index in range(runs):
        started = time.perf_counter()
        try:
            status = get(url, request_headers=headers or {}, timeout=timeout_seconds)
            observations.append(
                LatencySample((time.perf_counter() - started) * 1000, int(status), None)
            )
        except HTTPError as exc:
            observations.append(
                LatencySample((time.perf_counter() - started) * 1000, exc.code, str(exc))
            )
        except (TimeoutError, URLError, OSError) as exc:
            observations.append(
                LatencySample((time.perf_counter() - started) * 1000, None, type(exc).__name__)
            )
        if index + 1 < runs and interval_seconds:
            time.sleep(interval_seconds)
    return tuple(observations)
