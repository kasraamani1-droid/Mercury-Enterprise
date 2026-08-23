"""Reusable AVIOPEC authorization: permission + tenant scope."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..org.service import OrganizationService
from ..security.runtime_authz import permissions_allowed, require_allowed
from . import permissions as P


def require_permission(
    db: Session,
    session: dict[str, Any],
    permission: str,
    *,
    detail: str | None = None,
) -> None:
    """Fail closed with HTTP 403 when the session lacks a granular permission."""
    require_allowed(
        db,
        session,
        (permission,),
        detail=detail or f"Missing permission: {permission}",
    )


def has_permission(db: Session, session: dict[str, Any], permission: str) -> bool:
    return permissions_allowed(db, session, (permission,))


def effective_aviopec_permissions(db: Session, session: dict[str, Any]) -> list[str]:
    """AVIOPEC permission names granted to this session (sorted)."""
    granted = [perm for perm in sorted(P.ALL) if has_permission(db, session, perm)]
    return granted


def resolve_tenant_org_id(
    org: OrganizationService,
    session: dict[str, Any],
    requested_org_id: str | None = None,
    *,
    as_404: bool = False,
) -> str:
    """Session org, or membership-checked override. Cross-tenant override is 403 (or 404)."""
    org_id = (requested_org_id or str(session.get("organization_id") or "")).strip()
    if not org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="organization_id required")
    username = str(session.get("operator") or "")
    role = str(session.get("role") or "")
    if as_404:
        org.assert_resource_visible(username=username, session_role=role, organization_id=org_id)
    else:
        org.assert_org_access(username=username, session_role=role, organization_id=org_id)
    return org_id
