"""Run the Super Brain on real Nifty bars, once per trading day, seeing only the past.

Usage: python scripts/super_brain_real_data.py INDEX.parquet OUT.json
INDEX.parquet holds 1-minute index bars: timestamp, open, high, low, close, trading_day.
Needs pandas and pyarrow (not dependencies of the package).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path

import pandas as pd

from akhand_arth.bars import Bar
from akhand_arth.costs import CostSchedule
from akhand_arth.super_brain import HubRequest, run_hub

ROOT = Path(__file__).resolve().parents[1]
COSTS = CostSchedule.model_validate_json((ROOT / "config/costs.example.json").read_text())
STEP, WINDOW = 5, 1500  # every 5th decision point, with at most this many past bars


def load(path: str, rule: str | None) -> list[Bar]:
    frame = pd.read_parquet(path).sort_values("timestamp").set_index("timestamp")
    frame = frame.between_time("09:15", "15:29")
    how = {"open": "first", "high": "max", "low": "min", "close": "last"}
    groups = frame.groupby(["trading_day"] + ([pd.Grouper(freq=rule)] if rule else []))
    table = groups.agg(how).dropna()
    ends = groups.apply(lambda g: g.index[-1], include_groups=False).loc[table.index]
    # The bar is complete one minute after its last 1-minute bar opened. An index has no volume.
    return [
        Bar(time=t + timedelta(minutes=1), open=r.open, high=r.high, low=r.low, close=r.close,
            volume=0)
        for t, r in zip(ends, table.itertuples(), strict=True)
    ]


def one(job) -> dict:
    bars, timeframe, per_year = job
    result = run_hub(
        HubRequest(
            run_id=bars[-1].time.isoformat(), instrument="NIFTY", venue="NSE",
            timeframe=timeframe, bars_per_year=per_year, source_ref="real Nifty 1-minute history",
            licensed=True, bars=bars, costs=COSTS, lot_size=65,
        ),
        now=bars[-1].time,
    )
    d = {r.department_id: r for r in result.departments}
    return {
        "at": result.run_id, "decision": result.decision,
        "blocked_by": [r.name for r in result.departments if r.status == "blocked"],
        "errors": [f"{r.name}: {r.summary}" for r in result.departments if r.status == "error"],
        "signals": list(d["strategy-generation"].metrics),
        "proven": [n for n, m in d["backtesting"].metrics.items() if m["passed"]],
        "cycle_proven": d["market-cycle"].metrics["proven"],
        "model_useful": d["ai-ml"].metrics["useful"],
        "last": result.model_dump(mode="json"),
    }


def main(source: str, out: str) -> None:
    report = {"costs": COSTS.source, "note": "index bars carry no volume, so rules that need "
              "volume cannot signal here"}
    with ProcessPoolExecutor() as pool:
        for name, rule, per_year in (("1d", None, 250), ("15m", "15min", 6250)):
            bars = load(source, rule)
            ends = range(400, len(bars) + 1, STEP if rule is None else 25 * STEP)
            jobs = [(bars[max(0, e - WINDOW) : e], name, per_year) for e in ends]
            runs = list(pool.map(one, jobs, chunksize=4))
            report[name] = {
                "bars": len(bars), "from": str(bars[0].time), "to": str(bars[-1].time),
                "runs": len(runs), "decisions": Counter(r["decision"] for r in runs),
                "with_signal": sum(bool(r["signals"]) for r in runs),
                "runs_with_a_proven_strategy": sum(bool(r["proven"]) for r in runs),
                "runs_with_a_proven_cycle": sum(r["cycle_proven"] for r in runs),
                "runs_where_the_model_was_useful": sum(r["model_useful"] for r in runs),
                "blocked_by": Counter(b for r in runs for b in r["blocked_by"]),
                "errors": sorted({e for r in runs for e in r["errors"]}),
                "proposals": [r["at"] for r in runs if r["decision"] != "NO_TRADE"],
                "last_run": [
                    {k: x[k] for k in ("name", "status", "stance", "summary")}
                    for x in runs[-1]["last"]["departments"]
                ],
            }
    Path(out).write_text(json.dumps(report, indent=1, default=str) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
