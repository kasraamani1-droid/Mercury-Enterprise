"""AVIOPEC Secure Baseline — mandatory MFA and controlled-action step-up."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.database import SessionLocal
from app.findings.constants import DEMO_ORG_ID, DEMO_SITE_ID
from app.models import AuditEvent
from app.platform.models import PlatformMfaEnrollment
from app.security.mfa import (
    TOTP_STEP_SECONDS,
    base32_secret,
    decrypt_totp_secret,
    get_enrollment,
    secret_from_b32,
    totp_code,
    totp_counter,
)
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from test_aviopec_hardening import _create_wx_finding, _prepare_signed_work, _wx_payload, client, login

ADMIN = "/api/v1/aviopec/admin"
AVIOPEC_USERS = {
    "aviopec-admin",
    "aviopec-supervisor",
    "aviopec-tech",
    "aviopec-inspector",
    "aviopec-viewer",
}
_SECRETS: dict[str, dict[str, object]] = {}


class _TotpClock:
    now = time.time()

    @classmethod
    def current(cls) -> float:
        return cls.now

    @classmethod
    def advance(cls, seconds: float = 30) -> None:
        cls.now += seconds


def _ahead_of_persisted_counters() -> None:
    """Keep the frozen TOTP clock ahead of replay-protected counters in the pytest DB."""
    db = SessionLocal()
    try:
        highest = 0
        for row in db.scalars(select(PlatformMfaEnrollment)).all():
            highest = max(
                highest,
                int(row.otp_counter or 0),
                int(getattr(row, "step_up_counter", 0) or 0),
            )
    finally:
        db.close()
    floor = float((highest + 3) * TOTP_STEP_SECONDS)
    if _TotpClock.now < floor:
        _TotpClock.now = floor


@pytest.fixture(autouse=True)
def _sync_totp_clock(monkeypatch):
    _ahead_of_persisted_counters()
    monkeypatch.setattr("app.security.mfa.time.time", _TotpClock.current)


@pytest.fixture
def mfa_on(monkeypatch):
    monkeypatch.setenv("MERCURY_MFA_REQUIRED", "true")
    yield
    client.post("/api/v1/auth/logout")


def _code_of(response):
    detail = response.json().get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    return None


def _pin_demo() -> None:
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text


def _ensure_secret(operator: str) -> None:
    db = SessionLocal()
    try:
        row = get_enrollment(db, operator)
        assert row is not None and (row.totp_cipher or "").strip()
        secret = decrypt_totp_secret(row.totp_cipher)
        login_counter = int(row.otp_counter or 0)
        step_counter = int(getattr(row, "step_up_counter", 0) or 0)
        if operator in _SECRETS:
            _SECRETS[operator]["login"] = max(int(_SECRETS[operator]["login"] or 0), login_counter)
            _SECRETS[operator]["step"] = max(int(_SECRETS[operator]["step"] or 0), step_counter)
        else:
            _SECRETS[operator] = {
                "secret": base32_secret(secret),
                "login": login_counter,
                "step": step_counter,
            }
    finally:
        db.close()


def _next_code(operator: str, kind: str) -> str:
    info = _SECRETS[operator]
    secret = secret_from_b32(str(info["secret"]))
    last = int(info[kind] or 0)
    now = totp_counter()
    if now <= last:
        _TotpClock.advance(30)
        now = totp_counter()
    info[kind] = now
    return totp_code(secret, now)


def login_mfa(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    if body.get("authenticated"):
        if operator in AVIOPEC_USERS:
            _pin_demo()
        return
    assert body.get("mfa_required") is True
    if not body.get("mfa_enrolled"):
        enroll = client.post("/api/v1/auth/mfa/enroll", json={})
        assert enroll.status_code == 200, enroll.text
        secret = enroll.json()["secret"]
        assert "otpauth://" in enroll.json()["otpauth_uri"]
        _SECRETS[operator] = {"secret": secret, "login": 0, "step": 0}
        verify = client.post("/api/v1/auth/mfa/verify", json={"code": _next_code(operator, "login")})
        assert verify.status_code == 200, verify.text
        assert verify.json()["authenticated"] is True
    else:
        _ensure_secret(operator)
        challenge = client.post("/api/v1/auth/mfa/challenge", json={"code": _next_code(operator, "login")})
        assert challenge.status_code == 200, challenge.text
        assert challenge.json()["authenticated"] is True
    if operator in AVIOPEC_USERS:
        _pin_demo()


def step_up(operator: str) -> None:
    _ensure_secret(operator)
    response = client.post("/api/v1/auth/mfa/step-up", json={"code": _next_code(operator, "step")})
    assert response.status_code == 200, response.text
    assert response.json()["step_up_active"] is True


def _session_id() -> str:
    return client.cookies.get(settings.session_cookie_name) or ""


def _prepare_signed_work_mfa() -> tuple[dict, str]:
    login_mfa("aviopec-supervisor")
    finding = _create_wx_finding()
    finding_id = finding["id"]
    work_id = client.get(f"/api/v1/findings/{finding_id}").json()["work_items"][0]["id"]
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
    login_mfa("aviopec-tech")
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
    blocked = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert blocked.status_code == 403, blocked.text
    assert _code_of(blocked) == "step_up_required"
    step_up("aviopec-tech")
    signed = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert signed.status_code == 201, signed.text
    return finding, work_id


def test_existing_aviopec_signoff_still_works_when_mfa_not_required():
    finding, _work_id, _sig = _prepare_signed_work()
    assert finding["id"]


def test_production_interactive_user_requires_mfa(monkeypatch):
    monkeypatch.setattr("app.security.mfa._is_production", lambda _env: True)
    monkeypatch.setenv("MERCURY_MFA_REQUIRED", "false")
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["authenticated"] is False
    assert body["mfa_required"] is True
    denied = client.get("/api/v1/findings")
    assert denied.status_code == 403
    assert _code_of(denied) == "mfa_required"


def test_production_mfa_required_when_variable_unset(monkeypatch):
    monkeypatch.setattr("app.security.mfa._is_production", lambda _env: True)
    monkeypatch.delenv("MERCURY_MFA_REQUIRED", raising=False)
    from app.security.mfa import interactive_mfa_required

    assert interactive_mfa_required() is True
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    assert response.json()["authenticated"] is False
    assert response.json()["mfa_required"] is True


def test_unrecognized_environment_requires_mfa():
    from app.security.mfa import interactive_mfa_required

    previous = settings.environment
    object.__setattr__(settings, "environment", "canary")
    try:
        assert interactive_mfa_required() is True
    finally:
        object.__setattr__(settings, "environment", previous)


def test_https_interactive_user_requires_mfa():
    previous = bool(settings.https_enabled)
    object.__setattr__(settings, "https_enabled", True)
    try:
        response = client.post(
            "/api/v1/auth/login",
            json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
        )
        assert response.status_code == 200, response.text
        assert response.json()["mfa_required"] is True
        assert response.json()["authenticated"] is False
    finally:
        object.__setattr__(settings, "https_enabled", previous)


def test_successful_mfa_authentication(mfa_on):
    login_mfa("aviopec-tech")
    session = client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["authenticated"] is True
    listed = client.get("/api/v1/findings")
    assert listed.status_code == 200


def test_invalid_mfa_rejected(mfa_on):
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
    )
    assert login_resp.json()["authenticated"] is False
    enroll = client.post("/api/v1/auth/mfa/enroll", json={})
    if enroll.status_code == 200:
        _SECRETS["aviopec-tech"] = {"secret": enroll.json()["secret"], "login": 0, "step": 0}
        rejected = client.post("/api/v1/auth/mfa/verify", json={"code": "000000"})
    else:
        rejected = client.post("/api/v1/auth/mfa/challenge", json={"code": "000000"})
    assert rejected.status_code == 401
    denied = client.get("/api/v1/findings")
    assert denied.status_code == 403
    assert _code_of(denied) == "mfa_required"


def test_direct_api_bypass_rejected(mfa_on):
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"operator": "aviopec-tech", "password": TEST_AUTH_PASSWORD},
    )
    assert login_resp.json()["mfa_required"] is True
    finding = client.post("/api/v1/findings", json=_wx_payload())
    assert finding.status_code == 403
    assert _code_of(finding) == "mfa_required"
    login_mfa("aviopec-tech")
    created = _create_wx_finding()
    work_id = client.get(f"/api/v1/findings/{created['id']}").json()["work_items"][0]["id"]
    bypass = client.post(
        f"/api/v1/work-items/{work_id}/sign",
        json={"confirm": True, "mfa_satisfied": True, "step_up": True},
        headers={"X-MFA-Satisfied": "true", "X-Step-Up": "true"},
    )
    assert bypass.status_code == 403
    assert _code_of(bypass) == "step_up_required"


def test_step_up_required_for_each_controlled_action(mfa_on):
    finding, work_id = _prepare_signed_work_mfa()
    inspection_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    login_mfa("aviopec-inspector")
    accept = client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True})
    assert accept.status_code == 403
    assert _code_of(accept) == "step_up_required"
    reject = client.post(
        f"/api/v1/inspections/{inspection_id}/reject",
        json={"confirm": True, "rejection_reason": "needs rework"},
    )
    assert reject.status_code == 403
    assert _code_of(reject) == "step_up_required"
    login_mfa("aviopec-admin")
    preview = client.post(
        f"{ADMIN}/numbering/preview",
        json={"prefix": "AVP", "type_token": "CL35", "year": 2026, "sequence": 1284, "sequence_length": 6},
    )
    assert preview.status_code == 200, preview.text
    numbering = client.patch(
        f"{ADMIN}/numbering",
        json={"change_reason": "mfa checkpoint numbering", "active": True},
    )
    assert numbering.status_code == 403
    assert _code_of(numbering) == "step_up_required"
    policy = client.patch(
        f"{ADMIN}/inspection-policy",
        json={"independent_inspection_required": True, "change_reason": "mfa checkpoint policy"},
    )
    assert policy.status_code == 403
    assert _code_of(policy) == "step_up_required"
    login_mfa("aviopec-supervisor")
    grant = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json={"auth_type": "stamp", "status": "active", "notes": "mfa checkpoint grant"},
    )
    assert grant.status_code == 403
    assert _code_of(grant) == "step_up_required"
    _ = work_id


def test_valid_step_up_permits_authorized_actions(mfa_on):
    finding, _work_id = _prepare_signed_work_mfa()
    inspection_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    login_mfa("aviopec-inspector")
    step_up("aviopec-inspector")
    accepted = client.post(f"/api/v1/inspections/{inspection_id}/accept", json={"confirm": True})
    assert accepted.status_code == 200, accepted.text
    login_mfa("aviopec-admin")
    step_up("aviopec-admin")
    numbering = client.patch(
        f"{ADMIN}/numbering",
        json={"change_reason": "mfa checkpoint numbering allow", "active": True},
    )
    assert numbering.status_code == 200, numbering.text
    policy = client.patch(
        f"{ADMIN}/inspection-policy",
        json={"independent_inspection_required": True, "change_reason": "mfa checkpoint policy allow"},
    )
    assert policy.status_code == 200, policy.text
    login_mfa("aviopec-supervisor")
    step_up("aviopec-supervisor")
    grant = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json={"auth_type": "inspector", "status": "inactive", "notes": "mfa checkpoint grant allow"},
    )
    assert grant.status_code == 201, grant.text


def test_reject_with_valid_step_up(mfa_on):
    finding, _work_id = _prepare_signed_work_mfa()
    inspection_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    login_mfa("aviopec-inspector")
    step_up("aviopec-inspector")
    rejected = client.post(
        f"/api/v1/inspections/{inspection_id}/reject",
        json={"confirm": True, "rejection_reason": "rework the MFD load"},
    )
    assert rejected.status_code == 200, rejected.text


def test_expired_and_invalid_step_up_rejected(mfa_on):
    login_mfa("aviopec-tech")
    created = _create_wx_finding()
    work_id = client.get(f"/api/v1/findings/{created['id']}").json()["work_items"][0]["id"]
    invalid = client.post("/api/v1/auth/mfa/step-up", json={"code": "000000"})
    assert invalid.status_code == 401
    still = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert still.status_code == 403
    assert _code_of(still) == "step_up_required"
    step_up("aviopec-tech")
    record = session_store.get(_session_id())
    assert record is not None
    record["step_up_until"] = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=10)
    session_store.save(_session_id(), record)
    expired = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert expired.status_code == 403
    assert _code_of(expired) == "step_up_required"


def test_unauthorized_user_remains_unauthorized_after_step_up(mfa_on):
    finding, work_id = _prepare_signed_work_mfa()
    login_mfa("aviopec-inspector")
    step_up("aviopec-inspector")
    denied = client.post(f"/api/v1/work-items/{work_id}/sign", json={"confirm": True})
    assert denied.status_code == 403
    assert _code_of(denied) != "step_up_required"
    login_mfa("aviopec-tech")
    step_up("aviopec-tech")
    inspection_id = client.get(f"/api/v1/findings/{finding['id']}").json()["inspections"][0]["id"]
    accept = client.post(
        f"/api/v1/inspections/{inspection_id}/accept",
        json={"confirm": True},
    )
    assert accept.status_code == 403
    assert _code_of(accept) != "step_up_required"


def test_tenant_isolation_still_enforced_with_mfa(mfa_on):
    finding, _work_id = _prepare_signed_work_mfa()
    login_mfa("operator")
    step_up("operator")
    assert client.get(f"/api/v1/findings/{finding['id']}").status_code == 404
    assert client.post(f"/api/v1/work-items/{_work_id}/sign", json={"confirm": True}).status_code == 404


def test_organization_site_scope_still_enforced_with_mfa(mfa_on):
    login_mfa("aviopec-admin")
    step_up("aviopec-admin")
    foreign = client.patch(
        f"{ADMIN}/numbering",
        params={"organization_id": "org-aviation-east"},
        json={"change_reason": "cross tenant numbering", "active": True},
    )
    assert foreign.status_code == 404
    login_mfa("aviopec-tech")
    payload = _wx_payload()
    payload["facility_id"] = "site-cyul"
    created = client.post("/api/v1/findings", json=payload)
    assert created.status_code == 404


def test_audit_events_omit_secrets(mfa_on):
    login_mfa("aviopec-tech")
    secret = str(_SECRETS["aviopec-tech"]["secret"])
    code = _next_code("aviopec-tech", "step")
    client.post("/api/v1/auth/mfa/step-up", json={"code": "000000"})
    client.post("/api/v1/auth/mfa/step-up", json={"code": code})
    db = SessionLocal()
    try:
        rows = list(
            db.scalars(
                select(AuditEvent)
                .where(AuditEvent.actor == "aviopec-tech")
                .where(AuditEvent.action.in_(["auth.mfa.enroll", "auth.mfa.verify", "auth.mfa.challenge", "auth.mfa.step_up"]))
            )
        )
        assert rows
        blob = " ".join(f"{row.action} {row.details} {row.target_id}" for row in rows)
        assert secret not in blob
        assert "otpauth://" not in blob
        assert "000000" not in blob
        assert code not in blob
        assert "totp_cipher" not in blob.lower()
        assert any(row.action == "auth.mfa.step_up" and row.outcome == "failure" for row in rows)
        assert any(row.action == "auth.mfa.step_up" and row.outcome == "success" for row in rows)
        assert any(row.action in {"auth.mfa.verify", "auth.mfa.challenge"} and row.outcome == "success" for row in rows)
    finally:
        db.close()


def test_normal_non_controlled_operation_after_mfa(mfa_on):
    login_mfa("aviopec-tech")
    created = client.post("/api/v1/findings", json=_wx_payload())
    assert created.status_code == 201, created.text
    work_id = client.get(f"/api/v1/findings/{created.json()['id']}").json()["work_items"][0]["id"]
    started = client.post(f"/api/v1/work-items/{work_id}/start", json={})
    assert started.status_code == 200, started.text
