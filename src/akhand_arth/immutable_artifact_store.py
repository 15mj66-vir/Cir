"""Content-addressed storage for immutable historical research artifacts.

This module provides atomic local writes and integrity verification. Filesystem
permissions are defense-in-depth, not a WORM guarantee against privileged users.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


class ImmutableArtifactStore:
    """Store artifacts by SHA-256 and verify bytes against canonical manifests."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink():
            raise ValueError("artifact store root must not be a symlink")
        self.root = self.root.resolve()

    @staticmethod
    def _canonical_json(value: dict[str, Any]) -> bytes:
        try:
            return json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("artifact manifest must be finite JSON data") from exc

    def _paths(self, digest: str) -> tuple[Path, Path]:
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ValueError("invalid SHA-256 digest")
        folder = self.root / digest[:2]
        return folder / digest, folder / f"{digest}.json"

    @staticmethod
    def _write_temp(folder: Path, content: bytes) -> Path:
        fd, name = tempfile.mkstemp(prefix=".artifact-", dir=folder)
        path = Path(name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return path

    @staticmethod
    def _publish(temp_path: Path, destination: Path) -> bool:
        """Atomically publish without replacing an existing content-addressed file."""
        try:
            os.link(temp_path, destination)
            return True
        except FileExistsError:
            return False
        finally:
            temp_path.unlink(missing_ok=True)

    def put(
        self,
        artifact: bytes,
        *,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(artifact, bytes):
            raise ValueError("artifact must be bytes")
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")
        digest = hashlib.sha256(artifact).hexdigest()
        data_path, manifest_path = self._paths(digest)
        folder = data_path.parent
        folder.mkdir(parents=True, exist_ok=True)

        manifest = {
            "schema_version": 1,
            "sha256": digest,
            "byte_size": len(artifact),
            "metadata": metadata,
        }
        manifest_bytes = self._canonical_json(manifest)

        deduplicated = data_path.exists()
        if data_path.exists():
            if data_path.read_bytes() != artifact:
                raise ValueError("content-addressed artifact collision or corruption")
        else:
            temp_path = self._write_temp(folder, artifact)
            try:
                published = self._publish(temp_path, data_path)
                deduplicated = not published
            finally:
                temp_path.unlink(missing_ok=True)
            if data_path.read_bytes() != artifact:
                raise ValueError("published artifact failed byte verification")

        if manifest_path.exists():
            existing = manifest_path.read_bytes()
            if existing != manifest_bytes:
                raise ValueError(
                    "artifact already exists with a different manifest; refusing mutation"
                )
        else:
            temp_manifest = self._write_temp(folder, manifest_bytes)
            try:
                self._publish(temp_manifest, manifest_path)
            finally:
                temp_manifest.unlink(missing_ok=True)
            if manifest_path.read_bytes() != manifest_bytes:
                raise ValueError("published manifest differs from requested metadata")

        data_path.chmod(0o444)
        manifest_path.chmod(0o444)
        return {
            "sha256": digest,
            "byte_size": len(artifact),
            "artifact_path": str(data_path),
            "manifest_path": str(manifest_path),
            "deduplicated": deduplicated,
        }

    def verify(self, digest: str) -> dict[str, Any]:
        data_path, manifest_path = self._paths(digest)
        if not data_path.is_file() or not manifest_path.is_file():
            return {"status": "blocked", "reason": "artifact_or_manifest_missing"}
        try:
            artifact = data_path.read_bytes()
            manifest_bytes = manifest_path.read_bytes()
            manifest = json.loads(manifest_bytes)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return {"status": "blocked", "reason": "artifact_or_manifest_unreadable"}
        actual_digest = hashlib.sha256(artifact).hexdigest()
        if actual_digest != digest:
            return {"status": "mismatch", "reason": "artifact_sha256_mismatch"}
        if not isinstance(manifest, dict):
            return {"status": "blocked", "reason": "manifest_schema_invalid"}
        if (
            manifest.get("schema_version") != 1
            or manifest.get("sha256") != digest
            or manifest.get("byte_size") != len(artifact)
            or not isinstance(manifest.get("metadata"), dict)
            or self._canonical_json(manifest) != manifest_bytes
        ):
            return {"status": "mismatch", "reason": "manifest_integrity_mismatch"}
        return {
            "status": "verified",
            "sha256": digest,
            "byte_size": len(artifact),
            "metadata": manifest["metadata"],
        }


    def read_verified(self, digest: str) -> dict[str, Any]:
        """Read artifact bytes and manifest from one integrity-checked snapshot."""
        data_path, manifest_path = self._paths(digest)
        if (
            data_path.is_symlink()
            or manifest_path.is_symlink()
            or not data_path.is_file()
            or not manifest_path.is_file()
        ):
            return {"status": "blocked", "reason": "artifact_or_manifest_missing"}
        try:
            artifact = data_path.read_bytes()
            manifest_bytes = manifest_path.read_bytes()
            manifest = json.loads(manifest_bytes)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return {"status": "blocked", "reason": "artifact_or_manifest_unreadable"}
        actual_digest = hashlib.sha256(artifact).hexdigest()
        if actual_digest != digest:
            return {"status": "mismatch", "reason": "artifact_sha256_mismatch"}
        if not isinstance(manifest, dict):
            return {"status": "blocked", "reason": "manifest_schema_invalid"}
        if (
            manifest.get("schema_version") != 1
            or manifest.get("sha256") != digest
            or manifest.get("byte_size") != len(artifact)
            or not isinstance(manifest.get("metadata"), dict)
            or self._canonical_json(manifest) != manifest_bytes
        ):
            return {"status": "mismatch", "reason": "manifest_integrity_mismatch"}
        return {
            "status": "verified",
            "sha256": digest,
            "byte_size": len(artifact),
            "metadata": manifest["metadata"],
            "artifact": artifact,
        }
