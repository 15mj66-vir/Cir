# Historical Data Certification Pipeline

## Gate sequence

1. **Structural OHLCV quality:** validate timestamps, numeric values, OHLC
   consistency, duplicate chronology and configured interval/session constraints.
2. **Exchange-session integrity:** validate records against explicit,
   caller-supplied session windows and breaks.
3. **Source provenance:** verify artifact byte size and SHA-256 against the
   supplied manifest, and validate required provenance metadata.
4. **Cross-source reconciliation:** compare aligned OHLCV values, reporting
   missing timestamps, duplicates and conflicts without selecting a winner.

All four stages must pass before the output status can be
\`certified_for_research\`. Missing required inputs, a failed validator or a
reconciliation conflict produces \`blocked\`.

## Input contract

Each named source must provide:
- normalized \`bars\` sequence;
- explicit \`sessions\` calendar records;
- original artifact bytes and matching \`manifest\`;
- \`bar_interval_seconds\`.

Optional \`expected_session_id\` and \`expected_interval_seconds\` strengthen
the structural quality check. Manifest \`record_count\` must equal the number
of parsed bars. The pipeline does not parse the artifact or prove that the
manifest's record count describes its contents.

## What certification means

\`certified_for_research\` means the supplied records passed these defined
structural, session-membership, byte-integrity and cross-source agreement
checks. It does **not** mean the exchange or provider is authenticated, the
calendar is authoritative, the dataset is complete, the bars are economically
correct, or the data is licensed for redistribution. Agreement between
providers is not proof of truth.

Upstream normalization remains mandatory for instrument identity, timeframe,
timezone, currency, corporate actions, futures rolls, and adjustment policy.
Absolute tolerance must be chosen in the compared field's units; one tolerance
may not be suitable for both prices and volume.

## Safety

Research-only output. No network calls, credentials, broker access, signals,
strategy evaluation, portfolio optimization, orders, or live execution.
No canonical source selection, averaging, automatic correction or data mutation.
This gate is not a live-trading authorization.
