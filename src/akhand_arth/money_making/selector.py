"""Strategy selection: which strategies may trade, in which market regimes, with what priority.

Uses only trades that closed before `cutoff`, so a walk-forward run never sees the future.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from statistics import fmean

from .engine import Trade
from .scoring import composite_score, passes_gate
from .validation import trade_metrics


@dataclass
class Selection:
    cutoff: date
    active: dict[str, float] = field(default_factory=dict)  # name -> T-644 score
    regimes: dict[str, set[str]] = field(default_factory=dict)  # name -> allowed trends
    rejected: dict[str, list[str]] = field(default_factory=dict)

    def allows(self, name: str, trend: str | None) -> bool:
        return name in self.active and trend is not None and trend in self.regimes[name]


def select(
    trades_by_strategy: dict[str, Sequence[Trade]],
    cutoff: date,
    regime_of: Callable[[date], str | None],
    min_regime_trades: int = 15,
) -> Selection:
    sel = Selection(cutoff)
    for name, trades in trades_by_strategy.items():
        past = [t for t in trades if t.exit_date < cutoff]
        m = trade_metrics(past)
        ok, why = passes_gate(m)
        if not ok:
            sel.rejected[name] = why
            continue
        groups: dict[str, list[float]] = defaultdict(list)
        for t in past:
            g = regime_of(t.entry_date)
            if g is not None:
                groups[g].append(t.r)
        allowed = {g for g, rs in groups.items() if len(rs) >= min_regime_trades and fmean(rs) > 0}
        if not allowed:
            sel.rejected[name] = ["no regime with enough positive trades"]
            continue
        rc = fmean(r for g in allowed for r in groups[g])
        sel.active[name] = composite_score(m, rc)
        sel.regimes[name] = allowed
    return sel
