# Durable Protective Service Checkpoint

The new SQLite checkpoint helper persists the last monitoring cycle timestamp and outcome, consecutive healthy-cycle count, and recovery-required state. A fresh database starts in recovery-required mode. By default, two consecutive OK cycles clear recovery. A blocked, degraded or error outcome resets the healthy streak. A monitoring gap beyond the configured threshold re-arms recovery. Timestamps cannot move backwards.

The helper is currently a standalone persistence primitive and is not yet wired into PaperProtectiveService. It is single-node SQLite state, not a distributed lease or HA coordinator. It does not persist the paper order book; that remains the responsibility of the existing durable paper-order ledger. Next integration must reconcile the checkpoint and order ledger before declaring service readiness.

No broker or exchange actions are performed by this component.
