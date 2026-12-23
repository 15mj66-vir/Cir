from datetime import UTC, date, datetime
from io import StringIO

import pytest

from akhand_arth.derivatives_contracts import (
    DerivativeContract,
    DerivativeContractError,
    validate_derivative_contract,
)
from akhand_arth.instrument_master import load_instrument_master_csv

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
CSV = (
    "instrument_id,exchange,segment,symbol,currency,lot_size,contract_multiplier,"
    "tick_size,effective_from,verified_at,source\n"
    "IDX-CASH,NSE,CASH,NIFTY,INR,1,1,0.05,2026-01-01,"
    "2026-12-20T12:00:00+00:00,master\n"
    "IDX-FUT,NSE,EQUITY_FUTURES,NIFTY-DEC-FUT,INR,25,1,0.05,2026-01-01,"
    "2026-12-20T12:00:00+00:00,master\n"
    "IDX-OPT,NSE,EQUITY_OPTIONS,NIFTY-DEC-25000-CE,INR,25,1,0.05,2026-01-01,"
    "2026-12-20T12:00:00+00:00,master\n"
)


def master():
    return load_instrument_master_csv(
        StringIO(CSV),
        imported_at=NOW,
        source_name="fixture",
    )


def test_future_and_option_contracts_resolve_to_underlying():
    future = DerivativeContract("IDX-FUT", "IDX-CASH", date(2026, 12, 31), "FUTURE")
    option = DerivativeContract(
        "IDX-OPT",
        "IDX-CASH",
        date(2026, 12, 31),
        "OPTION",
        "CE",
        25000,
    )
    validated = validate_derivative_contract(future, master(), as_of=NOW.date())
    assert validated[0].symbol == "NIFTY-DEC-FUT"
    assert validate_derivative_contract(option, master(), as_of=NOW.date())[1].symbol == "NIFTY"


def test_expired_mismatched_and_invalid_contracts_rejected():
    with pytest.raises(DerivativeContractError, match="expired"):
        validate_derivative_contract(
            DerivativeContract("IDX-FUT", "IDX-CASH", date(2026, 12, 19), "FUTURE"),
            master(),
            as_of=NOW.date(),
        )
    with pytest.raises(DerivativeContractError, match="tick size"):
        validate_derivative_contract(
            DerivativeContract("IDX-OPT", "IDX-CASH", date(2026, 12, 31), "OPTION", "CE", 25000.03),
            master(),
            as_of=NOW.date(),
        )
    with pytest.raises(DerivativeContractError, match="CE or PE"):
        DerivativeContract("IDX-OPT", "IDX-CASH", date(2026, 12, 31), "OPTION", "CALL", 25000)
