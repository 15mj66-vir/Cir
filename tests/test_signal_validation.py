from datetime import timedelta

import pytest

from akhand_arth.approval_gate import PaperApprovalGate
from akhand_arth.audit import AuditLog
from akhand_arth.contracts import ApprovalDecision, RiskRequest, Side
from akhand_arth.data_quality import QualityReport
from akhand_arth.indicators import Regime
from akhand_arth.market_pipeline import MarketPipelineResult
from akhand_arth.microstructure import FlowFeatures
from akhand_arth.paper import PaperBroker, PortfolioLimits
from akhand_arth.risk import evaluate_risk
from akhand_arth.signal_validation import (
    create_paper_proposal,
    validate_signal_candidate,
)
from akhand_arth.strategies import Signal, Strategy


def market_and_request(costs, *, entry=100, stop=95, side=Side.BUY, lot_size=50):
    request = RiskRequest(
        capital=2_000_000,
        entry_price=entry,
        stop_price=stop,
        side=side,
        quantity_multiplier=lot_size,
        estimated_round_trip_cost=costs.fixed_round_trip,
        estimated_cost_per_unit=costs.planned_per_unit(entry, stop),
    )
    risk = evaluate_risk(request)
    flow = FlowFeatures(
        mid=100,
        microprice=100,
        spread_bps=2,
        depth_imbalance=0.1,
        order_flow_imbalance=0.2,
        cumulative_delta=100,
        delta_ratio=0.2,
        unclassified_ratio=0,
        absorption=None,
    )
    market = MarketPipelineResult(
        data_eligible=True,
        risk_ready=risk.allowed,
        quality_reasons=(),
        flow=flow,
        regime=Regime.UP,
        risk=risk,
        reasons=tuple(risk.reasons),
    )
    return market, request


def strategy_and_signal(*, side=Side.BUY, distance=5):
    strategy = Strategy("breakout-retest", "1.2.0", 60, lambda _: None)
    signal = Signal(side=side, stop_distance=distance, reason="retest held")
    return strategy, signal


def test_valid_signal_builds_paper_proposal_with_risk_approved_size(costs, clock):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal()
    result = validate_signal_candidate(
        market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert result.accepted
    assert result.side is Side.BUY
    assert result.stop_price == 95
    assert result.risk == market.risk

    proposal = create_paper_proposal(
        result,
        proposal_id="signal-001",
        instrument="NIFTY-FUT",
        lot_size=50,
        expires_at=clock.now + timedelta(minutes=5),
    )
    assert proposal.execution_mode == "paper"
    assert proposal.lots == market.risk.quantity
    assert proposal.estimated_loss == market.risk.estimated_loss


def test_signal_specific_risk_request_must_match_side_entry_stop_and_lot(costs):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal(distance=4)
    result = validate_signal_candidate(
        market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert not result.accepted
    assert "does not match signal" in result.reasons[0]


def test_ineligible_market_and_missing_signal_fail_closed(costs):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal()
    bad_market = MarketPipelineResult(
        data_eligible=False,
        risk_ready=False,
        quality_reasons=("stale",),
        flow=None,
        regime=Regime.UNKNOWN,
        risk=None,
        reasons=("quality gate failed",),
    )
    rejected = validate_signal_candidate(
        bad_market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert not rejected.accepted
    assert rejected.reasons == ("market data is not eligible",)

    missing = validate_signal_candidate(
        market,
        strategy,
        None,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert not missing.accepted
    assert "no signal" in missing.reasons[0]


def test_nonpositive_stop_distance_and_wrong_market_risk_fail_closed(costs):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal(distance=0)
    result = validate_signal_candidate(
        market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert not result.accepted
    assert "stop distance" in result.reasons[0]

    mismatched = MarketPipelineResult(
        data_eligible=True,
        risk_ready=True,
        quality_reasons=(),
        flow=market.flow,
        regime=market.regime,
        risk=evaluate_risk(
            RiskRequest(
                capital=2_000_000,
                entry_price=100,
                stop_price=95,
                side=Side.BUY,
                quantity_multiplier=50,
                estimated_round_trip_cost=0,
            )
        ),
        reasons=(),
    )
    _, valid_signal = strategy_and_signal()
    rejected = validate_signal_candidate(
        mismatched,
        Strategy("breakout-retest", "1.2.0", 60, lambda _: None),
        valid_signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    assert not rejected.accepted
    assert "does not match" in rejected.reasons[0]


def test_only_validated_signal_can_create_proposal(clock):
    from akhand_arth.signal_validation import SignalValidationResult

    with pytest.raises(ValueError, match="fully validated"):
        create_paper_proposal(
            SignalValidationResult(
                False, "s", "1", None, None, None, None, ("denied",)
            ),
            proposal_id="denied",
            instrument="NIFTY-FUT",
            lot_size=50,
            expires_at=clock.now + timedelta(minutes=5),
        )


def test_signal_to_human_yes_to_paper_order_and_audit(costs, clock):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal()
    validated = validate_signal_candidate(
        market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    proposal = create_paper_proposal(
        validated,
        proposal_id="signal-e2e-001",
        instrument="NIFTY-FUT",
        lot_size=50,
        expires_at=clock.now + timedelta(minutes=5),
    )

    audit = AuditLog()
    gate = PaperApprovalGate(clock=clock, audit_log=audit)
    broker = PaperBroker(
        2_000_000,
        costs,
        PortfolioLimits(
            max_open_risk=20_000,
            max_open_trades=2,
            max_daily_loss=10_000,
        ),
        audit=audit,
        clock=clock,
    )

    assert broker.orders == {}
    approval = gate.decide(
        proposal,
        ApprovalDecision.YES,
        approver="human-owner",
        risk=validated.risk,
    )
    assert gate.is_approved_for_paper(proposal, approval)
    order = broker.submit(proposal, approval, QualityReport())
    assert order.key == proposal.proposal_id
    assert order.units == validated.risk.units
    assert broker.audit.verify()
    assert any(entry["action"] == "paper_approval_decided" for entry in audit.entries)


def test_proposal_lot_size_cannot_diverge_from_risk_approved_size(costs, clock):
    market, request = market_and_request(costs)
    strategy, signal = strategy_and_signal()
    validated = validate_signal_candidate(
        market,
        strategy,
        signal,
        entry_price=100,
        lot_size=50,
        risk_request=request,
    )
    with pytest.raises(ValueError, match="risk-approved lot size"):
        create_paper_proposal(
            validated,
            proposal_id="tampered-lot-size",
            instrument="NIFTY-FUT",
            lot_size=25,
            expires_at=clock.now + timedelta(minutes=5),
        )
