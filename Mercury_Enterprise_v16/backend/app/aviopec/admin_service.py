"""AVIOPEC administration — numbering, inspection policy, personnel, roles, audit."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..findings.constants import ROLE_PERMISSIONS
from ..findings.events import EventRecorder
from ..findings.models import AviopecInspectionPolicy, AviopecNumberingRule
from ..findings.numbering import NumberingService, _truthy
from ..findings.repository import FindingsRepository
from ..org.service import OrganizationService
from ..org.workspace import deny_foreign_workspace, require_active_workspace
from ..personnel.models import PersonnelAuthorization
from ..personnel.repository import PersonnelRepository
from .eligibility import PersonnelEligibility, authorization_is_current
from .facility_scope import resolve_org_site_id
from .schemas import (
    ORGANIZATION_TYPES,
    AuthorizationIn,
    AuthorizationOut,
    AuthorizationPatchIn,
    FacilityOut,
    FacilityPatchIn,
    InspectionPolicyOut,
    InspectionPolicyPatchIn,
    NumberingPreviewIn,
    NumberingPreviewOut,
    NumberingRuleOut,
    NumberingRulePatchIn,
    OrganizationOut,
    OrganizationPatchIn,
    PersonnelAdminOut,
    PersonnelStatusPatchIn,
    RoleCatalogOut,
)
from .service import AviopecService

PERSONNEL_STATUSES = frozenset({"active", "inactive", "suspended"})
FACILITY_STATUSES = frozenset({"active", "inactive"})
ORG_STATUSES = frozenset({"active", "inactive"})
AUTH_TYPES = PersonnelEligibility.CERTIFYING_AUTH_TYPES
AUTH_TYPE_ALIASES = {
    "MAINTENANCE_SIGNOFF": "maintenance_signoff",
    "INSPECTOR": "inspector",
    "SUPERVISOR": "supervisor",
    "AIRCRAFT_RELEASE": "aircraft_release",
    "STAMP": "stamp",
    "ACA": "aca",
    "INDEPENDENT_INSPECTION": "independent_inspection",
    "RECORDS_CONTROLLER": "records_controller",
}
ROLE_LABELS = {
    "administrator": "Administrator",
    "manager": "Manager",
    "supervisor": "Supervisor",
    "technician": "Technician / AME",
    "inspector": "Inspector",
    "engineer": "Engineer",
    "planner": "Planner",
    "readonly": "Read-Only / Customer",
}
ROLE_SESSION = {
    "administrator": "Administrator",
    "manager": "Operator",
    "supervisor": "Operator",
    "technician": "Operator",
    "inspector": "Reviewer",
    "engineer": "Operator",
    "planner": "Operator",
    "readonly": "Viewer",
}
PERMISSION_GROUPS = {
    "Aircraft": ("aircraft.create", "aircraft.view", "aircraft.edit"),
    "Findings": (
        "finding.create",
        "finding.view",
        "finding.read",
        "finding.edit",
        "finding.assign",
        "finding.close",
        "finding.reopen",
    ),
    "Work": ("work.create", "work.edit", "work.perform", "work.complete", "work.sign", "reference.add", "attachment.add"),
    "Inspection": ("inspection.view", "inspection.read", "inspection.accept", "inspection.reject"),
    "Technical Records": ("technical_record.view", "technical_record.export", "technical_record.amend"),
    "Administration": (
        "organization.manage",
        "facility.manage",
        "user.manage",
        "user.create",
        "authorization.grant",
    ),
    "Audit": ("audit.view", "timeline.view"),
}

ADMIN_AUDIT_TYPES = frozenset(
    {
        "ORGANIZATION_CREATED",
        "ORGANIZATION_UPDATED",
        "FACILITY_CREATED",
        "FACILITY_UPDATED",
        "USER_CREATED",
        "USER_MEMBERSHIP_GRANTED",
        "NUMBERING_RULE_CHANGED",
        "INSPECTION_POLICY_CHANGED",
        "AUTHORIZATION_GRANTED",
        "AUTHORIZATION_UPDATED",
        "FINDING_REOPENED",
        "RECORD_AMENDED",
        "FINDING_RECLOSED",
        "TECHNICAL_RECORD_REVISION_CREATED",
        "USER_PERMISSION_CHANGED",
    }
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _bool_flag(value: object) -> bool:
    return _truthy(value)


class AviopecAdminService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.overlay = AviopecService(db)
        self.org = OrganizationService(db)
        self.numbers = NumberingService(db)
        self.findings = FindingsRepository(db)
        self.personnel = PersonnelRepository(db)
        self.events = EventRecorder(db)

    def _org_id(self, session: dict[str, Any], organization_id: str | None = None) -> str:
        """AVIOPEC admin is scoped to the selected session organization.

        Platform Administrator must not read another tenant by passing
        ``organization_id``; switch auth context first. Cross-tenant ids 404.
        """
        session_org = str(session.get("organization_id") or "").strip()
        if not session_org:
            raise HTTPException(status_code=400, detail="organization_id required")
        requested = (organization_id or session_org).strip()
        if requested != session_org:
            raise HTTPException(status_code=404, detail="Not found")
        row = self.org.repo.get_organization(session_org)
        if row is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        return session_org

    def _commit(self, *, conflict: str) -> None:
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=409, detail=conflict) from exc

    def organization_out(self, row) -> OrganizationOut:
        return self.overlay.organization_out(row)

    def get_organization_settings(self, session: dict[str, Any], organization_id: str | None) -> OrganizationOut:
        org_id = self._org_id(session, organization_id)
        row = self.org.repo.get_organization(org_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        return self.organization_out(row)

    def update_organization(
        self, session: dict[str, Any], organization_id: str | None, payload: OrganizationPatchIn
    ) -> OrganizationOut:
        org_id = self._org_id(session, organization_id)
        row = self.org.repo.get_organization(org_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        before = self.organization_out(row).model_dump()
        if payload.legal_name is not None:
            row.legal_name = payload.legal_name.strip()
        if payload.display_name is not None:
            row.display_name = payload.display_name.strip()
            if row.display_name:
                row.name = row.display_name
        if payload.organization_type is not None:
            org_type = payload.organization_type.strip().lower()
            if org_type not in ORGANIZATION_TYPES:
                raise HTTPException(status_code=400, detail="Invalid organization_type")
            row.organization_type = org_type
        if payload.country is not None:
            row.country = payload.country.strip()
        if payload.status is not None:
            status = payload.status.strip().lower()
            if status not in ORG_STATUSES:
                raise HTTPException(status_code=400, detail="Invalid organization status")
            row.status = status
        if payload.default_timezone is not None:
            tz = payload.default_timezone.strip() or "UTC"
            row.default_timezone = tz[:64]
        row.updated_at = _utcnow()
        after = self.organization_out(row).model_dump()
        self.events.emit(
            session=session,
            event_type="ORGANIZATION_UPDATED",
            entity_type="organization",
            entity_id=row.id,
            summary=f"Organization settings updated ({row.display_name or row.name})",
            before=before,
            after=after,
            metadata={"reason": payload.change_reason},
        )
        self._commit(conflict="Organization update conflicted")
        self.db.refresh(row)
        return self.organization_out(row)

    def list_facilities(self, session: dict[str, Any], organization_id: str | None) -> list[FacilityOut]:
        org_id = self._org_id(session, organization_id)
        rows = self.org.repo.list_sites(organization_id=org_id, active_only=False)
        return [self.overlay.facility_out(row) for row in rows]

    def get_facility(self, session: dict[str, Any], facility_id: str) -> FacilityOut:
        row = self.org.repo.get_site(facility_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Facility not found")
        self.org.assert_resource_visible(
            username=str(session["operator"]),
            session_role=str(session["role"]),
            organization_id=row.organization_id,
            session_org_id=str(session.get("organization_id") or ""),
        )
        return self.overlay.facility_out(row)

    def update_facility(self, session: dict[str, Any], facility_id: str, payload: FacilityPatchIn) -> FacilityOut:
        row = self.org.repo.get_site(facility_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Facility not found")
        self.org.assert_resource_visible(
            username=str(session["operator"]),
            session_role=str(session["role"]),
            organization_id=row.organization_id,
            session_org_id=str(session.get("organization_id") or ""),
        )
        before = self.overlay.facility_out(row).model_dump()
        if payload.name is not None:
            row.name = payload.name.strip()
        if payload.airport_code is not None:
            row.airport_code = payload.airport_code.strip().upper()
        if payload.city is not None:
            row.city = payload.city.strip()
        if payload.country is not None:
            row.country = payload.country.strip()
        if payload.timezone is not None:
            row.timezone = (payload.timezone.strip() or "UTC")[:64]
        if payload.status is not None:
            status = payload.status.strip().lower()
            if status not in FACILITY_STATUSES:
                raise HTTPException(status_code=400, detail="Invalid facility status")
            if status == "inactive":
                # Historical findings remain; the facility is withdrawn from new work.
                row.status = "inactive"
            else:
                row.status = status
        row.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type="FACILITY_UPDATED",
            entity_type="facility",
            entity_id=row.id,
            summary=f"Facility updated ({row.name})",
            before=before,
            after=self.overlay.facility_out(row).model_dump(),
            metadata={"reason": payload.change_reason},
        )
        self._commit(conflict="Facility update conflicted")
        self.db.refresh(row)
        return self.overlay.facility_out(row)

    def _authorization_summary(self, auths: list[PersonnelAuthorization]) -> tuple[str, datetime | None]:
        current = [a for a in auths if authorization_is_current(a)]
        if current:
            expiries = [a.expires_at for a in current if a.expires_at is not None]
            return "active", min(expiries) if expiries else None
        if not auths:
            return "none", None
        return "inactive", None

    def list_personnel(self, session: dict[str, Any], organization_id: str | None) -> list[PersonnelAdminOut]:
        org_id = self._org_id(session, organization_id)
        profiles = self.findings.list_profiles(org_id)
        sites = {s.id: s.name for s in self.org.repo.list_sites(organization_id=org_id, active_only=False)}
        out: list[PersonnelAdminOut] = []
        for profile in profiles:
            employee = None
            if profile.personnel_employee_id:
                employee = self.personnel.get_employee(profile.personnel_employee_id)
            if employee is None:
                employee = self.personnel.get_by_username(org_id, profile.username)
            auths = self.personnel.list_authorizations(employee.id) if employee is not None else []
            auth_status, expiry = self._authorization_summary(auths)
            facility_id = profile.primary_facility_id
            out.append(
                PersonnelAdminOut(
                    username=profile.username,
                    display_name=(f"{profile.first_name} {profile.last_name}".strip() or profile.username),
                    employee_number=profile.employee_number or (employee.employee_number if employee else ""),
                    email=profile.email or "",
                    facility_id=facility_id,
                    facility_name=sites.get(facility_id or "", ""),
                    job_title=profile.job_title or "",
                    aviopec_role=profile.aviopec_role,
                    status=(profile.status or "active").lower(),
                    personnel_status=(employee.status if employee is not None else profile.status or "active"),
                    authorization_status=auth_status,
                    authorization_expiry=expiry,
                    user_id=profile.user_id,
                    personnel_id=employee.id if employee is not None else None,
                )
            )
        return out

    def update_personnel_status(
        self, session: dict[str, Any], username: str, payload: PersonnelStatusPatchIn
    ) -> PersonnelAdminOut:
        org_id = self._org_id(session, None)
        status = (payload.status or "").strip().lower()
        if status not in PERSONNEL_STATUSES:
            raise HTTPException(status_code=400, detail="Status must be active, inactive, or suspended")
        profile = self.findings.get_profile(org_id, username)
        if profile is None:
            raise HTTPException(status_code=404, detail="Personnel not found")
        if username == str(session.get("operator") or "") and status != "active":
            raise HTTPException(status_code=409, detail="You cannot deactivate your own personnel record")
        employee = self.personnel.get_by_username(org_id, username)
        before = {"status": profile.status, "personnel_status": employee.status if employee else ""}
        profile.status = status
        profile.updated_at = _utcnow()
        if employee is not None:
            employee.status = status
            employee.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type="USER_PERMISSION_CHANGED",
            entity_type="personnel",
            entity_id=profile.id,
            summary=f"Personnel {username} set to {status}",
            before=before,
            after={"status": status},
            metadata={"reason": payload.change_reason},
        )
        self._commit(conflict="Personnel status update conflicted")
        return self.get_personnel(session, username)

    def get_personnel(self, session: dict[str, Any], username: str) -> PersonnelAdminOut:
        rows = [r for r in self.list_personnel(session, None) if r.username == username]
        if not rows:
            raise HTTPException(status_code=404, detail="Personnel not found")
        return rows[0]

    def role_catalog(self) -> list[RoleCatalogOut]:
        catalog: list[RoleCatalogOut] = []
        for role, perms in ROLE_PERMISSIONS.items():
            grouped: dict[str, list[str]] = {}
            for group, names in PERMISSION_GROUPS.items():
                hits = [n for n in names if n in perms]
                if hits:
                    grouped[group] = hits
            catalog.append(
                RoleCatalogOut(
                    role=role,
                    label=ROLE_LABELS.get(role, role),
                    session_role=ROLE_SESSION.get(role, "Operator"),
                    permissions=sorted(perms),
                    groups=grouped,
                    editable=False,
                )
            )
        return catalog

    def numbering_out(self, rule: AviopecNumberingRule) -> NumberingRuleOut:
        preview = self.numbers.preview(rule, type_code="CL35", sequence=1284)
        return NumberingRuleOut(
            organization_id=rule.organization_id,
            entity_type=rule.entity_type,
            prefix=rule.prefix,
            pattern=rule.pattern,
            sequence=int(rule.sequence or 0),
            sequence_length=int(rule.sequence_length or 6),
            include_facility=_bool_flag(getattr(rule, "include_facility", False)),
            include_year=_bool_flag(getattr(rule, "include_year", True)),
            include_type=_bool_flag(getattr(rule, "include_type", True)),
            separator=getattr(rule, "separator", None) or "-",
            type_token_mode=getattr(rule, "type_token_mode", None) or "model",
            facility_token=rule.facility_token or "",
            active=_bool_flag(getattr(rule, "active", "true")),
            preview=preview,
            updated_at=rule.updated_at,
        )

    def get_numbering(self, session: dict[str, Any], organization_id: str | None) -> NumberingRuleOut:
        org_id = self._org_id(session, organization_id)
        rule = self.numbers.ensure_rule(org_id)
        self._commit(conflict="Numbering rule create conflicted")
        self.db.refresh(rule)
        return self.numbering_out(rule)

    def update_numbering(
        self, session: dict[str, Any], organization_id: str | None, payload: NumberingRulePatchIn
    ) -> NumberingRuleOut:
        org_id = self._org_id(session, organization_id)
        rule = self.numbers.ensure_rule(org_id, prefix=payload.prefix or "AVP")
        before = self.numbering_out(rule).model_dump()
        previous_sequence = int(rule.sequence or 0)
        self.numbers.apply_admin_update(
            rule,
            prefix=payload.prefix,
            sequence_length=payload.sequence_length,
            include_facility=payload.include_facility,
            include_year=payload.include_year,
            include_type=payload.include_type,
            separator=payload.separator,
            type_token_mode=payload.type_token_mode,
            facility_token=payload.facility_token,
            active=payload.active,
        )
        if int(rule.sequence or 0) != previous_sequence:
            rule.sequence = previous_sequence
        self.events.emit(
            session=session,
            event_type="NUMBERING_RULE_CHANGED",
            entity_type="numbering_rule",
            entity_id=rule.id,
            summary="Finding numbering rule updated",
            before=before,
            after=self.numbering_out(rule).model_dump(),
            metadata={"reason": payload.change_reason, "sequence_unchanged": previous_sequence},
        )
        self._commit(conflict="Numbering rule update conflicted")
        self.db.refresh(rule)
        return self.numbering_out(rule)

    def preview_numbering(self, session: dict[str, Any], payload: NumberingPreviewIn) -> NumberingPreviewOut:
        org_id = self._org_id(session, None)
        rule = AviopecNumberingRule(
            organization_id=org_id,
            prefix=payload.prefix,
            sequence_length=payload.sequence_length,
            include_facility="true" if payload.include_facility else "false",
            include_year="true" if payload.include_year else "false",
            include_type="true" if payload.include_type else "false",
            separator=payload.separator,
            facility_token=payload.facility_token,
            type_token_mode="model" if payload.include_type else "none",
            pattern="",
            sequence=int(payload.sequence or 1284),
        )
        rule.pattern = self.numbers.compose_pattern(rule)
        stored = self.findings.get_numbering(org_id, "finding")
        stored_seq = int(stored.sequence) if stored is not None else 0
        preview = self.numbers.preview(
            rule,
            type_code=payload.type_token,
            year=payload.year,
            sequence=payload.sequence,
            facility_token=payload.facility_token,
        )
        after = self.findings.get_numbering(org_id, "finding")
        after_seq = int(after.sequence) if after is not None else 0
        if after_seq != stored_seq:
            raise HTTPException(status_code=500, detail="Preview must not consume a sequence number")
        return NumberingPreviewOut(preview=preview, consumes_sequence=False)

    def get_inspection_policy(self, session: dict[str, Any], organization_id: str | None) -> InspectionPolicyOut:
        org_id = self._org_id(session, organization_id)
        org = self.org.repo.get_organization(org_id)
        if org is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        policy = self.findings.get_inspection_policy(org_id)
        enabled = _bool_flag(org.independent_inspection_required)
        return InspectionPolicyOut(
            organization_id=org_id,
            policy_code="independent_inspection",
            scope_type=policy.scope_type if policy else "organization",
            scope_value=policy.scope_value if policy else "",
            independent_inspection_required=enabled,
            enabled=enabled,
            notes=policy.notes if policy else (
                "When enabled, the technician who performed or signed applicable work cannot inspect it."
            ),
            updated_by=policy.updated_by if policy else "",
            updated_at=policy.updated_at if policy else None,
        )

    def update_inspection_policy(
        self, session: dict[str, Any], organization_id: str | None, payload: InspectionPolicyPatchIn
    ) -> InspectionPolicyOut:
        org_id = self._org_id(session, organization_id)
        org = self.org.repo.get_organization(org_id)
        if org is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        if (payload.scope_type or "organization").strip().lower() != "organization":
            raise HTTPException(
                status_code=400,
                detail="Alpha inspection policy is organization-scoped; other scopes are reserved",
            )
        previous = _bool_flag(org.independent_inspection_required)
        enabled = bool(payload.independent_inspection_required)
        org.independent_inspection_required = "true" if enabled else "false"
        org.updated_at = _utcnow()
        policy = self.findings.get_inspection_policy(org_id)
        if policy is None:
            policy = AviopecInspectionPolicy(
                organization_id=org_id,
                policy_code="independent_inspection",
                scope_type="organization",
                scope_value="",
                enabled="true" if enabled else "false",
                notes=payload.notes or "",
                updated_by=str(session.get("operator") or ""),
            )
            self.findings.add(policy)
        else:
            policy.enabled = "true" if enabled else "false"
            policy.notes = payload.notes or policy.notes
            policy.updated_by = str(session.get("operator") or "")
            policy.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type="INSPECTION_POLICY_CHANGED",
            entity_type="inspection_policy",
            entity_id=org_id,
            summary="Independent inspection policy updated",
            before={"independent_inspection_required": previous},
            after={"independent_inspection_required": enabled},
            metadata={"reason": payload.change_reason, "actor": session.get("operator")},
        )
        self._commit(conflict="Inspection policy update conflicted")
        return self.get_inspection_policy(session, org_id)

    def _normalize_auth_type(self, value: str) -> str:
        raw = (value or "").strip()
        mapped = AUTH_TYPE_ALIASES.get(raw.upper(), raw.lower())
        if mapped not in AUTH_TYPES:
            raise HTTPException(status_code=400, detail="Unknown authorization type")
        return mapped

    def _active_org_id(self, session: dict[str, Any]) -> str:
        require_active_workspace(session_org_id=str(session.get("organization_id") or ""))
        return self._org_id(session, None)

    def _resolve_grant_facility(self, org_id: str, facility_id: str | None) -> str | None:
        raw = str(facility_id or "").strip()
        if not raw:
            return None
        resolved = resolve_org_site_id(self.db, org_id, raw)
        site = self.org.repo.get_site(resolved) if resolved else None
        if site is None or site.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Facility not found")
        return site.id

    def _require_actor_facility_access(
        self, session: dict[str, Any], org_id: str, facility_id: str | None
    ) -> None:
        if not facility_id:
            return
        eligibility = PersonnelEligibility(self.db)
        ctx = eligibility.load(session, org_id)
        eligibility.require_facility_access(ctx, facility_id)

    def _require_grant_recipient(
        self, org_id: str, username: str, *, require_active: bool
    ):
        employee = self.personnel.get_by_username(org_id, username)
        if employee is None:
            raise HTTPException(status_code=404, detail="Personnel not found")
        deny_foreign_workspace(
            employee.organization_id,
            session_org_id=org_id,
            not_found="Personnel not found",
        )
        if require_active and (employee.status or "").strip().lower() != "active":
            raise HTTPException(status_code=403, detail="Personnel status is not active")
        return employee

    def _reject_self_certifying_grant(
        self,
        session: dict[str, Any],
        username: str,
        auth_type: str,
        status: str,
    ) -> None:
        actor = str(session.get("operator") or "")
        if (
            actor
            and actor == username
            and (status or "active").strip().lower() == "active"
            and auth_type in PersonnelEligibility.CERTIFYING_AUTH_TYPES
        ):
            raise HTTPException(
                status_code=403,
                detail="Administrators cannot self-grant certifying authority",
            )

    def authorization_out(self, row: PersonnelAuthorization, *, username: str) -> AuthorizationOut:
        return AuthorizationOut(
            id=row.id,
            personnel_id=row.employee_id,
            username=username,
            auth_type=row.auth_type,
            status=row.status,
            issued_at=row.issued_at,
            expires_at=row.expires_at,
            facility_id=getattr(row, "facility_id", None),
            scope=row.scope or "",
            notes=getattr(row, "notes", None) or "",
            granted_by_username=getattr(row, "granted_by_username", None) or "",
            granted_at=row.created_at,
        )

    def list_authorizations(self, session: dict[str, Any], username: str) -> list[AuthorizationOut]:
        org_id = self._org_id(session, None)
        employee = self.personnel.get_by_username(org_id, username)
        if employee is None or employee.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Personnel not found")
        return [self.authorization_out(row, username=username) for row in self.personnel.list_authorizations(employee.id)]

    def create_authorization(
        self, session: dict[str, Any], username: str, payload: AuthorizationIn
    ) -> AuthorizationOut:
        org_id = self._active_org_id(session)
        auth_type = self._normalize_auth_type(payload.auth_type)
        status = (payload.status or "active").strip().lower()
        if status not in {"active", "inactive", "suspended", "expired"}:
            raise HTTPException(status_code=400, detail="Invalid authorization status")
        employee = self._require_grant_recipient(
            org_id, username, require_active=status == "active"
        )
        self._reject_self_certifying_grant(session, username, auth_type, status)
        facility_id = self._resolve_grant_facility(org_id, payload.facility_id)
        self._require_actor_facility_access(session, org_id, facility_id)
        row = PersonnelAuthorization(
            employee_id=employee.id,
            auth_type=auth_type,
            scope=payload.scope or "",
            issued_at=payload.issued_at or _utcnow(),
            expires_at=payload.expires_at,
            status=status,
            notes=payload.notes or "",
            granted_by_username=str(session.get("operator") or ""),
            facility_id=facility_id,
        )
        self.personnel.add_authorization(row)
        self.findings.flush()
        after = self.authorization_out(row, username=username).model_dump(mode="json")
        self.events.emit(
            session=session,
            event_type="AUTHORIZATION_GRANTED",
            entity_type="authorization",
            entity_id=row.id,
            summary=f"{auth_type} authorization granted to {username}",
            after=after,
            metadata={
                "auth_type": auth_type,
                "status": status,
                "subject_username": username,
                "facility_id": facility_id,
                "granted_by": session.get("operator"),
            },
        )
        self._commit(conflict="Authorization create conflicted")
        self.db.refresh(row)
        return self.authorization_out(row, username=username)

    def update_authorization(
        self, session: dict[str, Any], authorization_id: str, payload: AuthorizationPatchIn
    ) -> AuthorizationOut:
        org_id = self._active_org_id(session)
        row = self.personnel.get_authorization(authorization_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Authorization not found")
        employee = self.personnel.get_employee(row.employee_id)
        if employee is None:
            raise HTTPException(status_code=404, detail="Authorization not found")
        deny_foreign_workspace(
            employee.organization_id,
            session_org_id=org_id,
            not_found="Authorization not found",
        )
        before = self.authorization_out(row, username=employee.user_username or "").model_dump(mode="json")
        data = payload.model_dump(exclude_unset=True)
        if "auth_type" in data and data["auth_type"]:
            row.auth_type = self._normalize_auth_type(data["auth_type"])
        if "status" in data and data["status"]:
            status = str(data["status"]).strip().lower()
            if status not in {"active", "inactive", "suspended", "expired"}:
                raise HTTPException(status_code=400, detail="Invalid authorization status")
            row.status = status
        if "issued_at" in data:
            row.issued_at = data["issued_at"] or row.issued_at
        if "expires_at" in data:
            row.expires_at = data["expires_at"]
        if "notes" in data:
            row.notes = data["notes"] or ""
        if "scope" in data:
            row.scope = data["scope"] or ""
        if "facility_id" in data:
            row.facility_id = self._resolve_grant_facility(org_id, data["facility_id"])
        self._require_grant_recipient(
            org_id,
            employee.user_username or "",
            require_active=(row.status or "").strip().lower() == "active",
        )
        self._require_actor_facility_access(session, org_id, row.facility_id)
        self._reject_self_certifying_grant(
            session,
            employee.user_username or "",
            row.auth_type,
            row.status,
        )
        after = self.authorization_out(row, username=employee.user_username or "").model_dump(mode="json")
        self.events.emit(
            session=session,
            event_type="AUTHORIZATION_UPDATED",
            entity_type="authorization",
            entity_id=row.id,
            summary=f"Authorization {row.auth_type} updated for {employee.user_username}",
            before=before,
            after=after,
            metadata={
                "auth_type": row.auth_type,
                "status": row.status,
                "subject_username": employee.user_username,
                "facility_id": row.facility_id,
                "granted_by": session.get("operator"),
            },
        )
        self._commit(conflict="Authorization update conflicted")
        self.db.refresh(row)
        return self.authorization_out(row, username=employee.user_username or "")

    def list_audit(
        self,
        session: dict[str, Any],
        *,
        organization_id: str | None = None,
        event_type: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        actor_username: str | None = None,
        facility_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        org_id = self._org_id(session, organization_id)
        if facility_id:
            site = self.org.repo.get_site(facility_id)
            if site is None or site.organization_id != org_id:
                raise HTTPException(status_code=404, detail="Facility not found")
        rows = self.findings.list_events(
            organization_id=org_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
            newest_first=True,
        )
        out: list[dict[str, Any]] = []
        for row in rows:
            if actor_username and row.actor_username != actor_username:
                continue
            if facility_id and (row.facility_id or "") != facility_id:
                continue
            out.append(
                {
                    "id": row.id,
                    "occurred_at": row.occurred_at,
                    "actor_username": row.actor_username,
                    "event_type": row.event_type,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "facility_id": row.facility_id,
                    "summary": row.summary,
                    "metadata_json": row.metadata_json,
                    "before_state": row.before_state,
                    "after_state": row.after_state,
                    "read_only": True,
                }
            )
        out.sort(key=lambda item: item["occurred_at"] or datetime.min, reverse=True)
        return out
