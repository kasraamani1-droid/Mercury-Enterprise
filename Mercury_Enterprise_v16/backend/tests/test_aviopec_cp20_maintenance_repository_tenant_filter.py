from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.maintenance.models import (
    AiDocumentIndexStub,
    CertificationEvent,
    CriticalTaskPolicy,
    DigitalSignature,
    FaultCode,
    MaintenanceTask,
    TechnicalLogEntry,
)
from app.maintenance.repository import MaintenanceRepository


def test_maintenance_repository_requires_matching_organization() -> None:
    suffix = uuid.uuid4().hex
    organization_id = f"cp20-org-{suffix}"
    other_organization_id = f"cp20-other-{suffix}"
    fault_id = f"cp20-fault-{suffix}"
    policy_id = f"cp20-policy-{suffix}"
    task_id = f"cp20-task-{suffix}"
    signature_id = f"cp20-signature-{suffix}"
    event_id = f"cp20-event-{suffix}"
    log_id = f"cp20-log-{suffix}"
    index_id = f"cp20-index-{suffix}"

    db = SessionLocal()
    repo = MaintenanceRepository(db)
    try:
        db.add_all(
            [
                FaultCode(
                    id=fault_id,
                    organization_id=organization_id,
                    code=f"CP20-{suffix}",
                    title="CP20 fault",
                ),
                CriticalTaskPolicy(
                    id=policy_id,
                    organization_id=organization_id,
                    code=f"CP20-{suffix}",
                    name="CP20 policy",
                    domain="general",
                ),
                MaintenanceTask(
                    id=task_id,
                    organization_id=organization_id,
                    task_number=f"CP20-TASK-{suffix}",
                    aircraft_id="cp20-aircraft",
                    title="CP20 maintenance task",
                    fault_code_id=fault_id,
                    critical_policy_id=policy_id,
                ),
                DigitalSignature(
                    id=signature_id,
                    organization_id=organization_id,
                    signer_employee_id="cp20-employee",
                    signer_username="cp20-user",
                    method="password",
                    purpose="performed",
                    target_type="maintenance_task",
                    target_id=task_id,
                    signature_hash="a" * 64,
                ),
                CertificationEvent(
                    id=event_id,
                    organization_id=organization_id,
                    task_id=task_id,
                    step="performed",
                    actor_employee_id="cp20-employee",
                    actor_username="cp20-user",
                    signature_id=signature_id,
                ),
                TechnicalLogEntry(
                    id=log_id,
                    organization_id=organization_id,
                    aircraft_id="cp20-aircraft",
                    task_id=task_id,
                    release_signature_id=signature_id,
                    summary="CP20 logbook entry",
                ),
                AiDocumentIndexStub(
                    id=index_id,
                    organization_id=organization_id,
                    source_type="maintenance_task",
                    source_id=task_id,
                    title="CP20 index stub",
                ),
            ]
        )
        db.commit()

        assert repo.get_fault_code(organization_id, fault_id) is not None
        assert repo.get_critical_policy(organization_id, policy_id) is not None
        assert repo.get_task(organization_id, task_id, with_events=True) is not None
        assert repo.get_signature(organization_id, signature_id) is not None
        assert len(repo.list_certification_events(organization_id, task_id)) == 1
        assert len(repo.list_logbook_for_task(organization_id, task_id)) == 1
        assert len(repo.list_signatures_by_ids(organization_id, [signature_id])) == 1
        assert repo.get_log_entry(organization_id, log_id) is not None
        assert len(repo.list_index_stubs(organization_id=organization_id)) == 1
        assert repo.get_index_stub(organization_id, index_id) is not None

        assert repo.get_fault_code(other_organization_id, fault_id) is None
        assert repo.get_critical_policy(other_organization_id, policy_id) is None
        assert repo.get_task(other_organization_id, task_id, with_events=True) is None
        assert repo.get_signature(other_organization_id, signature_id) is None
        assert repo.list_certification_events(other_organization_id, task_id) == []
        assert repo.list_logbook_for_task(other_organization_id, task_id) == []
        assert repo.list_signatures_by_ids(other_organization_id, [signature_id]) == []
        assert repo.get_log_entry(other_organization_id, log_id) is None
        assert repo.list_index_stubs(organization_id=other_organization_id) == []
        assert repo.get_index_stub(other_organization_id, index_id) is None
    finally:
        db.close()
