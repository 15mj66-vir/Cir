import sqlite3

import pytest

from akhand_arth.strategy_registry import (
    EntityKind,
    Provenance,
    StrategyEntity,
    StrategyRegistry,
)


def test_register_rolls_back_all_rows_on_base_exception(tmp_path, monkeypatch):
    registry = StrategyRegistry(tmp_path / "interrupted-register.db")
    entity = StrategyEntity(
        kind=EntityKind.STRATEGY,
        name="Interrupted Registration",
        definition="A research hypothesis used to test transaction interruption safety.",
        aliases=("IR",),
        provenance=(
            Provenance(source_type="test", source_id="interrupt-register-001"),
        ),
    )
    entity_id = StrategyEntity.stable_id(entity.kind, entity.name)

    def interrupt_alias(_value):
        raise KeyboardInterrupt("simulated interruption during alias registration")

    monkeypatch.setattr(StrategyRegistry, "_alias_key", staticmethod(interrupt_alias))

    with pytest.raises(KeyboardInterrupt, match="interruption during alias registration"):
        registry.register(entity)

    assert not registry._db.in_transaction
    assert registry.get(entity_id) is None
    for table in ("strategy_alias", "strategy_version", "strategy_provenance"):
        count = registry._db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE entity_id=?", (entity_id,)
        ).fetchone()[0]
        assert count == 0
    registry.close()


def test_registry_initialization_rejects_unsupported_schema_without_leaking_connection(
    tmp_path, monkeypatch
):
    database = tmp_path / "unsupported-schema.db"
    setup = sqlite3.connect(database)
    setup.execute("PRAGMA user_version=999")
    setup.close()

    original_connect = sqlite3.connect
    opened = []

    def tracking_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracking_connect)
    with pytest.raises(ValueError, match="unsupported strategy registry schema version"):
        StrategyRegistry(database)

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")
