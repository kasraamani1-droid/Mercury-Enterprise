"""AVIOPEC operational records — tenant-scoped, append-only where signed/audited."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ..models import uid


def _utcnow() -> datetime:
    return datetime.utcnow()


class AviopecNumberingRule(Base):
    """Per-organization human-readable number pattern (customizable later)."""

    __tablename__ = "aviopec_numbering_rules"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="finding", index=True)
    prefix: Mapped[str] = mapped_column(String(20), default="AVP")
    pattern: Mapped[str] = mapped_column(String(80), default="{prefix}-{type}-{year}-{seq:06d}")
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    sequence_length: Mapped[int] = mapped_column(Integer, default=6)
    include_facility: Mapped[str] = mapped_column(String(10), default="false")
    include_year: Mapped[str] = mapped_column(String(10), default="true")
    include_type: Mapped[str] = mapped_column(String(10), default="true")
    separator: Mapped[str] = mapped_column(String(4), default="-")
    type_token_mode: Mapped[str] = mapped_column(String(20), default="model")
    active: Mapped[str] = mapped_column(String(10), default="true")
    facility_token: Mapped[str] = mapped_column(String(20), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("organization_id", "entity_type", name="uq_aviopec_numbering_org_entity"),
    )


class AviopecIdempotencyKey(Base):
    """Stores client Idempotency-Key values so duplicate POSTs replay the original resource."""

    __tablename__ = "aviopec_idempotency_keys"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    method: Mapped[str] = mapped_column(String(10), default="POST")
    path: Mapped[str] = mapped_column(String(200), default="")
    resource_type: Mapped[str] = mapped_column(String(40), default="finding")
    resource_id: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (UniqueConstraint("organization_id", "idempotency_key", name="uq_aviopec_idempotency_org_key"),)


class AviopecProfile(Base):
    """Aviation operations role overlay for a directory user in one organization."""

    __tablename__ = "aviopec_profiles"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    user_id: Mapped[str] = mapped_column(String(80), index=True)
    username: Mapped[str] = mapped_column(String(120), index=True)
    first_name: Mapped[str] = mapped_column(String(120), default="")
    last_name: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    employee_number: Mapped[str] = mapped_column(String(80), default="")
    primary_facility_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    aviopec_role: Mapped[str] = mapped_column(String(40), default="technician", index=True)
    job_title: Mapped[str] = mapped_column(String(200), default="")
    personnel_employee_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("organization_id", "username", name="uq_aviopec_profile_org_user"),
        Index("ix_aviopec_profiles_org_role", "organization_id", "aviopec_role"),
    )


class Finding(Base):
    __tablename__ = "ops_findings"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    facility_id: Mapped[str] = mapped_column(String(80), index=True)
    aircraft_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_number: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    ata_chapter: Mapped[str] = mapped_column(String(20), default="")
    aircraft_zone: Mapped[str] = mapped_column(String(80), default="")
    discovered_by: Mapped[str] = mapped_column(String(120), default="")
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    source: Mapped[str] = mapped_column(String(40), default="LINE", index=True)
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL", index=True)
    severity: Mapped[str] = mapped_column(String(20), default="MINOR", index=True)
    operational_impact: Mapped[str] = mapped_column(String(40), default="NONE", index=True)
    status: Mapped[str] = mapped_column(String(40), default="OPEN", index=True)
    assigned_team: Mapped[str] = mapped_column(String(120), default="")
    assigned_user: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_by: Mapped[str] = mapped_column(String(120), default="")
    closure_statement: Mapped[str] = mapped_column(Text, default="")
    original_closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    original_closed_by: Mapped[str] = mapped_column(String(120), default="")
    original_closure_statement: Mapped[str] = mapped_column(Text, default="")
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)
    reopen_reason: Mapped[str] = mapped_column(Text, default="")
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reopened_by: Mapped[str] = mapped_column(String(120), default="")
    immutable: Mapped[str] = mapped_column(String(10), default="false")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    work_items: Mapped[list["WorkItem"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan", order_by="WorkItem.sequence_number"
    )
    transitions: Mapped[list["FindingTransition"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan", order_by="FindingTransition.occurred_at"
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "finding_number", name="uq_ops_finding_org_number"),
        Index("ix_ops_findings_org_status", "organization_id", "status"),
        Index("ix_ops_findings_org_aircraft", "organization_id", "aircraft_id"),
        Index("ix_ops_findings_org_ata", "organization_id", "ata_chapter"),
        Index("ix_ops_findings_org_assigned", "organization_id", "assigned_user"),
    )


class FindingTransition(Base):
    """Append-only finding lifecycle history."""

    __tablename__ = "ops_finding_transitions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("ops_findings.id"), index=True)
    from_status: Mapped[str] = mapped_column(String(40), default="")
    to_status: Mapped[str] = mapped_column(String(40), index=True)
    actor_username: Mapped[str] = mapped_column(String(120), default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    finding: Mapped[Finding] = relationship(back_populates="transitions")


class WorkItem(Base):
    __tablename__ = "ops_work_items"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("ops_findings.id"), index=True)
    sequence_number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300))
    instructions: Mapped[str] = mapped_column(Text, default="")
    assigned_user: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    assigned_team: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(40), default="OPEN", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    actual_hours: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    sign_revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    finding: Mapped[Finding] = relationship(back_populates="work_items")

    __table_args__ = (
        UniqueConstraint("finding_id", "sequence_number", name="uq_ops_work_item_finding_seq"),
        Index("ix_ops_work_items_org_status", "organization_id", "status"),
        Index("ix_ops_work_items_org_assigned", "organization_id", "assigned_user"),
    )


class WorkItemDependency(Base):
    """Reserved for future work-item dependency graphs."""

    __tablename__ = "ops_work_item_dependencies"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("ops_work_items.id"), index=True)
    depends_on_work_item_id: Mapped[str] = mapped_column(ForeignKey("ops_work_items.id"), index=True)
    dependency_type: Mapped[str] = mapped_column(String(40), default="finish_to_start")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("work_item_id", "depends_on_work_item_id", name="uq_ops_work_item_dep"),
    )


class MaintenanceAction(Base):
    """Structured technician record — never overwritten; later edits add new rows."""

    __tablename__ = "ops_maintenance_actions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(String(80), index=True)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("ops_work_items.id"), index=True)
    action_description: Mapped[str] = mapped_column(Text, default="")
    troubleshooting: Mapped[str] = mapped_column(Text, default="")
    corrective_action: Mapped[str] = mapped_column(Text, default="")
    test_performed: Mapped[str] = mapped_column(Text, default="")
    test_result: Mapped[str] = mapped_column(String(80), default="")
    measurement_value: Mapped[str] = mapped_column(String(120), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    performed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    technician_username: Mapped[str] = mapped_column(String(120), default="")
    technician_name: Mapped[str] = mapped_column(String(200), default="")
    technician_employee_number: Mapped[str] = mapped_column(String(80), default="")
    is_corrective: Mapped[str] = mapped_column(String(10), default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (Index("ix_ops_maint_actions_work", "work_item_id", "created_at"),)


class TechnicalReference(Base):
    """Linked approved-data citations. History is retained after sign-off."""

    __tablename__ = "ops_technical_references"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    work_item_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    maintenance_action_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    reference_type: Mapped[str] = mapped_column(String(40), index=True)
    document_number: Mapped[str] = mapped_column(String(120), default="")
    title: Mapped[str] = mapped_column(String(300), default="")
    revision: Mapped[str] = mapped_column(String(80), default="")
    section: Mapped[str] = mapped_column(String(80), default="")
    task_number: Mapped[str] = mapped_column(String(80), default="")
    page_paragraph: Mapped[str] = mapped_column(String(80), default="")
    source: Mapped[str] = mapped_column(String(120), default="")
    added_by: Mapped[str] = mapped_column(String(120), default="")
    added_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    __table_args__ = (Index("ix_ops_refs_org_type", "organization_id", "reference_type"),)


class OpsAttachment(Base):
    """Evidence metadata (bytes optional — storage_path/URL is sufficient for Alpha)."""

    __tablename__ = "ops_attachments"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40), index=True)
    entity_id: Mapped[str] = mapped_column(String(80), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    file_type: Mapped[str] = mapped_column(String(80), default="other")
    storage_path: Mapped[str] = mapped_column(String(500), default="")
    uploaded_by: Mapped[str] = mapped_column(String(120), default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    description: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (Index("ix_ops_attachments_entity", "organization_id", "entity_type", "entity_id"),)


class OpsSignature(Base):
    """Immutable electronic sign-off. Corrections require a new row."""

    __tablename__ = "ops_signatures"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    user_id: Mapped[str] = mapped_column(String(80), default="")
    username: Mapped[str] = mapped_column(String(120), default="")
    display_name_snapshot: Mapped[str] = mapped_column(String(200), default="")
    employee_number_snapshot: Mapped[str] = mapped_column(String(80), default="")
    role_snapshot: Mapped[str] = mapped_column(String(40), default="")
    statement: Mapped[str] = mapped_column(Text, default="")
    purpose: Mapped[str] = mapped_column(String(40), default="technician")  # technician | inspector_accept | inspector_reject
    work_item_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    finding_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    inspection_cycle_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    record_revision: Mapped[int] = mapped_column(Integer, default=1)
    signature_hash: Mapped[str] = mapped_column(String(64), default="")
    authorization_snapshot: Mapped[str] = mapped_column(String(400), default="")
    signed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    __table_args__ = (
        Index("ix_ops_signatures_target", "organization_id", "purpose", "work_item_id"),
        UniqueConstraint("work_item_id", "purpose", "record_revision", name="uq_ops_signature_work_purpose_rev"),
    )


class InspectionCycle(Base):
    """One quality cycle. Later reinspections insert new rows; prior cycles stay."""

    __tablename__ = "ops_inspection_cycles"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(String(80), index=True)
    work_item_id: Mapped[str] = mapped_column(String(80), index=True)
    cycle_number: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(40), default="SUBMITTED", index=True)
    technician_signature_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    inspector_username: Mapped[str] = mapped_column(String(120), default="")
    inspector_name_snapshot: Mapped[str] = mapped_column(String(200), default="")
    inspector_employee_number: Mapped[str] = mapped_column(String(80), default="")
    inspector_signature_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("work_item_id", "cycle_number", name="uq_ops_inspection_work_cycle"),
        Index("ix_ops_inspections_org_status", "organization_id", "status"),
        Index(
            "uq_ops_inspection_one_submitted",
            "work_item_id",
            unique=True,
            sqlite_where=text("status = 'SUBMITTED'"),
            postgresql_where=text("status = 'SUBMITTED'"),
        ),
    )


class TechnicalRecord(Base):
    """Immutable closed-maintenance record snapshot for future PDF export."""

    __tablename__ = "ops_technical_records"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    facility_id: Mapped[str] = mapped_column(String(80), default="")
    aircraft_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    record_number: Mapped[str] = mapped_column(String(80), index=True)
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    closed_by: Mapped[str] = mapped_column(String(120), default="")
    closed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("organization_id", "record_number", name="uq_ops_tech_record_org_number"),
    )


class TechnicalRecordRevision(Base):
    """Immutable technical-record version. Revision 1 is the original closure; later closes append."""

    __tablename__ = "ops_technical_record_revisions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(String(80), index=True)
    technical_record_id: Mapped[str] = mapped_column(String(80), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    record_number: Mapped[str] = mapped_column(String(80), default="")
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    closed_by: Mapped[str] = mapped_column(String(120), default="")
    closed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("finding_id", "revision", name="uq_ops_tech_record_finding_rev"),
        Index("ix_ops_tech_rev_org_finding", "organization_id", "finding_id"),
    )


class RecordAmendment(Base):
    """Controlled historical correction. Does not mutate the original snapshot JSON."""

    __tablename__ = "ops_record_amendments"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    technical_record_id: Mapped[str] = mapped_column(String(80), index=True)
    finding_id: Mapped[str] = mapped_column(String(80), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    field_path: Mapped[str] = mapped_column(String(200), default="notes")
    original_value: Mapped[str] = mapped_column(Text, default="")
    amended_value: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    actor_username: Mapped[str] = mapped_column(String(120), default="")
    actor_user_id: Mapped[str] = mapped_column(String(80), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    __table_args__ = (Index("ix_ops_amendments_record", "technical_record_id", "occurred_at"),)


class AviopecInspectionPolicy(Base):
    """Organization inspection policy with room for future scoped rules."""

    __tablename__ = "aviopec_inspection_policies"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    policy_code: Mapped[str] = mapped_column(String(80), default="independent_inspection", index=True)
    scope_type: Mapped[str] = mapped_column(String(40), default="organization")
    scope_value: Mapped[str] = mapped_column(String(80), default="")
    enabled: Mapped[str] = mapped_column(String(10), default="true")
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "policy_code",
            "scope_type",
            "scope_value",
            name="uq_aviopec_inspection_policy_scope",
        ),
    )


class OperationalEvent(Base):
    """Immutable domain event store — aircraft timeline and audit projection source."""

    __tablename__ = "ops_events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    facility_id: Mapped[str] = mapped_column(String(80), default="", index=True)
    actor_user_id: Mapped[str] = mapped_column(String(80), default="")
    actor_username: Mapped[str] = mapped_column(String(120), default="")
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40), index=True)
    entity_id: Mapped[str] = mapped_column(String(80), index=True)
    aircraft_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    finding_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(40), default="maintenance", index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    before_state: Mapped[str] = mapped_column(Text, default="")
    after_state: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    source: Mapped[str] = mapped_column(String(40), default="api")
    summary: Mapped[str] = mapped_column(String(400), default="")

    __table_args__ = (
        Index("ix_ops_events_org_aircraft_time", "organization_id", "aircraft_id", "occurred_at"),
        Index("ix_ops_events_org_type_time", "organization_id", "event_type", "occurred_at"),
        Index("ix_ops_events_org_finding", "organization_id", "finding_id"),
    )
