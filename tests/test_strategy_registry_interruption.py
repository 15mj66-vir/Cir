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
