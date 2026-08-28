"""CP16: new audit events are tamper-evident within each tenant/site chain."""

from __future__ import annotations

import uuid

from sqlalchemy import text

from app.audit import record_audit, verify_audit_chain
from app.database import SessionLocal


def test_audit_chain_links_events_and_detects_content_tampering() -> None:
    organization_id = f"cp16-org-{uuid.uuid4().hex}"
    site_id = "cp16-site"
    db = SessionLocal()
    try:
        first = record_audit(
            db,
            action="cp16.first",
            actor="cp16-test",
            organization_id=organization_id,
            site_id=site_id,
            details="original",
        )
        second = record_audit(
            db,
            action="cp16.second",
            actor="cp16-test",
            organization_id=organization_id,
            site_id=site_id,
        )
        db.commit()
        assert first.event_hash and len(first.event_hash) == 64
        assert second.previous_hash == first.event_hash
        assert verify_audit_chain(db, organization_id=organization_id, site_id=site_id)["valid"] is True

        db.execute(text("UPDATE audit_events SET details='tampered' WHERE id=:id"), {"id": first.id})
        db.commit()
        result = verify_audit_chain(db, organization_id=organization_id, site_id=site_id)
        assert result["valid"] is False
        assert result["failed_event_id"] == first.id
    finally:
        db.close()


def test_audit_chains_are_isolated_by_tenant_and_site() -> None:
    suffix = uuid.uuid4().hex
    left_org = f"cp16-left-{suffix}"
    right_org = f"cp16-right-{suffix}"
    db = SessionLocal()
    try:
        left = record_audit(db, action="cp16.left", actor="test", organization_id=left_org, site_id="a")
        right = record_audit(db, action="cp16.right", actor="test", organization_id=right_org, site_id="b")
        db.commit()
        assert left.previous_hash == ""
        assert right.previous_hash == ""
        assert verify_audit_chain(db, organization_id=left_org, site_id="a")["valid"] is True
        assert verify_audit_chain(db, organization_id=right_org, site_id="b")["valid"] is True
    finally:
        db.close()
