from __future__ import annotations

from datetime import datetime  # workflow-integrity pass: Idempotency-Key on create; sqlite WAL reload
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..security.controlled_actions import require_controlled_action
from .authz import AviopecAuthz
from .constants import PERM_FINDING_READ, PERM_FINDING_VIEW
from .schemas import (
    AiAssistRequest,
    AttachmentCreate,
    FindingAssignRequest,
    FindingCancelRequest,
    FindingCloseRequest,
    FindingCreate,
    FindingUpdate,
    FindingReopenRequest,
    InspectionDecisionRequest,
    MaintenanceActionCreate,
    RecordAmendRequest,
    TechnicalReferenceCreate,
    WorkItemBlockRequest,
    WorkItemCompleteRequest,
    WorkItemCreate,
    WorkItemSignRequest,
    WorkItemStartRequest,
)
from .service import FindingsService

router = APIRouter(tags=["aviopec"])


def _session(request: Request) -> dict[str, datetime | str]:
    from ..main import require_session

    return require_session(request)


def require_ops_read(request: Request, db: Session = Depends(get_db)) -> dict[str, datetime | str]:
    session = _session(request)
    AviopecAuthz(db).require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
    return session


def _svc(db: Session) -> FindingsService:
    return FindingsService(db)


@router.get("/api/v1/ops/me")
def ops_me(
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).me(session)


@router.get("/api/v1/ops/dashboard")
def ops_dashboard(
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).dashboard(session)


@router.post("/api/v1/ops/ai/assist")
def ops_ai_assist(
    payload: AiAssistRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).ai_assist(payload, session)


@router.get("/api/v1/findings")
def list_findings(
    aircraft_id: str | None = None,
    status: str | None = None,
    assigned_user: str | None = None,
    ata_chapter: str | None = None,
    priority: str | None = None,
    q: str | None = None,
    unassigned: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).list_findings(
        session,
        aircraft_id=aircraft_id,
        status=status,
        assigned_user=assigned_user,
        ata_chapter=ata_chapter,
        priority=priority,
        q=q,
        unassigned=unassigned,
        limit=limit,
        offset=offset,
    )


@router.post("/api/v1/findings", status_code=201)
def create_finding(
    payload: FindingCreate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return _svc(db).create_finding(payload, session, idempotency_key=idempotency_key)


@router.get("/api/v1/findings/{finding_id}")
def get_finding(
    finding_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_finding(finding_id, session)


@router.patch("/api/v1/findings/{finding_id}")
def update_finding(
    finding_id: str,
    payload: FindingUpdate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).update_finding(finding_id, payload, session)


@router.post("/api/v1/findings/{finding_id}/assign")
def assign_finding(
    finding_id: str,
    payload: FindingAssignRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).assign_finding(finding_id, payload, session)


@router.post("/api/v1/findings/{finding_id}/close")
def close_finding(
    finding_id: str,
    payload: FindingCloseRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).close_finding(finding_id, payload, session)


@router.post("/api/v1/findings/{finding_id}/cancel")
def cancel_finding(
    finding_id: str,
    payload: FindingCancelRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).cancel_finding(finding_id, payload, session)


@router.post("/api/v1/findings/{finding_id}/reopen")
def reopen_finding(
    finding_id: str,
    payload: FindingReopenRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).reopen_finding(finding_id, payload, session)


@router.post("/api/v1/findings/{finding_id}/work-items", status_code=201)
def add_work_item(
    finding_id: str,
    payload: WorkItemCreate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).add_work_item(finding_id, payload, session)


@router.post("/api/v1/work-items/{work_item_id}/start")
def start_work(
    work_item_id: str,
    payload: WorkItemStartRequest | None = None,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).start_work(work_item_id, payload or WorkItemStartRequest(), session)


@router.get("/api/v1/work-items/{work_item_id}")
def get_work_item(
    work_item_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_work_item(work_item_id, session)


@router.post("/api/v1/work-items/{work_item_id}/complete")
def complete_work(
    work_item_id: str,
    payload: WorkItemCompleteRequest | None = None,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).complete_work(work_item_id, payload or WorkItemCompleteRequest(), session)


@router.post("/api/v1/work-items/{work_item_id}/block")
def block_work(
    work_item_id: str,
    payload: WorkItemBlockRequest,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).block_work(work_item_id, payload, session)


@router.post("/api/v1/work-items/{work_item_id}/sign", status_code=201)
def sign_work(
    work_item_id: str,
    payload: WorkItemSignRequest,
    request: Request,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    require_controlled_action(request, session, db, "work.sign")
    return _svc(db).sign_work(work_item_id, payload, session)


@router.post("/api/v1/work-items/{work_item_id}/maintenance-actions", status_code=201)
def add_maintenance_action(
    work_item_id: str,
    payload: MaintenanceActionCreate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).add_action(work_item_id, payload, session)


@router.get("/api/v1/maintenance-actions/{action_id}")
def get_maintenance_action(
    action_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_action(action_id, session)


@router.post("/api/v1/references", status_code=201)
def add_reference(
    payload: TechnicalReferenceCreate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).add_reference(payload, session)


@router.get("/api/v1/references/{reference_id}")
def get_reference(
    reference_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_reference(reference_id, session)


@router.post("/api/v1/attachments", status_code=201)
def add_attachment(
    payload: AttachmentCreate,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).add_attachment(payload, session)


@router.get("/api/v1/attachments/{attachment_id}")
def get_attachment(
    attachment_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_attachment(attachment_id, session)


@router.get("/api/v1/signatures/{signature_id}")
def get_signature(
    signature_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_signature(signature_id, session)


@router.get("/api/v1/inspections")
def list_inspections(
    status: str | None = None,
    finding_id: str | None = None,
    work_item_id: str | None = None,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).list_inspections(
        session, status=status, finding_id=finding_id, work_item_id=work_item_id
    )


@router.get("/api/v1/inspections/{inspection_id}")
def get_inspection(
    inspection_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_inspection(inspection_id, session)


@router.post("/api/v1/inspections/{inspection_id}/accept")
def accept_inspection(
    inspection_id: str,
    payload: InspectionDecisionRequest,
    request: Request,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    require_controlled_action(request, session, db, "inspection.accept")
    return _svc(db).accept_inspection(inspection_id, payload, session)


@router.post("/api/v1/inspections/{inspection_id}/reject")
def reject_inspection(
    inspection_id: str,
    payload: InspectionDecisionRequest,
    request: Request,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    require_controlled_action(request, session, db, "inspection.reject")
    return _svc(db).reject_inspection(inspection_id, payload, session)


@router.get("/api/v1/technical-records")
def list_records(
    aircraft_id: str | None = None,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).list_records(session, aircraft_id=aircraft_id)


@router.get("/api/v1/technical-records/{record_id}")
def get_record(
    record_id: str,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).get_record(record_id, session)


@router.post("/api/v1/technical-records/{record_id}/amendments", status_code=201)
def amend_record(
    record_id: str,
    payload: RecordAmendRequest,
    request: Request,
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    require_controlled_action(request, session, db, "technical_record.amend")
    return _svc(db).amend_record(record_id, payload, session)


@router.get("/api/v1/ops/events")
@router.get("/api/v1/events")
def list_events(
    aircraft_id: str | None = None,
    finding_id: str | None = None,
    event_type: str | None = None,
    category: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).list_events(
        session,
        aircraft_id=aircraft_id,
        finding_id=finding_id,
        event_type=event_type,
        category=category,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )


@router.get("/api/v1/aircraft/{aircraft_id}/timeline")
def aircraft_timeline(
    aircraft_id: str,
    category: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: dict[str, Any] = Depends(require_ops_read),
    db: Session = Depends(get_db),
):
    return _svc(db).aircraft_timeline(
        aircraft_id,
        session,
        category=category,
        event_type=event_type,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
