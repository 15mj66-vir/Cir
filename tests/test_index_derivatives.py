from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from akhand_arth.contracts import Side
from akhand_arth.costs import CostSchedule
from akhand_arth.index_derivatives import (
    Decision,
    DerivativeContract,
    DerivativeQuote,
    DerivativeType,
    IndexPaperExecutor,
    IndexUnderlying,
    OptionRight,
    PaperOrderState,
    StrategyFamily,
    build_index_proposal,
    run_index_futures_backtest,
    select_hybrid,
    walk_forward_index_futures,
)
from akhand_arth.risk_guardian import (
    GuardianError,
    GuardianVerdict,
    RiskGuardian,
    sign_verdict,
)
from akhand_arth.synthetic import bars as synthetic_bars

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
DAY = NOW.date()
EXPIRY = date(2027, 1, 28)
KEY = b"test-only-independent-risk-guardian-key-32-bytes"


def bars(n=60):
    from akhand_arth.bars import Bar

    out = []
    start = NOW - timedelta(minutes=n)
    for i in range(n):
        close = 100 + i * 0.1
        out.append(Bar(
            time=start + timedelta(minutes=i),
            open=close - 0.05,
            high=close + 0.5,
            low=close - 0.5,
            close=close,
            volume=1000 + i,
        ))
    return out


def option_contract(symbol, strike, right=OptionRight.CALL):
    return DerivativeContract(
        instrument_id=symbol,
        symbol=symbol,
        underlying=IndexUnderlying.NIFTY,
        derivative_type=DerivativeType.OPTIDX,
        expiry=EXPIRY,
        lot_size=25,
        tick_size=Decimal("0.05"),
        master_as_of=DAY,
        master_source="nse-test-master",
        master_entitled=True,
        effective_from=DAY,
        strike=Decimal(str(strike)),
        option_right=right,
    )


def quote(symbol, bid, ask, *, at=NOW, size=100_000):
    return DerivativeQuote(
        instrument_id=symbol,
        event_time=at,
        received_at=at,
        bid=bid,
        ask=ask,
        bid_size=size,
        ask_size=size,
        volume=100_000,
        open_interest=500_000,
        change_in_open_interest=10_000,
        implied_volatility=0.18,
        source_id="nse-test-feed",
        provenance="exchange",
        entitled=True,
    )


def candidate():
    contracts = [
        option_contract("NIFTY-CE-95", 95),
        option_contract("NIFTY-CE-100", 100),
        option_contract("NIFTY-CE-105", 105),
    ]
    quotes = [
        quote("NIFTY-CE-95", 7.0, 7.1),
        quote("NIFTY-CE-100", 3.0, 3.04),
        quote("NIFTY-CE-105", 1.0, 1.02),
    ]
    selected = select_hybrid(
        bars(), contracts, quotes,
        underlying=IndexUnderlying.NIFTY, spot=106, now=NOW,
        bars_source_id="nse-index-bars-test", bars_provenance="exchange", bars_entitled=True,
    )
    assert selected.selected is not None
    assert selected.selected.family is StrategyFamily.CALL_DEBIT_SPREAD
    return selected.selected, contracts, quotes


def signed_verdict(proposal, approved=True):
    verdict = GuardianVerdict(
        guardian_id="independent-risk-guardian",
        proposal_hash=proposal.digest,
        approved=approved,
        reasons=[] if approved else ["test veto"],
        assessed_at=NOW,
        expires_at=NOW + timedelta(seconds=20),
        nonce="nonce-1234567890123456",
        signature="0" * 64,
    )
    return sign_verdict(verdict, KEY)


def make_proposal():
    c, contracts, quotes = candidate()
    proposal, total = build_index_proposal(
        c,
        capital_inr=2_000_000,
        estimated_cost_per_lot_inr=20,
        fixed_round_trip_cost_inr=10,
        now=NOW,
        proposal_id="NIFTY-PAPER-1",
    )
    assert total <= 10_000
    assert proposal.estimated_total_loss_inr == pytest.approx(total)
    return proposal, contracts, quotes


def test_missing_bars_returns_no_trade():
    result = select_hybrid(
        bars(20), [], [],
        underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
        bars_source_id="nse-index-bars-test", bars_provenance="exchange", bars_entitled=True,
    )
    assert result.no_trade and result.selected is None


def test_hybrid_selector_builds_defined_risk_debit_spread():
    selected, _, _ = candidate()
    assert selected.family is StrategyFamily.CALL_DEBIT_SPREAD
    assert len(selected.legs) == 2
    assert selected.legs[0].side is Side.BUY
    assert selected.legs[1].side is Side.SELL
    assert selected.max_loss_per_lot > 0
    assert selected.max_profit_per_lot is not None


def test_unentitled_or_synthetic_quotes_are_not_eligible():
    contracts = [option_contract("A", 95), option_contract("B", 100)]
    q1 = quote("A", 7, 7.2).model_copy(update={"entitled": False})
    q2 = quote("B", 3, 3.2).model_copy(update={"provenance": "synthetic"})
    result = select_hybrid(
        bars(), contracts, [q1, q2],
        underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
        bars_source_id="nse-index-bars-test", bars_provenance="exchange", bars_entitled=True,
    )
    assert result.no_trade



def test_unlicensed_underlying_bars_fail_closed():
    contracts = [option_contract("A", 95), option_contract("B", 100)]
    result = select_hybrid(
        bars(), contracts, [quote("A", 7, 7.2), quote("B", 3, 3.2)],
        underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
    )
    assert result.no_trade
    assert "entitlement" in result.reasons[0]


def test_stale_quote_is_rejected():
    contracts = [option_contract("A", 95), option_contract("B", 100)]
    stale = NOW - timedelta(minutes=5)
    result = select_hybrid(
        bars(), contracts,
        [quote("A", 7, 7.2, at=stale), quote("B", 3, 3.2, at=stale)],
        underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
        bars_source_id="nse-index-bars-test", bars_provenance="exchange", bars_entitled=True,
    )
    assert result.no_trade


def test_builder_caps_lots_at_0_5_percent_including_costs():
    proposal, _, _ = make_proposal()
    assert proposal.risk_fraction == 0.005
    assert proposal.max_planned_loss_inr == 10_000
    assert proposal.estimated_total_loss_inr <= 10_000
    assert proposal.lots > 0


def test_yes_and_signed_guardian_are_both_required_for_paper_fill():
    proposal, _, entry_quotes = make_proposal()
    guardian = RiskGuardian(KEY, clock=lambda: NOW)
    executor = IndexPaperExecutor(
        capital_inr=2_000_000, risk_guardian=guardian, clock=lambda: NOW
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    executor.submit(proposal, approval, signed_verdict(proposal))
    order = executor.orders[proposal.proposal_id]
    assert order.state is PaperOrderState.AWAITING_QUOTES

    position = executor.fill(proposal.proposal_id, entry_quotes)
    assert position.entry_cashflow_inr < 0
    assert order.state is PaperOrderState.FILLED
    assert proposal.proposal_id in executor.positions


def test_human_no_blocks_order_even_with_guardian_approval():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.NO, approver="owner")
    with pytest.raises(ValueError, match="decision was NO"):
        executor.submit(proposal, approval, signed_verdict(proposal))


def test_guardian_veto_blocks_order():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    with pytest.raises(GuardianError, match="veto"):
        executor.submit(proposal, approval, signed_verdict(proposal, approved=False))


def test_missing_guardian_key_fails_closed():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(None, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    with pytest.raises(GuardianError, match="key is unavailable"):
        executor.submit(proposal, approval, signed_verdict(proposal))


def test_tampered_guardian_signature_fails_closed():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    bad = signed_verdict(proposal).model_copy(update={"approved": False})
    with pytest.raises(GuardianError, match="signature is invalid"):
        executor.submit(proposal, approval, bad)



def test_paper_close_uses_executable_exit_quotes_and_records_net_pnl():
    proposal, _, entry_quotes = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    executor.submit(proposal, approval, signed_verdict(proposal))
    executor.fill(proposal.proposal_id, entry_quotes)
    exits = [
        quote("NIFTY-CE-100", 4.8, 4.9),
        quote("NIFTY-CE-105", 1.38, 1.4),
    ]
    pnl = executor.close(proposal.proposal_id, exits, actor="owner")
    assert pnl > 0
    assert executor.realised_pnl_inr == pytest.approx(pnl)
    assert proposal.proposal_id not in executor.positions
    assert executor.orders[proposal.proposal_id].state is PaperOrderState.CLOSED

def test_kill_switch_blocks_new_proposals_and_cancels_pending():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    executor.submit(proposal, approval, signed_verdict(proposal))
    assert executor.kill("owner", "test") == [proposal.proposal_id]
    assert executor.orders[proposal.proposal_id].state is PaperOrderState.CANCELLED
    with pytest.raises(ValueError, match="kill switch"):
        executor.submit(proposal, approval, signed_verdict(proposal))


def test_index_futures_backtest_uses_shared_event_engine():
    costs = CostSchedule(
        source="unit-test", as_of=DAY, brokerage_per_order=20,
        buy_tax_rate=0.0001, sell_tax_rate=0.0005, exchange_rate=0.00005,
        gst_rate=0.18, slippage_rate=0.0005,
    )
    result = run_index_futures_backtest(
        synthetic_bars(1500, 2),
        StrategyFamily.LIQUIDITY_SWEEP,
        costs,
        capital_inr=2_000_000,
        lot_size=25,
    )
    summary = result.summary()
    assert "trades" in summary
    assert "max_closed_drawdown" in summary


def test_index_futures_walk_forward_uses_unseen_test_folds():
    costs = CostSchedule(
        source="unit-test", as_of=DAY, brokerage_per_order=0,
        buy_tax_rate=0, sell_tax_rate=0, exchange_rate=0, gst_rate=0, slippage_rate=0,
    )
    data = synthetic_bars(1500, 2)
    result, folds = walk_forward_index_futures(
        data,
        StrategyFamily.LIQUIDITY_SWEEP,
        [{"atr_mult": 1.5}, {"atr_mult": 3.0}],
        costs,
        train=600,
        test=300,
        min_trades=10,
    )
    assert len(folds) == 3
    assert [fold["test_start"] for fold in folds] == [
        data[index].time for index in (600, 900, 1200)
    ]
    assert result.summary()["trades"] == sum(fold["trades"] for fold in folds)


@pytest.mark.parametrize(
    "family",
    [
        StrategyFamily.CALL_DEBIT_SPREAD,
        StrategyFamily.PUT_DEBIT_SPREAD,
        StrategyFamily.PUT_CREDIT_SPREAD,
        StrategyFamily.CALL_CREDIT_SPREAD,
    ],
)
def test_ohlcv_backtest_refuses_option_spreads_without_chain_replay(family):
    costs = CostSchedule(
        source="unit-test", as_of=DAY, brokerage_per_order=0,
        buy_tax_rate=0, sell_tax_rate=0, exchange_rate=0, gst_rate=0, slippage_rate=0,
    )
    with pytest.raises(ValueError, match="option-chain replay"):
        run_index_futures_backtest(synthetic_bars(100, 1), family, costs)


def test_index_futures_backtest_rejects_invalid_configuration():
    costs = CostSchedule(
        source="unit-test", as_of=DAY, brokerage_per_order=0,
        buy_tax_rate=0, sell_tax_rate=0, exchange_rate=0, gst_rate=0, slippage_rate=0,
    )
    with pytest.raises(ValueError, match="must be positive"):
        run_index_futures_backtest(
            synthetic_bars(100, 1), StrategyFamily.LIQUIDITY_SWEEP, costs, capital_inr=0
        )


