"""AVIOPEC Alpha — end-to-end finding workflow, isolation, permissions, immutability."""

from __future__ import annotations

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.findings.constants import AI_DISCLAIMER, DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_SITE_ID
from app.main import app

client = TestClient(app)


def login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def switch_org(organization_id: str, site_id: str) -> None:
    response = client.post("/api/v1/auth/context", json={"organization_id": organization_id, "site_id": site_id})
    assert response.status_code == 200, response.text


def _create_wx_finding() -> dict:
    created = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "Graphical WX current database not displayed on MFD2",
            "description": "MFD2 does not display CURRENT Graphical WX after database upload.",
            "ata_chapter": "46",
            "aircraft_zone": "Cockpit / MFD2",
            "source": "LINE",
            "priority": "HIGH",
            "severity": "MAJOR",
            "operational_impact": "OPERATIONAL_LIMIT",
            "facility_id": DEMO_SITE_ID,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def test_aviopec_seed_and_me_profile():
    login("aviopec-tech")
    me = client.get("/api/v1/ops/me")
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["organization_id"] == DEMO_ORG_ID
    assert body["aviopec_role"] == "technician"
    assert "work.sign" in body["permissions"]
    assert "finding.assign" not in body["permissions"]
    assert "inspection.accept" not in body["permissions"]


def test_human_readable_finding_number():
    login("aviopec-tech")
    finding = _create_wx_finding()
    number = finding["finding_number"]
    assert number.startswith("AVP-CL35-")
    assert finding["status"] == "OPEN"
    assert finding["aircraft_id"] == DEMO_AIRCRAFT_ID


def test_technician_cannot_assign():
    login("aviopec-tech")
    finding = _create_wx_finding()
    assigned = client.post(
        f"/api/v1/findings/{finding['id']}/assign",
        json={"assigned_user": "aviopec-tech"},
    )
    assert assigned.status_code == 403


def test_illegal_status_jump_blocked():
    login("aviopec-tech")
    finding = _create_wx_finding()
    closed = client.post(
        f"/api/v1/findings/{finding['id']}/close",
        json={"closure_statement": "Trying to skip the workflow"},
    )
    assert closed.status_code in {403, 409}


def test_sign_requires_action_reference_and_confirm():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    detail = client.get(f"/api/v1/findings/{finding['id']}").json()
    work_id = detail["work_items"][0]["id"]
    client.post(f"/api/v1/findings/{finding['id']}/assign", json={"assigned_user": "aviopec-tech"})
    login("aviopec-tech")
    started = client.post(f"/api/v1/work-items/{work_id}/start", json={})
    assert started.status_code == 200, started.text
    unsigned = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert unsigned.status_code == 409
    client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Troubleshoot MFD2 weather database selection."},
    )
    still = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert still.status_code == 409
    unconfirmed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": False})
    assert unconfirmed.status_code == 400


def test_alpha_acceptance_rework_closure_timeline_and_tenant_isolation():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    assert finding["finding_number"]

    assigned = client.post(
        f"/api/v1/findings/{finding_id}/assign",
        json={"assigned_user": "aviopec-tech", "assigned_team": "YUL Line"},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "ASSIGNED"

    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    work_id = detail["work_items"][0]["id"]

    login("aviopec-tech")
    started = client.post(f"/api/v1/work-items/{work_id}/start", json={"notes": "Troubleshooting started"})
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "IN_PROGRESS"

    action = client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={
            "action_description": "Reloaded Graphical WX database on MFD2 and cycled aircraft power.",
            "troubleshooting": "Confirmed database file present; MFD2 did not select CURRENT.",
            "corrective_action": "Re-ran FTP S100-462001D load procedure and power reset.",
            "test_performed": "Functional display check of Graphical WX CURRENT",
            "test_result": "FAIL",
            "measurement_value": "N/A",
        },
    )
    assert action.status_code == 201, action.text

    reference = client.post(
        "/api/v1/references",
        json={
            "work_item_id": work_id,
            "reference_type": "FTP",
            "document_number": "S100-462001D",
            "title": "Synthetic Graphical WX database load (demo only)",
            "revision": "D",
            "section": "46-20",
            "task_number": "462001",
            "source": "internal_demo",
        },
    )
    assert reference.status_code == 201, reference.text

    attachment = client.post(
        "/api/v1/attachments",
        json={
            "entity_type": "work_item",
            "entity_id": work_id,
            "filename": "mfd2-wx-screenshot.png",
            "file_type": "screenshot",
            "storage_path": "demo://synthetic/mfd2-wx-screenshot.png",
            "description": "Synthetic screenshot metadata — no proprietary image.",
        },
    )
    assert attachment.status_code == 201, attachment.text

    completed = client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.50"})
    assert completed.status_code == 200, completed.text

    signed = client.post(
        f"/api/v1/work-items/{work_id}/sign",
        json={"confirm": True, "statement": "Work performed per synthetic FTP S100-462001D."},
    )
    assert signed.status_code == 201, signed.text
    sig_id = signed.json()["id"]
    first_hash = signed.json()["signature_hash"]
    assert signed.json()["record_revision"] == 1
    assert signed.json()["employee_number_snapshot"] == "E-AVP-0003"

    # Signatures have no update API.
    assert client.patch(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code in {405, 422}

    awaiting = client.get(f"/api/v1/findings/{finding_id}").json()
    assert awaiting["finding"]["status"] == "AWAITING_INSPECTION"
    cycle_id = awaiting["inspections"][0]["id"]
    assert awaiting["inspections"][0]["cycle_number"] == 1

    login("aviopec-inspector")
    missing_reason = client.post(
        f"/api/v1/inspections/{cycle_id}/reject",
        json={"confirm": True, "rejection_reason": ""},
    )
    assert missing_reason.status_code == 400
    rejected = client.post(
        f"/api/v1/inspections/{cycle_id}/reject",
        json={"confirm": True, "rejection_reason": "CURRENT Graphical WX still not displayed after load."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["rejection_reason"]

    login("aviopec-tech")
    dash = client.get("/api/v1/ops/dashboard").json()
    assert any(w["id"] == work_id for w in dash["rejected"])

    after_reject = client.get(f"/api/v1/findings/{finding_id}").json()
    assert after_reject["finding"]["status"] == "REJECTED"

    restart = client.post(f"/api/v1/work-items/{work_id}/start", json={"notes": "Corrective action"})
    assert restart.status_code == 200, restart.text
    assert client.get(f"/api/v1/findings/{finding_id}").json()["finding"]["status"] == "REWORK"

    corrective = client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={
            "action_description": "Re-selected CURRENT Graphical WX database and verified MFD2 display.",
            "corrective_action": "Completed power reset and functional test — CURRENT WX now displayed.",
            "test_performed": "Functional display check",
            "test_result": "PASS",
            "is_corrective": True,
        },
    )
    assert corrective.status_code == 201, corrective.text

    client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "0.40"})
    resigned = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert resigned.status_code == 201, resigned.text
    assert resigned.json()["record_revision"] == 2
    assert resigned.json()["id"] != sig_id
    assert resigned.json()["signature_hash"] != first_hash

    second = client.get(f"/api/v1/findings/{finding_id}").json()
    assert second["finding"]["status"] == "AWAITING_INSPECTION"
    assert len(second["inspections"]) == 2
    assert second["inspections"][0]["status"] in {"SUBMITTED", "REJECTED"}
    first_cycle = next(i for i in second["inspections"] if i["cycle_number"] == 1)
    second_cycle = next(i for i in second["inspections"] if i["cycle_number"] == 2)
    assert first_cycle["status"] == "REJECTED"
    assert second_cycle["status"] == "SUBMITTED"

    login("aviopec-inspector")
    accepted = client.post(
        f"/api/v1/inspections/{second_cycle['id']}/accept",
        json={"confirm": True, "notes": "CURRENT Graphical WX displayed on MFD2."},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "ACCEPTED"

    closed = client.get(f"/api/v1/findings/{finding_id}").json()
    assert closed["finding"]["status"] == "CLOSED"
    assert closed["finding"]["immutable"] is True
    assert closed["technical_record"] is not None
    snapshot = closed["technical_record"]["snapshot"]
    assert snapshot["finding"]["finding_number"] == finding["finding_number"]
    assert snapshot["rework_cycles"]
    assert snapshot["signatures"]

    locked = client.patch(f"/api/v1/findings/{finding_id}", json={"title": "should not edit"})
    assert locked.status_code == 409

    timeline = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline")
    assert timeline.status_code == 200, timeline.text
    types = {row["event_type"] for row in timeline.json()}
    for required in {
        "FINDING_CREATED",
        "FINDING_ASSIGNED",
        "WORK_STARTED",
        "MAINTENANCE_ACTION_ADDED",
        "REFERENCE_ADDED",
        "ATTACHMENT_ADDED",
        "TECHNICIAN_SIGNED",
        "INSPECTION_REJECTED",
        "REWORK_STARTED",
        "REWORK_COMPLETED",
        "INSPECTION_ACCEPTED",
        "FINDING_CLOSED",
        "TECHNICAL_RECORD_CREATED",
    }:
        assert required in types, required
    actors = {row["actor_username"] for row in timeline.json()}
    assert "aviopec-tech" in actors
    assert "aviopec-inspector" in actors
    assert "aviopec-supervisor" in actors

    audit = client.get("/api/v1/ops/events", params={"finding_id": finding_id})
    assert audit.status_code == 200
    assert len(audit.json()) >= 10

    records = client.get("/api/v1/technical-records")
    assert records.status_code == 200
    assert any(r["finding_id"] == finding_id for r in records.json())

    # Cross-tenant: east operator cannot read AVIOPEC finding.
    login("operator")
    denied = client.get(f"/api/v1/findings/{finding_id}")
    assert denied.status_code in {403, 404}
    listed = client.get("/api/v1/findings")
    assert listed.status_code == 200
    assert all(row["id"] != finding_id for row in listed.json())
    timeline_denied = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline")
    assert timeline_denied.status_code in {403, 404}


def test_inspector_cannot_sign_work():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    work_id = client.get(f"/api/v1/findings/{finding['id']}").json()["work_items"][0]["id"]
    client.post(f"/api/v1/findings/{finding['id']}/assign", json={"assigned_user": "aviopec-tech"})
    login("aviopec-inspector")
    started = client.post(f"/api/v1/work-items/{work_id}/start", json={})
    assert started.status_code == 403


def test_ai_assist_is_advisory_and_does_not_invent_references():
    login("aviopec-tech")
    response = client.post(
        "/api/v1/ops/ai/assist",
        json={"text": "MFD2 does not display CURRENT Graphical WX after database upload."},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["advisory_only"] is True
    assert body["disclaimer"] == AI_DISCLAIMER
    assert "46" in body["possible_ata"]
    for ref in body["relevant_procedures"]:
        assert ref["document_number"]
        assert ref["organization_id"] == DEMO_ORG_ID
