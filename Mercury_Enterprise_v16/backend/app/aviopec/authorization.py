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
    """AVIOPEC permission names granted to this session (sorted).

    Derived from AviopecAuthz — the same engine that enforces findings/admin
    authorization — intersected with the canonical ALL_OPS_PERMISSIONS catalog.
    Mercury session ``*`` is not used here, so Administrator cannot appear to
    hold certifying permissions.
    """
    from ..findings.authz import AviopecAuthz
    from ..findings.constants import catalog_permissions_from_granted

    return catalog_permissions_from_granted(AviopecAuthz(db).granted(session))


def resolve_tenant_org_id(
    org: OrganizationService,
    session: dict[str, Any],
    requested_org_id: str | None = None,
    *,
    as_404: bool = False,
    allow_admin_create: bool = False,
) -> str:
    """Session org is authoritative for reads/mutations.

    Platform administrators may supply another organization id only when
    creating directory objects (facility/user bootstrap). Operational
    reads still use the active workspace.
    """
    session_org = str(session.get("organization_id") or "").strip()
    if not session_org:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="organization_id required")
    requested = (requested_org_id or session_org).strip()
    username = str(session.get("operator") or "")
    role = str(session.get("role") or "")
    if requested != session_org:
        if allow_admin_create and org.is_platform_admin(username, role):
            if as_404:
                org.assert_resource_visible(
                    username=username,
                    session_role=role,
                    organization_id=requested,
                    session_org_id=session_org,
                )
            else:
                org.assert_org_access(username=username, session_role=role, organization_id=requested)
            return requested
        if as_404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active workspace does not match requested organization",
        )
    if as_404:
        org.assert_resource_visible(
            username=username,
            session_role=role,
            organization_id=session_org,
            session_org_id=session_org,
        )
    else:
        org.assert_org_access(username=username, session_role=role, organization_id=session_org)
    return session_org
