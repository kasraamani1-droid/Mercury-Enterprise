"""Checkpoint 1 — active-workspace IDOR: membership is not authorization."""

from __future__ import annotations

import asyncio
import threading
import uuid
from contextlib import contextmanager

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.database import SessionLocal
from app.findings.constants import (
    ALT_ORG_ID,
    ALT_SITE_ID,
    DEMO_AIRCRAFT_ID,
    DEMO_ORG_ID,
    DEMO_SITE_ID,
    DUAL_USERNAME,
)
from app.maintenance.models import TechnicalLogEntry
from app.main import app
from app.org.membership import MEMBERSHIP_STATUS_ACTIVE
from app.org.models import Membership
from app.org.repository import OrgRepository
from app.org.workspace import (
    bind_active_workspace,
    deny_foreign_workspace,
    require_active_workspace,
    reset_active_workspace,
)
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from test_aviopec_workspace import _login, _switch, client

EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"

EAST_PUBLICATION_ID = "pub-amm-a320-71"
EAST_AIRCRAFT_ID = "ac-c-gmea"
EAST_PACKAGE_ID = "wp-demo-c-gmea"
EAST_ORDER_ID = "wo-demo-powerplant"
EAST_JOB_CARD_ID = "jc-demo-oil"
EAST_TASK_ID = "mtask-demo-c-gmea"
EAST_EO_ID = "eo-demo-001"
EAST_CHECK_ID = "chk-a320-a-c-gmea"
EAST_PROGRAM_ID = "mp-a320-line"
EAST_PROGRAM_REV_ID = "mpr-a320-line-1"
DEMO_EMPLOYEE_ID = "pers-avp-dual"
ALT_EMPLOYEE_ID = "pers-avp-dual-alt"


def _denied(response) -> None:
    assert response.status_code in {400, 403, 404}, response.text


def _blank_active_workspace() -> None:
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid, "missing session cookie"
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)


@contextmanager
def _temporary_west_membership(username: str):
    db = SessionLocal()
    created_id = None
    try:
        user = OrgRepository(db).get_user_by_username(username)
        assert user is not None
        existing = db.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.organization_id == WEST_ORG,
            )
        )
        if existing is None:
            row = Membership(
                user_id=user.id,
                organization_id=WEST_ORG,
                site_id=WEST_SITE,
                role="Operator",
                status=MEMBERSHIP_STATUS_ACTIVE,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            created_id = row.id
        yield
    finally:
        if created_id is not None:
            stale = db.get(Membership, created_id)
            if stale is not None:
                db.delete(stale)
                db.commit()
        db.close()


def _east_component_id() -> str:
    rows = client.get("/api/v1/components/serialized").json()
    assert rows, "expected seeded east serialized components"
    return rows[0]["id"]


def _east_employee_id() -> str:
    rows = client.get("/api/v1/personnel/employees").json()
    assert rows, "expected seeded east personnel"
    return rows[0]["id"]


def _ensure_east_logbook_id() -> str:
    rows = client.get("/api/v1/maintenance/logbook").json()
    if rows:
        return rows[0]["id"]
    db = SessionLocal()
    try:
        entry = TechnicalLogEntry(
            organization_id=EAST_ORG,
            aircraft_id=EAST_AIRCRAFT_ID,
            registration="C-GMEA",
            summary="Checkpoint 1 IDOR logbook fixture",
            details="seeded for amend IDOR",
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry.id
    finally:
        db.close()


def test_empty_workspace_unit_fail_closed_even_with_bound_contextvar() -> None:
    token = bind_active_workspace("org-aviopec-demo")
    try:
        try:
            require_active_workspace(session_org_id="")
            raise AssertionError("empty session workspace must deny")
        except HTTPException as exc:
            assert exc.status_code == 400
            assert "workspace" in str(exc.detail).lower()
        try:
            deny_foreign_workspace("org-aviopec-demo", session_org_id="")
            raise AssertionError("empty session workspace must deny resource visibility")
        except HTTPException as exc:
            assert exc.status_code == 400
    finally:
        reset_active_workspace(token)


def test_empty_workspace_other_thread_does_not_inherit_contextvar() -> None:
    token = bind_active_workspace("org-aviopec-demo")
    result: dict[str, int] = {}

    def worker() -> None:
        try:
            deny_foreign_workspace("org-aviopec-demo", session_org_id="")
            result["ok"] = 1
        except HTTPException as exc:
            result["status"] = exc.status_code

    try:
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        assert result.get("status") == 400
        assert "ok" not in result
    finally:
        reset_active_workspace(token)


def test_same_org_get_by_id_allowed() -> None:
    _login("operator")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    assert client.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}").status_code == 200
    assert client.get(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}").status_code == 200
    assert client.get(f"/api/v1/planning/checks/{EAST_CHECK_ID}").status_code == 200
    assert client.get(f"/api/v1/work-orders/packages/{EAST_PACKAGE_ID}").status_code == 200
    assert client.get(f"/api/v1/work-orders/orders/{EAST_ORDER_ID}").status_code == 200
    assert client.get(f"/api/v1/work-orders/job-cards/{EAST_JOB_CARD_ID}").status_code == 200
    assert client.get(f"/api/v1/maintenance/tasks/{EAST_TASK_ID}").status_code == 200
    assert client.get(f"/api/v1/components/aircraft/{EAST_AIRCRAFT_ID}/configuration").status_code == 200
    assert client.get(f"/api/v1/publications/by-aircraft/{EAST_AIRCRAFT_ID}").status_code == 200
    component_id = _east_component_id()
    assert client.get(f"/api/v1/components/serialized/{component_id}").status_code == 200
    assert client.get(f"/api/v1/publications/by-component/{component_id}").status_code == 200
    employee_id = _east_employee_id()
    assert client.get(f"/api/v1/personnel/employees/{employee_id}").status_code == 200


def test_dual_org_inactive_workspace_idor_denied_then_allowed_after_switch() -> None:
    _login(DUAL_USERNAME)
    switched_demo = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert switched_demo.status_code == 200, switched_demo.text
    demo_ok = client.get(f"/api/v1/personnel/employees/{DEMO_EMPLOYEE_ID}")
    assert demo_ok.status_code == 200, demo_ok.text
    assert demo_ok.json()["organization_id"] == DEMO_ORG_ID

    switched_alt = _switch(ALT_ORG_ID, ALT_SITE_ID)
    assert switched_alt.status_code == 200, switched_alt.text
    _denied(client.get(f"/api/v1/personnel/employees/{DEMO_EMPLOYEE_ID}"))
    _denied(
        client.patch(
            f"/api/v1/personnel/employees/{DEMO_EMPLOYEE_ID}",
            json={"position_title": "should-not-update"},
        )
    )
    _denied(client.get(f"/api/v1/personnel/employees/{DEMO_EMPLOYEE_ID}/qualifications"))
    _denied(client.get(f"/api/v1/aviopec/aircraft/{DEMO_AIRCRAFT_ID}"))
    alt_ok = client.get(f"/api/v1/personnel/employees/{ALT_EMPLOYEE_ID}")
    assert alt_ok.status_code == 200, alt_ok.text
    assert alt_ok.json()["organization_id"] == ALT_ORG_ID

    switched_back = _switch(DEMO_ORG_ID, DEMO_SITE_ID)
    assert switched_back.status_code == 200, switched_back.text
    restored = client.get(f"/api/v1/personnel/employees/{DEMO_EMPLOYEE_ID}")
    assert restored.status_code == 200, restored.text
    _denied(client.get(f"/api/v1/personnel/employees/{ALT_EMPLOYEE_ID}"))


def test_operator_dual_membership_cannot_idor_east_while_west_active() -> None:
    with _temporary_west_membership("operator"):
        _login("operator")
        assert _switch(EAST_ORG, EAST_SITE).status_code == 200
        component_id = _east_component_id()
        employee_id = _east_employee_id()
        log_id = _ensure_east_logbook_id()

        west = _switch(WEST_ORG, WEST_SITE)
        assert west.status_code == 200, west.text

        gets = [
            f"/api/v1/publications/{EAST_PUBLICATION_ID}",
            f"/api/v1/publications/{EAST_PUBLICATION_ID}/revisions",
            f"/api/v1/publications/by-aircraft/{EAST_AIRCRAFT_ID}",
            f"/api/v1/publications/by-component/{component_id}",
            f"/api/v1/planning/engineering-orders/{EAST_EO_ID}",
            f"/api/v1/planning/checks/{EAST_CHECK_ID}",
            f"/api/v1/planning/programs/{EAST_PROGRAM_ID}/revisions",
            f"/api/v1/work-orders/packages/{EAST_PACKAGE_ID}",
            f"/api/v1/work-orders/orders/{EAST_ORDER_ID}",
            f"/api/v1/work-orders/job-cards/{EAST_JOB_CARD_ID}",
            f"/api/v1/work-orders/job-cards/{EAST_JOB_CARD_ID}/attachments",
            f"/api/v1/maintenance/tasks/{EAST_TASK_ID}",
            f"/api/v1/maintenance/tasks/{EAST_TASK_ID}/audit-trail",
            f"/api/v1/components/serialized/{component_id}",
            f"/api/v1/components/aircraft/{EAST_AIRCRAFT_ID}/configuration",
            f"/api/v1/personnel/employees/{employee_id}",
        ]
        for path in gets:
            _denied(client.get(path))

        _denied(
            client.patch(
                f"/api/v1/publications/{EAST_PUBLICATION_ID}",
                json={"title": "cross-workspace mutation"},
            )
        )
        _denied(client.post(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}/approve"))
        _denied(
            client.post(
                f"/api/v1/planning/programs/{EAST_PROGRAM_ID}/revisions",
                json={"revision_number": f"IDOR-{uuid.uuid4().hex[:6]}", "activate": False},
            )
        )
        _denied(
            client.post(
                "/api/v1/planning/mpd-tasks",
                json={
                    "program_revision_id": EAST_PROGRAM_REV_ID,
                    "task_number": f"IDOR-{uuid.uuid4().hex[:6]}",
                    "title": "Should not create",
                },
            )
        )
        _denied(
            client.post(
                "/api/v1/planning/checks/generate-package",
                json={"check_id": EAST_CHECK_ID},
            )
        )
        _denied(
            client.post(
                f"/api/v1/work-orders/job-cards/{EAST_JOB_CARD_ID}/assign",
                json={"technician_employee_id": employee_id},
            )
        )
        _denied(
            client.patch(
                f"/api/v1/components/serialized/{component_id}/life-limits",
                json={"hour_limit": "1.00"},
            )
        )
        _denied(
            client.post(
                f"/api/v1/maintenance/logbook/{log_id}/amend",
                json={"reason": "cross-workspace amend must fail", "summary": "idor"},
            )
        )
        _denied(
            client.post(
                f"/api/v1/maintenance/tasks/{EAST_TASK_ID}/transition",
                json={"to_status": "assigned", "assigned_to_employee_id": employee_id},
            )
        )

        east = _switch(EAST_ORG, EAST_SITE)
        assert east.status_code == 200, east.text
        assert client.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}").status_code == 200
        assert client.get(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}").status_code == 200
        assert client.get(f"/api/v1/work-orders/packages/{EAST_PACKAGE_ID}").status_code == 200
        assert client.get(f"/api/v1/maintenance/tasks/{EAST_TASK_ID}").status_code == 200
        assert client.get(f"/api/v1/components/serialized/{component_id}").status_code == 200
        assert client.get(f"/api/v1/personnel/employees/{employee_id}").status_code == 200


def test_forged_organization_and_resource_ids_denied() -> None:
    _login("operator")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    forged_org = client.get("/api/v1/publications", params={"organization_id": "org-does-not-exist"})
    assert forged_org.status_code in {403, 404}, forged_org.text
    forged_west_query = client.get("/api/v1/publications", params={"organization_id": WEST_ORG})
    assert forged_west_query.status_code == 403, forged_west_query.text
    fake = str(uuid.uuid4())
    _denied(client.get(f"/api/v1/publications/{fake}"))
    _denied(client.get(f"/api/v1/planning/engineering-orders/{fake}"))
    _denied(client.get(f"/api/v1/work-orders/packages/{fake}"))
    _denied(client.get(f"/api/v1/maintenance/tasks/{fake}"))
    _denied(client.get(f"/api/v1/components/serialized/{fake}"))
    _denied(client.get(f"/api/v1/personnel/employees/{fake}"))
    _denied(client.post(f"/api/v1/planning/engineering-orders/{fake}/approve"))
    _denied(
        client.post(
            f"/api/v1/maintenance/logbook/{fake}/amend",
            json={"reason": "forged id", "summary": "idor"},
        )
    )


def test_missing_active_workspace_denies_get_and_mutation() -> None:
    _login("operator")
    _blank_active_workspace()
    pub = client.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}")
    assert pub.status_code == 400, pub.text
    eo = client.post(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}/approve")
    assert eo.status_code == 400, eo.text
    employee = client.get("/api/v1/personnel/employees/pers-op-east-001")
    assert employee.status_code in {400, 404}, employee.text


def test_async_get_by_id_and_mutation_idor() -> None:
    with _temporary_west_membership("operator"):
        _login("operator")
        assert _switch(EAST_ORG, EAST_SITE).status_code == 200
        sid = client.cookies.get(settings.session_cookie_name)
        assert sid

        async def _run() -> None:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                ac.cookies.set(settings.session_cookie_name, sid)
                ok = await ac.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}")
                assert ok.status_code == 200, ok.text
                switched = await ac.post(
                    "/api/v1/auth/context",
                    json={"organization_id": WEST_ORG, "site_id": WEST_SITE},
                )
                assert switched.status_code == 200, switched.text
                hidden = await ac.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}")
                assert hidden.status_code in {400, 403, 404}, hidden.text
                mutate = await ac.patch(
                    f"/api/v1/publications/{EAST_PUBLICATION_ID}",
                    json={"title": "async idor"},
                )
                assert mutate.status_code in {400, 403, 404}, mutate.text
                approve = await ac.post(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}/approve")
                assert approve.status_code in {400, 403, 404}, approve.text
                restored = await ac.post(
                    "/api/v1/auth/context",
                    json={"organization_id": EAST_ORG, "site_id": EAST_SITE},
                )
                assert restored.status_code == 200, restored.text
                again = await ac.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}")
                assert again.status_code == 200, again.text

        asyncio.run(_run())


def test_platform_admin_still_bound_to_active_workspace() -> None:
    _login("admin")
    west = _switch(WEST_ORG, WEST_SITE)
    assert west.status_code == 200, west.text
    _denied(client.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}"))
    _denied(client.post(f"/api/v1/planning/engineering-orders/{EAST_EO_ID}/approve"))
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    assert client.get(f"/api/v1/publications/{EAST_PUBLICATION_ID}").status_code == 200
