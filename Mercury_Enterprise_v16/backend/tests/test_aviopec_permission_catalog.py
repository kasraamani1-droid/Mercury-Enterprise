"""Checkpoint 6 — /aviopec/permissions must match AviopecAuthZ."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.aviopec import permissions as aviopec_permissions
from app.database import SessionLocal
from app.findings.authz import AviopecAuthz
from app.findings.constants import (
    ADMIN_OPS_PERMISSIONS,
    ALL_OPS_PERMISSIONS,
    CERTIFYING_PERMISSIONS,
    PERM_AUTHORIZATION_GRANT,
    ROLE_PERMISSIONS,
    SESSION_ROLE_OPS_PERMS,
    catalog_permissions_from_granted,
    permission_category,
)
from app.main import app
from conftest import TEST_AUTH_PASSWORD

client = TestClient(app)


def login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def test_canonical_catalog_is_single_source() -> None:
    assert aviopec_permissions.ALL == ALL_OPS_PERMISSIONS
    used: set[str] = set()
    for perms in ROLE_PERMISSIONS.values():
        used.update(perms)
    for perms in SESSION_ROLE_OPS_PERMS.values():
        used.update(perms)
    used.update(CERTIFYING_PERMISSIONS)
    used.update(ADMIN_OPS_PERMISSIONS)
    assert used <= ALL_OPS_PERMISSIONS
    assert CERTIFYING_PERMISSIONS.isdisjoint(ADMIN_OPS_PERMISSIONS)
    assert PERM_AUTHORIZATION_GRANT in ALL_OPS_PERMISSIONS
    assert PERM_AUTHORIZATION_GRANT not in ADMIN_OPS_PERMISSIONS
    for perm in ALL_OPS_PERMISSIONS:
        assert permission_category(perm)


def test_permissions_endpoint_matches_aviopec_authz() -> None:
    login("admin")
    listed = client.get("/api/v1/aviopec/permissions")
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    db = SessionLocal()
    try:
        session = {
            "operator": "admin",
            "role": "Administrator",
            "organization_id": payload["organization_id"],
            "site_id": "",
        }
        expected = catalog_permissions_from_granted(AviopecAuthz(db).granted(session))
    finally:
        db.close()
    assert payload["permissions"] == expected
    granted = set(payload["permissions"])
    assert granted <= ALL_OPS_PERMISSIONS
    assert granted.isdisjoint(CERTIFYING_PERMISSIONS)
    assert "authorization.grant" not in granted
    assert "work.sign" not in granted
    assert "inspection.accept" not in granted
    assert "certification.sign" not in granted
    assert "certification.release" not in granted


def test_permissions_endpoint_detects_catalog_membership() -> None:
    login("operator")
    listed = set(client.get("/api/v1/aviopec/permissions").json()["permissions"])
    assert listed <= ALL_OPS_PERMISSIONS
    for perm in listed:
        assert perm in ALL_OPS_PERMISSIONS
        assert permission_category(perm)


def test_administrator_cannot_self_grant_via_wildcard_listing() -> None:
    login("admin")
    granted = set(client.get("/api/v1/aviopec/permissions").json()["permissions"])
    assert "*" not in granted
    assert "authorization.grant" not in granted
    denied = client.post(
        "/api/v1/aviopec/admin/personnel/aviopec-tech/authorizations",
        json={"auth_type": "stamp", "status": "active", "scope": "line"},
    )
    assert denied.status_code in {403, 404}
    assert "authorization.grant" in str(denied.json()).lower() or denied.status_code == 403
