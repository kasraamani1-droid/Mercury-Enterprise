"""Interactive MFA enrollment, challenge, and step-up endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..platform.models import PlatformMfaEnrollment
from .controlled_actions import grant_step_up, step_up_active
from .mfa import (
    audit_mfa,
    base32_secret,
    decrypt_totp_secret,
    encrypt_totp_secret,
    enrollment_active,
    generate_totp_secret,
    get_enrollment,
    interactive_mfa_required,
    is_api_key_session,
    mfa_satisfied,
    otpauth_uri,
    persist_session,
    verify_totp,
)
from .sessions import session_store

router = APIRouter(prefix="/api/v1/auth/mfa", tags=["auth"])


class MfaCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _session(request: Request) -> dict[str, Any]:
    from ..main import require_session

    return require_session(request)


def _interactive(request: Request, session: dict[str, Any]) -> dict[str, Any]:
    if is_api_key_session(session) or not getattr(request.state, "session_id", None):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Interactive session required")
    live = session_store.get(str(request.state.session_id))
    if live is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return live


@router.get("/status")
def mfa_status(request: Request, db: Session = Depends(get_db), session: dict[str, Any] = Depends(_session)) -> dict[str, Any]:
    live = _interactive(request, session)
    row = get_enrollment(db, str(live.get("operator") or ""))
    return {
        "mfa_required": interactive_mfa_required(),
        "mfa_enrolled": enrollment_active(row),
        "mfa_satisfied": mfa_satisfied(live),
        "step_up_active": step_up_active(live),
        "operator": str(live.get("operator") or ""),
    }


@router.post("/enroll")
def enroll_mfa(request: Request, db: Session = Depends(get_db), session: dict[str, Any] = Depends(_session)) -> dict[str, Any]:
    live = _interactive(request, session)
    username = str(live.get("operator") or "")
    row = get_enrollment(db, username)
    if enrollment_active(row):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA is already enrolled")
    secret = generate_totp_secret()
    cipher = encrypt_totp_secret(secret)
    now = _utcnow()
    if row is None:
        row = PlatformMfaEnrollment(
            username=username,
            method="totp",
            secret_ref="",
            totp_cipher=cipher,
            otp_counter=0,
            step_up_counter=0,
            enabled="false",
            verified_at=None,
        )
        db.add(row)
    else:
        row.method = "totp"
        row.totp_cipher = cipher
        row.otp_counter = 0
        row.step_up_counter = 0
        row.enabled = "false"
        row.verified_at = None
        row.updated_at = now
        row.secret_ref = ""
    audit_mfa(db, live, action="auth.mfa.enroll", outcome="success", details="method=totp")
    db.commit()
    return {
        "method": "totp",
        "otpauth_uri": otpauth_uri(username, secret),
        "secret": base32_secret(secret),
        "enrolled": False,
    }


@router.post("/verify")
def verify_enrollment(
    payload: MfaCodeIn,
    request: Request,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(_session),
) -> dict[str, Any]:
    live = _interactive(request, session)
    username = str(live.get("operator") or "")
    row = get_enrollment(db, username)
    cipher = (getattr(row, "totp_cipher", None) or "").strip() if row else ""
    if row is None or not cipher:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA enrollment has not been started")
    try:
        secret = decrypt_totp_secret(cipher)
        counter = verify_totp(secret, payload.code, last_counter=int(row.otp_counter or 0))
    except HTTPException as exc:
        audit_mfa(db, live, action="auth.mfa.verify", outcome="failure", details="enrollment_code_rejected")
        db.commit()
        raise exc
    now = _utcnow()
    row.enabled = "true"
    row.verified_at = now
    row.otp_counter = counter
    row.updated_at = now
    audit_mfa(db, live, action="auth.mfa.verify", outcome="success", details="method=totp")
    db.commit()
    live["mfa_satisfied"] = "true"
    persist_session(request, live)
    return {"authenticated": True, "mfa_satisfied": True, "operator": username, "role": str(live.get("role") or "")}


@router.post("/challenge")
def challenge_mfa(
    payload: MfaCodeIn,
    request: Request,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(_session),
) -> dict[str, Any]:
    live = _interactive(request, session)
    username = str(live.get("operator") or "")
    row = get_enrollment(db, username)
    if not enrollment_active(row):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA is not enrolled")
    assert row is not None
    try:
        secret = decrypt_totp_secret(row.totp_cipher)
        counter = verify_totp(secret, payload.code, last_counter=int(row.otp_counter or 0))
    except HTTPException as exc:
        audit_mfa(db, live, action="auth.mfa.challenge", outcome="failure", details="challenge_code_rejected")
        db.commit()
        raise exc
    row.otp_counter = counter
    row.updated_at = _utcnow()
    audit_mfa(db, live, action="auth.mfa.challenge", outcome="success", details="method=totp")
    db.commit()
    live["mfa_satisfied"] = "true"
    persist_session(request, live)
    return {"authenticated": True, "mfa_satisfied": True, "operator": username, "role": str(live.get("role") or "")}


@router.post("/step-up")
def step_up_mfa(
    payload: MfaCodeIn,
    request: Request,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(_session),
) -> dict[str, Any]:
    live = _interactive(request, session)
    if not mfa_satisfied(live):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "mfa_required", "message": "MFA verification required"},
        )
    username = str(live.get("operator") or "")
    row = get_enrollment(db, username)
    if not enrollment_active(row):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA is not enrolled")
    assert row is not None
    try:
        secret = decrypt_totp_secret(row.totp_cipher)
        counter = verify_totp(secret, payload.code, last_counter=int(getattr(row, "step_up_counter", 0) or 0))
    except HTTPException as exc:
        audit_mfa(db, live, action="auth.mfa.step_up", outcome="failure", details="step_up_code_rejected")
        db.commit()
        raise exc
    row.step_up_counter = counter
    row.updated_at = _utcnow()
    granted = grant_step_up(request, live)
    audit_mfa(db, granted, action="auth.mfa.step_up", outcome="success", details="method=totp")
    db.commit()
    return {"step_up_active": True, "step_up_until": str(granted.get("step_up_until") or "")}
