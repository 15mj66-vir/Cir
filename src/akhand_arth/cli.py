"""Command line: akhand-arth demo | benchmark | backtest | hub."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from functools import partial
from pathlib import Path

from . import synthetic
from .agents import initial_cohort
from .backtest import BacktestConfig, run_backtest, walk_forward
from .bars import load_bars_csv
from .benchmark import run_benchmark
from .builder import StrategySpec, build
from .contracts import (
    AgentTask,
    ApprovalDecision,
    ApprovalRecord,
    RiskRequest,
    Side,
    TradeProposal,
    utc_now,
)
from .costs import CostSchedule
from .data_quality import check_events
from .microstructure import compute_features
from .orchestration import AdvisoryOrchestrator
from .paper import GateError, PaperBroker, PortfolioLimits
from .risk import evaluate_risk
from .strategies import library
from .super_brain import HubRequest, run_hub

GRID = [{"atr_mult": x} for x in (1.5, 2.0, 3.0)]


def demo(ask=input) -> int:
    """One full synthetic trade: data, agents, risk, your Yes/No, paper fill, stop, audit."""
    costs = CostSchedule(
        source="DEMO VALUES, NOT REAL CHARGES", as_of=utc_now().date(), brokerage_per_order=20,
        buy_tax_rate=0.0001, sell_tax_rate=0.0005, exchange_rate=0.00005, gst_rate=0.18,
        slippage_rate=0.0002,
    )
    capital, now = 2_000_000.0, utc_now()
    books, trades = synthetic.order_flow(pressure=0.5, end=now, instrument="DEMO")
    quality = check_events(
        [*books, *trades], now, timedelta(seconds=5), frozenset({"synthetic"})
    )
    flow = compute_features(books, trades)
    entry, stop = books[-1].asks[0].price, round(books[-1].asks[0].price - 2, 2)
    request = RiskRequest(
        capital=capital, entry_price=entry, stop_price=stop, side=Side.BUY, quantity_multiplier=50,
        estimated_round_trip_cost=costs.fixed_round_trip,
        estimated_cost_per_unit=costs.planned_per_unit(entry, stop),
    )
    review = AdvisoryOrchestrator(initial_cohort()).review(
        AgentTask(
            task_id="demo", objective="Is a long reasonable?", instrument="DEMO",
            context={
                "bars": synthetic.bars(60, 3, 0.006), "flow": flow, "risk_request": request,
                "data_problems": quality.reasons,
            },
        )
    )
    print("SYNTHETIC DATA - not a real trade\n")
    for run in review.final_round:
        print(f"  {run.agent_id}: {run.finding.summary if run.finding else run.error}")
    print(f"  consensus: {review.consensus.stance} (score {review.consensus.score:+.2f})\n")
    risk = evaluate_risk(request)
    if not risk.allowed:
        print("Denied:", risk.reasons)
        return 1
    proposal = TradeProposal(
        proposal_id="demo-1", instrument="DEMO", side=Side.BUY, entry_price=entry, stop_price=stop,
        lots=risk.quantity, lot_size=50, estimated_loss=risk.estimated_loss, strategy="demo",
        strategy_version="1", expires_at=now + timedelta(minutes=5),
    )
    print(f"  BUY {risk.units:.0f} DEMO at {entry}, stop {stop}")
    print(f"  planned loss {risk.estimated_loss:.0f} of {risk.max_planned_loss:.0f} allowed")
    yes = ask("\nApprove this PAPER trade? (yes/no): ").strip().lower() == "yes"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=1, max_daily_loss=10_000)
    broker = PaperBroker(capital, costs, limits)
    approval = ApprovalRecord(
        proposal_id="demo-1", proposal_hash=proposal.digest, approver="demo user",
        decision=ApprovalDecision.YES if yes else ApprovalDecision.NO,
    )
    try:
        broker.submit(proposal, approval, quality)
    except GateError as exc:
        print("Denied:", exc)
        return 0
    broker.on_quote("DEMO", entry - 0.05, entry, 1e9)
    broker.trail_stop("demo-1", entry + 5, 1.0, 2.0)
    broker.on_quote("DEMO", entry + 2.95, entry + 3, 1e9)
    print(f"  net paper result {broker.realised_today:.0f}; audit intact: {broker.audit.verify()}")
    print("  steps:", " -> ".join(e["action"] for e in broker.audit.entries))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="akhand-arth", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="one synthetic paper trade, with your approval")
    commands.add_parser("benchmark", help="measure the agent cohort")
    bt = commands.add_parser("backtest", help="test a strategy on your own bars")
    bt.add_argument("--bars", required=True, help="CSV: time,open,high,low,close,volume")
    bt.add_argument("--costs", required=True, help="JSON cost schedule, see config/")
    pick = bt.add_mutually_exclusive_group(required=True)
    pick.add_argument("--strategy", choices=sorted(library()))
    pick.add_argument("--spec", help="your own strategy as JSON, see config/")
    bt.add_argument("--capital", type=float, default=2_000_000)
    bt.add_argument("--lot-size", type=float, default=1)
    bt.add_argument("--walk-forward", nargs=2, type=int, metavar=("TRAIN", "TEST"))
    hub = commands.add_parser("hub", help="run all 21 departments once on your own bars")
    hub.add_argument("--bars", required=True, help="CSV: time,open,high,low,close,volume")
    hub.add_argument("--costs", required=True, help="JSON cost schedule, see config/")
    hub.add_argument("--instrument", required=True)
    hub.add_argument("--venue", default="NSE", choices=["NSE", "BSE", "MCX"])
    hub.add_argument("--timeframe", default="1d")
    hub.add_argument("--bars-per-year", type=int, default=252)
    hub.add_argument("--lot-size", type=float, default=1)
    hub.add_argument("--max-age-minutes", type=float, default=15)
    hub.add_argument("--licensed", action="store_true", help="you may use this price data")
    hub.add_argument("--extra", help="JSON with option, future, news, fundamentals, ...")
    args = parser.parse_args(argv)
    if args.command == "hub":
        extra = json.loads(Path(args.extra).read_text(encoding="utf-8")) if args.extra else {}
        request = HubRequest.model_validate(
            extra
            | {
                "run_id": f"cli-{utc_now():%Y%m%dT%H%M%S}", "instrument": args.instrument,
                "venue": args.venue, "timeframe": args.timeframe, "source_ref": args.bars,
                "bars_per_year": args.bars_per_year, "lot_size": args.lot_size,
                "licensed": args.licensed, "max_bar_age_minutes": args.max_age_minutes,
                "bars": load_bars_csv(args.bars)[-5000:],
                "costs": json.loads(Path(args.costs).read_text(encoding="utf-8")),
            }
        )
        print(run_hub(request).model_dump_json(indent=2))
        return 0
    if args.command == "demo":
        return demo()
    if args.command == "benchmark":
        print(json.dumps(run_benchmark(), indent=2))
        return 0
    costs = CostSchedule.model_validate_json(Path(args.costs).read_text(encoding="utf-8"))
    config = BacktestConfig(capital=args.capital, costs=costs, lot_size=args.lot_size)
    data = load_bars_csv(args.bars)
    if args.spec:
        spec = StrategySpec.model_validate_json(Path(args.spec).read_text(encoding="utf-8"))
        factory, name = partial(build, spec), spec.name
    else:
        factory, name = library()[args.strategy], args.strategy
    report: dict = {"strategy": name, "bars": len(data), "cost_source": costs.source}
    if args.walk_forward:
        result, folds = walk_forward(data, factory, GRID, config, *args.walk_forward)
        report |= {"out_of_sample": result.summary(), "folds": folds}
    else:
        report["in_sample"] = run_backtest(data, factory(), config).summary()
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
