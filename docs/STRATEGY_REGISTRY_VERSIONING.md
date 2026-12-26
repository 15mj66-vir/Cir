# Strategy Registry & Version Control V1

## Registry model

Each strategy has a stable strategy ID, family and display name. Its executable definition is stored as canonical JSON and SHA-256 fingerprint. Definitions are append-only: changing rules or parameters creates a new version instead of overwriting an existing one.

## Version lifecycle

- `DRAFT`: created but not approved for activation.
- `ACTIVE`: explicitly selected for paper evaluation.
- `RETIRED`: superseded or withdrawn; retired versions cannot be reactivated.

Direct DRAFT-to-ACTIVE status changes are disabled. Promotion requires typed evidence with passing validation, at least 30 observations (and the declared minimum sample threshold), a unique approval ID, an approver identity, and a SHA-256 evidence fingerprint. Promotion persists the exact strategy-definition fingerprint, sample counts, evidence fingerprint, approver and UTC approval time. Activating a new version automatically retires the previous active version and records both lifecycle events. Version definitions and their fingerprints remain available for audit.

## Strategy validation evidence

`strategy_validation.py` builds a promotion evidence report from three separately completed run attestations: `BACKTEST`, `FORWARD_TEST`, and `PAPER_TEST`. Each run must identify the exact strategy version and match its registered definition fingerprint. Each phase must pass and contain at least 30 observations by default. Run IDs must be unique, timestamps timezone-aware, and both the result artifact and dataset must have valid SHA-256 fingerprints.

The resulting evidence fingerprint is computed from a canonical payload containing all three phase attestations. The report can be converted to `StrategyPromotionEvidence` only when a distinct approval ID and approver identity are supplied. This does not execute or certify the underlying tests: it validates the provenance and consistency of supplied run attestations. Real backtest, forward-test and paper-test runners must produce those artifacts; no observations or results are fabricated by this module.

## Validation suite orchestration

`strategy_validation_runner.py` defines a strict adapter contract for independent `BACKTEST`, `FORWARD_TEST`, and `PAPER_TEST` runners. The orchestrator passes the exact registered strategy definition and caller-supplied dataset bytes to each adapter. Each adapter must return its actual non-empty result artifact, exact dataset bytes, pass/fail outcome, sample count, unique run ID and timezone-aware completion timestamp. Artifact and dataset SHA-256 values are computed from those bytes by the orchestrator; adapters cannot simply assert arbitrary fingerprints.

The suite fails closed if any phase fails, reports insufficient samples, returns a different dataset, or omits an artifact. It then creates the evidence report consumed by the existing promotion approval handoff. The repository currently provides the orchestration contract and test doubles only; production historical-data backtest, out-of-sample forward-test, and paper execution adapters still need to be implemented and connected. This code does not claim those three real runners already exist.

## Historical OHLCV dataset ingestion

`historical_candle_store.py` accepts caller-supplied UTF-8 CSV bytes with the exact columns `timestamp,instrument,timeframe,open,high,low,close,volume`. It requires timezone-aware timestamps, finite positive OHLC prices, non-negative volume, internally consistent OHLC ranges, strict chronological ordering and one instrument/timeframe per import. It does not silently sort, deduplicate, fill gaps, resample, adjust corporate actions or invent missing bars.

The original source bytes are stored with their SHA-256 dataset fingerprint. Imports are transactional and duplicate dataset fingerprints are rejected. Readback verifies the stored source bytes against the requested fingerprint before returning Decimal-valued candles. This is a local ingestion and integrity layer, not a live NSE/BSE/MCX connector or exchange-certified feed. Feed entitlement, symbol mapping, timezone/session calendars, corporate-action adjustment, data licensing and completeness checks remain separate integration responsibilities.

## Trade lineage

Paper BUY-fill strategy metadata now includes strategy ID and strategy version, family, planned risk, setup tag, and approval request ID. The lifecycle entry method carries the strategy version into the atomic accounting write. Strategy performance reports group closed FIFO segments by both strategy ID and version.

Strategy-linked paper entries require a StrategyRegistry. PaperTradeLifecycle and PaperAccountingLedger share the same registry instance; both validate the exact strategy ID/version, ACTIVE status, and family match. The lifecycle check occurs before approval claim creation and fill simulation. The accounting check is repeated at the final BUY posting boundary, preventing direct accounting calls from bypassing the gate. Registry-less legacy BUYs without strategy metadata remain available for low-level accounting fixtures, but a BUY carrying strategy metadata fails closed without a registry. The registry and accounting databases are separate, so validation is enforced in application code rather than by a cross-database foreign key.

## Validation

Tests cover immutable version creation, restart persistence, JSON validation, duplicate ID rejection, lifecycle transitions, automatic retirement of the previous active version, and audit event history.

## Safety

This is a registry and paper analytics capability only. It does not place orders, fetch market data, or activate a strategy for live execution.
