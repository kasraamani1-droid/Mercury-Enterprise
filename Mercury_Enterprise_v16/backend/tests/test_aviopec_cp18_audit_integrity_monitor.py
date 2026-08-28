from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import TEST_AUTH_PASSWORD
from app.audit import record_audit
from app.core import metrics as metrics_mod
from app.database import SessionLocal
from app.main import app


client = TestClient(app)


def _login(operator: str) -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": operator, "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_integrity_monitor_is_tenant_site_scoped_and_auditor_only() -> None:
    _login("reviewer")
    session = client.get("/api/v1/auth/session").json()
    response = client.get("/api/v1/audit/integrity")
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["events_checked"] >= 1
    assert body["failed_event_id"] is None
    assert len(body["head_hash"]) == 64
    assert session["organization_id"]
    assert session["site_id"]

    _login("viewer")
    assert client.get("/api/v1/audit/integrity").status_code == 403


def test_integrity_monitor_detects_tampering_and_emits_telemetry(caplog) -> None:
    _login("reviewer")
    session = client.get("/api/v1/auth/session").json()
    organization_id = str(session["organization_id"])
    site_id = str(session["site_id"])
    db = SessionLocal()
    event_id = ""
    try:
        event = record_audit(
            db,
            action="cp18.integrity.probe",
            actor="cp18-test",
            organization_id=organization_id,
            site_id=site_id,
            details="original",
        )
        db.commit()
        event_id = event.id
        db.execute(
            text("UPDATE audit_events SET details='tampered' WHERE id=:id"),
            {"id": event_id},
        )
        db.commit()

        before = metrics_mod.metrics_snapshot()["audit_integrity_failures_total"]
        with caplog.at_level("ERROR", logger="mercury.api"):
            response = client.get("/api/v1/audit/integrity")
        after = metrics_mod.metrics_snapshot()["audit_integrity_failures_total"]

        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is False
        assert body["failed_event_id"] == event_id
        assert after == before + 1
        assert "AUDIT_CHAIN_INVALID" in caplog.text
        assert organization_id in caplog.text
        assert site_id in caplog.text
    finally:
        if event_id:
            db.execute(
                text("UPDATE audit_events SET details='original' WHERE id=:id"),
                {"id": event_id},
            )
            db.commit()
        db.close()
