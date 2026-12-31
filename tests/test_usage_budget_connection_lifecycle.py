import sqlite3
from decimal import Decimal

import pytest

from akhand_arth.provider_gateway import ProviderName
from akhand_arth.usage_budget import ModelPrice, SQLiteUsageBudget


def test_sqlite_budget_initializer_closes_schema_connection(tmp_path, monkeypatch):
    original_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    SQLiteUsageBudget(
        str(tmp_path / "closed-init.sqlite3"),
        prices={(ProviderName.OPENAI, "test-model"): ModelPrice(Decimal("1"), Decimal("2"))},
        daily_total_cap_usd=Decimal("1"),
    )

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")
