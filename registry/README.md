# Agent registry resources

The runtime's canonical 500-agent registry is `config/agent_registry.json`, validated by `src/agent_runtime/registry.py`. It contains 20 departments × 25 role definitions. All entries are disabled by default, on-demand only, and prohibited from broker orders, live execution and risk override.

`agent-registry.csv` is a supplemental 50-domain × 10-function research taxonomy for coverage analysis. It is not a second runtime registry and must not be loaded by the runtime without an explicit migration and reconciliation.

## Runtime safety
- `load_registry` validates count, unique IDs, department count, disabled state, on-demand activation and prohibited permissions.
- `build_dispatch_plan` resolves an ordered cohort with a strict call budget; it does not activate or invoke agents.
- Task and result JSON Schemas are versioned under `schemas/`.
- Example policy is under `config/agent-runtime.example.yaml`; `enabled: false` is the default.

## Contract identity and validation

Runtime role IDs are canonical and stable: `AAP-001` through `AAP-500`. Task `required_roles` and result `agent_id` fields must use these IDs; supplemental taxonomy labels such as `agent.options.analyst` are not runtime identities. The task/result schemas and Python validators enforce this contract, including timezone-aware ISO-8601 timestamps on results.

GitHub Actions workflow `.github/workflows/python-tests.yml` compiles the Python source, parses JSON configuration/schema files, and runs the unit-test suite on pushes to the feature branch and pull requests to main.
