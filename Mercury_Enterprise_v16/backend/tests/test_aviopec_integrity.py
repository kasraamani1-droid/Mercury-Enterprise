"""AVIOPEC workflow integrity — duplicate submits, idempotency, atomic transitions."""

from __future__ import annotations

import threading
import uuid

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.findings.constants import DEMO_ORG_ID, DEMO_SITE_ID
from app.main import app
from test_aviopec_hardening import _create_wx_finding, _wx_payload, client, login


def _ready_to_sign() -> tuple[str, str]:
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
        json={"action_description": f"Integrity action {uuid.uuid4().hex[:8]}"},
    )
    assert action.status_code == 201, action.text
    reference = client.post(
        "/api/v1/references",
        json={
            "work_item_id": work_id,
            "reference_type": "FTP",
            "document_number": "S100-462001D",
            "title": "Integrity technical reference",
            "revision": "D",
        },
    )
    assert reference.status_code == 201, reference.text
    return finding_id, work_id


def _detail(finding_id: str) -> dict:
    response = client.get(f"/api/v1/findings/{finding_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _event_types(detail: dict) -> list[str]:
    return [str(row.get("event_type") or "") for row in detail.get("events") or []]


def test_finding_create_is_permission_driven_not_role_blocked():
    login("aviopec-tech")
    tech = client.get("/api/v1/ops/me").json()
    assert "finding.create" in tech["permissions"]
    created = client.post("/api/v1/findings", json=_wx_payload())
    assert created.status_code == 201, created.text

    login("aviopec-inspector")
    inspector = client.get("/api/v1/ops/me").json()
    assert "finding.create" not in inspector["permissions"]
    denied = client.post("/api/v1/findings", json=_wx_payload())
    assert denied.status_code == 403


def test_create_finding_idempotency_key_replays_same_finding():
    login("aviopec-supervisor")
    key = f"integrity-create-{uuid.uuid4()}"
    headers = {"Idempotency-Key": key}
    first = client.post("/api/v1/findings", json=_wx_payload(), headers=headers)
    second = client.post("/api/v1/findings", json=_wx_payload(), headers=headers)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["finding_number"] == second.json()["finding_number"]


def test_create_finding_without_key_creates_distinct_findings():
    login("aviopec-supervisor")
    first = client.post("/api/v1/findings", json=_wx_payload())
    second = client.post("/api/v1/findings", json=_wx_payload())
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] != second.json()["id"]
    assert first.json()["finding_number"] != second.json()["finding_number"]


def test_concurrent_create_finding_same_idempotency_key_returns_one_id():
    key = f"integrity-concurrent-{uuid.uuid4()}"
    ids: list[str] = []
    errors: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        local = TestClient(app)
        auth = local.post("/api/v1/auth/login", json={"operator": "aviopec-supervisor", "password": TEST_AUTH_PASSWORD})
        if auth.status_code != 200:
            with lock:
                errors.append(auth.text)
            return
        created = local.post("/api/v1/findings", json=_wx_payload(), headers={"Idempotency-Key": key})
        if created.status_code == 201:
            with lock:
                ids.append(created.json()["id"])
        else:
            with lock:
                errors.append(f"{created.status_code}:{created.text}")

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert ids, errors
    assert len(set(ids)) == 1, ids


def test_duplicate_assign_does_not_emit_extra_events():
    login("aviopec-supervisor")
    finding_id = _create_wx_finding()["id"]
    first = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert first.status_code == 200, first.text
    count_after_first = len(_detail(finding_id)["events"])
    second = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert second.status_code == 200, second.text
    assert len(_detail(finding_id)["events"]) == count_after_first
    assert _detail(finding_id)["finding"]["assigned_user"] == "aviopec-tech"


def test_duplicate_start_work_emits_one_work_started_event():
    finding_id, work_id = _ready_to_sign()
    first = client.post(f"/api/v1/work-items/{work_id}/start", json={"notes": "already started"})
    second = client.post(f"/api/v1/work-items/{work_id}/start", json={"notes": "retry start"})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert _event_types(_detail(finding_id)).count("WORK_STARTED") == 1


def test_duplicate_save_work_does_not_create_two_actions():
    finding_id, work_id = _ready_to_sign()
    payload = {"action_description": "Duplicate save integrity check"}
    first = client.post(f"/api/v1/work-items/{work_id}/maintenance-actions", json=payload)
    second = client.post(f"/api/v1/work-items/{work_id}/maintenance-actions", json=payload)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] == second.json()["id"]
    actions = [row for row in _detail(finding_id)["maintenance_actions"] if row["action_description"] == payload["action_description"]]
    assert len(actions) == 1


def test_duplicate_technician_signoff_is_rejected_and_creates_one_cycle():
    finding_id, work_id = _ready_to_sign()
    first = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    second = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert first.status_code == 201, first.text
    assert second.status_code == 409, second.text
    detail = _detail(finding_id)
    assert detail["finding"]["status"] == "AWAITING_INSPECTION"
    submitted = [row for row in detail["inspections"] if row["status"] == "SUBMITTED"]
    assert len(submitted) == 1
    assert len(detail["inspections"]) == 1
    tech_sigs = [row for row in detail["signatures"] if row["purpose"] == "technician"]
    assert len(tech_sigs) == 1
    assert _event_types(detail).count("TECHNICIAN_SIGNED") == 1
    assert _event_types(detail).count("INSPECTION_SUBMITTED") == 1


def test_concurrent_technician_signoff_creates_one_submitted_cycle():
    finding_id, work_id = _ready_to_sign()
    codes: list[int] = []
    errors: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        local = TestClient(app)
        auth = local.post("/api/v1/auth/login", json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD})
        if auth.status_code != 200:
            with lock:
                errors.append(auth.text)
            return
        signed = local.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
        with lock:
            codes.append(signed.status_code)
            if signed.status_code not in {201, 409}:
                errors.append(f"{signed.status_code}:{signed.text}")

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert 201 in codes, errors or codes
    assert all(code in {201, 409} for code in codes), codes
    assert codes.count(201) == 1, codes
    login("aviopec-tech")
    detail = _detail(finding_id)
    submitted = [row for row in detail["inspections"] if row["status"] == "SUBMITTED"]
    assert len(submitted) == 1
    tech_sigs = [row for row in detail["signatures"] if row["purpose"] == "technician"]
    assert len(tech_sigs) == 1
    assert detail["finding"]["status"] == "AWAITING_INSPECTION"


def test_duplicate_inspection_accept_closes_once_with_one_technical_record():
    finding_id, work_id = _ready_to_sign()
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    cycle_id = _detail(finding_id)["inspections"][0]["id"]
    login("aviopec-inspector")
    payload = {"confirm": True, "notes": "Accepted for integrity test"}
    first = client.post(f"/api/v1/inspections/{cycle_id}/accept", json=payload)
    second = client.post(f"/api/v1/inspections/{cycle_id}/accept", json=payload)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    login("aviopec-supervisor")
    detail = _detail(finding_id)
    assert detail["finding"]["status"] == "CLOSED"
    assert detail["technical_record"] is not None
    accepted = [row for row in detail["inspections"] if row["status"] == "ACCEPTED"]
    submitted = [row for row in detail["inspections"] if row["status"] == "SUBMITTED"]
    assert len(accepted) == 1
    assert submitted == []
    assert _event_types(detail).count("INSPECTION_ACCEPTED") == 1
    assert _event_types(detail).count("TECHNICAL_RECORD_CREATED") == 1


def test_duplicate_inspection_reject_preserves_one_cycle():
    finding_id, work_id = _ready_to_sign()
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    cycle_id = _detail(finding_id)["inspections"][0]["id"]
    login("aviopec-inspector")
    payload = {"confirm": True, "rejection_reason": "Functional test still fails."}
    first = client.post(f"/api/v1/inspections/{cycle_id}/reject", json=payload)
    second = client.post(f"/api/v1/inspections/{cycle_id}/reject", json=payload)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    login("aviopec-tech")
    detail = _detail(finding_id)
    assert detail["finding"]["status"] == "REJECTED"
    rejected = [row for row in detail["inspections"] if row["status"] == "REJECTED"]
    assert len(rejected) == 1
    assert rejected[0]["rejection_reason"] == "Functional test still fails."
    assert _event_types(detail).count("INSPECTION_REJECTED") == 1


def test_rework_second_signoff_is_allowed_and_keeps_both_cycles():
    finding_id, work_id = _ready_to_sign()
    first_sign = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert first_sign.status_code == 201, first_sign.text
    duplicate = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert duplicate.status_code == 409, duplicate.text
    cycle_id = _detail(finding_id)["inspections"][0]["id"]
    login("aviopec-inspector")
    rejected = client.post(
        f"/api/v1/inspections/{cycle_id}/reject",
        json={"confirm": True, "rejection_reason": "Rework required for integrity coverage."},
    )
    assert rejected.status_code == 200, rejected.text
    login("aviopec-tech")
    assert client.post(f"/api/v1/work-items/{work_id}/start", json={"notes": "Rework"}).status_code == 200
    corrective = client.post(
        f"/api/v1/work-items/{work_id}/maintenance-actions",
        json={"action_description": "Corrective rework completed.", "is_corrective": True},
    )
    assert corrective.status_code == 201, corrective.text
    second_sign = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert second_sign.status_code == 201, second_sign.text
    detail = _detail(finding_id)
    assert detail["finding"]["status"] == "AWAITING_INSPECTION"
    assert {row["status"] for row in detail["inspections"]} == {"REJECTED", "SUBMITTED"}
    assert len(detail["inspections"]) == 2
    tech_sigs = [row for row in detail["signatures"] if row["purpose"] == "technician"]
    assert len(tech_sigs) == 2


def test_duplicate_amendment_does_not_create_two_rows():
    finding_id, work_id = _ready_to_sign()
    assert client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True}).status_code == 201
    cycle_id = _detail(finding_id)["inspections"][0]["id"]
    login("aviopec-inspector")
    accepted = client.post(f"/api/v1/inspections/{cycle_id}/accept", json={"confirm": True})
    assert accepted.status_code == 200, accepted.text
    record_id = _detail(finding_id)["technical_record"]["id"]
    login("aviopec-supervisor")
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text
    payload = {"amended_value": "Clarified notes", "reason": "Integrity duplicate amend", "field_path": "notes"}
    first = client.post(f"/api/v1/technical-records/{record_id}/amendments", json=payload)
    second = client.post(f"/api/v1/technical-records/{record_id}/amendments", json=payload)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    record = client.get(f"/api/v1/technical-records/{record_id}")
    assert record.status_code == 200, record.text
    assert len(record.json().get("amendments") or []) == 1


def test_create_and_assign_stay_fast_under_health_polling():
    import time

    login("aviopec-supervisor")
    stop = threading.Event()

    def poll() -> None:
        while not stop.is_set():
            client.get("/api/v1/health")
            client.get("/api/v1/ops/dashboard")

    worker = threading.Thread(target=poll, daemon=True)
    worker.start()
    try:
        started = time.perf_counter()
        finding = _create_wx_finding()
        assigned = client.post(
            f"/api/v1/findings/{finding['id']}/assign",
            json={"assigned_user": "aviopec-tech"},
        )
        elapsed = time.perf_counter() - started
    finally:
        stop.set()
        worker.join(timeout=2)
    assert assigned.status_code == 200, assigned.text
    assert elapsed < 8.0, f"create+assign took {elapsed:.1f}s under health polling"


def test_sqlite_skips_nested_event_fabric_dual_write(monkeypatch):
    monkeypatch.setenv("MERCURY_EVENT_FABRIC_DUAL_WRITE", "1")
    from app.event_fabric.dual_write import maybe_dual_write_to_fabric

    maybe_dual_write_to_fabric(
        bus_event_type="aviopec.finding_created",
        payload={"summary": "integrity sqlite skip"},
        organization_id=DEMO_ORG_ID,
        source="test",
    )
