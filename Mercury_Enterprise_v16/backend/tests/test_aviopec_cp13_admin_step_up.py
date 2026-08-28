"""CP13: sensitive platform credential and privilege mutations require step-up."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD


client = TestClient(app)


def _detail_code(response) -> str:
    detail = response.json().get("detail", {})
    return str(detail.get("code", "")) if isinstance(detail, dict) else ""


def _login_with_mfa_satisfied(monkeypatch) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "operator", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    session_id = client.cookies.get(settings.session_cookie_name)
    assert session_id
    session = session_store.get(session_id)
    assert session is not None
    session["mfa_satisfied"] = "true"
    session["step_up_until"] = ""
    session_store.save(session_id, session)
    monkeypatch.setattr("app.security.controlled_actions.interactive_mfa_required", lambda: True)
    return session_id


def _set_step_up(session_id: str, active: bool) -> None:
    session = session_store.get(session_id)
    assert session is not None
    session["step_up_until"] = (
        datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)
        if active
        else ""
    )
    session_store.save(session_id, session)


@pytest.fixture(autouse=True)
def _logout() -> None:
    yield
    client.post("/api/v1/auth/logout")


@pytest.mark.parametrize(
    ("path", "payload", "action"),
    [
        (
            "/api/v1/platform/identity/api-keys",
            {"name": "CP13 denied API key", "scopes": "platform.read"},
            "credential.api_key.manage",
        ),
        (
            "/api/v1/platform/identity/pats",
            {"name": "CP13 denied PAT", "scopes": "platform.read"},
            "credential.pat.manage",
        ),
        (
            "/api/v1/platform/rbac/roles",
            {"code": "cp13.denied.role", "name": "CP13 denied role", "permissions": "platform.read"},
            "rbac.role.create",
        ),
        (
            "/api/v1/platform/rbac/temporary-access",
            {
                "username": "viewer",
                "permissions": "platform.read",
                "reason": "CP13 denied temporary grant",
                "ends_at": (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)).isoformat(),
            },
            "rbac.temporary_access.grant",
        ),
    ],
)
def test_sensitive_platform_grants_require_fresh_step_up(monkeypatch, path, payload, action) -> None:
    _login_with_mfa_satisfied(monkeypatch)

    denied = client.post(path, json=payload)

    assert denied.status_code == 403
    assert _detail_code(denied) == "step_up_required"
    assert denied.json()["detail"]["action"] == action


def test_api_key_create_and_revoke_each_require_step_up(monkeypatch) -> None:
    session_id = _login_with_mfa_satisfied(monkeypatch)
    _set_step_up(session_id, True)
    created = client.post(
        "/api/v1/platform/identity/api-keys",
        json={"name": f"CP13 API {uuid.uuid4().hex[:8]}", "scopes": "platform.read"},
    )
    assert created.status_code == 201, created.text

    _set_step_up(session_id, False)
    denied = client.post(f"/api/v1/platform/identity/api-keys/{created.json()['id']}/revoke")
    assert denied.status_code == 403
    assert _detail_code(denied) == "step_up_required"

    _set_step_up(session_id, True)
    revoked = client.post(f"/api/v1/platform/identity/api-keys/{created.json()['id']}/revoke")
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "revoked"


def test_pat_create_and_revoke_each_require_step_up(monkeypatch) -> None:
    session_id = _login_with_mfa_satisfied(monkeypatch)
    _set_step_up(session_id, True)
    created = client.post(
        "/api/v1/platform/identity/pats",
        json={"name": f"CP13 PAT {uuid.uuid4().hex[:8]}", "scopes": "platform.read"},
    )
    assert created.status_code == 201, created.text

    _set_step_up(session_id, False)
    denied = client.post(f"/api/v1/platform/identity/pats/{created.json()['id']}/revoke")
    assert denied.status_code == 403
    assert _detail_code(denied) == "step_up_required"

    _set_step_up(session_id, True)
    revoked = client.post(f"/api/v1/platform/identity/pats/{created.json()['id']}/revoke")
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "revoked"
