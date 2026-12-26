from akhand_arth.emergency_kill_latch import EmergencyKillLatch


def test_emergency_kill_latch_is_durable_across_reopen(tmp_path):
    path = tmp_path / "emergency-kill.sqlite3"
    latch = EmergencyKillLatch(path)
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


def test_missing_latch_row_fails_closed(tmp_path):
    path = tmp_path / "missing.sqlite3"
    latch = EmergencyKillLatch(path)
    latch._db.execute("DELETE FROM emergency_kill_latch WHERE id=1")
    latch.close()
    reopened = EmergencyKillLatch(path)
    try:
        try:
            _ = reopened.tripped
        except RuntimeError as exc:
            assert "record is missing" in str(exc)
        else:
            raise AssertionError("missing latch record must fail closed")
    finally:
        reopened.close()
