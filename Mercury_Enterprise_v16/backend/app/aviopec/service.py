"""AVIOPEC foundation service — organizations, facilities, users, aircraft, events."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..fleet.schemas import AircraftCreate
from ..fleet.service import FleetService
from ..org.models import Membership
from ..org.schemas import MembershipCreate, OrganizationCreate, SiteCreate, UserCreate
from ..org.service import OrganizationService
from ..security.authorization import parse_role
from ..security.operators import operator_store
from . import models as event_types
from .authorization import effective_aviopec_permissions, resolve_tenant_org_id
from .events import AviopecEventRecorder
from .models import AviopecEvent
from .repository import AviopecEventRepository
from .schemas import (
    ORGANIZATION_TYPES,
    AircraftCreateIn,
    AircraftOut,
    AircraftPatchIn,
    EventOut,
    FacilityCreateIn,
    FacilityOut,
    OrganizationCreateIn,
    OrganizationOut,
    PermissionsOut,
    UserCreateIn,
    UserOut,
)

_SLUG = re.compile(r"[^a-z0-9]+")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _slug(value: str, *, prefix: str, max_len: int = 80) -> str:
    body = _SLUG.sub("-", (value or "").strip().lower()).strip("-")
    token = body or uuid.uuid4().hex[:12]
    raw = f"{prefix}{token}"
    return raw[:max_len]


def _float(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


class AviopecService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.org = OrganizationService(db)
        self.fleet = FleetService(db)
        self.events = AviopecEventRecorder(db)
        self.event_repo = AviopecEventRepository(db)

    def _commit(self, *, conflict: str) -> None:
        try:
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            raise HTTPException(status_code=409, detail=conflict) from exc

    def _actor_site(self, session: dict[str, Any], facility_id: str | None = None) -> str:
        return (facility_id or str(session.get("site_id") or "")).strip()

    def _record(
        self,
        session: dict[str, Any],
        *,
        organization_id: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        facility_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AviopecEvent:
        return self.events.record(
            organization_id=organization_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_username=str(session.get("operator") or ""),
            actor_role=str(session.get("role") or ""),
            facility_id=facility_id,
            metadata=metadata,
            site_id=self._actor_site(session, facility_id),
        )

    def organization_out(self, row) -> OrganizationOut:
        name = row.name or ""
        return OrganizationOut(
            organization_id=row.id,
            company_id=row.company_id,
            name=name,
            code=row.code,
            legal_name=(getattr(row, "legal_name", None) or name),
            display_name=(getattr(row, "display_name", None) or name),
            organization_type=(getattr(row, "organization_type", None) or "other"),
            country=getattr(row, "country", None) or "",
            status=row.status,
            default_timezone=getattr(row, "default_timezone", None) or "UTC",
            independent_inspection_required=str(getattr(row, "independent_inspection_required", "true")).lower()
            in {"1", "true", "yes", "on"},
        )

    def facility_out(self, row) -> FacilityOut:
        return FacilityOut(
            facility_id=row.id,
            organization_id=row.organization_id,
            name=row.name,
            code=row.code,
            airport_code=getattr(row, "airport_code", None) or row.code,
            city=getattr(row, "city", None) or "",
            country=getattr(row, "country", None) or "",
            timezone=row.timezone,
            status=row.status,
        )

    def user_out(self, user, *, organization_id: str, membership_role: str) -> UserOut:
        return UserOut(
            id=user.id,
            username=user.username,
            organization_id=organization_id,
            membership_role=membership_role,
            first_name=getattr(user, "first_name", None) or "",
            last_name=getattr(user, "last_name", None) or "",
            display_name=user.display_name or "",
            email=user.email or "",
            employee_number=getattr(user, "employee_number", None) or "",
            job_title=getattr(user, "job_title", None) or "",
            primary_facility_id=getattr(user, "primary_facility_id", None),
            status=user.status,
        )

    def aircraft_out(self, row, current_mark: str | None = None) -> AircraftOut:
        fleet_out = self.fleet.aircraft_out(row, current_mark=current_mark)
        return AircraftOut(
            id=row.id,
            organization_id=row.organization_id,
            facility_id=row.home_base_site_id,
            model_id=row.model_id,
            serial_number=row.serial_number,
            manufacturer_serial=row.manufacturer_serial or "",
            current_registration=fleet_out.current_registration,
            current_location=getattr(row, "current_location", None) or "",
            total_time=_float(getattr(row, "total_time", 0)),
            total_cycles=int(getattr(row, "total_cycles", 0) or 0),
            status_code=row.status_code,
            status=row.status,
            notes=row.notes or "",
        )

    def event_out(self, row: AviopecEvent) -> EventOut:
        try:
            meta = json.loads(row.metadata_json or "{}")
        except json.JSONDecodeError:
            meta = {"raw": row.metadata_json}
        if not isinstance(meta, dict):
            meta = {"value": meta}
        return EventOut(
            id=row.id,
            organization_id=row.organization_id,
            facility_id=row.facility_id,
            actor_user_id=row.actor_user_id,
            actor_username=row.actor_username,
            event_type=row.event_type,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            occurred_at=row.occurred_at,
            metadata=meta,
            source=row.source,
        )

    def list_organizations(self, session: dict[str, Any]) -> list[OrganizationOut]:
        rows = self.org.organizations_for_session(str(session["operator"]), str(session["role"]))
        # organizations_for_session returns org schema; re-load for AVIOPEC fields
        out: list[OrganizationOut] = []
        for item in rows:
            row = self.org.repo.get_organization(item.organization_id)
            if row is not None:
                out.append(self.organization_out(row))
        return out

    def get_organization(self, session: dict[str, Any], organization_id: str) -> OrganizationOut:
        org_id = resolve_tenant_org_id(self.org, session, organization_id, as_404=True)
        row = self.org.repo.get_organization(org_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Organization not found")
        return self.organization_out(row)

    def create_organization(self, session: dict[str, Any], payload: OrganizationCreateIn) -> OrganizationOut:
        org_type = (payload.organization_type or "other").strip().lower()
        if org_type not in ORGANIZATION_TYPES:
            raise HTTPException(status_code=400, detail="Invalid organization_type")
        company_id = (payload.company_id or "").strip()
        if not company_id:
            companies = self.org.repo.list_companies(limit=1)
            if not companies:
                raise HTTPException(status_code=400, detail="No company exists to attach the organization")
            company_id = companies[0].id
        org_id = (payload.organization_id or "").strip() or _slug(payload.code, prefix="org-")
        name = payload.name.strip()
        created = self.org.create_organization(
            OrganizationCreate(
                company_id=company_id,
                organization_id=org_id,
                name=name,
                code=payload.code,
                legal_name=payload.legal_name or name,
                display_name=payload.display_name or name,
                organization_type=org_type,
                country=payload.country or "",
            )
        )
        row = self.org.repo.get_organization(created.organization_id)
        if row is None:
            raise HTTPException(status_code=500, detail="Organization create failed")
        row.legal_name = (payload.legal_name or name).strip()
        row.display_name = (payload.display_name or name).strip()
        row.organization_type = org_type
        row.country = (payload.country or "").strip()
        row.updated_at = _utcnow()
        self._record(
            session,
            organization_id=row.id,
            event_type=event_types.EVENT_ORGANIZATION_CREATED,
            entity_type="organization",
            entity_id=row.id,
            metadata={"code": row.code, "organization_type": row.organization_type},
        )
        self._commit(conflict="Organization already exists")
        self.db.refresh(row)
        try:
            self.org.create_membership(
                MembershipCreate(
                    username=str(session["operator"]),
                    organization_id=row.id,
                    role="Operator",
                    status="ACTIVE",
                )
            )
        except HTTPException:
            pass
        return self.organization_out(row)

    def list_facilities(self, session: dict[str, Any], organization_id: str | None) -> list[FacilityOut]:
        org_id = resolve_tenant_org_id(self.org, session, organization_id)
        rows = self.org.repo.list_sites(organization_id=org_id, active_only=True)
        return [self.facility_out(row) for row in rows]

    def get_facility(self, session: dict[str, Any], facility_id: str) -> FacilityOut:
        row = self.org.repo.get_site(facility_id)
        if row is None or row.status != "active":
            raise HTTPException(status_code=404, detail="Facility not found")
        if row.organization_id != str(session.get("organization_id") or ""):
            raise HTTPException(status_code=404, detail="Facility not found")
        return self.facility_out(row)

    def create_facility(self, session: dict[str, Any], payload: FacilityCreateIn) -> FacilityOut:
        org_id = resolve_tenant_org_id(self.org, session, payload.organization_id, allow_admin_create=True)
        facility_id = (payload.facility_id or "").strip() or _slug(payload.code, prefix="fac-")
        created = self.org.create_site(
            SiteCreate(
                organization_id=org_id,
                site_id=facility_id,
                name=payload.name,
                code=payload.code,
                timezone=payload.timezone or "UTC",
                airport_code=(payload.airport_code or payload.code),
                city=payload.city or "",
                country=payload.country or "",
            )
        )
        row = self.org.repo.get_site(created.site_id)
        if row is None:
            raise HTTPException(status_code=500, detail="Facility create failed")
        airport = (payload.airport_code or payload.code).strip().upper()
        row.airport_code = airport
        row.city = (payload.city or "").strip()
        row.country = (payload.country or "").strip()
        row.updated_at = _utcnow()
        self._record(
            session,
            organization_id=org_id,
            event_type=event_types.EVENT_FACILITY_CREATED,
            entity_type="facility",
            entity_id=row.id,
            facility_id=row.id,
            metadata={"code": row.code, "airport_code": row.airport_code},
        )
        self._commit(conflict="Facility code already exists in organization")
        self.db.refresh(row)
        return self.facility_out(row)

    def list_users(self, session: dict[str, Any], organization_id: str | None) -> list[UserOut]:
        org_id = resolve_tenant_org_id(self.org, session, organization_id)
        memberships = self.org.repo.list_memberships(
            organization_id=org_id, active_only=True, with_user=True
        )
        seen: set[str] = set()
        out: list[UserOut] = []
        for membership in memberships:
            user = membership.user
            if user is None or user.id in seen or user.status != "active":
                continue
            seen.add(user.id)
            out.append(self.user_out(user, organization_id=org_id, membership_role=membership.role))
        return out

    def get_user(self, session: dict[str, Any], user_id: str) -> UserOut:
        org_id = resolve_tenant_org_id(self.org, session, None)
        user = self.org.repo.get_user(user_id)
        if user is None or user.status != "active":
            raise HTTPException(status_code=404, detail="User not found")
        memberships = self.org.repo.list_memberships(
            organization_id=org_id, user_id=user.id, active_only=True
        )
        if not memberships:
            raise HTTPException(status_code=404, detail="User not found")
        return self.user_out(user, organization_id=org_id, membership_role=memberships[0].role)

    def create_user(self, session: dict[str, Any], payload: UserCreateIn) -> UserOut:
        org_id = resolve_tenant_org_id(self.org, session, payload.organization_id, allow_admin_create=True)
        role = parse_role(payload.membership_role).value
        if role not in {"Operator", "Reviewer", "Viewer"}:
            raise HTTPException(
                status_code=400,
                detail="Membership role must be Operator, Reviewer, or Viewer",
            )
        facility_id = payload.primary_facility_id
        if facility_id:
            self.org.assert_site_in_org(organization_id=org_id, site_id=facility_id)
        first = (payload.first_name or "").strip()
        last = (payload.last_name or "").strip()
        display = (payload.display_name or f"{first} {last}".strip() or payload.username).strip()
        created = self.org.create_user(
            UserCreate(
                username=payload.username,
                password=payload.password,
                display_name=display,
                email=payload.email,
                first_name=first,
                last_name=last,
                employee_number=payload.employee_number,
                job_title=payload.job_title,
                primary_facility_id=facility_id,
            )
        )
        user = self.org.repo.get_user_by_username(created.username)
        if user is None:
            raise HTTPException(status_code=500, detail="User create failed")
        user.first_name = first
        user.last_name = last
        user.employee_number = (payload.employee_number or "").strip()
        user.job_title = (payload.job_title or "").strip()
        user.primary_facility_id = facility_id
        user.updated_at = _utcnow()
        site_id = facility_id or str(session.get("site_id") or "") or None
        if site_id:
            try:
                self.org.assert_site_in_org(organization_id=org_id, site_id=site_id)
            except HTTPException:
                site_id = None
        membership = Membership(
            user_id=user.id,
            organization_id=org_id,
            site_id=site_id,
            role=role,
            status="active",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.org.repo.add_membership(membership)
        self.org.repo.flush()
        try:
            operator_store.register_role(user.username, "Viewer")
        except ValueError as exc:
            raise HTTPException(status_code=500, detail="User directory sync failed") from exc
        self._record(
            session,
            organization_id=org_id,
            event_type=event_types.EVENT_USER_CREATED,
            entity_type="user",
            entity_id=user.id,
            facility_id=site_id,
            metadata={"username": user.username, "membership_role": role},
        )
        self._record(
            session,
            organization_id=org_id,
            event_type=event_types.EVENT_USER_MEMBERSHIP_GRANTED,
            entity_type="membership",
            entity_id=membership.id,
            facility_id=site_id,
            metadata={"username": user.username, "role": role},
        )
        self._commit(conflict="User or membership already exists")
        self.db.refresh(user)
        return self.user_out(user, organization_id=org_id, membership_role=role)

    def list_aircraft(self, session: dict[str, Any], organization_id: str | None) -> list[AircraftOut]:
        org_id = resolve_tenant_org_id(self.org, session, organization_id)
        rows = self.fleet.repo.list_aircraft(organization_id=org_id, with_registrations=True)
        out: list[AircraftOut] = []
        for row in rows:
            current = next(
                (r for r in row.registrations if r.is_current == "true" and r.status == "active"),
                None,
            )
            out.append(self.aircraft_out(row, current.registration_mark if current else None))
        return out

    def get_aircraft(self, session: dict[str, Any], aircraft_id: str) -> AircraftOut:
        row = self.fleet.repo.get_aircraft(aircraft_id, with_registrations=True)
        if row is None or row.status != "active":
            raise HTTPException(status_code=404, detail="Aircraft not found")
        if row.organization_id != str(session.get("organization_id") or ""):
            raise HTTPException(status_code=404, detail="Aircraft not found")
        current = next(
            (r for r in row.registrations if r.is_current == "true" and r.status == "active"),
            None,
        )
        return self.aircraft_out(row, current.registration_mark if current else None)

    def create_aircraft(self, session: dict[str, Any], payload: AircraftCreateIn) -> AircraftOut:
        org_id = resolve_tenant_org_id(self.org, session, payload.organization_id)
        home = payload.facility_id or payload.home_base_site_id
        created = self.fleet.create_aircraft(
            AircraftCreate(
                model_id=payload.model_id,
                serial_number=payload.serial_number,
                manufacturer_serial=payload.manufacturer_serial,
                year_built=payload.year_built,
                fleet_id=payload.fleet_id,
                operator_id=payload.operator_id,
                status_code=payload.status_code,
                home_base_site_id=home,
                registration_mark=payload.registration_mark,
                registration_country=payload.registration_country,
                notes=payload.notes,
                organization_id=org_id,
                current_location=payload.current_location,
                total_time=payload.total_time,
                total_cycles=payload.total_cycles,
            ),
            username=str(session["operator"]),
            session_role=str(session["role"]),
            session_org_id=org_id,
        )
        row = self.fleet.repo.get_aircraft(created.id)
        if row is None:
            raise HTTPException(status_code=500, detail="Aircraft create failed")
        self._record(
            session,
            organization_id=row.organization_id,
            event_type=event_types.EVENT_AIRCRAFT_CREATED,
            entity_type="aircraft",
            entity_id=row.id,
            facility_id=row.home_base_site_id,
            metadata={
                "serial_number": row.serial_number,
                "registration": created.current_registration,
            },
        )
        self._commit(conflict="Aircraft event conflict")
        return self.aircraft_out(row, created.current_registration)

    def update_aircraft(
        self, session: dict[str, Any], aircraft_id: str, payload: AircraftPatchIn
    ) -> AircraftOut:
        row = self.fleet.repo.get_aircraft(aircraft_id, with_registrations=True)
        if row is None or row.status != "active":
            raise HTTPException(status_code=404, detail="Aircraft not found")
        if row.organization_id != str(session.get("organization_id") or ""):
            raise HTTPException(status_code=404, detail="Aircraft not found")
        before = {
            "current_location": getattr(row, "current_location", "") or "",
            "total_time": _float(getattr(row, "total_time", 0)),
            "total_cycles": int(getattr(row, "total_cycles", 0) or 0),
            "status_code": row.status_code,
            "facility_id": row.home_base_site_id,
        }
        if payload.current_location is not None:
            row.current_location = payload.current_location.strip()
        if payload.total_time is not None:
            row.total_time = payload.total_time
        if payload.total_cycles is not None:
            row.total_cycles = payload.total_cycles
        if payload.notes is not None:
            row.notes = payload.notes
        if payload.facility_id is not None:
            if payload.facility_id:
                self.org.assert_site_in_org(
                    organization_id=row.organization_id, site_id=payload.facility_id
                )
            row.home_base_site_id = payload.facility_id or None
        if payload.status_code is not None:
            if self.fleet.repo.get_status(payload.status_code) is None:
                raise HTTPException(status_code=400, detail="Invalid aircraft status_code")
            row.status_code = payload.status_code
        row.updated_at = _utcnow()
        self._record(
            session,
            organization_id=row.organization_id,
            event_type=event_types.EVENT_AIRCRAFT_UPDATED,
            entity_type="aircraft",
            entity_id=row.id,
            facility_id=row.home_base_site_id,
            metadata={"before": before},
        )
        self._commit(conflict="Unable to update aircraft")
        self.db.refresh(row)
        current = next(
            (r for r in (row.registrations or []) if r.is_current == "true" and r.status == "active"),
            None,
        )
        return self.aircraft_out(row, current.registration_mark if current else None)

    def list_events(
        self,
        session: dict[str, Any],
        *,
        organization_id: str | None = None,
        event_type: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[EventOut]:
        org_id = resolve_tenant_org_id(self.org, session, organization_id)
        rows = self.event_repo.list_for_org(
            organization_id=org_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            limit=limit,
            offset=offset,
        )
        return [self.event_out(row) for row in rows]

    def session_permissions(self, db: Session, session: dict[str, Any]) -> PermissionsOut:
        return PermissionsOut(
            role=str(session.get("role") or ""),
            organization_id=str(session.get("organization_id") or ""),
            permissions=effective_aviopec_permissions(db, session),
        )
