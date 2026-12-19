"""Where a market-data source plugs in. No live exchange or broker feed is connected here.

A new source implements \`MarketDataFeed\` and returns the shared event contracts. It must set
\`entitled\` and \`provenance\` truthfully; the router refuses anything else.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from pydantic import TypeAdapter

from .data_quality import QualityReport, check_events
from .market_data import DepthSnapshot, MarketEvent, QuoteEvent, Venue

_EVENT: TypeAdapter[MarketEvent] = TypeAdapter(MarketEvent)


class MarketDataFeed(Protocol):
    source_id: str
    venues: frozenset[Venue]

    def events(self, instrument_id: str, since: datetime) -> Iterator[MarketEvent]: ...


def save_events(path: str | Path, events: Iterable[MarketEvent]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        for event in events:
            handle.write(event.model_dump_json() + "\n")


class RecordedFeed:
    """Plays back a JSONL recording in the order it was received."""

    def __init__(self, path: str | Path, source_id: str, venues: frozenset[Venue]) -> None:
        self.source_id, self.venues = source_id, venues
        with open(path, encoding="utf-8") as handle:
            self._events = [_EVENT.validate_json(line) for line in handle if line.strip()]

    def events(self, instrument_id: str, since: datetime) -> Iterator[MarketEvent]:
        for event in self._events:
            if event.metadata.instrument_id == instrument_id and event.metadata.event_time >= since:
                yield event


def _mid(events: list[MarketEvent]) -> float | None:
    for event in reversed(events):
        if isinstance(event, QuoteEvent):
            return (event.bid_price + event.ask_price) / 2
        if isinstance(event, DepthSnapshot) and event.bids and event.asks:
            return (event.bids[0].price + event.asks[0].price) / 2
    return None


class FeedRouter:
    """One primary feed per venue, with an optional second feed only to cross-check prices."""

    def __init__(
        self,
        primary: dict[Venue, MarketDataFeed],
        check: dict[Venue, MarketDataFeed] | None = None,
        max_age: timedelta = timedelta(seconds=5),
        max_gap_bps: float = 10.0,
        allow_provenance: frozenset[str] = frozenset({"exchange", "vendor"}),
    ) -> None:
        self._primary, self._check = dict(primary), dict(check or {})
        for venue, feed in [*self._primary.items(), *self._check.items()]:
            if venue not in feed.venues:
                raise ValueError(f"{feed.source_id} does not cover {venue}")
        self._max_age, self._max_gap, self._allow = max_age, max_gap_bps, allow_provenance

    def snapshot(
        self, venue: Venue, instrument_id: str, since: datetime, now: datetime
    ) -> tuple[list[MarketEvent], QualityReport]:
        feed = self._primary.get(venue)
        if feed is None:
            return [], QualityReport([f"no feed connected for {venue}"])
        try:
            events = list(feed.events(instrument_id, since))
        except Exception as exc:  # a broken feed must deny, not crash the caller
            return [], QualityReport([f"feed failed: {type(exc).__name__}"])
        report = check_events(events, now, self._max_age, self._allow)
        report.reasons += self._identity_problems(events, feed, venue, instrument_id)

        other = self._check.get(venue)
        if other is not None:
            try:
                second = list(other.events(instrument_id, since))
            except Exception as exc:
                report.reasons.append(f"cross-check feed failed: {type(exc).__name__}")
                return events, report
            quality = check_events(second, now, self._max_age, self._allow)
            quality.reasons += self._identity_problems(second, other, venue, instrument_id)
            report.reasons += [f"cross-check feed: {reason}" for reason in quality.reasons]
            a, b = _mid(events), _mid(second)
            if a is None or b is None:
                report.reasons.append("no price to cross-check")
            elif abs(a - b) / b * 1e4 > self._max_gap:
                report.reasons.append("sources disagree on price")
        return events, report

    @staticmethod
    def _identity_problems(
        events: list[MarketEvent],
        feed: MarketDataFeed,
        venue: Venue,
        instrument_id: str,
    ) -> list[str]:
        reasons: set[str] = set()
        for event in events:
            metadata = event.metadata
            if metadata.instrument_id != instrument_id:
                reasons.add("event instrument does not match the request")
            if metadata.venue is not venue:
                reasons.add("event venue does not match the request")
            if metadata.source_id != feed.source_id:
                reasons.add("event source does not match the registered feed")
        return sorted(reasons)
