from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from ..aviopec.signer_identity import SessionBoundCertificationRequest


class FindingCreate(BaseModel):
    aircraft_id: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=300)
    description: str = ""
    ata_chapter: str = ""
    aircraft_zone: str = ""
    source: str = "LINE"
    priority: str = "NORMAL"
    severity: str = "MINOR"
    operational_impact: str = "NONE"
    assigned_team: str = ""
    due_date: datetime | None = None
    facility_id: str | None = None


class FindingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = None
    ata_chapter: str | None = None
    aircraft_zone: str | None = None
    priority: str | None = None
    severity: str | None = None
    operational_impact: str | None = None
    due_date: datetime | None = None
    assigned_team: str | None = None


class FindingAssignRequest(BaseModel):
    assigned_user: str = Field(min_length=2, max_length=120)
    assigned_team: str = ""
    work_item_id: str | None = None


class FindingCloseRequest(BaseModel):
    closure_statement: str = Field(min_length=8, max_length=4000)


class FindingCancelRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class FindingReopenRequest(BaseModel):
    reason: str = Field(min_length=8, max_length=4000)


class RecordAmendRequest(SessionBoundCertificationRequest):
    reason: str = Field(min_length=8, max_length=4000)
    amended_value: str = Field(min_length=1, max_length=8000)
    field_path: str = Field(default="notes", max_length=200)
    revision: int | None = Field(default=None, ge=1)


class WorkItemCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    instructions: str = ""
    assigned_user: str | None = None
    assigned_team: str = ""
    estimated_hours: Decimal = Decimal("0.00")


class WorkItemStartRequest(BaseModel):
    notes: str = ""


class WorkItemCompleteRequest(BaseModel):
    actual_hours: Decimal | None = None
    notes: str = ""


class WorkItemBlockRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class WorkItemSignRequest(SessionBoundCertificationRequest):
    statement: str = ""
    confirm: bool = False


class MaintenanceActionCreate(SessionBoundCertificationRequest):
    action_description: str = Field(min_length=3, max_length=8000)
    troubleshooting: str = ""
    corrective_action: str = ""
    test_performed: str = ""
    test_result: str = ""
    measurement_value: str = ""
    notes: str = ""
    performed_at: datetime | None = None
    is_corrective: bool = False


class TechnicalReferenceCreate(BaseModel):
    reference_type: str = Field(min_length=2, max_length=40)
    document_number: str = Field(min_length=1, max_length=120)
    title: str = ""
    revision: str = ""
    section: str = ""
    task_number: str = ""
    page_paragraph: str = ""
    source: str = ""
    finding_id: str | None = None
    work_item_id: str | None = None
    maintenance_action_id: str | None = None


class AttachmentCreate(BaseModel):
    entity_type: str = Field(min_length=2, max_length=40)
    entity_id: str = Field(min_length=2, max_length=80)
    filename: str = Field(min_length=1, max_length=300)
    file_type: str = "other"
    storage_path: str = ""
    description: str = ""


class InspectionDecisionRequest(SessionBoundCertificationRequest):
    notes: str = ""
    confirm: bool = False
    rejection_reason: str = ""


class AiAssistRequest(BaseModel):
    text: str = Field(min_length=3, max_length=4000)
    finding_id: str | None = None
    aircraft_id: str | None = None


class FindingOut(BaseModel):
    id: str
    organization_id: str
    facility_id: str
    aircraft_id: str
    finding_number: str
    title: str
    description: str
    ata_chapter: str
    aircraft_zone: str
    discovered_by: str
    discovered_at: datetime | None
    source: str
    priority: str
    severity: str
    operational_impact: str
    status: str
    assigned_team: str
    assigned_user: str | None
    due_date: datetime | None
    closed_at: datetime | None
    closed_by: str
    closure_statement: str
    original_closed_at: datetime | None = None
    original_closed_by: str = ""
    original_closure_statement: str = ""
    reopen_count: int = 0
    reopen_reason: str = ""
    reopened_at: datetime | None = None
    reopened_by: str = ""
    immutable: bool
    version: int
    created_at: datetime | None
    updated_at: datetime | None
    aircraft_registration: str | None = None
    open_work_items: int = 0


class WorkItemOut(BaseModel):
    id: str
    organization_id: str
    finding_id: str
    sequence_number: int
    title: str
    instructions: str
    assigned_user: str | None
    assigned_team: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    estimated_hours: Decimal
    actual_hours: Decimal
    sign_revision: int
    created_at: datetime | None
    updated_at: datetime | None


class MaintenanceActionOut(BaseModel):
    id: str
    organization_id: str
    finding_id: str
    work_item_id: str
    action_description: str
    troubleshooting: str
    corrective_action: str
    test_performed: str
    test_result: str
    measurement_value: str
    notes: str
    performed_at: datetime | None
    technician_username: str
    technician_name: str
    technician_employee_number: str
    is_corrective: bool
    created_at: datetime | None


class TechnicalReferenceOut(BaseModel):
    id: str
    organization_id: str
    finding_id: str | None
    work_item_id: str | None
    maintenance_action_id: str | None
    reference_type: str
    document_number: str
    title: str
    revision: str
    section: str
    task_number: str
    page_paragraph: str
    source: str
    added_by: str
    added_at: datetime | None


class AttachmentOut(BaseModel):
    id: str
    organization_id: str
    entity_type: str
    entity_id: str
    filename: str
    file_type: str
    storage_path: str
    uploaded_by: str
    uploaded_at: datetime | None
    description: str


class SignatureOut(BaseModel):
    id: str
    organization_id: str
    user_id: str
    username: str
    display_name_snapshot: str
    employee_number_snapshot: str
    role_snapshot: str
    statement: str
    purpose: str
    work_item_id: str | None
    finding_id: str | None
    inspection_cycle_id: str | None
    record_revision: int
    signature_hash: str
    authorization_snapshot: str = ""
    signed_at: datetime | None


class InspectionCycleOut(BaseModel):
    id: str
    organization_id: str
    finding_id: str
    work_item_id: str
    cycle_number: int
    status: str
    technician_signature_id: str | None
    inspector_username: str
    inspector_name_snapshot: str
    inspector_employee_number: str
    inspector_signature_id: str | None
    rejection_reason: str
    notes: str
    submitted_at: datetime | None
    decided_at: datetime | None
    finding_number: str | None = None
    aircraft_id: str | None = None


class FindingTransitionOut(BaseModel):
    id: str
    from_status: str
    to_status: str
    actor_username: str
    reason: str
    occurred_at: datetime | None


class OperationalEventOut(BaseModel):
    id: str
    organization_id: str
    facility_id: str
    actor_user_id: str = ""
    actor_username: str
    event_type: str
    entity_type: str
    entity_id: str
    aircraft_id: str | None
    finding_id: str | None
    category: str
    occurred_at: datetime | None
    before_state: str
    after_state: str
    metadata_json: str
    source: str
    summary: str
    label: str = ""


class RecordAmendmentOut(BaseModel):
    id: str
    technical_record_id: str
    finding_id: str
    revision: int
    field_path: str
    original_value: str
    amended_value: str
    reason: str
    actor_username: str
    occurred_at: datetime | None


class TechnicalRecordRevisionOut(BaseModel):
    id: str
    technical_record_id: str
    finding_id: str
    revision: int
    record_number: str
    snapshot: dict
    closed_by: str
    closed_at: datetime | None
    created_at: datetime | None
    is_latest: bool = False


class TechnicalRecordOut(BaseModel):
    id: str
    organization_id: str
    facility_id: str
    aircraft_id: str
    finding_id: str
    record_number: str
    snapshot: dict
    closed_by: str
    closed_at: datetime | None
    created_at: datetime | None
    revision: int = 1
    latest_revision: int = 1
    amendments: list[RecordAmendmentOut] = Field(default_factory=list)
    revisions: list[TechnicalRecordRevisionOut] = Field(default_factory=list)


class ProfileOut(BaseModel):
    username: str
    first_name: str
    last_name: str
    email: str
    employee_number: str
    aviopec_role: str
    job_title: str
    primary_facility_id: str | None
    personnel_employee_id: str | None
    permissions: list[str]
    session_role: str
    organization_id: str
    facility_id: str


class FindingDetailOut(BaseModel):
    finding: FindingOut
    work_items: list[WorkItemOut]
    maintenance_actions: list[MaintenanceActionOut]
    references: list[TechnicalReferenceOut]
    attachments: list[AttachmentOut]
    signatures: list[SignatureOut]
    inspections: list[InspectionCycleOut]
    transitions: list[FindingTransitionOut]
    events: list[OperationalEventOut]
    technical_record: TechnicalRecordOut | None = None


class DashboardOut(BaseModel):
    role: str
    my_work: list[WorkItemOut] = []
    assigned_findings: list[FindingOut] = []
    in_progress: list[WorkItemOut] = []
    rejected: list[WorkItemOut] = []
    due_priority: list[FindingOut] = []
    awaiting_inspection: list[InspectionCycleOut] = []
    reinspection: list[InspectionCycleOut] = []
    recently_accepted: list[InspectionCycleOut] = []
    recently_rejected: list[InspectionCycleOut] = []
    open_findings: list[FindingOut] = []
    unassigned: list[FindingOut] = []
    blocked: list[WorkItemOut] = []
    aog_critical: list[FindingOut] = []
    workload: list[dict] = []
    summary: dict = {}


class AiAssistOut(BaseModel):
    disclaimer: str
    advisory_only: bool = True
    possible_ata: list[str] = []
    similar_findings: list[FindingOut] = []
    relevant_procedures: list[TechnicalReferenceOut] = []
    previous_corrective_actions: list[MaintenanceActionOut] = []
    notes: list[str] = []
