"""AVIOPEC permission overlay — session RBAC intersected with operational role profile.

Administrator is an administrative role. It never implies aviation
certifying permissions (work.sign, inspection.accept/reject,
authorization.grant). Mercury session ``*`` is mapped to ADMIN_OPS_PERMISSIONS only.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..org.service import OrganizationService
from ..platform.permission_service import PermissionService
from ..security.api_key import MACHINE_OPERATOR
from .constants import (
    ADMIN_OPS_PERMISSIONS,
    CERTIFYING_PERMISSIONS,
    PERMISSION_ALIASES,
    ROLE_PERMISSIONS,
    SESSION_ROLE_OPS_PERMS,
)
from .repository import FindingsRepository


def permission_candidates(permission: str) -> tuple[str, ...]:
    return PERMISSION_ALIASES.get(permission, (permission,))


def _expand(perms: set[str] | frozenset[str]) -> set[str]:
    expanded: set[str] = set()
    for perm in perms:
        expanded.update(permission_candidates(perm))
        expanded.add(perm)
    return expanded


class AviopecAuthz:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FindingsRepository(db)
        self.platform = PermissionService(db)
        self.org = OrganizationService(db)

    def profile_for(self, session: dict[str, Any]):
        org_id = str(session.get("organization_id") or "")
        username = str(session.get("operator") or "")
        if not org_id or not username:
            return None
        return self.repo.get_profile(org_id, username)

    def workspace_is_operational(self, session: dict[str, Any]) -> bool:
        username = str(session.get("operator") or "")
        org_id = str(session.get("organization_id") or "")
        if not username or not org_id:
            return False
        if username == MACHINE_OPERATOR or str(session.get("auth_method") or "") == "api_key":
            return True
        return self.org.membership_for_workspace(username, org_id, None) is not None

    def granted(self, session: dict[str, Any]) -> set[str]:
        if not self.workspace_is_operational(session):
            return set()
        role = str(session.get("role") or "")
        profile = self.profile_for(session)
        if profile is not None and (profile.status or "").strip().lower() != "active":
            return set()
        granted = set(SESSION_ROLE_OPS_PERMS.get(role, set()))
        if role == "Administrator":
            # Platform / session Administrator never receives aviation certifying
            # permissions, even when an operational overlay profile exists.
            granted = set(ADMIN_OPS_PERMISSIONS)
        elif profile is not None:
            role_key = (profile.aviopec_role or "").lower()
            overlay = set(ROLE_PERMISSIONS.get(role_key, set()))
            granted = granted & overlay if overlay else overlay
        return _expand(granted)

    def allows(self, session: dict[str, Any], permission: str) -> bool:
        if not self.workspace_is_operational(session):
            return False
        candidates = permission_candidates(permission)
        profile = self.profile_for(session)
        if profile is not None and (profile.status or "").strip().lower() != "active":
            return False
        granted = self.granted(session)
        if any(candidate in granted for candidate in candidates):
            return True
        extras = self.platform.effective_permissions(
            username=str(session.get("operator") or ""),
            role=str(session.get("role") or ""),
            organization_id=str(session.get("organization_id") or ""),
        )
        named = {item for item in extras if item != "*"}
        expanded_named = _expand(named) - _expand(CERTIFYING_PERMISSIONS)
        if any(candidate in expanded_named for candidate in candidates):
            return True
        certifying = any(candidate in CERTIFYING_PERMISSIONS for candidate in (*candidates, permission))
        if "*" in extras and not certifying:
            admin_ops = _expand(ADMIN_OPS_PERMISSIONS)
            return any(candidate in admin_ops for candidate in candidates)
        if profile is not None and str(session.get("role") or "") != "Administrator":
            role_key = (profile.aviopec_role or "").lower()
            overlay = _expand(set(ROLE_PERMISSIONS.get(role_key, set())))
            if overlay and not any(candidate in overlay for candidate in candidates):
                return False
        return False

    def require(self, session: dict[str, Any], permission: str, *, detail: str | None = None) -> None:
        if not self.allows(session, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=detail or f"Permission required: {permission}",
            )

    def require_any(self, session: dict[str, Any], *permissions: str, detail: str | None = None) -> None:
        if not any(self.allows(session, p) for p in permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=detail or "Insufficient AVIOPEC permissions",
            )
