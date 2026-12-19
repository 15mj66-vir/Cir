import threading

import pytest
from pydantic import ValidationError

from akhand_arth import synthetic
from akhand_arth.agents import initial_cohort
from akhand_arth.benchmark import run_benchmark
from akhand_arth.contracts import AgentFinding, AgentTask, RiskRequest, Stance
from akhand_arth.microstructure import compute_features
from akhand_arth.orchestration import AdvisoryOrchestrator, build_consensus

RISK = RiskRequest(capital=2e6, entry_price=100, stop_price=95, estimated_round_trip_cost=100)


def finding(agent="a", stance=Stance.BULLISH, confidence=0.8, veto=False):
    return AgentFinding(
        agent_id=agent, summary="s", stance=stance, confidence=confidence, veto=veto
    )


def task(sign=1, **extra):
    flow = compute_features(*synthetic.order_flow(pressure=0.5 * sign))
    return AgentTask(
        task_id="t",
        objective="o",
        context={
            "bars": synthetic.bars(60, 1, 0.02 * sign, 0.005),
            "flow": flow,
            "risk_request": RISK,
        }
        | extra,
    )


def test_agents_cannot_authorise():
    with pytest.raises(ValidationError):
        AgentFinding(agent_id="a", summary="s", confidence=1, advisory_only=False)


def test_failure_timeout_and_identity_are_contained():
    def broken(_):
        raise RuntimeError("down")

    runners = {
        "ok": lambda t: finding("ok"),
        "bad": broken,
        "liar": lambda t: finding("ok"),
        "slow": lambda t: threading.Event().wait(5),
    }
    runs = {r.agent_id: r for r in AdvisoryOrchestrator(runners, timeout=0.3).run(task())}
    assert runs["ok"].finding
    assert "down" in runs["bad"].error and "mismatch" in runs["liar"].error
    assert runs["slow"].error == "timeout"


def test_full_review_agrees_and_remembers():
    o = AdvisoryOrchestrator(initial_cohort())
    assert o.review(task(1)).consensus.stance is Stance.BULLISH
    assert len(o.memory.for_task("t")) == 6
    assert o.review(task(-1)).consensus.stance is Stance.BEARISH


def test_bad_data_missing_risk_or_disagreement_vetoes():
    o = AdvisoryOrchestrator(initial_cohort())
    opposite = compute_features(*synthetic.order_flow(pressure=-0.5))
    for t in (task(data_problems=["stale data"]), task(risk_request=None), task(flow=opposite)):
        c = o.review(t).consensus
        assert c.vetoed and c.stance is Stance.ABSTAIN


def test_consensus_rules():
    up, up2, down = finding("a"), finding("c"), finding("b", Stance.BEARISH, 0.3)
    c = build_consensus([up, up2, down])
    assert c.stance is Stance.BULLISH and c.dissent
    assert c.agreement == pytest.approx(1.6 / 1.9)
    assert build_consensus([up]).stance is Stance.ABSTAIN
    assert build_consensus([up, up2], failed=["x"]).stance is Stance.ABSTAIN
    assert build_consensus([up, up2, finding("b", Stance.BEARISH, 1)]).stance is Stance.BULLISH


def test_one_directional_agent_is_not_confirmed_by_a_neutral_one():
    assert build_consensus([finding("a"), finding("b", Stance.NEUTRAL)]).stance is Stance.NEUTRAL


def test_benchmark_runs():
    report = run_benchmark(20)
    assert report["failure_rate"] == 0
    assert report["scenarios"]["mixed"]["wrong_direction"] <= 2
    assert sum(r["wrong_direction"] for k, r in report["scenarios"].items() if k != "mixed") == 0



def test_orchestrator_bounds_parallel_worker_count():
    active = 0
    maximum = 0
    guard = threading.Lock()

    def runner(agent_id):
        def execute(_):
            nonlocal active, maximum
            with guard:
                active += 1
                maximum = max(maximum, active)
            threading.Event().wait(0.02)
            with guard:
                active -= 1
            return finding(agent_id)

        return execute

    runners = {f"agent-{i}": runner(f"agent-{i}") for i in range(8)}
    result = AdvisoryOrchestrator(runners, timeout=2, max_workers=2).run(task())
    assert len(result) == 8
    assert all(item.finding is not None for item in result)
    assert maximum == 2


@pytest.mark.parametrize("kwargs", [{"max_workers": 0}, {"timeout": 0}])
def test_orchestrator_rejects_invalid_worker_configuration(kwargs):
    with pytest.raises(ValueError):
        AdvisoryOrchestrator({}, **kwargs)



def test_orchestrator_does_not_start_queued_work_after_timeout():
    release = threading.Event()
    started = []
    guard = threading.Lock()

    def make_runner(agent_id):
        def execute(_):
            with guard:
                started.append(agent_id)
            if agent_id == "agent-0":
                release.wait(1)
            return finding(agent_id)

        return execute

    runners = {f"agent-{i}": make_runner(f"agent-{i}") for i in range(4)}
    result = AdvisoryOrchestrator(
        runners, timeout=0.02, max_workers=1
    ).run(task())
    assert all(item.error == "timeout" for item in result)
    release.set()
    threading.Event().wait(0.05)
    assert started == ["agent-0"]
