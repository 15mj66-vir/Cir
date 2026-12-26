# Historical Data Certification Replay

## Purpose

The replay verifier re-runs the historical certification pipeline against
caller-supplied source inputs and compares the resulting deterministic
certification ID with a previously recorded ID.

- \`verified\`: current gates pass and the certification ID exactly matches.
- \`mismatch\`: current gates pass, but the certification ID differs.
- \`blocked\`: one or more current certification gates fail.

## What it proves

A verified result demonstrates reproducibility of the certification output
for the supplied inputs and configuration. A mismatch indicates that the
certification result changed and requires review.

## Important limitation

This is not archival byte restoration. The certification pipeline checks
artifact byte integrity against a supplied manifest, but it does not parse the
artifact or prove that the normalized OHLCV rows were derived from those exact
bytes. The replay verifier cannot close that provenance gap. A future
artifact-parser layer must bind parsed rows to the exact hashed artifact and
schema before stronger end-to-end data lineage claims are made.

No source is selected, no values are changed, and no strategy or portfolio
calculation is performed. Research-only; no broker or live orders.
