"""GM-ISB-001: multi-timeframe institutional breakout/retest strategy.

Signals use completed OHLCV bars only. "Institutional" is a setup label, not
identification of institutional participants; volume is only a proxy.
"""
from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean

from .backtest import BacktestConfig, run_backtest
from .bars import Bar, load_bars_csv
from .contracts import Side
from .costs import CostSchedule
from .indicators import atr
from .strategies import Signal, Strategy


@dataclass(frozen=True)
class GMISBConfig:
    """Versioned parameters for GM-ISB-001."""

    capital: float = 2_000_000.0
    risk_fraction: float = 0.005
    score_threshold: int = 80
    breakout_window: int = 20
    volume_window: int = 20
    volume_multiple: float = 1.5
    retest_bars_min: int = 2
    retest_bars_max: int = 5
    atr_period: int = 14
    atr_trail_multiple: float = 3.0
    stop_atr_buffer: float = 0.2
    required_confirmations: tuple[str, ...] | None = None
    style: str = "all"

    def __post_init__(self) -> None:
        numeric_values = (
            self.capital,
            self.risk_fraction,
            self.volume_multiple,
            self.atr_trail_multiple,
            self.stop_atr_buffer,
        )
        if not all(math.isfinite(value) for value in numeric_values):
            raise ValueError("capital, risk and strategy multipliers must be finite")
        if self.capital <= 0 or not 0 < self.risk_fraction <= 0.005:
            raise ValueError("capital must be positive and planned risk cannot exceed 0.5%")
        if not 0 <= self.score_threshold <= 100:
            raise ValueError("score_threshold must be between 0 and 100")
        if self.volume_multiple <= 0 or self.atr_trail_multiple <= 0:
            raise ValueError("volume and trailing ATR multipliers must be positive")
        if self.stop_atr_buffer < 0:
            raise ValueError("stop_atr_buffer cannot be negative")
        if self.style not in {"all", "intraday", "swing", "positional"}:
            raise ValueError("style must be all, intraday, swing or positional")
        if self.breakout_window < 1 or self.volume_window < 1:
            raise ValueError("breakout_window and volume_window must be positive")
        if self.retest_bars_min < 1 or self.retest_bars_max < self.retest_bars_min:
            raise ValueError("retest bar bounds must be positive and ordered")
        if self.required_confirmations is None:
            defaults = ("monthly", "weekly") if self.style == "positional" else ("daily", "weekly")
            object.__setattr__(self, "required_confirmations", defaults)


def _aligned_history(
    series: Sequence[Bar], timestamp, minimum: int = 50
) -> list[Bar]:
    """Return only confirmation bars closed at or before the signal timestamp."""
    aligned = [bar for bar in series if bar.time <= timestamp]
    return aligned[-minimum * 3 :]


def _ema(values: Sequence[float], period: int) -> float:
    """Standard recursive EMA, seeded with the first-period simple mean."""
    if len(values) < period:
        raise ValueError("not enough values for EMA")
    alpha = 2 / (period + 1)
    current = fmean(values[:period])
    for value in values[period:]:
        current = alpha * value + (1 - alpha) * current
    return current


def _trend_up(bars: Sequence[Bar]) -> bool:
    if len(bars) < 50:
        return False
    closes = [bar.close for bar in bars]
    return closes[-1] > _ema(closes, 20) > _ema(closes, 50)


def _trend_down(bars: Sequence[Bar]) -> bool:
    if len(bars) < 50:
        return False
    closes = [bar.close for bar in bars]
    return closes[-1] < _ema(closes, 20) < _ema(closes, 50)


def gm_isb_strategy(
    config: GMISBConfig | None = None,
    confirmation_bars: Mapping[str, Sequence[Bar]] | None = None,
    benchmark_bars: Sequence[Bar] | None = None,
) -> Strategy:
    """Build a Strategy usable by the repository's event-driven backtester.

    Confirmation data is time-aligned inside the rule, preventing future HTF
    candles from leaking into a historical signal. Supply e.g. weekly and daily
    completed bars in confirmation_bars. Missing required contexts block trades.
    """

    cfg = config or GMISBConfig()
    confirmations = dict(confirmation_bars or {})
    missing = set(cfg.required_confirmations) - set(confirmations)
    if missing:
        raise ValueError(f"missing required confirmation timeframes: {sorted(missing)}")

    def rule(bars: Sequence[Bar]) -> Signal | None:
        if len(bars) < 60:
            return None
        last = bars[-1]
        closes = [bar.close for bar in bars]
        main_up = closes[-1] > _ema(closes, 20) > _ema(closes, 50)
        main_down = closes[-1] < _ema(closes, 20) < _ema(closes, 50)
        if not (main_up or main_down):
            return None

        htf_up = htf_down = True
        if confirmations:
            aligned = {
                name: _aligned_history(confirmations[name], last.time)
                for name in cfg.required_confirmations
            }
            if any(len(history) < 50 for history in aligned.values()):
                return None
            htf_up = all(_trend_up(history) for history in aligned.values())
            htf_down = all(_trend_down(history) for history in aligned.values())
        if cfg.required_confirmations and not (htf_up or htf_down):
            return None

        volatility = atr(bars, cfg.atr_period)
        if volatility <= 0:
            return None
        prior_lows = [bar.low for bar in bars[-5:-1]]
        prior_highs = [bar.high for bar in bars[-5:-1]]
        higher_lows = sum(prior_lows[i] > prior_lows[i - 1] for i in range(1, len(prior_lows)))
        lower_highs = sum(prior_highs[i] < prior_highs[i - 1] for i in range(1, len(prior_highs)))

        # The latest bar is the retest/confirmation bar; the breakout must be
        # 1-4 bars earlier. Levels are calculated only from bars before breakout.
        for age in range(cfg.retest_bars_min, cfg.retest_bars_max + 1):
            breakout_index = len(bars) - age
            prior = bars[breakout_index - cfg.breakout_window : breakout_index]
            volume_history = bars[breakout_index - cfg.volume_window : breakout_index]
            if len(prior) != cfg.breakout_window or len(volume_history) != cfg.volume_window:
                continue
            breakout = bars[breakout_index]
            base_volume = fmean(bar.volume for bar in volume_history)
            if base_volume <= 0:
                continue
            resistance = max(bar.high for bar in prior)
            support = min(bar.low for bar in prior)
            volume_ratio = breakout.volume / base_volume

            if main_up and htf_up and breakout.close > resistance:
                touched = last.low <= resistance + 0.25 * volatility
                held = last.close > resistance and last.close > last.open
                if not (volume_ratio >= cfg.volume_multiple and touched and held):
                    continue
                stop_distance = max(
                    volatility + cfg.stop_atr_buffer * volatility,
                    last.close - min(last.low, min(prior_lows)) + cfg.stop_atr_buffer * volatility,
                )
                structure_score = 15 if higher_lows >= 2 else 10
                breakout_score = 15 if breakout.close >= resistance + 0.1 * volatility else 10
                retest_score = 15 if last.low <= resistance + 0.1 * volatility else 10
                score = (
                    (20 if confirmations else 10)
                    + structure_score + breakout_score + 10 + retest_score
                    + _relative_strength_score(bars, benchmark_bars, last.time)
                    + 10 + (5 if 0.5 * volatility <= stop_distance <= 3 * volatility else 0)
                )
                if score >= cfg.score_threshold:
                    return Signal(
                        side=Side.BUY,
                        stop_distance=stop_distance,
                        reason=(
                            f"GM-ISB-001 bullish breakout/retest; score={score}; "
                            f"vol={volume_ratio:.2f}x"
                        ),
                    )

            if main_down and htf_down and breakout.close < support:
                touched = last.high >= support - 0.25 * volatility
                held = last.close < support and last.close < last.open
                if not (volume_ratio >= cfg.volume_multiple and touched and held):
                    continue
                stop_distance = max(
                    volatility + cfg.stop_atr_buffer * volatility,
                    max(last.high, max(prior_highs)) - last.close
                    + cfg.stop_atr_buffer * volatility,
                )
                structure_score = 15 if lower_highs >= 2 else 10
                breakout_score = 15 if breakout.close <= support - 0.1 * volatility else 10
                retest_score = 15 if last.high >= support - 0.1 * volatility else 10
                score = (
                    (20 if confirmations else 10)
                    + structure_score + breakout_score + 10 + retest_score
                    + _relative_strength_score(bars, benchmark_bars, last.time, bearish=True)
                    + 10 + (5 if 0.5 * volatility <= stop_distance <= 3 * volatility else 0)
                )
                if score >= cfg.score_threshold:
                    return Signal(
                        side=Side.SELL,
                        stop_distance=stop_distance,
                        reason=(
                            f"GM-ISB-001 bearish breakdown/retest; score={score}; "
                            f"vol={volume_ratio:.2f}x"
                        ),
                    )
        return None

    return Strategy("GM-ISB-001", "1.0.0", 60, rule)


def _relative_strength_score(
    bars: Sequence[Bar],
    benchmark: Sequence[Bar] | None,
    timestamp,
    bearish: bool = False,
) -> int:
    if benchmark is None:
        return 5  # neutral/unknown, not a claimed relative-strength confirmation
    aligned = _aligned_history(benchmark, timestamp, minimum=21)
    if len(aligned) < 21:
        return 0
    instrument_return = bars[-1].close / bars[-21].close - 1
    benchmark_return = aligned[-1].close / aligned[-21].close - 1
    stronger = (
        instrument_return < benchmark_return
        if bearish
        else instrument_return > benchmark_return
    )
    return 10 if stronger else 0


def main(argv: list[str] | None = None) -> int:
    """CLI: python -m akhand_arth.gm_isb --bars ... --costs ..."""
    parser = argparse.ArgumentParser(description="GM-ISB-001 paper/backtest runner")
    parser.add_argument("--bars", required=True, help="execution-timeframe OHLCV CSV")
    parser.add_argument("--costs", required=True, help="dated broker cost JSON")
    parser.add_argument(
        "--confirm-bars", action="append", default=[], metavar="TIMEFRAME=CSV",
        help="closed higher-timeframe CSV; repeat for weekly/daily/4h etc.",
    )
    parser.add_argument("--benchmark-bars", help="optional benchmark OHLCV CSV")
    parser.add_argument("--capital", type=float, default=2_000_000.0)
    parser.add_argument("--style", choices=["intraday", "swing", "positional"], default="swing")
    parser.add_argument("--score-threshold", type=int, default=80)
    parser.add_argument("--required-confirmations", nargs="*", default=None)
    parser.add_argument("--lot-size", type=float, default=1.0)
    args = parser.parse_args(argv)

    confirmation: dict[str, list[Bar]] = {}
    for item in args.confirm_bars:
        if "=" not in item:
            parser.error("--confirm-bars must use TIMEFRAME=CSV")
        name, path = item.split("=", 1)
        if not name or name in confirmation:
            parser.error("confirmation timeframe names must be non-empty and unique")
        confirmation[name] = load_bars_csv(path)
    benchmark = load_bars_csv(args.benchmark_bars) if args.benchmark_bars else None
    data = load_bars_csv(args.bars)
    costs = CostSchedule.model_validate_json(Path(args.costs).read_text(encoding="utf-8"))
    required = (
        tuple(args.required_confirmations)
        if args.required_confirmations is not None
        else (("monthly", "weekly") if args.style == "positional" else ("daily", "weekly"))
    )
    cfg = GMISBConfig(
        capital=args.capital, style=args.style, score_threshold=args.score_threshold,
        required_confirmations=required,
    )
    strategy = gm_isb_strategy(cfg, confirmation, benchmark)
    result = run_backtest(
        data, strategy,
        BacktestConfig(capital=cfg.capital, costs=costs, risk_fraction=cfg.risk_fraction,
                       lot_size=args.lot_size,
                       trail_atr=cfg.atr_trail_multiple,
                       session_exit_time="15:25" if cfg.style == "intraday" else None),
    )
    print(json.dumps({
        "strategy": "GM-ISB-001", "version": "1.0.0", "style": cfg.style,
        "paper_capital": cfg.capital, "planned_risk_fraction": cfg.risk_fraction,
        "planned_risk_amount": cfg.capital * cfg.risk_fraction,
        "profit_exit": "3x ATR trailing stop", "bars": len(data),
        "cost_source": costs.source, "summary": result.summary(),
        "skipped_by_risk": result.skipped_by_risk,
        "notice": "Backtest only; no live orders. Actual gaps/slippage can exceed planned risk.",
    }, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
