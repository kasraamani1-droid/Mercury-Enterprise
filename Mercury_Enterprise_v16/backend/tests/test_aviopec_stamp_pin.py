"""Checkpoint 6 — digital-stamp PIN hashing, redaction, and verification."""

from __future__ import annotations

import logging
import uuid

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.personnel.models import DigitalStampProfile
from app.security.redact import is_sensitive_key, redact_text
from app.security.stamp_pin import hash_stamp_pin, verify_stamp_pin
from conftest import TEST_AUTH_PASSWORD

client = TestClient(app)

SYNTHETIC_PIN = "4815"
CHANGED_PIN = "7391"
LEGACY_PIN = "2468"


def login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def _employee(number: str) -> dict:
    rows = client.get("/api/v1/personnel/employees").json()
    return next(row for row in rows if row["employee_number"] == number)


def _stamp_row(stamp_id: str) -> DigitalStampProfile:
    db = SessionLocal()
    try:
        row = db.get(DigitalStampProfile, stamp_id)
        assert row is not None
        db.expunge(row)
        return row
    finally:
        db.close()


def _assert_no_secrets(payload: object, *secrets: str) -> None:
    if isinstance(payload, dict):
        assert "pin" not in payload
        assert "pin_hash" not in payload
        for value in payload.values():
            _assert_no_secrets(value, *secrets)
        return
    if isinstance(payload, list):
        for item in payload:
            _assert_no_secrets(item, *secrets)
        return
    text = str(payload)
    assert "$argon2" not in text
    for secret in secrets:
        assert secret not in text


def test_new_pin_is_hashed_and_not_returned() -> None:
    login("operator")
    emp = _employee("E-1001")
    created = client.post(
        f"/api/v1/personnel/employees/{emp['id']}/stamps",
        json={"pin": SYNTHETIC_PIN, "stamp_code": "ST-CP6", "label": "CP6 hashed stamp"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    _assert_no_secrets(body, SYNTHETIC_PIN)
    assert body["has_pin"] is True
    assert body["stamp_code"] == "ST-CP6"
    assert "pin" not in body
    assert "pin_hash" not in body
    row = _stamp_row(body["id"])
    assert row.pin_hash.startswith("$argon2id$")
    assert row.pin_hash != SYNTHETIC_PIN
    assert verify_stamp_pin(SYNTHETIC_PIN, row.pin_hash)
    assert not verify_stamp_pin("0000", row.pin_hash)
    listed = client.get(f"/api/v1/personnel/employees/{emp['id']}/stamps")
    assert listed.status_code == 200
    match = next(item for item in listed.json() if item["id"] == body["id"])
    _assert_no_secrets(match, SYNTHETIC_PIN)
    assert match["has_pin"] is True


def test_incorrect_pin_fails_closed_and_change_replaces_hash() -> None:
    login("operator")
    emp = _employee("E-1001")
    created = client.post(
        f"/api/v1/personnel/employees/{emp['id']}/stamps",
        json={"pin": SYNTHETIC_PIN, "label": "CP6 rotate"},
    )
    assert created.status_code == 201, created.text
    stamp_id = created.json()["id"]
    before = _stamp_row(stamp_id).pin_hash
    changed = client.patch(
        f"/api/v1/personnel/employees/{emp['id']}/stamps/{stamp_id}/pin",
        json={"pin": CHANGED_PIN},
    )
    assert changed.status_code == 200, changed.text
    _assert_no_secrets(changed.json(), SYNTHETIC_PIN, CHANGED_PIN)
    after = _stamp_row(stamp_id).pin_hash
    assert after != before
    assert verify_stamp_pin(CHANGED_PIN, after)
    assert not verify_stamp_pin(SYNTHETIC_PIN, after)


def test_mass_assignment_cannot_set_pin_hash() -> None:
    login("operator")
    emp = _employee("E-1001")
    forged = client.post(
        f"/api/v1/personnel/employees/{emp['id']}/stamps",
        json={"pin": SYNTHETIC_PIN, "pin_hash": hash_stamp_pin("9999"), "label": "forged"},
    )
    assert forged.status_code == 422
    listed = client.get(f"/api/v1/personnel/employees/{emp['id']}/stamps").json()
    _assert_no_secrets(listed, SYNTHETIC_PIN, "9999")


def test_list_and_admin_paths_do_not_expose_pin_or_hash() -> None:
    login("operator")
    emp = _employee("E-1001")
    listed = client.get(f"/api/v1/personnel/employees/{emp['id']}/stamps")
    assert listed.status_code == 200
    _assert_no_secrets(listed.json(), LEGACY_PIN)
    for row in listed.json():
        assert "pin_hash" not in row
        assert "pin" not in row
        assert row.get("stamp_code") != LEGACY_PIN
    login("admin")
    admin_personnel = client.get("/api/v1/aviopec/admin/personnel")
    if admin_personnel.status_code == 200 and admin_personnel.json():
        _assert_no_secrets(admin_personnel.json(), LEGACY_PIN, SYNTHETIC_PIN)


def test_audit_and_logs_omit_pin_material(caplog) -> None:
    login("operator")
    emp = _employee("E-1001")
    with caplog.at_level(logging.DEBUG):
        created = client.post(
            f"/api/v1/personnel/employees/{emp['id']}/stamps",
            json={"pin": SYNTHETIC_PIN, "label": "CP6 audit"},
        )
    assert created.status_code == 201, created.text
    assert SYNTHETIC_PIN not in caplog.text
    assert "$argon2" not in caplog.text
    audits = client.get("/api/v1/audit", params={"limit": 50})
    if audits.status_code == 200:
        blob = str(audits.json())
        assert SYNTHETIC_PIN not in blob
        assert "pin_hash=" not in blob.lower()
    assert "pin=***" in redact_text(f"pin={SYNTHETIC_PIN}")
    assert "pin_hash=***" in redact_text("pin_hash=$argon2id$synthetic")
    assert "credential=***" in redact_text(f"credential={SYNTHETIC_PIN}")
    assert is_sensitive_key("pin")
    assert is_sensitive_key("pin_hash")
    assert not is_sensitive_key("pinning")
    assert not is_sensitive_key("airport")


def test_legacy_plaintext_upgrades_on_verify() -> None:
    login("operator")
    emp = _employee("E-1001")
    db = SessionLocal()
    try:
        row = DigitalStampProfile(
            id=f"cp6-legacy-{uuid.uuid4().hex[:8]}",
            employee_id=emp["id"],
            stamp_code="5555",
            pin_hash="",
            label="CP6 legacy plaintext",
            status="active",
        )
        db.add(row)
        db.commit()
        stamp_id = row.id
    finally:
        db.close()
    leaked = client.get(f"/api/v1/personnel/employees/{emp['id']}/stamps").json()
    match = next(item for item in leaked if item["id"] == stamp_id)
    assert match["stamp_code"] == ""
    assert "5555" not in str(match)
    from app.personnel.service import PersonnelService

    db = SessionLocal()
    try:
        svc = PersonnelService(db)
        assert svc.verify_employee_pin(emp["organization_id"], emp["id"], "5555")
        db.commit()
        stored = db.get(DigitalStampProfile, stamp_id)
        assert stored is not None
        assert stored.pin_hash.startswith("$argon2id$")
        assert stored.stamp_code == ""
        assert stored.pin_hash != "5555"
        assert not svc.verify_employee_pin(emp["organization_id"], emp["id"], "0000")
    finally:
        db.close()


def test_correct_and_incorrect_seed_pin_via_maintenance_path() -> None:
    login("operator")
    emp = _employee("E-1001")
    from app.personnel.service import PersonnelService

    db = SessionLocal()
    try:
        svc = PersonnelService(db)
        assert svc.verify_employee_pin(emp["organization_id"], emp["id"], LEGACY_PIN)
        assert not svc.verify_employee_pin(emp["organization_id"], emp["id"], "0000")
        db.commit()
    finally:
        db.close()


def test_frontend_clears_pin_after_submission() -> None:
    from pathlib import Path

    ops = (Path(__file__).resolve().parents[2] / "frontend" / "js" / "workspace-engine" / "personnel-ops.js").read_text(
        encoding="utf-8"
    )
    assert 'name="pin"' in ops
    assert 'type="password"' in ops
    assert 'input[name="pin"]' in ops
    assert "pinInput.value = \"\"" in ops or "pinInput.value = ''" in ops
    maint = (
        Path(__file__).resolve().parents[2] / "frontend" / "js" / "workspace-engine" / "maintenance-ops.js"
    ).read_text(encoding="utf-8")
    assert '[name="credential"]' in maint
    assert "cred.value = \"\"" in maint or "cred.value = ''" in maint
