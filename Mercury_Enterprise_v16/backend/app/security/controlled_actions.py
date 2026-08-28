"""Reusable server-side step-up gate for controlled actions.

Call require_controlled_action(request, session, db, action_id) from any
mutating endpoint. This checkpoint wires five AVIOPEC actions; additional
actions should use the same helper rather than a one-off check.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from .mfa import (
    interactive_mfa_required,
    is_api_key_session,
    mfa_satisfied,
    persist_session,
    step_up_ttl_seconds,
)
from .sessions import _parse_dt, session_store

# Registered ids used by this checkpoint. Unknown ids are still enforced the same way.
CONTROLLED_ACTIONS: dict[str, str] = {
    "work.sign": "Technician sign-off",
    "inspection.accept": "Inspection accept",
    "inspection.reject": "Inspection reject",
    "numbering.update": "Numbering-rule change",
    "inspection_policy.update": "Inspection-policy change",
    "technical_record.amend": "Technical record amendment",
    "authorization.grant": "Certifying authorization grant or change",
    "certification.release": "Aircraft release / return to service",
    "credential.api_key.manage": "API-key create or revoke",
    "credential.pat.manage": "Personal access token create or revoke",
    "rbac.role.create": "Custom role creation",
    "rbac.temporary_access.grant": "Temporary privilege grant",
}

# Maintenance certification steps reuse the same step-up ids as findings.
CERTIFICATION_STEP_ACTIONS: dict[str, str] = {
    "performed": "work.sign",
    "inspected": "inspection.accept",
    "independent_inspection": "inspection.accept",
    "aca_certified": "work.sign",
    "aircraft_released": "certification.release",
}

JOB_CARD_INSPECT_ACTIONS: dict[str, str] = {
    "approve": "inspection.accept",
    "independent_inspection": "inspection.accept",
    "reject": "inspection.reject",
    "rework": "inspection.reject",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def step_up_active(session: dict[str, Any] | None) -> bool:
    if not session:
        return False
    raw = session.get("step_up_until")
    if raw is None or raw == "":
        return False
    try:
        until = _parse_dt(raw)
    except Exception:
        return False
    return until > _utcnow()


def grant_step_up(request: Request, session: dict[str, Any]) -> dict[str, Any]:
    until = _utcnow() + timedelta(seconds=step_up_ttl_seconds())
    session["step_up_until"] = until
    session["step_up_at"] = _utcnow()
    return persist_session(request, session)


def require_controlled_action(
    request: Request,
    session: dict[str, Any],
    db: Session,
    action: str,
) -> None:
    """Deny unless the interactive session has a valid step-up grant.

    When interactive MFA is not required (local/dev default), this is a no-op so
    existing AVIOPEC workflow tests remain valid. Production/HTTPS always requires it.
    """
    _ = db
    action_id = str(action or "").strip()
    if not action_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Controlled action is ambiguous")
    if not interactive_mfa_required():
        return
    if is_api_key_session(session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "step_up_required", "action": action_id, "message": "Interactive step-up is required"},
        )
    if not mfa_satisfied(session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "mfa_required", "message": "MFA verification required"},
        )
    if not getattr(request.state, "session_id", None):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Interactive session required")
    live = session_store.get(str(request.state.session_id))
    if live is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    if not step_up_active(live):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "step_up_required",
                "action": action_id,
                "message": "Step-up authentication required",
            },
        )
    session["step_up_until"] = live.get("step_up_until")
