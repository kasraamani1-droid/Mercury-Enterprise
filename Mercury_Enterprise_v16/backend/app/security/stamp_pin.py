"""Digital-stamp PIN hashing — Argon2id via the existing password hasher.

Plaintext PINs exist only transiently during create/change/verify.
Hashes are never returned to API clients or written to audit/logs.
"""

from __future__ import annotations

import hmac
import logging
from typing import Any

from .operators import hash_password, password_needs_rehash, verify_password

logger = logging.getLogger("mercury.security.stamp_pin")

MIN_PIN_LENGTH = 4
MAX_PIN_LENGTH = 80
_DUMMY_PIN = "0000-not-a-real-stamp-pin"
_DUMMY_HASH: str | None = None

CREDENTIAL_FIELD_NAMES = frozenset(
    {
        "pin",
        "pin_hash",
        "stamp_pin",
        "digital_stamp_pin",
        "stamp_code_pin",
    }
)


def looks_like_pin_hash(value: str | None) -> bool:
    return str(value or "").startswith("$argon2")


def validate_stamp_pin(pin: str | None) -> str:
    secret = str(pin or "").strip()
    if len(secret) < MIN_PIN_LENGTH or len(secret) > MAX_PIN_LENGTH:
        raise ValueError("invalid_stamp_pin")
    if looks_like_pin_hash(secret):
        raise ValueError("invalid_stamp_pin")
    return secret


def hash_stamp_pin(pin: str) -> str:
    return hash_password(validate_stamp_pin(pin))


def verify_stamp_pin(pin: str, pin_hash: str) -> bool:
    stored = (pin_hash or "").strip()
    if not looks_like_pin_hash(stored):
        _dummy_verify(pin or "")
        return False
    return verify_password(pin or "", stored)


def stamp_pin_needs_rehash(pin_hash: str | None) -> bool:
    return password_needs_rehash(pin_hash or "")


def verify_legacy_plaintext_pin(pin: str, stored: str) -> bool:
    """Constant-time compare for pre-hash stamp_code values. Not SHA-256."""
    expected = str(stored or "")
    provided = str(pin or "")
    if not expected or looks_like_pin_hash(expected):
        _dummy_verify(provided)
        return False
    if len(provided) != len(expected):
        hmac.compare_digest(provided, provided)
        return False
    return hmac.compare_digest(provided, expected)


def _dummy_verify(pin: str) -> None:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(_DUMMY_PIN)
    verify_password(pin or "", _DUMMY_HASH)


def upgrade_plaintext_stamp(row: Any, pin: str) -> bool:
    """Hash a legacy plaintext stamp_code into pin_hash and clear the credential field.

    Does not log PIN material. Returns True when the row was upgraded.
    """
    if looks_like_pin_hash(getattr(row, "pin_hash", "") or ""):
        return False
    legacy = str(getattr(row, "stamp_code", "") or "").strip()
    if not legacy or looks_like_pin_hash(legacy):
        return False
    if not verify_legacy_plaintext_pin(pin, legacy):
        return False
    row.pin_hash = hash_stamp_pin(pin)
    row.stamp_code = ""
    return True


def verify_stamp_row(row: Any, pin: str) -> tuple[bool, bool]:
    """Return (matched, upgraded). Never logs the PIN."""
    hashed = str(getattr(row, "pin_hash", "") or "").strip()
    if looks_like_pin_hash(hashed):
        if not verify_stamp_pin(pin, hashed):
            return False, False
        if stamp_pin_needs_rehash(hashed):
            row.pin_hash = hash_stamp_pin(pin)
            return True, True
        return True, False
    if upgrade_plaintext_stamp(row, pin):
        return True, True
    return False, False


def verify_employee_stamps(rows: list[Any], pin: str) -> bool:
    """True when any active stamp accepts the PIN. Upgrades legacy plaintext in place."""
    matched = False
    provided = str(pin or "")
    active = [row for row in rows if str(getattr(row, "status", "") or "").lower() == "active"]
    if not active:
        _dummy_verify(provided)
        return False
    for row in active:
        ok, _upgraded = verify_stamp_row(row, provided)
        if ok:
            matched = True
    if not matched:
        _dummy_verify(provided)
    return matched


def public_stamp_code(row: Any) -> str:
    """Public identifier only. Never a credential or hash."""
    if looks_like_pin_hash(getattr(row, "pin_hash", "") or ""):
        code = str(getattr(row, "stamp_code", "") or "").strip()
        if looks_like_pin_hash(code):
            return ""
        return code
    return ""
