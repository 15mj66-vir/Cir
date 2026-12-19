"""Credential-free model provider contracts and deterministic routing.

Adapters are injected by the application. This module does not connect to vendors,
read credentials, log prompts, or grant trading/execution authority.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Protocol, Sequence
from uuid import uuid4


SUPPORTED_PROVIDER_IDS = frozenset({"openai", "anthropic", "ollama"})


@dataclass(frozen=True)
class ModelRequest:
    messages: tuple[Mapping[str, str], ...]
    provider_id: str
    model: str
    request_id: str
    output_schema_version: str = "1.0.0"
    max_tokens: int = 2048
    timeout_seconds: float = 30.0

    @classmethod
    def create(
        cls,
        messages: Sequence[Mapping[str, str]],
        provider_id: str,
        model: str,
        *,
        output_schema_version: str = "1.0.0",
        max_tokens: int = 2048,
        timeout_seconds: float = 30.0,
    ) -> "ModelRequest":
        return cls(
            messages=tuple(dict(message) for message in messages),
            provider_id=provider_id,
            model=model,
            request_id=str(uuid4()),
            output_schema_version=output_schema_version,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
        )


@dataclass(frozen=True)
class ModelResponse:
    provider_id: str
    model: str
    request_id: str
    content: str
    output_schema_version: str
    created_at: str


class ProviderError(RuntimeError):
    """Safe provider failure; transient controls whether a retry is permitted."""

    def __init__(self, message: str, *, transient: bool = False):
        super().__init__(message)
        self.transient = transient


class Provider(Protocol):
    provider_id: str

    def complete(self, request: ModelRequest) -> ModelResponse:
        """Complete a request within request.timeout_seconds or raise ProviderError."""
        ...


class ProviderRouter:
    """Routes to injected providers; fallback is opt-in and transient-only."""

    def __init__(self, providers: Mapping[str, Provider]):
        unknown = set(providers) - SUPPORTED_PROVIDER_IDS
        if unknown:
            raise ValueError(f"unsupported provider IDs: {sorted(unknown)}")
        for provider_id, provider in providers.items():
            if provider.provider_id != provider_id:
                raise ValueError("provider mapping key must match provider.provider_id")
        self._providers = dict(providers)

    def complete(
        self,
        request: ModelRequest,
        *,
        fallback_provider_ids: Sequence[str] = (),
    ) -> ModelResponse:
        route = (request.provider_id, *fallback_provider_ids)
        if len(route) != len(set(route)):
            raise ValueError("provider route must not contain duplicates")
        if any(provider_id not in SUPPORTED_PROVIDER_IDS for provider_id in route):
            raise ValueError("unsupported provider in route")

        last_error: ProviderError | None = None
        for provider_id in route:
            provider = self._providers.get(provider_id)
            if provider is None:
                last_error = ProviderError(f"provider unavailable: {provider_id}")
                continue
            routed_request = ModelRequest(
                messages=request.messages,
                provider_id=provider_id,
                model=request.model,
                request_id=request.request_id,
                output_schema_version=request.output_schema_version,
                max_tokens=request.max_tokens,
                timeout_seconds=request.timeout_seconds,
            )
            try:
                response = provider.complete(routed_request)
            except ProviderError as exc:
                last_error = exc
                if not exc.transient:
                    raise
                continue

            if not isinstance(response, ModelResponse):
                raise ProviderError("provider returned an invalid response object")
            if response.provider_id != provider_id:
                raise ProviderError("provider response identity mismatch")
            if response.request_id != request.request_id:
                raise ProviderError("provider response request_id mismatch")
            if response.model != request.model:
                raise ProviderError("provider response model mismatch")
            if response.output_schema_version != request.output_schema_version:
                raise ProviderError("provider response schema version mismatch")
            if not response.content.strip():
                raise ProviderError("provider returned empty content")
            return response

        if last_error is not None:
            raise last_error
        raise ProviderError("no provider available")
