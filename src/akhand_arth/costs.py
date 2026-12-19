"""Transaction costs. Rates change, so they are always supplied with a source and date."""
from __future__ import annotations

from datetime import date

from pydantic import Field

from .contracts import Contract


class CostSchedule(Contract):
    """All rates are fractions of turnover, e.g. 0.001 is 0.1%."""

    source: str = Field(min_length=1)
    as_of: date
    brokerage_per_order: float = Field(ge=0)
    buy_tax_rate: float = Field(ge=0, lt=1)  # stamp duty and any buy-side STT/CTT
    sell_tax_rate: float = Field(ge=0, lt=1)  # sell-side STT/CTT
    exchange_rate: float = Field(ge=0, lt=1)  # exchange and regulator charges, each side
    gst_rate: float = Field(ge=0, lt=1)  # on brokerage and exchange charges
    slippage_rate: float = Field(ge=0, lt=1)  # each side

    @property
    def fixed_round_trip(self) -> float:
        return 2 * self.brokerage_per_order * (1 + self.gst_rate)

    def fees_per_unit(self, buy_price: float, sell_price: float) -> float:
        """Everything proportional to size, excluding slippage."""
        exchange = (buy_price + sell_price) * self.exchange_rate * (1 + self.gst_rate)
        return buy_price * self.buy_tax_rate + sell_price * self.sell_tax_rate + exchange

    def planned_per_unit(self, entry: float, stop: float) -> float:
        """Conservative per-unit cost for sizing: the dearer direction, plus slippage."""
        fees = max(self.fees_per_unit(entry, stop), self.fees_per_unit(stop, entry))
        return fees + (entry + stop) * self.slippage_rate
