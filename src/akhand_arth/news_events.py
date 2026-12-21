"""News & Event Intelligence: sort headlines, and stand aside around big scheduled events.

The caller supplies the news; nothing is fetched. Tone comes from a small word list, so it is
context only. It can block a trade, never start one.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import timedelta
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .contracts import Contract


class EventKind(StrEnum):
    CENTRAL_BANK = "central_bank"
    BUDGET_POLICY = "budget_policy"
    RESULTS = "results"
    CORPORATE_ACTION = "corporate_action"
    REGULATORY = "regulatory"
    MACRO_DATA = "macro_data"
    GEOPOLITICAL = "geopolitical"
    OTHER = "other"


# First match wins, so the most specific groups come first.
_KINDS: tuple[tuple[EventKind, str], ...] = (
    (EventKind.CENTRAL_BANK, r"rbi|repo rate|monetary policy|mpc|fomc|federal reserve|rate (?:cut|hike)"),  # noqa: E501
    (EventKind.BUDGET_POLICY, r"union budget|budget|gst council|import duty|export ban|tariffs?"),
    (EventKind.CORPORATE_ACTION, r"dividend|bonus issue|stock split|buyback|rights issue|merger|demerger|acquisition"),  # noqa: E501
    (EventKind.RESULTS, r"q[1-4]|quarterly results?|net profit|earnings|revenue|guidance"),
    (EventKind.REGULATORY, r"sebi|penalty|probe|raid|fraud|default|downgrade|ban"),
    (EventKind.MACRO_DATA, r"cpi|wpi|inflation|gdp|iip|pmi|jobs data|payrolls?|crude oil"),
    (EventKind.GEOPOLITICAL, r"war|ceasefire|missile|attack|sanctions?|border"),
)
_GOOD = r"beats?|surges?|record high|upgrade[sd]?|wins?|approval|approved|strong|rate cut|ceasefire"
_BAD = r"miss(?:es|ed)?|plunges?|fraud|default|downgrade[sd]?|probe|raid|penalty|weak|war|attack|ban|rate hike"  # noqa: E501


def _count(pattern: str, text: str) -> int:
    return len(re.findall(rf"\b(?:{pattern})\b", text))


class NewsItem(Contract):
    headline: str = Field(min_length=3, max_length=500)
    source_ref: str = Field(min_length=1, max_length=512)
    published_at: AwareDatetime
    received_at: AwareDatetime
    licensed: bool = Field(description="Do we have the right to use this source?")
    instruments: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def received_after_published(self) -> NewsItem:
        if self.received_at < self.published_at:
            raise ValueError("news cannot be received before it was published")
        return self


class ScheduledEvent(Contract):
    name: str = Field(min_length=1, max_length=200)
    starts_at: AwareDatetime
    impact: Literal["low", "medium", "high"]
    source_ref: str = Field(min_length=1, max_length=512)
    instruments: list[str] = Field(default_factory=list, description="Empty means whole market")


class ClassifiedNews(Contract):
    headline: str
    source_ref: str
    kind: EventKind
    tone: Literal["positive", "negative", "mixed", "neutral"]


class NewsReport(Contract):
    used: list[ClassifiedNews]
    ignored: list[str]
    blackout: bool
    blackout_reasons: list[str]
    event_risk: bool


def classify(headline: str) -> tuple[EventKind, Literal["positive", "negative", "mixed", "neutral"]]:  # noqa: E501
    text = headline.lower()
    kind = next((k for k, pattern in _KINDS if _count(pattern, text)), EventKind.OTHER)
    good, bad = _count(_GOOD, text), _count(_BAD, text)
    if good and bad:
        return kind, "mixed"
    return kind, "positive" if good else "negative" if bad else "neutral"


def assess_news(
    news: Sequence[NewsItem],
    events: Sequence[ScheduledEvent],
    instrument: str,
    now: AwareDatetime,
    max_age: timedelta = timedelta(hours=24),
    before: timedelta = timedelta(minutes=60),
    after: timedelta = timedelta(minutes=30),
) -> NewsReport:
    used: list[ClassifiedNews] = []
    ignored: list[str] = []
    seen: set[str] = set()
    for item in news:
        key = " ".join(item.headline.lower().split())
        if not item.licensed:
            why = "source not licensed"
        elif item.received_at > now:
            why = "received in the future"
        elif now - item.published_at > max_age:
            why = "too old"
        elif item.instruments and instrument not in item.instruments:
            why = "about another instrument"
        elif key in seen:
            why = "duplicate"
        else:
            seen.add(key)
            kind, tone = classify(item.headline)
            used.append(
                ClassifiedNews(
                    headline=item.headline, source_ref=item.source_ref, kind=kind, tone=tone
                )
            )
            continue
        ignored.append(f"{item.headline[:80]}: {why}")
    reasons = [
        f"high-impact event near: {e.name} at {e.starts_at.isoformat()}"
        for e in events
        if e.impact == "high"
        and (not e.instruments or instrument in e.instruments)
        and e.starts_at - before <= now <= e.starts_at + after
    ]
    return NewsReport(
        used=used, ignored=ignored, blackout=bool(reasons), blackout_reasons=reasons,
        event_risk=bool(reasons) or any(n.tone in ("negative", "mixed") for n in used),
    )
