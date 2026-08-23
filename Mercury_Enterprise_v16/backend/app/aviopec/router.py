"""AVIOPEC Alpha REST overlay. Tenant isolation and permissions are server-side."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from . import permissions as P
from .authorization import require_permission
from .schemas import (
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
from .service import AviopecService

router = APIRouter(prefix="/api/v1/aviopec", tags=["aviopec"])


def _session(request: Request) -> dict[str, datetime | str]:
    from ..main import require_session

    return require_session(request)


def _svc(db: Session) -> AviopecService:
    return AviopecService(db)


def require_org_read(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_VIEW, detail="Insufficient permissions")
    return session


def require_org_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.ORGANIZATION_MANAGE)
    return session


def require_facility_read(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_VIEW)
    return session


def require_facility_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.FACILITY_MANAGE)
    return session


def require_user_read(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_VIEW)
    return session


def require_user_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.USER_MANAGE)
    return session


def require_aircraft_view(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_VIEW)
    return session


def require_aircraft_create(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_CREATE)
    return session


def require_aircraft_edit(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AIRCRAFT_EDIT)
    return session


def require_audit_view(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_permission(db, session, P.AUDIT_VIEW)
    return session


@router.get("/permissions", response_model=PermissionsOut)
def get_permissions(
    request: Request,
    db: Session = Depends(get_db),
) -> PermissionsOut:
    session = _session(request)
    return _svc(db).session_permissions(db, session)


@router.get("/organizations", response_model=list[OrganizationOut])
def list_organizations(
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_org_read),
) -> list[OrganizationOut]:
    return _svc(db).list_organizations(session)


@router.get("/organizations/{organization_id}", response_model=OrganizationOut)
def get_organization(
    organization_id: str,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_org_read),
) -> OrganizationOut:
    return _svc(db).get_organization(session, organization_id)


@router.post("/organizations", response_model=OrganizationOut, status_code=201)
def create_organization(
    payload: OrganizationCreateIn,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_org_manage),
) -> OrganizationOut:
    return _svc(db).create_organization(session, payload)


@router.get("/facilities", response_model=list[FacilityOut])
def list_facilities(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_facility_read),
) -> list[FacilityOut]:
    return _svc(db).list_facilities(session, organization_id)


@router.get("/facilities/{facility_id}", response_model=FacilityOut)
def get_facility(
    facility_id: str,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_facility_read),
) -> FacilityOut:
    return _svc(db).get_facility(session, facility_id)


@router.post("/facilities", response_model=FacilityOut, status_code=201)
def create_facility(
    payload: FacilityCreateIn,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_facility_manage),
) -> FacilityOut:
    return _svc(db).create_facility(session, payload)


@router.get("/users", response_model=list[UserOut])
def list_users(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_user_read),
) -> list[UserOut]:
    return _svc(db).list_users(session, organization_id)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(
    user_id: str,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_user_read),
) -> UserOut:
    return _svc(db).get_user(session, user_id)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreateIn,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_user_manage),
) -> UserOut:
    return _svc(db).create_user(session, payload)


@router.get("/aircraft", response_model=list[AircraftOut])
def list_aircraft(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_aircraft_view),
) -> list[AircraftOut]:
    return _svc(db).list_aircraft(session, organization_id)


@router.get("/aircraft/{aircraft_id}", response_model=AircraftOut)
def get_aircraft(
    aircraft_id: str,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_aircraft_view),
) -> AircraftOut:
    return _svc(db).get_aircraft(session, aircraft_id)


@router.post("/aircraft", response_model=AircraftOut, status_code=201)
def create_aircraft(
    payload: AircraftCreateIn,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_aircraft_create),
) -> AircraftOut:
    return _svc(db).create_aircraft(session, payload)


@router.patch("/aircraft/{aircraft_id}", response_model=AircraftOut)
def patch_aircraft(
    aircraft_id: str,
    payload: AircraftPatchIn,
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_aircraft_edit),
) -> AircraftOut:
    return _svc(db).update_aircraft(session, aircraft_id, payload)


@router.get("/events", response_model=list[EventOut])
def list_events(
    organization_id: str | None = None,
    event_type: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    session: dict[str, datetime | str] = Depends(require_audit_view),
) -> list[EventOut]:
    return _svc(db).list_events(
        session,
        organization_id=organization_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit,
        offset=offset,
    )
