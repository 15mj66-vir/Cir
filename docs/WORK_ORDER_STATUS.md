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
