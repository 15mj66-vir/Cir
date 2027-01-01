# Strategy Registry interruption checkpoint — 2026-12-29

## Change
- `src/akhand_arth/strategy_registry.py`: both transaction-owning methods (`_initialize` and `register`) now catch `BaseException`, roll back if the SQLite connection remains in a transaction, and re-raise the original interruption.
- Added `tests/test_strategy_registry_interruption.py`: injects `KeyboardInterrupt` during alias registration after entity/version writes have begun, then asserts no transaction remains and no entity, alias, version or provenance rows survive.
- Existing `test_initialization_failure_closes_sqlite_connection` already covers unsupported schema initialization and connection closure; the new test is intentionally focused on register rollback.

## Commits
- Source correction: `8161edb7eb22b33855c41c3de5027383ade985eb`.
- Regression test final focused version: `7088ca6220cc3e76c0c07874b4bc480b33dbba1c`.
- This checkpoint is a separate documentation commit on the same existing Draft PR #180 branch.

## Validation
- No local test execution is claimed.
- Exact-head CI must run on the latest branch head after the documentation commit. Previous green CI for an older head does not validate these new changes.

## Safety and research status
- Registry remains open-ended; page-size limits are per request, not a total catalogue ceiling.
- Seeded candidates remain `NOT_TESTED`; registration and CI do not establish profitability.
- Paper/research only. Preserve human YES/NO approval, independent Risk Guardian veto, kill switch, ₹20,00,000 simulated capital and 0.5% planned per-trade risk inclusive of estimated costs. No live orders, credentials, production deployment or merge.
