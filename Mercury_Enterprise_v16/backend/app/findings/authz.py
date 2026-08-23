"""AVIOPEC permission overlay — session RBAC intersected with operational role profile."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..platform.permission_service import PermissionService
from .constants import ALL_OPS_PERMISSIONS, PERMISSION_ALIASES, ROLE_PERMISSIONS, SESSION_ROLE_OPS_PERMS
from .repository import FindingsRepository


def permission_candidates(permission: str) -> tuple[str, ...]:
    return PERMISSION_ALIASES.get(permission, (permission,))


class AviopecAuthz:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FindingsRepository(db)
        self.platform = PermissionService(db)

    def profile_for(self, session: dict[str, Any]):
        org_id = str(session.get("organization_id") or "")
        username = str(session.get("operator") or "")
        if not org_id or not username:
            return None
        return self.repo.get_profile(org_id, username)

    def granted(self, session: dict[str, Any]) -> set[str]:
        role = str(session.get("role") or "")
        profile = self.profile_for(session)
        if profile is not None and (profile.status or "").strip().lower() != "active":
            return set()
        if role == "Administrator":
            return set(ALL_OPS_PERMISSIONS) | {"*"}
        granted = set(SESSION_ROLE_OPS_PERMS.get(role, set()))
        if profile is not None:
            overlay = set(ROLE_PERMISSIONS.get((profile.aviopec_role or "").lower(), set()))
            # Profile restricts Operator/Reviewer grants to the aviation role.
            granted = granted & overlay if overlay else overlay
            if (profile.aviopec_role or "").lower() == "administrator":
                granted = set(ALL_OPS_PERMISSIONS)
        expanded: set[str] = set()
        for perm in granted:
            expanded.update(permission_candidates(perm))
            expanded.add(perm)
        return expanded

    def allows(self, session: dict[str, Any], permission: str) -> bool:
        candidates = permission_candidates(permission)
        profile = self.profile_for(session)
        if profile is not None and (profile.status or "").strip().lower() != "active":
            return False
        if str(session.get("role") or "") == "Administrator":
            return True
        if profile is not None:
            role_key = (profile.aviopec_role or "").lower()
            if role_key == "administrator":
                return True
            overlay = set(ROLE_PERMISSIONS.get(role_key, set()))
            expanded_overlay: set[str] = set()
            for perm in overlay:
                expanded_overlay.update(permission_candidates(perm))
                expanded_overlay.add(perm)
            # Profile is deny-closed: session-role grants must not punch through.
            if not any(candidate in expanded_overlay for candidate in candidates):
                return False
        granted = self.granted(session)
        if any(candidate in granted for candidate in candidates):
            return True
        extras = self.platform.effective_permissions(
            username=str(session.get("operator") or ""),
            role=str(session.get("role") or ""),
            organization_id=str(session.get("organization_id") or ""),
        )
        return any(candidate in extras for candidate in candidates) or "*" in extras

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
