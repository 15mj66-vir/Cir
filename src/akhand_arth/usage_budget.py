"""Deterministic in-process usage budget guard for advisory model calls.

Prices and caps are deployment-supplied configuration, not vendor price claims.
The in-memory ledger is suitable for tests and single-process paper environments;
production multi-worker deployments must replace it with an atomic durable ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Lock

from .provider_gateway import ModelTask, ProviderError, ProviderName


@dataclass(frozen=True)
class ModelPrice:
    """Configured USD price per one million tokens."""

    input_usd_per_million: Decimal
    output_usd_per_million: Decimal

    def __post_init__(self) -> None:
        if self.input_usd_per_million < 0 or self.output_usd_per_million < 0:
            raise ValueError("token prices cannot be negative")


@dataclass(frozen=True)
class UsageCharge:
    provider: ProviderName
    model: str
    input_tokens: int
    output_tokens: int
    estimated_usd: Decimal
    charged_usd: Decimal
    usage_date_utc: date
    budget_exceeded: bool = False


@dataclass(frozen=True)
class UsageReservation:
    reservation_id: str
    provider: ProviderName
    model: str
    estimated_input_tokens: int
    reserved_usd: Decimal
    usage_date_utc: date


class UsageBudget:
    """Thread-safe daily USD budget with preflight reservation and settlement."""

    def __init__(
        self,
        *,
        prices: dict[tuple[ProviderName, str], ModelPrice],
        daily_total_cap_usd: Decimal,
        daily_provider_caps_usd: dict[ProviderName, Decimal] | None = None,
    ) -> None:
        if daily_total_cap_usd <= 0:
            raise ValueError("daily total cap must be positive")
        provider_caps = daily_provider_caps_usd or {}
        if any(value <= 0 for value in provider_caps.values()):
            raise ValueError("provider caps must be positive")
        self._prices = dict(prices)
        self._total_cap = daily_total_cap_usd
        self._provider_caps = dict(provider_caps)
        self._charges: list[UsageCharge] = []
        self._reservations: dict[str, UsageReservation] = {}
        self._lock = Lock()

    @staticmethod
    def _today() -> date:
        return datetime.now(UTC).date()

    @staticmethod
    def _cost(price: ModelPrice, input_tokens: int, output_tokens: int) -> Decimal:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("token counts cannot be negative")
        million = Decimal(1_000_000)
        return (
            price.input_usd_per_million * Decimal(input_tokens) / million
            + price.output_usd_per_million * Decimal(output_tokens) / million
        )

    def reserve(
        self,
        *,
        reservation_id: str,
        provider: ProviderName,
        model: str,
        task: ModelTask,
    ) -> UsageReservation:
        """Reserve a conservative input/output estimate before making a paid call."""
        if not reservation_id.strip():
            raise ValueError("reservation_id is required")
        price = self._prices.get((provider, model))
        if price is None:
            raise ProviderError(f"no configured price for {provider.value}/{model}")
        estimated_input = max(1, (len(task.system_prompt) + len(task.user_prompt) + 3) // 4)
        reserve_cost = self._cost(price, estimated_input, task.max_output_tokens)
        today = self._today()
        with self._lock:
            if reservation_id in self._reservations:
                raise ProviderError("duplicate usage reservation")
            spent = sum(
                charge.charged_usd
                for charge in self._charges
                if charge.usage_date_utc == today
            )
            held = sum(
                item.reserved_usd
                for item in self._reservations.values()
                if item.usage_date_utc == today
            )
            provider_spent = sum(
                charge.charged_usd
                for charge in self._charges
                if charge.usage_date_utc == today and charge.provider == provider
            )
            provider_held = sum(
                item.reserved_usd
                for item in self._reservations.values()
                if item.usage_date_utc == today and item.provider == provider
            )
            if spent + held + reserve_cost > self._total_cap:
                raise ProviderError("daily total AI usage budget would be exceeded")
            provider_cap = self._provider_caps.get(provider)
            if (
                provider_cap is not None
                and provider_spent + provider_held + reserve_cost > provider_cap
            ):
                raise ProviderError(f"daily provider budget would be exceeded: {provider.value}")
            reservation = UsageReservation(
                reservation_id=reservation_id,
                provider=provider,
                model=model,
                estimated_input_tokens=estimated_input,
                reserved_usd=reserve_cost,
                usage_date_utc=today,
            )
            self._reservations[reservation_id] = reservation
            return reservation

    def settle(
        self,
        reservation_id: str,
        *,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> UsageCharge:
        """Replace a reservation with actual token charge, or conservative estimate."""
        with self._lock:
            reservation = self._reservations.get(reservation_id)
            if reservation is None:
                raise ProviderError("usage reservation not found")
            price = self._prices[(reservation.provider, reservation.model)]
            actual_input = (
                reservation.estimated_input_tokens if input_tokens is None else input_tokens
            )
            actual_output = 0 if output_tokens is None else output_tokens
            actual_cost = self._cost(price, actual_input, actual_output)
            today = self._today()
            spent = sum(
                charge.charged_usd
                for charge in self._charges
                if charge.usage_date_utc == today
            )
            held = sum(
                item.reserved_usd
                for key, item in self._reservations.items()
                if key != reservation_id and item.usage_date_utc == today
            )
            provider_spent = sum(
                charge.charged_usd
                for charge in self._charges
                if charge.usage_date_utc == today
                and charge.provider == reservation.provider
            )
            provider_held = sum(
                item.reserved_usd
                for key, item in self._reservations.items()
                if key != reservation_id
                and item.usage_date_utc == today
                and item.provider == reservation.provider
            )
            provider_cap = self._provider_caps.get(reservation.provider)
            budget_exceeded = spent + held + actual_cost > self._total_cap or (
                provider_cap is not None
                and provider_spent + provider_held + actual_cost > provider_cap
            )
            # A completed vendor request may already be billable. Always record
            # its actual charge, even when usage exceeds the estimate/cap.
            del self._reservations[reservation_id]
            charge = UsageCharge(
                provider=reservation.provider,
                model=reservation.model,
                input_tokens=actual_input,
                output_tokens=actual_output,
                estimated_usd=reservation.reserved_usd,
                charged_usd=actual_cost,
                usage_date_utc=reservation.usage_date_utc,
                budget_exceeded=budget_exceeded,
            )
            self._charges.append(charge)
            return charge

    def release(self, reservation_id: str) -> None:
        """Release a reservation after a failed request."""
        with self._lock:
            self._reservations.pop(reservation_id, None)

    def daily_spend(self, provider: ProviderName | None = None) -> Decimal:
        today = self._today()
        with self._lock:
            return sum(
                charge.charged_usd
                for charge in self._charges
                if charge.usage_date_utc == today
                and (provider is None or charge.provider == provider)
            )

    def outstanding_reservations(self) -> int:
        with self._lock:
            return len(self._reservations)
