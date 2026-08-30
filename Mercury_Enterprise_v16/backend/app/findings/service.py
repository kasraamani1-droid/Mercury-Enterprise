from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..aviopec.eligibility import PersonnelEligibility, independent_inspection_required
from ..aviopec.facility_scope import resolve_org_site_id
from ..aviopec.workflow import IllegalFindingTransition, transition_finding_status
from ..fleet.repository import FleetRepository
from ..models import uid
from ..org.service import OrganizationService
from .authz import AviopecAuthz
from .constants import (
    AI_DISCLAIMER,
    catalog_permissions_from_granted,
    EVENT_AIRCRAFT_STATUS_CHANGED,
    EVENT_ATTACHMENT_ADDED,
    EVENT_CORRECTIVE_ACTION_ADDED,
    EVENT_FINDING_ASSIGNED,
    EVENT_FINDING_CREATED,
    EVENT_FINDING_REASSIGNED,
    EVENT_FINDING_RECLOSED,
    EVENT_FINDING_REOPENED,
    EVENT_FINDING_UPDATED,
    EVENT_INSPECTION_ACCEPTED,
    EVENT_INSPECTION_REJECTED,
    EVENT_INSPECTION_SUBMITTED,
    EVENT_LABELS,
    EVENT_MAINTENANCE_ACTION_ADDED,
    EVENT_RECORD_AMENDED,
    EVENT_REFERENCE_ADDED,
    EVENT_TECHNICAL_RECORD_CREATED,
    EVENT_TECHNICAL_RECORD_REVISION_CREATED,
    EVENT_TECHNICIAN_SIGNED,
    EVENT_WORK_BLOCKED,
    EVENT_WORK_COMPLETED,
    EVENT_WORK_ITEM_CREATED,
    EVENT_WORK_STARTED,
    FINDING_SOURCES,
    IMPACTS,
    INSPECT_ACCEPT_STATEMENT,
    PERM_ATTACHMENT_ADD,
    PERM_FINDING_ASSIGN,
    PERM_FINDING_CLOSE,
    PERM_FINDING_CREATE,
    PERM_FINDING_EDIT,
    PERM_FINDING_PRIORITY,
    PERM_FINDING_READ,
    PERM_FINDING_REOPEN,
    PERM_FINDING_VIEW,
    PERM_INSPECTION_ACCEPT,
    PERM_INSPECTION_READ,
    PERM_INSPECTION_REJECT,
    PERM_INSPECTION_VIEW,
    PERM_RECORD_AMEND,
    PERM_RECORD_VIEW,
    PERM_REFERENCE_ADD,
    PERM_TIMELINE_VIEW,
    PERM_WORK_COMPLETE,
    PERM_WORK_CREATE,
    PERM_WORK_EDIT,
    PERM_WORK_PERFORM,
    PERM_WORK_SIGN,
    PRIORITIES,
    REFERENCE_TYPES,
    SEVERITIES,
    SIGN_STATEMENT,
)
from .events import EventRecorder, dumps
from .models import (
    AviopecIdempotencyKey,
    Finding,
    FindingTransition,
    InspectionCycle,
    MaintenanceAction,
    OpsAttachment,
    OpsSignature,
    RecordAmendment,
    TechnicalRecord,
    TechnicalRecordRevision,
    TechnicalReference,
    WorkItem,
)
from .numbering import NumberingService
from .repository import FindingsRepository
from .schemas import (
    AiAssistOut,
    AiAssistRequest,
    AttachmentCreate,
    AttachmentOut,
    DashboardOut,
    FindingAssignRequest,
    FindingCancelRequest,
    FindingCloseRequest,
    FindingCreate,
    FindingDetailOut,
    FindingOut,
    FindingReopenRequest,
    FindingTransitionOut,
    FindingUpdate,
    InspectionCycleOut,
    InspectionDecisionRequest,
    MaintenanceActionCreate,
    MaintenanceActionOut,
    OperationalEventOut,
    ProfileOut,
    RecordAmendRequest,
    RecordAmendmentOut,
    SignatureOut,
    TechnicalRecordOut,
    TechnicalRecordRevisionOut,
    TechnicalReferenceCreate,
    TechnicalReferenceOut,
    WorkItemBlockRequest,
    WorkItemCompleteRequest,
    WorkItemCreate,
    WorkItemOut,
    WorkItemSignRequest,
    WorkItemStartRequest,
)
from .workflow import assert_work_transition


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _is_busy_db(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "database is locked" in text or "deadlock" in text or "database locked" in text


def _truthy(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").lower() in {"1", "true", "yes", "on"}


class FindingsService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FindingsRepository(db)
        self.org = OrganizationService(db)
        self.fleet = FleetRepository(db)
        self.authz = AviopecAuthz(db)
        self.events = EventRecorder(db)
        self.numbers = NumberingService(db)
        self.eligibility = PersonnelEligibility(db)

    def _org_id(self, session: dict[str, Any]) -> str:
        org_id = str(session.get("organization_id") or "")
        self.org.assert_org_access(
            username=str(session.get("operator") or ""),
            session_role=str(session.get("role") or ""),
            organization_id=org_id,
        )
        return org_id

    def _profile(self, session: dict[str, Any]):
        return self.authz.profile_for(session)

    def _actor_name(self, session: dict[str, Any]) -> str:
        profile = self._profile(session)
        if profile and (profile.first_name or profile.last_name):
            return f"{profile.first_name} {profile.last_name}".strip()
        return str(session.get("operator") or "")

    def _employee_number(self, session: dict[str, Any]) -> str:
        profile = self._profile(session)
        return (profile.employee_number if profile else "") or ""

    def _role_snapshot(self, session: dict[str, Any]) -> str:
        profile = self._profile(session)
        if profile:
            return profile.aviopec_role
        return str(session.get("role") or "")

    def _assert_mutable(self, finding: Finding) -> None:
        if finding.status == "CANCELLED" or (_truthy(finding.immutable) and finding.status == "CLOSED"):
            raise HTTPException(status_code=409, detail="Finding is closed and read-only")
        if finding.status == "CLOSED":
            raise HTTPException(status_code=409, detail="Finding is closed and read-only")

    def _registration(self, aircraft_id: str) -> str | None:
        row = self.fleet.get_current_registration(aircraft_id)
        return row.registration_mark if row else None

    def _type_code(self, aircraft_id: str) -> str:
        aircraft = self.fleet.get_aircraft(aircraft_id)
        if aircraft is None:
            return "GEN"
        model = self.fleet.get_model(aircraft.model_id) if aircraft.model_id else None
        if model and model.code:
            return model.code.replace("-", "")[:8]
        return "GEN"

    def finding_out(self, row: Finding) -> FindingOut:
        items = self.repo.list_work_items(organization_id=row.organization_id, finding_id=row.id, limit=50)
        open_count = sum(1 for i in items if i.status not in {"CLOSED", "CANCELLED"})
        return FindingOut(
            id=row.id,
            organization_id=row.organization_id,
            facility_id=row.facility_id,
            aircraft_id=row.aircraft_id,
            finding_number=row.finding_number,
            title=row.title,
            description=row.description or "",
            ata_chapter=row.ata_chapter or "",
            aircraft_zone=row.aircraft_zone or "",
            discovered_by=row.discovered_by or "",
            discovered_at=row.discovered_at,
            source=row.source,
            priority=row.priority,
            severity=row.severity,
            operational_impact=row.operational_impact,
            status=row.status,
            assigned_team=row.assigned_team or "",
            assigned_user=row.assigned_user,
            due_date=row.due_date,
            closed_at=row.closed_at,
            closed_by=row.closed_by or "",
            closure_statement=row.closure_statement or "",
            original_closed_at=getattr(row, "original_closed_at", None),
            original_closed_by=getattr(row, "original_closed_by", None) or "",
            original_closure_statement=getattr(row, "original_closure_statement", None) or "",
            reopen_count=int(getattr(row, "reopen_count", 0) or 0),
            reopen_reason=getattr(row, "reopen_reason", None) or "",
            reopened_at=getattr(row, "reopened_at", None),
            reopened_by=getattr(row, "reopened_by", None) or "",
            immutable=_truthy(row.immutable),
            version=int(row.version or 1),
            created_at=row.created_at,
            updated_at=row.updated_at,
            aircraft_registration=self._registration(row.aircraft_id),
            open_work_items=open_count,
        )

    def work_out(self, row: WorkItem) -> WorkItemOut:
        return WorkItemOut(
            id=row.id,
            organization_id=row.organization_id,
            finding_id=row.finding_id,
            sequence_number=int(row.sequence_number or 1),
            title=row.title,
            instructions=row.instructions or "",
            assigned_user=row.assigned_user,
            assigned_team=row.assigned_team or "",
            status=row.status,
            started_at=row.started_at,
            completed_at=row.completed_at,
            estimated_hours=Decimal(str(row.estimated_hours or 0)),
            actual_hours=Decimal(str(row.actual_hours or 0)),
            sign_revision=int(row.sign_revision or 0),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def action_out(self, row: MaintenanceAction) -> MaintenanceActionOut:
        return MaintenanceActionOut(
            id=row.id,
            organization_id=row.organization_id,
            finding_id=row.finding_id,
            work_item_id=row.work_item_id,
            action_description=row.action_description or "",
            troubleshooting=row.troubleshooting or "",
            corrective_action=row.corrective_action or "",
            test_performed=row.test_performed or "",
            test_result=row.test_result or "",
            measurement_value=row.measurement_value or "",
            notes=row.notes or "",
            performed_at=row.performed_at,
            technician_username=row.technician_username,
            technician_name=row.technician_name,
            technician_employee_number=row.technician_employee_number,
            is_corrective=_truthy(row.is_corrective),
            created_at=row.created_at,
        )

    def ref_out(self, row: TechnicalReference) -> TechnicalReferenceOut:
        return TechnicalReferenceOut(
            id=row.id,
            organization_id=row.organization_id,
            finding_id=row.finding_id,
            work_item_id=row.work_item_id,
            maintenance_action_id=row.maintenance_action_id,
            reference_type=row.reference_type,
            document_number=row.document_number,
            title=row.title or "",
            revision=row.revision or "",
            section=row.section or "",
            task_number=row.task_number or "",
            page_paragraph=row.page_paragraph or "",
            source=row.source or "",
            added_by=row.added_by,
            added_at=row.added_at,
        )

    def att_out(self, row: OpsAttachment) -> AttachmentOut:
        return AttachmentOut(
            id=row.id,
            organization_id=row.organization_id,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            filename=row.filename,
            file_type=row.file_type,
            storage_path=row.storage_path or "",
            uploaded_by=row.uploaded_by,
            uploaded_at=row.uploaded_at,
            description=row.description or "",
        )

    def sig_out(self, row: OpsSignature) -> SignatureOut:
        return SignatureOut(
            id=row.id,
            organization_id=row.organization_id,
            user_id=row.user_id,
            username=row.username,
            display_name_snapshot=row.display_name_snapshot,
            employee_number_snapshot=row.employee_number_snapshot,
            role_snapshot=row.role_snapshot,
            statement=row.statement,
            purpose=row.purpose,
            work_item_id=row.work_item_id,
            finding_id=row.finding_id,
            inspection_cycle_id=row.inspection_cycle_id,
            record_revision=int(row.record_revision or 1),
            signature_hash=row.signature_hash,
            authorization_snapshot=getattr(row, "authorization_snapshot", "") or "",
            signed_at=row.signed_at,
        )

    def inspection_out(self, row: InspectionCycle) -> InspectionCycleOut:
        finding = self.repo.get_finding(row.finding_id)
        return InspectionCycleOut(
            id=row.id,
            organization_id=row.organization_id,
            finding_id=row.finding_id,
            work_item_id=row.work_item_id,
            cycle_number=int(row.cycle_number or 1),
            status=row.status,
            technician_signature_id=row.technician_signature_id,
            inspector_username=row.inspector_username or "",
            inspector_name_snapshot=row.inspector_name_snapshot or "",
            inspector_employee_number=row.inspector_employee_number or "",
            inspector_signature_id=row.inspector_signature_id,
            rejection_reason=row.rejection_reason or "",
            notes=row.notes or "",
            submitted_at=row.submitted_at,
            decided_at=row.decided_at,
            finding_number=finding.finding_number if finding else None,
            aircraft_id=finding.aircraft_id if finding else None,
        )

    def event_out(self, row) -> OperationalEventOut:
        event_type = row.event_type
        return OperationalEventOut(
            id=row.id,
            organization_id=row.organization_id,
            facility_id=row.facility_id,
            actor_user_id=row.actor_user_id or "",
            actor_username=row.actor_username,
            event_type=event_type,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            aircraft_id=row.aircraft_id,
            finding_id=row.finding_id,
            category=row.category,
            occurred_at=row.occurred_at,
            before_state=row.before_state or "",
            after_state=row.after_state or "",
            metadata_json=row.metadata_json or "{}",
            source=row.source,
            summary=row.summary or "",
            label=EVENT_LABELS.get(event_type, row.summary or event_type),
        )

    def record_out(self, row: TechnicalRecord) -> TechnicalRecordOut:
        try:
            snapshot = json.loads(row.snapshot_json or "{}")
        except json.JSONDecodeError:
            snapshot = {"raw": row.snapshot_json}
        revisions = self.repo.list_technical_record_revisions(row.organization_id, row.finding_id)
        latest = max((r.revision for r in revisions), default=1)
        amendments = [
            RecordAmendmentOut(
                id=a.id,
                technical_record_id=a.technical_record_id,
                finding_id=a.finding_id,
                revision=int(a.revision or 1),
                field_path=a.field_path,
                original_value=a.original_value,
                amended_value=a.amended_value,
                reason=a.reason,
                actor_username=a.actor_username,
                occurred_at=a.occurred_at,
            )
            for a in self.repo.list_amendments(row.organization_id, row.id)
        ]
        revision_outs: list[TechnicalRecordRevisionOut] = []
        for rev in revisions:
            try:
                rev_snap = json.loads(rev.snapshot_json or "{}")
            except json.JSONDecodeError:
                rev_snap = {"raw": rev.snapshot_json}
            revision_outs.append(
                TechnicalRecordRevisionOut(
                    id=rev.id,
                    technical_record_id=rev.technical_record_id,
                    finding_id=rev.finding_id,
                    revision=int(rev.revision or 1),
                    record_number=rev.record_number or row.record_number,
                    snapshot=rev_snap if isinstance(rev_snap, dict) else {"value": rev_snap},
                    closed_by=rev.closed_by,
                    closed_at=rev.closed_at,
                    created_at=rev.created_at,
                    is_latest=int(rev.revision or 1) == latest,
                )
            )
        if not revision_outs:
            revision_outs.append(
                TechnicalRecordRevisionOut(
                    id=row.id,
                    technical_record_id=row.id,
                    finding_id=row.finding_id,
                    revision=1,
                    record_number=row.record_number,
                    snapshot=snapshot if isinstance(snapshot, dict) else {"value": snapshot},
                    closed_by=row.closed_by,
                    closed_at=row.closed_at,
                    created_at=row.created_at,
                    is_latest=True,
                )
            )
            latest = 1
        return TechnicalRecordOut(
            id=row.id,
            organization_id=row.organization_id,
            facility_id=row.facility_id,
            aircraft_id=row.aircraft_id,
            finding_id=row.finding_id,
            record_number=row.record_number,
            snapshot=snapshot if isinstance(snapshot, dict) else {"value": snapshot},
            closed_by=row.closed_by,
            closed_at=row.closed_at,
            created_at=row.created_at,
            revision=latest,
            latest_revision=latest,
            amendments=amendments,
            revisions=revision_outs,
        )

    def _get_scoped_finding(self, finding_id: str, session: dict[str, Any], *, for_update: bool = False) -> Finding:
        org_id = self._org_id(session)
        row = self.repo.get_finding(finding_id, for_update=for_update)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Finding not found")
        return row

    def _get_scoped_work(self, work_item_id: str, session: dict[str, Any], *, for_update: bool = False) -> WorkItem:
        org_id = self._org_id(session)
        row = self.repo.get_work_item(work_item_id, for_update=for_update)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Work item not found")
        return row

    def _lock_finding_work(self, work_item_id: str, session: dict[str, Any]) -> tuple[WorkItem, Finding]:
        try:
            item = self._get_scoped_work(work_item_id, session, for_update=True)
            finding = self._get_scoped_finding(item.finding_id, session, for_update=True)
            now = _utcnow()
            finding.updated_at = now
            item.updated_at = now
            self.repo.flush()
            self.repo.refresh(item)
            self.repo.refresh(finding)
            return item, finding
        except OperationalError as exc:
            self.repo.rollback()
            if _is_busy_db(exc):
                raise HTTPException(
                    status_code=409,
                    detail="This finding is already processing a controlled action. Retry the same request.",
                ) from None
            raise

    def _cancel_stale_submitted_cycles(self, finding: Finding, *, keep_id: str | None, now: datetime, note: str) -> None:
        rows = self.repo.list_inspections(organization_id=finding.organization_id, finding_id=finding.id)
        for row in rows:
            if row.status != "SUBMITTED" or (keep_id and row.id == keep_id):
                continue
            row.status = "CANCELLED"
            row.decided_at = now
            extra = note.strip()
            row.notes = f"{(row.notes or '').strip()} {extra}".strip()

    def _get_scoped_action(self, action_id: str, session: dict[str, Any]) -> MaintenanceAction:
        org_id = self._org_id(session)
        row = self.repo.get_action(org_id, action_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Maintenance action not found")
        return row

    def _get_scoped_reference(self, reference_id: str, session: dict[str, Any]) -> TechnicalReference:
        org_id = self._org_id(session)
        row = self.repo.get_reference(org_id, reference_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Technical reference not found")
        return row

    def _get_scoped_attachment(self, attachment_id: str, session: dict[str, Any]) -> OpsAttachment:
        org_id = self._org_id(session)
        row = self.repo.get_attachment(org_id, attachment_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Attachment not found")
        return row

    def _get_scoped_signature(self, signature_id: str, session: dict[str, Any]) -> OpsSignature:
        org_id = self._org_id(session)
        row = self.repo.get_signature(org_id, signature_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Signature not found")
        return row

    def _transition_finding(
        self,
        finding: Finding,
        target: str,
        session: dict[str, Any],
        *,
        reason: str = "",
        inspection_accepted: bool = False,
    ) -> None:
        current = finding.status
        if current == target:
            return
        try:
            result = transition_finding_status(
                current, target, inspection_accepted=inspection_accepted
            )
        except IllegalFindingTransition as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        finding.status = result.to_status
        finding.updated_at = _utcnow()
        finding.version = int(finding.version or 1) + 1
        self.repo.add(
            FindingTransition(
                organization_id=finding.organization_id,
                finding_id=finding.id,
                from_status=result.from_status,
                to_status=result.to_status,
                actor_username=str(session.get("operator") or ""),
                reason=reason,
                occurred_at=_utcnow(),
            )
        )
        self.events.emit(
            session=session,
            event_type=result.event_type,
            entity_type="finding",
            entity_id=finding.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Finding {finding.finding_number} {result.from_status} → {result.to_status}",
            before={"status": result.from_status},
            after={"status": result.to_status},
            metadata={"reason": reason, "workflow": result.event_type},
        )

    def _maybe_aircraft_status(self, finding: Finding, session: dict[str, Any], *, status_code: str, summary: str) -> None:
        aircraft = self.fleet.get_aircraft(finding.aircraft_id)
        if aircraft is None or aircraft.organization_id != finding.organization_id:
            return
        catalog = self.fleet.get_status(status_code)
        if catalog is None:
            return
        previous = aircraft.status_code
        if previous == status_code:
            return
        aircraft.status_code = status_code
        aircraft.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type=EVENT_AIRCRAFT_STATUS_CHANGED,
            entity_type="aircraft",
            entity_id=aircraft.id,
            aircraft_id=aircraft.id,
            finding_id=finding.id,
            summary=summary,
            before={"status_code": previous},
            after={"status_code": status_code},
        )

    def me(self, session: dict[str, Any]) -> ProfileOut:
        org_id = self._org_id(session)
        profile = self._profile(session)
        perms = catalog_permissions_from_granted(self.authz.granted(session))
        if profile is None:
            return ProfileOut(
                username=str(session.get("operator") or ""),
                first_name="",
                last_name="",
                email="",
                employee_number="",
                aviopec_role=str(session.get("role") or "").lower(),
                job_title="",
                primary_facility_id=str(session.get("site_id") or "") or None,
                personnel_employee_id=None,
                permissions=perms,
                session_role=str(session.get("role") or ""),
                organization_id=org_id,
                facility_id=str(session.get("site_id") or ""),
            )
        return ProfileOut(
            username=profile.username,
            first_name=profile.first_name,
            last_name=profile.last_name,
            email=profile.email,
            employee_number=profile.employee_number,
            aviopec_role=profile.aviopec_role,
            job_title=profile.job_title,
            primary_facility_id=profile.primary_facility_id,
            personnel_employee_id=profile.personnel_employee_id,
            permissions=perms,
            session_role=str(session.get("role") or ""),
            organization_id=org_id,
            facility_id=str(session.get("site_id") or ""),
        )

    def list_findings(self, session: dict[str, Any], **filters: Any) -> list[FindingOut]:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        org_id = self._org_id(session)
        rows = self.repo.list_findings(organization_id=org_id, **filters)
        return [self.finding_out(r) for r in rows]

    def create_finding(
        self, payload: FindingCreate, session: dict[str, Any], *, idempotency_key: str | None = None
    ) -> FindingOut:
        self.authz.require(session, PERM_FINDING_CREATE)
        org_id = self._org_id(session)
        key = (idempotency_key or "").strip()
        if key:
            stored = self.repo.get_idempotency(org_id, key)
            if stored and stored.resource_id:
                existing = self.repo.get_finding(stored.resource_id)
                if existing is not None and existing.organization_id == org_id:
                    return self.finding_out(existing)
        facility_id = (payload.facility_id or str(session.get("site_id") or "")).strip()
        if not facility_id:
            raise HTTPException(status_code=400, detail="facility_id is required")
        resolved = resolve_org_site_id(self.db, org_id, facility_id)
        site = self.org.repo.get_site(resolved) if resolved else None
        if site is None or site.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Facility not found")
        facility_id = site.id
        aircraft = self.fleet.get_aircraft(payload.aircraft_id)
        if aircraft is None or aircraft.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Aircraft not found")
        source = (payload.source or "LINE").upper()
        priority = (payload.priority or "NORMAL").upper()
        severity = (payload.severity or "MINOR").upper()
        impact = (payload.operational_impact or "NONE").upper()
        if source not in FINDING_SOURCES:
            raise HTTPException(status_code=400, detail="Invalid finding source")
        if priority not in PRIORITIES:
            raise HTTPException(status_code=400, detail="Invalid priority")
        if severity not in SEVERITIES:
            raise HTTPException(status_code=400, detail="Invalid severity")
        if impact not in IMPACTS:
            raise HTTPException(status_code=400, detail="Invalid operational impact")
        last_error: IntegrityError | None = None
        for _attempt in range(8):
            try:
                number = self.numbers.next_finding_number(
                    org_id,
                    type_code=self._type_code(aircraft.id),
                    facility_token=site.code if site is not None else "",
                )
                now = _utcnow()
                finding = Finding(
                    organization_id=org_id,
                    facility_id=facility_id,
                    aircraft_id=aircraft.id,
                    finding_number=number,
                    title=payload.title.strip(),
                    description=payload.description or "",
                    ata_chapter=(payload.ata_chapter or "").strip(),
                    aircraft_zone=(payload.aircraft_zone or "").strip(),
                    discovered_by=str(session.get("operator") or ""),
                    discovered_at=now,
                    source=source,
                    priority=priority,
                    severity=severity,
                    operational_impact=impact,
                    status="OPEN",
                    assigned_team=payload.assigned_team or "",
                    due_date=payload.due_date,
                    created_at=now,
                    updated_at=now,
                )
                self.repo.add(finding)
                self.repo.flush()
                work = WorkItem(
                    organization_id=org_id,
                    finding_id=finding.id,
                    sequence_number=1,
                    title=payload.title.strip(),
                    instructions=payload.description or "",
                    status="OPEN",
                    created_at=now,
                    updated_at=now,
                )
                self.repo.add(work)
                self.repo.add(
                    FindingTransition(
                        organization_id=org_id,
                        finding_id=finding.id,
                        from_status="",
                        to_status="OPEN",
                        actor_username=str(session.get("operator") or ""),
                        reason="created",
                        occurred_at=now,
                    )
                )
                self.repo.flush()
                self.events.emit(
                    session=session,
                    event_type=EVENT_FINDING_CREATED,
                    entity_type="finding",
                    entity_id=finding.id,
                    finding_id=finding.id,
                    aircraft_id=finding.aircraft_id,
                    summary=f"Finding {number} opened — {finding.title}",
                    after={"status": "OPEN", "finding_number": number},
                )
                self.events.emit(
                    session=session,
                    event_type=EVENT_WORK_ITEM_CREATED,
                    entity_type="work_item",
                    entity_id=work.id,
                    finding_id=finding.id,
                    aircraft_id=finding.aircraft_id,
                    summary=f"Work item created for {number}",
                )
                if impact == "AOG":
                    self._maybe_aircraft_status(finding, session, status_code="aog", summary="Aircraft AOG from finding")
                elif impact in {"GROUNDING", "OPERATIONAL_LIMIT"}:
                    self._maybe_aircraft_status(
                        finding, session, status_code="in_maintenance", summary="Aircraft in maintenance from finding"
                    )
                if key:
                    self.repo.add(
                        AviopecIdempotencyKey(
                            organization_id=org_id,
                            idempotency_key=key[:120],
                            method="POST",
                            path="/api/v1/findings",
                            resource_type="finding",
                            resource_id=finding.id,
                        )
                    )
                self.repo.commit()
                self.repo.refresh(finding)
                return self.finding_out(finding)
            except IntegrityError as exc:
                last_error = exc
                self.repo.rollback()
                if key:
                    stored = self.repo.get_idempotency(org_id, key)
                    if stored and stored.resource_id:
                        existing = self.repo.get_finding(stored.resource_id)
                        if existing is not None and existing.organization_id == org_id:
                            return self.finding_out(existing)
        raise HTTPException(status_code=409, detail="Finding number already exists") from last_error

    def get_finding(self, finding_id: str, session: dict[str, Any]) -> FindingDetailOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        finding = self._get_scoped_finding(finding_id, session)
        org_id = finding.organization_id
        items = self.repo.list_work_items(organization_id=org_id, finding_id=finding.id, limit=200)
        actions = self.repo.list_actions(organization_id=org_id, finding_id=finding.id)
        refs = [
            r
            for r in self.repo.list_references(organization_id=org_id)
            if r.finding_id == finding.id or r.work_item_id in {i.id for i in items}
        ]
        atts = [
            a
            for a in self.repo.list_attachments(organization_id=org_id)
            if a.entity_id in {finding.id, *[i.id for i in items], *[x.id for x in actions]}
        ]
        sigs = self.repo.list_signatures(organization_id=org_id, finding_id=finding.id)
        inspections = self.repo.list_inspections(organization_id=org_id, finding_id=finding.id)
        transitions = self.repo.list_transitions(finding.id)
        events = self.repo.list_events(organization_id=org_id, finding_id=finding.id, limit=500)
        record = self.repo.get_technical_record_for_finding(org_id, finding.id)
        return FindingDetailOut(
            finding=self.finding_out(finding),
            work_items=[self.work_out(i) for i in items],
            maintenance_actions=[self.action_out(a) for a in actions],
            references=[self.ref_out(r) for r in refs],
            attachments=[self.att_out(a) for a in atts],
            signatures=[self.sig_out(s) for s in sigs],
            inspections=[self.inspection_out(i) for i in inspections],
            transitions=[
                FindingTransitionOut(
                    id=t.id,
                    from_status=t.from_status,
                    to_status=t.to_status,
                    actor_username=t.actor_username,
                    reason=t.reason or "",
                    occurred_at=t.occurred_at,
                )
                for t in transitions
            ],
            events=[self.event_out(e) for e in events],
            technical_record=self.record_out(record) if record else None,
        )

    def update_finding(self, finding_id: str, payload: FindingUpdate, session: dict[str, Any]) -> FindingOut:
        finding = self._get_scoped_finding(finding_id, session, for_update=True)
        self._assert_mutable(finding)
        self.authz.require(session, PERM_FINDING_EDIT)
        before = {"title": finding.title, "priority": finding.priority, "severity": finding.severity}
        if payload.title is not None:
            finding.title = payload.title.strip()
        if payload.description is not None:
            finding.description = payload.description
        if payload.ata_chapter is not None:
            finding.ata_chapter = payload.ata_chapter.strip()
        if payload.aircraft_zone is not None:
            finding.aircraft_zone = payload.aircraft_zone.strip()
        if payload.priority is not None:
            self.authz.require(session, PERM_FINDING_PRIORITY)
            if payload.priority.upper() not in PRIORITIES:
                raise HTTPException(status_code=400, detail="Invalid priority")
            finding.priority = payload.priority.upper()
        if payload.severity is not None:
            if payload.severity.upper() not in SEVERITIES:
                raise HTTPException(status_code=400, detail="Invalid severity")
            finding.severity = payload.severity.upper()
        if payload.operational_impact is not None:
            if payload.operational_impact.upper() not in IMPACTS:
                raise HTTPException(status_code=400, detail="Invalid operational impact")
            finding.operational_impact = payload.operational_impact.upper()
        if payload.due_date is not None:
            finding.due_date = payload.due_date
        if payload.assigned_team is not None:
            finding.assigned_team = payload.assigned_team
        finding.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type=EVENT_FINDING_UPDATED,
            entity_type="finding",
            entity_id=finding.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Finding {finding.finding_number} edited",
            before=before,
            after={"title": finding.title, "priority": finding.priority, "severity": finding.severity},
        )
        self.repo.commit()
        self.repo.refresh(finding)
        return self.finding_out(finding)

    def assign_finding(self, finding_id: str, payload: FindingAssignRequest, session: dict[str, Any]) -> FindingOut:
        self.authz.require(session, PERM_FINDING_ASSIGN)
        finding = self._get_scoped_finding(finding_id, session, for_update=True)
        finding.updated_at = _utcnow()
        self.repo.flush()
        self.repo.refresh(finding)
        self._assert_mutable(finding)
        if finding.status not in {"OPEN", "ASSIGNED", "REOPENED"}:
            raise HTTPException(status_code=409, detail="Finding cannot be assigned in its current status")
        user = payload.assigned_user.strip()
        previous_assignee = finding.assigned_user
        was_open = finding.status in {"OPEN", "REOPENED"}
        if not was_open and previous_assignee == user:
            return self.finding_out(finding)
        finding.assigned_user = user
        finding.assigned_team = payload.assigned_team or finding.assigned_team
        if was_open:
            self._transition_finding(finding, "ASSIGNED", session, reason=f"assigned to {user}")
        items = self.repo.list_work_items(organization_id=finding.organization_id, finding_id=finding.id, limit=50)
        target_items = [i for i in items if not payload.work_item_id or i.id == payload.work_item_id]
        for item in target_items:
            if item.status in {"OPEN", "ASSIGNED"}:
                if item.status == "OPEN":
                    assert_work_transition(item.status, "ASSIGNED")
                    item.status = "ASSIGNED"
                item.assigned_user = user
                item.assigned_team = payload.assigned_team or item.assigned_team
                item.updated_at = _utcnow()
        if not was_open and previous_assignee and previous_assignee != user:
            self.events.emit(
                session=session,
                event_type=EVENT_FINDING_REASSIGNED,
                entity_type="finding",
                entity_id=finding.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Finding {finding.finding_number} reassigned to {user}",
                before={"assigned_user": previous_assignee},
                after={"assigned_user": user},
            )
        elif not was_open:
            self.events.emit(
                session=session,
                event_type=EVENT_FINDING_ASSIGNED,
                entity_type="finding",
                entity_id=finding.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Finding {finding.finding_number} assigned to {user}",
                after={"assigned_user": user},
            )
        self.repo.commit()
        self.repo.refresh(finding)
        return self.finding_out(finding)

    def add_work_item(self, finding_id: str, payload: WorkItemCreate, session: dict[str, Any]) -> WorkItemOut:
        self.authz.require_any(session, PERM_WORK_CREATE, PERM_WORK_EDIT)
        finding = self._get_scoped_finding(finding_id, session)
        self._assert_mutable(finding)
        seq = self.repo.next_work_sequence(finding.id)
        now = _utcnow()
        item = WorkItem(
            organization_id=finding.organization_id,
            finding_id=finding.id,
            sequence_number=seq,
            title=payload.title.strip(),
            instructions=payload.instructions or "",
            assigned_user=payload.assigned_user,
            assigned_team=payload.assigned_team or "",
            status="ASSIGNED" if payload.assigned_user else "OPEN",
            estimated_hours=payload.estimated_hours or Decimal("0"),
            created_at=now,
            updated_at=now,
        )
        self.repo.add(item)
        self.repo.flush()
        self.events.emit(
            session=session,
            event_type=EVENT_WORK_ITEM_CREATED,
            entity_type="work_item",
            entity_id=item.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Work item created on {finding.finding_number}",
        )
        self.repo.commit()
        self.repo.refresh(item)
        return self.work_out(item)

    def start_work(self, work_item_id: str, payload: WorkItemStartRequest, session: dict[str, Any]) -> WorkItemOut:
        self.authz.require(session, PERM_WORK_PERFORM)
        item, finding = self._lock_finding_work(work_item_id, session)
        self._assert_mutable(finding)
        started_now = False
        if item.status == "REJECTED":
            assert_work_transition("REJECTED", "IN_PROGRESS")
            item.status = "IN_PROGRESS"
            started_now = True
            if finding.status == "REJECTED":
                self._transition_finding(finding, "REWORK", session, reason="corrective work started")
        elif item.status in {"OPEN", "ASSIGNED"}:
            if item.status == "OPEN":
                assert_work_transition("OPEN", "IN_PROGRESS")
            else:
                assert_work_transition("ASSIGNED", "IN_PROGRESS")
            item.status = "IN_PROGRESS"
            started_now = True
            if finding.status == "OPEN":
                self._transition_finding(finding, "ASSIGNED", session, reason="work started")
                self._transition_finding(finding, "IN_WORK", session, reason="work started")
            elif finding.status in {"ASSIGNED", "REOPENED"}:
                self._transition_finding(finding, "IN_WORK", session, reason="work started")
        elif item.status != "IN_PROGRESS":
            raise HTTPException(status_code=409, detail="Work item is not eligible to start")
        if item.started_at is None:
            item.started_at = _utcnow()
        item.assigned_user = item.assigned_user or str(session.get("operator") or "")
        item.updated_at = _utcnow()
        finding.assigned_user = finding.assigned_user or item.assigned_user
        if started_now:
            self._maybe_aircraft_status(
                finding, session, status_code="in_maintenance", summary="Work started — aircraft in maintenance"
            )
            self.events.emit(
                session=session,
                event_type=EVENT_WORK_STARTED,
                entity_type="work_item",
                entity_id=item.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Work started on {finding.finding_number}",
                metadata={"notes": payload.notes},
            )
        self.repo.commit()
        self.repo.refresh(item)
        return self.work_out(item)

    def complete_work(self, work_item_id: str, payload: WorkItemCompleteRequest, session: dict[str, Any]) -> WorkItemOut:
        self.authz.require_any(session, PERM_WORK_COMPLETE, PERM_WORK_PERFORM)
        item = self._get_scoped_work(work_item_id, session, for_update=True)
        finding = self._get_scoped_finding(item.finding_id, session)
        self._assert_mutable(finding)
        if item.status == "COMPLETED":
            return self.work_out(item)
        if item.status not in {"IN_PROGRESS"}:
            raise HTTPException(status_code=409, detail="Work item must be in progress to complete")
        assert_work_transition("IN_PROGRESS", "COMPLETED")
        item.status = "COMPLETED"
        item.completed_at = _utcnow()
        item.updated_at = _utcnow()
        if payload.actual_hours is not None:
            item.actual_hours = payload.actual_hours
        self.events.emit(
            session=session,
            event_type=EVENT_WORK_COMPLETED,
            entity_type="work_item",
            entity_id=item.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Work completed on {finding.finding_number}",
            metadata={"notes": payload.notes},
        )
        self.repo.commit()
        self.repo.refresh(item)
        return self.work_out(item)

    def block_work(self, work_item_id: str, payload: WorkItemBlockRequest, session: dict[str, Any]) -> WorkItemOut:
        self.authz.require(session, PERM_WORK_PERFORM)
        item = self._get_scoped_work(work_item_id, session, for_update=True)
        finding = self._get_scoped_finding(item.finding_id, session)
        self._assert_mutable(finding)
        assert_work_transition(item.status, "BLOCKED")
        item.status = "BLOCKED"
        item.updated_at = _utcnow()
        self.events.emit(
            session=session,
            event_type=EVENT_WORK_BLOCKED,
            entity_type="work_item",
            entity_id=item.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Work blocked on {finding.finding_number}",
            metadata={"reason": payload.reason},
        )
        self.repo.commit()
        self.repo.refresh(item)
        return self.work_out(item)

    def add_action(self, work_item_id: str, payload: MaintenanceActionCreate, session: dict[str, Any]) -> MaintenanceActionOut:
        self.authz.require(session, PERM_WORK_PERFORM)
        item = self._get_scoped_work(work_item_id, session)
        finding = self._get_scoped_finding(item.finding_id, session)
        self._assert_mutable(finding)
        if item.status not in {"IN_PROGRESS", "ASSIGNED", "REJECTED", "COMPLETED", "BLOCKED"}:
            raise HTTPException(status_code=409, detail="Cannot record maintenance action in this status")
        now = payload.performed_at or _utcnow()
        description = payload.action_description.strip()
        actor = str(session.get("operator") or "")
        for existing in self.repo.list_actions(organization_id=finding.organization_id, work_item_id=item.id):
            created = existing.created_at or existing.performed_at
            if (
                existing.technician_username == actor
                and existing.action_description == description
                and created is not None
                and abs((now - created).total_seconds()) <= 8
            ):
                return self.action_out(existing)
        action = MaintenanceAction(
            id=uid(),
            organization_id=finding.organization_id,
            finding_id=finding.id,
            work_item_id=item.id,
            action_description=payload.action_description.strip(),
            troubleshooting=payload.troubleshooting or "",
            corrective_action=payload.corrective_action or "",
            test_performed=payload.test_performed or "",
            test_result=payload.test_result or "",
            measurement_value=payload.measurement_value or "",
            notes=payload.notes or "",
            performed_at=now,
            technician_username=str(session.get("operator") or ""),
            technician_name=self._actor_name(session),
            technician_employee_number=self._employee_number(session),
            is_corrective="true" if payload.is_corrective or finding.status in {"REJECTED", "REWORK"} else "false",
            created_at=_utcnow(),
        )
        self.repo.add(action)
        self.repo.flush()
        event_type = EVENT_CORRECTIVE_ACTION_ADDED if _truthy(action.is_corrective) else EVENT_MAINTENANCE_ACTION_ADDED
        self.events.emit(
            session=session,
            event_type=event_type,
            entity_type="maintenance_action",
            entity_id=action.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Maintenance action recorded on {finding.finding_number}",
            after={"action": payload.action_description[:200]},
        )
        self.repo.commit()
        self.repo.refresh(action)
        return self.action_out(action)

    def add_reference(self, payload: TechnicalReferenceCreate, session: dict[str, Any]) -> TechnicalReferenceOut:
        self.authz.require_any(session, PERM_REFERENCE_ADD, PERM_WORK_EDIT, PERM_WORK_PERFORM, PERM_FINDING_EDIT)
        org_id = self._org_id(session)
        ref_type = payload.reference_type.upper()
        if ref_type not in REFERENCE_TYPES:
            raise HTTPException(status_code=400, detail="Invalid reference type")
        finding_id = payload.finding_id
        work_item_id = payload.work_item_id
        if work_item_id:
            item = self._get_scoped_work(work_item_id, session)
            finding = self._get_scoped_finding(item.finding_id, session)
            finding_id = finding.id
        elif finding_id:
            finding = self._get_scoped_finding(finding_id, session)
        else:
            raise HTTPException(status_code=400, detail="finding_id or work_item_id is required")
        if payload.maintenance_action_id:
            action = self._get_scoped_action(payload.maintenance_action_id, session)
            if action.finding_id != finding.id:
                raise HTTPException(status_code=404, detail="Maintenance action not found")
        self._assert_mutable(finding)
        row = TechnicalReference(
            organization_id=org_id,
            finding_id=finding.id,
            work_item_id=work_item_id,
            maintenance_action_id=payload.maintenance_action_id,
            reference_type=ref_type,
            document_number=payload.document_number.strip(),
            title=payload.title or "",
            revision=payload.revision or "",
            section=payload.section or "",
            task_number=payload.task_number or "",
            page_paragraph=payload.page_paragraph or "",
            source=payload.source or "operator",
            added_by=str(session.get("operator") or ""),
            added_at=_utcnow(),
        )
        self.repo.add(row)
        self.repo.flush()
        self.events.emit(
            session=session,
            event_type=EVENT_REFERENCE_ADDED,
            entity_type="reference",
            entity_id=row.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Reference {ref_type} {row.document_number} rev {row.revision} added",
            after={"reference_type": ref_type, "document_number": row.document_number, "revision": row.revision},
        )
        self.repo.commit()
        self.repo.refresh(row)
        return self.ref_out(row)

    def add_attachment(self, payload: AttachmentCreate, session: dict[str, Any]) -> AttachmentOut:
        self.authz.require_any(session, PERM_ATTACHMENT_ADD, PERM_WORK_PERFORM, PERM_FINDING_EDIT)
        org_id = self._org_id(session)
        entity_type = payload.entity_type.strip().lower()
        if entity_type not in {"finding", "work_item", "maintenance_action", "inspection"}:
            raise HTTPException(status_code=400, detail="Invalid attachment entity_type")
        finding: Finding | None = None
        if entity_type == "finding":
            finding = self._get_scoped_finding(payload.entity_id, session)
        elif entity_type == "work_item":
            item = self._get_scoped_work(payload.entity_id, session)
            finding = self._get_scoped_finding(item.finding_id, session)
        elif entity_type == "maintenance_action":
            action = self._get_scoped_action(payload.entity_id, session)
            finding = self._get_scoped_finding(action.finding_id, session)
        else:
            cycle = self.repo.get_inspection(org_id, payload.entity_id)
            if cycle is None or cycle.organization_id != org_id:
                raise HTTPException(status_code=404, detail="Inspection not found")
            finding = self._get_scoped_finding(cycle.finding_id, session)
        if finding is not None:
            self._assert_mutable(finding)
        row = OpsAttachment(
            organization_id=org_id,
            entity_type=entity_type,
            entity_id=payload.entity_id,
            filename=payload.filename.strip(),
            file_type=(payload.file_type or "other").strip(),
            storage_path=payload.storage_path or "",
            uploaded_by=str(session.get("operator") or ""),
            uploaded_at=_utcnow(),
            description=payload.description or "",
        )
        self.repo.add(row)
        self.repo.flush()
        self.events.emit(
            session=session,
            event_type=EVENT_ATTACHMENT_ADDED,
            entity_type="attachment",
            entity_id=row.id,
            finding_id=finding.id if finding else None,
            aircraft_id=finding.aircraft_id if finding else None,
            summary=f"Attachment {row.filename} added",
            metadata={"file_type": row.file_type},
        )
        self.repo.commit()
        self.repo.refresh(row)
        return self.att_out(row)

    def sign_work(self, work_item_id: str, payload: WorkItemSignRequest, session: dict[str, Any]) -> SignatureOut:
        self.authz.require(session, PERM_WORK_SIGN)
        if not payload.confirm:
            raise HTTPException(status_code=400, detail="Sign-off requires confirm=true")
        item, finding = self._lock_finding_work(work_item_id, session)
        self._assert_mutable(finding)
        if item.status in {"AWAITING_INSPECTION", "CLOSED"} or finding.status in {"AWAITING_INSPECTION", "CLOSED"}:
            raise HTTPException(
                status_code=409,
                detail="Work item is already signed and awaiting inspection"
                if finding.status != "CLOSED"
                else "Finding is already closed",
            )
        pending = self.repo.list_inspections(
            organization_id=finding.organization_id, work_item_id=item.id, status="SUBMITTED"
        )
        if pending:
            raise HTTPException(status_code=409, detail="Work item is already awaiting inspection")
        if finding.status not in {"IN_WORK", "REWORK"}:
            raise HTTPException(status_code=409, detail="Finding is not eligible for technician sign-off")
        if item.status == "IN_PROGRESS":
            assert_work_transition("IN_PROGRESS", "COMPLETED")
            item.status = "COMPLETED"
            item.completed_at = item.completed_at or _utcnow()
        if item.status != "COMPLETED":
            raise HTTPException(status_code=409, detail="Work item is not eligible for technician sign-off")
        actions = self.repo.list_actions(organization_id=finding.organization_id, work_item_id=item.id)
        if not actions:
            raise HTTPException(status_code=409, detail="At least one maintenance action is required before sign-off")
        refs = [
            r
            for r in self.repo.list_references(organization_id=finding.organization_id)
            if r.work_item_id == item.id or r.finding_id == finding.id
        ]
        if not refs:
            raise HTTPException(status_code=409, detail="At least one technical reference is required before sign-off")
        if not (item.title or "").strip():
            raise HTTPException(status_code=409, detail="Work item title is required")
        snapshot = self.eligibility.require_technician_signoff(
            session,
            organization_id=finding.organization_id,
            facility_id=finding.facility_id,
            role_snapshot=self._role_snapshot(session),
        )
        revision = int(item.sign_revision or 0) + 1
        statement = (payload.statement or "").strip() or SIGN_STATEMENT
        now = _utcnow()
        canonical = dumps(
            {
                "work_item_id": item.id,
                "finding_id": finding.id,
                "revision": revision,
                "username": session.get("operator"),
                "statement": statement,
                "status": item.status,
                "signed_at": now.isoformat(),
            }
        )
        signature = OpsSignature(
            organization_id=finding.organization_id,
            user_id=snapshot.user_id or str(session.get("operator") or ""),
            username=str(session.get("operator") or ""),
            display_name_snapshot=snapshot.display_name or self._actor_name(session),
            employee_number_snapshot=snapshot.employee_number or self._employee_number(session),
            role_snapshot=snapshot.role or self._role_snapshot(session),
            statement=statement,
            purpose="technician",
            work_item_id=item.id,
            finding_id=finding.id,
            record_revision=revision,
            signature_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            authorization_snapshot=snapshot.as_text(),
            signed_at=now,
        )
        try:
            self.repo.add(signature)
            self.repo.flush()
            item.sign_revision = revision
            item.status = "AWAITING_INSPECTION"
            item.updated_at = now
            cycle = InspectionCycle(
                organization_id=finding.organization_id,
                finding_id=finding.id,
                work_item_id=item.id,
                cycle_number=self.repo.next_inspection_cycle(item.id),
                status="SUBMITTED",
                technician_signature_id=signature.id,
                submitted_at=now,
            )
            self.repo.add(cycle)
            self.repo.flush()
            self._transition_finding(finding, "AWAITING_INSPECTION", session, reason="technician signed")
            self._maybe_aircraft_status(
                finding, session, status_code="awaiting_inspection", summary="Submitted to quality"
            )
            self.events.emit(
                session=session,
                event_type=EVENT_TECHNICIAN_SIGNED,
                entity_type="signature",
                entity_id=signature.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Technician signed {finding.finding_number} revision {revision}",
                after={"revision": revision, "hash": signature.signature_hash},
            )
            self.events.emit(
                session=session,
                event_type=EVENT_INSPECTION_SUBMITTED,
                entity_type="inspection",
                entity_id=cycle.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Submitted to quality — cycle {cycle.cycle_number}",
            )
            self.repo.commit()
        except IntegrityError:
            self.repo.rollback()
            raise HTTPException(status_code=409, detail="Work item is already awaiting inspection") from None
        except OperationalError as exc:
            self.repo.rollback()
            if _is_busy_db(exc):
                raise HTTPException(status_code=409, detail="Work item is already awaiting inspection") from None
            raise
        except IllegalFindingTransition:
            self.repo.rollback()
            raise HTTPException(status_code=409, detail="Finding is not eligible for technician sign-off") from None
        self.repo.refresh(signature)
        return self.sig_out(signature)

    def list_inspections(self, session: dict[str, Any], **filters: Any) -> list[InspectionCycleOut]:
        self.authz.require_any(session, PERM_INSPECTION_READ, PERM_INSPECTION_VIEW, PERM_FINDING_READ)
        org_id = self._org_id(session)
        rows = self.repo.list_inspections(organization_id=org_id, **filters)
        return [self.inspection_out(r) for r in rows]

    def get_inspection(self, inspection_id: str, session: dict[str, Any]) -> dict[str, Any]:
        self.authz.require_any(session, PERM_INSPECTION_READ, PERM_INSPECTION_VIEW, PERM_FINDING_READ)
        org_id = self._org_id(session)
        row = self.repo.get_inspection(org_id, inspection_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Inspection not found")
        detail = self.get_finding(row.finding_id, session)
        return {"inspection": self.inspection_out(row), "detail": detail}

    def _decide_inspection(self, inspection_id: str, payload: InspectionDecisionRequest, session: dict[str, Any], *, accept: bool) -> InspectionCycleOut:
        if not payload.confirm:
            raise HTTPException(status_code=400, detail="Inspection decision requires confirm=true")
        if not accept and not (payload.rejection_reason or "").strip():
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        org_id = self._org_id(session)
        try:
            cycle = self.repo.get_inspection(org_id, inspection_id, for_update=True)
        except OperationalError as exc:
            self.repo.rollback()
            if _is_busy_db(exc):
                decided = self.repo.get_inspection(org_id, inspection_id)
                if decided is not None and decided.organization_id == org_id:
                    if accept and decided.status == "ACCEPTED":
                        return self.inspection_out(decided)
                    if not accept and decided.status == "REJECTED":
                        return self.inspection_out(decided)
                raise HTTPException(
                    status_code=409,
                    detail="Inspection decision is already in progress. Retry the same request.",
                ) from None
            raise
        if cycle is None or cycle.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Inspection not found")
        perm = PERM_INSPECTION_ACCEPT if accept else PERM_INSPECTION_REJECT
        self.authz.require(session, perm)
        item, finding = self._lock_finding_work(cycle.work_item_id, session)
        self.repo.refresh(cycle)
        if cycle.finding_id != finding.id:
            raise HTTPException(status_code=404, detail="Inspection not found")
        if accept and cycle.status == "ACCEPTED":
            return self.inspection_out(cycle)
        if not accept and cycle.status == "REJECTED":
            return self.inspection_out(cycle)
        if cycle.status != "SUBMITTED":
            raise HTTPException(status_code=409, detail="Inspection cycle is not pending")
        if finding.status != "AWAITING_INSPECTION":
            raise HTTPException(status_code=409, detail="Finding is not awaiting inspection")
        actor = str(session.get("operator") or "")
        technician_username = ""
        if cycle.technician_signature_id:
            tech_sig = self.repo.get_signature(org_id, cycle.technician_signature_id)
            if tech_sig is not None and tech_sig.organization_id == org_id:
                technician_username = tech_sig.username
        organization = self.org.repo.get_organization(org_id)
        snapshot = self.eligibility.require_inspector_decision(
            session,
            organization_id=org_id,
            facility_id=finding.facility_id,
            role_snapshot=self._role_snapshot(session),
            technician_username=technician_username,
            assigned_user=item.assigned_user,
            independence_required=independent_inspection_required(organization),
        )
        now = _utcnow()
        purpose = "inspector_accept" if accept else "inspector_reject"
        statement = INSPECT_ACCEPT_STATEMENT if accept else payload.rejection_reason.strip()
        canonical = dumps(
            {
                "inspection_id": cycle.id,
                "cycle": cycle.cycle_number,
                "accept": accept,
                "username": actor,
                "signed_at": now.isoformat(),
            }
        )
        signature = OpsSignature(
            organization_id=org_id,
            user_id=snapshot.user_id or actor,
            username=actor,
            display_name_snapshot=snapshot.display_name or self._actor_name(session),
            employee_number_snapshot=snapshot.employee_number or self._employee_number(session),
            role_snapshot=snapshot.role or self._role_snapshot(session),
            statement=statement,
            purpose=purpose,
            work_item_id=item.id,
            finding_id=finding.id,
            inspection_cycle_id=cycle.id,
            record_revision=int(cycle.cycle_number or 1),
            signature_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            authorization_snapshot=snapshot.as_text(),
            signed_at=now,
        )
        try:
            self.repo.add(signature)
            self.repo.flush()
            cycle.inspector_username = actor
            cycle.inspector_name_snapshot = snapshot.display_name or self._actor_name(session)
            cycle.inspector_employee_number = snapshot.employee_number or self._employee_number(session)
            cycle.inspector_signature_id = signature.id
            cycle.notes = payload.notes or ""
            cycle.decided_at = now
            if accept:
                cycle.status = "ACCEPTED"
                item.status = "CLOSED"
                item.updated_at = now
                self._cancel_stale_submitted_cycles(
                    finding,
                    keep_id=cycle.id,
                    now=now,
                    note="Cancelled because a later inspection cycle was accepted.",
                )
                self.events.emit(
                    session=session,
                    event_type=EVENT_INSPECTION_ACCEPTED,
                    entity_type="inspection",
                    entity_id=cycle.id,
                    finding_id=finding.id,
                    aircraft_id=finding.aircraft_id,
                    summary=f"Inspection accepted for {finding.finding_number} cycle {cycle.cycle_number}",
                )
                remaining = [
                    w
                    for w in self.repo.list_work_items(organization_id=org_id, finding_id=finding.id, limit=50)
                    if w.id != item.id and w.status not in {"CLOSED"}
                ]
                if remaining:
                    finding.updated_at = now
                else:
                    self._close_finding(
                        finding,
                        session,
                        statement=f"Closed after accepted inspection cycle {cycle.cycle_number}.",
                        skip_gate=True,
                    )
            else:
                cycle.status = "REJECTED"
                cycle.rejection_reason = payload.rejection_reason.strip()
                item.status = "REJECTED"
                item.updated_at = now
                if finding.status == "AWAITING_INSPECTION":
                    self._transition_finding(
                        finding, "REJECTED", session, reason=cycle.rejection_reason
                    )
                self.events.emit(
                    session=session,
                    event_type=EVENT_INSPECTION_REJECTED,
                    entity_type="inspection",
                    entity_id=cycle.id,
                    finding_id=finding.id,
                    aircraft_id=finding.aircraft_id,
                    summary=f"Inspection rejected for {finding.finding_number} cycle {cycle.cycle_number}",
                    metadata={"reason": cycle.rejection_reason},
                )
            self.repo.commit()
        except (IntegrityError, OperationalError) as exc:
            self.repo.rollback()
            decided = self.repo.get_inspection(org_id, inspection_id)
            if decided is not None and decided.organization_id == org_id:
                if accept and decided.status == "ACCEPTED":
                    return self.inspection_out(decided)
                if not accept and decided.status == "REJECTED":
                    return self.inspection_out(decided)
            if isinstance(exc, OperationalError) and _is_busy_db(exc):
                raise HTTPException(
                    status_code=409,
                    detail="Inspection decision is already in progress. Retry the same request.",
                ) from None
            raise HTTPException(status_code=409, detail="Inspection cycle already decided") from None
        self.repo.refresh(cycle)
        return self.inspection_out(cycle)

    def accept_inspection(self, inspection_id: str, payload: InspectionDecisionRequest, session: dict[str, Any]) -> InspectionCycleOut:
        return self._decide_inspection(inspection_id, payload, session, accept=True)

    def reject_inspection(self, inspection_id: str, payload: InspectionDecisionRequest, session: dict[str, Any]) -> InspectionCycleOut:
        return self._decide_inspection(inspection_id, payload, session, accept=False)

    def _close_finding(self, finding: Finding, session: dict[str, Any], *, statement: str, skip_gate: bool = False) -> TechnicalRecord:
        if not skip_gate:
            items = self.repo.list_work_items(organization_id=finding.organization_id, finding_id=finding.id, limit=50)
            if any(i.status != "CLOSED" for i in items):
                raise HTTPException(status_code=409, detail="All work items must be closed before finding closure")
            inspections = self.repo.list_inspections(organization_id=finding.organization_id, finding_id=finding.id)
            submitted = [i for i in inspections if i.status == "SUBMITTED"]
            if submitted:
                raise HTTPException(status_code=409, detail="Open inspection cycles remain")
            accepted = [i for i in inspections if i.status == "ACCEPTED"]
            if not accepted:
                raise HTTPException(status_code=409, detail="An accepted inspection is required to close")
        now = _utcnow()
        existing = self.repo.get_technical_record_for_finding(finding.organization_id, finding.id)
        is_reclose = existing is not None or int(getattr(finding, "reopen_count", 0) or 0) > 0
        self._transition_finding(
            finding, "CLOSED", session, reason=statement, inspection_accepted=True
        )
        if not getattr(finding, "original_closed_at", None):
            finding.original_closed_at = now
            finding.original_closed_by = str(session.get("operator") or "")
            finding.original_closure_statement = statement
        finding.closed_at = now
        finding.closed_by = str(session.get("operator") or "")
        finding.closure_statement = statement
        finding.immutable = "true"
        finding.updated_at = now
        self._cancel_stale_submitted_cycles(
            finding,
            keep_id=None,
            now=now,
            note="Cancelled on finding closure.",
        )
        snapshot = self._build_record_snapshot(finding, session, statement)
        if is_reclose and existing is not None:
            latest = self.repo.latest_technical_record_revision(finding.organization_id, finding.id)
            next_rev = int(latest.revision if latest is not None else 1) + 1
            revision = TechnicalRecordRevision(
                organization_id=finding.organization_id,
                finding_id=finding.id,
                technical_record_id=existing.id,
                revision=next_rev,
                record_number=f"{existing.record_number}-R{next_rev}",
                snapshot_json=json.dumps(snapshot, default=str),
                closed_by=finding.closed_by,
                closed_at=now,
                created_at=now,
            )
            self.repo.add(revision)
            self.repo.flush()
            self.events.emit(
                session=session,
                event_type=EVENT_FINDING_RECLOSED,
                entity_type="finding",
                entity_id=finding.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Finding {finding.finding_number} closed after reopen (revision {next_rev})",
            )
            self.events.emit(
                session=session,
                event_type=EVENT_TECHNICAL_RECORD_REVISION_CREATED,
                entity_type="technical_record",
                entity_id=revision.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Technical record revision {next_rev} created for {finding.finding_number}",
                metadata={"revision": next_rev, "supersedes": latest.id if latest else existing.id},
            )
            record = existing
        else:
            record = TechnicalRecord(
                organization_id=finding.organization_id,
                facility_id=finding.facility_id,
                aircraft_id=finding.aircraft_id,
                finding_id=finding.id,
                record_number=self.numbers.next_record_number(finding.organization_id, finding.finding_number),
                snapshot_json=json.dumps(snapshot, default=str),
                closed_by=finding.closed_by,
                closed_at=now,
                created_at=now,
            )
            self.repo.add(record)
            self.repo.flush()
            revision = TechnicalRecordRevision(
                organization_id=finding.organization_id,
                finding_id=finding.id,
                technical_record_id=record.id,
                revision=1,
                record_number=record.record_number,
                snapshot_json=record.snapshot_json,
                closed_by=record.closed_by,
                closed_at=now,
                created_at=now,
            )
            self.repo.add(revision)
            self.repo.flush()
            self.events.emit(
                session=session,
                event_type=EVENT_TECHNICAL_RECORD_CREATED,
                entity_type="technical_record",
                entity_id=record.id,
                finding_id=finding.id,
                aircraft_id=finding.aircraft_id,
                summary=f"Technical record {record.record_number} created",
            )
        open_others = [
            f
            for f in self.repo.list_findings(
                organization_id=finding.organization_id, aircraft_id=finding.aircraft_id, limit=50
            )
            if f.id != finding.id and f.status not in {"CLOSED", "CANCELLED"}
        ]
        if not open_others:
            self._maybe_aircraft_status(finding, session, status_code="released", summary="Aircraft released after closure")
        return record

    def _build_record_snapshot(self, finding: Finding, session: dict[str, Any], statement: str) -> dict[str, Any]:
        org_id = finding.organization_id
        items = self.repo.list_work_items(organization_id=org_id, finding_id=finding.id, limit=200)
        actions = self.repo.list_actions(organization_id=org_id, finding_id=finding.id)
        refs = [r for r in self.repo.list_references(organization_id=org_id) if r.finding_id == finding.id]
        atts = [a for a in self.repo.list_attachments(organization_id=org_id) if a.entity_id in {finding.id, *[i.id for i in items]}]
        sigs = self.repo.list_signatures(organization_id=org_id, finding_id=finding.id)
        inspections = self.repo.list_inspections(organization_id=org_id, finding_id=finding.id)
        aircraft = self.fleet.get_aircraft(finding.aircraft_id)
        organization = self.org.repo.get_organization(finding.organization_id)
        return {
            "schema": "aviopec.technical_record.v1",
            "immutable": True,
            "inspection_policy": {
                "independent_inspection_required": independent_inspection_required(organization),
                "independence_rule": (
                    "When enabled, the technician who performed or signed the work cannot accept or reject it."
                ),
            },
            "aircraft": {
                "id": finding.aircraft_id,
                "registration": self._registration(finding.aircraft_id),
                "serial_number": aircraft.serial_number if aircraft else "",
                "manufacturer_serial": aircraft.manufacturer_serial if aircraft else "",
            },
            "finding": self.finding_out(finding).model_dump(mode="json"),
            "work_items": [self.work_out(i).model_dump(mode="json") for i in items],
            "maintenance_actions": [self.action_out(a).model_dump(mode="json") for a in actions],
            "references": [self.ref_out(r).model_dump(mode="json") for r in refs],
            "attachments": [self.att_out(a).model_dump(mode="json") for a in atts],
            "signatures": [self.sig_out(s).model_dump(mode="json") for s in sigs],
            "inspections": [self.inspection_out(i).model_dump(mode="json") for i in inspections],
            "rework_cycles": [self.inspection_out(i).model_dump(mode="json") for i in inspections if i.status == "REJECTED"],
            "closure": {
                "closed_by": finding.closed_by,
                "closed_at": finding.closed_at.isoformat() if finding.closed_at else None,
                "closure_statement": statement,
                "final_status": "CLOSED",
                "inspection_status": "ACCEPTED" if any(i.status == "ACCEPTED" for i in inspections) else "UNKNOWN",
                "original_closed_by": getattr(finding, "original_closed_by", None) or finding.closed_by,
                "original_closed_at": (
                    finding.original_closed_at.isoformat()
                    if getattr(finding, "original_closed_at", None)
                    else (finding.closed_at.isoformat() if finding.closed_at else None)
                ),
                "original_closure_statement": getattr(finding, "original_closure_statement", None)
                or statement,
                "reopen_count": int(getattr(finding, "reopen_count", 0) or 0),
                "reopen_reason": getattr(finding, "reopen_reason", None) or "",
            },
        }

    def close_finding(self, finding_id: str, payload: FindingCloseRequest, session: dict[str, Any]) -> TechnicalRecordOut:
        self.authz.require(session, PERM_FINDING_CLOSE)
        finding = self._get_scoped_finding(finding_id, session, for_update=True)
        finding.updated_at = _utcnow()
        self.repo.flush()
        self.repo.refresh(finding)
        if finding.status == "CLOSED":
            record = self.repo.get_technical_record_for_finding(finding.organization_id, finding.id)
            if record:
                return self.record_out(record)
        try:
            self._close_finding(finding, session, statement=payload.closure_statement.strip())
            self.repo.commit()
        except (IntegrityError, OperationalError) as exc:
            self.repo.rollback()
            finding = self._get_scoped_finding(finding_id, session)
            record = self.repo.get_technical_record_for_finding(finding.organization_id, finding.id)
            if finding.status == "CLOSED" and record is not None:
                return self.record_out(record)
            if isinstance(exc, OperationalError) and _is_busy_db(exc):
                raise HTTPException(
                    status_code=409,
                    detail="Finding close is already in progress. Retry the same request.",
                ) from None
            raise HTTPException(status_code=409, detail="Finding is already closed") from None
        record = self.repo.get_technical_record_for_finding(finding.organization_id, finding.id)
        if record is None:
            raise HTTPException(status_code=500, detail="Technical record was not created")
        return self.record_out(record)

    def cancel_finding(self, finding_id: str, payload: FindingCancelRequest, session: dict[str, Any]) -> FindingOut:
        self.authz.require(session, PERM_FINDING_CLOSE)
        finding = self._get_scoped_finding(finding_id, session, for_update=True)
        self._assert_mutable(finding)
        if finding.status not in {"OPEN", "ASSIGNED", "IN_WORK", "REJECTED", "REWORK", "REOPENED"}:
            raise HTTPException(status_code=409, detail="Finding cannot be cancelled in its current status")
        self._transition_finding(finding, "CANCELLED", session, reason=payload.reason)
        finding.immutable = "true"
        finding.closed_at = _utcnow()
        finding.closed_by = str(session.get("operator") or "")
        finding.closure_statement = payload.reason
        self.repo.commit()
        self.repo.refresh(finding)
        return self.finding_out(finding)

    def reopen_finding(self, finding_id: str, payload: FindingReopenRequest, session: dict[str, Any]) -> FindingOut:
        self.authz.require(session, PERM_FINDING_REOPEN)
        finding = self._get_scoped_finding(finding_id, session, for_update=True)
        finding.updated_at = _utcnow()
        self.repo.flush()
        self.repo.refresh(finding)
        if finding.status != "CLOSED":
            raise HTTPException(status_code=409, detail="Only CLOSED findings can be reopened")
        reason = payload.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="Reopen reason is required")
        ctx = self.eligibility.load(session, finding.organization_id)
        self.eligibility.require_active_personnel(ctx)
        self.eligibility.require_facility_access(ctx, finding.facility_id)
        if not getattr(finding, "original_closed_at", None):
            finding.original_closed_at = finding.closed_at
            finding.original_closed_by = finding.closed_by
            finding.original_closure_statement = finding.closure_statement
        self._transition_finding(finding, "REOPENED", session, reason=reason)
        finding.immutable = "false"
        finding.reopen_count = int(getattr(finding, "reopen_count", 0) or 0) + 1
        finding.reopen_reason = reason
        finding.reopened_at = _utcnow()
        finding.reopened_by = str(session.get("operator") or "")
        finding.updated_at = _utcnow()
        seq = self.repo.next_work_sequence(finding.id)
        work = WorkItem(
            organization_id=finding.organization_id,
            finding_id=finding.id,
            sequence_number=seq,
            title=f"Reopened work — {finding.finding_number}",
            instructions=reason,
            status="OPEN",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add(work)
        self.repo.flush()
        self.events.emit(
            session=session,
            event_type=EVENT_FINDING_REOPENED,
            entity_type="finding",
            entity_id=finding.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"Finding {finding.finding_number} reopened",
            metadata={"reason": reason, "original_closed_by": finding.original_closed_by},
            before={"status": "CLOSED", "closure_statement": finding.original_closure_statement},
            after={"status": "REOPENED", "reopen_count": finding.reopen_count},
        )
        self.events.emit(
            session=session,
            event_type=EVENT_WORK_ITEM_CREATED,
            entity_type="work_item",
            entity_id=work.id,
            finding_id=finding.id,
            aircraft_id=finding.aircraft_id,
            summary=f"New work opened after reopen of {finding.finding_number}",
        )
        self.repo.commit()
        self.repo.refresh(finding)
        return self.finding_out(finding)

    def amend_record(self, record_id: str, payload: RecordAmendRequest, session: dict[str, Any]) -> TechnicalRecordOut:
        self.authz.require(session, PERM_RECORD_AMEND)
        org_id = self._org_id(session)
        row = self.repo.get_technical_record(org_id, record_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Technical record not found")
        reason = payload.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="Amendment reason is required")
        finding = self.repo.get_finding(row.finding_id)
        snap = self.eligibility.require_record_amend(
            session,
            organization_id=org_id,
            facility_id=finding.facility_id if finding else None,
            role_snapshot="records",
        )
        latest = self.repo.latest_technical_record_revision(org_id, row.finding_id)
        revision = int(payload.revision or (latest.revision if latest is not None else 1))
        actor = str(session.get("operator") or "")
        field_path = payload.field_path or "notes"
        amended_value = payload.amended_value.strip()
        now = _utcnow()
        for existing in self.repo.list_amendments(org_id, row.id):
            if (
                existing.actor_username == actor
                and existing.field_path == field_path
                and existing.amended_value == amended_value
                and existing.reason == reason
                and existing.occurred_at is not None
                and abs((now - existing.occurred_at).total_seconds()) <= 8
            ):
                return self.record_out(row)
        original = ""
        try:
            snapshot = json.loads(row.snapshot_json or "{}")
            if isinstance(snapshot, dict):
                original = json.dumps(snapshot.get("closure") or snapshot.get("notes") or "", default=str)
        except json.JSONDecodeError:
            original = row.snapshot_json[:500]
        amendment = RecordAmendment(
            organization_id=org_id,
            technical_record_id=row.id,
            finding_id=row.finding_id,
            revision=revision,
            field_path=field_path,
            original_value=original[:8000],
            amended_value=amended_value,
            reason=reason,
            actor_username=actor,
            actor_user_id=str(session.get("user_id") or snap.user_id or ""),
            occurred_at=now,
        )
        self.repo.add(amendment)
        self.repo.flush()
        finding = self.repo.get_finding(row.finding_id)
        self.events.emit(
            session=session,
            event_type=EVENT_RECORD_AMENDED,
            entity_type="technical_record",
            entity_id=row.id,
            finding_id=row.finding_id,
            aircraft_id=finding.aircraft_id if finding else row.aircraft_id,
            summary=f"Technical record {row.record_number} amended",
            metadata={"reason": reason, "field_path": amendment.field_path, "revision": revision},
            before={"original_value": amendment.original_value},
            after={"amended_value": amendment.amended_value},
        )
        self.repo.commit()
        self.repo.refresh(row)
        return self.record_out(row)

    def list_records(self, session: dict[str, Any], *, aircraft_id: str | None = None) -> list[TechnicalRecordOut]:
        self.authz.require(session, PERM_RECORD_VIEW)
        org_id = self._org_id(session)
        if aircraft_id:
            aircraft = self.fleet.get_aircraft(aircraft_id)
            if aircraft is None or aircraft.organization_id != org_id:
                raise HTTPException(status_code=404, detail="Aircraft not found")
        rows = self.repo.list_technical_records(organization_id=org_id, aircraft_id=aircraft_id)
        return [self.record_out(r) for r in rows]

    def get_record(self, record_id: str, session: dict[str, Any]) -> TechnicalRecordOut:
        self.authz.require(session, PERM_RECORD_VIEW)
        org_id = self._org_id(session)
        row = self.repo.get_technical_record(org_id, record_id)
        if row is None or row.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Technical record not found")
        return self.record_out(row)

    def list_events(self, session: dict[str, Any], **filters: Any) -> list[OperationalEventOut]:
        self.authz.require_any(session, PERM_TIMELINE_VIEW, PERM_FINDING_READ, PERM_FINDING_VIEW)
        org_id = self._org_id(session)
        aircraft_id = filters.get("aircraft_id")
        if aircraft_id:
            aircraft = self.fleet.get_aircraft(str(aircraft_id))
            if aircraft is None or aircraft.organization_id != org_id:
                raise HTTPException(status_code=404, detail="Aircraft not found")
        rows = self.repo.list_events(organization_id=org_id, **filters)
        return [self.event_out(r) for r in rows]

    def aircraft_timeline(
        self,
        aircraft_id: str,
        session: dict[str, Any],
        *,
        category: str | None = None,
        event_type: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[OperationalEventOut]:
        self.authz.require(session, PERM_TIMELINE_VIEW)
        org_id = self._org_id(session)
        aircraft = self.fleet.get_aircraft(aircraft_id)
        if aircraft is None or aircraft.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Aircraft not found")
        rows = self.repo.list_events(
            organization_id=org_id,
            aircraft_id=aircraft_id,
            category=category,
            event_type=event_type,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
            newest_first=True,
        )
        # Latest window, displayed oldest→newest so recent operational events are not clipped.
        return [self.event_out(r) for r in reversed(rows)]

    def get_work_item(self, work_item_id: str, session: dict[str, Any]) -> WorkItemOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW, PERM_WORK_PERFORM)
        return self.work_out(self._get_scoped_work(work_item_id, session))

    def get_action(self, action_id: str, session: dict[str, Any]) -> MaintenanceActionOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW, PERM_WORK_PERFORM)
        return self.action_out(self._get_scoped_action(action_id, session))

    def get_reference(self, reference_id: str, session: dict[str, Any]) -> TechnicalReferenceOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        return self.ref_out(self._get_scoped_reference(reference_id, session))

    def get_attachment(self, attachment_id: str, session: dict[str, Any]) -> AttachmentOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        return self.att_out(self._get_scoped_attachment(attachment_id, session))

    def get_signature(self, signature_id: str, session: dict[str, Any]) -> SignatureOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW, PERM_INSPECTION_READ)
        return self.sig_out(self._get_scoped_signature(signature_id, session))

    def dashboard(self, session: dict[str, Any]) -> DashboardOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        org_id = self._org_id(session)
        me = self.me(session)
        username = str(session.get("operator") or "")
        role = me.aviopec_role
        findings = self.repo.list_findings(organization_id=org_id, limit=200)
        items = self.repo.list_work_items(organization_id=org_id, limit=300)
        inspections = self.repo.list_inspections(organization_id=org_id, limit=200)
        finding_outs = [self.finding_out(f) for f in findings]
        work_outs = [self.work_out(i) for i in items]
        insp_outs = [self.inspection_out(i) for i in inspections]
        mine = [w for w in work_outs if w.assigned_user == username]
        assigned = [f for f in finding_outs if f.assigned_user == username]
        in_progress = [w for w in mine if w.status == "IN_PROGRESS"]
        rejected = [w for w in mine if w.status == "REJECTED"]
        due = [f for f in finding_outs if f.priority in {"CRITICAL", "AOG", "HIGH"} and f.status not in {"CLOSED", "CANCELLED"}]
        awaiting = [i for i in insp_outs if i.status == "SUBMITTED"]
        reinspection = [i for i in awaiting if int(i.cycle_number or 1) > 1]
        accepted = [i for i in insp_outs if i.status == "ACCEPTED"][:10]
        recently_rejected = [i for i in insp_outs if i.status == "REJECTED"][:10]
        open_f = [f for f in finding_outs if f.status not in {"CLOSED", "CANCELLED"}]
        unassigned = [f for f in open_f if not f.assigned_user]
        blocked = [w for w in work_outs if w.status == "BLOCKED"]
        aog = [f for f in open_f if f.priority == "AOG" or f.operational_impact == "AOG"]
        workload = [{"username": u, "open_items": c} for u, c in self.repo.workload_counts(org_id)]
        summary = {
            "open_findings": len(open_f),
            "awaiting_inspection": len(awaiting),
            "rejected": len([f for f in finding_outs if f.status == "REJECTED"]),
            "closed": self.repo.count_findings(organization_id=org_id, status="CLOSED"),
        }
        return DashboardOut(
            role=role,
            my_work=mine,
            assigned_findings=assigned,
            in_progress=in_progress,
            rejected=rejected,
            due_priority=due,
            awaiting_inspection=awaiting,
            reinspection=reinspection,
            recently_accepted=accepted,
            recently_rejected=recently_rejected,
            open_findings=open_f,
            unassigned=unassigned,
            blocked=blocked,
            aog_critical=aog,
            workload=workload,
            summary=summary,
        )

    def ai_assist(self, payload: AiAssistRequest, session: dict[str, Any]) -> AiAssistOut:
        self.authz.require_any(session, PERM_FINDING_READ, PERM_FINDING_VIEW)
        org_id = self._org_id(session)
        text = payload.text.strip()
        ata_guess: list[str] = []
        lowered = text.lower()
        if "wx" in lowered or "weather" in lowered or "mfd" in lowered or "display" in lowered:
            ata_guess.append("46")
        if "engine" in lowered:
            ata_guess.append("72")
        if "landing gear" in lowered or "gear" in lowered:
            ata_guess.append("32")
        finding = None
        if payload.finding_id:
            finding = self._get_scoped_finding(payload.finding_id, session)
            if finding.ata_chapter:
                ata_guess.insert(0, finding.ata_chapter)
        ata = next((a for a in ata_guess if a), "")
        similar = self.repo.similar_findings(
            organization_id=org_id,
            ata_chapter=ata,
            text=text,
            exclude_id=finding.id if finding else None,
            limit=5,
        )
        refs = [
            r
            for r in self.repo.list_references(organization_id=org_id)
            if ata and ata in (r.section or r.document_number or r.task_number)
        ][:8]
        actions = []
        for s in similar:
            actions.extend(self.repo.list_actions(organization_id=org_id, finding_id=s.id)[:2])
        notes = [
            "Possible ATA values are heuristic suggestions from text and prior tenant records.",
            "Only stored tenant references and maintenance actions are listed — none were generated.",
        ]
        if not similar:
            notes.append("No similar historical findings were found in this organization.")
        if not refs:
            notes.append("No matching technical references exist yet in this tenant.")
        return AiAssistOut(
            disclaimer=AI_DISCLAIMER,
            advisory_only=True,
            possible_ata=list(dict.fromkeys(ata_guess)),
            similar_findings=[self.finding_out(s) for s in similar],
            relevant_procedures=[self.ref_out(r) for r in refs],
            previous_corrective_actions=[self.action_out(a) for a in actions[:8]],
            notes=notes,
        )
