"""Intraday department test: 15-minute Opening Range Breakout on Nifty (index futures costs).

Data (not stored here): github.com/technovusin/nifty50-historical-data, folder 1min/.
Rule: opening range = 09:15-09:30 high/low. First 15-minute close above the high (long) or below
the low (short) before 13:00 enters at the next bar's open. Stop = other side of the range,
capped at 1.5x the range; exit at 15:15 at the latest. One trade a day. 0.5% planned risk.
In-sample 2017-2021, out-of-sample 2022-2026.
Run: python scripts/money_making_intraday.py NIFTY_1MIN_DIR OUT_JSON
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from random import Random

from akhand_arth.contracts import RiskRequest, Side
from akhand_arth.costs import CostSchedule
from akhand_arth.money_making.engine import Trade
from akhand_arth.money_making.validation import monte_carlo, trade_metrics
from akhand_arth.risk import evaluate_risk

CAPITAL = 2_000_000
COSTS = CostSchedule(
    source="NSE index futures 2026: STT 0.05% sell, stamp 0.002% buy, NSE+SEBI, GST 18%, "
    "Rs 20/order; slippage 0.01% a side assumed",
    as_of=date(2026, 12, 21),
    brokerage_per_order=20,
    buy_tax_rate=0.00002,
    sell_tax_rate=0.0005,
    exchange_rate=0.0000193,
    gst_rate=0.18,
    slippage_rate=0.0001,
)


def load(root: Path) -> dict[date, list[tuple]]:
    days: dict[date, dict[tuple, list]] = defaultdict(dict)
    for path in sorted(root.glob("*/*.csv")):
        for r in csv.DictReader(open(path)):
            t = datetime.fromisoformat(r["Timestamp"])
            if not (9, 15) <= (t.hour, t.minute) < (15, 30):
                continue
            key = (t.hour, t.minute // 15 * 15)
            o, h, lo, c = (float(r[k]) for k in ("Open", "High", "Low", "Close"))
            b = days[t.date()].get(key)
            days[t.date()][key] = (
                [o, h, lo, c] if b is None else [b[0], max(b[1], h), min(b[2], lo), c]
            )
    return {
        d: [(k, *v) for k, v in sorted(g.items())] for d, g in sorted(days.items()) if len(g) >= 20
    }


def trade_day(d: date, bars: list[tuple], forced: tuple[int, int] | None = None) -> Trade | None:
    orh, orl = bars[0][2], bars[0][3]
    rng = orh - orl
    if rng <= 0:
        return None
    for k in range(1, len(bars) - 1):
        (hh, mm), c = bars[k][0], bars[k][4]
        if (hh, mm) >= (13, 0):
            return None
        if forced is not None:
            sign = forced[0] if k == forced[1] else 0
        else:
            sign = 1 if c > orh else -1 if c < orl else 0
        if not sign:
            continue
        raw = bars[k + 1][1]
        stop = orl if sign > 0 else orh
        if abs(raw - stop) > 1.5 * rng:
            stop = raw - sign * 1.5 * rng
        if sign * (raw - stop) <= 0:
            return None
        dec = evaluate_risk(
            RiskRequest(
                capital=CAPITAL,
                entry_price=raw,
                stop_price=stop,
                side=Side.BUY if sign > 0 else Side.SELL,
                estimated_round_trip_cost=COSTS.fixed_round_trip,
                estimated_cost_per_unit=COSTS.planned_per_unit(raw, stop),
            )
        )
        if not dec.allowed:
            return None
        out, why = None, ""
        for j in range(k + 1, len(bars)):
            (h2, m2), o2, hi2, lo2, c2 = bars[j]
            if (lo2 <= stop) if sign > 0 else (hi2 >= stop):
                out, why = (o2 if sign * (o2 - stop) <= 0 else stop), "stop"
                break
            if (h2, m2) >= (15, 15):
                out, why = c2, "15:15 exit"
                break
        if out is None:
            out, why = bars[-1][4], "day end"
        entry = raw * (1 + sign * COSTS.slippage_rate)
        ex = out * (1 - sign * COSTS.slippage_rate)
        buy, sell = (entry, ex) if sign > 0 else (ex, entry)
        net = (sell - buy - COSTS.fees_per_unit(buy, sell)) * dec.units - COSTS.fixed_round_trip
        return Trade(
            "NIFTY",
            "orb_15m",
            "long" if sign > 0 else "short",
            d,
            d,
            entry,
            ex,
            dec.units,
            net,
            dec.estimated_loss,
            why,
            k,
            j,
        )
    return None


def main(root: Path, out: Path) -> None:
    days = load(root)
    trades = [t for d, b in days.items() if (t := trade_day(d, b)) is not None]
    split = date(2022, 1, 1)
    ins, oos = (
        [t for t in trades if t.entry_date < split],
        [t for t in trades if t.entry_date >= split],
    )
    rng, means = Random(5), []
    for _ in range(20):  # same days, random direction and random entry bar before 13:00
        rs = []
        for t in oos:
            b = days[t.entry_date]
            k = rng.randint(1, min(14, len(b) - 2))
            rt = trade_day(t.entry_date, b, (rng.choice((1, -1)), k))
            if rt:
                rs.append(rt.r)
        if rs:
            means.append(sum(rs) / len(rs))
    mo = trade_metrics(oos)
    report = {
        "rule": __doc__.split("Run:")[0].strip(),
        "days": [str(min(days)), str(max(days))],
        "costs": COSTS.source,
        "in_sample": trade_metrics(ins),
        "out_of_sample": mo,
        "oos_long": trade_metrics([t for t in oos if t.side == "long"]),
        "oos_short": trade_metrics([t for t in oos if t.side == "short"]),
        "monte_carlo_oos": monte_carlo([t.r for t in oos]),
        "random_entry_oos": {
            "random_mean_r": sum(means) / len(means),
            "beats_random_pct": 100 * sum(mo["expectancy_r"] > m for m in means) / len(means),
        },
    }
    out.write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({k: report[k] for k in ("days", "random_entry_oos")}))
    for k in ("in_sample", "out_of_sample", "oos_long", "oos_short"):
        m = report[k]
        print(
            k,
            m["trades"],
            round(m["win_rate"], 3),
            round(m["expectancy_r"], 3),
            round(m["t_stat"] or 0, 2),
            round(m["profit_factor"] or 0, 2),
            m["by_year_r"],
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
