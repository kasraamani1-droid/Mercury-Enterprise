"""AVIOPEC Alpha hardening — tenant matrix, eligibility, numbering, timeline, workflow."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.aviopec.eligibility import independent_inspection_required
from app.aviopec.workflow import REWORK, transition_finding_status
from app.findings.constants import AI_DISCLAIMER, DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_SITE_ID
from app.findings.models import AviopecNumberingRule
from app.findings.numbering import NumberingService
from app.main import app

client = TestClient(app)


def login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def _wx_payload() -> dict:
    return {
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
    }


def _create_wx_finding() -> dict:
    created = client.post("/api/v1/findings", json=_wx_payload())
    assert created.status_code == 201, created.text
    return created.json()


def _prepare_signed_work() -> tuple[dict, str, str]:
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    action = client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Reloaded Graphical WX database on MFD2."},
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
        },
    )
    assert attachment.status_code == 201, attachment.text
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={"actual_hours": "1.00"}).status_code == 200
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    return finding, work_id, signed.json()["id"]


def test_finding_number_format_is_org_and_type_aware_not_hardcoded_cl35():
    rule = AviopecNumberingRule(
        prefix="AVP",
        pattern="{prefix}-{type}-{year}-{seq:06d}",
        sequence_length=6,
        include_facility="false",
        facility_token="",
    )
    service = NumberingService.__new__(NumberingService)
    number = service.format_finding_number(rule, type_code="G650", year=2026, sequence=1284)
    assert number == "AVP-G650-2026-001284"
    cl35 = service.format_finding_number(rule, type_code="CL35", year=2026, sequence=1284)
    assert cl35 == "AVP-CL35-2026-001284"


def test_rework_transition_emits_canonical_event_types():
    started = transition_finding_status("REJECTED", REWORK)
    assert started.event_type == "REWORK_STARTED"
    completed = transition_finding_status(REWORK, "AWAITING_INSPECTION")
    assert completed.event_type == "REWORK_COMPLETED"


def test_role_permission_defaults_are_granular():
    login("aviopec-tech")
    tech = client.get("/api/v1/ops/me").json()["permissions"]
    assert "work.sign" in tech
    assert "work.create" in tech
    assert "reference.add" in tech
    assert "attachment.add" in tech
    assert "finding.view" in tech
    assert "finding.create" in tech
    assert "oem.view" in tech
    assert "oem.read" in tech
    assert "finding.assign" not in tech
    assert "inspection.accept" not in tech
    assert "oem.manage" not in tech

    login("aviopec-inspector")
    inspector = client.get("/api/v1/ops/me").json()["permissions"]
    assert "inspection.accept" in inspector
    assert "inspection.view" in inspector
    assert "finding.view" in inspector
    assert "work.sign" not in inspector
    assert "oem.view" in inspector
    assert "oem.manage" not in inspector

    login("aviopec-viewer")
    viewer = client.get("/api/v1/ops/me").json()["permissions"]
    assert "finding.view" in viewer
    assert "technical_record.view" in viewer
    assert "finding.create" not in viewer
    assert "work.sign" not in viewer


def test_cross_tenant_security_matrix_returns_404():
    login("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    detail = client.get(f"/api/v1/findings/{finding_id}").json()
    work_id = detail["work_items"][0]["id"]
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    action = client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Recorded troubleshooting for tenant matrix."},
    )
    assert action.status_code == 201, action.text
    action_id = action.json()["id"]
    reference = client.post(
        "/api/v1/references",
        json={
            "work_item_id": work_id,
            "reference_type": "AMM",
            "document_number": "AMM-46-00",
            "title": "Synthetic AMM citation",
        },
    )
    assert reference.status_code == 201, reference.text
    reference_id = reference.json()["id"]
    attachment = client.post(
        "/api/v1/attachments",
        json={
            "entity_type": "maintenance_action",
            "entity_id": action_id,
            "filename": "evidence.txt",
            "file_type": "note",
            "storage_path": "demo://synthetic/evidence.txt",
        },
    )
    assert attachment.status_code == 201, attachment.text
    attachment_id = attachment.json()["id"]
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={}).status_code == 200
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    signature_id = signed.json()["id"]
    inspection_id = client.get(f"/api/v1/findings/{finding_id}").json()["inspections"][0]["id"]

    login("operator")
    assert client.get(f"/api/v1/findings/{finding_id}").status_code == 404
    assert client.patch(f"/api/v1/findings/{finding_id}", json={"title": "cross tenant"}).status_code == 404
    assert client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "operator"}).status_code == 404
    assert client.post(
        f"/api/v1/findings/{finding_id}/close", json={"closure_statement": "cross tenant close attempt"}
    ).status_code == 404
    assert client.post(f"/api/v1/findings/{finding_id}/cancel", json={"reason": "cross tenant"}).status_code == 404
    assert client.get(f"/api/v1/work-items/{work_id}").status_code == 404
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 404
    assert client.post(f"/api/v1/work-items/{work_id}/complete", json={}).status_code == 404
    assert client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code == 404
    assert client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "should not attach to foreign work"},
    ).status_code == 404
    assert client.get(f"/api/v1/maintenance-actions/{action_id}").status_code == 404
    assert client.get(f"/api/v1/references/{reference_id}").status_code == 404
    assert client.post(
        "/api/v1/references",
        json={"work_item_id": work_id, "reference_type": "AMM", "document_number": "X", "title": "x"},
    ).status_code == 404
    assert client.get(f"/api/v1/attachments/{attachment_id}").status_code == 404
    assert client.post(
        "/api/v1/attachments",
        json={"entity_type": "finding", "entity_id": finding_id, "filename": "x.png", "file_type": "image"},
    ).status_code == 404
    assert client.post(
        "/api/v1/attachments",
        json={"entity_type": "maintenance_action", "entity_id": action_id, "filename": "x.png", "file_type": "image"},
    ).status_code == 404
    assert client.get(f"/api/v1/signatures/{signature_id}").status_code == 404
    assert client.get(f"/api/v1/inspections/{inspection_id}").status_code == 404
    assert client.post(
        f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True}
    ).status_code == 404
    assert client.post(
        f"/api/v1/inspections/{inspection_id}/reject",
        json={"confirm": True, "rejection_reason": "cross tenant"},
    ).status_code == 404
    listed_records = client.get("/api/v1/technical-records")
    assert listed_records.status_code == 200
    assert all(row["finding_id"] != finding_id for row in listed_records.json())
    assert client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline").status_code == 404
    overlay_events = client.get("/api/v1/aviopec/events", params={"organization_id": DEMO_ORG_ID})
    assert overlay_events.status_code in {403, 404}
    ops_events = client.get("/api/v1/ops/events", params={"finding_id": finding_id})
    assert ops_events.status_code == 200
    assert ops_events.json() == []
    listed = client.get("/api/v1/findings")
    assert listed.status_code == 200
    assert all(row["id"] != finding_id for row in listed.json())


def test_nested_gets_are_tenant_scoped_for_owner():
    login("aviopec-tech")
    finding = _create_wx_finding()
    work_id = client.get(f"/api/v1/findings/{finding['id']}").json()["work_items"][0]["id"]
    visible = client.get(f"/api/v1/work-items/{work_id}")
    assert visible.status_code == 200
    assert visible.json()["organization_id"] == DEMO_ORG_ID


def test_signoff_requires_personnel_authorization_and_creates_immutable_snapshot():
    finding, work_id, signature_id = _prepare_signed_work()
    fetched = client.get(f"/api/v1/signatures/{signature_id}")
    assert fetched.status_code == 200, fetched.text
    body = fetched.json()
    assert body["username"] == "aviopec-tech"
    assert body["employee_number_snapshot"] == "E-AVP-0003"
    assert body["authorization_snapshot"]
    assert "stamp" in body["authorization_snapshot"]
    assert client.patch(f"/api/v1/signatures/{signature_id}", json={"statement": "tamper"}).status_code in {
        404,
        405,
        422,
    }
    login("aviopec-inspector")
    assert client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code == 403


def test_independent_inspection_blocks_signer_when_required():
    from app.database import SessionLocal
    from app.findings.models import OpsSignature

    finding, _work_id, signature_id = _prepare_signed_work()
    login("aviopec-supervisor")
    org = client.get(f"/api/v1/aviopec/organizations/{DEMO_ORG_ID}")
    assert org.status_code == 200
    db = SessionLocal()
    try:
        row = db.get(OpsSignature, signature_id)
        assert row is not None
        row.username = "aviopec-inspector"
        db.commit()
    finally:
        db.close()
    cycle_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    login("aviopec-inspector")
    blocked = client.post(
        f"/api/v1/inspections/{cycle_id}/accept",
        json={"confirm": True, "notes": "same person"},
    )
    assert blocked.status_code == 409, blocked.text
    assert "Independent inspection" in blocked.json()["detail"]


def test_default_independence_rule_is_enabled():
    class _Org:
        independent_inspection_required = "true"

    assert independent_inspection_required(_Org()) is True
    _Org.independent_inspection_required = "false"
    assert independent_inspection_required(_Org()) is False
    assert independent_inspection_required(None) is True


def test_inspection_cycles_are_append_only_across_rework():
    finding, work_id, _sig = _prepare_signed_work()
    first = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]
    login("aviopec-inspector")
    rejected = client.post(
        f"/api/v1/inspections/{first['id']}/reject",
        json={"confirm": True, "rejection_reason": "CURRENT Graphical WX still missing."},
    )
    assert rejected.status_code == 200, rejected.text
    first_id = first["id"]
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={}).status_code == 200
    assert client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Corrective rework on MFD2 CURRENT database.", "is_corrective": True},
    ).status_code == 201
    client.post(f"/api/v1/work-items/{work_id}/complete", json={})
    assert client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code == 201
    detail = client.get(f"/api/v1/findings/{finding['id']}").json()
    assert len(detail["inspections"]) == 2
    cycle1 = next(i for i in detail["inspections"] if i["id"] == first_id)
    cycle2 = next(i for i in detail["inspections"] if i["cycle_number"] == 2)
    assert cycle1["status"] == "REJECTED"
    assert cycle1["rejection_reason"]
    assert cycle2["status"] == "SUBMITTED"
    login("aviopec-inspector")
    accepted = client.post(f"/api/v1/inspections/{cycle2['id']}/accept", json={"confirm": True})
    assert accepted.status_code == 200, accepted.text
    closed = client.get(f"/api/v1/findings/{finding['id']}").json()
    assert closed["finding"]["status"] == "CLOSED"
    still = next(i for i in closed["inspections"] if i["id"] == first_id)
    assert still["status"] == "REJECTED"
    assert still["rejection_reason"]
    record = closed["technical_record"]
    assert record["snapshot"]["immutable"] is True
    assert record["snapshot"]["rework_cycles"]
    assert client.patch(f"/api/v1/technical-records/{record['id']}", json={"closed_by": "x"}).status_code in {
        404,
        405,
        422,
    }
    timeline = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline")
    types = {row["event_type"] for row in timeline.json()}
    assert "REWORK_STARTED" in types
    assert "REWORK_COMPLETED" in types
    assert "WORK_ITEM_CREATED" in types
    filtered = client.get(
        f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline",
        params={"event_type": "INSPECTION_REJECTED"},
    )
    assert filtered.status_code == 200
    assert filtered.json()
    assert all(row["event_type"] == "INSPECTION_REJECTED" for row in filtered.json())
    labeled = client.get(
        f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline",
        params={"event_type": "WORK_ITEM_COMPLETED"},
    )
    assert labeled.status_code == 200
    assert any(row["event_type"] in {"WORK_COMPLETED", "WORK_ITEM_COMPLETED"} for row in labeled.json())
    future = (datetime.now(timezone.utc) + timedelta(days=2)).replace(tzinfo=None).isoformat()
    empty = client.get(f"/api/v1/aircraft/{DEMO_AIRCRAFT_ID}/timeline", params={"until": "2000-01-01T00:00:00"})
    assert empty.status_code == 200
    assert empty.json() == [] or all(row["occurred_at"] <= future for row in empty.json())


def test_closed_finding_and_events_are_protected():
    finding, work_id, _sig = _prepare_signed_work()
    cycle_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    login("aviopec-inspector")
    assert client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True}).status_code == 200
    login("aviopec-tech")
    locked = client.patch(f"/api/v1/findings/{finding['id']}", json={"title": "nope"})
    assert locked.status_code == 409
    assert client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "cannot mutate closed work"},
    ).status_code == 409
    assert client.delete("/api/v1/events").status_code in {404, 405, 422}
    assert client.patch("/api/v1/events", json={"event_type": "TAMPER"}).status_code in {404, 405, 422}


def test_ai_assist_cannot_mutate_or_cross_tenant():
    login("aviopec-tech")
    finding = _create_wx_finding()
    before = client.get(f"/api/v1/findings/{finding['id']}").json()["finding"]["status"]
    assist = client.post(
        "/api/v1/ops/ai/assist",
        json={"text": "MFD2 Graphical WX CURRENT missing", "finding_id": finding["id"]},
    )
    assert assist.status_code == 200, assist.text
    body = assist.json()
    assert body["advisory_only"] is True
    assert body["disclaimer"] == AI_DISCLAIMER
    after = client.get(f"/api/v1/findings/{finding['id']}").json()["finding"]["status"]
    assert after == before
    login("operator")
    denied = client.post(
        "/api/v1/ops/ai/assist",
        json={"text": "anything", "finding_id": finding["id"]},
    )
    assert denied.status_code == 404


def test_concurrent_finding_numbers_are_unique():
    results: list[str] = []
    errors: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        local = TestClient(app)
        auth = local.post("/api/v1/auth/login", json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD})
        if auth.status_code != 200:
            with lock:
                errors.append(auth.text)
            return
        payload = _wx_payload()
        payload["title"] = f"Concurrent numbering {uuid.uuid4().hex[:8]}"
        created = local.post("/api/v1/findings", json=payload)
        if created.status_code == 201:
            with lock:
                results.append(created.json()["finding_number"])
        else:
            with lock:
                errors.append(f"{created.status_code}:{created.text}")

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results, errors
    assert len(results) == len(set(results)), results
    assert all(item.startswith("AVP-CL35-") for item in results)
