"""Runs against the real CrewAI package with an offline fake model: no key, no cost."""

import json
import os

import pytest

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
pytest.importorskip("crewai")

from crewai import BaseLLM  # noqa: E402

from akhand_arth.agent_registry import build_initial_registry  # noqa: E402
from akhand_arth.contracts import AgentTask, Stance  # noqa: E402
from akhand_arth.crewai_adapter import CrewAIRunner  # noqa: E402
from akhand_arth.orchestration import AdvisoryOrchestrator  # noqa: E402

REPLY = {
    "summary": "up",
    "stance": "bullish",
    "confidence": 0.7,
    "evidence": ["x"],
    "assumptions": [],
}


class FakeLLM(BaseLLM):
    def call(self, messages, *args, **kwargs):
        SEEN.append(str(messages))
        model = kwargs.get("response_model")
        text = json.dumps(REPLY)
        return model.model_validate_json(text) if model else f"Final Answer: {text}"

    def supports_function_calling(self):
        return False


SEEN: list[str] = []


def test_real_crewai_returns_a_typed_advisory_finding():
    runner = CrewAIRunner(
        build_initial_registry().get("market-intelligence"), FakeLLM(model="fake")
    )
    task = AgentTask(task_id="1", objective="o", context={"note": "{braces} survive"})
    run = AdvisoryOrchestrator({"market-intelligence": runner}, timeout=60).run(task)[0]
    assert run.error is None
    assert run.finding.stance is Stance.BULLISH and run.finding.advisory_only
    assert "{braces} survive" in SEEN[0]
