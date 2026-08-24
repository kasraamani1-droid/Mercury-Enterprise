"""OEM manufacturer workspace API."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..findings.authz import AviopecAuthz
from ..security.runtime_authz import require_allowed
from .schemas import (
    LinkReferenceIn,
    ManufacturerOut,
    OemReferenceOut,
    OemReferencesOut,
    OemRelatedAircraftOut,
    OemRelatedFindingOut,
    OemWorkItemOut,
    OemWorkOrderOut,
    SupportResourceCreate,
    SupportResourceOut,
)
from .service import OemService

router = APIRouter(prefix="/api/v1/oem", tags=["oem"])
Session_ = dict[str, datetime | str]


def _session(request: Request) -> Session_:
    from ..main import require_session

    return require_session(request)


def _deny(detail: str) -> None:
    raise HTTPException(status_code=403, detail=detail)


def require_oem_read(request: Request, db: Session = Depends(get_db)) -> Session_:
    session = _session(request)
    authz = AviopecAuthz(db)
    if authz.profile_for(session) is not None:
        if any(authz.allows(session, perm) for perm in ("oem.read", "oem.view")):
            return session
        _deny("OEM read required")
    require_allowed(
        db,
        session,
        ("oem.read", "oem.view", "platform.read", "org.read"),
        any_of=True,
        detail="OEM read required",
    )
    return session


def require_oem_manage(request: Request, db: Session = Depends(get_db)) -> Session_:
    session = _session(request)
    authz = AviopecAuthz(db)
    if authz.profile_for(session) is not None:
        if authz.allows(session, "oem.manage"):
            return session
        _deny("OEM management required")
    require_allowed(db, session, ("oem.manage",), detail="OEM management required")
    return session


def require_oem_link(request: Request, db: Session = Depends(get_db)) -> Session_:
    session = _session(request)
    authz = AviopecAuthz(db)
    if authz.profile_for(session) is not None:
        if any(authz.allows(session, perm) for perm in ("oem.manage", "technical_reference.link")):
            return session
        _deny("Technical reference link required")
    require_allowed(
        db,
        session,
        ("oem.manage", "technical_reference.link", "publication.manage"),
        any_of=True,
        detail="Technical reference link required",
    )
    return session


@router.get("/manufacturers", response_model=list[ManufacturerOut])
def list_manufacturers(
    category: str | None = Query(
        None,
        description="Manufacturer classification filter: aircraft, rotorcraft, engines, avionics, systems. Legacy aliases: airframe, engine, components.",
    ),
    integration_status: str | None = None,
    q: str | None = Query(None, max_length=120),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[ManufacturerOut]:
    _ = session
    service = OemService(db)
    rows = service.list(
        category=category,
        integration_status=integration_status,
        q=q,
        limit=limit,
        offset=offset,
    )
    return [service.manufacturer_out(row) for row in rows]


@router.get("/manufacturers/{code}", response_model=ManufacturerOut)
def get_manufacturer(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> ManufacturerOut:
    _ = session
    service = OemService(db)
    return service.manufacturer_out(service.get(code))


@router.get("/manufacturers/{code}/aircraft", response_model=list[OemRelatedAircraftOut])
def list_oem_aircraft(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[OemRelatedAircraftOut]:
    return OemService(db).related_aircraft(code, session)


@router.get("/manufacturers/{code}/findings", response_model=list[OemRelatedFindingOut])
def list_oem_findings(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[OemRelatedFindingOut]:
    return OemService(db).related_findings(code, session)


@router.get("/manufacturers/{code}/work-items", response_model=list[OemWorkItemOut])
def list_oem_work_items(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[OemWorkItemOut]:
    return OemService(db).related_work_items(code, session)


@router.get("/manufacturers/{code}/work-orders", response_model=list[OemWorkOrderOut])
def list_oem_work_orders(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[OemWorkOrderOut]:
    return OemService(db).related_work_orders(code, session)


@router.get("/manufacturers/{code}/references", response_model=OemReferencesOut)
def list_oem_references(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> OemReferencesOut:
    return OemService(db).related_references(code, session)


@router.post("/manufacturers/{code}/references", response_model=OemReferenceOut)
def link_oem_reference(
    code: str,
    payload: LinkReferenceIn,
    session: Session_ = Depends(require_oem_link),
    db: Session = Depends(get_db),
) -> OemReferenceOut:
    return OemService(db).link_publication(code, payload, session)


@router.get("/manufacturers/{code}/support", response_model=list[SupportResourceOut])
def list_oem_support(
    code: str,
    session: Session_ = Depends(require_oem_read),
    db: Session = Depends(get_db),
) -> list[SupportResourceOut]:
    return OemService(db).list_support(code, session)


@router.post("/manufacturers/{code}/support", response_model=SupportResourceOut, status_code=201)
def create_oem_support(
    code: str,
    payload: SupportResourceCreate,
    session: Session_ = Depends(require_oem_manage),
    db: Session = Depends(get_db),
) -> SupportResourceOut:
    return OemService(db).create_support(code, payload, session)
