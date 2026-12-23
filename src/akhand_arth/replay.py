"""Deterministic replay helpers for recorded market events."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from akhand_arth.market_data import MarketEvent, event_sort_key


class ReplayValidationError(ValueError):
    """Raised when an event window contains duplicate sequence identifiers."""


def replay_events(events: Iterable[MarketEvent]) -> Iterator[MarketEvent]:
    """Replay events in stable event-time order and reject duplicate source sequences.

    Sequence IDs are unique within each (source, instrument, venue) stream.
    This helper intentionally does not infer missing events or repair bad data.
    """
    ordered = sorted(events, key=event_sort_key)
    seen: set[tuple[str, str, str, int]] = set()
    for event in ordered:
        meta = event.metadata
        identity = (meta.source_id, meta.instrument_id, meta.venue.value, meta.sequence_id)
        if identity in seen:
            raise ReplayValidationError(f"duplicate sequence id: {identity}")
        seen.add(identity)
        yield event
