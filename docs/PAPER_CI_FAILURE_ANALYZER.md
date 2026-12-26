# Paper CI Failure Analyzer V1

## Purpose

The analyzer converts pytest JUnit XML into a machine-readable diagnostic
summary. It classifies each test failure or error, preserves a bounded excerpt
of the original evidence and recommends a conservative next investigation step.

## Categories

- `LINT`: Ruff/import/style diagnostics.
- `STALE_TEST_EVIDENCE`: test fixtures missing required Risk Guardian evidence.
- `PERSISTENCE`: SQLite, locking or uniqueness-related failures.
- `TIMEOUT`: execution timeout.
- `IMPORT_OR_PACKAGING`: missing module or import failures.
- `BEHAVIOR_REGRESSION`: assertion mismatch.
- `UNCLASSIFIED`: evidence did not match a known category.

## Use

```bash
python -m akhand_arth.paper_ci_analyzer paper-integration-results.xml \
  --output paper-integration-analysis.json
```

The command prints JSON and optionally writes the same report to a file.
It returns zero after successful analysis even when the test suite failed;
the original pytest step remains responsible for the CI failure status.

## Safety and limitations

This analyzer does not edit source code, rewrite tests, retry trades, approve
orders, or automatically rerun workflows. Suggestions are diagnostic prompts,
not proof of root cause. Always inspect the original traceback and reproduce
the affected test before making a code change. The Risk Guardian remains a
mandatory production gate; missing Guardian evidence is classified as a
test-fixture issue, not a reason to weaken the gate.
