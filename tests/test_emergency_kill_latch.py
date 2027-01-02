import multiprocessing
import os
import sqlite3
import stat
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from akhand_arth.emergency_kill_latch import EmergencyKillLatch


def test_emergency_kill_latch_is_durable_across_reopen(tmp_path):
    path = tmp_path / "emergency-kill.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    assert not latch.tripped
    latch.trip("owner", "operator emergency")
    assert latch.tripped
    latch.close()

    reopened = EmergencyKillLatch(path)
    assert reopened.tripped
    reopened.reset("owner")
    assert not reopened.tripped
    reopened.close()

    final = EmergencyKillLatch(path)
    assert not final.tripped
    final.close()


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits are platform-specific")
def test_provisioned_latch_database_is_owner_only(tmp_path):
    path = tmp_path / "private-latch.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    try:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert not (path.stat().st_mode & 0o077)
    finally:
        latch.close()


def test_concurrent_trips_on_shared_connection_remain_durable(tmp_path):
    latch = EmergencyKillLatch.provision(tmp_path / "concurrent.sqlite3")
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [
                pool.submit(latch.trip, f"worker-{index}", "concurrent safety trip")
                for index in range(32)
            ]
            for future in futures:
                future.result()
        assert latch.tripped
    finally:
        latch.close()


def test_independent_latch_connections_observe_durable_state(tmp_path):
    path = tmp_path / "independent-connections.sqlite3"
    first = EmergencyKillLatch.provision(path)
    second = EmergencyKillLatch(path)
    try:
        first.trip("process-a", "independent connection trip")
        assert second.tripped is True

        second.reset("process-b")
        assert first.tripped is False
    finally:
        second.close()
        first.close()


def test_missing_database_fails_closed_without_creating_path(tmp_path):
    path = tmp_path / "not-provisioned.sqlite3"
    with pytest.raises(FileNotFoundError, match="not provisioned"):
        EmergencyKillLatch(path)
    assert not path.exists()


def test_provision_refuses_to_overwrite_existing_database(tmp_path):
    path = tmp_path / "existing.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    latch.trip("owner", "preserve this kill")
    latch.close()

    with pytest.raises(FileExistsError):
        EmergencyKillLatch.provision(path)

    reopened = EmergencyKillLatch(path)
    try:
        assert reopened.tripped
    finally:
        reopened.close()


def test_missing_latch_row_fails_closed(tmp_path):
    path = tmp_path / "missing.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    latch._db.execute("DELETE FROM emergency_kill_latch WHERE id=1")
    latch.close()

    reopened = EmergencyKillLatch(path)
    try:
        with pytest.raises(RuntimeError, match="record is missing"):
            _ = reopened.tripped
    finally:
        reopened.close()


@pytest.mark.parametrize("actor,reason", [("", "reason"), ("owner", ""), (None, "reason")])
def test_latch_trip_rejects_invalid_identity_or_reason(tmp_path, actor, reason):
    latch = EmergencyKillLatch.provision(tmp_path / "invalid-trip.sqlite3")
    try:
        with pytest.raises(ValueError):
            latch.trip(actor, reason)
        assert not latch.tripped
    finally:
        latch.close()


@pytest.mark.parametrize("actor", ["", None, 7])
def test_latch_reset_requires_explicit_nonempty_actor(tmp_path, actor):
    latch = EmergencyKillLatch.provision(tmp_path / "invalid-reset.sqlite3")
    try:
        latch.trip("owner", "test")
        with pytest.raises(ValueError):
            latch.reset(actor)
        assert latch.tripped
    finally:
        latch.close()


def test_latch_does_not_reinitialize_existing_table_with_missing_row(tmp_path):
    path = tmp_path / "corrupt.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    latch._db.execute("DELETE FROM emergency_kill_latch")
    latch.close()

    reopened = EmergencyKillLatch(path)
    try:
        with pytest.raises(RuntimeError, match="record is missing"):
            _ = reopened.tripped
    finally:
        reopened.close()


def test_latch_database_integrity_is_checked(tmp_path):
    path = tmp_path / "integrity.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    assert latch.tripped is False
    latch.close()
    reopened = EmergencyKillLatch(path)
    try:
        assert reopened.tripped is False
    finally:
        reopened.close()


def test_failed_provision_removes_only_its_partial_database(tmp_path, monkeypatch):
    path = tmp_path / "failed-provision.sqlite3"

    def fail_connect(*args, **kwargs):
        raise sqlite3.OperationalError("simulated provisioning failure")

    monkeypatch.setattr(sqlite3, "connect", fail_connect)
    with pytest.raises(sqlite3.OperationalError, match="simulated provisioning failure"):
        EmergencyKillLatch.provision(path)

    assert not path.exists()


@pytest.mark.skipif(os.name != "posix", reason="symlink semantics are platform-specific")
def test_runtime_rejects_symlink_latch_path(tmp_path):
    target = tmp_path / "real-latch.sqlite3"
    latch = EmergencyKillLatch.provision(target)
    latch.close()
    alias = tmp_path / "latch-link.sqlite3"
    alias.symlink_to(target)

    with pytest.raises(RuntimeError, match="regular file"):
        EmergencyKillLatch(alias)

    reopened = EmergencyKillLatch(target)
    try:
        assert reopened.tripped is False
    finally:
        reopened.close()


def test_runtime_supports_uri_special_characters_in_path(tmp_path):
    path = tmp_path / "latch?state#primary.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    try:
        latch.trip("owner", "URI path regression")
    finally:
        latch.close()

    reopened = EmergencyKillLatch(path)
    try:
        assert reopened.tripped is True
    finally:
        reopened.close()


def test_existing_latch_schema_migrates_generation_column(tmp_path):
    path = tmp_path / "legacy-latch.sqlite3"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE emergency_kill_latch ("
        "id INTEGER PRIMARY KEY CHECK (id=1), "
        "tripped INTEGER NOT NULL CHECK (tripped IN (0,1)), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL, "
        "updated_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    db.execute(
        "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
        "VALUES(1,1,'legacy-owner','legacy emergency')"
    )
    db.commit()
    db.close()

    latch = EmergencyKillLatch(path)
    try:
        assert latch.tripped is True
        assert latch.generation == 0
        latch.reset("owner", expected_generation=0)
        assert latch.tripped is False
    finally:
        latch.close()


def test_legacy_latch_schema_migrates_generation_without_clearing_trip(tmp_path):
    path = tmp_path / "legacy-latch.sqlite3"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE emergency_kill_latch ("
        "id INTEGER PRIMARY KEY CHECK (id=1), "
        "tripped INTEGER NOT NULL CHECK (tripped IN (0,1)), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL, "
        "updated_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    db.execute(
        "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
        "VALUES(1,1,'legacy-owner','legacy emergency')"
    )
    db.commit()
    db.close()

    latch = EmergencyKillLatch(path)
    try:
        assert latch.tripped is True
        assert latch.generation == 0
        latch.trip("new-owner", "post-migration trip")
        assert latch.generation == 1
        assert latch.tripped is True
    finally:
        latch.close()

def test_stale_reset_from_independent_connection_cannot_clear_new_trip(tmp_path):
    path = tmp_path / "independent-generation-fence.sqlite3"
    first = EmergencyKillLatch.provision(path)
    second = EmergencyKillLatch(path)
    try:
        first.trip("operator-a", "initial emergency")
        stale_generation = first.generation

        second.trip("operator-b", "newer emergency")
        assert second.generation == stale_generation + 1

        with pytest.raises(RuntimeError, match="generation changed"):
            first.reset("operator-a", expected_generation=stale_generation)

        assert first.tripped is True
        assert second.tripped is True
    finally:
        second.close()
        first.close()

def test_concurrent_legacy_schema_openers_serialize_generation_migration(tmp_path):
    path = tmp_path / "concurrent-legacy-latch.sqlite3"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE emergency_kill_latch ("
        "id INTEGER PRIMARY KEY CHECK (id=1), "
        "tripped INTEGER NOT NULL CHECK (tripped IN (0,1)), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL, "
        "updated_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    db.execute(
        "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
        "VALUES(1,1,'legacy-owner','legacy emergency')"
    )
    db.commit()
    db.close()

    barrier = Barrier(2)

    def open_legacy_latch():
        barrier.wait(timeout=5)
        latch = EmergencyKillLatch(path)
        try:
            return latch.tripped, latch.generation
        finally:
            latch.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(open_legacy_latch) for _ in range(2)]
        results = [future.result(timeout=10) for future in futures]

    assert results == [(True, 0), (True, 0)]
    migrated = EmergencyKillLatch(path)
    try:
        assert migrated.tripped is True
        assert migrated.generation == 0
    finally:
        migrated.close()


def test_concurrent_trip_wins_against_stale_reset_from_independent_connections(tmp_path):
    path = tmp_path / "concurrent-trip-reset.sqlite3"
    first = EmergencyKillLatch.provision(path)
    second = EmergencyKillLatch(path)
    try:
        first.trip("operator-a", "initial emergency")
        expected_generation = first.generation
        barrier = Barrier(2)

        def stale_reset():
            barrier.wait(timeout=5)
            try:
                first.reset("operator-a", expected_generation=expected_generation)
            except RuntimeError:
                return "fenced"
            return "reset"

        def newer_trip():
            barrier.wait(timeout=5)
            second.trip("operator-b", "concurrent newer emergency")
            return "tripped"

        with ThreadPoolExecutor(max_workers=2) as pool:
            reset_future = pool.submit(stale_reset)
            trip_future = pool.submit(newer_trip)
            reset_result = reset_future.result(timeout=10)
            assert trip_future.result(timeout=10) == "tripped"

        # Whether reset serializes immediately before or after the new trip,
        # the final durable state must remain tripped.
        assert reset_result in {"fenced", "reset"}
        assert first.tripped is True
        assert second.tripped is True
        assert first.generation == expected_generation + 1
    finally:
        second.close()
        first.close()

def test_runtime_open_preserves_existing_legacy_journal_mode(tmp_path):
    path = tmp_path / "legacy-journal-mode.sqlite3"
    setup = sqlite3.connect(path)
    setup.execute(
        "CREATE TABLE emergency_kill_latch ("
        "id INTEGER PRIMARY KEY CHECK (id=1), "
        "tripped INTEGER NOT NULL CHECK (tripped IN (0,1)), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL, "
        "updated_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    setup.execute(
        "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
        "VALUES(1,1,'legacy-owner','legacy emergency')"
    )
    setup.commit()
    before = setup.execute("PRAGMA journal_mode").fetchone()[0]
    setup.close()

    latch = EmergencyKillLatch(path)
    try:
        observer = sqlite3.connect(path)
        try:
            after = observer.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            observer.close()
        assert after == before == "delete"
        assert latch.tripped is True
        assert latch.generation == 0
    finally:
        latch.close()


@pytest.mark.parametrize("generation", [True, False, -1, 1.5, "1"])
def test_latch_reset_rejects_invalid_expected_generation(tmp_path, generation):
    latch = EmergencyKillLatch.provision(tmp_path / "invalid-generation.sqlite3")
    try:
        latch.trip("owner", "keep emergency active")
        before = latch.generation
        with pytest.raises(ValueError, match="expected_generation must be a non-negative integer"):
            latch.reset("owner", expected_generation=generation)
        assert latch.tripped
        assert latch.generation == before
    finally:
        latch.close()


def _trip_latch_in_process(path, actor, start_event, result_queue):
    if not start_event.wait(timeout=10):
        raise RuntimeError("process start barrier timed out")
    latch = EmergencyKillLatch(path)
    try:
        latch.trip(actor, "independent process safety trip")
        result_queue.put(("ok", latch.generation))
    finally:
        latch.close()


def test_independent_process_trips_are_serialized_and_durable(tmp_path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "process-concurrent-latch.sqlite3"
    provisioned = EmergencyKillLatch.provision(path)
    provisioned.close()

    start_event = context.Event()
    result_queue = context.Queue()
    processes = [
        context.Process(
            target=_trip_latch_in_process,
            args=(str(path), f"process-{index}", start_event, result_queue),
        )
        for index in range(2)
    ]
    try:
        for process in processes:
            process.start()
        start_event.set()
        results = [result_queue.get(timeout=15) for _ in processes]
        for process in processes:
            process.join(timeout=15)
            assert not process.is_alive()
            assert process.exitcode == 0

        assert [status for status, _ in results] == ["ok", "ok"]
        assert sorted(generation for _, generation in results) == [1, 2]
        reopened = EmergencyKillLatch(path)
        try:
            assert reopened.tripped is True
            assert reopened.generation == 2
        finally:
            reopened.close()
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        result_queue.close()
        result_queue.join_thread()



def test_independent_process_trip_rejects_stale_parent_reset(tmp_path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "process-stale-reset-latch.sqlite3"
    provisioned = EmergencyKillLatch.provision(path)
    provisioned.close()

    stale_parent = EmergencyKillLatch(path)
    captured_generation = stale_parent.generation
    start_event = context.Event()
    result_queue = context.Queue()
    process = context.Process(
        target=_trip_latch_in_process,
        args=(str(path), "child-process", start_event, result_queue),
    )
    try:
        process.start()
        start_event.set()
        status, committed_generation = result_queue.get(timeout=15)
        process.join(timeout=15)
        assert not process.is_alive()
        assert process.exitcode == 0
        assert status == "ok"
        assert committed_generation == captured_generation + 1

        with pytest.raises(RuntimeError, match="generation changed; stale resume rejected"):
            stale_parent.reset("stale-parent", expected_generation=captured_generation)

        assert stale_parent.tripped is True
        assert stale_parent.generation == committed_generation
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        stale_parent.close()
        result_queue.close()
        result_queue.join_thread()



def test_independent_process_trip_racing_stale_reset_leaves_latch_tripped(tmp_path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "process-trip-reset-race.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    latch.trip("owner", "initial emergency")
    expected_generation = latch.generation
    latch.close()

    start_event = context.Event()
    result_queue = context.Queue()
    process = context.Process(
        target=_trip_latch_in_process,
        args=(str(path), "racing-child", start_event, result_queue),
    )
    stale_parent = EmergencyKillLatch(path)
    try:
        process.start()
        start_event.set()
        try:
            stale_parent.reset("stale-parent", expected_generation=expected_generation)
        except RuntimeError as exc:
            assert "generation changed" in str(exc)

        status, child_generation = result_queue.get(timeout=15)
        process.join(timeout=15)
        assert not process.is_alive()
        assert process.exitcode == 0
        assert status == "ok"
        assert child_generation == expected_generation + 1
        assert stale_parent.tripped is True
        assert stale_parent.generation == child_generation

        observer = EmergencyKillLatch(path)
        try:
            assert observer.tripped is True
            assert observer.generation == child_generation
        finally:
            observer.close()
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        stale_parent.close()
        result_queue.close()
        result_queue.join_thread()


def _trip_latch_in_child_process(path: str, result_queue) -> None:
    latch = EmergencyKillLatch(path)
    try:
        latch.trip("child-operator", "new process emergency")
        result_queue.put(latch.generation)
    finally:
        latch.close()


def test_independent_process_trip_fences_parent_stale_reset(tmp_path):
    import multiprocessing

    path = tmp_path / "process-generation-fence.sqlite3"
    parent = EmergencyKillLatch.provision(path)
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    child = context.Process(
        target=_trip_latch_in_child_process,
        args=(str(path), result_queue),
    )
    try:
        parent.trip("parent-operator", "initial emergency")
        stale_generation = parent.generation

        child.start()
        child_generation = result_queue.get(timeout=10)
        child.join(timeout=10)
        assert not child.is_alive(), "child process did not exit after committing trip"
        assert child.exitcode == 0
        assert child_generation == stale_generation + 1

        with pytest.raises(RuntimeError, match="generation changed"):
            parent.reset("parent-operator", expected_generation=stale_generation)

        observer = EmergencyKillLatch(path)
        try:
            assert parent.tripped is True
            assert observer.tripped is True
            assert observer.generation == child_generation
        finally:
            observer.close()
    finally:
        if child.is_alive():
            child.terminate()
            child.join(timeout=5)
        result_queue.close()
        result_queue.join_thread()
        parent.close()

def _open_legacy_latch_in_process(path: str, start_event, result_queue) -> None:
    if not start_event.wait(timeout=10):
        raise RuntimeError("migration start barrier timed out")
    latch = EmergencyKillLatch(path)
    try:
        result_queue.put((latch.tripped, latch.generation))
    finally:
        latch.close()


def test_independent_processes_serialize_legacy_latch_migration(tmp_path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "process-concurrent-legacy-latch.sqlite3"
    setup = sqlite3.connect(path)
    setup.execute(
        "CREATE TABLE emergency_kill_latch ("
        "id INTEGER PRIMARY KEY CHECK (id=1), "
        "tripped INTEGER NOT NULL CHECK (tripped IN (0,1)), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL, "
        "updated_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    setup.execute(
        "INSERT INTO emergency_kill_latch(id,tripped,actor,reason) "
        "VALUES(1,1,'legacy-owner','legacy emergency')"
    )
    setup.commit()
    setup.close()

    start_event = context.Event()
    result_queue = context.Queue()
    processes = [
        context.Process(
            target=_open_legacy_latch_in_process,
            args=(str(path), start_event, result_queue),
        )
        for _ in range(2)
    ]
    try:
        for process in processes:
            process.start()
        start_event.set()
        results = [result_queue.get(timeout=15) for _ in processes]
        for process in processes:
            process.join(timeout=15)
            assert not process.is_alive(), "migration process did not exit"
            assert process.exitcode == 0

        assert results == [(True, 0), (True, 0)]
        observer = EmergencyKillLatch(path)
        try:
            assert observer.tripped is True
            assert observer.generation == 0
        finally:
            observer.close()
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        result_queue.close()
        result_queue.join_thread()

@pytest.mark.parametrize("corrupt_generation", [-1, 1.5, "corrupt"])
def test_generation_property_fails_closed_on_corrupt_persisted_value(
    tmp_path, corrupt_generation
):
    path = tmp_path / "corrupt-generation.sqlite3"
    latch = EmergencyKillLatch.provision(path)
    try:
        connection = sqlite3.connect(path)
        try:
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute(
                "UPDATE emergency_kill_latch SET generation=? WHERE id=1",
                (corrupt_generation,),
            )
            connection.commit()
        finally:
            connection.close()

        with pytest.raises(
            RuntimeError, match="emergency kill latch generation is corrupt"
        ):
            _ = latch.generation

        # Read the raw persisted value through a separate connection. The
        # generation corruption must not be silently rewritten by validation.
        observer = sqlite3.connect(path)
        try:
            persisted = observer.execute(
                "SELECT generation FROM emergency_kill_latch WHERE id=1"
            ).fetchone()[0]
        finally:
            observer.close()
        assert persisted == corrupt_generation
    finally:
        latch.close()
