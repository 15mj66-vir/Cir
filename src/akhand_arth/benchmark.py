"""Measure the agent cohort before adding more agents. Labels come from synthetic scenarios."""

from __future__ import annotations

from statistics import quantiles
from typing import Any

from . import synthetic
from .agents import initial_cohort
from .contracts import AgentTask, RiskRequest, Stance
from .microstructure import compute_features
from .orchestration import AdvisoryOrchestrator

SCENARIOS = (("up", 1, Stance.BULLISH), ("down", -1, Stance.BEARISH), ("mixed", 0, None))


def run_benchmark(cases: int = 100, timeout: float = 5.0, first_seed: int = 0) -> dict[str, Any]:
    orchestrator = AdvisoryOrchestrator(initial_cohort(), timeout)
    rows: dict[str, dict[str, int]] = {}
    seconds, failures, runs = [], 0, 0
    for name, sign, expected in SCENARIOS:
        row = {"cases": cases, "correct": 0, "wrong_direction": 0, "no_call": 0}
        for seed in range(first_seed, first_seed + cases):
            books, trades = synthetic.order_flow(seed=seed, pressure=0.5 * sign)
            drift = 0.004 * sign
            task = AgentTask(
                task_id=f"{name}-{seed}",
                objective="direction",
                context={
                    "bars": synthetic.bars(60, seed, drift),
                    "flow": compute_features(books, trades),
                    "risk_request": RiskRequest(
                        capital=2_000_000,
                        entry_price=100,
                        stop_price=95,
                        estimated_round_trip_cost=100,
                    ),
                },
            )
            review = orchestrator.review(task)
            for run in [*review.first_round, *review.final_round]:
                runs += 1
                failures += run.error is not None
                seconds.append(run.seconds)
            call = review.consensus.stance
            directional = call in (Stance.BULLISH, Stance.BEARISH)
            if call is expected or (expected is None and not directional):
                row["correct"] += 1
            elif directional:
                row["wrong_direction"] += 1
            else:
                row["no_call"] += 1
        rows[name] = row
    return {
        "data": "SYNTHETIC - tests the plumbing, says nothing about real markets",
        "agents": len(initial_cohort()),
        "scenarios": rows,
        "failure_rate": failures / runs,
        "p95_ms": quantiles(seconds, n=20)[-1] * 1000,
        "llm_cost": 0,
    }
