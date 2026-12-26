from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_continuous_monitor import PaperMonitorReport
from akhand_arth.paper_execution import PaperFillResult, PaperSimulatedFill
from akhand_arth.paper_exit_execution import PaperExitApproval
from akhand_arth.paper_kill_switch import PaperExitProposal, PaperKillSwitchController
from akhand_arth.paper_trade_approval import ApprovalDecision, PaperTradeApprovalReceipt
from akhand_arth.paper_trade_lifecycle import PaperTradeLifecycle
from akhand_arth.portfolio_risk import PortfolioRiskReport


def receipt():
    return PaperTradeApprovalReceipt(
        request_id="request-1",
        proposal_fingerprint="fingerprint-1",
        asset="NIFTY",
        decision=ApprovalDecision.YES,
        authorized=True,
        decided_at_utc="2026-12-26T09:00:00+00:00",
        reason="explicit YES",
        allocation_amount=1_000.0,
        planned_risk_amount=5.0,
    )


def make_fill():
    return PaperSimulatedFill(
        fill_id="fill-1",
        approval_request_id="request-1",
        proposal_fingerprint="fingerprint-1",
        asset="NIFTY",
        quantity=10,
        reference_price=90.0,
        fill_price=90.0,
        notional=900.0,
        slippage_cost=0.0,
        brokerage=0.0,
        other_costs=0.0,
        total_costs=0.0,
        planned_risk_including_costs=5.0,
        filled_at_utc="2026-12-26T09:00:00+00:00",
    )


def test_blocked_kill_switch_prevents_entry_before_simulation(tmp_path, monkeypatch):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    controller.evaluate(
        PaperMonitorReport(
            monitor_id="blocked",
            observed_at_utc="2026-12-26T09:00:00+00:00",
            status="BLOCKED",
            previous_status=None,
            transition="INITIAL",
            alerts=("test block",),
            total_equity=10_000.0,
            cash_fraction=0.2,
            capital_utilization_fraction=0.8,
            current_drawdown_fraction=0.02,
            risk_allowed=False,
            guardian_allowed=False,
            accounting_reconciled=True,
        ),
        event_id="breach",
    )
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)

    def should_not_run(*args, **kwargs):
        raise AssertionError("fill simulator must not run while kill switch is blocked")

    monkeypatch.setattr(lifecycle_module, "simulate_approved_paper_fill", should_not_run)
    with pytest.raises(ValueError, match="kill switch is BLOCKED"):
        service.enter(
            receipt(),
            reference_price=90,
            lot_size=1,
            slippage_bps=0,
            brokerage=0,
            other_costs=0,
            existing_positions=(),
            risk_limits=None,
            current_equity=10_000,
            peak_equity=10_000,
            filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
        )
    assert ledger.snapshot().positions == {}


def test_armed_entry_posts_fill_and_reconciles(tmp_path, monkeypatch):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    from akhand_arth.strategy_registry import StrategyPromotionEvidence, StrategyRegistry


def promote(registry, strategy_id, version, approval_id):
    return registry.promote_to_active(
        strategy_id=strategy_id,
        version=version,
        evidence=StrategyPromotionEvidence(
            validation_passed=True,
            sample_count=60,
            minimum_sample_count=30,
            approval_id=approval_id,
            approved_by="test-reviewer",
            evidence_sha256="a" * 64,
        ),
    )

    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb-v1",
        family="opening-range-breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    promote(registry, "nifty-orb-v1", 1, "approval-nifty-orb-v1")
    ledger = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=10_000,
        strategy_registry=registry,
    )
    service = PaperTradeLifecycle(
        kill_switch=controller, accounting=ledger, strategy_registry=registry
    )
    risk = SimpleNamespace(allowed=True, violations=())
    monkeypatch.setattr(
        lifecycle_module,
        "simulate_approved_paper_fill",
        lambda *args, **kwargs: PaperFillResult(make_fill(), risk),
    )
    result = service.enter(
        receipt(),
        reference_price=90,
        lot_size=1,
        slippage_bps=0,
        brokerage=0,
        other_costs=0,
        existing_positions=(),
        risk_limits=None,
        current_equity=10_000,
        peak_equity=10_000,
        filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
        strategy_id="nifty-orb-v1",
        strategy_family="opening-range-breakout",
        strategy_version=1,
        setup_tag="ORB_BREAKOUT",
    )
    assert result.accounting_reconciled
    assert result.open_positions == {"NIFTY": 10}
    assert result.cash_balance == 9_100
    metadata = ledger.strategy_metadata()
    assert metadata[0]["strategy_id"] == "nifty-orb-v1"
    assert metadata[0]["strategy_family"] == "opening-range-breakout"
    assert metadata[0]["strategy_version"] == 1
    assert metadata[0]["planned_risk_amount"] == pytest.approx(5.0)


def test_exit_requires_yes_and_updates_fifo_accounting(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    from types import SimpleNamespace

    ledger.record_buy(
        SimpleNamespace(
            execution_mode="paper_only",
            live_order_submitted=False,
            fill_id="fill-seed",
            approval_request_id="request-seed",
            asset="NIFTY",
            quantity=10,
            fill_price=90.0,
            notional=900.0,
            total_costs=0.0,
            slippage_cost=0.0,
            brokerage=0.0,
            other_costs=0.0,
            filled_at_utc="2026-12-26T09:00:00+00:00",
        )
    )
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)
    proposal = PaperExitProposal(
        "position-1", "NIFTY", 10, 98, 99, "CALLER_MARK_AT_OR_BELOW_STOP", 99
    )
    with pytest.raises(ValueError, match="authorized YES"):
        service.exit(
            proposal,
            PaperExitApproval("position-1", "NO", False, approval_id="exit-approval-no"),
            exit_price=98,
            brokerage=0,
            other_costs=0,
            occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
        )
    result = service.exit(
        proposal,
        PaperExitApproval("position-1", "YES", True, approval_id="exit-approval-1"),
        exit_price=98,
        brokerage=2,
        other_costs=1,
        occurred_at=datetime(2026, 12, 26, 10, 1, tzinfo=UTC),
    )
    assert result.accounting_reconciled
    assert result.open_positions == {}
    assert result.exit_result.realized_pnl == pytest.approx(77.0)


def test_entry_approval_request_cannot_be_reused_after_consumption(tmp_path, monkeypatch):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)
    monkeypatch.setattr(
        lifecycle_module,
        "simulate_approved_paper_fill",
        lambda *args, **kwargs: PaperFillResult(
            make_fill(), SimpleNamespace(allowed=True, violations=())
        ),
    )
    kwargs = {
        "reference_price": 90,
        "lot_size": 1,
        "slippage_bps": 0,
        "brokerage": 0,
        "other_costs": 0,
        "existing_positions": (),
        "risk_limits": None,
        "current_equity": 10_000,
        "peak_equity": 10_000,
        "filled_at": datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
    }
    service.enter(receipt(), **kwargs)
    with pytest.raises(ValueError, match="already been consumed"):
        service.enter(receipt(), **kwargs)


def test_failed_fill_releases_in_progress_claim_for_safe_retry(tmp_path, monkeypatch):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)
    calls = {"count": 0}

    def fail_once(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ValueError("simulated pre-fill failure")
        return PaperFillResult(
            make_fill(), SimpleNamespace(allowed=True, violations=())
        )

    monkeypatch.setattr(lifecycle_module, "simulate_approved_paper_fill", fail_once)
    kwargs = {
        "reference_price": 90,
        "lot_size": 1,
        "slippage_bps": 0,
        "brokerage": 0,
        "other_costs": 0,
        "existing_positions": (),
        "risk_limits": None,
        "current_equity": 10_000,
        "peak_equity": 10_000,
        "filled_at": datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
    }
    with pytest.raises(ValueError, match="pre-fill failure"):
        service.enter(receipt(), **kwargs)
    assert ledger.snapshot().positions == {}
    result = service.enter(receipt(), **kwargs)
    assert result.accounting_reconciled
    assert result.open_positions == {"NIFTY": 10}


def test_duplicate_exit_event_is_rejected_without_second_accounting_post(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    from types import SimpleNamespace

    ledger.record_buy(
        SimpleNamespace(
            execution_mode="paper_only",
            live_order_submitted=False,
            fill_id="fill-exit-seed",
            approval_request_id="request-exit-seed",
            asset="NIFTY",
            quantity=10,
            fill_price=90.0,
            notional=900.0,
            total_costs=0.0,
            slippage_cost=0.0,
            brokerage=0.0,
            other_costs=0.0,
            filled_at_utc="2026-12-26T09:00:00+00:00",
        )
    )
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)
    proposal = PaperExitProposal(
        "position-1", "NIFTY", 10, 98, 99, "CALLER_MARK_AT_OR_BELOW_STOP", 99
    )
    approval = PaperExitApproval("position-1", "YES", True, approval_id="exit-approval-1")
    kwargs = {
        "exit_price": 98,
        "brokerage": 2,
        "other_costs": 1,
        "occurred_at": datetime(2026, 12, 26, 10, 1, tzinfo=UTC),
    }
    service.exit(proposal, approval, **kwargs)
    with pytest.raises(ValueError, match="exceeds the open paper position"):
        service.exit(proposal, approval, **kwargs)
    assert ledger.snapshot().positions == {}
    assert ledger.reconcile().reconciled


def test_lifecycle_audit_chain_records_entry_and_verifies(tmp_path, monkeypatch):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module
    from akhand_arth.paper_audit import PaperAuditTrail

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    service = PaperTradeLifecycle(
        kill_switch=controller,
        accounting=ledger,
        audit_trail=audit,
    )
    monkeypatch.setattr(
        lifecycle_module,
        "simulate_approved_paper_fill",
        lambda *args, **kwargs: PaperFillResult(
            make_fill(),
            PortfolioRiskReport(
                allowed=True,
                gross_exposure=900.0,
                gross_exposure_fraction=0.09,
                total_open_risk=5.0,
                total_open_risk_fraction=0.0005,
                current_drawdown_fraction=0.0,
                asset_weights={"NIFTY": 0.09},
                violations=(),
            ),
        ),
    )
    service.enter(
        receipt(),
        reference_price=90,
        lot_size=1,
        slippage_bps=0,
        brokerage=0,
        other_costs=0,
        existing_positions=(),
        risk_limits=None,
        current_equity=10_000,
        peak_equity=10_000,
        filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
    )
    verification = audit.verify()
    assert verification.valid
    assert verification.event_count == 1


def test_registry_gated_entry_rejects_draft_before_claim_or_simulation(
    tmp_path, monkeypatch
):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module
    from akhand_arth.strategy_registry import StrategyRegistry

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    service = PaperTradeLifecycle(
        kill_switch=controller,
        accounting=ledger,
        strategy_registry=registry,
    )

    def should_not_run(*args, **kwargs):
        raise AssertionError("draft strategy must not reach fill simulation")

    monkeypatch.setattr(lifecycle_module, "simulate_approved_paper_fill", should_not_run)
    with pytest.raises(ValueError, match="not ACTIVE"):
        service.enter(
            receipt(),
            reference_price=90,
            lot_size=1,
            slippage_bps=0,
            brokerage=0,
            other_costs=0,
            existing_positions=(),
            risk_limits=None,
            current_equity=10_000,
            peak_equity=10_000,
            filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
            strategy_id="nifty-orb",
            strategy_family="breakout",
            strategy_version=1,
        )
    assert ledger.snapshot().positions == {}
    import sqlite3

    with sqlite3.connect(ledger.database_path) as db:
        claims = db.execute(
            "SELECT COUNT(*) FROM paper_lifecycle_approvals"
        ).fetchone()[0]
    assert claims == 0


def test_registry_gated_entry_accepts_only_matching_active_version(
    tmp_path, monkeypatch
):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module
    from akhand_arth.strategy_registry import StrategyRegistry

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    promote(registry, "nifty-orb", 1, "approval-nifty-orb")
    service = PaperTradeLifecycle(
        kill_switch=controller,
        accounting=ledger,
        strategy_registry=registry,
    )
    monkeypatch.setattr(
        lifecycle_module,
        "simulate_approved_paper_fill",
        lambda *args, **kwargs: PaperFillResult(
            make_fill(), SimpleNamespace(allowed=True, violations=())
        ),
    )
    result = service.enter(
        receipt(),
        reference_price=90,
        lot_size=1,
        slippage_bps=0,
        brokerage=0,
        other_costs=0,
        existing_positions=(),
        risk_limits=None,
        current_equity=10_000,
        peak_equity=10_000,
        filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
        strategy_id="nifty-orb",
        strategy_family="breakout",
        strategy_version=1,
        setup_tag="ORB",
    )
    assert result.accounting_reconciled
    metadata = ledger.strategy_metadata()
    assert metadata[0]["strategy_id"] == "nifty-orb"
    assert metadata[0]["strategy_version"] == 1


def test_registry_gated_entry_rejects_family_mismatch(tmp_path):
    from akhand_arth.strategy_registry import StrategyRegistry

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    registry.set_status(strategy_id="nifty-orb", version=1, status="ACTIVE")
    service = PaperTradeLifecycle(
        kill_switch=controller,
        accounting=ledger,
        strategy_registry=registry,
    )
    with pytest.raises(ValueError, match="family does not match"):
        service.enter(
            receipt(),
            reference_price=90,
            lot_size=1,
            slippage_bps=0,
            brokerage=0,
            other_costs=0,
            existing_positions=(),
            risk_limits=None,
            current_equity=10_000,
            peak_equity=10_000,
            filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
            strategy_id="nifty-orb",
            strategy_family="mean-reversion",
            strategy_version=1,
        )
    assert ledger.snapshot().positions == {}



def test_strategy_linked_entry_without_registry_fails_before_simulation(
    tmp_path, monkeypatch
):
    import akhand_arth.paper_trade_lifecycle as lifecycle_module

    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    service = PaperTradeLifecycle(kill_switch=controller, accounting=ledger)

    def should_not_run(*args, **kwargs):
        raise AssertionError("registry-less strategy must not reach simulation")

    monkeypatch.setattr(lifecycle_module, "simulate_approved_paper_fill", should_not_run)
    with pytest.raises(ValueError, match="registry is required"):
        service.enter(
            receipt(),
            reference_price=90,
            lot_size=1,
            slippage_bps=0,
            brokerage=0,
            other_costs=0,
            existing_positions=(),
            risk_limits=None,
            current_equity=10_000,
            peak_equity=10_000,
            filled_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
            strategy_id="nifty-orb",
            strategy_family="breakout",
        )
    assert ledger.snapshot().positions == {}
