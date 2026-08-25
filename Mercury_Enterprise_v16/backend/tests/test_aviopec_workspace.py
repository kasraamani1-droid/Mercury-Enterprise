"""AVIOPEC workspace context, multi-org membership, and admin/certifying split."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.audit import ACTION_WORKSPACE_CONTEXT_CHANGED
from app.aviopec import permissions as aviopec_permissions
from app.database import SessionLocal
from app.findings.constants import (
    ADMIN_OPS_PERMISSIONS,
    ALL_OPS_PERMISSIONS,
    ALT_AIRCRAFT_ID,
    ALT_ORG_ID,
    ALT_SITE_ID,
    CERTIFYING_PERMISSIONS,
    DEMO_AIRCRAFT_ID,
    DEMO_ORG_ID,
    DEMO_SITE_ID,
    DUAL_USERNAME,
)
from app.models import AuditEvent
from app.org.models import Membership
from app.org.membership import MEMBERSHIP_STATUS_ACTIVE
from conftest import TEST_AUTH_PASSWORD
from test_aviopec_hardening import _create_wx_finding, client, login


def _login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def _detail_text(response) -> str:
    payload = response.json()
    detail = payload.get("detail") if isinstance(payload, dict) else payload
    if isinstance(detail, dict):
        return " ".join(str(detail.get(key) or "") for key in ("message", "code")).lower()
    return str(detail or "").lower()


def _switch(organization_id: str, site_id: str):
    return client.post(
        "/api/v1/auth/context",
        json={"organization_id": organization_id, "site_id": site_id},
    )


def _set_membership(*, username: str, organization_id: str, **fields) -> None:
    db = SessionLocal()
    try:
        rows = list(
            db.scalars(
                select(Membership).where(Membership.organization_id == organization_id)
            ).all()
        )
        from app.org.repository import OrgRepository

        user = OrgRepository(db).get_user_by_username(username)
        assert user is not None
        matches = [row for row in rows if row.user_id == user.id]
        assert matches
        for row in matches:
            for key, value in fields.items():
                setattr(row, key, value)
        db.commit()
    finally:
        db.close()


def test_permission_catalog_is_single_source() -> None:
    assert aviopec_permissions.ALL == ALL_OPS_PERMISSIONS
    assert CERTIFYING_PERMISSIONS <= ALL_OPS_PERMISSIONS
    assert CERTIFYING_PERMISSIONS.isdisjoint(ADMIN_OPS_PERMISSIONS)
    assert ADMIN_OPS_PERMISSIONS | CERTIFYING_PERMISSIONS == ALL_OPS_PERMISSIONS
    assert "work.sign" not in ADMIN_OPS_PERMISSIONS
    assert "inspection.accept" not in ADMIN_OPS_PERMISSIONS
    assert "inspection.reject" not in ADMIN_OPS_PERMISSIONS
    assert "technical_record.amend" not in ADMIN_OPS_PERMISSIONS
    assert "technical_record.amend" in CERTIFYING_PERMISSIONS
    assert "authorization.grant" in CERTIFYING_PERMISSIONS
    assert "authorization.grant" not in ADMIN_OPS_PERMISSIONS
    assert "authorization.grant" in ALL_OPS_PERMISSIONS


def test_dual_org_switch_isolates_aircraft_and_findings() -> None:
    _login("aviopec-supervisor")
    demo_finding = _create_wx_finding()
    demo_id = demo_finding["id"]
    assert demo_finding["aircraft_id"] == DEMO_AIRCRAFT_ID

    _login(DUAL_USERNAME)
    switched_a = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert switched_a.status_code == 200, switched_a.text
    assert switched_a.json()["organization"]["organization_id"] == DEMO_ORG_ID
    demo_aircraft = client.get("/api/v1/aviopec/aircraft")
    assert demo_aircraft.status_code == 200, demo_aircraft.text
    demo_ids = {row["id"] for row in demo_aircraft.json()}
    assert DEMO_AIRCRAFT_ID in demo_ids
    assert ALT_AIRCRAFT_ID not in demo_ids
    demo_findings = client.get("/api/v1/findings")
    assert demo_findings.status_code == 200, demo_findings.text
    finding_ids = {row["id"] for row in demo_findings.json()}
    assert demo_id in finding_ids

    switched_b = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert switched_b.status_code == 200, switched_b.text
    assert switched_b.json()["organization"]["organization_id"] == ALT_ORG_ID
    alt_aircraft = client.get("/api/v1/aviopec/aircraft")
    assert alt_aircraft.status_code == 200, alt_aircraft.text
    alt_ids = {row["id"] for row in alt_aircraft.json()}
    assert ALT_AIRCRAFT_ID in alt_ids
    assert DEMO_AIRCRAFT_ID not in alt_ids
    alt_findings = client.get("/api/v1/findings")
    assert alt_findings.status_code == 200, alt_findings.text
    assert demo_id not in {row["id"] for row in alt_findings.json()}

    hidden_finding = client.get(f"/api/v1/findings/{demo_id}")
    assert hidden_finding.status_code == 404
    hidden_aircraft = client.get(f"/api/v1/aviopec/aircraft/{DEMO_AIRCRAFT_ID}")
    assert hidden_aircraft.status_code == 404
    hidden_fleet = client.get(f"/api/v1/fleet/aircraft/{DEMO_AIRCRAFT_ID}")
    assert hidden_fleet.status_code == 404
    stale_query = client.get("/api/v1/aviopec/aircraft", params={"organization_id": DEMO_ORG_ID})
    assert stale_query.status_code == 403
    stale_fleet = client.get("/api/v1/fleet/aircraft", params={"organization_id": DEMO_ORG_ID})
    assert stale_fleet.status_code == 403
    stale_body = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "Cross-tenant create must fail",
            "description": "Must not create against Org A while active in Org B.",
            "ata_chapter": "46",
            "facility_id": DEMO_SITE_ID,
            "organization_id": DEMO_ORG_ID,
        },
    )
    assert stale_body.status_code in {403, 404, 422}


def test_inactive_expired_suspended_membership_cannot_activate() -> None:
    _login(DUAL_USERNAME)
    _set_membership(username=DUAL_USERNAME, organization_id=ALT_ORG_ID, status="SUSPENDED")
    try:
        denied = _switch(ALT_ORG_ID, ALT_SITE_ID)
        assert denied.status_code == 403, denied.text
        assert "suspended" in _detail_text(denied)
    finally:
        _set_membership(username=DUAL_USERNAME, organization_id=ALT_ORG_ID, status=MEMBERSHIP_STATUS_ACTIVE)

    _set_membership(
        username=DUAL_USERNAME,
        organization_id=ALT_ORG_ID,
        status=MEMBERSHIP_STATUS_ACTIVE,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1),
    )
    try:
        denied = _switch(ALT_ORG_ID, ALT_SITE_ID)
        assert denied.status_code == 403, denied.text
        assert "expired" in _detail_text(denied)
    finally:
        _set_membership(
            username=DUAL_USERNAME,
            organization_id=ALT_ORG_ID,
            status=MEMBERSHIP_STATUS_ACTIVE,
            expires_at=None,
        )

    _set_membership(username=DUAL_USERNAME, organization_id=ALT_ORG_ID, status="INVITED")
    try:
        denied = _switch(ALT_ORG_ID, ALT_SITE_ID)
        assert denied.status_code == 403, denied.text
    finally:
        _set_membership(username=DUAL_USERNAME, organization_id=ALT_ORG_ID, status=MEMBERSHIP_STATUS_ACTIVE)


def test_context_switch_is_audited() -> None:
    _login(DUAL_USERNAME)
    first = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert first.status_code == 200, first.text
    second = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert second.status_code == 200, second.text
    db = SessionLocal()
    try:
        rows = list(
            db.scalars(
                select(AuditEvent)
                .where(AuditEvent.action == ACTION_WORKSPACE_CONTEXT_CHANGED)
                .order_by(AuditEvent.occurred_at.desc())
            ).all()
        )
        assert rows
        latest = rows[0]
        assert latest.actor == DUAL_USERNAME
        assert latest.organization_id == ALT_ORG_ID
        assert latest.site_id == ALT_SITE_ID
        assert "previous_organization_id=" in (latest.details or "")
        assert "password" not in (latest.details or "").lower()
        assert "secret" not in (latest.details or "").lower()
    finally:
        db.close()


def test_admin_without_certifying_authorization_cannot_sign_or_inspect() -> None:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"}).status_code == 200
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    assert (
        client.post(
            f"/api/v1/work-items/{work_id}/maintenance-actions",
            json={"action_description": "Reloaded Graphical WX database on MFD2."},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/references",
            json={
                "work_item_id": work_id,
                "reference_type": "FTP",
                "document_number": "S100-462001D",
                "title": "Synthetic Graphical WX database load (demo only)",
                "revision": "D",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/attachments",
            json={
                "entity_type": "work_item",
                "entity_id": work_id,
                "filename": "mfd2-wx-screenshot.png",
                "file_type": "screenshot",
                "storage_path": "demo://synthetic/mfd2-wx-screenshot.png",
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"}).status_code == 200

    _login("aviopec-admin")
    pinned = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert pinned.status_code == 200, pinned.text
    me = client.get("/api/v1/ops/me")
    assert me.status_code == 200, me.text
    perms = set(me.json()["permissions"])
    assert "work.sign" not in perms
    assert "inspection.accept" not in perms
    assert "inspection.reject" not in perms
    assert "user.manage" in perms
    assert "authorization.grant" not in perms
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 403, signed.text

    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code == 201
    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    inspections = detail.get("inspections") or (detail.get("finding") or {}).get("inspections") or []
    submitted = [row for row in inspections if row.get("status") == "SUBMITTED"]
    assert submitted, detail
    inspection_id = submitted[-1]["id"]

    _login("aviopec-admin")
    _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    accepted = client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True})
    assert accepted.status_code == 403, accepted.text
    rejected = client.post(
        f"/api/v1/inspections/{inspection_id}/reject",
        json={"confirm": True, "rejection_reason": "Admin must not inspect by role."},
    )
    assert rejected.status_code == 403, rejected.text

    login("aviopec-inspector")
    _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    allowed = client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True})
    assert allowed.status_code == 200, allowed.text


def test_authorized_technician_and_inspector_retain_certifying_permissions() -> None:
    _login("aviopec-tech")
    _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    tech = set(client.get("/api/v1/ops/me").json()["permissions"])
    assert "work.sign" in tech
    assert "inspection.accept" not in tech
    _login("aviopec-inspector")
    _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    inspector = set(client.get("/api/v1/ops/me").json()["permissions"])
    assert "inspection.accept" in inspector
    assert "inspection.reject" in inspector
    assert "work.sign" not in inspector


def test_facility_scope_blocks_unassigned_site() -> None:
    login("aviopec-supervisor")
    finding = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "Annex-scoped defect for facility enforcement",
            "description": "Must not be signable by a YUL-scoped technician.",
            "ata_chapter": "46",
            "facility_id": "site-aviopec-yul-annex",
        },
    )
    assert finding.status_code == 201, finding.text
    finding_id = finding.json()["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"}).status_code == 200
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    assert (
        client.post(
            f"/api/v1/work-items/{work_id}/maintenance-actions",
            json={"action_description": "Attempted annex work from YUL membership."},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/references",
            json={
                "work_item_id": work_id,
                "reference_type": "FTP",
                "document_number": "S100-462001D",
                "title": "Synthetic annex procedure",
                "revision": "D",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/attachments",
            json={
                "entity_type": "work_item",
                "entity_id": work_id,
                "filename": "annex.png",
                "file_type": "screenshot",
                "storage_path": "demo://synthetic/annex.png",
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"}).status_code == 200
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert denied.status_code == 403, denied.text


def test_workspace_switch_clears_step_up() -> None:
    from app.core.config import settings
    from app.security.sessions import session_store

    _login(DUAL_USERNAME)
    first = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert first.status_code == 200, first.text
    session_id = client.cookies.get(settings.session_cookie_name) or ""
    assert session_id
    live = session_store.get(session_id)
    assert live is not None
    live["step_up_until"] = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=10)).isoformat()
    session_store.save(session_id, live)
    switched = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert switched.status_code == 200, switched.text
    after = session_store.get(session_id)
    assert after is not None
    assert not str(after.get("step_up_until") or "").strip()
