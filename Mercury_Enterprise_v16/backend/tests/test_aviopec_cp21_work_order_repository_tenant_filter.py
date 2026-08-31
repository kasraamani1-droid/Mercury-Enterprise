from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.work_orders.models import JobCard, JobCardAttachment, WorkOrder, WorkPackage
from app.work_orders.repository import WorkOrderRepository


def test_work_order_repository_requires_matching_organization() -> None:
    suffix = uuid.uuid4().hex
    organization_id = f"cp21-org-{suffix}"
    other_organization_id = f"cp21-other-{suffix}"
    package_id = f"cp21-package-{suffix}"
    order_id = f"cp21-order-{suffix}"
    card_id = f"cp21-card-{suffix}"
    attachment_id = f"cp21-attachment-{suffix}"

    db = SessionLocal()
    repo = WorkOrderRepository(db)
    try:
        db.add_all(
            [
                WorkPackage(
                    id=package_id,
                    organization_id=organization_id,
                    package_number=f"CP21-PKG-{suffix}",
                    aircraft_id="cp21-aircraft",
                ),
                WorkOrder(
                    id=order_id,
                    organization_id=organization_id,
                    work_package_id=package_id,
                    wo_number=f"CP21-WO-{suffix}",
                    aircraft_id="cp21-aircraft",
                    title="CP21 work order",
                ),
                JobCard(
                    id=card_id,
                    organization_id=organization_id,
                    work_order_id=order_id,
                    job_card_number=f"CP21-JC-{suffix}",
                    aircraft_id="cp21-aircraft",
                    title="CP21 job card",
                ),
                JobCardAttachment(
                    id=attachment_id,
                    organization_id=organization_id,
                    job_card_id=card_id,
                    kind="document",
                    title="CP21 attachment",
                    storage_uri="cp21://attachment",
                ),
            ]
        )
        db.commit()

        assert repo.get_package(organization_id, package_id) is not None
        assert repo.count_orders_in_package(organization_id, package_id) == 1
        assert repo.get_order(organization_id, order_id) is not None
        assert repo.count_cards_in_order(organization_id, order_id) == 1
        card = repo.get_job_card(organization_id, card_id, with_attachments=True)
        assert card is not None
        assert len(card.attachments) == 1
        assert len(repo.list_attachments(organization_id, card_id)) == 1

        assert repo.get_package(other_organization_id, package_id) is None
        assert repo.count_orders_in_package(other_organization_id, package_id) == 0
        assert repo.get_order(other_organization_id, order_id) is None
        assert repo.count_cards_in_order(other_organization_id, order_id) == 0
        assert repo.get_job_card(other_organization_id, card_id, with_attachments=True) is None
        assert repo.list_attachments(other_organization_id, card_id) == []
    finally:
        db.close()
