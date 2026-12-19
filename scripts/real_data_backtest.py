"""Walk-forward test of the three setups on real Nifty and Bank Nifty bars.

Data (not stored in this repository; clone each into DATA):
  github.com/RishabhVishwakarma1729/quant-data-researcher-assessment  NSE daily OHLC and volume
  github.com/technovusin/nifty50-historical-data                      1-minute Nifty
Run: python scripts/real_data_backtest.py DATA OUT.json
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from random import Random

from akhand_arth.backtest import BacktestConfig, run_backtest, walk_forward
from akhand_arth.bars import Bar
from akhand_arth.contracts import Side
from akhand_arth.costs import CostSchedule
from akhand_arth.strategies import Signal, Strategy, library

IST = timezone(timedelta(hours=5, minutes=30))
CAPITAL = 2_000_000
GRID = [{"atr_mult": x} for x in (1.5, 2.0, 3.0)]
# NSE index futures from 1 April 2026, applied to all years so old results are not flattered.
COSTS = CostSchedule(
    source="NSE index futures 2026: STT 0.05% sell, stamp 0.002% buy, NSE 0.00183% + SEBI "
    "0.0001% each side, GST 18%, Rs 20/order; slippage 0.01% a side is an assumption",
    as_of=date(2026, 12, 19),
    brokerage_per_order=20,
    buy_tax_rate=0.00002,
    sell_tax_rate=0.0005,
    exchange_rate=0.0000193,
    gst_rate=0.18,
    slippage_rate=0.0001,
)


def daily(root: Path, index: str) -> list[Bar]:
    ref = root / "quant-data-researcher-assessment/part_c/data/reference"
    volume, bars = {}, []
    for path in sorted(ref.glob("nse_volume_*.csv")):
        for r in csv.DictReader(open(path)):
            if r["index"] == index:
                volume[r["date"]] = float(r["volume_shares"] or 0)
    for path in sorted(ref.glob("nse_index_ohlc_*.csv")):
        for r in csv.DictReader(open(path)):
            if r["index"] == index and r["date"] in volume:
                o, h, low, c = (float(r[k]) for k in ("open", "high", "low", "close"))
                bars.append(
                    Bar(
                        time=datetime.fromisoformat(r["date"]).replace(tzinfo=IST),
                        open=o,
                        high=max(o, h, c),
                        low=min(o, low, c),
                        close=c,
                        volume=volume[r["date"]],
                    )
                )
    return sorted(bars, key=lambda b: b.time)


def fifteen_minute(root: Path) -> list[Bar]:
    groups: dict[datetime, list[tuple[float, ...]]] = {}
    for path in sorted((root / "nifty50-historical-data/1min").glob("*/*.csv")):
        for r in csv.DictReader(open(path)):
            t = datetime.fromisoformat(r["Timestamp"])
            if not (9, 15) <= (t.hour, t.minute) < (15, 30):
                continue
            key = t.replace(minute=t.minute // 15 * 15, second=0, tzinfo=IST)
            row = tuple(float(r[k]) for k in ("Open", "High", "Low", "Close"))
            groups.setdefault(key, []).append(row)
    return [
        Bar(
            time=t,
            open=g[0][0],
            high=max(x[1] for x in g),
            low=min(x[2] for x in g),
            close=g[-1][3],
            volume=0,
        )
        for t, g in sorted(groups.items())
    ]


def random_entries(
    bars, config, trades: int, start: int, runs: int = 200, sides: list[str] | None = None
) -> list[float]:
    """Same exits, sizing and costs, but entries are coin flips: the bar a setup must beat."""
    from akhand_arth.indicators import atr

    out = []
    for seed in range(runs):
        rng, rate = Random(seed), min(1.0, 1.5 * trades / max(1, len(bars) - start))

        def rule(window, rng=rng, rate=rate):
            if rng.random() > rate:
                return None
            side = Side(rng.choice(sides or ['buy', 'sell']))
            return Signal(side=side, stop_distance=2 * atr(window), reason="random")

        s = run_backtest(bars, Strategy("random", "1", 20, rule), config, start=start).summary()
        if s["trades"]:
            out.append(s["expectancy_r"])
    return sorted(out)


def main(root: Path, out: Path) -> None:
    sets = {
        "Nifty daily": (daily(root, "Nifty 50"), 750, 250, 65, list(library())),
        "Bank Nifty daily": (daily(root, "Bank Nifty"), 750, 250, 30, list(library())),
        # Index volume is missing before 2026, so only the setup that needs no volume is tested.
        "Nifty 15-min": (fifteen_minute(root), 12_500, 3_125, 65, ["liquidity-sweep"]),
    }
    report: dict = {"costs": COSTS.model_dump(mode="json"), "capital": CAPITAL, "tests": []}
    for name, (bars, train, test, lot, names) in sets.items():
        print(name, len(bars), bars[0].time.date(), bars[-1].time.date(), flush=True)
        unit = BacktestConfig(capital=CAPITAL, costs=COSTS)
        for strategy in names:
            result, folds = walk_forward(bars, library()[strategy], GRID, unit, train, test)
            lots, _ = walk_forward(
                bars,
                library()[strategy],
                GRID,
                unit.model_copy(update={"lot_size": float(lot)}),
                train,
                test,
            )
            s = result.summary()
            row = {
                "data": name,
                "strategy": strategy,
                "from": bars[train].time.date().isoformat(),
                "to": bars[-1].time.date().isoformat(),
                **s,
                "folds": len(folds),
                "folds_traded": sum(f["trades"] > 0 for f in folds),
                "real_lot": lot,
                "real_lot_trades": len(lots.trades),
                "real_lot_net_pnl": lots.summary()["net_pnl"],
            }
            if s["trades"] and "15" not in name:
                rnd = random_entries(bars, unit, s["trades"], train)
                row["random_mean_r"] = sum(rnd) / len(rnd)
                row["beats_random_pct"] = 100 * sum(x < s["expectancy_r"] for x in rnd) / len(rnd)
            report["tests"].append(row)
            print(json.dumps(row), flush=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
