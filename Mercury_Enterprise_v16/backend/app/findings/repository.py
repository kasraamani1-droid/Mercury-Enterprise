from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..shared import clamp_page
from .models import (
    AviopecIdempotencyKey,
    AviopecInspectionPolicy,
    AviopecNumberingRule,
    AviopecProfile,
    Finding,
    FindingTransition,
    InspectionCycle,
    MaintenanceAction,
    OperationalEvent,
    OpsAttachment,
    OpsSignature,
    RecordAmendment,
    TechnicalRecord,
    TechnicalRecordRevision,
    TechnicalReference,
    WorkItem,
    WorkItemDependency,
)


class FindingsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, row: object) -> object:
        self.db.add(row)
        return row

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def refresh(self, obj: object) -> None:
        self.db.refresh(obj)

    # --- numbering / profiles ---
    def get_idempotency(self, organization_id: str, key: str) -> AviopecIdempotencyKey | None:
        return self.db.scalar(
            select(AviopecIdempotencyKey).where(
                AviopecIdempotencyKey.organization_id == organization_id,
                AviopecIdempotencyKey.idempotency_key == key,
            )
        )

    def get_numbering(
        self, organization_id: str, entity_type: str = "finding", *, for_update: bool = False
    ) -> AviopecNumberingRule | None:
        stmt = select(AviopecNumberingRule).where(
            AviopecNumberingRule.organization_id == organization_id,
            AviopecNumberingRule.entity_type == entity_type,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def get_profile(self, organization_id: str, username: str) -> AviopecProfile | None:
        return self.db.scalar(
            select(AviopecProfile).where(
                AviopecProfile.organization_id == organization_id,
                AviopecProfile.username == username,
            )
        )

    def get_profile_by_id(self, profile_id: str) -> AviopecProfile | None:
        return self.db.get(AviopecProfile, profile_id)

    def list_profiles(self, organization_id: str) -> list[AviopecProfile]:
        return list(
            self.db.scalars(
                select(AviopecProfile)
                .where(AviopecProfile.organization_id == organization_id)
                .order_by(AviopecProfile.last_name, AviopecProfile.first_name)
            ).all()
        )

    # --- findings ---
    def get_finding(self, finding_id: str, *, for_update: bool = False) -> Finding | None:
        stmt = select(Finding).where(Finding.id == finding_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def get_finding_by_number(self, organization_id: str, finding_number: str) -> Finding | None:
        return self.db.scalar(
            select(Finding).where(
                Finding.organization_id == organization_id,
                Finding.finding_number == finding_number,
            )
        )

    def list_findings(
        self,
        *,
        organization_id: str,
        facility_id: str | None = None,
        aircraft_id: str | None = None,
        status: str | None = None,
        assigned_user: str | None = None,
        ata_chapter: str | None = None,
        priority: str | None = None,
        q: str | None = None,
        unassigned: bool = False,
        limit: int | None = 100,
        offset: int | None = 0,
    ) -> list[Finding]:
        lim, off = clamp_page(limit, offset)
        stmt = select(Finding).where(Finding.organization_id == organization_id)
        if facility_id:
            stmt = stmt.where(Finding.facility_id == facility_id)
        if aircraft_id:
            stmt = stmt.where(Finding.aircraft_id == aircraft_id)
        if status:
            stmt = stmt.where(Finding.status == status.upper())
        if assigned_user:
            stmt = stmt.where(Finding.assigned_user == assigned_user)
        if unassigned:
            stmt = stmt.where(Finding.assigned_user.is_(None))
        if ata_chapter:
            stmt = stmt.where(Finding.ata_chapter == ata_chapter)
        if priority:
            stmt = stmt.where(Finding.priority == priority.upper())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                (Finding.title.ilike(like))
                | (Finding.description.ilike(like))
                | (Finding.finding_number.ilike(like))
                | (Finding.ata_chapter.ilike(like))
            )
        stmt = stmt.order_by(Finding.created_at.desc()).offset(off).limit(lim)
        return list(self.db.scalars(stmt).all())

    def count_findings(self, *, organization_id: str, status: str | None = None) -> int:
        stmt = select(func.count()).select_from(Finding).where(Finding.organization_id == organization_id)
        if status:
            stmt = stmt.where(Finding.status == status)
        return int(self.db.scalar(stmt) or 0)

    # --- work items ---
    def get_work_item(self, work_item_id: str, *, for_update: bool = False) -> WorkItem | None:
        stmt = select(WorkItem).where(WorkItem.id == work_item_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def list_work_items(
        self,
        *,
        organization_id: str,
        finding_id: str | None = None,
        assigned_user: str | None = None,
        status: str | None = None,
        limit: int | None = 200,
        offset: int | None = 0,
    ) -> list[WorkItem]:
        lim, off = clamp_page(limit, offset)
        stmt = select(WorkItem).where(WorkItem.organization_id == organization_id)
        if finding_id:
            stmt = stmt.where(WorkItem.finding_id == finding_id)
        if assigned_user:
            stmt = stmt.where(WorkItem.assigned_user == assigned_user)
        if status:
            stmt = stmt.where(WorkItem.status == status.upper())
        stmt = stmt.order_by(WorkItem.created_at.desc()).offset(off).limit(lim)
        return list(self.db.scalars(stmt).all())

    def next_work_sequence(self, finding_id: str) -> int:
        current = self.db.scalar(
            select(func.max(WorkItem.sequence_number)).where(WorkItem.finding_id == finding_id)
        )
        return int(current or 0) + 1

    def list_dependencies(self, work_item_id: str) -> list[WorkItemDependency]:
        return list(
            self.db.scalars(
                select(WorkItemDependency).where(WorkItemDependency.work_item_id == work_item_id)
            ).all()
        )

    # --- actions / refs / attachments ---
    def get_action(self, organization_id: str, action_id: str) -> MaintenanceAction | None:
        return self.db.scalar(
            select(MaintenanceAction).where(
                MaintenanceAction.organization_id == organization_id,
                MaintenanceAction.id == action_id,
            )
        )

    def get_reference(self, organization_id: str, reference_id: str) -> TechnicalReference | None:
        return self.db.scalar(
            select(TechnicalReference).where(
                TechnicalReference.organization_id == organization_id,
                TechnicalReference.id == reference_id,
            )
        )

    def get_attachment(self, organization_id: str, attachment_id: str) -> OpsAttachment | None:
        return self.db.scalar(
            select(OpsAttachment).where(
                OpsAttachment.organization_id == organization_id,
                OpsAttachment.id == attachment_id,
            )
        )

    def list_actions(self, *, organization_id: str, work_item_id: str | None = None, finding_id: str | None = None) -> list[MaintenanceAction]:
        stmt = select(MaintenanceAction).where(MaintenanceAction.organization_id == organization_id)
        if work_item_id:
            stmt = stmt.where(MaintenanceAction.work_item_id == work_item_id)
        if finding_id:
            stmt = stmt.where(MaintenanceAction.finding_id == finding_id)
        return list(self.db.scalars(stmt.order_by(MaintenanceAction.created_at.asc())).all())

    def list_references(
        self,
        *,
        organization_id: str,
        finding_id: str | None = None,
        work_item_id: str | None = None,
        maintenance_action_id: str | None = None,
    ) -> list[TechnicalReference]:
        stmt = select(TechnicalReference).where(TechnicalReference.organization_id == organization_id)
        if finding_id:
            stmt = stmt.where(
                (TechnicalReference.finding_id == finding_id) | (TechnicalReference.work_item_id.in_(
                    select(WorkItem.id).where(WorkItem.finding_id == finding_id)
                ))
            )
        if work_item_id:
            stmt = stmt.where(TechnicalReference.work_item_id == work_item_id)
        if maintenance_action_id:
            stmt = stmt.where(TechnicalReference.maintenance_action_id == maintenance_action_id)
        return list(self.db.scalars(stmt.order_by(TechnicalReference.added_at.asc())).all())

    def list_attachments(
        self, *, organization_id: str, entity_type: str | None = None, entity_id: str | None = None
    ) -> list[OpsAttachment]:
        stmt = select(OpsAttachment).where(OpsAttachment.organization_id == organization_id)
        if entity_type:
            stmt = stmt.where(OpsAttachment.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(OpsAttachment.entity_id == entity_id)
        return list(self.db.scalars(stmt.order_by(OpsAttachment.uploaded_at.asc())).all())

    def list_signatures(
        self,
        *,
        organization_id: str,
        finding_id: str | None = None,
        work_item_id: str | None = None,
    ) -> list[OpsSignature]:
        stmt = select(OpsSignature).where(OpsSignature.organization_id == organization_id)
        if finding_id:
            stmt = stmt.where(OpsSignature.finding_id == finding_id)
        if work_item_id:
            stmt = stmt.where(OpsSignature.work_item_id == work_item_id)
        return list(self.db.scalars(stmt.order_by(OpsSignature.signed_at.asc())).all())

    def get_signature(self, organization_id: str, signature_id: str) -> OpsSignature | None:
        return self.db.scalar(
            select(OpsSignature).where(
                OpsSignature.organization_id == organization_id,
                OpsSignature.id == signature_id,
            )
        )

    # --- inspections / records / events ---
    def list_inspections(
        self,
        *,
        organization_id: str,
        finding_id: str | None = None,
        work_item_id: str | None = None,
        status: str | None = None,
        limit: int | None = 200,
        offset: int | None = 0,
    ) -> list[InspectionCycle]:
        lim, off = clamp_page(limit, offset)
        stmt = select(InspectionCycle).where(InspectionCycle.organization_id == organization_id)
        if finding_id:
            stmt = stmt.where(InspectionCycle.finding_id == finding_id)
        if work_item_id:
            stmt = stmt.where(InspectionCycle.work_item_id == work_item_id)
        if status:
            stmt = stmt.where(InspectionCycle.status == status.upper())
        stmt = stmt.order_by(InspectionCycle.submitted_at.desc()).offset(off).limit(lim)
        return list(self.db.scalars(stmt).all())

    def get_inspection(
        self, organization_id: str, inspection_id: str, *, for_update: bool = False
    ) -> InspectionCycle | None:
        stmt = select(InspectionCycle).where(
            InspectionCycle.organization_id == organization_id,
            InspectionCycle.id == inspection_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def next_inspection_cycle(self, work_item_id: str) -> int:
        current = self.db.scalar(
            select(func.max(InspectionCycle.cycle_number)).where(InspectionCycle.work_item_id == work_item_id)
        )
        return int(current or 0) + 1

    def get_technical_record_for_finding(
        self, organization_id: str, finding_id: str
    ) -> TechnicalRecord | None:
        return self.db.scalar(
            select(TechnicalRecord).where(
                TechnicalRecord.organization_id == organization_id,
                TechnicalRecord.finding_id == finding_id,
            )
        )

    def get_technical_record(self, organization_id: str, record_id: str) -> TechnicalRecord | None:
        return self.db.scalar(
            select(TechnicalRecord).where(
                TechnicalRecord.organization_id == organization_id,
                TechnicalRecord.id == record_id,
            )
        )

    def list_technical_record_revisions(
        self, organization_id: str, finding_id: str
    ) -> list[TechnicalRecordRevision]:
        return list(
            self.db.scalars(
                select(TechnicalRecordRevision)
                .where(
                    TechnicalRecordRevision.organization_id == organization_id,
                    TechnicalRecordRevision.finding_id == finding_id,
                )
                .order_by(TechnicalRecordRevision.revision.asc())
            ).all()
        )

    def latest_technical_record_revision(
        self, organization_id: str, finding_id: str
    ) -> TechnicalRecordRevision | None:
        return self.db.scalar(
            select(TechnicalRecordRevision)
            .where(
                TechnicalRecordRevision.organization_id == organization_id,
                TechnicalRecordRevision.finding_id == finding_id,
            )
            .order_by(TechnicalRecordRevision.revision.desc())
        )

    def list_amendments(self, organization_id: str, technical_record_id: str) -> list[RecordAmendment]:
        return list(
            self.db.scalars(
                select(RecordAmendment)
                .where(
                    RecordAmendment.organization_id == organization_id,
                    RecordAmendment.technical_record_id == technical_record_id,
                )
                .order_by(RecordAmendment.occurred_at.asc())
            ).all()
        )

    def get_inspection_policy(
        self,
        organization_id: str,
        *,
        policy_code: str = "independent_inspection",
        scope_type: str = "organization",
        scope_value: str = "",
    ) -> AviopecInspectionPolicy | None:
        return self.db.scalar(
            select(AviopecInspectionPolicy).where(
                AviopecInspectionPolicy.organization_id == organization_id,
                AviopecInspectionPolicy.policy_code == policy_code,
                AviopecInspectionPolicy.scope_type == scope_type,
                AviopecInspectionPolicy.scope_value == (scope_value or ""),
            )
        )

    def list_inspection_policies(self, organization_id: str) -> list[AviopecInspectionPolicy]:
        return list(
            self.db.scalars(
                select(AviopecInspectionPolicy)
                .where(AviopecInspectionPolicy.organization_id == organization_id)
                .order_by(AviopecInspectionPolicy.policy_code, AviopecInspectionPolicy.scope_type)
            ).all()
        )

    def count_signatures_for_username(self, organization_id: str, username: str) -> int:
        return int(
            self.db.scalar(
                select(func.count()).select_from(OpsSignature).where(
                    OpsSignature.organization_id == organization_id,
                    OpsSignature.username == username,
                )
            )
            or 0
        )

    def list_technical_records(
        self, *, organization_id: str, aircraft_id: str | None = None, limit: int | None = 100, offset: int | None = 0
    ) -> list[TechnicalRecord]:
        lim, off = clamp_page(limit, offset)
        stmt = select(TechnicalRecord).where(TechnicalRecord.organization_id == organization_id)
        if aircraft_id:
            stmt = stmt.where(TechnicalRecord.aircraft_id == aircraft_id)
        return list(self.db.scalars(stmt.order_by(TechnicalRecord.closed_at.desc()).offset(off).limit(lim)).all())

    def list_events(
        self,
        *,
        organization_id: str,
        aircraft_id: str | None = None,
        finding_id: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        event_type: str | None = None,
        category: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 200,
        offset: int | None = 0,
        newest_first: bool = False,
    ) -> list[OperationalEvent]:
        from .constants import EVENT_TYPE_ALIASES

        lim, off = clamp_page(limit, offset)
        stmt = select(OperationalEvent).where(OperationalEvent.organization_id == organization_id)
        if aircraft_id:
            stmt = stmt.where(OperationalEvent.aircraft_id == aircraft_id)
        if finding_id:
            stmt = stmt.where(OperationalEvent.finding_id == finding_id)
        if entity_type:
            stmt = stmt.where(OperationalEvent.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(OperationalEvent.entity_id == entity_id)
        if event_type:
            aliases = EVENT_TYPE_ALIASES.get(event_type, (event_type,))
            stmt = stmt.where(OperationalEvent.event_type.in_(aliases))
        if category and category.lower() != "all":
            stmt = stmt.where(OperationalEvent.category == category.lower())
        if since is not None:
            stmt = stmt.where(OperationalEvent.occurred_at >= since)
        if until is not None:
            stmt = stmt.where(OperationalEvent.occurred_at <= until)
        order = OperationalEvent.occurred_at.desc() if newest_first else OperationalEvent.occurred_at.asc()
        return list(self.db.scalars(stmt.order_by(order).offset(off).limit(lim)).all())

    def list_transitions(self, finding_id: str) -> list[FindingTransition]:
        return list(
            self.db.scalars(
                select(FindingTransition)
                .where(FindingTransition.finding_id == finding_id)
                .order_by(FindingTransition.occurred_at.asc())
            ).all()
        )

    def similar_findings(
        self, *, organization_id: str, ata_chapter: str, text: str, exclude_id: str | None = None, limit: int = 5
    ) -> list[Finding]:
        stmt = select(Finding).where(Finding.organization_id == organization_id)
        if exclude_id:
            stmt = stmt.where(Finding.id != exclude_id)
        if ata_chapter:
            stmt = stmt.where(Finding.ata_chapter == ata_chapter)
        elif text:
            like = f"%{text[:80]}%"
            stmt = stmt.where((Finding.title.ilike(like)) | (Finding.description.ilike(like)))
        return list(self.db.scalars(stmt.order_by(Finding.created_at.desc()).limit(limit)).all())

    def workload_counts(self, organization_id: str) -> list[tuple[str, int]]:
        stmt = (
            select(WorkItem.assigned_user, func.count())
            .where(
                WorkItem.organization_id == organization_id,
                WorkItem.status.in_(("ASSIGNED", "IN_PROGRESS", "BLOCKED", "REJECTED", "AWAITING_INSPECTION")),
                WorkItem.assigned_user.is_not(None),
            )
            .group_by(WorkItem.assigned_user)
        )
        return [(str(u or ""), int(c)) for u, c in self.db.execute(stmt).all()]
