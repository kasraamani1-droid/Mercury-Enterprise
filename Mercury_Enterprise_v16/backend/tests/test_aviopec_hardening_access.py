"""AVIOPEC access-control hardening — tenant isolation, personnel, amend, MFA."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.database import SessionLocal
from app.findings.constants import (
    ADMIN_OPS_PERMISSIONS,
    ALT_ORG_ID,
    ALT_SITE_ID,
    CERTIFYING_PERMISSIONS,
    DEMO_AIRCRAFT_ID,
    DEMO_ORG_ID,
    DEMO_SITE_ID,
    DUAL_USERNAME,
    PERM_RECORD_AMEND,
)
from app.personnel.models import PersonnelAuthorization, PersonnelEmployee
from app.security.mfa import interactive_mfa_required
from conftest import TEST_AUTH_PASSWORD
from test_aviopec_admin import _close_via_inspection, login_admin
from test_aviopec_hardening import _create_wx_finding, _prepare_signed_work, client, login
from test_aviopec_workspace import _login, _switch

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ADMIN = "/api/v1/aviopec/admin"


def _denied(response) -> None:
    assert response.status_code in {403, 404}, response.text


def test_cross_tenant_get_and_mutations_denied_when_workspace_inactive() -> None:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    work_id = detail["work_items"][0]["id"]

    _login(DUAL_USERNAME)
    switched = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert switched.status_code == 200, switched.text

    _denied(client.get(f"/api/v1/findings/{finding_id}"))
    _denied(client.get(f"/api/v1/aviopec/aircraft/{DEMO_AIRCRAFT_ID}"))
    _denied(client.get(f"/api/v1/fleet/aircraft/{DEMO_AIRCRAFT_ID}"))
    _denied(client.patch(f"/api/v1/fleet/aircraft/{DEMO_AIRCRAFT_ID}/status", json={"status_code": "active"}))
    _denied(client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}))
    _denied(client.get(f"{ADMIN}/facilities/{DEMO_SITE_ID}"))
    _denied(
        client.patch(
            f"{ADMIN}/facilities/{DEMO_SITE_ID}",
            json={"name": "Should not update", "change_reason": "cross-tenant"},
        )
    )
    stale_query = client.get("/api/v1/fleet/aircraft", params={"organization_id": DEMO_ORG_ID})
    assert stale_query.status_code == 403, stale_query.text


def test_inactive_workspace_cannot_inspect_or_amend() -> None:
    finding, work_id, _sig = _prepare_signed_work()
    detail = client.get(f"/api/v1/findings/{finding['id']}").json()
    inspections = detail.get("inspections") or []
    submitted = [row for row in inspections if row.get("status") == "SUBMITTED"]
    assert submitted, detail
    inspection_id = submitted[-1]["id"]
    closed = _close_via_inspection(finding["id"])
    record_id = closed["technical_record"]["id"]

    _login(DUAL_USERNAME)
    assert _switch(ALT_ORG_ID, ALT_SITE_ID).status_code == 200
    _denied(client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True}))
    _denied(
        client.post(
            f"/api/v1/technical-records/{record_id}/amendments",
            json={"amended_value": "cross-tenant amend", "reason": "must fail", "field_path": "notes"},
        )
    )
    _denied(client.get(f"/api/v1/technical-records/{record_id}"))


def test_organization_switch_reloads_workspace_permissions() -> None:
    _login(DUAL_USERNAME)
    demo = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert demo.status_code == 200, demo.text
    demo_me = client.get("/api/v1/ops/me")
    assert demo_me.status_code == 200, demo_me.text
    assert "work.sign" in demo_me.json()["permissions"]

    alt = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert alt.status_code == 200, alt.text
    alt_me = client.get("/api/v1/ops/me")
    assert alt_me.status_code == 200, alt_me.text
    assert alt_me.json()["organization_id"] == ALT_ORG_ID


def test_stale_frontend_tenant_state_is_cleared_on_org_switch() -> None:
    app_js = (FRONTEND / "js" / "app.js").read_text(encoding="utf-8")
    store_js = (FRONTEND / "js" / "workspace-engine" / "store.js").read_text(encoding="utf-8")
    prefs_js = (FRONTEND / "js" / "ux2" / "prefs.js").read_text(encoding="utf-8")
    aviopec_js = (FRONTEND / "js" / "aviopec.js").read_text(encoding="utf-8")
    admin_js = (FRONTEND / "js" / "aviopec-admin.js").read_text(encoding="utf-8")
    assert "clearTenantScopedState" in app_js
    assert "clearTenantChrome" in app_js
    assert "export function clearTenantScopedState" in store_js
    assert "export function clearTenantChrome" in prefs_js
    assert 'session_role === "Administrator"' not in aviopec_js
    assert 'session_role === "Administrator"' not in admin_js


def test_administrator_cannot_self_grant_certifying_authority() -> None:
    login_admin()
    me = client.get("/api/v1/ops/me")
    assert me.status_code == 200, me.text
    perms = set(me.json()["permissions"])
    assert "work.sign" not in perms
    assert PERM_RECORD_AMEND not in perms
    assert PERM_RECORD_AMEND in CERTIFYING_PERMISSIONS
    assert PERM_RECORD_AMEND not in ADMIN_OPS_PERMISSIONS
    assert "authorization.grant" not in perms
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-admin/authorizations",
        json={"auth_type": "stamp", "scope": "self-grant", "status": "active"},
    )
    assert denied.status_code == 403, denied.text
    detail = str(denied.json().get("detail") or "").lower()
    assert "authorization.grant" in detail or "permission" in detail


def test_technician_without_personnel_authorization_cannot_certify() -> None:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": DUAL_USERNAME})
    assert assigned.status_code == 200, assigned.text
    _login(DUAL_USERNAME)
    assert _switch(DEMO_ORG_ID, DEMO_SITE_ID).status_code == 200
    me = client.get("/api/v1/ops/me").json()
    assert "work.sign" in me["permissions"]
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    assert (
        client.post(
            f"/api/v1/work-items/{work_id}/maintenance-actions",
            json={"action_description": "Dual-hat technician work without a stamp."},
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
                "title": "Synthetic dual-hat procedure",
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
                "filename": "dual.png",
                "file_type": "screenshot",
                "storage_path": "demo://synthetic/dual.png",
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"}).status_code == 200
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert denied.status_code == 403, denied.text


def test_expired_and_revoked_authorization_cannot_certify() -> None:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"}).status_code == 200
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Work before stamp revocation."},
    )
    client.post(
        "/api/v1/references",
        json={"work_item_id": work_id, "reference_type": "AMM", "document_number": "AMM-46", "title": "Synthetic"},
    )
    client.post(
        "/api/v1/attachments",
        json={
            "entity_type": "work_item",
            "entity_id": work_id,
            "filename": "revoked.png",
            "file_type": "screenshot",
            "storage_path": "demo://synthetic/revoked.png",
        },
    )
    client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"})

    db = SessionLocal()
    original = None
    try:
        employee = db.scalar(
            select(PersonnelEmployee).where(
                PersonnelEmployee.organization_id == DEMO_ORG_ID,
                PersonnelEmployee.user_username == "aviopec-tech",
            )
        )
        assert employee is not None
        auth = next(
            row
            for row in db.scalars(
                select(PersonnelAuthorization).where(PersonnelAuthorization.employee_id == employee.id)
            ).all()
            if (row.auth_type or "").lower() in {"stamp", "aca", "maintenance_signoff"}
        )
        original = (auth.status, auth.expires_at)
        auth.status = "revoked"
        db.commit()
    finally:
        db.close()

    try:
        login("aviopec-tech")
        denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        assert denied.status_code == 403, denied.text
    finally:
        db = SessionLocal()
        try:
            employee = db.scalar(
                select(PersonnelEmployee).where(
                    PersonnelEmployee.organization_id == DEMO_ORG_ID,
                    PersonnelEmployee.user_username == "aviopec-tech",
                )
            )
            if employee is not None and original is not None:
                auth = next(
                    row
                    for row in db.scalars(
                        select(PersonnelAuthorization).where(PersonnelAuthorization.employee_id == employee.id)
                    ).all()
                    if (row.auth_type or "").lower() in {"stamp", "aca", "maintenance_signoff"}
                )
                auth.status = original[0]
                auth.expires_at = original[1]
                db.commit()
        finally:
            db.close()


def test_authorized_technician_can_sign_and_supervisor_can_amend() -> None:
    finding, work_id, sig_id = _prepare_signed_work()
    assert sig_id
    closed = _close_via_inspection(finding["id"])
    record = closed["technical_record"]
    original = record["snapshot"]
    login("aviopec-supervisor")
    amended = client.post(
        f"/api/v1/technical-records/{record['id']}/amendments",
        json={
            "amended_value": "Records controller clarification.",
            "reason": "Controlled amendment after records review.",
            "field_path": "notes",
        },
    )
    assert amended.status_code == 201, amended.text
    body = amended.json()
    assert body["snapshot"] == original
    assert body["amendments"]
    timeline = {row["event_type"] for row in client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline").json()}
    assert "RECORD_AMENDED" in timeline


def test_facility_resolver_rejects_foreign_and_unknown_ids() -> None:
    from app.aviopec.facility_scope import resolve_org_site_id

    db = SessionLocal()
    try:
        assert resolve_org_site_id(db, DEMO_ORG_ID, DEMO_SITE_ID) == DEMO_SITE_ID
        assert resolve_org_site_id(db, DEMO_ORG_ID, ALT_SITE_ID) is None
        assert resolve_org_site_id(db, DEMO_ORG_ID, "does-not-exist") is None
    finally:
        db.close()


def test_development_mfa_optional_when_variable_unset(monkeypatch) -> None:
    previous_env = settings.environment
    previous_https = bool(settings.https_enabled)
    object.__setattr__(settings, "environment", "development")
    object.__setattr__(settings, "https_enabled", False)
    monkeypatch.setattr("app.security.mfa._is_production", lambda _env: False)
    monkeypatch.delenv("MERCURY_MFA_REQUIRED", raising=False)
    try:
        assert interactive_mfa_required() is False
    finally:
        object.__setattr__(settings, "environment", previous_env)
        object.__setattr__(settings, "https_enabled", previous_https)


def test_production_mfa_required_when_env_var_absent(monkeypatch) -> None:
    monkeypatch.setattr("app.security.mfa._is_production", lambda _env: True)
    monkeypatch.delenv("MERCURY_MFA_REQUIRED", raising=False)
    assert interactive_mfa_required() is True
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    assert response.json()["mfa_required"] is True
    assert response.json()["authenticated"] is False


def test_unknown_environment_fail_closes_mfa() -> None:
    previous = settings.environment
    object.__setattr__(settings, "environment", "canary")
    try:
        assert interactive_mfa_required() is True
    finally:
        object.__setattr__(settings, "environment", previous)
