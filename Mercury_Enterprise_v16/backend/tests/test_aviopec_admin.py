"""AVIOPEC administration, numbering, inspection policy, reopen, amendment, audit."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.aviopec.workflow import CLOSED, IN_WORK, REOPENED, IllegalFindingTransition, transition_finding_status
from app.database import SessionLocal
from app.findings.constants import DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_SITE_ID
from app.findings.models import AviopecNumberingRule, AviopecProfile, OpsSignature
from app.org.models import Organization
from app.personnel.models import PersonnelAuthorization, PersonnelEmployee
from test_aviopec_hardening import _create_wx_finding, _prepare_signed_work, client, login

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ADMIN = "/api/v1/aviopec/admin"
DEMO_USERS = (
    "aviopec-admin",
    "aviopec-supervisor",
    "aviopec-tech",
    "aviopec-inspector",
    "aviopec-viewer",
)


def _reset_demo_controlled_state() -> None:
    """Keep the shared pytest SQLite DB from leaking inactive/expired demo identities."""
    db = SessionLocal()
    try:
        for username in DEMO_USERS:
            profile = db.scalar(
                select(AviopecProfile).where(
                    AviopecProfile.organization_id == DEMO_ORG_ID,
                    AviopecProfile.username == username,
                )
            )
            if profile is not None:
                profile.status = "active"
            employee = db.scalar(
                select(PersonnelEmployee).where(
                    PersonnelEmployee.organization_id == DEMO_ORG_ID,
                    PersonnelEmployee.user_username == username,
                )
            )
            if employee is not None:
                employee.status = "active"
                for auth in db.scalars(
                    select(PersonnelAuthorization).where(PersonnelAuthorization.employee_id == employee.id)
                ).all():
                    if auth.status in {"expired", "inactive", "suspended"} or auth.expires_at is not None:
                        auth.status = "active"
                        auth.expires_at = None
        org = db.get(Organization, DEMO_ORG_ID)
        if org is not None:
            org.independent_inspection_required = "true"
        rule = db.scalar(
            select(AviopecNumberingRule).where(
                AviopecNumberingRule.organization_id == DEMO_ORG_ID,
                AviopecNumberingRule.entity_type == "finding",
            )
        )
        if rule is not None:
            rule.prefix = "AVP"
            rule.active = "true"
            rule.sequence_length = 6
        db.commit()
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _aviopec_admin_demo_state():
    _reset_demo_controlled_state()
    yield
    _reset_demo_controlled_state()

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ADMIN = "/api/v1/aviopec/admin"


def login_admin() -> None:
    """aviopec-admin is a platform Administrator; pin session to the demo tenant."""
    login("aviopec-admin")
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text


def login_grantor() -> None:
    """Supervisor overlay holds authorization.grant; Administrator does not."""
    login("aviopec-supervisor")


def _restore_numbering() -> None:
    login_admin()
    response = client.patch(
        f"{ADMIN}/numbering",
        json={
            "prefix": "AVP",
            "sequence_length": 6,
            "include_year": True,
            "include_type": True,
            "include_facility": False,
            "separator": "-",
            "type_token_mode": "model",
            "active": True,
            "change_reason": "test restore",
        },
    )
    assert response.status_code == 200, response.text


def _restore_policy(enabled: bool = True) -> None:
    login_admin()
    response = client.patch(
        f"{ADMIN}/inspection-policy",
        json={
            "independent_inspection_required": enabled,
            "change_reason": "test restore policy",
            "scope_type": "organization",
        },
    )
    assert response.status_code == 200, response.text


def _restore_personnel(username: str, status: str = "active") -> None:
    login_admin()
    client.patch(f"{ADMIN}/personnel/{username}", json={"status": status, "change_reason": "test restore"})


def _open_work(finding_id: str) -> dict:
    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    items = detail["work_items"]
    open_items = [w for w in items if w["status"] not in {"CLOSED", "CANCELLED"}]
    return open_items[-1] if open_items else items[-1]


def _submitted_inspection(finding_id: str) -> dict:
    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    submitted = [row for row in detail["inspections"] if row["status"] == "SUBMITTED"]
    assert submitted, detail["inspections"]
    return submitted[-1]


def _sign_current_work(finding_id: str) -> None:
    work = _open_work(finding_id)
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work['id']}/start", json={}).status_code == 200
    assert (
        client.post(
            f"/api/v1/work-items/{work['id']}/maintenance-actions",
            json={"action_description": "Performed controlled follow-up maintenance on MFD2."},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/references",
            json={
                "work_item_id": work["id"],
                "reference_type": "FTP",
                "document_number": "S100-462001D",
                "title": "Synthetic follow-up procedure",
                "revision": "D",
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/work-items/{work['id']}/complete", json={"actual_hours": "1.00"}).status_code == 200
    signed = client.post(f"/api/v1/work-items/{work['id']}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text


def _close_via_inspection(finding_id: str) -> dict:
    cycle = _submitted_inspection(finding_id)
    login("aviopec-inspector")
    accepted = client.post(f"/api/v1/inspections/{cycle['id']}/accept", json={"confirm": True})
    assert accepted.status_code == 200, accepted.text
    return client.get(f"/api/v1/findings/{finding_id}").json()


def test_reopened_is_an_explicit_state_machine_status():
    started = transition_finding_status(CLOSED, REOPENED)
    assert started.to_status == REOPENED
    assert started.event_type == "FINDING_REOPENED"
    onward = transition_finding_status(REOPENED, IN_WORK)
    assert onward.to_status == IN_WORK
    try:
        transition_finding_status(CLOSED, "OPEN")
        raise AssertionError("CLOSED must not jump to OPEN")
    except IllegalFindingTransition:
        pass


def test_unauthorized_admin_access_denied():
    login("aviopec-tech")
    assert client.get(f"{ADMIN}/numbering").status_code == 403
    assert client.patch(f"{ADMIN}/numbering", json={"prefix": "HACK", "permissions": ["*"]}).status_code == 403
    assert client.get(f"{ADMIN}/inspection-policy").status_code == 403
    assert client.patch(
        f"{ADMIN}/inspection-policy",
        json={"independent_inspection_required": False, "change_reason": "should fail"},
    ).status_code == 403
    assert client.get(f"{ADMIN}/roles").status_code == 403
    assert client.get(f"{ADMIN}/personnel").status_code == 403
    assert client.get(f"{ADMIN}/facilities").status_code == 403
    assert client.get(f"{ADMIN}/audit").status_code == 403
    login("aviopec-supervisor")
    assert client.get(f"{ADMIN}/numbering").status_code == 403
    assert client.patch(
        f"{ADMIN}/inspection-policy",
        json={"independent_inspection_required": False, "change_reason": "supervisor cannot"},
    ).status_code == 403
    assert client.get(f"{ADMIN}/roles").status_code == 403
    listed = client.get(f"{ADMIN}/personnel")
    assert listed.status_code == 200, listed.text
    assert client.get(f"{ADMIN}/facilities").status_code == 200


def test_cross_tenant_audit_access_denied():
    login_admin()
    own = client.get(f"{ADMIN}/audit")
    assert own.status_code == 200, own.text
    login("operator")
    hidden = client.get(f"{ADMIN}/audit", params={"organization_id": DEMO_ORG_ID})
    assert hidden.status_code == 404
    login_admin()
    other = client.get(f"{ADMIN}/audit", params={"organization_id": "org-aviation-east"})
    assert other.status_code == 404


def test_numbering_rule_change_preview_and_existing_numbers_stay():
    login("aviopec-tech")
    finding = _create_wx_finding()
    original_number = finding["finding_number"]
    login_admin()
    before = client.get(f"{ADMIN}/numbering")
    assert before.status_code == 200, before.text
    sequence_before = before.json()["sequence"]
    preview = client.post(
        f"{ADMIN}/numbering/preview",
        json={
            "prefix": "AVP",
            "type_token": "CL35",
            "year": 2026,
            "sequence": 1284,
            "sequence_length": 6,
        },
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["preview"] == "AVP-CL35-2026-001284"
    assert preview.json()["consumes_sequence"] is False
    after_preview = client.get(f"{ADMIN}/numbering").json()["sequence"]
    assert after_preview == sequence_before
    try:
        changed = client.patch(
            f"{ADMIN}/numbering",
            json={
                "prefix": "AVX",
                "sequence_length": 6,
                "include_year": True,
                "include_type": True,
                "separator": "-",
                "type_token_mode": "model",
                "active": True,
                "change_reason": "admin numbering test",
            },
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["prefix"] == "AVX"
        assert changed.json()["sequence"] == sequence_before
        fetched = client.get(f"/api/v1/findings/{finding['id']}").json()["finding"]
        assert fetched["finding_number"] == original_number
        audit = client.get(f"{ADMIN}/audit", params={"event_type": "NUMBERING_RULE_CHANGED"})
        assert audit.status_code == 200
        assert audit.json()
        timeline = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline")
        assert timeline.status_code == 200, timeline.text
        assert "NUMBERING_RULE_CHANGED" not in {row["event_type"] for row in timeline.json()}
    finally:
        _restore_numbering()


def test_roles_catalog_is_read_only_and_grouped():
    login_admin()
    roles = client.get(f"{ADMIN}/roles")
    assert roles.status_code == 200, roles.text
    labels = {row["label"] for row in roles.json()}
    assert "Administrator" in labels
    assert "Technician / AME" in labels
    assert "Read-Only / Customer" in labels
    assert all(row["editable"] is False for row in roles.json())
    tech = next(row for row in roles.json() if row["role"] == "technician")
    assert "Work" in tech["groups"]
    assert "work.sign" in tech["groups"]["Work"]
    assert client.patch(f"{ADMIN}/roles", json={"role": "technician", "permissions": ["*"]}).status_code in {
        404,
        405,
        422,
    }
    assert client.post(f"{ADMIN}/roles", json={"role": "superuser", "permissions": ["*"]}).status_code in {
        404,
        405,
        422,
    }


def test_organization_and_facility_admin_are_audited_no_hard_delete():
    login_admin()
    org = client.get(f"{ADMIN}/organization")
    assert org.status_code == 200, org.text
    body = org.json()
    assert "legal_name" in body
    assert "default_timezone" in body
    patched = client.patch(
        f"{ADMIN}/organization",
        json={"default_timezone": "America/Toronto", "change_reason": "timezone test"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["default_timezone"] == "America/Toronto"
    facilities = client.get(f"{ADMIN}/facilities")
    assert facilities.status_code == 200
    facility_id = facilities.json()[0]["facility_id"]
    assert client.delete(f"{ADMIN}/facilities/{facility_id}").status_code in {404, 405, 422}
    updated = client.patch(
        f"{ADMIN}/facilities/{facility_id}",
        json={"city": "Montreal", "status": "active", "change_reason": "city label"},
    )
    assert updated.status_code == 200, updated.text
    events = {row["event_type"] for row in client.get(f"{ADMIN}/audit").json()}
    assert "ORGANIZATION_UPDATED" in events
    assert "FACILITY_UPDATED" in events


def test_inspection_policy_enforcement_and_audit():
    finding, _work_id, signature_id = _prepare_signed_work()
    original_sig_user = None
    try:
        login_admin()
        missing_reason = client.patch(
            f"{ADMIN}/inspection-policy",
            json={"independent_inspection_required": True},
        )
        assert missing_reason.status_code == 422
        enabled = client.get(f"{ADMIN}/inspection-policy")
        assert enabled.status_code == 200
        assert enabled.json()["independent_inspection_required"] is True
        db = SessionLocal()
        try:
            row = db.get(OpsSignature, signature_id)
            assert row is not None
            original_sig_user = row.username
            row.username = "aviopec-inspector"
            db.commit()
        finally:
            db.close()
        cycle_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
        login("aviopec-inspector")
        blocked = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
        assert blocked.status_code == 409, blocked.text
        login_admin()
        disabled = client.patch(
            f"{ADMIN}/inspection-policy",
            json={
                "independent_inspection_required": False,
                "change_reason": "temporarily allow same-person inspection for test",
            },
        )
        assert disabled.status_code == 200, disabled.text
        assert disabled.json()["independent_inspection_required"] is False
        login("aviopec-inspector")
        allowed = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
        assert allowed.status_code == 200, allowed.text
        login_admin()
        policy_events = client.get(f"{ADMIN}/audit", params={"event_type": "INSPECTION_POLICY_CHANGED"})
        assert policy_events.json()
        latest = policy_events.json()[0]
        blob = f"{latest.get('before_state') or ''} {latest.get('after_state') or ''} {latest.get('metadata_json') or ''}".lower()
        assert "independent" in blob or "true" in blob or "false" in blob
    finally:
        if original_sig_user:
            db = SessionLocal()
            try:
                row = db.get(OpsSignature, signature_id)
                if row is not None:
                    row.username = original_sig_user
                    db.commit()
            finally:
                db.close()
        _restore_policy(True)


def test_valid_inspector_accepted_when_independent():
    finding, _work_id, _sig = _prepare_signed_work()
    closed = _close_via_inspection(finding["id"])
    assert closed["finding"]["status"] == "CLOSED"


def test_expired_inspector_authorization_denied():
    finding, _work_id, _sig = _prepare_signed_work()
    login_admin()
    auths = client.get(f"{ADMIN}/personnel/aviopec-inspector/authorizations")
    assert auths.status_code == 200, auths.text
    auth_id = next(row["id"] for row in auths.json() if row["auth_type"] in {"inspector", "independent_inspection", "aca"})
    past = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None).isoformat()
    try:
        login_grantor()
        expired = client.patch(f"{ADMIN}/authorizations/{auth_id}", json={"expires_at": past, "status": "active"})
        assert expired.status_code == 200, expired.text
        cycle_id = _submitted_inspection(finding["id"])["id"]
        login("aviopec-inspector")
        denied = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
        assert denied.status_code == 403, denied.text
    finally:
        login_grantor()
        client.patch(f"{ADMIN}/authorizations/{auth_id}", json={"expires_at": None, "status": "active"})


def test_inactive_technician_denied_signoff():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"}).status_code == 200
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Prepared sign-off that should later be denied."},
    )
    client.post(
        "/api/v1/references",
        json={"work_item_id": work_id, "reference_type": "AMM", "document_number": "AMM-46", "title": "Synthetic"},
    )
    client.post(f"/api/v1/work-items/{work_id}/complete", json={})
    try:
        login_admin()
        paused = client.patch(
            f"{ADMIN}/personnel/aviopec-tech",
            json={"status": "inactive", "change_reason": "temporary inactivation for test"},
        )
        assert paused.status_code == 200, paused.text
        login("aviopec-tech")
        denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        assert denied.status_code == 403, denied.text
    finally:
        _restore_personnel("aviopec-tech")


def test_permission_without_authorization_and_authorization_without_permission():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    login("aviopec-tech")
    client.post(f"/api/v1/work-items/{work_id}/start", json={})
    client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Work recorded before stamp expiry."},
    )
    client.post(
        "/api/v1/references",
        json={"work_item_id": work_id, "reference_type": "AMM", "document_number": "AMM-46", "title": "Synthetic"},
    )
    client.post(f"/api/v1/work-items/{work_id}/complete", json={})
    login_admin()
    auths = client.get(f"{ADMIN}/personnel/aviopec-tech/authorizations").json()
    stamp_id = next(row["id"] for row in auths if row["auth_type"] in {"stamp", "maintenance_signoff", "aca"})
    past = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None).isoformat()
    try:
        login_grantor()
        client.patch(f"{ADMIN}/authorizations/{stamp_id}", json={"expires_at": past, "status": "active"})
        login("aviopec-tech")
        denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        assert denied.status_code == 403, denied.text
    finally:
        login_grantor()
        client.patch(f"{ADMIN}/authorizations/{stamp_id}", json={"expires_at": None, "status": "active"})

    login_grantor()
    granted = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json={"auth_type": "INSPECTOR", "status": "active", "notes": "auth without permission"},
    )
    assert granted.status_code == 201, granted.text
    login("aviopec-viewer")
    finding2, _work, _sig = _prepare_signed_work()
    cycle_id = _submitted_inspection(finding2["id"])["id"]
    login("aviopec-viewer")
    denied_perm = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
    assert denied_perm.status_code == 403, denied_perm.text


def test_closed_finding_normal_edit_denied():
    finding, work_id, _sig = _prepare_signed_work()
    _close_via_inspection(finding["id"])
    login("aviopec-tech")
    locked = client.patch(f"/api/v1/findings/{finding['id']}", json={"title": "must not edit closed"})
    assert locked.status_code == 409
    assert (
        client.post(
            f"/api/v1/work-items/{work_id}/maintenance-actions",
            json={"action_description": "cannot mutate closed work"},
        ).status_code
        == 409
    )


def test_authorized_reopen_preserves_closure_and_requires_reason():
    finding, _work_id, _sig = _prepare_signed_work()
    closed = _close_via_inspection(finding["id"])
    finding_id = finding["id"]
    original_number = closed["finding"]["finding_number"]
    original_statement = closed["finding"]["closure_statement"]
    original_closed_by = closed["finding"]["closed_by"]
    record = closed["technical_record"]
    original_snapshot = record["snapshot"]
    login("aviopec-tech")
    assert client.post(f"/api/v1/findings/{finding_id}/reopen", json={"reason": "technician cannot reopen this"}).status_code == 403
    login("aviopec-supervisor")
    missing = client.post(f"/api/v1/findings/{finding_id}/reopen", json={"reason": ""})
    assert missing.status_code == 422
    short = client.post(f"/api/v1/findings/{finding_id}/reopen", json={"reason": "too few"})
    assert short.status_code == 422
    reopened = client.post(
        f"/api/v1/findings/{finding_id}/reopen",
        json={"reason": "Additional troubleshooting required after original closure."},
    )
    assert reopened.status_code == 200, reopened.text
    body = reopened.json()
    assert body["status"] == "REOPENED"
    assert body["finding_number"] == original_number
    assert body["original_closed_by"] == original_closed_by
    assert body["original_closure_statement"] == original_statement
    assert body["reopen_reason"]
    assert body["reopen_count"] == 1
    login("aviopec-tech")
    still_locked_old = client.patch(f"/api/v1/findings/{finding_id}", json={"title": "still cannot pretend closed never happened"})
    assert still_locked_old.status_code in {200, 409}
    if still_locked_old.status_code == 200:
        assert client.get(f"/api/v1/findings/{finding_id}").json()["finding"]["original_closure_statement"] == original_statement
    timeline = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline")
    types = {row["event_type"] for row in timeline.json()}
    assert "FINDING_REOPENED" in types
    login("aviopec-supervisor")
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
    _sign_current_work(finding_id)
    reclosed = _close_via_inspection(finding_id)
    assert reclosed["finding"]["status"] == "CLOSED"
    assert reclosed["finding"]["original_closure_statement"] == original_statement
    record_after = reclosed["technical_record"]
    assert record_after["snapshot"] == original_snapshot
    assert record_after["latest_revision"] == 2
    revs = {int(row["revision"]): row for row in record_after["revisions"]}
    assert 1 in revs and 2 in revs
    assert revs[1]["snapshot"] == original_snapshot
    assert revs[2]["snapshot"] != original_snapshot or revs[2]["closed_at"] != revs[1]["closed_at"]
    timeline2 = {row["event_type"] for row in client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline").json()}
    assert "FINDING_RECLOSED" in timeline2
    assert "TECHNICAL_RECORD_REVISION_CREATED" in timeline2


def test_controlled_amendment_preserves_original_and_requires_reason():
    finding, _work_id, _sig = _prepare_signed_work()
    closed = _close_via_inspection(finding["id"])
    record = closed["technical_record"]
    original = record["snapshot"]
    login("aviopec-tech")
    denied = client.post(
        f"/api/v1/technical-records/{record['id']}/amendments",
        json={"amended_value": "tech cannot amend", "reason": "trying to rewrite history"},
    )
    assert denied.status_code == 403
    login_admin()
    admin_denied = client.post(
        f"/api/v1/technical-records/{record['id']}/amendments",
        json={
            "amended_value": "admin cannot amend by platform role",
            "reason": "Administrator wildcard must not rewrite technical records.",
            "field_path": "notes",
        },
    )
    assert admin_denied.status_code == 403, admin_denied.text
    login("aviopec-supervisor")
    missing = client.post(
        f"/api/v1/technical-records/{record['id']}/amendments",
        json={"amended_value": "note", "reason": ""},
    )
    assert missing.status_code in {400, 422}
    amended = client.post(
        f"/api/v1/technical-records/{record['id']}/amendments",
        json={
            "amended_value": "Corrected ATA zone annotation. Original work remains.",
            "reason": "Clerical correction of zone text after records review.",
            "field_path": "notes",
        },
    )
    assert amended.status_code == 201, amended.text
    body = amended.json()
    assert body["snapshot"] == original
    assert body["amendments"]
    assert body["amendments"][0]["reason"]
    assert body["amendments"][0]["actor_username"] == "aviopec-supervisor"
    login_admin()
    audit = client.get(f"{ADMIN}/audit", params={"event_type": "RECORD_AMENDED"})
    assert audit.json()
    timeline = {row["event_type"] for row in client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline").json()}
    assert "RECORD_AMENDED" in timeline


def test_cannot_deactivate_self_or_delete_personnel():
    login_admin()
    denied = client.patch(
        f"{ADMIN}/personnel/aviopec-admin",
        json={"status": "inactive", "change_reason": "self lockout"},
    )
    assert denied.status_code == 409
    people = client.get(f"{ADMIN}/personnel")
    assert people.status_code == 200
    assert any(row["username"] == "aviopec-tech" for row in people.json())
    assert client.delete(f"{ADMIN}/personnel/aviopec-tech").status_code in {404, 405, 422}


def test_admin_ui_is_wired():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert 'id="aviopecAdminWorkspace"' in html
    js = (FRONTEND / "js" / "aviopec-admin.js").read_text(encoding="utf-8")
    assert "Numbering Rules" in js
    assert "Independent Inspection Required" in js
    assert "/aviopec/admin" in js
    registry = (FRONTEND / "js" / "ux2" / "registry.js").read_text(encoding="utf-8")
    assert "aviopecAdmin" in registry
    findings_js = (FRONTEND / "js" / "aviopec.js").read_text(encoding="utf-8")
    assert "Reopen finding" in findings_js
    assert "Original record" in findings_js
    assert "Amendments" in findings_js


def test_wrong_tenant_authorization_denied():
    finding, _work_id, _sig = _prepare_signed_work()
    cycle_id = _submitted_inspection(finding["id"])["id"]
    login("operator")
    denied = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
    assert denied.status_code in {403, 404}
    login_admin()
    east_auth = client.get(f"{ADMIN}/personnel/aviopec-inspector/authorizations")
    assert east_auth.status_code == 200
    login("operator")
    hidden = client.get(f"{ADMIN}/personnel/aviopec-inspector/authorizations")
    assert hidden.status_code in {403, 404}


def test_suspended_personnel_denied_signoff():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"}).status_code == 200
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Prepared sign-off that should later be denied for suspension."},
    )
    client.post(
        "/api/v1/references",
        json={"work_item_id": work_id, "reference_type": "AMM", "document_number": "AMM-46", "title": "Synthetic"},
    )
    client.post(f"/api/v1/work-items/{work_id}/complete", json={})
    try:
        login_admin()
        paused = client.patch(
            f"{ADMIN}/personnel/aviopec-tech",
            json={"status": "suspended", "change_reason": "temporary suspension for test"},
        )
        assert paused.status_code == 200, paused.text
        login("aviopec-tech")
        denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        assert denied.status_code == 403, denied.text
    finally:
        _restore_personnel("aviopec-tech")
