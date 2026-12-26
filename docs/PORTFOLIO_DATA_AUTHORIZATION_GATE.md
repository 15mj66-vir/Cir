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


## Immutable artifact loading boundary
`load_authorized_portfolio_artifacts` is the only supported loader added for this stage. It first authorizes the exact registry record, derives source namespaces and SHA-256 values from that record, reads each artifact and manifest from one integrity-checked snapshot, verifies the source namespace binding, parses the canonical OHLCV schema, and compares the resulting lineage ID with the registered lineage. Any missing, modified, malformed, empty, or mismatched source blocks the complete load; it does not return a partial source set.

The loader returns parsed canonical rows and provenance for the next Portfolio Engine adapter. It does not yet convert rows into `DailyBar` objects or invoke correlation/minimum-variance calculations. That final adapter and end-to-end engine acceptance test remain required before Portfolio Engine data is considered certification-enforced.


## Daily Portfolio Engine adapter — guarded milestone
The certification branch now carries the daily Portfolio Engine package and exposes
`run_authorized_daily_portfolio_research`. It converts only registry-authorized
canonical candles into daily OHLCV bars, requires explicit manifest currency,
point-in-time FX, entitlement and corporate-action-adjustment fields, aggregates
intraday candles by exchange-local calendar date, and then invokes the existing
`DailyDataValidator`, correlation report and minimum-variance optimizer. The
engine's dated exchange-session calendar remains mandatory.

This adapter deliberately refuses duplicate source artifacts for one instrument
rather than silently choosing a vendor as canonical. The current ingestion evidence
record represents one canonical artifact per source and the parser binds each
artifact to one session. Therefore a multi-session, multi-vendor historical range
cannot yet be assembled into a complete 60+ return-observation portfolio dataset
from one evidence record. The adapter will fail closed on missing symbols or
insufficient history. A session-range artifact-set registry and deterministic
reconciliation output are still required before the full historical Portfolio
Engine can run on certified multi-session data.

The Portfolio package's Dhan client is read-only. No broker order APIs are invoked.


Portfolio conversion also requires explicit `portfolio_symbol` and IANA `session_timezone` manifest fields. The exchange-local date is derived by converting each timestamp into that timezone; the exchange instrument identifier is never assumed to be the portfolio ticker. Missing or invalid identity/timezone metadata blocks conversion.


## Multi-session Portfolio Engine adapter
`run_verified_artifact_set_portfolio_research` now consumes a verified artifact set,
constructs one daily OHLCV `DailyBar` per symbol/session, and invokes the existing
`DailyDataValidator`, correlation/covariance report and long-only minimum-variance
optimizer. It rejects incomplete candles, duplicate/out-of-order timestamps,
misaligned session calendars, missing currency/FX metadata, unverified entitlement,
unverified corporate-action adjustment, and future-dated or more-than-five-calendar-day
stale FX rates. The default threshold is 60 common daily return observations (61
eligible daily bars per instrument). The caller must supply a certified session
calendar; the adapter does not infer holidays or fill missing prices. FX as-of dates
are evaluated against each exchange session (not today's date), and stale or future
FX metadata fails closed.

The set registry is a tamper-evident local SQLite ledger, not WORM storage. Its
component evidence records are independently re-authorized at load time. Vendor
reconciliation still needs to bind the chosen canonical source for each symbol/session;
the loader intentionally rejects duplicate certified sessions instead of choosing a
vendor silently. The optimizer output is a research snapshot only and cannot submit
broker orders; trade approval remains an external mandatory YES/NO control.
