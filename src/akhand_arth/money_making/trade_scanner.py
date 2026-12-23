"""Scrutinise a stock or index from every angle the data allows, then price the reward.

1. `checks` asks ten yes/no questions (trend, momentum, sector, delivery, supply, demand ...).
2. `RewardTable` learned, from past days with a similar share of yes answers, how often each
   target from 1:2 to 1:10 was hit before the stop, and what the average trade made after costs.
3. `best_reward` picks the ratio that earned most per day held, or none at all.

Validation (docs/SCANNERS.md): grade A did NOT beat buying on random days after 2019, so grades
only make a watchlist. The one entry that passed is `trend_ema_cross` held for a 1:10 target;
only that signal produces a trade. It beat random entries per trade, but not as a full account
(5.6% against 6.4% a year), so its trades are for paper testing too.

Long side only: both short rules in the library lost money. Angles this data cannot see are in
`NOT_AVAILABLE`; they are reported as missing, never guessed.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from ..costs import CostSchedule
from .ath_scanner import HitModel, cell
from .features import NaN, Series

STOP_ATR = 1.5
SIGNAL = "trend_ema_cross"  # the validated entry, with its own wider stop and ratio
SIGNAL_STOP_ATR = 3.0
SIGNAL_REWARD = 10
# reward multiple -> most trading days to wait for it (bigger moves need longer)
REWARDS = {2: 20, 3: 30, 4: 40, 5: 60, 6: 60, 7: 90, 8: 90, 9: 120, 10: 120}
GRADES = (0.4, 0.6, 0.8)  # share of checks passed -> D, C, B, A
MIN_TURNOVER = 25e7  # Rs 25 crore a day, median of 20 days
RISK_RUPEES = 10_000.0  # 0.5% of Rs 20 lakh
NOT_AVAILABLE = {
    "FII/DII cash and derivative flows": "no data source connected",
    "Order-book liquidity and depth": "needs a live licensed feed",
    "Option chain, open interest, implied volatility": "no historical data",
    "News, results and corporate events": "no data source connected",
}


def add_trade_features(s: Series) -> Series:
    """Volume on up days over volume on down days (20 bars), and median 20-day turnover."""
    n = len(s)
    ratio, turnover = [NaN] * n, [NaN] * n
    for i in range(20, n):
        up = down = 0.0
        for k in range(i - 19, i + 1):
            if s.close[k] > s.close[k - 1]:
                up += s.volume[k]
            elif s.close[k] < s.close[k - 1]:
                down += s.volume[k]
        if up + down > 0:
            ratio[i] = up / down if down else 99.0
        turnover[i] = sorted(s.close[k] * s.volume[k] for k in range(i - 19, i + 1))[10]
    s.ind["up_down_vol"], s.ind["turnover20"] = ratio, turnover
    return s


def _q(answer: bool, *needs: float) -> bool | None:
    return bool(answer) if all(v == v for v in needs) else None


def checks(
    s: Series, i: int, market: Series, sector: Series | None = None, broad: bool = False
) -> dict[str, bool | None]:
    """True = supports a long, False = does not, None = this instrument has no such data.

    `broad` marks Nifty/Sensex themselves, which cannot be compared with the market.
    """
    v = {k: s.ind[k][i] for k in (
        "atr", "ema20", "ema50", "ema200", "rsi14", "roc20", "roc120", "dist_atr",
        "atr_pct_rank", "dlv_pct", "dlv_pct20", "up_down_vol")}
    c, m = s.close[i], market.index_on_or_before(s.dates[i])
    mk = {k: market.ind[k][m] if m is not None else NaN
          for k in ("ema50", "ema200", "roc20", "roc120")}
    mc = market.close[m] if m is not None else NaN
    j = sector.index_on_or_before(s.dates[i]) if sector is not None else None
    sec20 = sector.ind["roc20"][j] if j is not None else NaN
    sec50 = sector.ind["ema50"][j] if j is not None else NaN
    sec_c = sector.close[j] if j is not None else NaN
    return {
        "market_uptrend": _q(mc > mk["ema50"] > mk["ema200"], mc, mk["ema50"], mk["ema200"]),
        "sector_strong": _q(sec_c > sec50 and sec20 > mk["roc20"], sec50, sec20, mk["roc20"]),
        "own_uptrend": _q(c > v["ema50"] > v["ema200"], v["ema50"], v["ema200"]),
        "momentum": _q(55 <= v["rsi14"] <= 75 and v["roc20"] > 0, v["rsi14"], v["roc20"]),
        "beats_market_6m": None if broad else _q(
            v["roc120"] > mk["roc120"], v["roc120"], mk["roc120"]),
        "delivery_buying": _q(v["dlv_pct"] > v["dlv_pct20"], v["dlv_pct"], v["dlv_pct20"]),
        "demand_volume": _q(v["up_down_vol"] > 1.2, v["up_down_vol"]),
        "near_support": _q(0 <= c - v["ema20"] <= 1.5 * v["atr"], v["ema20"], v["atr"]),
        "little_supply_above": _q(v["dist_atr"] <= 3, v["dist_atr"]),
        "quiet_volatility": _q(v["atr_pct_rank"] <= 0.5, v["atr_pct_rank"]),
    }


def grade(answers: dict[str, bool | None]) -> str | None:
    known = [a for a in answers.values() if a is not None]
    if len(known) < 6:
        return None
    share = sum(known) / len(known)
    return "DCBA"[sum(share >= g for g in GRADES)]


Outcome = tuple[bool, float, int]  # target hit first?, net result in planned risks, bars held


def outcomes(
    s: Series, i: int, costs: CostSchedule, stop_atr: float = STOP_ATR
) -> dict[int, Outcome] | None:
    """The result of the same entry at every reward multiple.

    Enter at the next open, fixed stop and target. If one bar touches both, the stop counts.
    None when entry is impossible or the longest wait is not over yet.
    """
    e, a = i + 1, s.ind["atr"][i]
    if e + max(REWARDS.values()) > len(s) or a != a or a <= 0:
        return None
    raw, dist = s.open[e], stop_atr * a
    stop = raw - dist
    if stop <= 0:
        return None
    planned = dist + costs.planned_per_unit(raw, stop) + (
        costs.fixed_round_trip * dist / RISK_RUPEES)
    out: dict[int, Outcome] = {}

    def net(price: float) -> float:
        buy, sell = raw * (1 + costs.slippage_rate), price * (1 - costs.slippage_rate)
        fixed = costs.fixed_round_trip * dist / RISK_RUPEES
        return (sell - buy - costs.fees_per_unit(buy, sell) - fixed) / planned

    for j in range(e, e + max(REWARDS.values())):
        if s.low[j] <= stop:
            fill = min(stop, s.open[j]) if j > e else stop
            for r in REWARDS:
                out.setdefault(r, (False, net(fill), j - e + 1))
            return out
        for r, wait in REWARDS.items():
            if r in out:
                continue
            target = raw + r * dist
            if s.high[j] >= target:
                out[r] = (True, net(max(target, s.open[j]) if j > e else target),
                          j - e + 1)
            elif j - e + 1 >= wait:
                out[r] = (False, net(s.close[j]), j - e + 1)
        if len(out) == len(REWARDS):
            break
    return out


@dataclass
class Tally:
    n: int = 0
    hits: int = 0
    total: float = 0.0
    squares: float = 0.0
    bars: int = 0

    def add(self, hit: bool, r: float, bars: int) -> None:
        self.n += 1
        self.hits += hit
        self.total += r
        self.squares += r * r
        self.bars += bars

    @property
    def mean(self) -> float:
        return self.total / self.n if self.n else 0.0

    @property
    def per_day(self) -> float:
        """Average result per trading day the money is tied up."""
        return self.total / self.bars if self.bars else 0.0

    def summary(self) -> dict:
        return {"days": self.n, "hit_rate": self.hits / self.n if self.n else None,
                "average_r": self.mean,
                "average_bars_held": self.bars / self.n if self.n else None}


@dataclass
class RewardTable:
    """Past results by grade and reward multiple; grade "all" is every day, no scrutiny."""

    min_days: int = 200
    cells: dict[tuple[str, int], Tally] = field(default_factory=lambda: defaultdict(Tally))

    def add(self, g: str, result: dict[int, Outcome]) -> None:
        for r, (hit, value, bars) in result.items():
            self.cells[(g, r)].add(hit, value, bars)
            self.cells[("all", r)].add(hit, value, bars)

    def edge(self, g: str, r: int) -> float:
        """How much better this grade did than taking every day."""
        return self.cells[(g, r)].mean - self.cells[("all", r)].mean

    def best_reward(self, g: str | None) -> int | None:
        """Ratio that earned most per day held, among those that made money and beat every-day.

        Per day, not per trade: otherwise the longest wait always wins in a rising market.
        """
        if g is None:
            return None
        good = [r for r in REWARDS
                if (g, r) in self.cells and self.cells[(g, r)].n >= self.min_days
                and self.cells[(g, r)].mean > 0 and self.edge(g, r) > 0]
        return max(good, key=lambda r: self.cells[(g, r)].per_day) if good else None

    def rows(self) -> dict[str, dict[str, dict]]:
        out: dict[str, dict[str, dict]] = {}
        for (g, r), t in sorted(self.cells.items()):
            out.setdefault(g, {})[f"1:{r}"] = t.summary()
        return out


def grade_rule(market: Series, sector_of, wanted: str = "A"):
    """Entry rule for the portfolio test: the first day a liquid stock reaches this grade."""

    def is_wanted(s: Series, i: int) -> bool:
        if not s.ind["turnover20"][i] >= MIN_TURNOVER:
            return False
        return grade(checks(s, i, market, sector_of(s.symbol))) == wanted

    def rule(s: Series, i: int) -> bool:
        return i > 250 and is_wanted(s, i) and not is_wanted(s, i - 1)

    return rule


def new_high_odds(s: Series, i: int, model: HitModel, market: Series) -> float | None:
    return model.probability(cell(s, i, market))
