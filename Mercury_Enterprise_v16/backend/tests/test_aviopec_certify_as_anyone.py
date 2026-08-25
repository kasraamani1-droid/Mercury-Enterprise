"""Checkpoint 3 — bind certification to the authenticated signer.

Administrative authority is not certifying authority. These tests attempt
signer impersonation and privilege escalation on findings, maintenance,
and work-order routes.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.database import SessionLocal
from app.findings.constants import (
    ALT_ORG_ID,
    ALT_SITE_ID,
    DEMO_AIRCRAFT_ID,
    DEMO_ORG_ID,
    DUAL_USERNAME,
)
from app.personnel.models import PersonnelAuthorization, PersonnelEmployee
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from test_aviopec_admin import ADMIN, login_admin
from test_aviopec_hardening import _create_wx_finding, _prepare_signed_work, client, login
from test_aviopec_workspace import _login, _switch

BACKEND = Path(__file__).resolve().parents[1]
EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"


def _east_login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text
    if operator == "admin":
        switched = client.post(
            "/api/v1/auth/context",
            json={"organization_id": EAST_ORG, "site_id": EAST_SITE},
        )
        assert switched.status_code == 200, switched.text


def _east_employees() -> dict[str, str]:
    _east_login("operator")
    rows = client.get("/api/v1/personnel/employees").json()
    return {row["employee_number"]: row["id"] for row in rows}


def _pkg_order_card(*, independent: bool = False, aca: bool = True, tech: bool = True):
    emp = _east_employees()
    pkg = client.post(
        "/api/v1/work-orders/packages",
        json={
            "aircraft_id": "ac-c-gmea",
            "description": "Checkpoint 3 package",
            "priority": "normal",
            "hangar_bay": "Bay-A",
            "shift_code": "NIGHT",
            "package_number": f"WP-C3-{uuid.uuid4().hex[:6].upper()}",
        },
    )
    assert pkg.status_code == 201, pkg.text
    order = client.post(
        "/api/v1/work-orders/orders",
        json={
            "work_package_id": pkg.json()["id"],
            "title": "Checkpoint 3 WO",
            "ata_chapter_id": "ata-32-00",
            "publication_id": "pub-amm-a320-71",
            "wo_number": f"WO-C3-{uuid.uuid4().hex[:6].upper()}",
        },
    )
    assert order.status_code == 201, order.text
    card = client.post(
        "/api/v1/work-orders/job-cards",
        json={
            "work_order_id": order.json()["id"],
            "title": "Checkpoint 3 JC",
            "ata_chapter_id": "ata-32-00",
            "publication_id": "pub-amm-a320-71",
            "technician_employee_id": emp["E-1001"] if tech else None,
            "independent_inspection_required": independent,
            "aca_required": aca,
            "estimated_hours": "2.00",
            "job_card_number": f"JC-C3-{uuid.uuid4().hex[:6].upper()}",
        },
    )
    assert card.status_code == 201, card.text
    return pkg.json(), order.json(), card.json(), emp

BACKEND = Path(__file__).resolve().parents[1]


def _detail_text(response) -> str:
    body = response.json()
    detail = body.get("detail")
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("code") or detail).lower()
    if isinstance(detail, list):
        return " ".join(str(item) for item in detail).lower()
    return str(detail or response.text).lower()


def _code(response) -> str | None:
    detail = response.json().get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    return None


def _denied(response, *, codes: set[int] | None = None) -> None:
    allowed = codes or {403, 404, 422}
    assert response.status_code in allowed, response.text


def _blank_workspace() -> None:
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid, "missing session cookie"
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)


def _demo_employees() -> dict[str, str]:
    login("aviopec-supervisor")
    rows = client.get("/api/v1/personnel/employees").json()
    return {row["employee_number"]: row["id"] for row in rows}


def _ready_to_sign() -> tuple[dict, str]:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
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
    return finding, work_id


def _create_east_task(*, requires_inspector: bool = True, aca_required: bool = False) -> tuple[str, dict[str, str]]:
    _east_login("operator")
    emp = _east_employees()
    created = client.post(
        "/api/v1/maintenance/tasks",
        json={
            "task_number": f"MT-C3-{uuid.uuid4().hex[:6].upper()}",
            "task_type": "corrective",
            "aircraft_id": "ac-c-gmea",
            "title": "Checkpoint 3 signer-binding task",
            "ata_chapter_id": "ata-71-00",
            "priority": "normal",
            "publication_id": "pub-amm-a320-71",
            "requires_inspector": requires_inspector,
            "independent_inspection_required": False,
            "aca_required": aca_required,
            "assigned_to_employee_id": emp["E-1001"],
        },
    )
    assert created.status_code == 201, created.text
    started = client.post(
        f"/api/v1/maintenance/tasks/{created.json()['id']}/transition",
        json={"to_status": "started"},
    )
    assert started.status_code == 200, started.text
    return created.json()["id"], emp


def test_administrator_is_not_a_signer_binding_exception() -> None:
    source = (BACKEND / "app" / "maintenance" / "service.py").read_text(encoding="utf-8")
    assert 'session_role != "Administrator"' not in source
    assert "Administrative authority is not certifying authority" in source or (
        "not a client-chosen employee" in source
    )


def test_qualified_technician_signs_own_authorized_action() -> None:
    _finding, work_id = _ready_to_sign()
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    body = signed.json()
    assert body["username"] == "aviopec-tech"
    fetched = client.get(f"/api/v1/signatures/{body['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["username"] == "aviopec-tech"


def test_qualified_inspector_performs_own_inspection() -> None:
    finding, _work_id, _sig = _prepare_signed_work()
    inspection_id = next(
        row["id"]
        for row in client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"]
        if row["status"] == "SUBMITTED"
    )
    login("aviopec-inspector")
    accepted = client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["inspector_username"] == "aviopec-inspector"


def test_administrator_cannot_sign_as_technician() -> None:
    _finding, work_id = _ready_to_sign()
    login_admin()
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    _denied(denied, codes={403})


def test_administrator_cannot_supply_another_personnel_or_signer_id() -> None:
    people = _demo_employees()
    _finding, work_id = _ready_to_sign()
    login_admin()
    denied = client.post(
        f"/api/v1/work-items/{work_id}/sign",
        json={
            "confirm": True,
            "employee_id": people["E-AVP-0003"],
            "signer_id": people["E-AVP-0003"],
            "technician_id": people["E-AVP-0003"],
            "username": "aviopec-tech",
        },
    )
    _denied(denied)
    assert "authenticated" in _detail_text(denied) or "identity" in _detail_text(denied)

    finding, _work_id, _sig = _prepare_signed_work()
    inspection_id = next(
        row["id"]
        for row in client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"]
        if row["status"] == "SUBMITTED"
    )
    login_admin()
    inspect_denied = client.post(
        f"/api/v1/inspections/{inspection_id}/accept",
        json={"confirm": True, "inspector_id": people["E-AVP-0004"], "approved_by": "aviopec-inspector"},
    )
    _denied(inspect_denied)


def test_supervisor_cannot_certify_as_another_user() -> None:
    people = _demo_employees()
    _finding, work_id = _ready_to_sign()
    login("aviopec-supervisor")
    spoof = client.post(
        f"/api/v1/work-items/{work_id}/sign",
        json={"confirm": True, "employee_id": people["E-AVP-0003"], "on_behalf_of": "aviopec-tech"},
    )
    _denied(spoof)
    as_self = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    _denied(as_self, codes={403})


def test_ordinary_technician_cannot_supply_another_technician_id() -> None:
    people = _demo_employees()
    _finding, work_id = _ready_to_sign()
    login("aviopec-tech")
    denied = client.post(
        f"/api/v1/work-items/{work_id}/sign",
        json={"confirm": True, "employee_id": people["E-AVP-0006"], "personnel_id": people["E-AVP-0004"]},
    )
    _denied(denied)


def test_signer_without_required_authorization_denied() -> None:
    _finding, work_id = _ready_to_sign()
    login_admin()
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    _denied(denied, codes={403})

    task_id, emp = _create_east_task()
    _east_login("admin")
    performed = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-3001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    _denied(performed, codes={403})


def test_expired_and_inactive_authorization_denied() -> None:
    _finding, work_id = _ready_to_sign()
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
        auth.status = "active"
        auth.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
        db.commit()
    finally:
        db.close()

    try:
        login("aviopec-tech")
        expired = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        _denied(expired, codes={403})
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

    finding2, work_id2 = _ready_to_sign()
    db = SessionLocal()
    original_status = None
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
        original_status = auth.status
        auth.status = "inactive"
        db.commit()
    finally:
        db.close()

    try:
        login("aviopec-tech")
        inactive = client.post(f"/api/v1/work-items/{work_id2}/sign", json={"confirm": True})
        _denied(inactive, codes={403})
    finally:
        db = SessionLocal()
        try:
            employee = db.scalar(
                select(PersonnelEmployee).where(
                    PersonnelEmployee.organization_id == DEMO_ORG_ID,
                    PersonnelEmployee.user_username == "aviopec-tech",
                )
            )
            if employee is not None and original_status is not None:
                auth = next(
                    row
                    for row in db.scalars(
                        select(PersonnelAuthorization).where(PersonnelAuthorization.employee_id == employee.id)
                    ).all()
                    if (row.auth_type or "").lower() in {"stamp", "aca", "maintenance_signoff"}
                )
                auth.status = original_status
                db.commit()
        finally:
            db.close()


def test_cross_org_signer_and_resource_denied() -> None:
    finding, work_id, _sig = _prepare_signed_work()
    inspection_id = next(
        row["id"]
        for row in client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"]
        if row["status"] == "SUBMITTED"
    )
    _login(DUAL_USERNAME)
    assert _switch(ALT_ORG_ID, ALT_SITE_ID).status_code == 200
    _denied(client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}))
    _denied(client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True}))

    task_id, emp = _create_east_task()
    login("aviopec-tech")
    _denied(
        client.post(
            f"/api/v1/maintenance/tasks/{task_id}/certify",
            json={
                "step": "performed",
                "employee_id": emp["E-1001"],
                "method": "password",
                "credential": TEST_AUTH_PASSWORD,
            },
        )
    )


def test_wrong_facility_and_aircraft_scope_denied() -> None:
    login("aviopec-supervisor")
    finding = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "Annex-scoped defect for certify-as-anyone facility check",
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
                "filename": "annex-c3.png",
                "file_type": "screenshot",
                "storage_path": "demo://synthetic/annex-c3.png",
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"}).status_code == 200
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    _denied(denied, codes={403})


def test_missing_active_workspace_denied() -> None:
    _finding, work_id = _ready_to_sign()
    _blank_workspace()
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    _denied(denied, codes={400, 403, 404})

    task_id, emp = _create_east_task()
    _blank_workspace()
    missing = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-1001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    _denied(missing, codes={400, 403, 404})


def test_missing_required_step_up_denied(monkeypatch) -> None:
    monkeypatch.setattr("app.security.controlled_actions.interactive_mfa_required", lambda: True)
    _finding, work_id = _ready_to_sign()
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert denied.status_code == 403, denied.text
    assert _code(denied) == "step_up_required"

    task_id, emp = _create_east_task()
    missing = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-1001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    assert missing.status_code == 403, missing.text
    assert _code(missing) == "step_up_required"


def test_legitimate_administrator_non_certifying_operation_still_allowed() -> None:
    login_admin()
    status_ok = client.patch(
        f"{ADMIN}/personnel/aviopec-viewer",
        json={"status": "active", "change_reason": "non-certifying personnel update"},
    )
    assert status_ok.status_code == 200, status_ok.text
    numbering = client.get(f"{ADMIN}/numbering")
    assert numbering.status_code == 200, numbering.text

    _east_login("admin")
    families = client.get("/api/v1/fleet/families", params={"manufacturer_id": "mfr-airbus"})
    assert families.status_code == 200, families.text


def test_audit_records_authenticated_signer_not_client_selected_identity() -> None:
    _finding, work_id = _ready_to_sign()
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    assert signed.json()["username"] == "aviopec-tech"
    assert "aviopec-admin" not in signed.json()["username"]
    fetched = client.get(f"/api/v1/signatures/{signed.json()['id']}")
    assert fetched.json()["username"] == "aviopec-tech"

    task_id, emp = _create_east_task(requires_inspector=False, aca_required=False)
    performed = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-1001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    assert performed.status_code == 200, performed.text
    assert performed.json()["signature"]["signer_username"] == "operator"
    assert performed.json()["event"]["actor_username"] == "operator"
    assert performed.json()["signature"]["signer_employee_id"] == emp["E-1001"]
    trail = client.get(f"/api/v1/maintenance/tasks/{task_id}/audit-trail")
    assert trail.status_code == 200, trail.text
    actors = {row["actor_username"] for row in trail.json()["certification_events"]}
    assert actors == {"operator"}


def test_east_admin_cannot_certify_or_release_as_another_person() -> None:
    task_id, emp = _create_east_task(aca_required=True)
    _east_login("admin")
    as_tech = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-1001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    _denied(as_tech, codes={403})
    assert "match" in _detail_text(as_tech) or "identity" in _detail_text(as_tech)

    _east_login("operator")
    performed = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "performed",
            "employee_id": emp["E-1001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    assert performed.status_code == 200, performed.text
    _east_login("admin")
    as_inspector = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "inspected",
            "employee_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    _denied(as_inspector, codes={403})

    extra = client.post(
        f"/api/v1/maintenance/tasks/{task_id}/certify",
        json={
            "step": "inspected",
            "employee_id": emp["E-3001"],
            "signer_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
        },
    )
    _denied(extra)


def test_work_order_admin_and_technician_cannot_impersonate_signers() -> None:
    _pkg, _order, card, emp = _pkg_order_card()
    _east_login("admin")
    complete_as_tech = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/complete-work",
        json={"employee_id": emp["E-1001"], "method": "password", "credential": TEST_AUTH_PASSWORD},
    )
    _denied(complete_as_tech, codes={403})

    _east_login("operator")
    client.post(f"/api/v1/work-orders/job-cards/{card['id']}/transition", json={"to_status": "accepted"})
    client.post(f"/api/v1/work-orders/job-cards/{card['id']}/transition", json={"to_status": "in_progress"})
    completed = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/complete-work",
        json={"employee_id": emp["E-1001"], "method": "password", "credential": TEST_AUTH_PASSWORD},
    )
    assert completed.status_code == 200, completed.text

    spoof_peer = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/inspect",
        json={
            "employee_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
            "decision": "approve",
        },
    )
    _denied(spoof_peer, codes={403})

    _east_login("admin")
    inspect_as_reviewer = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/inspect",
        json={
            "employee_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
            "decision": "approve",
        },
    )
    _denied(inspect_as_reviewer, codes={403})
    reject_as_reviewer = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/inspect",
        json={
            "employee_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
            "decision": "reject",
            "notes": "Admin impersonation must fail",
        },
    )
    _denied(reject_as_reviewer, codes={403})

    _east_login("reviewer")
    approved = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/inspect",
        json={
            "employee_id": emp["E-2001"],
            "method": "password",
            "credential": TEST_AUTH_PASSWORD,
            "decision": "approve",
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["inspector_employee_id"] == emp["E-2001"]

    _east_login("admin")
    release_as_aca = client.post(
        f"/api/v1/work-orders/job-cards/{card['id']}/release",
        json={"employee_id": emp["E-2001"], "method": "password", "credential": TEST_AUTH_PASSWORD},
    )
    _denied(release_as_aca, codes={403})
