"""AVIOPEC administration REST overlay. Permissions are enforced server-side."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..findings.authz import AviopecAuthz
from ..org.workspace import require_active_workspace
from ..security.controlled_actions import require_controlled_action
from . import permissions as P
from .admin_service import AviopecAdminService
from .schemas import (
    AuthorizationIn,
    AuthorizationOut,
    AuthorizationPatchIn,
    FacilityCreateIn,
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

router = APIRouter(prefix="/api/v1/aviopec/admin", tags=["aviopec-admin"])


def _session(request: Request) -> dict[str, datetime | str]:
    from ..main import require_session

    return require_session(request)


def _admin(db: Session) -> AviopecAdminService:
    return AviopecAdminService(db)


def _authz(db: Session) -> AviopecAuthz:
    return AviopecAuthz(db)


def require_org_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    _authz(db).require(session, P.ORGANIZATION_MANAGE)
    return session


def require_facility_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    _authz(db).require(session, P.FACILITY_MANAGE)
    return session


def require_user_manage(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    _authz(db).require(session, P.USER_MANAGE)
    return session


def require_certifying_grant(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    require_active_workspace(session_org_id=str(session.get("organization_id") or ""))
    _authz(db).require(session, P.AUTHORIZATION_GRANT)
    return session


def require_audit_view(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    _authz(db).require(session, P.AUDIT_VIEW)
    return session


def require_org_settings_read(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    _authz(db).require_any(session, P.ORGANIZATION_MANAGE, P.FACILITY_MANAGE, P.USER_MANAGE)
    return session


@router.get("/organization", response_model=OrganizationOut)
def get_organization_settings(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_settings_read),
) -> OrganizationOut:
    return _admin(db).get_organization_settings(session, organization_id)


@router.patch("/organization", response_model=OrganizationOut)
def patch_organization_settings(
    payload: OrganizationPatchIn,
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> OrganizationOut:
    return _admin(db).update_organization(session, organization_id, payload)


@router.get("/facilities", response_model=list[FacilityOut])
def list_admin_facilities(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_facility_manage),
) -> list[FacilityOut]:
    return _admin(db).list_facilities(session, organization_id)


@router.get("/facilities/{facility_id}", response_model=FacilityOut)
def get_admin_facility(
    facility_id: str,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_facility_manage),
) -> FacilityOut:
    return _admin(db).get_facility(session, facility_id)


@router.post("/facilities", response_model=FacilityOut, status_code=201)
def create_admin_facility(
    payload: FacilityCreateIn,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_facility_manage),
) -> FacilityOut:
    return AviopecService(db).create_facility(session, payload)


@router.patch("/facilities/{facility_id}", response_model=FacilityOut)
def patch_admin_facility(
    facility_id: str,
    payload: FacilityPatchIn,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_facility_manage),
) -> FacilityOut:
    return _admin(db).update_facility(session, facility_id, payload)


@router.get("/personnel", response_model=list[PersonnelAdminOut])
def list_admin_personnel(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_user_manage),
) -> list[PersonnelAdminOut]:
    return _admin(db).list_personnel(session, organization_id)


@router.get("/personnel/{username}", response_model=PersonnelAdminOut)
def get_admin_personnel(
    username: str,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_user_manage),
) -> PersonnelAdminOut:
    return _admin(db).get_personnel(session, username)


@router.patch("/personnel/{username}", response_model=PersonnelAdminOut)
def patch_personnel_status(
    username: str,
    payload: PersonnelStatusPatchIn,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_user_manage),
) -> PersonnelAdminOut:
    return _admin(db).update_personnel_status(session, username, payload)


@router.get("/personnel/{username}/authorizations", response_model=list[AuthorizationOut])
def list_personnel_authorizations(
    username: str,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_user_manage),
) -> list[AuthorizationOut]:
    return _admin(db).list_authorizations(session, username)


@router.post("/personnel/{username}/authorizations", response_model=AuthorizationOut, status_code=201)
def create_personnel_authorization(
    username: str,
    payload: AuthorizationIn,
    request: Request,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_certifying_grant),
) -> AuthorizationOut:
    require_controlled_action(request, session, db, "authorization.grant")
    return _admin(db).create_authorization(session, username, payload)


@router.patch("/authorizations/{authorization_id}", response_model=AuthorizationOut)
def patch_authorization(
    authorization_id: str,
    payload: AuthorizationPatchIn,
    request: Request,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_certifying_grant),
) -> AuthorizationOut:
    require_controlled_action(request, session, db, "authorization.grant")
    return _admin(db).update_authorization(session, authorization_id, payload)


@router.get("/roles", response_model=list[RoleCatalogOut])
def list_role_catalog(
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> list[RoleCatalogOut]:
    return _admin(db).role_catalog()


@router.get("/numbering", response_model=NumberingRuleOut)
def get_numbering_rule(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> NumberingRuleOut:
    return _admin(db).get_numbering(session, organization_id)


@router.patch("/numbering", response_model=NumberingRuleOut)
def patch_numbering_rule(
    payload: NumberingRulePatchIn,
    request: Request,
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> NumberingRuleOut:
    require_controlled_action(request, session, db, "numbering.update")
    return _admin(db).update_numbering(session, organization_id, payload)


@router.post("/numbering/preview", response_model=NumberingPreviewOut)
def preview_numbering_rule(
    payload: NumberingPreviewIn,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> NumberingPreviewOut:
    return _admin(db).preview_numbering(session, payload)


@router.get("/inspection-policy", response_model=InspectionPolicyOut)
def get_inspection_policy(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> InspectionPolicyOut:
    return _admin(db).get_inspection_policy(session, organization_id)


@router.patch("/inspection-policy", response_model=InspectionPolicyOut)
def patch_inspection_policy(
    payload: InspectionPolicyPatchIn,
    request: Request,
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_org_manage),
) -> InspectionPolicyOut:
    require_controlled_action(request, session, db, "inspection_policy.update")
    return _admin(db).update_inspection_policy(session, organization_id, payload)


@router.get("/audit")
def list_admin_audit(
    organization_id: str | None = None,
    event_type: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    actor_username: str | None = None,
    facility_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    session: dict[str, Any] = Depends(require_audit_view),
) -> list[dict[str, Any]]:
    return _admin(db).list_audit(
        session,
        organization_id=organization_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_username=actor_username,
        facility_id=facility_id,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
