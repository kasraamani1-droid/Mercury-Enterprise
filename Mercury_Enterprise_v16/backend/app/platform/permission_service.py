"""Permission Service — enterprise RBAC over session roles + platform extensions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..security.authorization import PERMISSIONS_BY_ROLE, Role, has_permissions, parse_role
from .models import PlatformCustomRole, PlatformTemporaryAccess


class PermissionService:
    """Central permission evaluation.

    Domains must not invent module-specific RBAC engines. They call this service
    (or has_permissions for simple session-role checks). Temporary access and
    custom role grants are merged here when present.

    Checkpoint 7: Administrator never receives a \"*\" wildcard. Wildcards in
    temporary/custom overlays are stripped and never grant universal access.
    Session-role permissions for non-admin users continue to be evaluated via
    ``has_permissions`` / ``allows``; ``effective_permissions`` only expands the
    explicit Administrator set plus temp/custom overlays (preserving CP6
    AviopecAuthz overlay semantics).
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def session_allows(self, role: str | None, required: tuple[str, ...]) -> bool:
        return has_permissions(role, required)

    def effective_permissions(
        self, *, username: str, role: str, organization_id: str
    ) -> set[str]:
        """Administrator least-privilege set, plus active temporary/custom overlays.

        Non-admin session-role grants are NOT duplicated here — callers use
        ``has_permissions`` / ``allows`` for the session matrix. Returning the
        full Operator/Reviewer matrix from this method would bypass AVIOPEC
        profile overlays in AviopecAuthz.
        """
        granted: set[str] = set()
        role_obj = parse_role(role)
        if role_obj == Role.ADMINISTRATOR:
            granted = set(PERMISSIONS_BY_ROLE.get(Role.ADMINISTRATOR, set()))
        granted.discard("*")

        now = datetime.utcnow()
        temps = self.db.scalars(
            select(PlatformTemporaryAccess).where(
                PlatformTemporaryAccess.organization_id == organization_id,
                PlatformTemporaryAccess.username == username,
                PlatformTemporaryAccess.status == "active",
                PlatformTemporaryAccess.starts_at <= now,
                PlatformTemporaryAccess.ends_at > now,
            )
        ).all()
        for row in temps:
            granted.update(p.strip() for p in (row.permissions or "").split(",") if p.strip())

        role_codes = {p[5:] for p in granted if p.startswith("role:")}
        if role_codes:
            customs = self.db.scalars(
                select(PlatformCustomRole).where(
                    PlatformCustomRole.organization_id == organization_id,
                    PlatformCustomRole.deleted_at.is_(None),
                    PlatformCustomRole.status == "active",
                    PlatformCustomRole.code.in_(role_codes),
                )
            ).all()
            for custom in customs:
                granted.update(p.strip() for p in (custom.permissions or "").split(",") if p.strip())

        granted.discard("*")
        return granted

    def allows(
        self,
        *,
        username: str,
        role: str,
        organization_id: str,
        required: tuple[str, ...],
    ) -> bool:
        if has_permissions(role, required):
            return True
        extras = self.effective_permissions(
            username=username, role=role, organization_id=organization_id
        )
        # CP7: never honor wildcard as universal access.
        return all(perm in extras for perm in required)
