"""Minimal HTTP transport and first-party model provider adapters.

Credentials are supplied by the hosting runtime, never by task prompts. Tests inject
a fake transport and never make paid network calls.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Mapping
from typing import ClassVar, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .provider_gateway import ModelResult, ModelTask, ProviderError, ProviderName


class JsonTransport(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_seconds: float,
    ) -> Mapping[str, object]: ...


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class UrllibJsonTransport:
    """Small stdlib JSON POST client with a fixed-host allowlist."""

    ALLOWED_HOSTS: ClassVar[frozenset[str]] = frozenset(
        {
            "api.openai.com",
            "api.anthropic.com",
            "generativelanguage.googleapis.com",
            "api.x.ai",
            "api.perplexity.ai",
        }
    )

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_seconds: float,
    ) -> Mapping[str, object]:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in self.ALLOWED_HOSTS:
            raise ProviderError("provider endpoint is not allowlisted")
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with build_opener(_NoRedirectHandler).open(
                request, timeout=min(timeout_seconds, 25)
            ) as response:
                decoded = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            # Never return response bodies: providers may echo sensitive request data.
            raise ProviderError(f"provider returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise ProviderError("provider transport failed") from exc
        if not isinstance(decoded, dict):
            raise ProviderError("provider returned an invalid JSON object")
        return decoded


class _HttpAdapter:
    provider: ProviderName
    model: str
    api_key: str
    transport: JsonTransport

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        transport: JsonTransport | None = None,
    ) -> None:
        if not api_key.strip() or not model.strip():
            raise ValueError("api_key and model are required")
        self.api_key = api_key
        self.model = model
        self.transport = transport or UrllibJsonTransport()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(provider={self.provider.value!r}, model={self.model!r})"

    @classmethod
    def from_env(
        cls,
        *,
        model: str,
        env_var: str,
        transport: JsonTransport | None = None,
    ):
        api_key = os.environ.get(env_var, "")
        if not api_key:
            raise ProviderError(f"missing server-side credential: {env_var}")
        return cls(api_key=api_key, model=model, transport=transport)

    async def _post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        task: ModelTask,
    ) -> tuple[Mapping[str, object], int]:
        started = time.monotonic()
        response = await asyncio.to_thread(
            self.transport.post,
            url,
            headers=headers,
            payload=payload,
            timeout_seconds=45,
        )
        return response, max(0, int((time.monotonic() - started) * 1000))


def _openai_text(response: Mapping[str, object]) -> str:
    output = response.get("output")
    chunks: list[str] = []
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            content = item.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "output_text":
                        value = block.get("text")
                        if isinstance(value, str):
                            chunks.append(value)
    text = "".join(chunks)
    if not text:
        raise ProviderError("provider response contained no text output")
    return text


class OpenAIResponsesAdapter(_HttpAdapter):
    provider = ProviderName.OPENAI
    endpoint = "https://api.openai.com/v1/responses"

    async def generate(self, task: ModelTask) -> ModelResult:
        payload: dict[str, object] = {
            "model": self.model,
            "input": task.user_prompt,
            "max_output_tokens": task.max_output_tokens,
        }
        if task.system_prompt:
            payload["instructions"] = task.system_prompt
        response, latency = await self._post(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            payload=payload,
            task=task,
        )
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return ModelResult(
            provider=self.provider,
            model=self.model,
            text=_openai_text(response),
            request_id=response.get("id") if isinstance(response.get("id"), str) else None,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            latency_ms=latency,
        )


class XAIResponsesAdapter(OpenAIResponsesAdapter):
    provider = ProviderName.GROK
    endpoint = "https://api.x.ai/v1/responses"


class AnthropicMessagesAdapter(_HttpAdapter):
    provider = ProviderName.ANTHROPIC
    endpoint = "https://api.anthropic.com/v1/messages"
    api_version = "2023-06-01"

    async def generate(self, task: ModelTask) -> ModelResult:
        payload: dict[str, object] = {
            "model": self.model,
            "max_tokens": task.max_output_tokens,
            "messages": [{"role": "user", "content": task.user_prompt}],
        }
        if task.system_prompt:
            payload["system"] = task.system_prompt
        response, latency = await self._post(
            self.endpoint,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": self.api_version,
            },
            payload=payload,
            task=task,
        )
        content = response.get("content")
        chunks = (
            [
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            if isinstance(content, list)
            else []
        )
        text = "".join(value for value in chunks if isinstance(value, str))
        if not text:
            raise ProviderError("provider response contained no text output")
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return ModelResult(
            provider=self.provider,
            model=self.model,
            text=text,
            request_id=response.get("id") if isinstance(response.get("id"), str) else None,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            latency_ms=latency,
        )


class GeminiGenerateContentAdapter(_HttpAdapter):
    provider = ProviderName.GEMINI
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    async def generate(self, task: ModelTask) -> ModelResult:
        prompt = f"{task.system_prompt}\n\n{task.user_prompt}".strip()
        payload: dict[str, object] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": task.max_output_tokens},
        }
        response, latency = await self._post(
            self.endpoint.format(model=self.model),
            headers={"x-goog-api-key": self.api_key},
            payload=payload,
            task=task,
        )
        candidates = response.get("candidates")
        chunks: list[str] = []
        if isinstance(candidates, list):
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                content = candidate.get("content")
                parts = content.get("parts") if isinstance(content, dict) else None
                if isinstance(parts, list):
                    chunks.extend(
                        part.get("text", "")
                        for part in parts
                        if isinstance(part, dict) and isinstance(part.get("text"), str)
                    )
        text = "".join(chunks)
        if not text:
            raise ProviderError("provider response contained no text output")
        usage = response.get("usageMetadata")
        usage = usage if isinstance(usage, dict) else {}
        return ModelResult(
            provider=self.provider,
            model=self.model,
            text=text,
            request_id=response.get("responseId")
            if isinstance(response.get("responseId"), str)
            else None,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
            latency_ms=latency,
        )


class PerplexityAgentAdapter(_HttpAdapter):
    """Perplexity's Agent API; response text uses the Responses output envelope."""

    provider = ProviderName.PERPLEXITY
    endpoint = "https://api.perplexity.ai/v1/agent"

    async def generate(self, task: ModelTask) -> ModelResult:
        payload: dict[str, object] = {
            "model": self.model,
            "input": task.user_prompt,
            "max_output_tokens": task.max_output_tokens,
        }
        if task.system_prompt:
            payload["instructions"] = task.system_prompt
        response, latency = await self._post(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            payload=payload,
            task=task,
        )
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return ModelResult(
            provider=self.provider,
            model=response.get("model") if isinstance(response.get("model"), str) else self.model,
            text=_openai_text(response),
            request_id=response.get("id") if isinstance(response.get("id"), str) else None,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            latency_ms=latency,
        )
