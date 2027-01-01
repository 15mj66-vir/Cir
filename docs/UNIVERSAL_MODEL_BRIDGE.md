# Universal AI Model Bridge

## Purpose
The existing Akhand Arth application remains the single product. This bridge adds a provider-neutral, server-side model gateway so specialist research agents can call approved hosted or local models through one interface.

## Implemented in this change
- `src/akhand_arth/model_gateway.py`: LiteLLM-backed provider adapter and advisory AgentFinding adapter.
- `tests/test_model_gateway.py`: offline tests with a fake completion client; no external provider calls.
- `config/model-providers.example.json`: non-secret provider configuration template.
- Supported provider IDs: OpenAI, Anthropic, Gemini, xAI, Perplexity, DeepSeek, OpenRouter, Groq, Mistral, Together AI and Ollama.
- Providers are listed as available only when the required server-side credential (if applicable) and explicit model identifier are configured.

## Install
Install the optional extra:
```bash
pip install -e ".[llm]"
```

## Server-side environment configuration
Set credentials in the deployment platform's secret manager, never in browser/mobile code, Git commits, screenshots or chat:
```bash
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
XAI_API_KEY=
PERPLEXITY_API_KEY=
DEEPSEEK_API_KEY=
OPENROUTER_API_KEY=
GROQ_API_KEY=
MISTRAL_API_KEY=
TOGETHERAI_API_KEY=
```

Set a model identifier per enabled provider. Use LiteLLM's current provider/model naming documented for the exact model you choose:
```bash
AKHAND_MODEL_OPENAI=
AKHAND_MODEL_ANTHROPIC=
AKHAND_MODEL_GEMINI=
AKHAND_MODEL_XAI=
AKHAND_MODEL_PERPLEXITY=
AKHAND_MODEL_DEEPSEEK=
AKHAND_MODEL_OPENROUTER=
AKHAND_MODEL_GROQ=
AKHAND_MODEL_MISTRAL=
AKHAND_MODEL_TOGETHER=
AKHAND_MODEL_OLLAMA=
```

Optional provider endpoint overrides use `AKHAND_BASE_URL_<PROVIDER>`. For Ollama, configure a reachable deployment-side URL, for example `AKHAND_BASE_URL_OLLAMA`; a localhost address inside a cloud container is not automatically the user's device.

## Python usage
```python
from akhand_arth.model_gateway import ModelGateway, ModelAgentRunner

gateway = ModelGateway()
runner = ModelAgentRunner(
    agent_id="independent-claude-review",
    provider="anthropic",
    gateway=gateway,
)
# Register this runner with the existing AdvisoryOrchestrator.
```

## Safety boundary
- The gateway is research/advisory only. Model output is validated into the existing immutable `AgentFinding` contract.
- Model-supplied identity, veto flags, broker commands and execution permissions are not accepted.
- No model has a broker tool or permission to bypass deterministic risk, Risk Guardian, or human approval.
- No credentials are returned by the availability listing or written to logs by this adapter.
- API keys may incur separate provider charges. Configure provider spend limits and monitor usage.
- A provider is not considered connected merely because its code adapter exists. It is connected only after credentials are securely configured and an authenticated end-to-end smoke test succeeds.

## Remaining connection steps
1. Deploy this branch to the existing application/service environment after code review and CI.
2. Add each provider key and model ID through the hosting platform's secret manager.
3. Run a smoke test for each provider and record model, latency, cost and failure result.
4. Register only validated providers as active specialist runners.
5. Keep the system in research/paper mode; no live broker route is added by this bridge.
