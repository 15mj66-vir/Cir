"""Kill switch and audit log after failed saves, half-written lines and restarts."""
import json

import pytest

from akhand_arth.audit import AuditLog
from akhand_arth.audit_outbox import SqliteAuditOutbox
from akhand_arth.data_quality import QualityReport
from akhand_arth.emergency_kill_latch import EmergencyKillLatch
from akhand_arth.paper import GateError, OrderState, PaperBroker, PortfolioLimits
from akhand_arth.store import SqliteStore

GOOD = QualityReport()


@pytest.fixture(params=[False, True], ids=["direct-audit", "outbox"])
def start(request, tmp_path, costs, clock):
    def build():
        store = SqliteStore(tmp_path / "paper.db")
        return PaperBroker(
            2_000_000, costs,
            PortfolioLimits(max_open_risk=20_000, max_open_trades=5, max_daily_loss=10_000),
            AuditLog(tmp_path / "audit.jsonl"), clock, store=store,
            audit_outbox=SqliteAuditOutbox(store.connection) if request.param else None,
            emergency_kill_latch=EmergencyKillLatch(tmp_path / "KILL"),
        )

    return build


def break_saves(monkeypatch, broker):
    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(broker._store, "save", fail)
    monkeypatch.setattr(broker._store, "save_in_transaction", fail)


def open_position_and_order(broker, make):
    broker.submit(*make("held", instrument="H"), GOOD)
    broker.on_quote("H", 99.9, 100, 1e6)
    broker.submit(*make("waiting", instrument="W"), GOOD)


def test_failed_kill_survives_restart(start, make, monkeypatch):
    broker = start()
    open_position_and_order(broker, make)
    break_saves(monkeypatch, broker)
    with pytest.raises(GateError, match="stays on after a restart"):
        broker.kill("owner", "stop")
    assert broker.killed and broker._store.load()["killed"] is False

    again = start()
    assert again.killed and again.notices and again._store.load()["killed"] is True
    again.on_quote("W", 99.9, 100, 1e6)
    assert again.orders["waiting"].state is OrderState.CANCELLED
    with pytest.raises(GateError, match="kill switch is on"):
        again.submit(*make("new", instrument="N"), GOOD)
    again.on_quote("H", 94, 94.1, 1e6)
    assert "held" not in again.positions  # the stop still worked

    again.resume("owner")
    assert not again.killed and not again.notices and not start().killed


def test_restart_stays_killed_even_if_saving_still_fails(start, make, monkeypatch):
    broker = start()
    open_position_and_order(broker, make)
    broker._emergency_kill_latch.trip("owner", "stop")

    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(SqliteStore, "save", fail)
        patch.setattr(SqliteStore, "save_in_transaction", fail)
        again = start()
        assert again.killed and "held" in again.positions and len(again.notices) == 2
        again.on_quote("W", 99.9, 100, 1e6)
        assert again.orders["waiting"].filled == 0
    # A resume must not bring back an order that the kill was meant to cancel.
    again.resume("owner")
    assert again.orders["waiting"].state is OrderState.CANCELLED and not start().killed


def latch_disk(broker, *, writable):
    """Make SQLite itself refuse the latch write, as a full or read-only disk would."""
    state = "OFF" if writable else "ON"
    broker._emergency_kill_latch._db.execute(f"PRAGMA query_only={state}")


def test_kill_when_the_latch_cannot_be_written(start, make, monkeypatch):
    broker = start()
    open_position_and_order(broker, make)
    latch_disk(broker, writable=False)
    assert broker.kill("owner", "stop") == ["waiting"]  # the paper database alone is durable
    again = start()
    assert again.killed and again.orders["waiting"].state is OrderState.CANCELLED
    latch_disk(broker, writable=True)
    broker.resume("owner")
    latch_disk(broker, writable=False)
    break_saves(monkeypatch, broker)
    with pytest.raises(GateError, match="MAY TURN OFF"):
        broker.kill("owner", "stop")
    assert broker.killed


def test_failed_resume_stays_killed_after_restart(start, monkeypatch):
    broker = start()
    broker.kill("owner", "stop")
    latch_disk(broker, writable=False)
    with pytest.raises(GateError, match="stays on"):
        broker.resume("owner")
    assert broker.killed
    broker = start()
    assert broker.killed and broker.notices
    with monkeypatch.context() as patch:
        break_saves(patch, broker)
        with pytest.raises(Exception, match="disk full"):
            broker.resume("owner")
    assert broker.killed and broker._emergency_kill_latch.tripped and start().killed
    broker.resume("owner")
    assert not start().killed


def test_latch_refuses_anonymous_changes_and_a_missing_record(start):
    broker = start()
    latch = broker._emergency_kill_latch
    for change in (lambda: latch.trip(" ", "stop"), lambda: latch.reset(" ")):
        with pytest.raises(ValueError, match="required"):
            change()
    latch._db.execute("DELETE FROM emergency_kill_latch")
    for change in (lambda: latch.trip("owner", "stop"), lambda: latch.reset("owner")):
        with pytest.raises(RuntimeError, match="missing"):
            change()
    with pytest.raises(GateError, match="trading disabled"):
        start()


def test_half_written_audit_line_starts_killed_with_stops_working(start, make, tmp_path):
    broker = start()
    open_position_and_order(broker, make)
    path = tmp_path / "audit.jsonl"
    with path.open("ab") as handle:
        handle.write(b'{"seq": 99, "time": "20')

    again = start()
    assert again.killed and "audit.jsonl.torn-" in again.notices[0]
    assert [f.read_bytes() for f in tmp_path.glob("*.torn-*")] == [b'{"seq": 99, "time": "20']
    again.on_quote("H", 94, 94.1, 1e6)
    assert "held" not in again.positions
    again.resume("owner")
    final = start()
    assert not final.killed and not final.notices and final.audit.verify()


def write_log(path, count=3):
    log = AuditLog(path)
    for i in range(count):
        log.record("x", str(i))
    return path.read_bytes()


def test_every_possible_cut_of_the_last_line_recovers(tmp_path):
    path = tmp_path / "a.jsonl"
    full = write_log(path)
    second = full[:-1].rfind(b"\n") + 1
    for cut in range(second + 1, len(full)):
        path.write_bytes(full[:cut])
        log = AuditLog(path)
        whole = cut == len(full) - 1  # only the newline is missing
        assert (log.unhandled_recovery is None) == whole
        log.record("next", "n")
        assert [e["action"] for e in AuditLog(path).entries] == (
            ["x", "x", "x", "next"] if whole else ["x", "x", "audit_recovered", "next"]
        )


@pytest.mark.parametrize("damage", [
    lambda lines: [lines[0], b'{"seq": 1\n', lines[2]],  # broken line in the middle
    lambda lines: [lines[0], lines[1], b'{"seq": 2\n'],  # finished by a newline: not torn
    lambda lines: [lines[0], lines[2]],
    lambda lines: [lines[0], lines[1], lines[2].replace(b'"2"', b'"9"').rstrip(b"\n")],
    lambda lines: [lines[1], b'{"torn'],
    lambda lines: [b"[]\n"],
])
def test_other_damage_is_still_refused_and_left_untouched(tmp_path, damage):
    path = tmp_path / "a.jsonl"
    bad = b"".join(damage(write_log(path).splitlines(keepends=True)))
    path.write_bytes(bad)
    with pytest.raises(ValueError, match="audit log (is corrupted|contains|records)"):
        AuditLog(path)
    assert path.read_bytes() == bad and len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("once", [False, True])
def test_failed_write_is_rolled_back(tmp_path, monkeypatch, once):
    path = tmp_path / "a.jsonl"
    before = write_log(path)
    log = AuditLog(path)

    def write(name):
        return log.record_once(name, "y", name) if once else log.record("y", name)

    def fail(_fd):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("akhand_arth.audit.os.fsync", fail)
        with pytest.raises(OSError, match="disk full"):
            write("lost")
    assert path.read_bytes() == before and len(log.entries) == 3
    write("kept")
    assert [json.loads(x)["entity"] for x in path.read_text().splitlines()][3:] == ["kept"]
    assert AuditLog(path).verify()


def test_leftover_bytes_are_removed_before_the_next_entry(tmp_path):
    path = tmp_path / "a.jsonl"
    write_log(path)
    log = AuditLog(path)
    with path.open("ab") as handle:  # a failed write whose clean-up also failed
        handle.write(b'{"seq": 3')
    log._dirty = True
    log.record("y", "kept")
    assert len(AuditLog(path).entries) == 4
