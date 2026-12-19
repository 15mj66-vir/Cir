"""Issue one CI validation record after the complete protected-branch test suite."""
from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from akhand_arth.department_validation import sign_validation_evidence


def main() -> int:
    private_hex = os.environ.get("AKHAND_VALIDATION_PRIVATE_KEY_HEX", "").strip()
    key_id = os.environ.get("AKHAND_VALIDATION_KEY_ID", "").strip()
    revision = os.environ.get("GITHUB_SHA", "").strip()
    output = Path(os.environ.get("AKHAND_VALIDATION_OUTPUT_PATH", "validation-evidence.json"))

    # Secret-less forks and repositories remain testable without fake attestations.
    if not private_hex or not key_id:
        print("Validation signing secret not configured; no evidence artifact issued.")
        return 0
    try:
        private_key = bytes.fromhex(private_hex)
    except ValueError:
        print("Validation signing private key must be hex.", file=sys.stderr)
        return 2
    if len(private_key) != 32 or len(revision) != 40:
        print("Expected a 32-byte Ed25519 key and full Git commit SHA.", file=sys.stderr)
        return 2

    now = datetime.now(UTC)
    claims = {
        "department_id": "core-research",
        "implementation_revision": revision,
        "test_suite_id": "python-ci-3.11-3.13-crewai",
        "result": "passed",
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(hours=6)).isoformat(),
        "key_id": key_id,
    }
    signed = sign_validation_evidence(claims, private_key=private_key)
    output.write_text(json.dumps([signed], sort_keys=True, indent=2) + "\\n", encoding="utf-8")
    print(f"Issued revision-bound validation evidence for {revision}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
