import asyncio

import pytest

from akhand_arth.provider_adapters import (
    AnthropicMessagesAdapter,
    GeminiGenerateContentAdapter,
    OpenAIResponsesAdapter,
    PerplexityAgentAdapter,
    UrllibJsonTransport,
    XAIResponsesAdapter,
)
from akhand_arth.provider_gateway import ModelTask, ProviderError, ProviderName


class FakeTransport:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, *, headers, payload, timeout_seconds):
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "payload": payload,
                "timeout_seconds": timeout_seconds,
            }
        )
        return self.response


def task():
    return ModelTask(
        task_id="adapter-test",
        purpose="provider adapter test",
        system_prompt="Be concise",
        user_prompt="Check this data",
    )


def test_openai_responses_adapter_maps_text_and_usage():
    transport = FakeTransport(
        {
            "id": "resp_123",
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "OpenAI result"}],
                }
            ],
            "usage": {"input_tokens": 11, "output_tokens": 7},
        }
    )
    adapter = OpenAIResponsesAdapter(
        api_key="test-secret", model="test-model", transport=transport
    )
    result = asyncio.run(adapter.generate(task()))
    assert result.provider == ProviderName.OPENAI
    assert result.text == "OpenAI result"
    assert result.input_tokens == 11
    assert transport.calls[0]["headers"]["Authorization"] == "Bearer test-secret"
    assert transport.calls[0]["payload"]["instructions"] == "Be concise"


def test_anthropic_messages_adapter_maps_text_and_usage():
    transport = FakeTransport(
        {
            "id": "msg_123",
            "content": [{"type": "text", "text": "Claude result"}],
            "usage": {"input_tokens": 9, "output_tokens": 5},
        }
    )
    adapter = AnthropicMessagesAdapter(
        api_key="test-secret", model="claude-test", transport=transport
    )
    result = asyncio.run(adapter.generate(task()))
    assert result.provider == ProviderName.ANTHROPIC
    assert result.text == "Claude result"
    assert transport.calls[0]["headers"]["x-api-key"] == "test-secret"
    assert transport.calls[0]["payload"]["system"] == "Be concise"


def test_gemini_adapter_maps_candidates_and_usage():
    transport = FakeTransport(
        {
            "responseId": "gem_123",
            "candidates": [
                {"content": {"parts": [{"text": "Gemini result"}]}}
            ],
            "usageMetadata": {
                "promptTokenCount": 13,
                "candidatesTokenCount": 6,
            },
        }
    )
    adapter = GeminiGenerateContentAdapter(
        api_key="test-secret", model="gemini-test", transport=transport
    )
    result = asyncio.run(adapter.generate(task()))
    assert result.provider == ProviderName.GEMINI
    assert result.text == "Gemini result"
    assert result.output_tokens == 6
    assert transport.calls[0]["headers"]["x-goog-api-key"] == "test-secret"


def test_grok_uses_its_own_responses_endpoint():
    transport = FakeTransport(
        {
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "Grok result"}],
                }
            ]
        }
    )
    adapter = XAIResponsesAdapter(
        api_key="test-secret", model="grok-test", transport=transport
    )
    result = asyncio.run(adapter.generate(task()))
    assert result.provider == ProviderName.GROK
    assert result.text == "Grok result"
    assert transport.calls[0]["url"] == "https://api.x.ai/v1/responses"


def test_adapters_reject_empty_credentials():
    with pytest.raises(ValueError, match="required"):
        OpenAIResponsesAdapter(api_key="", model="model", transport=FakeTransport({}))


def test_openai_adapter_rejects_non_text_response():
    adapter = OpenAIResponsesAdapter(
        api_key="test-secret",
        model="test-model",
        transport=FakeTransport({"output": []}),
    )
    with pytest.raises(ProviderError, match="no text output"):
        asyncio.run(adapter.generate(task()))



def test_perplexity_agent_adapter_maps_output_and_uses_agent_endpoint():
    transport = FakeTransport(
        {
            "id": "pplx_123",
            "model": "perplexity/test-model",
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "Perplexity result"}],
                }
            ],
            "usage": {"input_tokens": 17, "output_tokens": 8},
        }
    )
    adapter = PerplexityAgentAdapter(
        api_key="test-secret", model="perplexity/test-model", transport=transport
    )
    result = asyncio.run(adapter.generate(task()))
    assert result.provider == ProviderName.PERPLEXITY
    assert result.text == "Perplexity result"
    assert result.input_tokens == 17
    assert transport.calls[0]["url"] == "https://api.perplexity.ai/v1/agent"
    assert transport.calls[0]["payload"]["instructions"] == "Be concise"



def test_transport_rejects_non_allowlisted_or_non_https_endpoints():
    transport = UrllibJsonTransport()
    with pytest.raises(ProviderError, match="not allowlisted"):
        transport.post(
            "http://api.openai.com/v1/responses",
            headers={},
            payload={},
            timeout_seconds=1,
        )
    with pytest.raises(ProviderError, match="not allowlisted"):
        transport.post(
            "https://example.com/v1/responses",
            headers={},
            payload={},
            timeout_seconds=1,
        )


def test_from_env_requires_server_side_credential(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="missing server-side credential"):
        OpenAIResponsesAdapter.from_env(
            model="test-model",
            env_var="OPENAI_API_KEY",
            transport=FakeTransport({}),
        )
