"""Checkpoint 11 — Immediate session revoke on authoritative role change.

CP11 closes privilege staleness: after set_role / POST /admin/users/role,
existing sessions for that operator are invalidated so session["role"] cannot
retain revoked or downgraded privileges until TTL expiry.
"""

from __future__ import annotations

import uuid

import pytest
from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.security.authorization import Role
from app.security.operators import operator_store

admin_client = TestClient(app)
victim_client = TestClient(app)
other_client = TestClient(app)

WEST_ORG = "org-aviation-west"
EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"


def _login(client: TestClient, operator: str, password: str = TEST_AUTH_PASSWORD) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": password})
    assert response.status_code == 200, response.text


def _unique_user() -> tuple[str, str]:
    suffix = uuid.uuid4().hex[:10]
    return f"cp11{suffix}", f"Cp11-Pass-{suffix}9x!"


def _ensure_seed_admin() -> None:
    """Repair seed admin if a prior test demoted it (shared process state)."""
    record = operator_store.get("admin")
    if record is None or record.get("role") != Role.ADMINISTRATOR.value:
        db = SessionLocal()
        try:
            operator_store.set_role("admin", Role.ADMINISTRATOR.value, db=db)
            db.commit()
        finally:
            db.close()
    _login(admin_client, "admin")
    session = admin_client.get("/api/v1/auth/session")
    assert session.status_code == 200, session.text
    assert session.json().get("role") == Role.ADMINISTRATOR.value
    assert admin_client.get("/admin/system").status_code == 200


def _create_user_with_membership(username: str, password: str, *, platform_role: str) -> None:
    _ensure_seed_admin()
    created = admin_client.post(
        "/admin/users",
        json={"operator": username, "password": password, "role": platform_role},
    )
    assert created.status_code == 200, created.text
    membership = admin_client.post(
        "/api/v1/memberships",
        json={
            "username": username,
            "organization_id": EAST_ORG,
            "role": "Operator",
            "site_id": EAST_SITE,
        },
    )
    assert membership.status_code == 201, membership.text


def test_cp11_administrator_privilege_works_while_granted() -> None:
    username, password = _unique_user()
    _create_user_with_membership(username, password, platform_role=Role.ADMINISTRATOR.value)
    _login(victim_client, username, password)
    system = victim_client.get("/admin/system")
    assert system.status_code == 200, system.text
    assert system.json()["requested_by"] == username


def test_cp11_demotion_invalidates_existing_admin_session() -> None:
    username, password = _unique_user()
    _create_user_with_membership(username, password, platform_role=Role.ADMINISTRATOR.value)

    _login(victim_client, username, password)
    assert victim_client.get("/admin/system").status_code == 200

    _ensure_seed_admin()
    demoted = admin_client.post(
        "/admin/users/role",
        json={"operator": username, "role": Role.VIEWER.value},
    )
    assert demoted.status_code == 200, demoted.text
    assert demoted.json()["role"] == Role.VIEWER.value

    # Stale cookie must not retain Administrator / admin.system.
    denied = victim_client.get("/admin/system")
    assert denied.status_code == 401, denied.text

    # Re-login under new authoritative role cannot recover admin privilege.
    _login(victim_client, username, password)
    still_denied = victim_client.get("/admin/system")
    assert still_denied.status_code == 403, still_denied.text
    reauth_role = victim_client.get("/api/v1/auth/session").json().get("role")
    assert reauth_role != Role.ADMINISTRATOR.value
    assert reauth_role in {Role.VIEWER.value, Role.OPERATOR.value, "Operator"}


def test_cp11_role_elevation_also_revokes_prior_sessions() -> None:
    username, password = _unique_user()
    _create_user_with_membership(username, password, platform_role=Role.VIEWER.value)

    _login(victim_client, username, password)
    assert victim_client.get("/api/v1/auth/session").json().get("authenticated") is True
    assert victim_client.get("/admin/system").status_code == 403

    _ensure_seed_admin()
    elevated = admin_client.post(
        "/admin/users/role",
        json={"operator": username, "role": Role.ADMINISTRATOR.value},
    )
    assert elevated.status_code == 200, elevated.text

    # Old session must be invalidated (fail closed until re-auth).
    assert victim_client.get("/admin/system").status_code == 401

    _login(victim_client, username, password)
    assert victim_client.get("/admin/system").status_code == 200


def test_cp11_password_change_still_revokes_sessions() -> None:
    username, password = _unique_user()
    new_password = password + "-rotated"
    _create_user_with_membership(username, password, platform_role=Role.ADMINISTRATOR.value)
    _login(victim_client, username, password)
    assert victim_client.get("/admin/system").status_code == 200

    _ensure_seed_admin()
    changed = admin_client.post(
        "/admin/users/password",
        json={"operator": username, "password": new_password},
    )
    assert changed.status_code == 200, changed.text
    assert victim_client.get("/admin/system").status_code == 401


def test_cp11_demotion_does_not_revoke_unrelated_operator_sessions() -> None:
    username, password = _unique_user()
    _create_user_with_membership(username, password, platform_role=Role.ADMINISTRATOR.value)

    _login(other_client, "operator")
    before = other_client.get("/api/v1/auth/session")
    assert before.status_code == 200, before.text
    assert before.json().get("authenticated") is True

    _login(victim_client, username, password)
    _ensure_seed_admin()
    assert (
        admin_client.post(
            "/admin/users/role",
            json={"operator": username, "role": Role.VIEWER.value},
        ).status_code
        == 200
    )

    assert victim_client.get("/admin/system").status_code == 401
    after = other_client.get("/api/v1/auth/session")
    assert after.status_code == 200, after.text
    assert after.json().get("authenticated") is True
    assert after.json().get("operator") == "operator"


def test_cp11_unauthorized_user_still_denied_admin() -> None:
    _login(other_client, "viewer")
    denied = other_client.get("/admin/system")
    assert denied.status_code == 403, denied.text


def test_cp11_last_admin_demotion_rejected_without_session_revoke() -> None:
    """last_admin guard fails closed before session invalidation."""
    snapshot = operator_store.snapshot()
    try:
        operator_store._operators.clear()
        operator_store._operators["soloadmin"] = {"role": Role.ADMINISTRATOR.value}
        with pytest.raises(ValueError, match="last_admin"):
            operator_store.set_role("soloadmin", Role.VIEWER.value, db=None)
        # Guard tripped before mutation; role must remain Administrator.
        assert operator_store.get("soloadmin")["role"] == Role.ADMINISTRATOR.value
    finally:
        operator_store.hydrate((name, data["role"]) for name, data in snapshot.items())


def test_cp11_tenant_workspace_isolation_still_holds() -> None:
    _login(other_client, "operator")
    ok = other_client.get("/api/v1/auth/session")
    assert ok.status_code == 200, ok.text
    assert ok.json().get("authenticated") is True
    denied = other_client.get(
        "/api/v1/network/partnerships", params={"organization_id": WEST_ORG}
    )
    assert denied.status_code == 403, denied.text
