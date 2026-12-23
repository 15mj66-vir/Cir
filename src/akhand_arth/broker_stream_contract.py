"""Explicit broker stream sequence semantics required before gap enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SequenceScope(StrEnum):
    """Identity domain within which broker sequence values are ordered."""

    ACCOUNT = "account"
    CONNECTION = "connection"
    INSTRUMENT = "instrument"
    CHANNEL = "channel"


@dataclass(frozen=True)
class BrokerStreamContract:
    """Adapter-declared sequence guarantees; never infer them from observed events."""

    stream_id: str
    scope: SequenceScope
    contiguous: bool
    source_document: str
    adapter_version: str

    def __post_init__(self) -> None:
        if not self.stream_id.strip():
            raise ValueError("stream ID is required")
        if not self.source_document.strip():
            raise ValueError("official sequence contract source is required")
        if not self.adapter_version.strip():
            raise ValueError("adapter version is required")
        if not isinstance(self.contiguous, bool):
            raise ValueError("contiguous must be an explicit boolean")

    def require_gap_detection(self) -> None:
        """Fail closed unless the adapter documents contiguous sequence semantics."""
        if not self.contiguous:
            raise ValueError(
                "strict gap detection is unavailable: broker sequence is not documented "
                "as contiguous within this stream scope"
            )
