# Historical Regime Replay Validator

## Purpose

Rebuild a persisted historical regime mapping from caller-supplied completed
bars and the provenance/configuration stored with the original artifact. Compare
the complete rebuilt artifact to the stored artifact and return a deterministic
verification result.

## Verification contract

- Load uses the immutable store's payload-digest verification first.
- The replay reads instrument, timeframe, session, source digest, and algorithm
  parameters from the stored mapping.
- It calls the historical mapping engine and compares the complete result,
  including mapping ID, snapshots, transitions, configuration, and counts.
- Results are verified, mismatch, or missing. A mismatch is not silently fixed.
- Replay IDs are deterministic hashes of the stored and rebuilt mapping IDs and
  the match result.

## Limitations

Replay verifies deterministic reproducibility for the supplied bars. It does
not authenticate the supplied bars, prove that the recorded source digest
corresponds to those bytes, validate exchange calendars or corporate actions,
or establish that the original source was complete. The caller must obtain the
same trusted historical dataset and validate it independently.

## Safety

Research-only integrity check. No forecasting, trade signals, strategy ranking,
promotion, broker access, order placement, or live execution. The tests use
in-memory SQLite and synthetic bars only.
