"""Cryptographic helpers: Argon2id passwords, Fernet token/PDF encryption, CSRF & OAuth state."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from cryptography.fernet import Fernet, InvalidToken
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def hash_password(plain_password: str) -> str:
    return _ph.hash(plain_password)


def verify_password(plain_password: str, password_hash: Optional[str]) -> bool:
    if not password_hash or not plain_password:
        return False
    try:
        return _ph.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _ph.check_needs_rehash(password_hash)
    except Exception:
        return False


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a valid 32-byte URL-safe base64 Fernet key from any secret string (or accept raw Fernet key)."""
    raw = secret.strip().encode("utf-8")
    try:
        decoded = base64.urlsafe_b64decode(raw)
        if len(decoded) == 32:
            return raw
    except Exception:
        pass
    digest = hashlib.sha256(b"hr-connect-ai-fernet-v1:" + raw).digest()
    return base64.urlsafe_b64encode(digest)


class SecretBox:
    """Authenticated encryption (Fernet: AES-128-CBC + HMAC-SHA256) for OAuth tokens and private PDFs."""

    def __init__(self, key_material: str):
        self._fernet = Fernet(_derive_fernet_key(key_material))

    def encrypt_str(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt_str(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError):
            raise ValueError("Failed to decrypt stored credential (check TOKEN_ENCRYPTION_KEY).")

    def encrypt_bytes(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data)

    def decrypt_bytes(self, blob: bytes) -> bytes:
        try:
            return self._fernet.decrypt(blob)
        except (InvalidToken, ValueError):
            raise ValueError("Failed to decrypt stored file blob.")


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


class SignedTokenCodec:
    """Signed time-bounded tokens for OAuth state and CSRF double-submit cookies."""

    def __init__(self, secret_key: str):
        self._serializer = URLSafeTimedSerializer(secret_key, salt="hr-connect-ai-v1")

    def sign(self, payload: Dict[str, Any]) -> str:
        return self._serializer.dumps(payload)

    def verify(self, token: str, max_age_seconds: int = 600) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        try:
            data = self._serializer.loads(token, max_age=max_age_seconds)
            return data if isinstance(data, dict) else None
        except (BadSignature, SignatureExpired):
            return None
