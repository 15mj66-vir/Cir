# कार्यादेश की स्थिति — 20 दिसंबर 2026

यह स्थिति GitHub repo `15mj66-vir/Cir` की जाँची गई branch/PR सामग्री पर आधारित है।
"पूरा" का अर्थ केवल वही है जिसका code और automated test evidence उपलब्ध है। PR खुला होना या code मौजूद होना production deployment नहीं है।

## वर्तमान engineering PRs

| PR | दायरा | वास्तविक स्थिति |
|---|---|---|
| [#113](https://github.com/15mj66-vir/Cir/pull/113) | Open-ended Strategy Registry, stable IDs, provenance, evidence and pagination | Draft/open; exact-head Push and Pull Request CI both successful on `0edeb5e8e63785901724bc5560b8923d9af2adaa`. Mainline reconciliation still required. |
| [#114](https://github.com/15mj66-vir/Cir/pull/114) | Dhan read-only WebSocket and durable local event bridge | Draft/open; fresh-main branch is behind current main and requires reconciliation; no provider-issued sequence continuity is claimed. |
| [#118](https://github.com/15mj66-vir/Cir/pull/118) | Transactional SQLite audit outbox | Draft/open; SQLite state and audit intent share a transaction; JSONL delivery is at-least-once with event-ID deduplication, not a distributed transaction. |
| [#188](https://github.com/15mj66-vir/Cir/pull/188) | Fail-closed malformed persisted AuditLog validation | Draft/open; latest previously verified head `4086dfd8abe1bd2226c52aaf25471d1b5865f76a` has successful Push and Pull Request CI (3 jobs each). This new recursion regression is not yet CI-verified. |

## 2027-01-02 00:43 IST — deeply nested JSON fail-closed regression

- Existing PR #188 branch: `chatgpt/audit-verify-malformed-records-2027-01-01`; no duplicate PR created.
- Hardened persisted JSONL loading to normalize `RecursionError` from excessively nested JSON into the documented corruption `ValueError`.
- Added a 1,500-level nested JSON regression asserting constructor rejection and byte-for-byte preservation of the original file.
- Source change: `src/akhand_arth/audit.py`; test change: `tests/test_audit_malformed_record.py`.
- Prior exact-head CI on `4086dfd8abe1bd2226c52aaf25471d1b5865f76a` passed both Push and Pull Request workflows (runs `53178918025`, `53178924230`). Those runs do not certify this new commit.
- Next: verify both workflow events for the new exact head; inspect job-level results. Then inspect PR #181 current head and continue nonce/order rollback coverage or PR #118 stale-lease recovery without importing stacked history.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-02 01:47 IST — complete AuditLog record schema validation

- Extended `AuditLog.verify()` to require all canonical record fields: seq, time, actor, action, entity, detail, prev and hash.
- Validate the six string fields and require detail to be an object before canonical hash computation.
- Added parameterized regressions for missing time, actor, action, entity and detail.
- Source commit: `539bfea6c2e16e414a4064c8fa5c03e9a923c105`.
- Test commit: `976528287ef0751595939c5939e876b9d2f2d0e1`.
- This branch is the existing fresh-main PR #188 branch; no duplicate PR created. Exact-head CI for the new commits must be checked; no pass claim.
- Previous exact-head PR #188 head `e873cdd2327b92c1a2b3afa6606a393ea0aad9e5` passed Push run `53186236848` and Pull Request run `53186241313`, each with Python 3.11, Python 3.13 and CrewAI successful. These runs do not certify the new commits.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-02 02:43 IST — AuditLog invalid field-type verification

- Added eight parameterized cases to `tests/test_audit_malformed_record.py`: non-integer sequence, non-string time/actor/action/entity/prev/hash, and non-object detail.
- Tests call `AuditLog.verify()` directly with a syntactically valid record whose canonical field type is malformed; expected result is False, not an exception.
- Test commit: `4203ec093437edce54f369cfcdae5eb6ab7a0797`.
- Exact-head CI for this new commit must be checked; no pass claim until Push and Pull Request workflows complete on the final head.
- PR #113 remains exact-head CI green at `0edeb5e8e63785901724bc5560b8923d9af2adaa` (Push `52832221828`, PR `52832228572`, three jobs each).
- PR #179 remains unsafe for wholesale integration: its branch compare is 74 ahead / 0 behind but deletes dozens of main files. The reported in-memory `record_once()` defect must be selectively ported to a fresh-main branch, not fixed by advancing that deletion-heavy branch.
- Paper-only; no credentials, live orders, deployment, risk-policy changes or merge.
