"""Provider-neutral orchestration; agent outputs can never authorize trades."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from queue import Queue
from typing import Any

from pydantic import Field

from .contracts import AgentFinding, AgentTask, Contract, Stance

AgentRunner = Callable[[AgentTask], AgentFinding]


class AgentRun(Contract):
    agent_id: str
    seconds: float
    finding: AgentFinding | None = None
    error: str | None = None


class Consensus(Contract):
    stance: Stance
    score: float = Field(ge=-1, le=1)
    agreement: float = Field(ge=0, le=1)
    vetoed: bool
    reasons: list[str]
    dissent: list[str]


class Review(Contract):
    first_round: list[AgentRun]
    final_round: list[AgentRun]
    consensus: Consensus


class SharedMemory:
    """Append-only notes with their author, so every claim stays traceable."""

    def __init__(self, limit: int = 1000) -> None:
        self._limit = limit
        self._notes: list[tuple[str, str, AgentFinding]] = []
        self._lock = threading.Lock()

    def add(self, task_id: str, round_name: str, finding: AgentFinding) -> None:
        with self._lock:
            self._notes.append((task_id, round_name, finding))
            del self._notes[: -self._limit]

    def for_task(self, task_id: str) -> list[tuple[str, AgentFinding]]:
        with self._lock:
            return [(r, f) for t, r, f in self._notes if t == task_id]


class AdvisoryOrchestrator:
    def __init__(
        self,
        runners: dict[str, AgentRunner],
        timeout: float = 30.0,
        memory: SharedMemory | None = None,
        max_workers: int = 8,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if max_workers < 1:
            raise ValueError("max_workers must be at least one")
        self._runners = dict(runners)
        self._timeout = timeout
        self._max_workers = max_workers
        self.memory = memory or SharedMemory()

    @property
    def agent_ids(self) -> frozenset[str]:
        """Agent runner IDs configured in this orchestrator."""
        return frozenset(self._runners)

    def run(self, task: AgentTask) -> list[AgentRun]:
        """Run a bounded worker pool; failures and overdue work are isolated."""
        if not self._runners:
            return []
        done: dict[str, AgentRun] = {}
        lock = threading.Lock()
        changed = threading.Condition(lock)
        work_queue: Queue[tuple[str, AgentRunner] | None] = Queue()
        stop_event = threading.Event()
        started = time.perf_counter()

        def work(agent_id: str, runner: AgentRunner) -> None:
            finding, error = None, None
            try:
                finding = runner(task.model_copy(deep=True))
                if finding.agent_id != agent_id:
                    finding, error = None, f"runner identity mismatch: expected {agent_id}"
                elif finding.advisory_only is not True:
                    finding, error = None, "agent findings must remain advisory"
            except Exception as exc:  # one agent must not stop the others
                finding, error = None, f"{type(exc).__name__}: {exc}"
            with changed:
                done[agent_id] = AgentRun(
                    agent_id=agent_id,
                    seconds=time.perf_counter() - started,
                    finding=finding,
                    error=error,
                )
                changed.notify_all()

        def worker() -> None:
            while True:
                item = work_queue.get()
                try:
                    if item is None or stop_event.is_set():
                        return
                    work(*item)
                finally:
                    work_queue.task_done()

        for item in self._runners.items():
            work_queue.put(item)
        worker_count = min(self._max_workers, len(self._runners))
        threads = [
            threading.Thread(target=worker, daemon=True, name=f"agent-worker-{i}")
            for i in range(worker_count)
        ]
        for thread in threads:
            thread.start()

        deadline = started + self._timeout
        with changed:
            while len(done) < len(self._runners):
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    break
                changed.wait(remaining)
            results = [
                done.get(agent_id)
                or AgentRun(
                    agent_id=agent_id,
                    seconds=self._timeout,
                    error="timeout",
                )
                for agent_id in self._runners
            ]

        # Hung provider calls cannot be killed safely; daemon workers must not block
        # shutdown. After the deadline, workers must not start queued work.
        stop_event.set()
        for _ in threads:
            work_queue.put(None)
        return results

    def analyze(self, task: AgentTask) -> list[AgentFinding]:
        return [r.finding for r in self.run(task) if r.finding]

    def review(self, task: AgentTask, quorum: int = 2) -> Review:
        """Independent round, then a round where each agent sees the others' findings."""
        first = self.run(task)
        peers: list[dict[str, Any]] = []
        for r in first:
            if r.finding:
                self.memory.add(task.task_id, "independent", r.finding)
                peers.append(r.finding.model_dump(mode="json"))
        second = task.model_copy(update={"context": {**task.context, "peer_findings": peers}})
        final = self.run(second)
        for r in final:
            if r.finding:
                self.memory.add(task.task_id, "cross-review", r.finding)
        vetoes = [r.finding for r in first if r.finding and r.finding.veto]
        consensus = build_consensus(
            [r.finding for r in final if r.finding],
            quorum,
            earlier_vetoes=vetoes,
            failed=sorted({r.agent_id for r in [*first, *final] if r.error}),
        )
        return Review(first_round=first, final_round=final, consensus=consensus)


def build_consensus(
    findings: Sequence[AgentFinding],
    quorum: int = 2,
    threshold: float = 0.2,
    earlier_vetoes: Sequence[AgentFinding] = (),
    failed: Sequence[str] = (),
) -> Consensus:
    """Confidence-weighted vote. A veto, a failed agent or too few votes means ABSTAIN.

    A direction needs `quorum` agents that point the same way: a neutral agent is not
    confirmation, so one directional agent alone gives NEUTRAL.
    """
    sign = {Stance.BULLISH: 1, Stance.BEARISH: -1, Stance.NEUTRAL: 0}
    votes = [f for f in findings if f.stance is not Stance.ABSTAIN]
    weight = sum(f.confidence for f in votes)
    score = sum(sign[f.stance] * f.confidence for f in votes) / weight if weight else 0.0
    vetoes = {f.agent_id: f.summary for f in [*earlier_vetoes, *findings] if f.veto}
    reasons = [f"veto by {a}: {s}" for a, s in vetoes.items()]
    reasons += [f"agent failed: {a}" for a in failed]
    if len(votes) < quorum:
        reasons.append(f"only {len(votes)} of {quorum} required votes")
    leader = Stance.BULLISH if score > 0 else Stance.BEARISH
    if abs(score) < threshold or sum(f.stance is leader for f in votes) < quorum:
        leader = Stance.NEUTRAL
    stance = Stance.ABSTAIN if reasons else leader
    agreeing = sum(f.confidence for f in votes if f.stance is leader)
    return Consensus(
        stance=stance,
        score=max(-1.0, min(1.0, score)),
        agreement=min(1.0, agreeing / weight) if weight else 0.0,
        vetoed=bool(vetoes),
        reasons=reasons,
        dissent=[f"{f.agent_id}: {f.stance} - {f.summary}" for f in votes if f.stance != leader],
    )
