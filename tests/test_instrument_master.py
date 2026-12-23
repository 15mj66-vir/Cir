from datetime import UTC, date, datetime
from io import StringIO

import pytest

from akhand_arth.instrument_master import (
    InstrumentMasterError,
    load_instrument_master_csv,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
HEADER = (
    "instrument_id,exchange,segment,symbol,currency,lot_size,contract_multiplier,"
    "tick_size,effective_from,verified_at,source\n"
)
ROW = (
    "NSE:NIFTY-DEC,NSE,EQUITY_FUTURES,NIFTY-DEC,INR,25,1,0.05,"
    "2026-01-01,2026-12-20T12:00:00+00:00,test-master\n"
)


def test_loads_normalized_master_and_validates_order_tick():
    master = load_instrument_master_csv(
        StringIO(HEADER + ROW),
        imported_at=NOW,
        source_name="test import",
    )
    spec = master.validate_order(
        "NSE:NIFTY-DEC",
        quantity_lots=2,
        limit_price=25000.05,
        as_of=date(2026, 12, 20),
    )
    assert spec.lot_size == 25
    with pytest.raises(InstrumentMasterError, match="tick_size"):
        master.validate_order(
            "NSE:NIFTY-DEC",
            quantity_lots=1,
            limit_price=25000.03,
            as_of=date(2026, 12, 20),
        )


def test_duplicate_ids_and_missing_columns_rejected():
    with pytest.raises(InstrumentMasterError, match="duplicate"):
        load_instrument_master_csv(
            StringIO(HEADER + ROW + ROW),
            imported_at=NOW,
            source_name="test",
        )
    with pytest.raises(InstrumentMasterError, match="missing required"):
        load_instrument_master_csv(
            StringIO("symbol,exchange\nNIFTY,NSE\n"),
            imported_at=NOW,
            source_name="test",
        )


def test_unknown_and_not_yet_effective_instruments_rejected():
    master = load_instrument_master_csv(
        StringIO(HEADER + ROW),
        imported_at=NOW,
        source_name="test",
    )
    with pytest.raises(InstrumentMasterError, match="unknown"):
        master.get("missing", as_of=date(2026, 12, 20))
    with pytest.raises(InstrumentMasterError, match="not effective"):
        master.get("NSE:NIFTY-DEC", as_of=date(2025, 12, 31))


def test_naive_verified_at_rejected():
    bad = ROW.replace("2026-12-20T12:00:00+00:00", "2026-12-20T12:00:00")
    with pytest.raises(InstrumentMasterError, match="row"):
        load_instrument_master_csv(
            StringIO(HEADER + bad),
            imported_at=NOW,
            source_name="test",
        )
