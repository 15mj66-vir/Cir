"""Expiry-aware derivatives contract identity and validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from akhand_arth.instrument_master import InstrumentMaster, InstrumentMasterError


class DerivativeContractError(ValueError):
    "Raised when derivatives metadata is incomplete or inconsistent."


@dataclass(frozen=True)
class DerivativeContract:
    instrument_id: str
    underlying_instrument_id: str
    expiry: date
    contract_kind: str  # FUTURE or OPTION
    option_type: str | None = None  # CE or PE
    strike: float | None = None

    def __post_init__(self) -> None:
        if not self.instrument_id.strip() or not self.underlying_instrument_id.strip():
            raise DerivativeContractError("instrument and underlying IDs are required")
        if self.contract_kind not in {"FUTURE", "OPTION"}:
            raise DerivativeContractError("contract_kind must be FUTURE or OPTION")
        if self.contract_kind == "FUTURE":
            if self.option_type is not None or self.strike is not None:
                raise DerivativeContractError("futures cannot carry option type or strike")
        else:
            if self.option_type not in {"CE", "PE"}:
                raise DerivativeContractError("options require CE or PE")
            if self.strike is None or not math.isfinite(self.strike) or self.strike <= 0:
                raise DerivativeContractError("options require a positive finite strike")


def validate_derivative_contract(
    contract: DerivativeContract,
    master: InstrumentMaster,
    *,
    as_of: date,
) -> tuple[object, object]:
    """Resolve both legs against the master and block expired or non-derivative contracts."""
    if contract.expiry < as_of:
        raise DerivativeContractError("derivative contract has expired")
    try:
        instrument = master.get(contract.instrument_id, as_of=as_of)
        underlying = master.get(contract.underlying_instrument_id, as_of=as_of)
    except InstrumentMasterError as exc:
        raise DerivativeContractError(str(exc)) from exc
    if instrument.segment.upper() not in {
        "EQUITY_FUTURES",
        "EQUITY_OPTIONS",
        "CURRENCY_FUTURES",
        "CURRENCY_OPTIONS",
        "COMMODITY_FUTURES",
        "COMMODITY_OPTIONS",
    }:
        raise DerivativeContractError("derivative instrument has non-derivative segment")
    if underlying.segment.upper() not in {"CASH"}:
        raise DerivativeContractError("underlying must resolve to a cash instrument")
    expected = "OPTIONS" if contract.contract_kind == "OPTION" else "FUTURES"
    if expected not in instrument.segment.upper():
        raise DerivativeContractError("contract kind does not match instrument segment")
    if instrument.exchange.upper() != underlying.exchange.upper():
        raise DerivativeContractError("derivative and underlying exchanges differ")
    if contract.contract_kind == "OPTION":
        ticks = contract.strike / instrument.tick_size
        if not math.isclose(ticks, round(ticks), rel_tol=0.0, abs_tol=1e-8):
            raise DerivativeContractError("option strike is not aligned to tick size")
    return instrument, underlying
