"""Provider-neutral, fail-closed AI model gateway.

This module defines the safe dispatch boundary. Concrete vendor adapters are added
only when credentials and provider-specific request contracts are configured.
No provider response can authorize a trade or invoke a broker.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class ProviderName(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    GROK = "grok"
    PERPLEXITY = "perplexity"
    LOCAL = "local"


class ProviderStatus(StrEnum):
    READY = "ready"
    DISABLED = "disabled"
    DEGRADED = "degraded"


class ModelTask(BaseModel):
    """A bounded, auditable model request with no execution permissions."""

    model_config = ConfigDict(extra="forbid")
    task_id: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    system_prompt: str = ""
    user_prompt: str = Field(min_length=1)
    max_output_tokens: int = Field(default=1200, ge=1, le=8192)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    metadata: dict[str, str] = Field(default_factory=dict)


class ModelResult(BaseModel):
    """A provider response explicitly marked advisory."""

    model_config = ConfigDict(extra="forbid")
    provider: ProviderName
    model: str
    text: str
    request_id: str | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    latency_ms: int = Field(ge=0)
    advisory_only: bool = True


@dataclass(frozen=True)
class ProviderHealth:
    provider: ProviderName
    status: ProviderStatus
    model: str | None
    detail: str


class ProviderError(RuntimeError):
    """Safe, sanitized provider dispatch error."""


class ProviderAdapter(Protocol):
    provider: ProviderName
    model: str

    async def generate(self, task: ModelTask) -> ModelResult:
        """Generate advisory text; implementations must not expose credentials."""


@dataclass(frozen=True)
class ProviderRegistration:
    adapter: ProviderAdapter
    enabled: bool = True
    timeout_seconds: float = 30.0


class ProviderGateway:
    """Bounded dispatch registry; no implicit fallback and no secret handling."""

    def __init__(self) -> None:
        self._providers: dict[ProviderName, ProviderRegistration] = {}

    def register(
        self,
        adapter: ProviderAdapter,
        *,
        enabled: bool = True,
        timeout_seconds: float = 30.0,
    ) -> None:
        if timeout_seconds <= 0 or timeout_seconds > 180:
            raise ValueError("timeout_seconds must be in (0, 180]")
        if adapter.provider in self._providers:
            raise ValueError(f"provider already registered: {adapter.provider}")
        self._providers[adapter.provider] = ProviderRegistration(
            adapter=adapter,
            enabled=enabled,
            timeout_seconds=timeout_seconds,
        )

    def health(self) -> list[ProviderHealth]:
        """Report registration state only; this is not a live vendor health check."""
        return [
            ProviderHealth(
                provider=name,
                status=(
                    ProviderStatus.READY
                    if registration.enabled
                    else ProviderStatus.DISABLED
                ),
                model=registration.adapter.model,
                detail="registered; live connectivity not verified",
            )
            for name, registration in sorted(
                self._providers.items(), key=lambda item: item[0].value
            )
        ]

    async def dispatch(self, provider: ProviderName, task: ModelTask) -> ModelResult:
        registration = self._providers.get(provider)
        if registration is None:
            raise ProviderError(f"provider is not configured: {provider.value}")
        if not registration.enabled:
            raise ProviderError(f"provider is disabled: {provider.value}")
        try:
            result = await asyncio.wait_for(
                registration.adapter.generate(task),
                timeout=registration.timeout_seconds,
            )
        except TimeoutError as exc:
            raise ProviderError(f"provider timed out: {provider.value}") from exc
        except ProviderError:
            raise
        except Exception as exc:
            # Do not forward raw exception text; it may contain URLs or secret data.
            raise ProviderError(f"provider request failed: {provider.value}") from exc
        if result.provider != provider or not result.advisory_only:
            raise ProviderError("provider response failed identity/safety validation")
        return result
