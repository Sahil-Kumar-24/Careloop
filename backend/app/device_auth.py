"""One-time device-key generation and constant-time hash verification."""

import hashlib
import hmac
import secrets


_HASH_PREFIX = "sha256:"
_MAX_PRESENTED_KEY_LENGTH = 256


def generate_device_key() -> str:
    """Create a high-entropy key shown once during device registration."""
    return secrets.token_urlsafe(32)


def hash_device_key(raw_key: str) -> str:
    if not raw_key:
        raise ValueError("Device key is required")
    return _HASH_PREFIX + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def verify_device_key(raw_key: str | None, stored_hash: str | None) -> bool:
    """Verify a presented key without storing or comparing it in plain text."""
    if (
        not isinstance(raw_key, str)
        or not raw_key
        or len(raw_key) > _MAX_PRESENTED_KEY_LENGTH
        or not isinstance(stored_hash, str)
        or not stored_hash.startswith(_HASH_PREFIX)
    ):
        return False
    candidate = hash_device_key(raw_key)
    return hmac.compare_digest(candidate, stored_hash)
