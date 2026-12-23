import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.research_artifacts import ResearchArtifact, ResearchArtifactStore
from akhand_arth.research_pipeline import ResearchDepartmentPipeline
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue


def market_input(now):
    bars = []
    for index in range(25):
        close = 100 + index
        bars.append(
            {
                "timestamp": (now - timedelta(minutes=25 - index)).isoformat(),
                "open": close - 0.5,
                "high": close + 1,
                "low": close - 1,
                "close": close,
                "volume": 1000 + index * 10,
            }
        )
    return {
        "instrument": "NIFTY",
        "timeframe": "5m",
        "source_ref": "feed:test:nifty:sequence-001",
        "bars": bars,
    }


def risk_request():
    return {
        "capital": 2_000_000,
        "risk_fraction": 0.005,
        "entry_price": 125,
        "stop_price": 123,
        "side": "buy",
        "quantity_multiplier": 1,
        "estimated_round_trip_cost": 100,
        "estimated_cost_per_unit": 0,
    }


def test_artifact_store_is_idempotent_and_immutable(tmp_path):
    store = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    now = datetime.now(UTC)
    artifact = ResearchArtifact(
        artifact_id="market-1",
        correlation_id="corr-1",
        department_id="market-intelligence",
        source_refs=["feed:one"],
        created_at=now,
        payload={"stance": "bullish"},
    )
    assert store.put(artifact) is True
    assert store.put(artifact) is False
    assert store.get("market-1") == artifact
    changed = artifact.model_copy(update={"payload": {"stance": "bearish"}})
    with pytest.raises(ValueError, match="different content"):
        store.put(changed)


def test_artifact_store_lists_by_correlation_and_checks_integrity(tmp_path):
    database = tmp_path / "artifacts.sqlite"
    store = ResearchArtifactStore(database)
    now = datetime.now(UTC)
    artifact = ResearchArtifact(
        artifact_id="quant-1",
        correlation_id="corr-2",
        department_id="quant-research",
        source_refs=["artifact://market-1"],
        created_at=now,
        payload={"scenario": "range_or_conflict"},
    )
    store.put(artifact)
    assert store.list_correlation("corr-2") == [artifact]
    with store._connect() as db:
        body = json.loads(
            db.execute(
                "SELECT body_json FROM research_artifacts WHERE artifact_id = ?",
                ("quant-1",),
            ).fetchone()["body_json"]
        )
        body["payload"]["scenario"] = "tampered"
        db.execute(
            "UPDATE research_artifacts SET body_json = ? WHERE artifact_id = ?",
            (json.dumps(body), "quant-1"),
        )
    with pytest.raises(ValueError, match="integrity check"):
        store.get("quant-1")


def test_queue_returns_original_envelope_for_provenance(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite")
    now = datetime.now(UTC)
    envelope = DepartmentTaskEnvelope(
        task_id="market-task",
        department_id="market-intelligence",
        correlation_id="corr-3",
        source_refs=["feed:one", "feed:two"],
        created_at=now,
        expires_at=now + timedelta(hours=1),
        payload={"input": {"value": 1}},
    )
    queue.enqueue(envelope)
    assert queue.get_envelope("market-task", department_id="market-intelligence") == envelope
    assert queue.get_envelope("market-task", department_id="quant-research") is None


def test_three_department_pipeline_persists_and_hands_off_artifacts(tmp_path):
    now = datetime.now(UTC)

    def clock():
        return now

    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=clock)
    assert (
        pipeline.enqueue_market_task(
            task_id="market-task-corr-4",
            correlation_id="corr-4",
            market_input=market_input(now),
            source_refs=["feed:test:nifty:sequence-001"],
            risk_request=risk_request(),
        )
        is True
    )

    results = pipeline.dispatcher().run_cycle(max_tasks_per_department=10)
    assert [item.state for item in results["market-intelligence"]] == ["succeeded"]
    assert [item.state for item in results["quant-research"]] == ["succeeded"]
    assert [item.state for item in results["risk-guardian"]] == ["succeeded"]

    stored = artifacts.list_correlation("corr-4")
    assert [item.department_id for item in stored] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert stored[0].source_refs == ["feed:test:nifty:sequence-001"]
    assert any(ref.startswith("artifact://market-") for ref in stored[1].source_refs)
    risk = stored[2].payload
    assert risk["decision"] == "review_required"
    assert risk["requires_human_yes_no"] is True
    assert risk["paper_only"] is True
    assert queue.counts()["succeeded"] == 3


def test_pipeline_vetoes_missing_risk_request(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now)
    pipeline.enqueue_market_task(
        task_id="market-task-corr-5",
        correlation_id="corr-5",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
    )
    pipeline.dispatcher().run_cycle(max_tasks_per_department=10)
    risk = artifacts.list_correlation("corr-5")[-1]
    assert risk.department_id == "risk-guardian"
    assert risk.payload["decision"] == "veto"
    assert "planned risk request is missing" in risk.payload["reasons"]


def test_pipeline_rejects_cross_correlation_artifact_reference(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite", max_attempts=1)
    artifacts = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now)
    artifacts.put(
        ResearchArtifact(
            artifact_id="market-outside",
            correlation_id="other-correlation",
            department_id="market-intelligence",
            source_refs=["feed:foreign"],
            created_at=now,
            payload={"instrument": "NIFTY"},
        )
    )
    envelope = DepartmentTaskEnvelope(
        task_id="quant-task-corr-6",
        department_id="quant-research",
        correlation_id="corr-6",
        source_refs=["artifact://market-outside"],
        created_at=now,
        expires_at=now + timedelta(hours=1),
        payload={"market_artifact_id": "market-outside"},
    )
    queue.enqueue(envelope)
    result = pipeline.dispatcher().run_department("quant-research")
    assert result[0].state == "rejected"
    assert queue.counts()["queued"] == 0


def test_pipeline_requires_declared_source_reference(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now)
    with pytest.raises(ValueError, match="must be declared"):
        pipeline.enqueue_market_task(
            task_id="market-task-corr-7",
            correlation_id="corr-7",
            market_input=market_input(now),
            source_refs=["feed:other"],
            risk_request=risk_request(),
        )
    pipeline.enqueue_market_task(
        task_id="market-task-corr-7",
        correlation_id="corr-7",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )
    pipeline.dispatcher().run_cycle(max_tasks_per_department=10)
    with pytest.raises(ValueError, match="already has artifacts"):
        pipeline.enqueue_market_task(
            task_id="different-task-same-correlation",
            correlation_id="corr-7",
            market_input=market_input(now),
            source_refs=["feed:test:nifty:sequence-001"],
            risk_request=risk_request(),
        )


def test_pipeline_recovers_when_downstream_handoff_fails_after_artifact_commit(tmp_path):
    now = datetime.now(UTC)
    durable_queue = SQLiteTaskQueue(tmp_path / "handoff-recovery.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "handoff-artifacts.sqlite")

    class FailOnceOnQuantEnqueue:
        def __init__(self, delegate):
            self.delegate = delegate
            self.failed = False

        def __getattr__(self, name):
            return getattr(self.delegate, name)

        def enqueue(self, envelope):
            if envelope.department_id == "quant-research" and not self.failed:
                self.failed = True
                raise RuntimeError("simulated downstream handoff outage")
            return self.delegate.enqueue(envelope)

    fault_queue = FailOnceOnQuantEnqueue(durable_queue)
    pipeline = ResearchDepartmentPipeline(
        fault_queue,
        artifacts,
        clock=lambda: now,
    )
    pipeline.enqueue_market_task(
        task_id="market-task-handoff-recovery",
        correlation_id="corr-handoff-recovery",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )

    first = pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [result.state for result in first] == ["rejected"]
    market_artifacts = artifacts.list_correlation("corr-handoff-recovery")
    assert len(market_artifacts) == 1
    assert market_artifacts[0].department_id == "market-intelligence"
    assert durable_queue.counts()["queued"] == 1

    second = pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [result.state for result in second] == ["succeeded"]
    assert len(artifacts.list_correlation("corr-handoff-recovery")) == 1
    assert durable_queue.counts()["queued"] == 1

    results = pipeline.dispatcher().run_cycle(max_tasks_per_department=5)
    assert [result.state for result in results["quant-research"]] == ["succeeded"]
    assert [result.state for result in results["risk-guardian"]] == ["succeeded"]
    stored = artifacts.list_correlation("corr-handoff-recovery")
    assert [item.department_id for item in stored] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert durable_queue.counts()["succeeded"] == 3


def test_risk_guardian_vetoes_over_ceiling_and_pipeline_never_authorizes_execution(
    tmp_path,
):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "risk-veto.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "risk-veto-artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now)
    excessive_risk = {**risk_request(), "risk_fraction": 0.005, "estimated_round_trip_cost": 10000}
    pipeline.enqueue_market_task(
        task_id="market-task-risk-veto",
        correlation_id="corr-risk-veto",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=excessive_risk,
    )

    results = pipeline.dispatcher().run_cycle(max_tasks_per_department=1)
    assert [item.state for item in results["market-intelligence"]] == ["succeeded"]
    assert [item.state for item in results["quant-research"]] == ["succeeded"]
    assert [item.state for item in results["risk-guardian"]] == ["succeeded"]

    risk = next(
        item
        for item in artifacts.list_correlation("corr-risk-veto")
        if item.department_id == "risk-guardian"
    )
    assert risk.payload["decision"] == "veto"
    assert risk.payload["requires_human_yes_no"] is True
    assert risk.payload["paper_only"] is True
    assert risk.payload["planned_risk_allowed"] is False
    assert any("costs consume" in reason for reason in risk.payload["reasons"])
    assert queue.counts()["succeeded"] == 3


def test_pipeline_rechecks_market_freshness_at_risk_stage(tmp_path):
    now = [datetime.now(UTC)]
    queue = SQLiteTaskQueue(tmp_path / "delayed-risk.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "delayed-risk-artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now[0])
    pipeline.enqueue_market_task(
        task_id="market-task-delayed-risk",
        correlation_id="corr-delayed-risk",
        market_input=market_input(now[0]),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )
    pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    pipeline.dispatcher().run_department("quant-research", max_tasks=1)
    now[0] += timedelta(minutes=60)
    result = pipeline.dispatcher().run_department("risk-guardian", max_tasks=1)
    assert [item.state for item in result] == ["succeeded"]
    risk = artifacts.list_correlation("corr-delayed-risk")[-1]
    assert risk.payload["decision"] == "veto"
    assert any("stale at Risk Guardian" in reason for reason in risk.payload["reasons"])


def test_pipeline_accepts_97_external_sources_with_two_internal_artifacts(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "many-sources.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "many-sources-artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=lambda: now)
    refs = [f"feed:source:{index:03d}" for index in range(97)]
    refs[0] = "feed:test:nifty:sequence-001"
    pipeline.enqueue_market_task(
        task_id="market-task-97-sources",
        correlation_id="corr-97-sources",
        market_input=market_input(now),
        source_refs=refs,
        risk_request=risk_request(),
    )
    results = pipeline.dispatcher().run_cycle(max_tasks_per_department=5)
    assert all(
        results[department][0].state == "succeeded"
        for department in ("market-intelligence", "quant-research", "risk-guardian")
    )
    stored = artifacts.list_correlation("corr-97-sources")
    assert len(stored) == 3
    assert all(len(item.source_refs) <= 100 for item in stored)


def test_pipeline_retry_is_idempotent_if_handoff_committed_before_timeout(tmp_path):
    now = datetime.now(UTC)
    durable_queue = SQLiteTaskQueue(tmp_path / "commit-then-timeout.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "commit-then-timeout-artifacts.sqlite")

    class CommitThenTimeoutOnce:
        def __init__(self, delegate):
            self.delegate = delegate
            self.failed = False

        def __getattr__(self, name):
            return getattr(self.delegate, name)

        def enqueue(self, envelope):
            result = self.delegate.enqueue(envelope)
            if envelope.department_id == "quant-research" and not self.failed:
                self.failed = True
                raise RuntimeError("simulated lost enqueue acknowledgement")
            return result

    pipeline = ResearchDepartmentPipeline(
        CommitThenTimeoutOnce(durable_queue), artifacts, clock=lambda: now
    )
    pipeline.enqueue_market_task(
        task_id="market-task-commit-timeout",
        correlation_id="corr-commit-timeout",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )
    first = pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [item.state for item in first] == ["rejected"]
    second = pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [item.state for item in second] == ["succeeded"]
    assert durable_queue.counts_by_department()["quant-research"]["queued"] == 1


def test_concurrent_duplicate_artifact_writes_are_idempotent(tmp_path):
    store_path = tmp_path / "concurrent-artifacts.sqlite"
    stores = [ResearchArtifactStore(store_path) for _ in range(8)]
    now = datetime.now(UTC)
    artifact = ResearchArtifact(
        artifact_id="concurrent-market-1",
        correlation_id="concurrent-corr-1",
        department_id="market-intelligence",
        source_refs=["feed:test:concurrent"],
        created_at=now,
        payload={"stance": "neutral", "evidence_count": 25},
    )
    barrier = Barrier(len(stores))

    def write(store):
        barrier.wait()
        return store.put(artifact)

    with ThreadPoolExecutor(max_workers=len(stores)) as pool:
        results = list(pool.map(write, stores))

    assert sum(results) == 1
    assert results.count(False) == len(stores) - 1
    reopened = ResearchArtifactStore(store_path)
    assert reopened.get("concurrent-market-1") == artifact
    assert reopened.list_correlation("concurrent-corr-1") == [artifact]


def test_concurrent_conflicting_artifact_writes_reject_loser(tmp_path):
    store_path = tmp_path / "conflicting-artifacts.sqlite"
    stores = [ResearchArtifactStore(store_path) for _ in range(2)]
    now = datetime.now(UTC)
    artifacts = [
        ResearchArtifact(
            artifact_id="contended-artifact",
            correlation_id="contended-correlation",
            department_id="market-intelligence",
            created_at=now,
            payload={"stance": stance},
        )
        for stance in ("bullish", "bearish")
    ]
    barrier = Barrier(2)

    def write(item):
        store, artifact = item
        barrier.wait()
        try:
            return store.put(artifact)
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, zip(stores, artifacts, strict=True)))

    assert outcomes.count(True) == 1
    assert outcomes.count("artifact ID reused with different content") == 1
    persisted = ResearchArtifactStore(store_path).get("contended-artifact")
    assert persisted in artifacts


def test_artifact_store_does_not_reinitialize_corrupt_database(tmp_path):
    database = tmp_path / "corrupt-artifacts.sqlite"
    store = ResearchArtifactStore(database)
    store._connect().close()
    database.write_bytes(b"not a valid sqlite database")

    with pytest.raises(sqlite3.DatabaseError, match="not a database"):
        ResearchArtifactStore(database)

    assert database.read_bytes() == b"not a valid sqlite database"


def test_artifact_store_rolls_back_failed_insert(tmp_path):
    database = tmp_path / "artifact-rollback.sqlite"
    store = ResearchArtifactStore(database)
    now = datetime.now(UTC)
    artifact = ResearchArtifact(
        artifact_id="rollback-artifact",
        correlation_id="rollback-correlation",
        department_id="market-intelligence",
        created_at=now,
        payload={"stance": "neutral"},
    )
    with store._connect() as db:
        db.execute(
            """
            CREATE TRIGGER reject_artifact_insert
            BEFORE INSERT ON research_artifacts
            BEGIN
                SELECT RAISE(ABORT, 'simulated storage failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated storage failure"):
        store.put(artifact)
    assert store.get("rollback-artifact") is None

    with store._connect() as db:
        db.execute("DROP TRIGGER reject_artifact_insert")
    assert store.put(artifact) is True
    assert store.get("rollback-artifact") == artifact


def test_pipeline_resumes_remaining_departments_after_process_restart(tmp_path):
    now = datetime.now(UTC)
    queue_path = tmp_path / "restart-queue.sqlite"
    artifacts_path = tmp_path / "restart-artifacts.sqlite"
    correlation_id = "corr-process-restart"

    first_queue = SQLiteTaskQueue(queue_path)
    first_artifacts = ResearchArtifactStore(artifacts_path)
    first_pipeline = ResearchDepartmentPipeline(
        first_queue,
        first_artifacts,
        clock=lambda: now,
    )
    first_pipeline.enqueue_market_task(
        task_id="market-task-process-restart",
        correlation_id=correlation_id,
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )

    market_result = first_pipeline.dispatcher().run_department(
        "market-intelligence",
        max_tasks=1,
    )
    assert [item.state for item in market_result] == ["succeeded"]
    assert [item.department_id for item in first_artifacts.list_correlation(correlation_id)] == [
        "market-intelligence",
    ]
    assert first_queue.counts()["queued"] == 1

    # Reconstruct all runtime objects against the same durable SQLite files.
    restarted_queue = SQLiteTaskQueue(queue_path)
    restarted_artifacts = ResearchArtifactStore(artifacts_path)
    restarted_pipeline = ResearchDepartmentPipeline(
        restarted_queue,
        restarted_artifacts,
        clock=lambda: now,
    )
    resumed = restarted_pipeline.dispatcher().run_cycle(max_tasks_per_department=5)

    assert [item.state for item in resumed["quant-research"]] == ["succeeded"]
    assert [item.state for item in resumed["risk-guardian"]] == ["succeeded"]
    stored = restarted_artifacts.list_correlation(correlation_id)
    assert [item.department_id for item in stored] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert len({item.artifact_id for item in stored}) == 3
    assert restarted_queue.counts()["succeeded"] == 3
    assert restarted_queue.counts()["queued"] == 0


def test_pipeline_recovers_when_risk_handoff_fails_after_quant_artifact_commit(tmp_path):
    now = datetime.now(UTC)
    durable_queue = SQLiteTaskQueue(tmp_path / "quant-handoff-recovery.sqlite")
    artifacts = ResearchArtifactStore(tmp_path / "quant-handoff-artifacts.sqlite")

    class FailOnceOnRiskEnqueue:
        def __init__(self, delegate):
            self.delegate = delegate
            self.failed = False

        def __getattr__(self, name):
            return getattr(self.delegate, name)

        def enqueue(self, envelope):
            if envelope.department_id == "risk-guardian" and not self.failed:
                self.failed = True
                raise RuntimeError("simulated Risk Guardian handoff outage")
            return self.delegate.enqueue(envelope)

    fault_queue = FailOnceOnRiskEnqueue(durable_queue)
    pipeline = ResearchDepartmentPipeline(
        fault_queue,
        artifacts,
        clock=lambda: now,
    )
    pipeline.enqueue_market_task(
        task_id="market-task-quant-handoff-recovery",
        correlation_id="corr-quant-handoff-recovery",
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )

    market = pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [result.state for result in market] == ["succeeded"]

    first_quant = pipeline.dispatcher().run_department("quant-research", max_tasks=1)
    assert [result.state for result in first_quant] == ["rejected"]
    quant_artifacts = artifacts.list_correlation("corr-quant-handoff-recovery")
    assert [item.department_id for item in quant_artifacts] == [
        "market-intelligence",
        "quant-research",
    ]
    assert durable_queue.counts()["queued"] == 1

    second_quant = pipeline.dispatcher().run_department("quant-research", max_tasks=1)
    assert [result.state for result in second_quant] == ["succeeded"]
    assert [
        item.department_id for item in artifacts.list_correlation("corr-quant-handoff-recovery")
    ] == ["market-intelligence", "quant-research"]
    assert durable_queue.counts()["queued"] == 1

    risk = pipeline.dispatcher().run_department("risk-guardian", max_tasks=1)
    assert [result.state for result in risk] == ["succeeded"]
    stored = artifacts.list_correlation("corr-quant-handoff-recovery")
    assert [item.department_id for item in stored] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert len({item.artifact_id for item in stored}) == 3
    assert durable_queue.counts()["succeeded"] == 3
    assert durable_queue.counts()["queued"] == 0


def test_pipeline_restarts_after_quant_commit_and_recovers_risk_handoff(tmp_path):
    now = datetime.now(UTC)
    queue_path = tmp_path / "quant-restart-queue.sqlite"
    artifacts_path = tmp_path / "quant-restart-artifacts.sqlite"
    correlation_id = "corr-quant-restart-handoff"
    first_queue = SQLiteTaskQueue(queue_path)
    first_artifacts = ResearchArtifactStore(artifacts_path)

    class FailRiskHandoff:
        def __getattr__(self, name):
            return getattr(first_queue, name)

        def enqueue(self, envelope):
            if envelope.department_id == "risk-guardian":
                raise RuntimeError("simulated outage before process restart")
            return first_queue.enqueue(envelope)

    first_pipeline = ResearchDepartmentPipeline(
        FailRiskHandoff(),
        first_artifacts,
        clock=lambda: now,
    )
    first_pipeline.enqueue_market_task(
        task_id="market-task-quant-restart-handoff",
        correlation_id=correlation_id,
        market_input=market_input(now),
        source_refs=["feed:test:nifty:sequence-001"],
        risk_request=risk_request(),
    )
    market = first_pipeline.dispatcher().run_department("market-intelligence", max_tasks=1)
    assert [result.state for result in market] == ["succeeded"]
    quant = first_pipeline.dispatcher().run_department("quant-research", max_tasks=1)
    assert [result.state for result in quant] == ["rejected"]
    before_restart = first_artifacts.list_correlation(correlation_id)
    assert [item.department_id for item in before_restart] == [
        "market-intelligence",
        "quant-research",
    ]
    assert first_queue.counts()["queued"] == 1

    # A fresh process has no fault wrapper; it resumes from the durable task and artifact stores.
    restarted_queue = SQLiteTaskQueue(queue_path)
    restarted_artifacts = ResearchArtifactStore(artifacts_path)
    restarted_pipeline = ResearchDepartmentPipeline(
        restarted_queue,
        restarted_artifacts,
        clock=lambda: now,
    )
    resumed_quant = restarted_pipeline.dispatcher().run_department(
        "quant-research",
        max_tasks=1,
    )
    assert [result.state for result in resumed_quant] == ["succeeded"]
    risk = restarted_pipeline.dispatcher().run_department("risk-guardian", max_tasks=1)
    assert [result.state for result in risk] == ["succeeded"]

    stored = restarted_artifacts.list_correlation(correlation_id)
    assert [item.department_id for item in stored] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert len({item.artifact_id for item in stored}) == 3
    assert restarted_queue.counts()["succeeded"] == 3
    assert restarted_queue.counts()["queued"] == 0
