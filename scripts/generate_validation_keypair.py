"""Generate a local Ed25519 validation keypair without printing the private key."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def _write_new_private_file(path: Path, content: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\\n")
    os.chmod(path, 0o600)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-output", default=".akhand-validation-private-key.hex")
    parser.add_argument("--public-output", default=".akhand-validation-public-key.hex")
    args = parser.parse_args()
    private_path = Path(args.private_output)
    public_path = Path(args.public_output)
    if private_path.resolve() == public_path.resolve():
        parser.error("private and public key paths must be different")

    private_key = Ed25519PrivateKey.generate()
    private_raw = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    try:
        _write_new_private_file(private_path, private_raw.hex())
        _write_new_private_file(public_path, public_raw.hex())
    except FileExistsError as exc:
        parser.error(f"refusing to overwrite existing key file: {exc.filename}")
    print(f"Private key saved with owner-only permissions: {private_path}")
    print(f"Public key saved: {public_path}")
    print("Copy the private hex only to the protected CI environment secret.")
    print("Configure the public hex in the readiness API runtime; never commit either file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
