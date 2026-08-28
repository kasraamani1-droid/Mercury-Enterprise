"""CP15: database API-key lifecycle controls govern machine authentication."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.platform.models import PlatformApiKey
from conftest import TEST_AUTH_PASSWORD


def _login(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "operator", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text


def _create_key(client: TestClient, scopes: str = "platform.read") -> dict:
    response = client.post(
        "/api/v1/platform/identity/api-keys",
        json={"name": f"CP15 {uuid.uuid4().hex[:8]}", "scopes": scopes},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _machine(secret: str) -> TestClient:
    return TestClient(app, headers={"X-API-Key": secret})


def test_active_database_api_key_authenticates_with_explicit_scope_only() -> None:
    admin = TestClient(app)
    _login(admin)
    created = _create_key(admin, "platform.read")
    machine = _machine(created["secret"])

    allowed = machine.get("/api/v1/platform/overview")
    denied = machine.get("/api/v1/platform/identity/api-keys")

    assert allowed.status_code == 200, allowed.text
    assert denied.status_code == 403
    assert allowed.json()["organization_id"] == created["organization_id"]


def test_database_stores_only_hash_and_records_last_use() -> None:
    admin = TestClient(app)
    _login(admin)
    created = _create_key(admin)
    secret = created["secret"]
    assert _machine(secret).get("/api/v1/platform/overview").status_code == 200

    db = SessionLocal()
    try:
        row = db.get(PlatformApiKey, created["id"])
        assert row is not None
        assert row.key_hash == hashlib.sha256(secret.encode("utf-8")).hexdigest()
        assert secret not in row.key_hash
        assert row.last_used_at is not None
    finally:
        db.close()


def test_revoked_database_api_key_is_rejected_immediately() -> None:
    admin = TestClient(app)
    _login(admin)
    created = _create_key(admin)
    machine = _machine(created["secret"])
    assert machine.get("/api/v1/platform/overview").status_code == 200

    revoked = admin.post(f"/api/v1/platform/identity/api-keys/{created['id']}/revoke")
    assert revoked.status_code == 200, revoked.text
    assert machine.get("/api/v1/platform/overview").status_code == 401


def test_expired_database_api_key_is_rejected() -> None:
    admin = TestClient(app)
    _login(admin)
    created = _create_key(admin)
    db = SessionLocal()
    try:
        row = db.get(PlatformApiKey, created["id"])
        assert row is not None
        row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
        db.add(row)
        db.commit()
    finally:
        db.close()

    assert _machine(created["secret"]).get("/api/v1/platform/overview").status_code == 401
