# Historical Regime Mapping Engine

## Purpose

Build a deterministic, point-in-time historical regime map from caller-validated,
completed OHLC bars. The engine combines the completed-bar feature extractor,
two-axis regime classifier, and confirmed transition tracker.

## Input contract

- Each bar has an ISO-8601 timezone-aware timestamp, numeric high, low, close,
  and explicit is_complete=True.
- Bars are strictly chronological; duplicate or out-of-order timestamps fail.
- instrument_id, timeframe, and session_id are explicit provenance fields.
- source_data_sha256 is a 64-character SHA-256 digest supplied by the caller.
  The engine records it; it does not independently hash or authenticate source data.
- The caller must validate exchange calendar/session membership, data gaps,
  corporate actions, instrument identity, timezone conventions, and source lineage
  before calling this function.

## Point-in-time and reproducibility behavior

- Snapshot generation begins after lookback + 1 completed bars are available.
- Each feature window ends at its own snapshot bar. Later bars are not inspected.
- The mapping ID is a deterministic SHA-256 over canonicalized provenance,
  configuration, snapshots, and transition events.
- Algorithm identifiers and thresholds are returned with the artifact so a
  downstream store can preserve versioned lineage.

## Output

The result contains provenance, configuration, snapshots, confirmed transitions,
counts, deterministic mapping_id, and an explicit persistence_status of
not_persisted. This PR intentionally adds no database writes or scheduler.

## Safety and limitations

Research-only descriptive output. No forecast, trade signal, strategy ranking,
promotion, broker access, order placement, or live execution. Confirmation is a
debounce rule, not a statistical false-positive guarantee. A supplied digest is
not proof that the source is authentic or complete. Thresholds require
instrument/timeframe/session calibration and out-of-sample review.

## Next integration gates

1. Connect only to a historical-bar store whose upstream validator proves
   completeness, ordering, instrument identity, session membership, and lineage.
2. Persist immutable mapping runs keyed by mapping_id, with schema and code
   version, source-data digest, config, and creation metadata.
3. Add replay tests across exchange holidays, session boundaries, missing bars,
   corporate-action adjustments, and multiple instruments/timeframes.
4. Compare strategy outcomes by regime only after leakage-aware evaluation and
   sufficient sample checks; never treat regime labels as evidence of edge.
