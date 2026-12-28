from pathlib import Path

import pytest

from akhand_arth.store import SqliteStore


class SimulatedProcessInterruption(BaseException):
    pass


def test_store_transaction_rolls_back_on_base_exception(tmp_path: Path):
    store = SqliteStore(tmp_path / "paper.sqlite")
    store.connection.execute(
        "CREATE TABLE safety_marker (value TEXT NOT NULL)"
    )

    with pytest.raises(SimulatedProcessInterruption):
        with store.transaction() as connection:
            connection.execute(
                "INSERT INTO safety_marker (value) VALUES (?)", ("uncommitted",)
            )
            raise SimulatedProcessInterruption()

    assert not store.connection.in_transaction
    assert store.connection.execute(
        "SELECT value FROM safety_marker"
    ).fetchall() == []
    store.close()
