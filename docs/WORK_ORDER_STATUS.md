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


## 2027-01-02 03:42 IST — audit event-ID integrity and CI reconciliation

- Reconciled PR #188 metadata: branch `chatgpt/audit-verify-malformed-records-2027-01-01`, actual head before this change `f1251415dca674aaf3fcca1d372f8da5db1ea8e2`; the earlier ledger's intermediate SHA `8692abd...` was not the current PR head.
- Exact-head Push run `53200654624` and Pull Request run `53200660290` completed successfully on `f1251415dca674aaf3fcca1d372f8da5db1ea8e2`. Each had Python 3.11, Python 3.13 and CrewAI jobs successful.
- Extended `AuditLog.verify()` to reject optional `event_id` values that are blank, whitespace-only, or non-string, and reject duplicate event IDs in the hash chain.
- Added regressions for four invalid event-ID values and a duplicate-ID chain whose hashes are recomputed, so the rejection is specifically the uniqueness rule.
- Source commit: `cd71f0c4d5689d85410b4470b64defdc84478526`; source blob: `b8eec32e586446d4aef78298b583fc35d54a8f6b`.
- Test commit: `96274bd251398c89d8496d48e82c23b63fb3ca3f`; test blob: `df5c60b7c3f0b4e2cc3f60e9728d60a603bd69cb`.
- CI for the new final head is pending verification; prior successful runs do not certify these commits.
- PR #113 exact-head Push `52832221828` and Pull Request `52832228572` each completed with Python 3.11, Python 3.13 and CrewAI successful.
- PR #179 current head is `675a7ce9261bfa74140a9e67b6bb4541064cb734`; its source includes the in-memory `_reload_locked()` preservation fix, but no exact-head workflows were returned. Its 74-commit / 114-file diff deletes 28,911 lines and dozens of core files, so it remains unsuitable for wholesale integration.
- PR #118 remains stacked on `chatgpt/paperbroker-audit-failure-state-recovery`; its current head and base are not a clean mainline port. JSONL delivery remains at-least-once with event-ID deduplication, not a distributed exactly-once transaction.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-02 04:45 IST — reject duplicate JSON keys in persisted AuditLog

- Hardened JSONL loading with an `object_pairs_hook` that rejects duplicate keys at every object depth; ambiguous records no longer silently use Python's last-key-wins behavior.
- Normalized duplicate-key `ValueError` to the existing fail-closed AuditLog corruption error. No file repair or rewrite occurs.
- Added top-level and nested-detail duplicate-key regression cases; both assert the original bytes remain unchanged. Corrected the fixture to use a real JSONL newline before committing.
- Source commit: `275707d046383b36ea497492d90b44a2e7148108`; source blob: `a01fa444288918b5a66896726d85b533bd7213a9`.
- Test commits: `4f2de94da4ab18bc7e1b3a3478f796abb412fd73` and newline fixture correction `53fe314c61c7210c7ff5d43bfdff4a75a84c9fb7`; final test blob to be re-fetched and verified.
- Exact-head Push and Pull Request CI for the final head must be checked. No pass claim until both complete with all jobs successful.
- Current PR #118 head `f3ad4aa9ddf828183c2a22dce1e2f49f486a102a`: exact-head Push run `53207731635` completed successfully; exact-head Pull Request lookup returned no run. This does not establish PR-event CI success.
- PR #113 exact-head Push `52832221828` and Pull Request `52832228572` remain successful on `0edeb5e8e63785901724bc5560b8923d9af2adaa`; branch base is older than current main and requires reconciliation.
- PR #181 exact-head Pull Request run `53053779917` passed; current branch remains Draft and unmerged.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


- CI repair follow-up: exact-head runs 53214971937 (Push) and 53214975450 (Pull Request) exposed Ruff E501 on two long duplicate-key JSON fixture lines in Python 3.11 and 3.13. Rewrote the fixtures as adjacent string literals with a real newline terminator; no production logic change.
- Lint-fix test commit: 829f41d6907a0dc3fc1c2fa5a3e349841cea4791; final test blob: 2a19e6be24e5d95795b13c446a3154eecda87071.
- Re-run exact-head Push and Pull Request CI after this correction. The previous failed runs do not certify the corrected head.


- Final checkpoint after Ruff repair: branch head `84844b3009789bab9eabebcb8bd300152b208659`; source blob `a01fa444288918b5a66896726d85b533bd7213a9`; test blob `2a19e6be24e5d95795b13c446a3154eecda87071`; ledger blob will be recorded by the resulting commit. GitHub PR metadata confirms Draft/open, base main at `c3be25191128c9ba0010236bf3401f06fdd0c7f2`, 37 commits ahead / 0 behind, three changed files, mergeable true. Exact-head CI lookup had not yet returned runs for this final commit; prior failed Ruff runs are not evidence for the corrected head.


## 2027-01-02 05:48 IST — PR #188 exact-head CI failure repair

- Rechecked exact-head Push run 53215065324 and Pull Request run 53215068975 for head e6d12cc017d0dc336279994af6bdef09352797c2.
- Both workflows failed only in three parameterized NaN/Infinity/-Infinity regressions: tests expected the low-level phrase "non-standard JSON constant", while constructor intentionally normalized parser failures to the stable public error "audit log is corrupted or was modified". Ruff passed; coverage was 90.19%; 346 passed, 3 failed, 1 skipped.
- Corrected the regression expectation to assert the documented normalized error; no production behavior changed.
- Test commit: 52c95022071589ef93d21f0458fddd1c3ee600b0; test blob: edc24b86ef5a4d7860460eed7d99401a37069d91.
- New exact-head CI must be checked on this commit; prior failures do not certify the correction.
- Main currently remains at c3be25191128c9ba0010236bf3401f06fdd0c7f2. PR #188 is a clean main-based branch, 38 ahead / 0 behind at the prior head, with only audit source, its regression test and this ledger changed.
- PR #113 exact-head Push and PR workflows remain successful on 0edeb5e8e63785901724bc5560b8923d9af2adaa (three jobs each). Its older base still requires selective reconciliation with PR #180.
- PR #118 latest branch evidence in the PR body remains stacked on paperbroker recovery; its older successful push run does not establish current-head or PR-event success. JSONL delivery remains at-least-once, not distributed exactly-once.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.


## 2027-01-02 06:49 IST — PR #188 exact-head CI reconciliation

- Re-fetched PR #188 metadata: Draft/open, branch `chatgpt/audit-verify-malformed-records-2027-01-01`, base `main`, exact head `e2c33e57cae723010b44f85ff82fb86b6b5cd2d5`, three changed files. This is the authoritative current PR head; earlier narrative checkpoints naming other SHAs were stale.
- Exact-head Push workflow run `53221943495` completed `success`: Python 3.11, Python 3.13 and CrewAI all succeeded.
- Exact-head Pull Request workflow run `53221948552` completed `success`: Python 3.11, Python 3.13 and CrewAI all succeeded.
- This evidence certifies only exact head `e2c33e57...`; any later commit requires fresh Push and Pull Request CI.
- Rechecked related Draft PRs: #181 exact-head Push `53053777971` and PR `53053779917`, each 3/3 successful; #182 Push `53087815977` and PR `53087821179`, each 3/3 successful; #180 Push `53087787537` and PR `53087788268`, each 3/3 successful; #186 Push `53130655828` and PR `53130657871`, each 3/3 successful.
- PR #118 remains stacked on `chatgpt/paperbroker-audit-failure-state-recovery`, not directly based on main. Its previously reported Push success is not a current PR-event verification.
- PR #114 remains non-mergeable and needs fresh-main reconciliation. PR #179 has 114 changed files including broad unrelated deletions; do not integrate wholesale. Selective extraction requires a separately reviewed fresh-main change.
- Open issues rechecked: #107 Guardian nonce replay protection, #100 SQLite lifecycle audit, #104 open-ended Strategy Discovery, #4 market microstructure, #3 master P0–P12 scope, #7 provider-neutral AI gateway, and #77 independent read-only audit handoff.
- Paper-only. No credentials, live orders, deployment, risk-policy changes or merge.
