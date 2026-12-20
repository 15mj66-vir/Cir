from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.broker_stream_contract import BrokerStreamContract, SequenceScope
from akhand_arth.broker_stream_cursor import (
    BrokerStreamSequenceError,
    SQLiteBrokerStreamCursorStore,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_stream_cursor_advances_contiguously_and_survives_restart(tmp_path):
    path = tmp_path / "stream.sqlite3"
    store = SQLiteBrokerStreamCursorStore(path)
    initialized = store.initialize("orders", sequence=40, observed_at=NOW)
    assert initialized.last_sequence == 40
    advanced = store.advance(
        "orders", sequence=41, observed_at=NOW + timedelta(seconds=1)
    )
    assert advanced.last_sequence == 41
    restarted = SQLiteBrokerStreamCursorStore(path)
    assert restarted.get("orders").last_sequence == 41


@pytest.mark.parametrize("sequence", [39, 41, 45])
def test_stream_cursor_rejects_duplicate_stale_and_gap_without_advancing(
    tmp_path, sequence
):
    store = SQLiteBrokerStreamCursorStore(tmp_path / "stream.sqlite3")
    store.initialize("orders", sequence=40, observed_at=NOW)
    with pytest.raises(BrokerStreamSequenceError):
        store.advance("orders", sequence=sequence, observed_at=NOW + timedelta(seconds=1))
    assert store.get("orders").last_sequence == 40


def test_stream_cursor_requires_initialization_and_aware_timestamp(tmp_path):
    store = SQLiteBrokerStreamCursorStore(tmp_path / "stream.sqlite3")
    with pytest.raises(BrokerStreamSequenceError, match="not initialized"):
        store.advance("orders", sequence=1, observed_at=NOW)
    with pytest.raises(BrokerStreamSequenceError, match="timezone-aware"):
        store.initialize("orders", sequence=0, observed_at=datetime(2026, 12, 20, 12, 0))


def test_stream_cursor_rejects_duplicate_initialization_and_invalid_values(tmp_path):
    store = SQLiteBrokerStreamCursorStore(tmp_path / "stream.sqlite3")
    store.initialize("orders", sequence=0, observed_at=NOW)
    with pytest.raises(BrokerStreamSequenceError, match="already initialized"):
        store.initialize("orders", sequence=0, observed_at=NOW)
    with pytest.raises(BrokerStreamSequenceError, match="non-negative"):
        store.initialize("trades", sequence=-1, observed_at=NOW)
    with pytest.raises(BrokerStreamSequenceError, match="integer"):
        store.initialize("trades", sequence=True, observed_at=NOW)


def test_stream_contract_requires_documented_contiguous_sequence_scope():
    contract = BrokerStreamContract(
        stream_id="account-orders",
        scope=SequenceScope.ACCOUNT,
        contiguous=True,
        source_document="official broker websocket sequence specification",
        adapter_version="adapter-0.1",
    )
    contract.require_gap_detection()


def test_stream_contract_rejects_undocumented_noncontiguous_sequence():
    contract = BrokerStreamContract(
        stream_id="connection-events",
        scope=SequenceScope.CONNECTION,
        contiguous=False,
        source_document="official broker websocket specification",
        adapter_version="adapter-0.1",
    )
    with pytest.raises(ValueError, match="not documented as contiguous"):
        contract.require_gap_detection()


@pytest.mark.parametrize(
    "values",
    [
        ("", SequenceScope.ACCOUNT, True, "docs", "v1"),
        ("orders", SequenceScope.ACCOUNT, True, "", "v1"),
        ("orders", SequenceScope.ACCOUNT, True, "docs", ""),
    ],
)
def test_stream_contract_requires_complete_provenance(values):
    with pytest.raises(ValueError):
        BrokerStreamContract(
            stream_id=values[0],
            scope=values[1],
            contiguous=values[2],
            source_document=values[3],
            adapter_version=values[4],
        )
