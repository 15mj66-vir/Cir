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
    from decimal import Decimal
    from akhand_arth.provider_gateway import ProviderGateway, ProviderName
    from akhand_arth.usage_budget import ModelPrice, SQLiteUsageBudget

    # Prices must be configured from the account's current vendor contract.
    usage_budget = SQLiteUsageBudget(
        database_path="/var/lib/akhand-arth/usage.sqlite3",
        prices={
            (ProviderName.OPENAI, OPENAI_MODEL): ModelPrice(
                input_usd_per_million=Decimal(OPENAI_INPUT_USD_PER_MILLION),
                output_usd_per_million=Decimal(OPENAI_OUTPUT_USD_PER_MILLION),
            ),
        },
        daily_total_cap_usd=Decimal(DAILY_AI_BUDGET_USD),
    )
    gateway = ProviderGateway(max_concurrency=4, usage_budget=usage_budget)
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

OPENAI_MODEL, CLAUDE_MODEL, GEMINI_MODEL, GROK_MODEL, PERPLEXITY_MODEL, price values, and daily caps are deployment configuration values, not built-in defaults. Add a price entry for every provider/model enabled in production.

## Safety and deployment gates

1. The HTTP transport permits HTTPS only and uses a fixed provider-host allowlist.
2. Provider errors are sanitized; response bodies and credentials are not copied into error messages.
3. Dispatch has per-provider timeouts and a bounded fan-out concurrency setting.
4. Fan-out preserves provider order and isolates one provider's failure from other results.
5. Every model response is validated as advisory-only. The deterministic risk engine and human Yes/No gate remain authoritative.
6. Unit tests use an injected fake transport; they do not call paid APIs.
7. registered or ready does not mean connected. Live connectivity requires a separately authorized authenticated smoke test with server-side credentials.
8. Do not send broker credentials, account numbers, personal data, or licensed exchange data to a model provider unless the applicable contract, data rights, and privacy controls have been reviewed.

## Usage budgets

The gateway can reserve a conservative estimated cost before a call, reject calls that exceed configured daily caps, and settle the reservation using returned token usage. Actual completed-call charges are always recorded, including when provider usage exceeds the estimate; the returned result flags `budget_exceeded` so the operator can stop further calls. Missing usage fields use a conservative input estimate. `UsageBudget` is an in-memory test implementation. `SQLiteUsageBudget` persists reservations and charges in SQLite and uses write transactions to coordinate budget reservations across processes on a shared local database. Deploy it on a durable local volume, back it up, and reconcile it against vendor invoices. The circuit breaker remains process-local; multi-instance deployments should move breaker state to a shared coordination store. Prices are supplied by deployment configuration; no vendor price is hard-coded.

## Remaining work

- Move circuit-breaker state to a shared coordination store for multi-instance deployments.
- Add provider rate-limit aware retry policy with bounded retries. Circuit breaker now opens after configured repeated failures and allows one half-open probe after cooldown.
- Add provider circuit breakers, retry policy for transient errors, request correlation, and redacted operational telemetry.
- Add a deployment integration point in the actual hosting environment. Repository code alone does not connect a vendor account.
- Run opt-in live smoke tests only after the user configures credentials in the secret manager and confirms any billable calls.

## Official API references

- OpenAI Responses API: https://developers.openai.com/api/docs/guides/text
- Anthropic Messages API: https://platform.claude.com/docs/en/api/messages/create
- Gemini generateContent REST API: https://ai.google.dev/api/generate-content
- xAI Responses API: https://docs.x.ai/developers/rest-api-reference/inference/responses
- Perplexity Agent API: https://docs.perplexity.ai/api-reference/agent-post
