# Provider Integration — Current Engineering Status

## Implemented adapter contracts

The provider gateway and HTTP adapters are advisory-only. They do not have broker permissions and cannot approve or place orders.

| Provider | Adapter | Endpoint family | Credential environment variable |
|---|---|---|---|
| OpenAI | OpenAIResponsesAdapter | Responses API | OPENAI_API_KEY |
| Anthropic Claude | AnthropicMessagesAdapter | Messages API | ANTHROPIC_API_KEY |
| Google Gemini | GeminiGenerateContentAdapter | generateContent | GEMINI_API_KEY |
| xAI Grok | XAIResponsesAdapter | Responses API | XAI_API_KEY |
| Perplexity | PerplexityAgentAdapter | Agent API | PERPLEXITY_API_KEY |

Model names are deliberately explicit constructor inputs. Do not assume a model ID, account entitlement, quota, or free tier.

## Runtime registration example

The hosting runtime must inject credentials into server-side environment variables or a managed secret store. Never place keys in source files, browser code, prompts, issue comments, logs, or this repository.

    from akhand_arth.provider_adapters import (
        AnthropicMessagesAdapter,
        GeminiGenerateContentAdapter,
        OpenAIResponsesAdapter,
        PerplexityAgentAdapter,
        XAIResponsesAdapter,
    )
    from akhand_arth.provider_gateway import ProviderGateway

    gateway = ProviderGateway(max_concurrency=4)
    gateway.register(
        OpenAIResponsesAdapter.from_env(model=OPENAI_MODEL, env_var="OPENAI_API_KEY")
    )
    gateway.register(
        AnthropicMessagesAdapter.from_env(model=CLAUDE_MODEL, env_var="ANTHROPIC_API_KEY")
    )
    gateway.register(
        GeminiGenerateContentAdapter.from_env(model=GEMINI_MODEL, env_var="GEMINI_API_KEY")
    )
    gateway.register(
        XAIResponsesAdapter.from_env(model=GROK_MODEL, env_var="XAI_API_KEY")
    )
    gateway.register(
        PerplexityAgentAdapter.from_env(
            model=PERPLEXITY_MODEL, env_var="PERPLEXITY_API_KEY"
        )
    )

OPENAI_MODEL, CLAUDE_MODEL, GEMINI_MODEL, and GROK_MODEL above are deployment configuration values, not built-in defaults.

## Safety and deployment gates

1. The HTTP transport permits HTTPS only and uses a fixed provider-host allowlist.
2. Provider errors are sanitized; response bodies and credentials are not copied into error messages.
3. Dispatch has per-provider timeouts and a bounded fan-out concurrency setting.
4. Fan-out preserves provider order and isolates one provider's failure from other results.
5. Every model response is validated as advisory-only. The deterministic risk engine and human Yes/No gate remain authoritative.
6. Unit tests use an injected fake transport; they do not call paid APIs.
7. registered or ready does not mean connected. Live connectivity requires a separately authorized authenticated smoke test with server-side credentials.
8. Do not send broker credentials, account numbers, personal data, or licensed exchange data to a model provider unless the applicable contract, data rights, and privacy controls have been reviewed.

## Remaining work

- Add provider-level spend limits, cost metering, and rate-limit aware retry behavior before production fan-out.
- Add usage/cost metering and provider-level spend limits before enabling parallel calls in production.
- Add provider circuit breakers, retry policy for transient errors, request correlation, and redacted operational telemetry.
- Add a deployment integration point in the actual hosting environment. Repository code alone does not connect a vendor account.
- Run opt-in live smoke tests only after the user configures credentials in the secret manager and confirms any billable calls.

## Official API references

- OpenAI Responses API: https://developers.openai.com/api/docs/guides/text
- Anthropic Messages API: https://platform.claude.com/docs/en/api/messages/create
- Gemini generateContent REST API: https://ai.google.dev/api/generate-content
- xAI Responses API: https://docs.x.ai/developers/rest-api-reference/inference/responses
- Perplexity Agent API: https://docs.perplexity.ai/api-reference/agent-post
