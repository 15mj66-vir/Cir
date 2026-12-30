import pytest

from akhand_arth.provider_gateway import ModelTask, ProviderError, ProviderName
from akhand_arth.usage_budget import ModelPrice, SQLiteUsageBudget, UsageBudget


def dec(value):
    from decimal import Decimal

    return Decimal(value)


PRICE = ModelPrice(
    input_usd_per_million=dec("1.00"),
    output_usd_per_million=dec("2.00"),
)


def task(*, max_output_tokens=100):
    return ModelTask(
        task_id="budget-test",
        purpose="research",
        system_prompt="Be precise",
        user_prompt="Review the supplied market data",
        max_output_tokens=max_output_tokens,
    )


def budget(*, total="1.00", provider="1.00"):
    return UsageBudget(
        prices={(ProviderName.OPENAI, "test-model"): PRICE},
        daily_total_cap_usd=dec(total),
        daily_provider_caps_usd={ProviderName.OPENAI: dec(provider)},
    )


def test_reserve_and_settle_records_actual_cost():
    ledger = budget()
    reservation = ledger.reserve(
        reservation_id="call-1",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(),
    )
    assert reservation.reserved_usd > 0
    charge = ledger.settle(
        "call-1",
        input_tokens=1000,
        output_tokens=500,
    )
    assert charge.charged_usd == dec("0.002")
    assert ledger.daily_spend() == dec("0.002")
    assert ledger.outstanding_reservations() == 0


def test_preflight_rejects_call_that_exceeds_daily_cap():
    ledger = budget(total="0.00001", provider="1.00")
    with pytest.raises(ProviderError, match="total AI usage budget"):
        ledger.reserve(
            reservation_id="too-large",
            provider=ProviderName.OPENAI,
            model="test-model",
            task=task(max_output_tokens=1000),
        )


def test_provider_specific_cap_is_enforced():
    ledger = budget(total="1.00", provider="0.00001")
    with pytest.raises(ProviderError, match="provider budget"):
        ledger.reserve(
            reservation_id="provider-cap",
            provider=ProviderName.OPENAI,
            model="test-model",
            task=task(max_output_tokens=1000),
        )


def test_duplicate_reservation_is_rejected():
    ledger = budget()
    args = {
        "reservation_id": "same-id",
        "provider": ProviderName.OPENAI,
        "model": "test-model",
        "task": task(),
    }
    ledger.reserve(**args)
    with pytest.raises(ProviderError, match="duplicate"):
        ledger.reserve(**args)


def test_failed_call_can_release_reserved_budget():
    ledger = budget()
    ledger.reserve(
        reservation_id="failed-call",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(),
    )
    ledger.release("failed-call")
    assert ledger.outstanding_reservations() == 0
    assert ledger.daily_spend() == 0


def test_missing_usage_fields_use_conservative_input_estimate():
    ledger = budget()
    reservation = ledger.reserve(
        reservation_id="missing-usage",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(),
    )
    charge = ledger.settle(
        "missing-usage",
        input_tokens=None,
        output_tokens=None,
    )
    assert charge.input_tokens == reservation.estimated_input_tokens
    assert charge.output_tokens == 0
    assert charge.charged_usd > 0


def test_unknown_model_price_fails_closed():
    ledger = budget()
    with pytest.raises(ProviderError, match="no configured price"):
        ledger.reserve(
            reservation_id="unknown-model",
            provider=ProviderName.OPENAI,
            model="not-priced",
            task=task(),
        )


def test_completed_call_records_actual_charge_even_if_estimate_was_low():
    ledger = budget(total="0.0001", provider="0.0001")
    ledger.reserve(
        reservation_id="underestimated-call",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(max_output_tokens=1),
    )
    charge = ledger.settle(
        "underestimated-call",
        input_tokens=1000,
        output_tokens=1000,
    )
    assert charge.budget_exceeded is True
    assert ledger.daily_spend() == dec("0.003")


def test_sqlite_budget_persists_actual_spend_across_instances(tmp_path):
    database = str(tmp_path / "usage.sqlite3")
    prices = {(ProviderName.OPENAI, "test-model"): PRICE}
    first = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=dec("1.00"),
    )
    first.reserve(
        reservation_id="persisted-call",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(),
    )
    first.settle("persisted-call", input_tokens=1000, output_tokens=500)
    second = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=dec("1.00"),
    )
    assert second.daily_spend() == dec("0.002")
    assert second.outstanding_reservations() == 0


def test_sqlite_budget_reservations_are_shared_and_atomic(tmp_path):
    database = str(tmp_path / "shared-usage.sqlite3")
    prices = {(ProviderName.OPENAI, "test-model"): PRICE}
    first = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=dec("0.0003"),
    )
    second = SQLiteUsageBudget(
        database,
        prices=prices,
        daily_total_cap_usd=dec("0.0003"),
    )
    first.reserve(
        reservation_id="worker-a",
        provider=ProviderName.OPENAI,
        model="test-model",
        task=task(max_output_tokens=100),
    )
    with pytest.raises(ProviderError, match="budget"):
        second.reserve(
            reservation_id="worker-b",
            provider=ProviderName.OPENAI,
            model="test-model",
            task=task(max_output_tokens=100),
        )
    assert second.outstanding_reservations() == 1


def test_sqlite_budget_rejects_ephemeral_database():
    with pytest.raises(ValueError, match="persistent database path"):
        SQLiteUsageBudget(
            ":memory:",
            prices={(ProviderName.OPENAI, "test-model"): PRICE},
            daily_total_cap_usd=dec("1.00"),
        )


def test_sqlite_totals_are_exact_at_the_cap(tmp_path):
    ledger = SQLiteUsageBudget(
        str(tmp_path / "exact.sqlite3"),
        prices={(ProviderName.OPENAI, "test-model"): ModelPrice(dec("0.1"), dec("0"))},
        daily_total_cap_usd=dec("1"),
    )
    for i in range(3):
        ledger.reserve(
            reservation_id=str(i), provider=ProviderName.OPENAI, model="test-model", task=task()
        )
        charge = ledger.settle(str(i), input_tokens=1_000_000, output_tokens=0)
        assert charge.charged_usd == dec("0.1")
    assert ledger.daily_spend() == dec("0.3")


def test_unknown_usage_is_charged_at_the_full_reservation(tmp_path):
    prices = {(ProviderName.OPENAI, "test-model"): PRICE}
    for ledger in (
        UsageBudget(prices=prices, daily_total_cap_usd=dec("1")),
        SQLiteUsageBudget(str(tmp_path / "u.db"), prices=prices, daily_total_cap_usd=dec("1")),
    ):
        held = ledger.reserve(
            reservation_id="x", provider=ProviderName.OPENAI, model="test-model", task=task()
        )
        charge = ledger.settle("x", input_tokens=None, output_tokens=None)
        assert charge.charged_usd == held.reserved_usd


def test_sqlite_budget_closes_schema_bootstrap_connection(tmp_path, monkeypatch):
    import sqlite3

    original_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    SQLiteUsageBudget(
        str(tmp_path / "bootstrap-close.sqlite3"),
        prices={(ProviderName.OPENAI, "test-model"): PRICE},
        daily_total_cap_usd=dec("1.00"),
    )

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")


def test_sqlite_budget_closes_bootstrap_connection_when_schema_creation_fails(
    tmp_path, monkeypatch
):
    import sqlite3

    database = str(tmp_path / "bootstrap-failure.sqlite3")
    original_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_authorizer(
            lambda action, *_: (
                sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_CREATE_TABLE
                else sqlite3.SQLITE_OK
            )
        )
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        SQLiteUsageBudget(
            database,
            prices={(ProviderName.OPENAI, "test-model"): PRICE},
            daily_total_cap_usd=dec("1.00"),
        )

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")


def test_sqlite_budget_rolls_back_partial_schema_and_closes_connection(tmp_path, monkeypatch):
    import sqlite3

    database = str(tmp_path / "bootstrap-second-table-failure.sqlite3")
    original_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)

        def authorize(action, arg1, *_):
            if action == sqlite3.SQLITE_CREATE_TABLE and arg1 == "usage_charges":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        SQLiteUsageBudget(
            database,
            prices={(ProviderName.OPENAI, "test-model"): PRICE},
            daily_total_cap_usd=dec("1.00"),
        )

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")

    with original_connect(database) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    assert tables == []



def test_sqlite_budget_closes_bootstrap_connection_when_wal_setup_fails(
    tmp_path, monkeypatch
):
    import sqlite3

    database = str(tmp_path / "bootstrap-wal-failure.sqlite3")
    original_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_authorizer(
            lambda action, arg1, *_: (
                sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_PRAGMA and arg1 == "journal_mode"
                else sqlite3.SQLITE_OK
            )
        )
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        SQLiteUsageBudget(
            database,
            prices={(ProviderName.OPENAI, "test-model"): PRICE},
            daily_total_cap_usd=dec("1.00"),
        )

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        opened[0].execute("SELECT 1")
