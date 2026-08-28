from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .core.config import settings
from .models import AuditEvent, uid
from .security.redact import redact_text


PROVENANCE_SIMULATED = "simulated"
PROVENANCE_OPERATOR = "operator_entered"
PROVENANCE_SYSTEM = "system_generated"
ORIGIN_OPERATOR = "operator"
ORIGIN_SYSTEM = "system"
ORIGIN_SIMULATED = "simulated"
ALLOWED_PROVENANCE = {
    PROVENANCE_SIMULATED,
    PROVENANCE_OPERATOR,
    PROVENANCE_SYSTEM,
}


def _audit_hash(event: AuditEvent) -> str:
    payload = {
        "id": event.id,
        "occurred_at": event.occurred_at.isoformat(),
        "action": event.action,
        "actor": event.actor,
        "actor_role": event.actor_role,
        "organization_id": event.organization_id,
        "site_id": event.site_id,
        "target_type": event.target_type,
        "target_id": event.target_id,
        "source": event.source,
        "outcome": event.outcome,
        "origin": event.origin,
        "details": event.details,
        "previous_hash": event.previous_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_audit_chain(db: Session, *, organization_id: str, site_id: str) -> dict[str, object]:
    rows = list(
        db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.organization_id == organization_id,
                AuditEvent.site_id == site_id,
                AuditEvent.event_hash != "",
            )
            .order_by(AuditEvent.occurred_at, AuditEvent.id)
            .execution_options(populate_existing=True)
        ).all()
    )
    previous = ""
    for row in rows:
        if row.previous_hash != previous or not secrets_compare(row.event_hash, _audit_hash(row)):
            return {"valid": False, "events_checked": len(rows), "failed_event_id": row.id}
        previous = row.event_hash
    return {"valid": True, "events_checked": len(rows), "failed_event_id": None, "head_hash": previous}


def secrets_compare(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left or "", right or "")


def normalize_provenance(value: str | None, *, default: str = PROVENANCE_OPERATOR) -> str:
    if value is None or not str(value).strip():
        return default
    normalized = str(value).strip()
    if normalized not in ALLOWED_PROVENANCE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid provenance")
    return normalized


def record_audit(
    db: Session,
    *,
    action: str,
    actor: str,
    organization_id: str,
    site_id: str,
    actor_role: str = "",
    target_type: str | None = None,
    target_id: str | None = None,
    source: str = "api",
    outcome: str = "success",
    origin: str = ORIGIN_OPERATOR,
    details: str = "",
) -> AuditEvent:
    now = datetime.utcnow()
    pending = [
        item
        for item in db.new
        if isinstance(item, AuditEvent)
        and item.organization_id == organization_id
        and item.site_id == site_id
        and item.event_hash
    ]
    if pending:
        previous_hash = pending[-1].event_hash
    else:
        previous_hash = db.scalar(
            select(AuditEvent.event_hash)
            .where(
                AuditEvent.organization_id == organization_id,
                AuditEvent.site_id == site_id,
                AuditEvent.event_hash != "",
            )
            .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
            .limit(1)
        ) or ""
    event = AuditEvent(
        id=uid(),
        occurred_at=now,
        action=action,
        actor=actor,
        actor_role=actor_role or "",
        organization_id=organization_id,
        site_id=site_id,
        target_type=target_type,
        target_id=target_id,
        source=source,
        outcome=outcome,
        origin=origin,
        details=redact_text(details or ""),
        previous_hash=previous_hash,
    )
    event.event_hash = _audit_hash(event)
    db.add(event)
    return event


# Canonical audit action names used across Mercury observability.
ACTION_LOGIN = "auth.login"
ACTION_LOGOUT = "auth.logout"
ACTION_LOGIN_FAILURE = "security.login_failure"
ACTION_USER_CREATE = "user.create"
ACTION_PASSWORD_CHANGE = "user.password_change"
ACTION_ROLE_CHANGE = "user.role_change"
ACTION_CONFIG_CHANGE = "config.change"
ACTION_API_ACCESS = "api.access"
ACTION_SECURITY_EVENT = "security.event"
ACTION_AUTHZ_DENIED = "security.authz_denied"
ACTION_OIDC_LOGIN = "auth.oidc_login"
ACTION_OIDC_BIND = "org.user.oidc_bind"
ACTION_MFA_ENROLL = "auth.mfa.enroll"
ACTION_MFA_VERIFY = "auth.mfa.verify"
ACTION_MFA_CHALLENGE = "auth.mfa.challenge"
ACTION_MFA_STEP_UP = "auth.mfa.step_up"
ACTION_WORKSPACE_CONTEXT_CHANGED = "WORKSPACE_CONTEXT_CHANGED"


def list_audit_events(
    db: Session,
    *,
    organization_id: str,
    site_id: str,
    action: str | None = None,
    target_id: str | None = None,
    limit: int = 100,
    retention_days: int | None = None,
) -> list[AuditEvent]:
    clamped_limit = max(1, min(int(limit), 500))
    days = settings.audit_retention_days if retention_days is None else retention_days
    cutoff = datetime.utcnow() - timedelta(days=max(1, int(days)))

    stmt = (
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization_id)
        .where(AuditEvent.site_id == site_id)
        .where(AuditEvent.occurred_at >= cutoff)
    )
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if target_id:
        stmt = stmt.where(AuditEvent.target_id == target_id)
    stmt = stmt.order_by(AuditEvent.occurred_at.desc()).limit(clamped_limit)
    return list(db.scalars(stmt).all())


def list_audit_events_admin(
    db: Session,
    *,
    action: str | None = None,
    actor: str | None = None,
    limit: int = 100,
    retention_days: int | None = None,
) -> list[AuditEvent]:
    """Administrator cross-site audit listing."""
    clamped_limit = max(1, min(int(limit), 500))
    days = settings.audit_retention_days if retention_days is None else retention_days
    cutoff = datetime.utcnow() - timedelta(days=max(1, int(days)))
    stmt = select(AuditEvent).where(AuditEvent.occurred_at >= cutoff)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if actor:
        stmt = stmt.where(AuditEvent.actor == actor)
    stmt = stmt.order_by(AuditEvent.occurred_at.desc()).limit(clamped_limit)
    return list(db.scalars(stmt).all())
