import asyncio

import pytest

from akhand_arth.provider_gateway import (
    ModelResult,
    ModelTask,
    ProviderError,
    ProviderGateway,
    ProviderName,
    ProviderStatus,
)


class FakeAdapter:
    def __init__(self, provider=ProviderName.OPENAI, *, delay=0):
        self.provider = provider
        self.model = "test-model"
        self.delay = delay

    async def generate(self, task):
        await asyncio.sleep(self.delay)
        return ModelResult(
            provider=self.provider,
            model=self.model,
            text=f"analysis: {task.user_prompt}",
            latency_ms=1,
        )


def task():
    return ModelTask(task_id="t-1", purpose="research", user_prompt="Assess data quality")


@pytest.mark.asyncio
async def test_dispatch_returns_advisory_result():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter())
    result = await gateway.dispatch(ProviderName.OPENAI, task())
    assert result.advisory_only is True
    assert result.text.endswith("Assess data quality")


@pytest.mark.asyncio
async def test_unconfigured_provider_fails_closed():
    with pytest.raises(ProviderError, match="not configured"):
        await ProviderGateway().dispatch(ProviderName.GEMINI, task())


@pytest.mark.asyncio
async def test_disabled_provider_fails_closed():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter(), enabled=False)
    with pytest.raises(ProviderError, match="disabled"):
        await gateway.dispatch(ProviderName.OPENAI, task())


@pytest.mark.asyncio
async def test_provider_timeout_is_bounded():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter(delay=0.05), timeout_seconds=0.001)
    with pytest.raises(ProviderError, match="timed out"):
        await gateway.dispatch(ProviderName.OPENAI, task())


def test_health_does_not_claim_live_connectivity():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter())
    status = gateway.health()[0]
    assert status.status == ProviderStatus.READY
    assert "not verified" in status.detail


@pytest.mark.asyncio
async def test_provider_identity_mismatch_is_rejected():
    gateway = ProviderGateway()
    gateway.register(FakeAdapter(provider=ProviderName.GEMINI))
    with pytest.raises(ProviderError, match="identity/safety"):
        await gateway.dispatch(ProviderName.OPENAI, task())
