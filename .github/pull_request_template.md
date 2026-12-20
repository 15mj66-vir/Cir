## Change summary
<!-- State the defect or requirement and the smallest intended correction. -->

## Evidence
- [ ] Reproduced the defect or linked the requirement and existing evidence.
- [ ] Added/updated a regression test.
- [ ] Tested the exact commit locally.
- [ ] Updated the evidence ledger / build status.
- [ ] Reviewed the full diff for unrelated changes and secrets.

## Safety and compatibility
- [ ] No live broker order path or credential was added/enabled unintentionally.
- [ ] Missing, stale, invalid or unlicensed inputs fail closed.
- [ ] Agent outputs remain advisory; deterministic risk and human approval remain mandatory.
- [ ] Planned per-trade risk remains at or below 0.5% including estimated costs.
- [ ] No duplicate application, service, contract or agent identity was introduced.
- [ ] Data, strategy and integration claims are labelled with their actual evidence level.

## Required validation
- [ ] Ruff passes.
- [ ] Full pytest suite passes on supported Python versions.
- [ ] Coverage floor passes.
- [ ] Dependency and source security checks pass.
- [ ] Relevant numerical, boundary, concurrency and failure-injection tests pass.
- [ ] CI results correspond to this PR's exact head SHA.

## Review and release
- [ ] Blocking review comments resolved.
- [ ] Rollback/recovery path documented.
- [ ] Limitations and follow-up work listed.
- [ ] PR is ready for review (not draft) only after all applicable gates pass.

**Do not merge** if a required check is failing, missing/unknown, or attached to a different commit.
