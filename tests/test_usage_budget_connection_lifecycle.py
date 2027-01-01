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


def test_sqlite_budget_initializer_closes_connection_when_schema_setup_fails(
    tmp_path, monkeypatch
):
    original_connect = sqlite3.connect
    opened = []

    class FailingSchemaConnection:
        def __init__(self, connection):
            self.connection = connection
            self.closed = False

        def execute(self, sql, parameters=()):
            if sql.lstrip().startswith("CREATE TABLE"):
                raise sqlite3.OperationalError("injected schema failure")
            return self.connection.execute(sql, parameters)

        def close(self):
            self.closed = True
            self.connection.close()

    def failing_connect(*args, **kwargs):
        wrapper = FailingSchemaConnection(original_connect(*args, **kwargs))
        opened.append(wrapper)
        return wrapper

    monkeypatch.setattr(sqlite3, "connect", failing_connect)
    with pytest.raises(sqlite3.OperationalError, match="injected schema failure"):
        SQLiteUsageBudget(
            str(tmp_path / "failed-init.sqlite3"),
            prices={
                (ProviderName.OPENAI, "test-model"): ModelPrice(
                    Decimal("1"), Decimal("2")
                )
            },
            daily_total_cap_usd=Decimal("1"),
        )

    assert len(opened) == 1
    assert opened[0].closed
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].connection.execute("SELECT 1")

def test_sqlite_budget_release_persists_across_instances(tmp_path):
    from decimal import Decimal

    from akhand_arth.provider_gateway import ModelTask

    database = str(tmp_path / "release.sqlite3")
    prices = {
        (ProviderName.OPENAI, "test-model"): ModelPrice(Decimal("1"), Decimal("2"))
    }
    first = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )
    first.reserve(
        reservation_id="release-me",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=ModelTask(
            task_id="release-test",
            purpose="research",
            user_prompt="test reservation release",
            max_output_tokens=100,
        ),
    )

    first.release("release-me")

    second = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )
    assert second.outstanding_reservations() == 0


def test_sqlite_budget_release_is_idempotent_across_instances(tmp_path):
    from akhand_arth.provider_gateway import ModelTask

    database = str(tmp_path / "release-idempotent.sqlite3")
    prices = {
        (ProviderName.OPENAI, "test-model"): ModelPrice(Decimal("1"), Decimal("2"))
    }
    budget = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )
    budget.reserve(
        reservation_id="release-idempotent",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=ModelTask(
            task_id="release-idempotent-test",
            purpose="research",
            user_prompt="reserve then release twice",
            max_output_tokens=100,
        ),
    )
    assert budget.outstanding_reservations() == 1

    budget.release("release-idempotent")
    budget.release("release-idempotent")

    observer = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=Decimal("1"),
    )
    assert observer.outstanding_reservations() == 0
    assert observer.daily_spend() == Decimal("0")
