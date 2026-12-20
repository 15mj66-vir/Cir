# Versioned Execution Safety Snapshots

The coordinator can consume one immutable `ExecutionStateSnapshot` rather than independent breaker and recovery callbacks. The snapshot carries breaker state/version, recovery readiness/version, and an offset-aware observation time.

Before paper submission, the coordinator rejects:
- stale snapshots (default maximum age: 2 seconds);
- future-dated observations;
- breaker or recovery version regressions.

The coordinator remembers the highest observed versions for its process lifetime. A provider must construct each snapshot from a coherent authoritative read and increment its version whenever its underlying state changes. The code does not itself create a transaction across the breaker and checkpoint databases, nor can it prove that a provider's version is truthful. On process restart, adapters must reload authoritative versions; a distributed coordinator or durable shared state-version registry is still required for multi-process deployment.

Legacy separate callbacks remain supported for compatibility, but they do not receive freshness/version-regression protection. New integrations should use `state_snapshot_provider`.
