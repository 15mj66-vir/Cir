import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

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




def range_bars():
    from akhand_arth.bars import Bar

    start = NOW - timedelta(minutes=60)
    return [
        Bar(
            time=start + timedelta(minutes=i),
            open=100,
            high=100.5,
            low=99.5,
            close=100 + (0.05 if i % 2 else -0.05),
            volume=1000,
        )
        for i in range(60)
    ]


def falling_bars():
    from akhand_arth.bars import Bar

    start = NOW - timedelta(minutes=60)
    return [
        Bar(
            time=start + timedelta(minutes=i),
            open=120 - i * 0.3 + 0.05,
            high=120 - i * 0.3 + 0.5,
            low=120 - i * 0.3 - 0.5,
            close=120 - i * 0.3,
            volume=1200,
        )
        for i in range(60)
    ]


def future_contract():
    return DerivativeContract(
        instrument_id="NIFTY-FUT-2027-01",
        symbol="NIFTY FUT",
        underlying=IndexUnderlying.NIFTY,
        derivative_type=DerivativeType.FUTIDX,
        expiry=EXPIRY,
        lot_size=25,
        tick_size=Decimal("0.05"),
        master_as_of=DAY,
        master_source="nse-test-master",
        master_entitled=True,
        effective_from=DAY,
    )


def test_contract_and_quote_validators_fail_closed():
    with pytest.raises(ValidationError, match="expiry precedes"):
        DerivativeContract(
            instrument_id="OLD",
            symbol="OLD",
            underlying=IndexUnderlying.NIFTY,
            derivative_type=DerivativeType.FUTIDX,
            expiry=DAY - timedelta(days=1),
            lot_size=25,
            tick_size=Decimal("0.05"),
            master_as_of=DAY,
            master_source="nse-test-master",
            master_entitled=True,
            effective_from=DAY,
        )
    with pytest.raises(ValidationError, match="effective_to"):
        DerivativeContract(
            instrument_id="BAD-DATE",
            symbol="BAD",
            underlying=IndexUnderlying.NIFTY,
            derivative_type=DerivativeType.FUTIDX,
            expiry=EXPIRY,
            lot_size=25,
            tick_size=Decimal("0.05"),
            master_as_of=DAY,
            master_source="nse-test-master",
            master_entitled=True,
            effective_from=DAY,
            effective_to=DAY - timedelta(days=1),
        )
    invalid_quote = quote("BAD", 10, 11).model_dump()
    invalid_quote["bid"] = 11
    with pytest.raises(ValidationError, match="positive bid/ask"):
        DerivativeQuote.model_validate(invalid_quote)
    earlier_receive = quote("BAD-TIME", 10, 10.1).model_dump()
    earlier_receive["received_at"] = NOW - timedelta(seconds=1)
    with pytest.raises(ValidationError, match="cannot precede"):
        DerivativeQuote.model_validate(earlier_receive)


def test_quote_problem_reasons_cover_provenance_entitlement_clock_and_depth():
    item = quote("THIN", 10, 10.1, size=0).model_copy(
        update={"provenance": "synthetic", "entitled": False}
    )
    problems = item.problems(NOW, timedelta(seconds=30))
    assert "quote is not exchange/vendor sourced" in problems
    assert "quote data entitlement is not verified" in problems
    assert "quote has no two-sided displayed size" in problems
    future = quote("FUTURE", 10, 10.1, at=NOW + timedelta(seconds=5))
    assert "quote is future-dated or stale" in future.problems(NOW, timedelta(seconds=30))


def test_selector_rejects_naive_clock_nonpositive_spot_duplicate_and_future_bars():
    with pytest.raises(ValueError, match="timezone-aware"):
        select_hybrid(
            bars(), [], [], underlying=IndexUnderlying.NIFTY, spot=100,
            now=datetime(2026, 12, 25, 10),
            bars_source_id="licensed", bars_provenance="exchange", bars_entitled=True,
        )
    with pytest.raises(ValueError, match="spot must be positive"):
        select_hybrid(
            bars(), [], [], underlying=IndexUnderlying.NIFTY, spot=0, now=NOW,
            bars_source_id="licensed", bars_provenance="exchange", bars_entitled=True,
        )
    same_time = bars()
    same_time[-1] = same_time[-2]
    with pytest.raises(ValueError, match="strictly increasing"):
        select_hybrid(
            same_time, [], [], underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
            bars_source_id="licensed", bars_provenance="exchange", bars_entitled=True,
        )
    from akhand_arth.bars import Bar

    future = bars()
    future[-1] = Bar(
        time=NOW + timedelta(seconds=1), open=100, high=101, low=99, close=100, volume=1000
    )
    result = select_hybrid(
        future, [], [], underlying=IndexUnderlying.NIFTY, spot=100, now=NOW,
        bars_source_id="licensed", bars_provenance="exchange", bars_entitled=True,
    )
    assert result.no_trade
    assert "not completed" in result.reasons[0]


def test_call_and_put_credit_spreads_are_selected_in_range_regime():
    contracts = [
        option_contract("PE95", 95, OptionRight.PUT),
        option_contract("PE100", 100, OptionRight.PUT),
        option_contract("CE110", 110, OptionRight.CALL),
        option_contract("CE115", 115, OptionRight.CALL),
    ]
    quotes = [
        quote("PE95", 1.0, 1.02),
        quote("PE100", 3.0, 3.05),
        quote("CE110", 3.0, 3.05),
        quote("CE115", 1.0, 1.02),
    ]
    result = select_hybrid(
        range_bars(), contracts, quotes,
        underlying=IndexUnderlying.NIFTY, spot=105, now=NOW,
        bars_source_id="licensed-index-bars", bars_provenance="exchange", bars_entitled=True,
    )
    families = {c.family for c in result.candidates}
    assert StrategyFamily.PUT_CREDIT_SPREAD in families
    assert StrategyFamily.CALL_CREDIT_SPREAD in families
    assert all(c.max_loss_per_lot > 0 for c in result.candidates)


def test_put_debit_spread_is_selected_in_down_regime():
    contracts = [
        option_contract("PE100", 100, OptionRight.PUT),
        option_contract("PE105", 105, OptionRight.PUT),
    ]
    quotes = [quote("PE100", 2.0, 2.04), quote("PE105", 5.0, 5.05)]
    result = select_hybrid(
        falling_bars(), contracts, quotes,
        underlying=IndexUnderlying.NIFTY, spot=102, now=NOW,
        bars_source_id="licensed-index-bars", bars_provenance="exchange", bars_entitled=True,
    )
    assert result.regime.value == "trend_down"
    assert result.selected is not None
    assert result.selected.family is StrategyFamily.PUT_DEBIT_SPREAD


def test_future_liquidity_sweep_candidate_uses_fresh_entitled_future_quote():
    from akhand_arth.bars import Bar

    start = NOW - timedelta(minutes=60)
    history = [
        Bar(
            time=start + timedelta(minutes=i), open=100,
            high=100.5, low=99.5, close=100 + (0.05 if i % 2 else -0.05),
            volume=1000,
        )
        for i in range(59)
    ]
    history.append(Bar(
        time=start + timedelta(minutes=59), open=100,
        high=101, low=98, close=100.2, volume=3000,
    ))
    fut = future_contract()
    result = select_hybrid(
        history, [fut], [quote(fut.instrument_id, 100, 100.05)],
        underlying=IndexUnderlying.NIFTY, spot=100.2, now=NOW,
        bars_source_id="licensed-index-bars", bars_provenance="exchange", bars_entitled=True,
    )
    assert any(c.family is StrategyFamily.LIQUIDITY_SWEEP for c in result.candidates)
    chosen = next(c for c in result.candidates if c.family is StrategyFamily.LIQUIDITY_SWEEP)
    assert chosen.legs[0].kind == "future"
    assert chosen.evidence_sources


def test_proposal_builder_rejects_invalid_costs_clock_and_lot_mismatch():
    selected, _, _ = candidate()
    with pytest.raises(ValueError, match="costs cannot be negative"):
        build_index_proposal(
            selected, estimated_cost_per_lot_inr=-1,
            fixed_round_trip_cost_inr=0, now=NOW,
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        build_index_proposal(
            selected, estimated_cost_per_lot_inr=1,
            fixed_round_trip_cost_inr=0, now=datetime(2026, 12, 25, 10),
        )
    mismatched = (
        selected.legs[0],
        selected.legs[1].model_copy(update={"lot_size": selected.legs[1].lot_size + 1}),
    )
    with pytest.raises(ValueError, match="same lot size"):
        build_index_proposal(
            selected.model_copy(update={"legs": mismatched}),
            estimated_cost_per_lot_inr=1, fixed_round_trip_cost_inr=0, now=NOW,
        )


def test_executor_rejects_invalid_construction_and_expired_or_duplicate_decisions():
    proposal, _, _ = make_proposal()
    with pytest.raises(ValueError, match="capital must be positive"):
        IndexPaperExecutor(capital_inr=0, risk_guardian=RiskGuardian(KEY))
    executor = IndexPaperExecutor(
        capital_inr=2_000_000, risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    with pytest.raises(ValueError, match="identity"):
        executor.decide(proposal, Decision.YES, approver=" ")
    yes = executor.decide(proposal, Decision.YES, approver="owner")
    with pytest.raises(ValueError, match="final YES/NO"):
        executor.decide(proposal, Decision.NO, approver="owner")
    assert yes.decision is Decision.YES


def test_paper_fill_and_close_enforce_order_state_and_closing_depth():
    proposal, _, entry_quotes = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000, risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    approval = executor.decide(proposal, Decision.YES, approver="owner")
    executor.submit(proposal, approval, signed_verdict(proposal))
    executor.fill(proposal.proposal_id, entry_quotes)
    with pytest.raises(ValueError, match="not awaiting quotes"):
        executor.fill(proposal.proposal_id, entry_quotes)
    thin_close = [
        q.model_copy(update={"bid_size": 0}) if q.instrument_id == proposal.legs[0].contract_id
        else q for q in entry_quotes
    ]
    with pytest.raises(ValueError, match="displayed size"):
        executor.close(proposal.proposal_id, thin_close, actor="owner")


def test_paper_resume_clears_kill_switch():
    proposal, _, _ = make_proposal()
    executor = IndexPaperExecutor(
        capital_inr=2_000_000, risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
    )
    executor.kill("owner", "test")
    assert executor.killed
    executor.resume("owner")
    assert not executor.killed




def test_index_paper_ledger_survives_restart_and_kill_switch(tmp_path):
    proposal, _, entry_quotes = make_proposal()
    state_db = tmp_path / "state" / "index-paper.sqlite3"
    first = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
        state_path=state_db,
    )
    approval = first.decide(proposal, Decision.YES, approver="owner")
    first.submit(proposal, approval, signed_verdict(proposal))
    first.fill(proposal.proposal_id, entry_quotes)
    first.kill("owner", "restart test")

    restored = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
        state_path=state_db,
    )
    assert restored.killed
    assert restored.decisions[proposal.proposal_id] == approval
    assert restored.audit.verify()
    assert restored.orders[proposal.proposal_id].state is PaperOrderState.FILLED
    assert proposal.proposal_id in restored.positions

    exits = [
        quote("NIFTY-CE-100", 4.8, 4.9),
        quote("NIFTY-CE-105", 1.38, 1.4),
    ]
    pnl = restored.close(proposal.proposal_id, exits, actor="owner")
    final = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
        state_path=state_db,
    )
    assert final.killed
    assert final.orders[proposal.proposal_id].state is PaperOrderState.CLOSED
    assert proposal.proposal_id not in final.positions
    assert final.realised_pnl_inr == pytest.approx(pnl)
    final.resume("owner")
    after_resume = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
        state_path=state_db,
    )
    assert not after_resume.killed
    assert after_resume.realised_pnl_inr == pytest.approx(pnl)


def test_corrupt_or_wrong_capital_paper_state_fails_closed(tmp_path):
    state_db = tmp_path / "corrupt.sqlite3"
    with closing(sqlite3.connect(state_db)) as db:
        with db:
            db.execute(
                "CREATE TABLE index_paper_state "
                "(id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)"
            )
            db.execute(
                "INSERT INTO index_paper_state(id, payload) VALUES (1, ?)",
                ("not-json",),
            )
    with pytest.raises(ValueError, match="cannot restore index paper state"):
        IndexPaperExecutor(
            capital_inr=2_000_000,
            risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
            clock=lambda: NOW,
            state_path=state_db,
        )

    proposal, _, _ = make_proposal()
    clean_db = tmp_path / "valid.sqlite3"
    original = IndexPaperExecutor(
        capital_inr=2_000_000,
        risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
        clock=lambda: NOW,
        state_path=clean_db,
    )
    original.decide(proposal, Decision.NO, approver="owner")
    with pytest.raises(ValueError, match="persisted paper capital"):
        IndexPaperExecutor(
            capital_inr=1_000_000,
            risk_guardian=RiskGuardian(KEY, clock=lambda: NOW),
            clock=lambda: NOW,
            state_path=clean_db,
        )
