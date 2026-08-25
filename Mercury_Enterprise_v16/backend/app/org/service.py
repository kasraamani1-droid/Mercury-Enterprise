from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..security.authorization import Role, has_permissions, parse_role
from ..security.api_key import MACHINE_OPERATOR, configured_machine_org_id
from ..security.operators import (
    hash_password,
    operator_store,
    password_needs_rehash,
    validate_operator_name,
    validate_password,
    verify_password,
)
from .membership import (
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUSES,
    MEMBERSHIP_TYPE_EMPLOYEE,
    MEMBERSHIP_TYPES,
    WORKSPACE_KIND_ORGANIZATION,
    WORKSPACE_KINDS,
    canonical_membership_status,
    deny_inactive_membership,
    membership_is_operational,
    pick_operational_membership,
)
from .models import Company, Department, Membership, OrgSite, OrgUser, Organization, Team
from .repository import OrgRepository
from .schemas import (
    CompanyCreate,
    CompanyOut,
    DepartmentCreate,
    DepartmentOut,
    MembershipCreate,
    MembershipOut,
    OrganizationCreate,
    OrganizationOut,
    SiteCreate,
    SiteOut,
    TeamCreate,
    TeamOut,
    UserCreate,
    UserOut,
    OidcBind,
)

logger = logging.getLogger("mercury.org")

# Organization memberships must never grant platform-admin (* / admin.system).
_MEMBERSHIP_ROLES = frozenset(
    {
        Role.OPERATOR.value,
        Role.REVIEWER.value,
        Role.VIEWER.value,
    }
)
_ROLE_RANK = {
    Role.OPERATOR.value: 3,
    Role.REVIEWER.value: 2,
    Role.VIEWER.value: 1,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class OrganizationService:
    def __init__(self, db: Session) -> None:
        self.repo = OrgRepository(db)

    def ensure_seed_data(
        self,
        *,
        default_password_hash: str,
        operator_roles: dict[str, str],
        auth_password: str = "",
    ) -> None:
        """Idempotent seed matching legacy aviation orgs/sites."""
        if self.repo.list_companies():
            self._ensure_users_and_memberships(default_password_hash, operator_roles, auth_password=auth_password)
            return

        company = Company(
            id="company-mercury",
            name="Mercury Aviation Group",
            code="MAG",
            status="active",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_company(company)

        east = Organization(
            id="org-aviation-east",
            company_id=company.id,
            name="Mercury Aviation East",
            code="EAST",
            legal_name="Mercury Aviation East Ltd.",
            display_name="Mercury Aviation East",
            organization_type="airline",
            country="CA",
            status="active",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        west = Organization(
            id="org-aviation-west",
            company_id=company.id,
            name="Mercury Aviation West",
            code="WEST",
            legal_name="Mercury Aviation West Ltd.",
            display_name="Mercury Aviation West",
            organization_type="airline",
            country="CA",
            status="active",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_organization(east)
        self.repo.add_organization(west)

        for site in (
            OrgSite(
                id="site-cyul",
                organization_id=east.id,
                name="CYUL Montréal",
                code="CYUL",
                airport_code="CYUL",
                city="Montréal",
                country="CA",
                timezone="America/Toronto",
                created_at=_utcnow(),
                updated_at=_utcnow(),
            ),
            OrgSite(
                id="site-cyyz",
                organization_id=east.id,
                name="CYYZ Toronto",
                code="CYYZ",
                airport_code="CYYZ",
                city="Toronto",
                country="CA",
                timezone="America/Toronto",
                created_at=_utcnow(),
                updated_at=_utcnow(),
            ),
            OrgSite(
                id="site-cyvr",
                organization_id=west.id,
                name="CYVR Vancouver",
                code="CYVR",
                airport_code="CYVR",
                city="Vancouver",
                country="CA",
                timezone="America/Vancouver",
                created_at=_utcnow(),
                updated_at=_utcnow(),
            ),
        ):
            self.repo.add_site(site)

        ops_east = Department(
            id="dept-ops-east",
            organization_id=east.id,
            site_id="site-cyul",
            name="Operations East",
            code="OPS",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_department(ops_east)
        self.repo.add_team(
            Team(
                id="team-watch-east",
                organization_id=east.id,
                department_id=ops_east.id,
                name="Watch Floor East",
                code="WATCH",
                created_at=_utcnow(),
                updated_at=_utcnow(),
            )
        )
        self.repo.commit()
        self._ensure_users_and_memberships(default_password_hash, operator_roles, auth_password=auth_password)

    def _ensure_users_and_memberships(
        self,
        default_password_hash: str,
        operator_roles: dict[str, str],
        *,
        auth_password: str = "",
    ) -> None:
        orgs = self.repo.list_organizations(active_only=True)
        if not orgs:
            return
        # Prefer stable seeded east org as default for non-admins.
        default_org = next((o for o in orgs if o.id == "org-aviation-east"), orgs[0])
        sites_by_org = {org.id: self.repo.list_sites(organization_id=org.id, active_only=True) for org in orgs}
        default_site_id = sites_by_org.get(default_org.id, [None])[0].id if sites_by_org.get(default_org.id) else None

        pending = False
        for username, role in operator_roles.items():
            user = self.repo.get_user_by_username(username)
            if user is None:
                user = OrgUser(
                    username=username,
                    display_name=username.title(),
                    password_hash=default_password_hash,
                    platform_role=role,
                    status="active",
                    created_at=_utcnow(),
                    updated_at=_utcnow(),
                )
                self.repo.add_user(user)
                self.repo.flush()
                pending = True
            elif not (user.platform_role or "").strip():
                user.platform_role = role
                user.updated_at = _utcnow()
                pending = True
            if (
                user is not None
                and auth_password
                and password_needs_rehash(user.password_hash)
                and verify_password(auth_password, user.password_hash)
            ):
                user.password_hash = default_password_hash
                user.updated_at = _utcnow()
                pending = True

            # Platform administrators are not modeled via membership elevation; seed
            # memberships use Operator/Reviewer/Viewer except we still record admin
            # presence as Viewer-scoped access markers for org listing convenience.
            # Actual platform admin is determined solely from operator_store.
            membership_role = role if role in _MEMBERSHIP_ROLES else Role.VIEWER.value
            if role == Role.ADMINISTRATOR.value:
                targets = orgs
                membership_role = Role.OPERATOR.value  # org-scoped ceiling
            else:
                targets = [default_org]

            existing = self.repo.list_memberships(username=username, active_only=True)
            existing_orgs = {m.organization_id for m in existing}
            for membership in existing:
                if membership.site_id:
                    membership.site_id = None
                    membership.updated_at = _utcnow()
                    pending = True
            for org in targets:
                if org.id in existing_orgs:
                    continue
                self.repo.add_membership(
                    Membership(
                        user_id=user.id,
                        organization_id=org.id,
                        site_id=None,
                        role=membership_role,
                        status=MEMBERSHIP_STATUS_ACTIVE,
                        membership_type=MEMBERSHIP_TYPE_EMPLOYEE,
                        workspace_kind=WORKSPACE_KIND_ORGANIZATION,
                        created_at=_utcnow(),
                        updated_at=_utcnow(),
                    )
                )
                pending = True
        if pending:
            self.repo.commit()

    # --- serialization helpers ---
    @staticmethod
    def company_out(row: Company) -> CompanyOut:
        return CompanyOut(id=row.id, name=row.name, code=row.code, status=row.status, created_at=row.created_at)

    @staticmethod
    def organization_out(row: Organization) -> OrganizationOut:
        return OrganizationOut(
            organization_id=row.id,
            company_id=row.company_id,
            name=row.name,
            code=row.code,
            status=row.status,
            legal_name=getattr(row, "legal_name", "") or "",
            display_name=getattr(row, "display_name", "") or row.name,
            organization_type=getattr(row, "organization_type", None) or "other",
            country=getattr(row, "country", "") or "",
        )

    @staticmethod
    def site_out(row: OrgSite) -> SiteOut:
        return SiteOut(
            site_id=row.id,
            organization_id=row.organization_id,
            name=row.name,
            code=row.code,
            status=row.status,
            timezone=row.timezone,
            airport_code=getattr(row, "airport_code", "") or row.code,
            city=getattr(row, "city", "") or "",
            country=getattr(row, "country", "") or "",
        )

    @staticmethod
    def department_out(row: Department) -> DepartmentOut:
        return DepartmentOut(
            id=row.id,
            organization_id=row.organization_id,
            site_id=row.site_id,
            name=row.name,
            code=row.code,
            status=row.status,
        )

    @staticmethod
    def team_out(row: Team) -> TeamOut:
        return TeamOut(
            id=row.id,
            organization_id=row.organization_id,
            department_id=row.department_id,
            name=row.name,
            code=row.code,
            status=row.status,
        )

    @staticmethod
    def user_out(row: OrgUser) -> UserOut:
        issuer = (row.oidc_issuer or "").strip()
        subject = (row.oidc_subject or "").strip()
        return UserOut(
            id=row.id,
            username=row.username,
            display_name=row.display_name,
            email=row.email,
            status=row.status,
            oidc_issuer=issuer,
            oidc_subject=subject,
            oidc_bound=bool(issuer and subject),
            first_name=getattr(row, "first_name", None) or "",
            last_name=getattr(row, "last_name", None) or "",
            employee_number=getattr(row, "employee_number", None) or "",
            job_title=getattr(row, "job_title", None) or "",
            primary_facility_id=getattr(row, "primary_facility_id", None),
        )

    @staticmethod
    def membership_out(row: Membership, username: str) -> MembershipOut:
        return MembershipOut(
            id=row.id,
            username=username,
            organization_id=row.organization_id,
            role=row.role,
            site_id=row.site_id,
            department_id=row.department_id,
            team_id=row.team_id,
            status=row.status,
            membership_type=getattr(row, "membership_type", None) or MEMBERSHIP_TYPE_EMPLOYEE,
            workspace_kind=getattr(row, "workspace_kind", None) or WORKSPACE_KIND_ORGANIZATION,
            effective_at=getattr(row, "effective_at", None),
            expires_at=getattr(row, "expires_at", None),
            invited_by=getattr(row, "invited_by", None),
            approved_by=getattr(row, "approved_by", None),
        )

    # --- access control ---
    def global_role_for(self, username: str, session_role: str = "") -> str:
        """Platform privilege must come from the login directory, never session elevation."""
        record = operator_store.get(username)
        if record:
            return record["role"]
        return session_role

    def is_platform_admin(self, username: str, session_role: str = "") -> bool:
        return has_permissions(self.global_role_for(username, session_role), ("admin.system",))

    def user_memberships(self, username: str) -> list[Membership]:
        return self.repo.list_memberships(username=username, active_only=True)

    def operational_memberships(self, username: str) -> list[Membership]:
        return [row for row in self.user_memberships(username) if membership_is_operational(row)]

    def membership_for_workspace(
        self,
        username: str,
        organization_id: str,
        site_id: str | None = None,
    ) -> Membership | None:
        return pick_operational_membership(
            self.user_memberships(username),
            organization_id=organization_id,
            site_id=site_id,
        )

    def assert_workspace_activation(
        self,
        *,
        username: str,
        organization_id: str,
        site_id: str | None = None,
    ) -> Membership:
        """Operational membership is required to activate a workspace, including platform admins."""
        org = self.repo.get_organization(organization_id)
        if org is None or org.status != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        rows = list(self.repo.list_memberships(username=username, organization_id=organization_id))
        if not rows:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization access denied")
        chosen = pick_operational_membership(rows, organization_id=organization_id, site_id=None)
        if chosen is not None:
            if site_id:
                self.assert_site_in_org(organization_id=organization_id, site_id=site_id)
            return chosen
        latest = max(rows, key=lambda row: row.updated_at or row.created_at)
        deny_inactive_membership(membership_status=latest.status, expires_at=getattr(latest, "expires_at", None))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Membership is not active")

    def allowed_organization_ids(self, username: str, session_role: str = "") -> set[str] | None:
        """None means all organizations (platform admin)."""
        if self.is_platform_admin(username, session_role):
            return None
        # Machine API-key principal: synthetic single-org membership (no DB row).
        if username == MACHINE_OPERATOR:
            org_id = configured_machine_org_id()
            return {org_id} if org_id else set()
        return {m.organization_id for m in self.user_memberships(username)}

    def assert_org_access(self, *, username: str, session_role: str, organization_id: str) -> None:
        org = self.repo.get_organization(organization_id)
        if org is None or org.status != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        allowed = self.allowed_organization_ids(username, session_role)
        if allowed is None:
            return
        if organization_id not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization access denied")

    def assert_resource_visible(
        self,
        *,
        username: str,
        session_role: str,
        organization_id: str,
        session_org_id: str,
    ) -> None:
        """Get-by-id IDOR guard: active workspace + membership, 404 instead of 403.

        ``session_org_id`` is required. Membership in the resource organization
        is not enough when a different workspace is active.
        """
        from .workspace import deny_foreign_workspace

        deny_foreign_workspace(organization_id, session_org_id=session_org_id)
        try:
            self.assert_org_access(username=username, session_role=session_role, organization_id=organization_id)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_403_FORBIDDEN:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found") from exc
            raise

    def assert_site_in_org(self, *, organization_id: str, site_id: str) -> OrgSite:
        site = self.repo.get_site(site_id)
        if site is None or site.organization_id != organization_id or site.status != "active":
            raise HTTPException(status_code=404, detail="Site not found")
        return site

    def default_context_for_user(self, username: str, login_role: str) -> tuple[str, str]:
        preferred_order = ("org-aviopec-demo", "org-aviation-east", "org-aviation-west")

        def _rank(organization_id: str) -> int:
            try:
                return preferred_order.index(organization_id)
            except ValueError:
                return 99

        memberships = sorted(
            self.operational_memberships(username),
            key=lambda row: (_rank(row.organization_id), row.created_at or _utcnow()),
        )
        for membership in memberships:
            site_id = membership.site_id
            if site_id:
                site = self.repo.get_site(site_id)
                if site is not None and site.organization_id == membership.organization_id and site.status == "active":
                    return membership.organization_id, site.id
            sites = self.repo.list_sites(organization_id=membership.organization_id, active_only=True)
            if sites:
                return membership.organization_id, sites[0].id

        if self.is_platform_admin(username, login_role):
            orgs = self.repo.list_organizations(active_only=True)
            if not orgs:
                raise HTTPException(status_code=500, detail="No organizations configured")
            ranked = sorted(orgs, key=lambda row: _rank(row.id))
            for org in ranked:
                sites = self.repo.list_sites(organization_id=org.id, active_only=True)
                if sites:
                    return org.id, sites[0].id
            raise HTTPException(status_code=500, detail="Organization has no sites")

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No organization membership",
        )

    def organizations_for_session(self, username: str, session_role: str) -> list[OrganizationOut]:
        if username == MACHINE_OPERATOR:
            org_id = configured_machine_org_id()
            rows = [r for r in self.repo.list_organizations(active_only=True) if org_id and r.id == org_id]
            return [self.organization_out(r) for r in rows]
        ids = {m.organization_id for m in self.operational_memberships(username)}
        rows = [r for r in self.repo.list_organizations(active_only=True) if r.id in ids]
        return [self.organization_out(r) for r in rows]

    def sites_for_session(
        self,
        username: str,
        session_role: str,
        organization_id: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[SiteOut]:
        self.assert_org_access(username=username, session_role=session_role, organization_id=organization_id)
        return [
            self.site_out(s)
            for s in self.repo.list_sites(
                organization_id=organization_id, active_only=True, limit=limit, offset=offset
            )
        ]

    def get_organization_out(self, organization_id: str) -> OrganizationOut:
        row = self.repo.get_organization(organization_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        return self.organization_out(row)

    def get_site_out(self, organization_id: str, site_id: str) -> SiteOut:
        site = self.assert_site_in_org(organization_id=organization_id, site_id=site_id)
        return self.site_out(site)

    def _commit_or_conflict(self, *, conflict_detail: str) -> None:
        try:
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            raise HTTPException(status_code=409, detail=conflict_detail) from exc

    # --- mutations ---
    def create_company(self, payload: CompanyCreate) -> CompanyOut:
        code = payload.code.strip().upper()
        if self.repo.get_company_by_code(code):
            raise HTTPException(status_code=409, detail="Company code already exists")
        row = Company(
            name=payload.name.strip(),
            code=code,
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_company(row)
        self._commit_or_conflict(conflict_detail="Company already exists")
        self.repo.refresh(row)
        return self.company_out(row)

    def create_organization(self, payload: OrganizationCreate) -> OrganizationOut:
        if self.repo.get_company(payload.company_id) is None:
            raise HTTPException(status_code=404, detail="Company not found")
        org_id = payload.organization_id.strip()
        if self.repo.get_organization(org_id):
            raise HTTPException(status_code=409, detail="Organization already exists")
        name = payload.name.strip()
        row = Organization(
            id=org_id,
            company_id=payload.company_id,
            name=name,
            code=payload.code.strip().upper(),
            legal_name=(payload.legal_name or name).strip(),
            display_name=(payload.display_name or name).strip(),
            organization_type=(payload.organization_type or "other").strip().lower() or "other",
            country=(payload.country or "").strip(),
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_organization(row)
        self._commit_or_conflict(conflict_detail="Organization already exists")
        self.repo.refresh(row)
        return self.organization_out(row)

    def create_site(self, payload: SiteCreate) -> SiteOut:
        if self.repo.get_organization(payload.organization_id) is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        site_id = payload.site_id.strip()
        if self.repo.get_site(site_id):
            raise HTTPException(status_code=409, detail="Site already exists")
        row = OrgSite(
            id=site_id,
            organization_id=payload.organization_id,
            name=payload.name.strip(),
            code=payload.code.strip().upper(),
            timezone=payload.timezone or "UTC",
            airport_code=(payload.airport_code or payload.code).strip().upper(),
            city=(payload.city or "").strip(),
            country=(payload.country or "").strip(),
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_site(row)
        self._commit_or_conflict(conflict_detail="Site code already exists in organization")
        self.repo.refresh(row)
        return self.site_out(row)

    def create_department(self, payload: DepartmentCreate) -> DepartmentOut:
        if self.repo.get_organization(payload.organization_id) is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        if payload.site_id:
            self.assert_site_in_org(organization_id=payload.organization_id, site_id=payload.site_id)
        row = Department(
            organization_id=payload.organization_id,
            site_id=payload.site_id,
            name=payload.name.strip(),
            code=payload.code.strip().upper(),
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_department(row)
        self._commit_or_conflict(conflict_detail="Department code already exists in organization")
        self.repo.refresh(row)
        return self.department_out(row)

    def create_team(self, payload: TeamCreate) -> TeamOut:
        dept = self.repo.get_department(payload.department_id)
        if dept is None or dept.organization_id != payload.organization_id:
            raise HTTPException(status_code=404, detail="Department not found")
        row = Team(
            organization_id=payload.organization_id,
            department_id=payload.department_id,
            name=payload.name.strip(),
            code=payload.code.strip().upper(),
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_team(row)
        self._commit_or_conflict(conflict_detail="Team code already exists in department")
        self.repo.refresh(row)
        return self.team_out(row)

    def create_user(self, payload: UserCreate) -> UserOut:
        try:
            username = validate_operator_name(payload.username)
            password = validate_password(payload.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if self.repo.get_user_by_username(username):
            raise HTTPException(status_code=409, detail="User already exists")
        issuer, subject = self._optional_oidc_bind(payload.oidc_issuer, payload.oidc_subject)
        if issuer and subject and self.repo.get_user_by_oidc(issuer, subject):
            raise HTTPException(status_code=409, detail="OIDC identity is already bound")
        row = OrgUser(
            username=username,
            display_name=(payload.display_name or username).strip(),
            email=(payload.email or "").strip(),
            first_name=(payload.first_name or "").strip(),
            last_name=(payload.last_name or "").strip(),
            employee_number=(payload.employee_number or "").strip(),
            job_title=(payload.job_title or "").strip(),
            primary_facility_id=payload.primary_facility_id,
            password_hash=hash_password(password),
            platform_role=Role.VIEWER.value,
            oidc_issuer=issuer or None,
            oidc_subject=subject or None,
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_user(row)
        self._commit_or_conflict(conflict_detail="User already exists")
        self.repo.refresh(row)
        return self.user_out(row)

    def bind_oidc(self, username: str, payload: OidcBind) -> UserOut:
        user = self.repo.get_user_by_username(username)
        if user is None or user.status != "active":
            raise HTTPException(status_code=404, detail="User not found")
        issuer, subject = self._required_oidc_bind(payload.oidc_issuer, payload.oidc_subject)
        existing = self.repo.get_user_by_oidc(issuer, subject)
        if existing is not None and existing.id != user.id:
            raise HTTPException(status_code=409, detail="OIDC identity is already bound")
        user.oidc_issuer = issuer
        user.oidc_subject = subject
        user.updated_at = _utcnow()
        self.repo.add_user(user)
        self._commit_or_conflict(conflict_detail="OIDC identity is already bound")
        self.repo.refresh(user)
        return self.user_out(user)

    def _optional_oidc_bind(self, issuer: str, subject: str) -> tuple[str, str]:
        issuer_raw = (issuer or "").strip()
        subject_raw = (subject or "").strip()
        if not issuer_raw and not subject_raw:
            return "", ""
        if not issuer_raw or not subject_raw:
            raise HTTPException(
                status_code=400,
                detail="oidc_issuer and oidc_subject must be set together",
            )
        return self._required_oidc_bind(issuer_raw, subject_raw)

    def _required_oidc_bind(self, issuer: str, subject: str) -> tuple[str, str]:
        issuer_value = (issuer or "").strip().rstrip("/")
        subject_value = (subject or "").strip()
        if not issuer_value.lower().startswith("https://") or "://" not in issuer_value:
            raise HTTPException(status_code=400, detail="oidc_issuer must be an https:// URL")
        if not subject_value:
            raise HTTPException(status_code=400, detail="oidc_subject is required")
        return issuer_value, subject_value

    def create_membership(self, payload: MembershipCreate) -> MembershipOut:
        user = self.repo.get_user_by_username(payload.username)
        if user is None or user.status != "active":
            raise HTTPException(status_code=404, detail="User not found")
        if self.repo.get_organization(payload.organization_id) is None:
            raise HTTPException(status_code=404, detail="Organization not found")

        role = parse_role(payload.role).value
        if role not in _MEMBERSHIP_ROLES:
            raise HTTPException(
                status_code=400,
                detail="Membership role cannot be Administrator; use Operator, Reviewer, or Viewer",
            )

        membership_type = str(payload.membership_type or MEMBERSHIP_TYPE_EMPLOYEE).strip().upper()
        if membership_type not in MEMBERSHIP_TYPES:
            raise HTTPException(status_code=400, detail="Invalid membership_type")
        workspace_kind = str(payload.workspace_kind or WORKSPACE_KIND_ORGANIZATION).strip().upper()
        if workspace_kind not in WORKSPACE_KINDS:
            raise HTTPException(status_code=400, detail="Invalid workspace_kind")
        status_value = canonical_membership_status(payload.status or MEMBERSHIP_STATUS_ACTIVE)
        if status_value not in MEMBERSHIP_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid membership status")

        if payload.site_id:
            self.assert_site_in_org(organization_id=payload.organization_id, site_id=payload.site_id)
        if payload.department_id:
            dept = self.repo.get_department(payload.department_id)
            if dept is None or dept.organization_id != payload.organization_id:
                raise HTTPException(status_code=404, detail="Department not found")
        if payload.team_id:
            team = self.repo.get_team(payload.team_id)
            if team is None or team.organization_id != payload.organization_id:
                raise HTTPException(status_code=404, detail="Team not found")
            if payload.department_id and team.department_id != payload.department_id:
                raise HTTPException(status_code=400, detail="Team does not belong to department")

        if self.repo.find_membership_duplicate(
            user_id=user.id,
            organization_id=payload.organization_id,
            role=role,
            site_id=payload.site_id,
            department_id=payload.department_id,
            team_id=payload.team_id,
        ):
            raise HTTPException(status_code=409, detail="Membership already exists")

        row = Membership(
            user_id=user.id,
            organization_id=payload.organization_id,
            site_id=payload.site_id,
            department_id=payload.department_id,
            team_id=payload.team_id,
            role=role,
            status=status_value,
            membership_type=membership_type,
            workspace_kind=workspace_kind,
            effective_at=payload.effective_at,
            expires_at=payload.expires_at,
            notes=payload.notes or "",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add_membership(row)
        self._commit_or_conflict(conflict_detail="Membership already exists")
        self.repo.refresh(row)
        return self.membership_out(row, user.username)

    def effective_role_for_org(self, username: str, login_role: str, organization_id: str) -> str:
        """Org-scoped role for session; never elevates to platform Administrator."""
        if self.is_platform_admin(username, login_role):
            return self.global_role_for(username, login_role)

        memberships = [
            m
            for m in self.operational_memberships(username)
            if m.organization_id == organization_id
        ]
        if not memberships:
            return login_role if login_role in _MEMBERSHIP_ROLES else Role.VIEWER.value

        best = max(
            (m.role for m in memberships if m.role in _ROLE_RANK),
            key=lambda r: _ROLE_RANK[r],
            default=Role.VIEWER.value,
        )
        return best
