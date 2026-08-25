"""Checkpoint 2 — certifying authorization grant-path hardening."""

from __future__ import annotations

import uuid

from app.findings.constants import (
    ADMIN_OPS_PERMISSIONS,
    ALT_ORG_ID,
    ALT_SITE_ID,
    CERTIFYING_PERMISSIONS,
    DEMO_SITE_ID,
    DUAL_USERNAME,
    PERM_AUTHORIZATION_GRANT,
)
from app.security.sessions import session_store
from app.core.config import settings
from test_aviopec_admin import ADMIN, login_admin, login_grantor
from test_aviopec_hardening import client, login
from test_aviopec_workspace import _login, _switch


def _detail(response) -> str:
    body = response.json()
    detail = body.get("detail")
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("code") or detail).lower()
    return str(detail or "").lower()


def _code(response) -> str | None:
    detail = response.json().get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    return None


def _grant_payload(**overrides) -> dict:
    payload = {
        "auth_type": "stamp",
        "status": "active",
        "scope": "checkpoint-2",
        "notes": f"grant-{uuid.uuid4().hex[:8]}",
    }
    payload.update(overrides)
    return payload


def _blank_workspace() -> None:
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid, "missing session cookie"
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)


def test_permission_catalog_excludes_grant_from_administrator() -> None:
    assert PERM_AUTHORIZATION_GRANT in CERTIFYING_PERMISSIONS
    assert PERM_AUTHORIZATION_GRANT not in ADMIN_OPS_PERMISSIONS
    login_admin()
    perms = set(client.get("/api/v1/ops/me").json()["permissions"])
    assert PERM_AUTHORIZATION_GRANT not in perms
    assert "user.manage" in perms
    login_grantor()
    granted = set(client.get("/api/v1/ops/me").json()["permissions"])
    assert PERM_AUTHORIZATION_GRANT in granted


def test_authorized_certifying_grant_allowed() -> None:
    login_grantor()
    response = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(auth_type="maintenance_signoff", facility_id=DEMO_SITE_ID),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["auth_type"] == "maintenance_signoff"
    assert body["facility_id"] == DEMO_SITE_ID
    assert body["granted_by_username"] == "aviopec-supervisor"


def test_user_without_privileged_grant_permission_denied() -> None:
    login("aviopec-tech")
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(),
    )
    assert denied.status_code == 403, denied.text
    assert "authorization.grant" in _detail(denied) or "permission" in _detail(denied)

    login("aviopec-inspector")
    denied_insp = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(auth_type="inspector"),
    )
    assert denied_insp.status_code == 403, denied_insp.text


def test_generic_administrator_cannot_grant_or_patch_certifying_authorization() -> None:
    login_grantor()
    listed = client.get(f"{ADMIN}/personnel/aviopec-tech/authorizations")
    assert listed.status_code == 200, listed.text
    stamp_id = next(
        row["id"]
        for row in listed.json()
        if row["auth_type"] in {"stamp", "maintenance_signoff", "aca"}
    )

    login_admin()
    denied_create = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(auth_type="aca"),
    )
    assert denied_create.status_code == 403, denied_create.text
    assert "authorization.grant" in _detail(denied_create) or "permission" in _detail(denied_create)

    denied_patch = client.patch(
        f"{ADMIN}/authorizations/{stamp_id}",
        json={"notes": "admin wildcard must not rewrite certifying stamps"},
    )
    assert denied_patch.status_code == 403, denied_patch.text

    status_ok = client.patch(
        f"{ADMIN}/personnel/aviopec-viewer",
        json={"status": "active", "change_reason": "non-certifying personnel update"},
    )
    assert status_ok.status_code == 200, status_ok.text


def test_grant_without_valid_step_up_denied(monkeypatch) -> None:
    monkeypatch.setattr("app.security.controlled_actions.interactive_mfa_required", lambda: True)
    login_grantor()
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(auth_type="inspector"),
    )
    assert denied.status_code == 403, denied.text
    assert _code(denied) == "step_up_required"

    login_grantor()
    listed = client.get(f"{ADMIN}/personnel/aviopec-tech/authorizations")
    stamp_id = next(
        row["id"] for row in listed.json() if row["auth_type"] in {"stamp", "maintenance_signoff", "aca"}
    )
    denied_patch = client.patch(f"{ADMIN}/authorizations/{stamp_id}", json={"notes": "no step-up"})
    assert denied_patch.status_code == 403, denied_patch.text
    assert _code(denied_patch) == "step_up_required"


def test_cross_organization_grant_denied() -> None:
    login("operator")
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-tech/authorizations",
        json=_grant_payload(),
    )
    assert denied.status_code in {403, 404}, denied.text

    _login(DUAL_USERNAME)
    assert _switch(ALT_ORG_ID, ALT_SITE_ID).status_code == 200
    denied_alt = client.post(
        f"{ADMIN}/personnel/aviopec-tech/authorizations",
        json=_grant_payload(),
    )
    assert denied_alt.status_code in {403, 404}, denied_alt.text

    login_grantor()
    listed = client.get(f"{ADMIN}/personnel/aviopec-tech/authorizations")
    stamp_id = next(
        row["id"] for row in listed.json() if row["auth_type"] in {"stamp", "maintenance_signoff", "aca"}
    )
    _login(DUAL_USERNAME)
    assert _switch(ALT_ORG_ID, ALT_SITE_ID).status_code == 200
    hidden_patch = client.patch(f"{ADMIN}/authorizations/{stamp_id}", json={"notes": "cross-org patch"})
    assert hidden_patch.status_code in {403, 404}, hidden_patch.text


def test_foreign_and_unknown_facility_denied() -> None:
    login_grantor()
    foreign = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(facility_id=ALT_SITE_ID),
    )
    assert foreign.status_code == 404, foreign.text

    unknown = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(facility_id="facility-does-not-exist"),
    )
    assert unknown.status_code == 404, unknown.text

    listed = client.get(f"{ADMIN}/personnel/aviopec-tech/authorizations")
    stamp_id = next(
        row["id"] for row in listed.json() if row["auth_type"] in {"stamp", "maintenance_signoff", "aca"}
    )
    patch_foreign = client.patch(
        f"{ADMIN}/authorizations/{stamp_id}",
        json={"facility_id": ALT_SITE_ID},
    )
    assert patch_foreign.status_code == 404, patch_foreign.text
    patch_unknown = client.patch(
        f"{ADMIN}/authorizations/{stamp_id}",
        json={"facility_id": "no-such-site"},
    )
    assert patch_unknown.status_code == 404, patch_unknown.text


def test_ineligible_person_denied() -> None:
    login_admin()
    paused = client.patch(
        f"{ADMIN}/personnel/aviopec-viewer",
        json={"status": "inactive", "change_reason": "ineligible grant subject"},
    )
    assert paused.status_code == 200, paused.text
    try:
        login_grantor()
        denied = client.post(
            f"{ADMIN}/personnel/aviopec-viewer/authorizations",
            json=_grant_payload(auth_type="inspector"),
        )
        assert denied.status_code == 403, denied.text
        assert "active" in _detail(denied) or "personnel" in _detail(denied)
    finally:
        login_admin()
        restored = client.patch(
            f"{ADMIN}/personnel/aviopec-viewer",
            json={"status": "active", "change_reason": "restore after ineligible grant test"},
        )
        assert restored.status_code == 200, restored.text

    login_grantor()
    missing = client.post(
        f"{ADMIN}/personnel/no-such-aviopec-user/authorizations",
        json=_grant_payload(),
    )
    assert missing.status_code == 404, missing.text


def test_ordinary_personnel_api_cannot_mint_certifying_authorization() -> None:
    login("operator")
    employees = client.get("/api/v1/personnel/employees")
    assert employees.status_code == 200, employees.text
    emp_id = next(row["id"] for row in employees.json() if row.get("employee_number") == "E-1001")
    for auth_type in ("stamp", "aca", "independent_inspection"):
        denied = client.post(
            f"/api/v1/personnel/employees/{emp_id}/authorizations",
            json={"auth_type": auth_type, "scope": "privilege-escalation"},
        )
        assert denied.status_code == 403, denied.text
        assert "privileged" in _detail(denied) or "certifying" in _detail(denied)

    login_admin()
    demo_people = client.get("/api/v1/personnel/employees")
    assert demo_people.status_code == 200, demo_people.text
    tech = next(row for row in demo_people.json() if row.get("user_username") == "aviopec-tech")
    admin_mint = client.post(
        f"/api/v1/personnel/employees/{tech['id']}/authorizations",
        json={"auth_type": "stamp", "scope": "admin-personnel-api"},
    )
    assert admin_mint.status_code == 403, admin_mint.text


def test_legitimate_non_certifying_personnel_update_allowed() -> None:
    login("operator")
    emp = next(
        row
        for row in client.get("/api/v1/personnel/employees").json()
        if row.get("employee_number") == "E-1001"
    )
    updated = client.patch(
        f"/api/v1/personnel/employees/{emp['id']}",
        json={"position_title": emp["position_title"] or "Aircraft Maintenance Engineer"},
    )
    assert updated.status_code == 200, updated.text
    qual = client.post(
        f"/api/v1/personnel/employees/{emp['id']}/qualifications",
        json={"qualification_type": "training", "code": f"C2-{uuid.uuid4().hex[:6]}", "authority": "internal"},
    )
    assert qual.status_code == 201, qual.text

    login_admin()
    personnel = client.patch(
        f"{ADMIN}/personnel/aviopec-viewer",
        json={"status": "active", "change_reason": "legitimate non-certifying personnel status"},
    )
    assert personnel.status_code == 200, personnel.text


def test_audit_record_generated_for_successful_grant() -> None:
    login_grantor()
    notes = f"audit-{uuid.uuid4().hex[:10]}"
    granted = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(auth_type="records_controller", notes=notes),
    )
    assert granted.status_code == 201, granted.text
    auth_id = granted.json()["id"]
    audit = client.get(
        f"{ADMIN}/audit",
        params={"event_type": "AUTHORIZATION_GRANTED", "entity_id": auth_id},
    )
    assert audit.status_code == 200, audit.text
    rows = audit.json()
    assert rows, audit.text
    assert any(row.get("entity_id") == auth_id for row in rows)


def test_self_grant_denied_for_privileged_grantor() -> None:
    login_grantor()
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-supervisor/authorizations",
        json=_grant_payload(auth_type="aca"),
    )
    assert denied.status_code == 403, denied.text
    assert "self-grant" in _detail(denied) or "certifying" in _detail(denied)


def test_empty_workspace_cannot_grant() -> None:
    login_grantor()
    _blank_workspace()
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json=_grant_payload(),
    )
    assert denied.status_code == 400, denied.text
    assert "workspace" in _detail(denied) or "organization" in _detail(denied)


def test_admin_ui_requires_grant_permission_for_mutations() -> None:
    from pathlib import Path

    admin_js = (Path(__file__).resolve().parents[2] / "frontend" / "js" / "aviopec-admin.js").read_text(
        encoding="utf-8"
    )
    assert 'perms: ["user.manage", "authorization.grant"]' in admin_js
    assert 'can("authorization.grant")' in admin_js
    assert 'session_role === "Administrator"' not in admin_js
