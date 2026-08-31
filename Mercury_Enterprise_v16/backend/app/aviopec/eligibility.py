"""Personnel eligibility for controlled AVIOPEC sign-off and inspection.

Possession of a generic permission is not aviation authorization.
Alpha checks active personnel, tenant membership, facility access, dates,
and a typed authorization (stamp / independent_inspection). Full LMS,
licence categories, and endorsements are out of scope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..org.service import OrganizationService
from ..personnel.models import PersonnelAuthorization, PersonnelEmployee
from ..personnel.repository import PersonnelRepository
from .facility_scope import resolve_org_site_id
from .signer_identity import CERTIFICATION_IDENTITY_MISMATCH


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").lower() in {"1", "true", "yes", "on"}


class EligibilityDenied(HTTPException):
    """HTTP 403/409 when a person is not eligible for a controlled action."""

    def __init__(self, detail: str, status_code: int = 403) -> None:
        super().__init__(status_code=status_code, detail=detail)


@dataclass(frozen=True, slots=True)
class EligibilitySnapshot:
    username: str
    organization_id: str
    user_id: str
    personnel_id: str | None
    employee_number: str
    display_name: str
    personnel_status: str
    role: str
    authorization_type: str
    authorization_scope: str
    authorization_status: str
    authorization_effective: datetime | None
    authorization_expires: datetime | None

    def as_text(self) -> str:
        parts = [
            self.display_name or self.username,
            self.role,
            self.authorization_type,
            self.authorization_status,
        ]
        if self.employee_number:
            parts.insert(1, self.employee_number)
        return " | ".join(p for p in parts if p)


@dataclass
class EligibilityContext:
    username: str
    organization_id: str
    user_id: str = ""
    personnel: PersonnelEmployee | None = None
    authorizations: list[PersonnelAuthorization] = field(default_factory=list)
    display_name: str = ""
    employee_number: str = ""
    role: str = ""


def _naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def authorization_is_current(auth: PersonnelAuthorization, *, now: datetime | None = None) -> bool:
    moment = _naive(now) or _utcnow()
    if (auth.status or "").strip().lower() != "active":
        return False
    issued = _naive(auth.issued_at)
    expires = _naive(auth.expires_at)
    if issued is not None and issued > moment:
        return False
    if expires is not None and expires < moment:
        return False
    return True


def independent_inspection_required(organization: Any) -> bool:
    """Default Alpha rule: independent inspection is required unless the org disables it."""
    if organization is None:
        return True
    raw = getattr(organization, "independent_inspection_required", "true")
    if raw is None or str(raw).strip() == "":
        return True
    return _truthy(raw)


class PersonnelEligibility:
    SIGN_AUTH_TYPES = frozenset({"stamp", "aca", "maintenance_signoff"})
    INSPECT_AUTH_TYPES = frozenset({"independent_inspection", "aca", "inspector"})
    AMEND_AUTH_TYPES = frozenset({"aca", "supervisor", "records_controller"})
    CERTIFYING_AUTH_TYPES = SIGN_AUTH_TYPES | INSPECT_AUTH_TYPES | AMEND_AUTH_TYPES | frozenset({"aircraft_release"})

    def __init__(self, db: Session) -> None:
        self.db = db
        self.org = OrganizationService(db)
        self.personnel = PersonnelRepository(db)

    def load(self, session: dict[str, Any], organization_id: str) -> EligibilityContext:
        username = str(session.get("operator") or "").strip()
        if not username:
            raise EligibilityDenied("Authentication required")
        user = self.org.repo.get_user_by_username(username)
        if user is None:
            raise EligibilityDenied("Personnel identity not found")
        if (user.status or "").strip().lower() != "active":
            raise EligibilityDenied("Personnel account is not active")
        membership = self.org.membership_for_workspace(
            username, organization_id, str(session.get("site_id") or "") or None
        )
        if membership is None:
            raise EligibilityDenied("Active organization membership is required")
        employee = self.personnel.get_by_username(organization_id, username)
        auths: list[PersonnelAuthorization] = []
        if employee is not None:
            auths = self.personnel.list_authorizations(organization_id, employee.id)
        display = ""
        emp_no = ""
        if employee is not None:
            display = employee.full_name or ""
            emp_no = employee.employee_number or ""
        if not display:
            display = user.display_name or f"{user.first_name} {user.last_name}".strip() or username
        if not emp_no:
            emp_no = user.employee_number or ""
        return EligibilityContext(
            username=username,
            organization_id=organization_id,
            user_id=user.id,
            personnel=employee,
            authorizations=auths,
            display_name=display,
            employee_number=emp_no,
            role=str(session.get("role") or ""),
        )

    def require_active_personnel(self, ctx: EligibilityContext) -> PersonnelEmployee:
        employee = ctx.personnel
        if employee is None:
            raise EligibilityDenied(
                "Active personnel record is required for this controlled action"
            )
        if employee.organization_id != ctx.organization_id:
            raise EligibilityDenied("Personnel record is not in this organization")
        if (employee.status or "").strip().lower() != "active":
            raise EligibilityDenied("Personnel status is not active")
        return employee

    def require_authenticated_signer(
        self,
        session: dict[str, Any],
        organization_id: str,
        *,
        supplied_employee_id: str | None = None,
    ) -> PersonnelEmployee:
        """Bind certifying identity to the authenticated session's personnel record.

        Administrative role is not certifying authority. A caller may repeat their
        own personnel id; they may not name another person.
        """
        session_org = str(session.get("organization_id") or "").strip()
        if session_org and session_org != organization_id:
            raise EligibilityDenied(CERTIFICATION_IDENTITY_MISMATCH)
        ctx = self.load(session, organization_id)
        employee = self.require_active_personnel(ctx)
        linked = (employee.user_username or "").strip().lower()
        actor = ctx.username.strip().lower()
        if not linked or linked != actor:
            raise EligibilityDenied(CERTIFICATION_IDENTITY_MISMATCH)
        supplied = str(supplied_employee_id or "").strip()
        if supplied and supplied != employee.id:
            raise EligibilityDenied(CERTIFICATION_IDENTITY_MISMATCH)
        return employee

    def require_facility_access(self, ctx: EligibilityContext, facility_id: str | None) -> None:
        raw = str(facility_id or "").strip()
        if not raw:
            return
        target = resolve_org_site_id(self.db, ctx.organization_id, raw)
        if not target:
            raise EligibilityDenied("No access to the applicable facility")
        operational = [
            row
            for row in self.org.operational_memberships(ctx.username)
            if row.organization_id == ctx.organization_id
        ]
        if not operational:
            raise EligibilityDenied("Organization membership is required")
        for membership in operational:
            if membership.site_id is None or membership.site_id == "" or membership.site_id == target:
                return
        user = self.org.repo.get_user_by_username(ctx.username)
        primary = resolve_org_site_id(
            self.db, ctx.organization_id, user.primary_facility_id if user is not None else None
        )
        if user is not None and primary == target:
            return
        raise EligibilityDenied("No access to the applicable facility")

    def current_authorization(
        self,
        ctx: EligibilityContext,
        allowed_types: frozenset[str],
        *,
        facility_id: str | None = None,
    ) -> PersonnelAuthorization:
        now = _utcnow()
        raw_facility = str(facility_id or "").strip()
        target_site = resolve_org_site_id(self.db, ctx.organization_id, raw_facility) if raw_facility else None
        if raw_facility and not target_site:
            raise EligibilityDenied(
                "A current authorization is required for this controlled action"
            )
        matches = []
        for auth in ctx.authorizations:
            if (auth.auth_type or "").strip().lower() not in allowed_types:
                continue
            if not authorization_is_current(auth, now=now):
                continue
            auth_facility = getattr(auth, "facility_id", None)
            if auth_facility:
                auth_site = resolve_org_site_id(self.db, ctx.organization_id, auth_facility)
                if target_site and auth_site and auth_site != target_site:
                    continue
            aircraft_model_id = getattr(auth, "aircraft_model_id", None)
            if aircraft_model_id and facility_id is None:
                pass
            matches.append(auth)
        if not matches:
            raise EligibilityDenied(
                "A current authorization is required for this controlled action"
            )
        return matches[0]

    def snapshot(
        self,
        ctx: EligibilityContext,
        auth: PersonnelAuthorization | None,
        *,
        role: str,
    ) -> EligibilitySnapshot:
        employee = ctx.personnel
        return EligibilitySnapshot(
            username=ctx.username,
            organization_id=ctx.organization_id,
            user_id=ctx.user_id,
            personnel_id=employee.id if employee is not None else None,
            employee_number=ctx.employee_number,
            display_name=ctx.display_name,
            personnel_status=(employee.status if employee is not None else "missing"),
            role=role,
            authorization_type=(auth.auth_type if auth is not None else ""),
            authorization_scope=(auth.scope if auth is not None else ""),
            authorization_status=(auth.status if auth is not None else ""),
            authorization_effective=auth.issued_at if auth is not None else None,
            authorization_expires=auth.expires_at if auth is not None else None,
        )

    def require_technician_signoff(
        self,
        session: dict[str, Any],
        *,
        organization_id: str,
        facility_id: str | None,
        role_snapshot: str,
    ) -> EligibilitySnapshot:
        ctx = self.load(session, organization_id)
        self.require_authenticated_signer(session, organization_id)
        self.require_facility_access(ctx, facility_id)
        auth = self.current_authorization(ctx, self.SIGN_AUTH_TYPES, facility_id=facility_id)
        return self.snapshot(ctx, auth, role=role_snapshot or "technician")

    def require_inspector_decision(
        self,
        session: dict[str, Any],
        *,
        organization_id: str,
        facility_id: str | None,
        role_snapshot: str,
        technician_username: str,
        assigned_user: str | None,
        independence_required: bool,
    ) -> EligibilitySnapshot:
        ctx = self.load(session, organization_id)
        self.require_authenticated_signer(session, organization_id)
        self.require_facility_access(ctx, facility_id)
        auth = self.current_authorization(ctx, self.INSPECT_AUTH_TYPES, facility_id=facility_id)
        if independence_required:
            blocked = {n.strip() for n in (technician_username, assigned_user or "") if n and n.strip()}
            if ctx.username in blocked:
                raise EligibilityDenied(
                    "Independent inspection is required; the technician who performed or signed "
                    "this work cannot inspect it",
                    status_code=409,
                )
        return self.snapshot(ctx, auth, role=role_snapshot or "inspector")

    def require_record_amend(
        self,
        session: dict[str, Any],
        *,
        organization_id: str,
        facility_id: str | None,
        role_snapshot: str,
    ) -> EligibilitySnapshot:
        ctx = self.load(session, organization_id)
        self.require_authenticated_signer(session, organization_id)
        self.require_facility_access(ctx, facility_id)
        auth = self.current_authorization(ctx, self.AMEND_AUTH_TYPES, facility_id=facility_id)
        return self.snapshot(ctx, auth, role=role_snapshot or "records")
