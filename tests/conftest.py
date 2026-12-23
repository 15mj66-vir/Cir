from datetime import UTC, date, datetime, timedelta

import pytest

from akhand_arth.contracts import ApprovalDecision, ApprovalRecord, Side, TradeProposal
from akhand_arth.costs import CostSchedule
from akhand_arth.paper import PaperBroker, PortfolioLimits

NOW = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)


class Clock:
    now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def costs():
    return CostSchedule(
        source="test",
        as_of=date(2026, 1, 1),
        brokerage_per_order=20,
        buy_tax_rate=0.0001,
        sell_tax_rate=0.0005,
        exchange_rate=0.00005,
        gst_rate=0.18,
        slippage_rate=0.0005,
    )


@pytest.fixture
def free():
    return CostSchedule(
        source="test",
        as_of=date(2026, 1, 1),
        brokerage_per_order=0,
        buy_tax_rate=0,
        sell_tax_rate=0,
        exchange_rate=0,
        gst_rate=0,
        slippage_rate=0,
    )


@pytest.fixture
def make():
    def build(pid="p1", decision=ApprovalDecision.YES, at=NOW, **changes):
        values = {
            "proposal_id": pid,
            "instrument": "X",
            "side": Side.BUY,
            "entry_price": 100,
            "stop_price": 95,
            "lots": 10,
            "lot_size": 50,
            "estimated_loss": 2700,
            "strategy": "s",
            "strategy_version": "1",
            "expires_at": NOW + timedelta(minutes=10),
        } | changes
        p = TradeProposal(**values)
        return p, ApprovalRecord(
            proposal_id=pid,
            proposal_hash=p.digest,
            decision=decision,
            approver="owner",
            approved_at=at,
        )

    return build


@pytest.fixture
def broker(costs, clock):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    return PaperBroker(2_000_000, costs, limits, clock=clock)
