"""Interactive TOTP MFA — server-side secrets, no OTP values in logs."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..core.config import _is_production, settings
from ..platform.models import PlatformMfaEnrollment
from .sessions import session_store

MFA_PENDING_PATHS = frozenset(
    {
        "/api/v1/auth/session",
        "/api/v1/auth/logout",
        "/api/v1/auth/public-config",
        "/api/v1/auth/mfa/status",
        "/api/v1/auth/mfa/enroll",
        "/api/v1/auth/mfa/verify",
        "/api/v1/auth/mfa/challenge",
    }
)

TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6
TOTP_WINDOW = 1
ISSUER = "AVIOPEC"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_DEV_ENVIRONMENTS = frozenset({"development", "dev", "test", "testing"})
_STAGING_ENVIRONMENTS = frozenset({"staging", "stage", "preprod"})


def interactive_mfa_required() -> bool:
    """MFA is fail-closed outside explicit local development/test.

    Production, HTTPS, staging, and unrecognized environments always require MFA.
    MERCURY_MFA_REQUIRED cannot disable MFA in those environments. Development and
    test may enable it with MERCURY_MFA_REQUIRED=true; absence of the variable
    never turns MFA off in production.
    """
    env = (settings.environment or "").strip().lower()
    if _is_production(settings.environment) or bool(settings.https_enabled):
        return True
    if env in _STAGING_ENVIRONMENTS:
        return True
    if env in _DEV_ENVIRONMENTS:
        return os.getenv("MERCURY_MFA_REQUIRED", "").strip().lower() in {"1", "true", "yes", "on"}
    return True


def step_up_ttl_seconds() -> int:
    raw = os.getenv("MERCURY_STEP_UP_SECONDS", "").strip()
    if raw.isdigit():
        return max(30, min(int(raw), 3600))
    return 300


def session_flag(session: dict[str, Any] | None, key: str) -> bool:
    if not session:
        return False
    value = session.get(key)
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def mfa_satisfied(session: dict[str, Any] | None) -> bool:
    return session_flag(session, "mfa_satisfied")


def is_api_key_session(session: dict[str, Any] | None) -> bool:
    return str((session or {}).get("auth_method") or "") == "api_key"


def is_mfa_allowlisted(path: str) -> bool:
    return path in MFA_PENDING_PATHS


def _fernet():
    from cryptography.fernet import Fernet

    material = (
        (settings.cookie_secret or "")
        + "|"
        + (settings.jwt_secret or "")
        + "|"
        + (settings.auth_password or "")
    ).encode("utf-8")
    digest = hashlib.sha256(b"aviopec-mfa-v1|" + material).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_totp_secret(secret: bytes) -> str:
    return _fernet().encrypt(secret).decode("ascii")


def decrypt_totp_secret(cipher: str) -> bytes:
    from cryptography.fernet import InvalidToken

    raw = (cipher or "").strip()
    if not raw:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MFA is not enrolled")
    try:
        return _fernet().decrypt(raw.encode("ascii"))
    except (InvalidToken, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MFA enrollment is unusable") from exc


def generate_totp_secret() -> bytes:
    return secrets.token_bytes(20)


def base32_secret(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii").replace("=", "")


def secret_from_b32(text: str) -> bytes:
    raw = "".join(ch for ch in str(text or "").upper() if ch.isalnum())
    pad = "=" * ((8 - len(raw) % 8) % 8)
    return base64.b32decode(raw + pad)


def otpauth_uri(username: str, secret: bytes) -> str:
    label = f"{ISSUER}:{username}"
    return (
        f"otpauth://totp/{label}?secret={base32_secret(secret)}"
        f"&issuer={ISSUER}&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_STEP_SECONDS}"
    )


def totp_counter(at: float | None = None) -> int:
    return int((time.time() if at is None else at) // TOTP_STEP_SECONDS)


def totp_code(secret: bytes, counter: int) -> str:
    msg = struct.pack(">Q", counter)
    digest = hmac.new(secret, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % (10 ** TOTP_DIGITS):0{TOTP_DIGITS}d}"


def parse_otp(value: str | None) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(digits) != TOTP_DIGITS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A 6-digit verification code is required")
    return digits


def verify_totp(secret: bytes, code: str, *, last_counter: int = 0) -> int:
    offered = parse_otp(code)
    now_counter = totp_counter()
    for delta in range(-TOTP_WINDOW, TOTP_WINDOW + 1):
        counter = now_counter + delta
        if counter <= int(last_counter or 0):
            continue
        if hmac.compare_digest(totp_code(secret, counter), offered):
            return counter
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid verification code")


def get_enrollment(db: Session, username: str) -> PlatformMfaEnrollment | None:
    from sqlalchemy import select

    return db.scalars(select(PlatformMfaEnrollment).where(PlatformMfaEnrollment.username == username)).first()


def enrollment_active(row: PlatformMfaEnrollment | None) -> bool:
    if row is None:
        return False
    cipher = (getattr(row, "totp_cipher", None) or "").strip()
    return cipher != "" and str(row.enabled or "").lower() == "true"


def persist_session(request: Request, session: dict[str, Any]) -> dict[str, Any]:
    session_id = getattr(request.state, "session_id", None)
    if not session_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Interactive session required")
    current = session_store.get(str(session_id))
    if current is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    current.update(session)
    session_store.save(str(session_id), current)
    return current


def audit_mfa(
    db: Session,
    session: dict[str, Any],
    *,
    action: str,
    outcome: str,
    details: str,
) -> None:
    record_audit(
        db,
        action=action,
        actor=str(session.get("operator") or ""),
        actor_role=str(session.get("role") or ""),
        organization_id=str(session.get("organization_id") or ""),
        site_id=str(session.get("site_id") or ""),
        target_type="mfa",
        target_id=str(session.get("operator") or ""),
        source="api",
        outcome=outcome,
        origin="operator",
        details=details,
    )


def deny_if_mfa_pending(request: Request, session: dict[str, Any]) -> None:
    if is_api_key_session(session):
        return
    if not interactive_mfa_required():
        return
    if mfa_satisfied(session):
        return
    path = request.url.path
    if is_mfa_allowlisted(path):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": "mfa_required", "message": "MFA verification required"},
    )
