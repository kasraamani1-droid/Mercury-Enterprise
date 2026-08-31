"""Idempotent AVIOPEC demo tenant: org, YUL facility, users, CL35 / C-GAVP."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..core.config import settings
from ..fleet.models import Aircraft, AircraftFamily, AircraftModel, AircraftStatus, Fleet, FleetOperator, Manufacturer, Registration
from ..fleet.repository import FleetRepository
from ..org.models import Membership, Organization, OrgSite, OrgUser
from ..org.repository import OrgRepository
from ..personnel.models import PersonnelAuthorization, PersonnelEmployee, PersonnelQualification
from ..personnel.repository import PersonnelRepository
from ..security.authorization import Role
from ..security.operators import hash_password, operator_store
from .constants import (
    ALT_AIRCRAFT_ID,
    ALT_ORG_ID,
    ALT_REGISTRATION,
    ALT_SITE_ID,
    DEMO_AIRCRAFT_ID,
    DEMO_ORG_ID,
    DEMO_REGISTRATION,
    DEMO_SITE_ID,
    DUAL_USERNAME,
)
from .models import AviopecNumberingRule, AviopecProfile
from .numbering import NumberingService
from ..org.membership import MEMBERSHIP_STATUS_ACTIVE, MEMBERSHIP_TYPE_EMPLOYEE, WORKSPACE_KIND_ORGANIZATION


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed_aviopec(db: Session) -> None:
    org_repo = OrgRepository(db)
    fleet = FleetRepository(db)
    personnel = PersonnelRepository(db)
    now = _utcnow()
    password_hash = hash_password(settings.auth_password)

    companies = org_repo.list_companies()
    if not companies:
        return
    company = companies[0]

    org = org_repo.get_organization(DEMO_ORG_ID)
    if org is None:
        org = Organization(
            id=DEMO_ORG_ID,
            company_id=company.id,
            name="AVIOPEC Demo Aviation",
            code="AVIOPEC",
            status="active",
            legal_name="AVIOPEC Demo Aviation Inc.",
            display_name="AVIOPEC Demo Aviation",
            organization_type="Business Aviation Operator",
            country="CA",
            created_at=now,
            updated_at=now,
        )
        try:
            org.legal_name = "AVIOPEC Demo Aviation Inc."
            org.display_name = "AVIOPEC Demo Aviation"
            org.organization_type = "Business Aviation Operator"
            org.country = "CA"
        except Exception:
            pass
        org_repo.add_organization(org)
        db.flush()
    if hasattr(org, "independent_inspection_required"):
        current = str(getattr(org, "independent_inspection_required", "") or "").strip()
        if current == "":
            org.independent_inspection_required = "true"
    if (getattr(org, "organization_type", None) or "") == "Business Aviation Operator":
        org.organization_type = "business_aviation"

    site = org_repo.get_site(DEMO_SITE_ID)
    if site is None:
        site = OrgSite(
            id=DEMO_SITE_ID,
            organization_id=DEMO_ORG_ID,
            name="YUL Maintenance Centre",
            code="YUL",
            timezone="America/Toronto",
            status="active",
            created_at=now,
            updated_at=now,
        )
        org_repo.add_site(site)
        db.flush()
    for attr, value in (("airport_code", "YUL"), ("city", "Montréal"), ("country", "CA")):
        if hasattr(site, attr) and not getattr(site, attr, ""):
            setattr(site, attr, value)

    annex = org_repo.get_site("site-aviopec-yul-annex")
    if annex is None:
        annex = OrgSite(
            id="site-aviopec-yul-annex",
            organization_id=DEMO_ORG_ID,
            name="YUL Line Annex",
            code="YUL-ANX",
            timezone="America/Toronto",
            status="active",
            created_at=now,
            updated_at=now,
        )
        org_repo.add_site(annex)
        db.flush()
    if hasattr(annex, "airport_code") and not getattr(annex, "airport_code", ""):
        annex.airport_code = "YUL"

    numbering = NumberingService(db)
    numbering.ensure_rule(DEMO_ORG_ID, prefix="AVP")

    _ensure_statuses(fleet, now)
    _ensure_cl35(fleet, now)
    _ensure_aircraft(fleet, now)
    users = _ensure_users(org_repo, password_hash, now)
    _ensure_profiles(db, users, now)
    _ensure_personnel(personnel, now)
    _link_profiles_to_personnel(db)
    _ensure_alt_workspace(db, org_repo, fleet, personnel, users, password_hash, now)
    db.commit()
    operator_store.hydrate_from_db(db)


def _ensure_statuses(fleet: FleetRepository, now: datetime) -> None:
    extras = (
        ("in_maintenance", "In Maintenance", False, 22, "Unscheduled or scheduled maintenance in progress"),
        ("awaiting_parts", "Awaiting Parts", False, 24, "Work blocked on material"),
        ("awaiting_engineering", "Awaiting Engineering", False, 26, "Waiting engineering disposition"),
        ("awaiting_inspection", "Awaiting Inspection", False, 28, "Work submitted to quality"),
        ("aog", "AOG", False, 5, "Aircraft on ground"),
        ("released", "Released", True, 12, "Released to service"),
        ("out_of_service", "Out of Service", False, 60, "Not available for operations"),
        ("available", "Available", True, 8, "Available for operations"),
    )
    for code, name, operational, order, description in extras:
        if fleet.get_status(code) is None:
            fleet.add_status(
                AircraftStatus(
                    code=code,
                    name=name,
                    description=description,
                    is_operational="true" if operational else "false",
                    sort_order=order,
                    status="active",
                    created_at=now,
                    updated_at=now,
                )
            )


def _ensure_cl35(fleet: FleetRepository, now: datetime) -> None:
    bombardier = fleet.get_manufacturer("mfr-bombardier") or fleet.get_manufacturer_by_code("BBD")
    if bombardier is None:
        bombardier = Manufacturer(
            id="mfr-bombardier",
            name="Bombardier",
            code="BBD",
            country="CA",
            created_at=now,
            updated_at=now,
        )
        fleet.add_manufacturer(bombardier)
        fleet.db.flush()
    family = fleet.get_family("family-cl3500") if hasattr(fleet, "get_family") else None
    if family is None:
        family = AircraftFamily(
            id="family-cl3500",
            manufacturer_id=bombardier.id,
            name="Challenger 3500",
            code="CL35",
            description="Synthetic demo family — not OEM data",
            created_at=now,
            updated_at=now,
        )
        fleet.add_family(family)
        fleet.db.flush()
    if fleet.get_model("model-cl3500") is None:
        fleet.add_model(
            AircraftModel(
                id="model-cl3500",
                manufacturer_id=bombardier.id,
                family_id="family-cl3500",
                name="Challenger 3500",
                code="CL35",
                icao_type="CL35",
                category="fixed_wing",
                engine_count=2,
                max_seats=10,
                created_at=now,
                updated_at=now,
            )
        )
        fleet.db.flush()


def _ensure_aircraft(fleet: FleetRepository, now: datetime) -> None:
    if fleet.get_aircraft(DEMO_AIRCRAFT_ID) is not None:
        return
    operator = fleet.db.get(FleetOperator, "op-aviopec-demo")
    if operator is None:
        operator = FleetOperator(
            id="op-aviopec-demo",
            organization_id=DEMO_ORG_ID,
            name="AVIOPEC Demo Aviation",
            code="AVP",
            icao_code="AVP",
            country="CA",
            created_at=now,
            updated_at=now,
        )
        fleet.add_operator(operator)
        fleet.db.flush()
    fl = fleet.db.get(Fleet, "fleet-aviopec-biz")
    if fl is None:
        fl = Fleet(
            id="fleet-aviopec-biz",
            organization_id=DEMO_ORG_ID,
            operator_id=operator.id,
            name="AVIOPEC Demo Fleet",
            code="AVP-F",
            base_site_id=DEMO_SITE_ID,
            created_at=now,
            updated_at=now,
        )
        fleet.add_fleet(fl)
        fleet.db.flush()
    ac = Aircraft(
        id=DEMO_AIRCRAFT_ID,
        organization_id=DEMO_ORG_ID,
        model_id="model-cl3500",
        fleet_id=fl.id,
        operator_id=operator.id,
        status_code="available" if fleet.get_status("available") else "active",
        serial_number="20999",
        manufacturer_serial="20999",
        year_built=2024,
        home_base_site_id=DEMO_SITE_ID,
        notes="Synthetic AVIOPEC Alpha demo airframe. Not a real MSN assignment.",
        created_at=now,
        updated_at=now,
    )
    if hasattr(ac, "current_location"):
        ac.current_location = "YUL"
    fleet.add_aircraft(ac)
    fleet.db.flush()
    fleet.add_registration(
        Registration(
            organization_id=DEMO_ORG_ID,
            aircraft_id=ac.id,
            registration_mark=DEMO_REGISTRATION,
            country="CA",
            is_current="true",
            effective_from=now,
            created_at=now,
            updated_at=now,
        )
    )


def _ensure_users(org_repo: OrgRepository, password_hash: str, now: datetime) -> dict[str, OrgUser]:
    specs = (
        ("aviopec-admin", Role.ADMINISTRATOR.value, "Alex Admin", "admin@aviopec.example"),
        ("aviopec-supervisor", Role.OPERATOR.value, "Sam Supervisor", "supervisor@aviopec.example"),
        ("aviopec-tech", Role.OPERATOR.value, "Taylor Technician", "tech@aviopec.example"),
        ("aviopec-inspector", Role.REVIEWER.value, "Ivan Inspector", "inspector@aviopec.example"),
        ("aviopec-viewer", Role.VIEWER.value, "Riley ReadOnly", "viewer@aviopec.example"),
        (DUAL_USERNAME, Role.OPERATOR.value, "Drew Dual", "dual@aviopec.example"),
    )
    users: dict[str, OrgUser] = {}
    for username, role, display, email in specs:
        user = org_repo.get_user_by_username(username)
        if user is None:
            user = OrgUser(
                username=username,
                display_name=display,
                email=email,
                password_hash=password_hash,
                platform_role=role,
                status="active",
                created_at=now,
                updated_at=now,
            )
            org_repo.add_user(user)
            org_repo.flush()
        else:
            if not user.platform_role:
                user.platform_role = role
            if not user.password_hash:
                user.password_hash = password_hash
        membership_role = role if role in {Role.OPERATOR.value, Role.REVIEWER.value, Role.VIEWER.value} else Role.OPERATOR.value
        existing = org_repo.list_memberships(username=username, active_only=True)
        if not any(m.organization_id == DEMO_ORG_ID for m in existing):
            org_repo.add_membership(
                Membership(
                    user_id=user.id,
                    organization_id=DEMO_ORG_ID,
                    site_id=DEMO_SITE_ID,
                    role=membership_role,
                    status=MEMBERSHIP_STATUS_ACTIVE,
                    membership_type=MEMBERSHIP_TYPE_EMPLOYEE,
                    workspace_kind=WORKSPACE_KIND_ORGANIZATION,
                    created_at=now,
                    updated_at=now,
                    notes="AVIOPEC Alpha demo membership",
                )
            )
        users[username] = user
    return users


def _ensure_profiles(db: Session, users: dict[str, OrgUser], now: datetime) -> None:
    specs = (
        ("aviopec-admin", "administrator", "Alex", "Admin", "E-AVP-0001", "Director of Maintenance"),
        ("aviopec-supervisor", "supervisor", "Sam", "Supervisor", "E-AVP-0002", "Maintenance Supervisor"),
        ("aviopec-tech", "technician", "Taylor", "Technician", "E-AVP-0003", "Aircraft Maintenance Engineer"),
        ("aviopec-inspector", "inspector", "Ivan", "Inspector", "E-AVP-0004", "Quality Inspector"),
        ("aviopec-viewer", "readonly", "Riley", "ReadOnly", "E-AVP-0005", "Customer Representative"),
        (DUAL_USERNAME, "technician", "Drew", "Dual", "E-AVP-0006", "Contract Technician"),
    )
    for username, role, first, last, emp, title in specs:
        user = users.get(username)
        if user is None:
            continue
        existing = db.get(AviopecProfile, f"prof-{username}")
        if existing is not None:
            continue
        from sqlalchemy import select
        from .models import AviopecProfile as Profile

        found = db.scalar(
            select(Profile).where(Profile.organization_id == DEMO_ORG_ID, Profile.username == username)
        )
        if found is not None:
            continue
        db.add(
            Profile(
                id=f"prof-{username}",
                organization_id=DEMO_ORG_ID,
                user_id=user.id,
                username=username,
                first_name=first,
                last_name=last,
                email=user.email,
                employee_number=emp,
                primary_facility_id=DEMO_SITE_ID,
                aviopec_role=role,
                job_title=title,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )


def _ensure_personnel(personnel: PersonnelRepository, now: datetime) -> None:
    rows = (
        ("pers-avp-admin", "E-AVP-0001", "Alex Admin", "aviopec-admin", "Director of Maintenance"),
        ("pers-avp-sup", "E-AVP-0002", "Sam Supervisor", "aviopec-supervisor", "Maintenance Supervisor"),
        ("pers-avp-tech", "E-AVP-0003", "Taylor Technician", "aviopec-tech", "Aircraft Maintenance Engineer"),
        ("pers-avp-insp", "E-AVP-0004", "Ivan Inspector", "aviopec-inspector", "Quality Inspector"),
        ("pers-avp-viewer", "E-AVP-0005", "Riley ReadOnly", "aviopec-viewer", "Customer Representative"),
        ("pers-avp-dual", "E-AVP-0006", "Drew Dual", DUAL_USERNAME, "Contract Technician"),
    )
    for emp_id, number, name, username, title in rows:
        if personnel.get_employee(emp_id) or personnel.get_by_org_number(DEMO_ORG_ID, number):
            continue
        personnel.add_employee(
            PersonnelEmployee(
                id=emp_id,
                organization_id=DEMO_ORG_ID,
                employee_number=number,
                full_name=name,
                position_title=title,
                email=f"{username}@aviopec.example",
                status="active",
                user_username=username,
                created_at=now,
                updated_at=now,
            )
        )
        personnel.flush()
        if username == "aviopec-tech":
            personnel.add_qualification(
                PersonnelQualification(
                    employee_id=emp_id,
                    qualification_type="ame_license",
                    code="AME-M2",
                    description="Synthetic AME qualification for AVIOPEC demo",
                    authority="Demo Authority",
                    status="active",
                    created_at=now,
                )
            )
            personnel.add_authorization(
                PersonnelAuthorization(
                    employee_id=emp_id,
                    auth_type="stamp",
                    scope="line_maintenance",
                    status="active",
                    created_at=now,
                )
            )
        if username == "aviopec-inspector":
            personnel.add_authorization(
                PersonnelAuthorization(
                    employee_id=emp_id,
                    auth_type="independent_inspection",
                    scope="quality_inspection",
                    status="active",
                    created_at=now,
                )
            )
    _ensure_demo_authorizations(personnel, now)


def _ensure_demo_authorizations(personnel: PersonnelRepository, now: datetime) -> None:
    specs = (
        ("pers-avp-tech", "stamp", "line_maintenance"),
        ("pers-avp-insp", "independent_inspection", "quality_inspection"),
        ("pers-avp-sup", "supervisor", "technical_records"),
    )
    for emp_id, auth_type, scope in specs:
        employee = personnel.get_employee(emp_id)
        if employee is None:
            continue
        existing = personnel.list_authorizations(employee.organization_id, employee.id)
        if any((getattr(auth, "auth_type", "") or "").strip().lower() == auth_type for auth in existing):
            continue
        personnel.add_authorization(
            PersonnelAuthorization(
                employee_id=employee.id,
                auth_type=auth_type,
                scope=scope,
                status="active",
                created_at=now,
            )
        )


def _link_profiles_to_personnel(db: Session) -> None:
    from sqlalchemy import select

    from .models import AviopecProfile

    mapping = {
        "aviopec-admin": "pers-avp-admin",
        "aviopec-supervisor": "pers-avp-sup",
        "aviopec-tech": "pers-avp-tech",
        "aviopec-inspector": "pers-avp-insp",
        "aviopec-viewer": "pers-avp-viewer",
        DUAL_USERNAME: "pers-avp-dual",
    }
    for username, emp_id in mapping.items():
        profile = db.scalar(
            select(AviopecProfile).where(
                AviopecProfile.organization_id == DEMO_ORG_ID,
                AviopecProfile.username == username,
            )
        )
        if profile is not None and not profile.personnel_employee_id:
            profile.personnel_employee_id = emp_id


def _ensure_alt_workspace(
    db: Session,
    org_repo: OrgRepository,
    fleet: FleetRepository,
    personnel: PersonnelRepository,
    users: dict[str, OrgUser],
    password_hash: str,
    now: datetime,
) -> None:
    companies = org_repo.list_companies()
    if not companies:
        return
    company = companies[0]
    org = org_repo.get_organization(ALT_ORG_ID)
    if org is None:
        org = Organization(
            id=ALT_ORG_ID,
            company_id=company.id,
            name="AVIOPEC Alternate Aviation",
            code="AVIALT",
            status="active",
            legal_name="AVIOPEC Alternate Aviation Inc.",
            display_name="AVIOPEC Alternate Aviation",
            organization_type="business_aviation",
            country="CA",
            created_at=now,
            updated_at=now,
        )
        org_repo.add_organization(org)
        db.flush()
    if hasattr(org, "independent_inspection_required"):
        current = str(getattr(org, "independent_inspection_required", "") or "").strip()
        if current == "":
            org.independent_inspection_required = "true"

    site = org_repo.get_site(ALT_SITE_ID)
    if site is None:
        site = OrgSite(
            id=ALT_SITE_ID,
            organization_id=ALT_ORG_ID,
            name="YYZ Maintenance Centre",
            code="YYZ",
            timezone="America/Toronto",
            status="active",
            created_at=now,
            updated_at=now,
        )
        org_repo.add_site(site)
        db.flush()
    if hasattr(site, "airport_code") and not getattr(site, "airport_code", ""):
        site.airport_code = "YYZ"

    numbering = NumberingService(db)
    numbering.ensure_rule(ALT_ORG_ID, prefix="AVA")

    if fleet.get_aircraft(ALT_AIRCRAFT_ID) is None:
        operator = fleet.db.get(FleetOperator, "op-aviopec-alt")
        if operator is None:
            operator = FleetOperator(
                id="op-aviopec-alt",
                organization_id=ALT_ORG_ID,
                name="AVIOPEC Alternate Aviation",
                code="AVA",
                icao_code="AVA",
                country="CA",
                created_at=now,
                updated_at=now,
            )
            fleet.add_operator(operator)
            fleet.db.flush()
        fl = fleet.db.get(Fleet, "fleet-aviopec-alt")
        if fl is None:
            fl = Fleet(
                id="fleet-aviopec-alt",
                organization_id=ALT_ORG_ID,
                operator_id=operator.id,
                name="AVIOPEC Alternate Fleet",
                code="AVA-F",
                base_site_id=ALT_SITE_ID,
                created_at=now,
                updated_at=now,
            )
            fleet.add_fleet(fl)
            fleet.db.flush()
        ac = Aircraft(
            id=ALT_AIRCRAFT_ID,
            organization_id=ALT_ORG_ID,
            model_id="model-cl3500",
            fleet_id=fl.id,
            operator_id=operator.id,
            status_code="available" if fleet.get_status("available") else "active",
            serial_number="21001",
            manufacturer_serial="21001",
            year_built=2023,
            home_base_site_id=ALT_SITE_ID,
            notes="Synthetic AVIOPEC alternate demo airframe.",
            created_at=now,
            updated_at=now,
        )
        if hasattr(ac, "current_location"):
            ac.current_location = "YYZ"
        fleet.add_aircraft(ac)
        fleet.db.flush()
        fleet.add_registration(
            Registration(
                organization_id=ALT_ORG_ID,
                aircraft_id=ac.id,
                registration_mark=ALT_REGISTRATION,
                country="CA",
                is_current="true",
                effective_from=now,
                created_at=now,
                updated_at=now,
            )
        )

    dual = users.get(DUAL_USERNAME) or org_repo.get_user_by_username(DUAL_USERNAME)
    if dual is None:
        return
    existing = org_repo.list_memberships(username=DUAL_USERNAME, active_only=True)
    if not any(m.organization_id == ALT_ORG_ID for m in existing):
        org_repo.add_membership(
            Membership(
                user_id=dual.id,
                organization_id=ALT_ORG_ID,
                site_id=ALT_SITE_ID,
                role=Role.OPERATOR.value,
                status=MEMBERSHIP_STATUS_ACTIVE,
                membership_type="CONTRACTOR",
                workspace_kind=WORKSPACE_KIND_ORGANIZATION,
                created_at=now,
                updated_at=now,
                notes="AVIOPEC dual-org contractor membership",
            )
        )

    from sqlalchemy import select

    found = db.scalar(
        select(AviopecProfile).where(AviopecProfile.organization_id == ALT_ORG_ID, AviopecProfile.username == DUAL_USERNAME)
    )
    if found is None:
        db.add(
            AviopecProfile(
                id="prof-aviopec-dual-alt",
                organization_id=ALT_ORG_ID,
                user_id=dual.id,
                username=DUAL_USERNAME,
                first_name="Drew",
                last_name="Dual",
                email=dual.email,
                employee_number="E-AVA-0006",
                primary_facility_id=ALT_SITE_ID,
                aviopec_role="readonly",
                job_title="Contract Technician",
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

    if personnel.get_employee("pers-avp-dual-alt") is None and personnel.get_by_org_number(ALT_ORG_ID, "E-AVA-0006") is None:
        personnel.add_employee(
            PersonnelEmployee(
                id="pers-avp-dual-alt",
                organization_id=ALT_ORG_ID,
                employee_number="E-AVA-0006",
                full_name="Drew Dual",
                position_title="Contract Technician",
                email="dual@aviopec.example",
                status="active",
                user_username=DUAL_USERNAME,
                created_at=now,
                updated_at=now,
            )
        )

