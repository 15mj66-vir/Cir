from __future__ import annotations

import hashlib
import json

import pytest

from akhand_arth.immutable_artifact_store import ImmutableArtifactStore


def test_put_and_verify_content_addressed_artifact(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path / "artifacts")
    payload = b"canonical historical bars\n"
    result = store.put(payload, metadata={"provider": "licensed-vendor", "schema": 1})
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert result["byte_size"] == len(payload)
    assert store.verify(result["sha256"]) == {
        "status": "verified",
        "sha256": result["sha256"],
        "byte_size": len(payload),
        "metadata": {"provider": "licensed-vendor", "schema": 1},
    }


def test_identical_put_is_idempotent(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    first = store.put(b"same", metadata={"source": "A"})
    second = store.put(b"same", metadata={"source": "A"})
    assert first["sha256"] == second["sha256"]
    assert store.verify(first["sha256"])["status"] == "verified"


def test_existing_artifact_cannot_receive_different_manifest(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    result = store.put(b"same", metadata={"source": "A"})
    with pytest.raises(ValueError, match="different manifest"):
        store.put(b"same", metadata={"source": "B"})
    assert store.verify(result["sha256"])["status"] == "verified"


def test_artifact_tampering_is_detected(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    result = store.put(b"original", metadata={"source": "A"})
    path = result["artifact_path"]
    import os\n\n    os.chmod(path, 0o644)\n    with open(path, "wb") as stream:
        stream.write(b"tampered")
    assert store.verify(result["sha256"]) == {
        "status": "mismatch",
        "reason": "artifact_sha256_mismatch",
    }


def test_manifest_tampering_is_detected(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    result = store.put(b"original", metadata={"source": "A"})
    import os\n\n    os.chmod(result["manifest_path"], 0o644)\n    with open(result["manifest_path"], "wb") as stream:
        stream.write(json.dumps({"sha256": result["sha256"]}).encode())
    assert store.verify(result["sha256"]) == {
        "status": "mismatch",
        "reason": "manifest_integrity_mismatch",
    }


def test_missing_artifact_fails_closed(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    digest = hashlib.sha256(b"absent").hexdigest()
    assert store.verify(digest) == {
        "status": "blocked",
        "reason": "artifact_or_manifest_missing",
    }


@pytest.mark.parametrize("metadata", [{"not_finite": float("nan")}, {"bad": object()}])
def test_non_json_metadata_rejected(tmp_path, metadata) -> None:
    store = ImmutableArtifactStore(tmp_path)
    with pytest.raises(ValueError, match="finite JSON"):
        store.put(b"payload", metadata=metadata)


def test_invalid_digest_rejected(tmp_path) -> None:
    store = ImmutableArtifactStore(tmp_path)
    with pytest.raises(ValueError, match="invalid SHA-256"):
        store.verify("../escape")
