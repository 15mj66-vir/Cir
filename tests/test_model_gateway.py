import json

import pytest

from akhand_arth.contracts import AgentTask, Stance
from akhand_arth.model_gateway import (
    ModelAgentRunner,
    ModelGateway,
    ModelGatewayError,
)


class Message:
    def __init__(self, content):
        self.content = content


class Choice:
    def __init__(self, content):
        self.message = Message(content)


class Response:
    def __init__(self, content):
        self.choices = [Choice(content)]


def test_available_providers_requires_key_and_model():
    gateway = ModelGateway(
        environ={
            "OPENAI_API_KEY": "test-secret",
            "AKHAND_MODEL_OPENAI": "openai/test-model",
            "AKHAND_MODEL_OLLAMA": "ollama/test-model",
        },
        completion=lambda **kwargs: Response("ok"),
    )
    assert gateway.available_providers() == [
        {"provider": "openai", "model": "openai/test-model"},
        {"provider": "ollama", "model": "ollama/test-model"},
    ]


def test_provider_request_passes_key_only_to_server_side_client():
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs)
        return Response("answer")

    gateway = ModelGateway(
        environ={"OPENAI_API_KEY": "never-print-this", "AKHAND_MODEL_OPENAI": "openai/test"},
        completion=fake_completion,
    )
    assert gateway.complete("openai", [{"role": "user", "content": "hi"}]) == "answer"
    assert calls[0]["api_key"] == "never-print-this"
    assert "never-print-this" not in repr(gateway.available_providers())


def test_missing_key_or_model_fails_closed():
    with pytest.raises(ModelGatewayError, match="credentials"):
        ModelGateway(environ={"AKHAND_MODEL_OPENAI": "openai/test"}).complete("openai", [])
    with pytest.raises(ModelGatewayError, match="model is not configured"):
        ModelGateway(environ={"OPENAI_API_KEY": "secret"}).complete("openai", [])


def test_model_runner_forces_trusted_identity_and_advisory_status():
    body = json.dumps(
        {
            "agent_id": "forged",
            "summary": "range conditions",
            "stance": "neutral",
            "confidence": 0.7,
            "evidence": ["ATR contraction"],
            "assumptions": ["bars are complete"],
            "veto": True,
            "advisory_only": False,
        }
    )
    runner = ModelAgentRunner(
        "volatility-regime", "openai",
        ModelGateway(
            environ={"OPENAI_API_KEY": "secret", "AKHAND_MODEL_OPENAI": "openai/test"},
            completion=lambda **kwargs: Response(body),
        ),
    )
    finding = runner(AgentTask(task_id="t1", objective="classify regime"))
    assert finding.agent_id == "volatility-regime"
    assert finding.advisory_only is True
    assert finding.stance is Stance.NEUTRAL
    assert finding.veto is False


def test_invalid_model_json_is_rejected():
    runner = ModelAgentRunner(
        "test", "openai",
        ModelGateway(
            environ={"OPENAI_API_KEY": "secret", "AKHAND_MODEL_OPENAI": "openai/test"},
            completion=lambda **kwargs: Response("not-json"),
        ),
    )
    with pytest.raises(ModelGatewayError, match="invalid JSON"):
        runner(AgentTask(task_id="t1", objective="test"))
