from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.planning.models import (
    AirworthinessDirective,
    AircraftUtilization,
    DeferredDefect,
    EngineeringOrder,
    MaintenanceCheck,
    MaintenanceProgram,
    MaintenanceProgramRevision,
    MelItem,
    MpdTask,
    ServiceBulletin,
    WorkforcePlanLine,
)
from app.planning.repository import PlanningRepository


def test_planning_credentials_require_matching_organization() -> None:
    suffix = uuid.uuid4().hex
    organization_id = f"cp23-org-{suffix}"
    other_organization_id = f"cp23-other-{suffix}"
    program_id = f"cp23-program-{suffix}"
    revision_id = f"cp23-revision-{suffix}"
    task_id = f"cp23-task-{suffix}"
    check_id = f"cp23-check-{suffix}"
    ad_id = f"cp23-ad-{suffix}"
    sb_id = f"cp23-sb-{suffix}"
    eo_id = f"cp23-eo-{suffix}"
    defect_id = f"cp23-defect-{suffix}"
    mel_id = f"cp23-mel-{suffix}"
    aircraft_id = f"cp23-aircraft-{suffix}"
    workforce_id = f"cp23-workforce-{suffix}"

    db = SessionLocal()
    repo = PlanningRepository(db)
    try:
        db.add_all(
            [
                MaintenanceProgram(
                    id=program_id,
                    organization_id=organization_id,
                    program_code=f"CP23-{suffix}",
                    title="CP23 maintenance program",
                ),
                MaintenanceProgramRevision(
                    id=revision_id,
                    organization_id=organization_id,
                    program_id=program_id,
                    revision_number="1",
                ),
                MpdTask(
                    id=task_id,
                    organization_id=organization_id,
                    program_revision_id=revision_id,
                    task_number=f"CP23-TASK-{suffix}",
                    title="CP23 MPD task",
                ),
                MaintenanceCheck(
                    id=check_id,
                    organization_id=organization_id,
                    aircraft_id=aircraft_id,
                    check_code=f"CP23-CHECK-{suffix}",
                    check_type="custom",
                    title="CP23 check",
                ),
                AirworthinessDirective(
                    id=ad_id,
                    organization_id=organization_id,
                    ad_number=f"CP23-AD-{suffix}",
                    authority="faa",
                    title="CP23 AD",
                ),
                ServiceBulletin(
                    id=sb_id,
                    organization_id=organization_id,
                    sb_number=f"CP23-SB-{suffix}",
                    title="CP23 SB",
                ),
                EngineeringOrder(
                    id=eo_id,
                    organization_id=organization_id,
                    eo_number=f"CP23-EO-{suffix}",
                    title="CP23 EO",
                ),
                DeferredDefect(
                    id=defect_id,
                    organization_id=organization_id,
                    aircraft_id=aircraft_id,
                    defect_number=f"CP23-DD-{suffix}",
                    title="CP23 deferred defect",
                ),
                MelItem(
                    id=mel_id,
                    organization_id=organization_id,
                    item_number=f"CP23-MEL-{suffix}",
                    title="CP23 MEL item",
                ),
                AircraftUtilization(
                    id=f"cp23-util-{suffix}",
                    organization_id=organization_id,
                    aircraft_id=aircraft_id,
                ),
                WorkforcePlanLine(
                    id=workforce_id,
                    organization_id=organization_id,
                    employee_id=f"cp23-employee-{suffix}",
                    role_code="technician",
                ),
            ]
        )
        db.commit()

        assert repo.get_program(organization_id, program_id) is not None
        assert repo.get_revision(organization_id, revision_id) is not None
        assert len(repo.list_revisions(organization_id, program_id)) == 1
        assert repo.get_mpd_task(organization_id, task_id) is not None
        assert repo.get_check(organization_id, check_id) is not None
        assert repo.get_ad(organization_id, ad_id) is not None
        assert repo.get_sb(organization_id, sb_id) is not None
        assert repo.get_eo(organization_id, eo_id) is not None
        assert repo.get_defect(organization_id, defect_id) is not None
        assert repo.get_mel(organization_id, mel_id) is not None
        assert repo.get_utilization(organization_id, aircraft_id) is not None
        assert repo.get_workforce_line(organization_id, workforce_id) is not None

        assert repo.get_program(other_organization_id, program_id) is None
        assert repo.get_revision(other_organization_id, revision_id) is None
        assert repo.list_revisions(other_organization_id, program_id) == []
        assert repo.get_mpd_task(other_organization_id, task_id) is None
        assert repo.get_check(other_organization_id, check_id) is None
        assert repo.get_ad(other_organization_id, ad_id) is None
        assert repo.get_sb(other_organization_id, sb_id) is None
        assert repo.get_eo(other_organization_id, eo_id) is None
        assert repo.get_defect(other_organization_id, defect_id) is None
        assert repo.get_mel(other_organization_id, mel_id) is None
        assert repo.get_utilization(other_organization_id, aircraft_id) is None
        assert repo.get_workforce_line(other_organization_id, workforce_id) is None
    finally:
        db.close()
