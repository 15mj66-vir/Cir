# कार्यादेश की स्थिति — 20 दिसंबर 2026

यह स्थिति GitHub repo `15mj66-vir/Cir` की जाँची गई branch/PR सामग्री पर आधारित है।
"पूरा" का अर्थ केवल वही है जिसका code और automated test evidence उपलब्ध है। PR खुला होना या code मौजूद होना production deployment नहीं है।

## वर्तमान engineering PRs

| PR | दायरा | वास्तविक स्थिति |
|---|---|---|
| [#113](https://github.com/15mj66-vir/Cir/pull/113) | Open-ended Strategy Registry | Draft/open; exact-head Push and Pull Request CI passed on `0edeb5e8e63785901724bc5560b8923d9af2adaa`. Mainline reconciliation remains required. |
| [#118](https://github.com/15mj66-vir/Cir/pull/118) | Transactional SQLite audit outbox | Draft/open; stale lease fencing and append-before-ack recovery are implemented. This checkpoint adds deep-JSON corruption fail-closed coverage; exact-head CI pending. |
| [#181](https://github.com/15mj66-vir/Cir/pull/181) | Guardian nonce + PaperBroker shared transaction and rollback | Draft/open; shared-connection foundation and restart/rollback regressions exist. Exact-head CI previously passed on `4898852e8342c21c9e54630b8975ff4bc4c87c86`; no merge. |
| [#188](https://github.com/15mj66-vir/Cir/pull/188) | Malformed persisted AuditLog validation | Draft/open; latest new exact head `e873cdd2327b92c1a2b3afa6606a393ea0aad9e5` has verified file blobs; exact-head CI has not appeared. |

## 2027-01-02 00:43 IST — AuditLog excessive nesting

- Branch: `chatgpt/audit-verify-malformed-records-2027-01-01`.
- Persisted JSON parser now converts `RecursionError` into the documented corruption `ValueError`.
- Regression uses 1,500 nested array levels and verifies original bytes remain unchanged.
- Source commit `98986c3424e9270c21ea35ab12222edc2711afff`; test commit `929b535eb6853461e87c083f998f7b00aced4a2c`; ledger/final commit `e873cdd2327b92c1a2b3afa6606a393ea0aad9e5`.
- Final file blobs re-fetched: source `2116997893cb1ec2a6d2d2fcb98b77485ccfb43f`, test `29ab3b57ae8101bc90564fdd0f15476ba68dd0bc`, ledger `3fd45b5eef1aef55cf989a1475a766cee27fe50d`.
- No exact-head Push or Pull Request workflow runs returned at checkpoint time; no CI pass claim.
- Next: re-check exact-head CI, then continue audit-outbox corruption recovery and Guardian/PaperBroker transaction evidence.

## 2027-01-02 00:43 IST — Audit outbox excessive nesting

- Existing Draft PR #118 branch `chatgpt/sqlite-audit-outbox-2026-12-25` is stacked on a non-main PaperBroker recovery branch; no new PR or duplicate branch created.
- `claim()` and `snapshot()` now normalize `RecursionError` from deeply nested persisted JSON into `AuditOutboxError`.
- Added one parameterized regression for both readers. It asserts no lease attempt/token mutation, no pending-count loss, and transaction rollback after corruption.
- Source file: `src/akhand_arth/audit_outbox.py`; test file: `tests/test_audit_outbox.py`.
- Exact-head CI for the resulting commits must be inspected before claiming success.
- This is corruption handling only; JSONL and SQLite remain separate durability domains. Delivery remains at-least-once with event-ID deduplication.
- Paper-only; no credentials, live orders, deployment, risk-policy change or merge.


## 2027-01-02 03:42 IST — Audit Outbox non-object payload repair

- Reproduced the exact-head Python 3.13 failure from Push run `53186372949`: `claim()` accepted a deeply nested JSON array as an event; `snapshot()` rejected it with a different message than the test contract.
- Root cause: `claim()` decoded JSON but did not require the decoded payload to be an object. `snapshot()` had a separate object check and inconsistent error wording.
- Added shared `_decode_event()` validation used by both readers. Invalid JSON, duplicate keys, excessive nesting and non-object JSON now consistently raise `AuditOutboxError` with a corruption message. `claim()` rolls back its lease transaction when the helper rejects a payload.
- Renamed the regression to describe the actual invariant: persisted non-object JSON is rejected without mutating attempts or lease fields.
- Source commit: e41017d67abfc312b3921f3f74dbc6c79296e9c6; source blob: a3bb56a81ebd9b62d49fda95149206accd265090.
- Test commit: bbc9448db40e4353c710261d2bbf1e48288b9481; test blob: 72d40bb227f29c3303cc18fc9142cc1c93730764.
- Previous exact-head Push run `53186372949` had Python 3.11 and CrewAI pass, Python 3.13 fail (394 passed, 2 failed, 1 skipped; coverage 91.99%). Failure details: claim did not raise; snapshot error did not match `corrupt`. This correction addresses both observed failures. New exact-head CI must be checked before claiming success.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.
