"""Deterministic in-process usage budget guard for advisory model calls.

Prices and caps are deployment-supplied configuration, not vendor price claims.
The in-memory ledger is suitable for tests and single-process paper environments;
production multi-worker deployments must replace it with an atomic durable ledger.
"""
from __future__ import annotations

from contextlib import closing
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
            if input_tokens is None or output_tokens is None:
                # Usage is unknown, so charge at least the full reservation.
                actual_cost = max(actual_cost, reservation.reserved_usd)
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


def _decimal_sum(connection, query: str, values: tuple[str, ...]) -> Decimal:
    """Add money exactly: SQLite's SUM uses floats, which can wrongly cross a cap."""
    return sum((Decimal(row[0]) for row in connection.execute(query, values)), Decimal(0))


class SQLiteUsageBudget(UsageBudget):
    """Durable, cross-process usage ledger backed by SQLite transactions.

    The database stores token counts and charges only; provider credentials are
    never persisted. Use a local durable volume and regular backups in production.
    """

    def __init__(
        self,
        database_path: str,
        *,
        prices: dict[tuple[ProviderName, str], ModelPrice],
        daily_total_cap_usd: Decimal,
        daily_provider_caps_usd: dict[ProviderName, Decimal] | None = None,
    ) -> None:
        import sqlite3

        if not database_path or database_path == ":memory:":
            raise ValueError("SQLite usage budget requires a persistent database path")
        super().__init__(
            prices=prices,
            daily_total_cap_usd=daily_total_cap_usd,
            daily_provider_caps_usd=daily_provider_caps_usd,
        )
        self._database_path = database_path
        with closing(sqlite3.connect(self._database_path, timeout=30)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            with connection:
                # SQLite DDL is not implicitly transactional in modern Python.
                # Explicitly begin so a later schema failure rolls back earlier DDL.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS usage_reservations (
                        reservation_id TEXT PRIMARY KEY,
                        provider TEXT NOT NULL,
                        model TEXT NOT NULL,
                        estimated_input_tokens INTEGER NOT NULL,
                        reserved_usd TEXT NOT NULL,
                        usage_date_utc TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS usage_charges (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        provider TEXT NOT NULL,
                        model TEXT NOT NULL,
                        input_tokens INTEGER NOT NULL,
                        output_tokens INTEGER NOT NULL,
                        estimated_usd TEXT NOT NULL,
                        charged_usd TEXT NOT NULL,
                        usage_date_utc TEXT NOT NULL,
                        budget_exceeded INTEGER NOT NULL
                    )
                    """
                )

    def _connect(self):
        import sqlite3

        connection = sqlite3.connect(
            self._database_path,
            timeout=30,
            isolation_level=None,
        )
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    def reserve(
        self,
        *,
        reservation_id: str,
        provider: ProviderName,
        model: str,
        task: ModelTask,
    ) -> UsageReservation:
        if not reservation_id.strip():
            raise ValueError("reservation_id is required")
        price = self._prices.get((provider, model))
        if price is None:
            raise ProviderError(f"no configured price for {provider.value}/{model}")
        estimated_input = max(
            1, (len(task.system_prompt) + len(task.user_prompt) + 3) // 4
        )
        reserve_cost = self._cost(price, estimated_input, task.max_output_tokens)
        today = self._today()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            duplicate = connection.execute(
                "SELECT 1 FROM usage_reservations WHERE reservation_id = ?",
                (reservation_id,),
            ).fetchone()
            if duplicate:
                connection.rollback()
                raise ProviderError("duplicate usage reservation")
            spent = _decimal_sum(
                connection,
                "SELECT charged_usd "
                "FROM usage_charges WHERE usage_date_utc = ?",
                (today.isoformat(),),
            )
            held = _decimal_sum(
                connection,
                "SELECT reserved_usd "
                "FROM usage_reservations WHERE usage_date_utc = ?",
                (today.isoformat(),),
            )
            provider_spent = _decimal_sum(
                connection,
                "SELECT charged_usd "
                "FROM usage_charges WHERE usage_date_utc = ? AND provider = ?",
                (today.isoformat(), provider.value),
            )
            provider_held = _decimal_sum(
                connection,
                "SELECT reserved_usd "
                "FROM usage_reservations WHERE usage_date_utc = ? AND provider = ?",
                (today.isoformat(), provider.value),
            )
            provider_cap = self._provider_caps.get(provider)
            if spent + held + reserve_cost > self._total_cap:
                connection.rollback()
                raise ProviderError("daily total AI usage budget would be exceeded")
            if (
                provider_cap is not None
                and provider_spent
                + provider_held
                + reserve_cost
                > provider_cap
            ):
                connection.rollback()
                raise ProviderError(
                    f"daily provider budget would be exceeded: {provider.value}"
                )
            connection.execute(
                """
                INSERT INTO usage_reservations
                (reservation_id, provider, model, estimated_input_tokens,
                 reserved_usd, usage_date_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    reservation_id,
                    provider.value,
                    model,
                    estimated_input,
                    str(reserve_cost),
                    today.isoformat(),
                ),
            )
            connection.commit()
        return UsageReservation(
            reservation_id=reservation_id,
            provider=provider,
            model=model,
            estimated_input_tokens=estimated_input,
            reserved_usd=reserve_cost,
            usage_date_utc=today,
        )

    def settle(
        self,
        reservation_id: str,
        *,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> UsageCharge:
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT provider, model, estimated_input_tokens, reserved_usd,
                       usage_date_utc
                FROM usage_reservations WHERE reservation_id = ?
                """,
                (reservation_id,),
            ).fetchone()
            if row is None:
                connection.rollback()
                raise ProviderError("usage reservation not found")
            provider = ProviderName(row[0])
            model = row[1]
            estimated_input = int(row[2])
            reserved_usd = Decimal(row[3])
            usage_date = date.fromisoformat(row[4])
            price = self._prices.get((provider, model))
            if price is None:
                connection.rollback()
                raise ProviderError("configured model price missing during settlement")
            actual_input = estimated_input if input_tokens is None else input_tokens
            actual_output = 0 if output_tokens is None else output_tokens
            actual_cost = self._cost(price, actual_input, actual_output)
            if input_tokens is None or output_tokens is None:
                # Usage is unknown, so charge at least the full reservation.
                actual_cost = max(actual_cost, reserved_usd)
            today = self._today()
            spent = _decimal_sum(
                connection,
                "SELECT charged_usd "
                "FROM usage_charges WHERE usage_date_utc = ?",
                (today.isoformat(),),
            )
            held = _decimal_sum(
                connection,
                "SELECT reserved_usd "
                "FROM usage_reservations WHERE usage_date_utc = ? AND reservation_id != ?",
                (today.isoformat(), reservation_id),
            )
            provider_spent = _decimal_sum(
                connection,
                "SELECT charged_usd "
                "FROM usage_charges WHERE usage_date_utc = ? AND provider = ?",
                (today.isoformat(), provider.value),
            )
            provider_held = _decimal_sum(
                connection,
                "SELECT reserved_usd "
                "FROM usage_reservations WHERE usage_date_utc = ? "
                "AND provider = ? AND reservation_id != ?",
                (today.isoformat(), provider.value, reservation_id),
            )
            provider_cap = self._provider_caps.get(provider)
            exceeded = spent + held + actual_cost > self._total_cap
            if provider_cap is not None:
                exceeded = exceeded or (
                    provider_spent
                    + provider_held
                    + actual_cost
                    > provider_cap
                )
            connection.execute(
                """
                INSERT INTO usage_charges
                (provider, model, input_tokens, output_tokens, estimated_usd,
                 charged_usd, usage_date_utc, budget_exceeded)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    provider.value,
                    model,
                    actual_input,
                    actual_output,
                    str(reserved_usd),
                    str(actual_cost),
                    usage_date.isoformat(),
                    int(exceeded),
                ),
            )
            connection.execute(
                "DELETE FROM usage_reservations WHERE reservation_id = ?",
                (reservation_id,),
            )
            connection.commit()
        return UsageCharge(
            provider=provider,
            model=model,
            input_tokens=actual_input,
            output_tokens=actual_output,
            estimated_usd=reserved_usd,
            charged_usd=actual_cost,
            usage_date_utc=usage_date,
            budget_exceeded=exceeded,
        )

    def release(self, reservation_id: str) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                "DELETE FROM usage_reservations WHERE reservation_id = ?",
                (reservation_id,),
            )

    def daily_spend(self, provider: ProviderName | None = None) -> Decimal:
        with closing(self._connect()) as connection:
            if provider is None:
                row = _decimal_sum(
                    connection,
                    "SELECT charged_usd "
                    "FROM usage_charges WHERE usage_date_utc = ?",
                    (self._today().isoformat(),),
                )
            else:
                row = _decimal_sum(
                    connection,
                    "SELECT charged_usd "
                    "FROM usage_charges WHERE usage_date_utc = ? AND provider = ?",
                    (self._today().isoformat(), provider.value),
                )
        return row

    def outstanding_reservations(self) -> int:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM usage_reservations"
            ).fetchone()
        return int(row[0])
