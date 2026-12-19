"""Provider-neutral, fail-closed AI model gateway.

Concrete adapters exist, but live connectivity requires server-side credentials.
No provider response can authorize a trade or invoke a broker.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock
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
    usage_cost_usd: str | None = None
    budget_exceeded: bool = False


class UsageBudgetProtocol(Protocol):
    def reserve(
        self, *, reservation_id: str, provider: ProviderName, model: str, task: ModelTask
    ) -> object: ...
    def settle(
        self, reservation_id: str, *, input_tokens: int | None, output_tokens: int | None
    ) -> object: ...
    def release(self, reservation_id: str) -> None: ...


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


@dataclass
class _CircuitState:
    failures: int = 0
    open_until: float | None = None
    probe_in_flight: bool = False


class ProviderCircuitBreaker:
    """Per-provider circuit breaker with one half-open probe after cooldown."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        clock=time.monotonic,
    ) -> None:
        if failure_threshold < 1 or cooldown_seconds <= 0:
            raise ValueError("circuit breaker threshold and cooldown must be positive")
        self._threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._states: dict[ProviderName, _CircuitState] = {}
        self._lock = Lock()

    def before_call(self, provider: ProviderName) -> None:
        with self._lock:
            state = self._states.get(provider)
            if state is None or state.open_until is None:
                return
            if self._clock() < state.open_until or state.probe_in_flight:
                raise ProviderError(f"provider circuit is open: {provider.value}")
            state.probe_in_flight = True

    def cancel_call(self, provider: ProviderName) -> None:
        """Undo `before_call` when the request was never sent or was cancelled."""
        with self._lock:
            state = self._states.get(provider)
            if state is not None:
                state.probe_in_flight = False

    def record_success(self, provider: ProviderName) -> None:
        with self._lock:
            self._states[provider] = _CircuitState()

    def record_failure(self, provider: ProviderName) -> None:
        with self._lock:
            state = self._states.setdefault(provider, _CircuitState())
            state.failures += 1
            state.probe_in_flight = False
            if state.failures >= self._threshold:
                state.open_until = self._clock() + self._cooldown


@dataclass(frozen=True)
class ProviderRegistration:
    adapter: ProviderAdapter
    enabled: bool = True
    timeout_seconds: float = 30.0


@dataclass(frozen=True)
class DispatchOutcome:
    """One provider's result in a fan-out; failures do not erase other findings."""

    provider: ProviderName
    result: ModelResult | None
    error: str | None


class ProviderGateway:
    """Bounded dispatch registry; no implicit fallback and no secret handling."""

    def __init__(
        self,
        *,
        max_concurrency: int = 4,
        usage_budget: UsageBudgetProtocol | None = None,
        circuit_breaker: ProviderCircuitBreaker | None = None,
    ) -> None:
        if max_concurrency < 1 or max_concurrency > 32:
            raise ValueError("max_concurrency must be in [1, 32]")
        self._providers: dict[ProviderName, ProviderRegistration] = {}
        self._max_concurrency = max_concurrency
        self._usage_budget = usage_budget
        self._circuit_breaker = circuit_breaker or ProviderCircuitBreaker()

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
                status=(ProviderStatus.READY if registration.enabled else ProviderStatus.DISABLED),
                model=registration.adapter.model,
                detail="registered; live connectivity not verified",
            )
            for name, registration in sorted(
                self._providers.items(), key=lambda item: item[0].value
            )
        ]

    def _charge_unknown(self, reservation_id: str) -> None:
        """The vendor may still bill a request we stopped waiting for."""
        if self._usage_budget is not None:
            self._usage_budget.settle(reservation_id, input_tokens=None, output_tokens=None)

    async def dispatch(self, provider: ProviderName, task: ModelTask) -> ModelResult:
        registration = self._providers.get(provider)
        if registration is None:
            raise ProviderError(f"provider is not configured: {provider.value}")
        if not registration.enabled:
            raise ProviderError(f"provider is disabled: {provider.value}")
        self._circuit_breaker.before_call(provider)
        reservation_id = f"{task.task_id}:{provider.value}"
        if self._usage_budget is not None:
            try:
                self._usage_budget.reserve(
                    reservation_id=reservation_id,
                    provider=provider,
                    model=registration.adapter.model,
                    task=task,
                )
            except BaseException:
                # No call was made: free the half-open probe without judging the provider.
                self._circuit_breaker.cancel_call(provider)
                raise
        try:
            result = await asyncio.wait_for(
                registration.adapter.generate(task),
                timeout=registration.timeout_seconds,
            )
            if result.provider != provider or not result.advisory_only:
                raise ProviderError("provider response failed identity/safety validation")
            if self._usage_budget is not None:
                charge = self._usage_budget.settle(
                    reservation_id,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                )
                result = result.model_copy(
                    update={
                        "usage_cost_usd": str(charge.charged_usd),
                        "budget_exceeded": charge.budget_exceeded,
                    }
                )
            self._circuit_breaker.record_success(provider)
            return result
        except TimeoutError as exc:
            self._circuit_breaker.record_failure(provider)
            self._charge_unknown(reservation_id)
            raise ProviderError(f"provider timed out: {provider.value}") from exc
        except asyncio.CancelledError:
            self._circuit_breaker.cancel_call(provider)
            self._charge_unknown(reservation_id)
            raise
        except ProviderError:
            self._circuit_breaker.record_failure(provider)
            if self._usage_budget is not None:
                self._usage_budget.release(reservation_id)
            raise
        except Exception as exc:
            self._circuit_breaker.record_failure(provider)
            if self._usage_budget is not None:
                self._usage_budget.release(reservation_id)
            raise ProviderError(f"provider request failed: {provider.value}") from exc

    async def dispatch_many(
        self,
        providers: list[ProviderName],
        task: ModelTask,
    ) -> list[DispatchOutcome]:
        """Fan out one advisory task with a concurrency cap and isolated failures.

        Results preserve the caller's provider order. Duplicate provider requests
        are rejected because they would not represent independent reviewers.
        No implicit fallback, trade ranking, or execution action is performed.
        """
        if len(set(providers)) != len(providers):
            raise ValueError("provider fan-out must contain unique providers")
        semaphore = asyncio.Semaphore(self._max_concurrency)

        async def run_one(provider: ProviderName) -> DispatchOutcome:
            async with semaphore:
                try:
                    result = await self.dispatch(provider, task)
                except ProviderError as exc:
                    return DispatchOutcome(
                        provider=provider,
                        result=None,
                        error=str(exc),
                    )
                return DispatchOutcome(provider=provider, result=result, error=None)

        return list(await asyncio.gather(*(run_one(provider) for provider in providers)))
