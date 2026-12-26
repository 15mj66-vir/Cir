"""Asset and sector P&L attribution from reconciled paper account snapshots."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .paper_accounting import PaperAccountSnapshot


@dataclass(frozen=True)
class SectorAttribution:
    sector: str
    assets: tuple[str, ...]
    market_value: float
    exposure_fraction: float
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float


@dataclass(frozen=True)
class PaperAttributionReport:
    asset_total_pnl: dict[str, float]
    sector_attribution: tuple[SectorAttribution, ...]
    total_realized_pnl: float
    total_unrealized_pnl: float
    total_pnl: float


def build_paper_attribution(
    snapshot: PaperAccountSnapshot,
    *,
    asset_to_sector: dict[str, str],
) -> PaperAttributionReport:
    """Aggregate marked exposure and P&L; require explicit sector mapping."""
    assets = (
        set(snapshot.positions)
        | set(snapshot.realized_pnl_by_asset)
        | set(snapshot.unrealized_pnl_by_asset)
    )
    missing = sorted(asset for asset in assets if not asset_to_sector.get(asset, "").strip())
    if missing:
        raise ValueError("sector mapping missing for assets: " + ", ".join(missing))
    if not math.isfinite(snapshot.total_equity) or snapshot.total_equity <= 0:
        raise ValueError("snapshot equity must be finite and positive")

    grouped: dict[str, list[str]] = {}
    asset_totals: dict[str, float] = {}
    for asset in sorted(assets):
        sector = asset_to_sector[asset].strip()
        grouped.setdefault(sector, []).append(asset)
        asset_totals[asset] = (
            snapshot.realized_pnl_by_asset.get(asset, 0.0)
            + snapshot.unrealized_pnl_by_asset.get(asset, 0.0)
        )

    sectors: list[SectorAttribution] = []
    for sector, members in sorted(grouped.items()):
        market_value = sum(
            snapshot.market_value_by_asset.get(asset, 0.0) for asset in members
        )
        realized = sum(
            snapshot.realized_pnl_by_asset.get(asset, 0.0) for asset in members
        )
        unrealized = sum(
            snapshot.unrealized_pnl_by_asset.get(asset, 0.0) for asset in members
        )
        sectors.append(
            SectorAttribution(
                sector=sector,
                assets=tuple(members),
                market_value=market_value,
                exposure_fraction=market_value / snapshot.total_equity,
                realized_pnl=realized,
                unrealized_pnl=unrealized,
                total_pnl=realized + unrealized,
            )
        )
    total_realized = sum(snapshot.realized_pnl_by_asset.values())
    total_unrealized = sum(snapshot.unrealized_pnl_by_asset.values())
    return PaperAttributionReport(
        asset_total_pnl=asset_totals,
        sector_attribution=tuple(sectors),
        total_realized_pnl=total_realized,
        total_unrealized_pnl=total_unrealized,
        total_pnl=total_realized + total_unrealized,
    )
