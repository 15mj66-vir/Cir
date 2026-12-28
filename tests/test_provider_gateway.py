import asyncio
from decimal import Decimal

import pytest

from akhand_arth.provider_gateway import (
    ModelResult,
    ModelTask,
    ProviderCircuitBreaker,
    ProviderError,
    ProviderGateway,
    ProviderName,
    ProviderStatus,
)
from akhand_arth.usage_budget import ModelPrice, SQLiteUsageBudget, UsageBudget


class FakeAdapter:
    def __init__(
        self,
        provider=ProviderName.OPENAI,
        *,
        result_provider=None,
        delay=0,
    ):
        self.provider = provider
        self.result_provider = result_provider or provider
        self.model = "test-model"
        self.delay = delay

    async def generate(self, task):
        await asyncio.sleep(self.delay)
        return ModelResult(
            provider=self.result_provider,
            model=self.model,
            text=f"analysis: {task.user_prompt}",
            latency_ms=1,
        )


def task():
    return ModelTask(task_id="t-1", purpose="research", user_prompt="Assess data quality")


def test_dispatch_returns_advisory_result():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter())
    result = asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))
    assert result.advisory_only is True
    assert result.text.endswith("Assess data quality")


def test_unconfigured_provider_fails_closed():
    with pytest.raises(ProviderError, match="not configured"):
        asyncio.run(ProviderGateway().dispatch(ProviderName.GEMINI, task()))


def test_disabled_provider_fails_closed():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter(), enabled=False)
    with pytest.raises(ProviderError, match="disabled"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))


def test_provider_timeout_is_bounded():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter(delay=0.05), timeout_seconds=0.001)
    with pytest.raises(ProviderError, match="timed out"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))


def test_health_does_not_claim_live_connectivity():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter())
    status = gateway.health()[0]
    assert status.status == ProviderStatus.READY
    assert "not verified" in status.detail


def test_provider_identity_mismatch_is_rejected():
    gateway = ProviderGateway()
    gateway.register(
        FakeAdapter(
            provider=ProviderName.OPENAI,
            result_provider=ProviderName.GEMINI,
        )
    )
    with pytest.raises(ProviderError, match="identity/safety"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))


def test_parallel_dispatch_preserves_order_and_isolates_provider_failure():
    gateway = ProviderGateway(max_concurrency=2)
    gateway.register(FakeAdapter(provider=ProviderName.OPENAI))
    outcomes = asyncio.run(
        gateway.dispatch_many(
            [ProviderName.OPENAI, ProviderName.GEMINI],
            task(),
        )
    )
    assert [item.provider for item in outcomes] == [
        ProviderName.OPENAI,
        ProviderName.GEMINI,
    ]
    assert outcomes[0].result is not None
    assert outcomes[0].error is None
    assert outcomes[1].result is None
    assert outcomes[1].error == "provider is not configured: gemini"


def test_parallel_dispatch_rejects_duplicate_providers():
    gateway = ProviderGateway()
    with pytest.raises(ValueError, match="unique"):
        asyncio.run(
            gateway.dispatch_many(
                [ProviderName.OPENAI, ProviderName.OPENAI],
                task(),
            )
        )


def test_gateway_concurrency_limit_is_bounded():
    with pytest.raises(ValueError, match=r"\[1, 32\]"):
        ProviderGateway(max_concurrency=33)


def test_dispatch_enforces_and_settles_usage_budget():
    ledger = UsageBudget(
        prices={(ProviderName.OPENAI, "test-model"): ModelPrice(Decimal(1), Decimal(2))},
        daily_total_cap_usd=Decimal(1),
    )
    gateway = ProviderGateway(usage_budget=ledger)
    gateway.register(FakeAdapter())
    result = asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))
    assert result.usage_cost_usd is not None
    assert result.budget_exceeded is False
    assert ledger.outstanding_reservations() == 0
    assert ledger.daily_spend() > 0


def test_dispatch_fails_before_provider_call_when_budget_is_too_low():
    ledger = UsageBudget(
        prices={(ProviderName.OPENAI, "test-model"): ModelPrice(Decimal(1), Decimal(2))},
        daily_total_cap_usd=Decimal("0.000001"),
    )
    gateway = ProviderGateway(usage_budget=ledger)
    adapter = FakeAdapter()
    gateway.register(adapter)
    with pytest.raises(ProviderError, match="budget"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))
    assert ledger.outstanding_reservations() == 0


def test_circuit_breaker_opens_after_repeated_failures_and_allows_one_probe():
    now = [100.0]
    breaker = ProviderCircuitBreaker(
        failure_threshold=2,
        cooldown_seconds=10,
        clock=lambda: now[0],
    )
    breaker.record_failure(ProviderName.OPENAI)
    breaker.record_failure(ProviderName.OPENAI)
    with pytest.raises(ProviderError, match="circuit is open"):
        breaker.before_call(ProviderName.OPENAI)
    now[0] = 111.0
    breaker.before_call(ProviderName.OPENAI)
    with pytest.raises(ProviderError, match="circuit is open"):
        breaker.before_call(ProviderName.OPENAI)
    breaker.record_success(ProviderName.OPENAI)
    breaker.before_call(ProviderName.OPENAI)


def test_gateway_circuit_breaker_stops_repeated_provider_failures():
    breaker = ProviderCircuitBreaker(failure_threshold=1, cooldown_seconds=60)
    gateway = ProviderGateway(circuit_breaker=breaker)
    gateway.register(FakeAdapter(delay=0.05), timeout_seconds=0.001)
    with pytest.raises(ProviderError, match="timed out"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))
    with pytest.raises(ProviderError, match="circuit is open"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))


def _budgeted_gateway(cap, breaker=None, adapter=None, timeout=1.0):
    ledger = UsageBudget(
        prices={(ProviderName.OPENAI, "test-model"): ModelPrice(Decimal(1), Decimal(2))},
        daily_total_cap_usd=Decimal(cap),
    )
    gateway = ProviderGateway(usage_budget=ledger, circuit_breaker=breaker)
    gateway.register(adapter or FakeAdapter(), timeout_seconds=timeout)
    return gateway, ledger


def test_budget_refusal_does_not_lock_the_provider_forever():
    now = [0.0]
    breaker = ProviderCircuitBreaker(failure_threshold=1, cooldown_seconds=10, clock=lambda: now[0])
    breaker.record_failure(ProviderName.OPENAI)
    now[0] = 11.0
    poor, _ = _budgeted_gateway("0.000001", breaker)
    with pytest.raises(ProviderError, match="budget"):
        asyncio.run(poor.dispatch(ProviderName.OPENAI, task()))
    funded, _ = _budgeted_gateway("1", breaker)
    assert asyncio.run(funded.dispatch(ProviderName.OPENAI, task())).text


def test_timed_out_call_is_charged_because_the_vendor_may_bill_it():
    gateway, ledger = _budgeted_gateway("1", adapter=FakeAdapter(delay=0.05), timeout=0.001)
    with pytest.raises(ProviderError, match="timed out"):
        asyncio.run(gateway.dispatch(ProviderName.OPENAI, task()))
    assert ledger.outstanding_reservations() == 0
    assert ledger.daily_spend() > 0



def test_cancelled_provider_call_is_conservatively_settled():
    async def scenario():
        started = asyncio.Event()
        never = asyncio.Event()

        class WaitingAdapter(FakeAdapter):
            async def generate(self, task):
                started.set()
                await never.wait()
                return await super().generate(task)

        gateway, ledger = _budgeted_gateway("1", adapter=WaitingAdapter())
        pending = asyncio.create_task(gateway.dispatch(ProviderName.OPENAI, task()))
        await started.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert ledger.outstanding_reservations() == 0
        assert ledger.daily_spend() > 0

    asyncio.run(scenario())

def test_cancellation_releases_half_open_probe_for_a_later_attempt():
    now = [0.0]
    breaker = ProviderCircuitBreaker(
        failure_threshold=1,
        cooldown_seconds=10,
        clock=lambda: now[0],
    )
    breaker.record_failure(ProviderName.OPENAI)
    now[0] = 11.0
    gateway = ProviderGateway(circuit_breaker=breaker)

    class WaitingAdapter(FakeAdapter):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def generate(self, task):
            self.started.set()
            await self.release.wait()
            return await super().generate(task)

    adapter = WaitingAdapter()
    gateway.register(adapter)

    async def scenario():
        pending = asyncio.create_task(gateway.dispatch(ProviderName.OPENAI, task()))
        await adapter.started.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        adapter.release.set()
        result = await gateway.dispatch(ProviderName.OPENAI, task())
        assert result.advisory_only is True

    asyncio.run(scenario())

def test_cancelled_provider_call_is_settled_in_durable_usage_ledger(tmp_path):
    database = str(tmp_path / "cancelled-provider.sqlite3")
    prices = {(ProviderName.OPENAI, "test-model"): ModelPrice(Decimal(1), Decimal(2))}
    ledger = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )

    class WaitingAdapter(FakeAdapter):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def generate(self, task):
            self.started.set()
            await self.release.wait()
            return await super().generate(task)

    adapter = WaitingAdapter()
    gateway = ProviderGateway(usage_budget=ledger)
    gateway.register(adapter)

    async def scenario():
        pending = asyncio.create_task(gateway.dispatch(ProviderName.OPENAI, task()))
        await adapter.started.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending

    asyncio.run(scenario())

    recovered = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )
    assert recovered.outstanding_reservations() == 0
    assert recovered.daily_spend() > 0
