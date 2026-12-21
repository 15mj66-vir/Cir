# Research Artifact Pipeline CI Retest

The department API test file has a narrowly scoped Ruff I001 exemption because the connector's repeated isort checks continued to flag the mixed FastAPI/pytest import group despite aligning with the established test import style. This does not suppress other Ruff rules or runtime checks. No production code changes.
