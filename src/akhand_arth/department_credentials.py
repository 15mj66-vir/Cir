"""Signed, short-lived workload credentials with key rotation and revocation.

HMAC credentials are intended for trusted service-to-service deployments where
the issuer and verifier share a secret from a secret manager. They are not
human login tokens, broker credentials, or a substitute for mTLS/KMS-backed
key custody in production.
"""
# isort: skip_file
from __future__ import annotations

import base64
import collections.abc
import dataclasses
import datetime
import hashlib
import hmac
import json
import pathlib
import re
import secrets
import sqlite3
import threading


_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")
# token format label, not a secret
_TOKEN_VERSION = "AAW1"  # nosec B105
_MIN_KEY_BYTES = 32
_DEFAULT_MAX_LIFETIME = datetime.timedelta(minutes=15)
_DEFAULT_CREDENTIAL_LIFETIME = datetime.timedelta(minutes=5)


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    if not value or not _B64URL.fullmatch(value):
        raise ValueError("malformed workload credential encoding")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except Exception as exc:
        raise ValueError("malformed workload credential encoding") from exc


def _canonical_json(value: dict[str, object]) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


class SqliteCredentialRevocationStore:
    """Durable revocation ledger shared by credential verifiers on one host."""

    def __init__(self, path: str | pathlib.Path) -> None:
        target = pathlib.Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(target, timeout=10, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS revoked_workload_credentials (
                credential_id TEXT PRIMARY KEY,
                revoked_at TEXT NOT NULL
            )
            """
        )
        self._db.commit()

    def is_revoked(self, credential_id: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM revoked_workload_credentials WHERE credential_id = ?",
                (credential_id,),
            ).fetchone()
            return row is not None

    def revoke(self, credential_id: str, *, now: datetime.datetime | None = None) -> None:
        if not credential_id.strip():
            raise ValueError("credential ID is required")
        at = now or datetime.datetime.now(datetime.UTC)
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("revocation timestamp must be timezone-aware")
        with self._lock:
            self._db.execute(
                """
                INSERT OR IGNORE INTO revoked_workload_credentials (credential_id, revoked_at)
                VALUES (?, ?)
                """,
                (credential_id, at.astimezone(datetime.UTC).isoformat()),
            )
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()


@dataclasses.dataclass(frozen=True, slots=True)
class WorkloadCredential:
    principal_id: str
    credential_id: str
    key_id: str
    issued_at: datetime.datetime
    expires_at: datetime.datetime


class WorkloadCredentialManager:
    """Issue and verify scoped-to-principal workload identities.

    Principal permissions remain in DepartmentAccessController. Tokens carry
    only the principal identifier and cannot grant additional departments or
    scopes. The caller must still authorize each requested action.
    """

    def __init__(
        self,
        keys: dict[str, bytes],
        active_key_id: str,
        *,
        audience: str = "akhand-arth-department-services",
        revoked_ids: set[str] | SqliteCredentialRevocationStore | None = None,
        clock: collections.abc.Callable[[], datetime.datetime] | None = None,
        max_lifetime: datetime.timedelta = _DEFAULT_MAX_LIFETIME,
    ) -> None:
        if not audience.strip():
            raise ValueError("credential audience is required")
        if (
            max_lifetime <= datetime.timedelta(0)
            or max_lifetime > datetime.timedelta(hours=1)
        ):
            raise ValueError("credential lifetime must be positive and at most one hour")
        if active_key_id not in keys:
            raise ValueError("active credential key is missing")
        if any(
            not key_id.strip()
            or not isinstance(secret, bytes)
            or len(secret) < _MIN_KEY_BYTES
            for key_id, secret in keys.items()
        ):
            raise ValueError("credential keys need non-empty IDs and at least 32 secret bytes")
        self._keys = dict(keys)
        self._active_key_id = active_key_id
        self._audience = audience
        self._revoked_ids = revoked_ids if revoked_ids is not None else set()
        self._clock = clock or (lambda: datetime.datetime.now(datetime.UTC))
        self._max_lifetime = max_lifetime

    def issue(
        self,
        principal_id: str,
        *,
        lifetime: datetime.timedelta = _DEFAULT_CREDENTIAL_LIFETIME,
    ) -> str:
        """Issue a compact signed credential for a known principal ID."""
        if not principal_id.strip():
            raise ValueError("principal ID is required")
        if lifetime < datetime.timedelta(seconds=1) or lifetime > self._max_lifetime:
            raise ValueError("credential lifetime is outside the allowed window")
        now = self._now()
        claims: dict[str, object] = {
            "aud": self._audience,
            "exp": int((now + lifetime).timestamp()),
            "iat": int(now.timestamp()),
            "jti": secrets.token_urlsafe(18),
            "nbf": int(now.timestamp()),
            "pid": principal_id,
            "v": _TOKEN_VERSION,
        }
        header = {"alg": "HS256", "kid": self._active_key_id, "typ": "AAW"}
        signing_input = (
            f"{_b64encode(_canonical_json(header))}."
            f"{_b64encode(_canonical_json(claims))}"
        )
        signature = hmac.new(
            self._keys[self._active_key_id],
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
        return f"{signing_input}.{_b64encode(signature)}"

    def authenticate(self, token: str) -> WorkloadCredential:
        """Verify signature, key state, audience, lifetime and revocation."""
        if not isinstance(token, str) or len(token) > 4096:
            raise PermissionError("invalid workload credential")
        try:
            header_part, claims_part, signature_part = token.split(".")
            header = json.loads(_b64decode(header_part))
            claims = json.loads(_b64decode(claims_part))
            signature = _b64decode(signature_part)
            if not isinstance(header, dict) or not isinstance(claims, dict):
                raise ValueError("invalid credential payload")
            if header != {"alg": "HS256", "kid": header.get("kid"), "typ": "AAW"}:
                raise ValueError("unsupported credential header")
            key_id = header["kid"]
            secret = self._keys.get(key_id)
            if secret is None:
                raise ValueError("credential key is retired or unknown")
            signing_input = f"{header_part}.{claims_part}"
            expected = hmac.new(
                secret, signing_input.encode("ascii"), hashlib.sha256
            ).digest()
            if not hmac.compare_digest(signature, expected):
                raise ValueError("credential signature mismatch")
            if claims.get("v") != _TOKEN_VERSION or claims.get("aud") != self._audience:
                raise ValueError("credential version or audience mismatch")
            principal_id = claims.get("pid")
            credential_id = claims.get("jti")
            issued_at = claims.get("iat")
            not_before = claims.get("nbf")
            expires_at = claims.get("exp")
            if (
                not isinstance(principal_id, str)
                or not principal_id.strip()
                or not isinstance(credential_id, str)
                or not credential_id
                or any(type(value) is not int for value in (issued_at, not_before, expires_at))
            ):
                raise ValueError("credential claims are invalid")
            now = int(self._now().timestamp())
            if issued_at > now or not_before > now or expires_at <= now:
                raise ValueError("credential is not currently valid")
            if (
                expires_at <= issued_at
                or expires_at - issued_at > int(self._max_lifetime.total_seconds())
            ):
                raise ValueError("credential lifetime is invalid")
            revoked = (
                self._revoked_ids.is_revoked(credential_id)
                if isinstance(self._revoked_ids, SqliteCredentialRevocationStore)
                else credential_id in self._revoked_ids
            )
            if revoked:
                raise ValueError("credential has been revoked")
            return WorkloadCredential(
                principal_id=principal_id,
                credential_id=credential_id,
                key_id=key_id,
                issued_at=datetime.datetime.fromtimestamp(issued_at, datetime.UTC),
                expires_at=datetime.datetime.fromtimestamp(expires_at, datetime.UTC),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise PermissionError("invalid workload credential") from exc

    def revoke(self, token: str) -> str:
        """Revoke a valid credential by its unique ID; returns that ID."""
        credential = self.authenticate(token)
        if isinstance(self._revoked_ids, SqliteCredentialRevocationStore):
            self._revoked_ids.revoke(credential.credential_id, now=self._now())
        else:
            self._revoked_ids.add(credential.credential_id)
        return credential.credential_id

    def rotate(self, key_id: str, secret: bytes, *, make_active: bool = True) -> None:
        """Add a new key; old keys remain valid until explicitly retired."""
        if (
            not key_id.strip()
            or not isinstance(secret, bytes)
            or len(secret) < _MIN_KEY_BYTES
        ):
            raise ValueError("rotation key needs a non-empty ID and at least 32 secret bytes")
        if key_id in self._keys:
            raise ValueError("key ID already exists; use a new versioned key ID")
        self._keys[key_id] = secret
        if make_active:
            self._active_key_id = key_id

    def retire_key(self, key_id: str) -> None:
        """Remove a key so all credentials signed by it immediately fail."""
        if key_id == self._active_key_id:
            raise ValueError("cannot retire the active credential key")
        if key_id not in self._keys:
            raise ValueError("credential key is unknown")
        del self._keys[key_id]

    def _now(self) -> datetime.datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("credential clock must return timezone-aware time")
        return value.astimezone(datetime.UTC)
