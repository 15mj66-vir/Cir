# Portfolio Data Authorization Gate

## Purpose
The Portfolio Data Authorization Gate is a fail-closed boundary between historical
market-data certification and downstream portfolio research. It is not a broker
execution feature and does not authorize live trading.

## Required evidence envelope
The caller must supply:
- `status=certified_for_research`, a non-empty certification ID, and
  `research_only=true` / `live_trading_enabled=false`;
- authenticated exchange authority and a verified append-only evidence-chain result;
- the exact SHA-256 digest of the dataset being passed to the portfolio workflow;
- a timezone-aware certification expiry later than the authorization clock;
- non-empty per-source diagnostics showing verified source, storage and signature
  states, with zero missing records and zero reconciliation conflicts;
- reconciliation diagnostics marked passed, with zero missing records/conflicts.

Any absent, malformed, stale, mismatched, or failed condition blocks authorization.
The caller must verify the evidence chain independently and bind the digest to the
exact immutable artifact being consumed. A successful decision is scoped to
paper/research only; it explicitly keeps live trading and broker orders disabled.

## Registry and API integration
The authenticated endpoint `POST /v1/research/portfolio/authorize-data` accepts an
exact evidence ID and the dataset-set SHA-256. It reads the evidence from the
append-only SQLite registry, verifies the entire hash chain, normalizes the stored
reconciliation result, and applies the fail-closed gate. The dataset-set digest is
computed from the sorted source-ID to immutable-artifact-SHA-256 mapping when all
source digests are present. The expiry must be explicitly persisted in the pipeline
result; missing expiry blocks authorization. A blocked decision returns HTTP 409.

## Remaining integration boundary
This endpoint is an authorization service, not yet a Portfolio Engine data-loader
hook. End-to-end lineage still requires the downstream loader to call this endpoint
(or the same registry-backed function) before consuming the exact immutable
artifacts, and acceptance tests must prove that no uncertified artifact reaches
portfolio calculations. No live trading or broker order path is added.

This is a pure validation primitive. It does not yet retrieve evidence from SQLite,
bind itself into the Portfolio Engine's data loader, or prove end-to-end dataset
lineage. Those are separate integration and acceptance-test tasks. No portfolio
workflow should treat this module's existence as proof that production data is
certified.
