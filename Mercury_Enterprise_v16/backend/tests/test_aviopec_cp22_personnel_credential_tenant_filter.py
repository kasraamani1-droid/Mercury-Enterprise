from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.personnel.models import (
    DigitalStampProfile,
    PersonnelAuthorization,
    PersonnelEmployee,
    PersonnelQualification,
)
from app.personnel.repository import PersonnelRepository


def test_personnel_credentials_require_matching_organization() -> None:
    suffix = uuid.uuid4().hex
    organization_id = f"cp22-org-{suffix}"
    other_organization_id = f"cp22-other-{suffix}"
    employee_id = f"cp22-employee-{suffix}"
    qualification_id = f"cp22-qualification-{suffix}"
    authorization_id = f"cp22-authorization-{suffix}"
    stamp_id = f"cp22-stamp-{suffix}"

    db = SessionLocal()
    repo = PersonnelRepository(db)
    try:
        db.add_all(
            [
                PersonnelEmployee(
                    id=employee_id,
                    organization_id=organization_id,
                    employee_number=f"CP22-{suffix}",
                    full_name="CP22 Technician",
                ),
                PersonnelQualification(
                    id=qualification_id,
                    employee_id=employee_id,
                    qualification_type="ame_license",
                    code="CP22-AME",
                ),
                PersonnelAuthorization(
                    id=authorization_id,
                    employee_id=employee_id,
                    auth_type="aca",
                    scope="cp22",
                ),
                DigitalStampProfile(
                    id=stamp_id,
                    employee_id=employee_id,
                    stamp_code="CP22",
                    pin_hash="cp22-hash-placeholder",
                ),
            ]
        )
        db.commit()

        assert len(repo.list_qualifications(organization_id, employee_id)) == 1
        assert len(repo.list_authorizations(organization_id, employee_id)) == 1
        assert repo.get_authorization(organization_id, authorization_id) is not None
        assert len(repo.list_stamps(organization_id, employee_id)) == 1
        assert repo.get_stamp(organization_id, stamp_id) is not None

        assert repo.list_qualifications(other_organization_id, employee_id) == []
        assert repo.list_authorizations(other_organization_id, employee_id) == []
        assert repo.get_authorization(other_organization_id, authorization_id) is None
        assert repo.list_stamps(other_organization_id, employee_id) == []
        assert repo.get_stamp(other_organization_id, stamp_id) is None
    finally:
        db.close()
