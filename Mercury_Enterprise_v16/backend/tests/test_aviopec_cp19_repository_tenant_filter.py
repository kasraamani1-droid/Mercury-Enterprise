from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.findings.models import (
    Finding,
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
from app.findings.repository import FindingsRepository


def test_sensitive_artifact_getters_require_matching_organization() -> None:
    suffix = uuid.uuid4().hex
    organization_id = f"cp19-org-{suffix}"
    other_organization_id = f"cp19-other-{suffix}"
    finding_id = f"cp19-finding-{suffix}"
    work_item_id = f"cp19-work-{suffix}"
    action_id = f"cp19-action-{suffix}"
    reference_id = f"cp19-ref-{suffix}"
    attachment_id = f"cp19-attachment-{suffix}"
    signature_id = f"cp19-signature-{suffix}"
    inspection_id = f"cp19-inspection-{suffix}"
    record_id = f"cp19-record-{suffix}"

    db = SessionLocal()
    repo = FindingsRepository(db)
    try:
        db.add_all(
            [
                Finding(
                    id=finding_id,
                    organization_id=organization_id,
                    facility_id="cp19-facility",
                    aircraft_id="cp19-aircraft",
                    finding_number=f"CP19-{suffix}",
                    title="CP19 tenant filter",
                ),
                WorkItem(
                    id=work_item_id,
                    organization_id=organization_id,
                    finding_id=finding_id,
                    sequence_number=1,
                    title="CP19 work",
                ),
                MaintenanceAction(
                    id=action_id,
                    organization_id=organization_id,
                    finding_id=finding_id,
                    work_item_id=work_item_id,
                ),
                TechnicalReference(
                    id=reference_id,
                    organization_id=organization_id,
                    finding_id=finding_id,
                    reference_type="manual",
                ),
                OpsAttachment(
                    id=attachment_id,
                    organization_id=organization_id,
                    entity_type="finding",
                    entity_id=finding_id,
                    filename="cp19.txt",
                ),
                OpsSignature(
                    id=signature_id,
                    organization_id=organization_id,
                    work_item_id=work_item_id,
                    finding_id=finding_id,
                    purpose="technician",
                ),
                InspectionCycle(
                    id=inspection_id,
                    organization_id=organization_id,
                    finding_id=finding_id,
                    work_item_id=work_item_id,
                    cycle_number=1,
                    status="ACCEPTED",
                ),
                TechnicalRecord(
                    id=record_id,
                    organization_id=organization_id,
                    facility_id="cp19-facility",
                    aircraft_id="cp19-aircraft",
                    finding_id=finding_id,
                    record_number=f"CP19-REC-{suffix}",
                ),
                TechnicalRecordRevision(
                    id=f"cp19-revision-{suffix}",
                    organization_id=organization_id,
                    finding_id=finding_id,
                    technical_record_id=record_id,
                    revision=1,
                    record_number=f"CP19-REC-{suffix}",
                ),
                RecordAmendment(
                    id=f"cp19-amendment-{suffix}",
                    organization_id=organization_id,
                    technical_record_id=record_id,
                    finding_id=finding_id,
                    revision=1,
                ),
            ]
        )
        db.commit()

        assert repo.get_action(organization_id, action_id) is not None
        assert repo.get_reference(organization_id, reference_id) is not None
        assert repo.get_attachment(organization_id, attachment_id) is not None
        assert repo.get_signature(organization_id, signature_id) is not None
        assert repo.get_inspection(organization_id, inspection_id) is not None
        assert repo.get_technical_record(organization_id, record_id) is not None
        assert repo.get_technical_record_for_finding(organization_id, finding_id) is not None
        assert len(repo.list_technical_record_revisions(organization_id, finding_id)) == 1
        assert repo.latest_technical_record_revision(organization_id, finding_id) is not None
        assert len(repo.list_amendments(organization_id, record_id)) == 1

        assert repo.get_action(other_organization_id, action_id) is None
        assert repo.get_reference(other_organization_id, reference_id) is None
        assert repo.get_attachment(other_organization_id, attachment_id) is None
        assert repo.get_signature(other_organization_id, signature_id) is None
        assert repo.get_inspection(other_organization_id, inspection_id) is None
        assert repo.get_technical_record(other_organization_id, record_id) is None
        assert repo.get_technical_record_for_finding(other_organization_id, finding_id) is None
        assert repo.list_technical_record_revisions(other_organization_id, finding_id) == []
        assert repo.latest_technical_record_revision(other_organization_id, finding_id) is None
        assert repo.list_amendments(other_organization_id, record_id) == []
    finally:
        db.close()
