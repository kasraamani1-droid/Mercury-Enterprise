"""Checkpoint 5 — production/internet-edge hardening."""

from __future__ import annotations

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.config import (
    Settings,
    environment_is_development,
    environment_is_hardened,
    environment_is_production,
    normalize_environment,
    public_documentation_enabled,
    public_metrics_enabled,
    redact_redis_url,
    settings,
)
from app.main import app
from app.security.api_key import MACHINE_OPERATOR, configured_machine_role, resolve_api_key_session
from app.security.authorization import Role, has_permissions
from app.security.csrf import csrf_blocked
from app.security.rate_limit import CompositeRateLimiter, RateLimitStoreUnavailable

client = TestClient(app)
CORS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def _production_probe(**overrides) -> Settings:
    probe = Settings.__new__(Settings)
    defaults = {
        "environment": "production",
        "auth_password": "production-grade-password",
        "session_cookie_secure": True,
        "session_cookie_samesite": "lax",
        "https_enabled": False,
        "jwt_secret": "j" * 32,
        "cookie_secret": "c" * 32,
        "domain": "mercury.example.com",
        "letsencrypt_email": "ops@example.com",
        "require_oidc": False,
        "auth_mode": "password",
        "oidc_is_configured": False,
        "seed_demo_data": False,
        "cors_origins": ["https://mercury.example.com"],
        "csrf_origins": ["https://mercury.example.com"],
        "trusted_proxies": [],
        "redis_required": True,
        "redis_url": "redis://127.0.0.1:6379/0",
        "rate_limit_login_per_minute": 10,
        "rate_limit_api_per_minute": 300,
        "mfa_explicitly_disabled": False,
        "api_key": "",
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        object.__setattr__(probe, key, value)
    return probe


def _request(
    method: str,
    path: str,
    *,
    origin: str | None = None,
    cookie: str | None = None,
    authorization: str | None = None,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if origin:
        headers.append((b"origin", origin.encode("utf-8")))
    if cookie:
        headers.append((b"cookie", cookie.encode("utf-8")))
    if authorization:
        headers.append((b"authorization", authorization.encode("utf-8")))
    if extra_headers:
        headers.extend(extra_headers)
    return Request({"type": "http", "method": method, "path": path, "headers": headers, "query_string": b""})


def test_environment_classification_is_canonical() -> None:
    assert normalize_environment(" Production ") == "production"
    assert environment_is_production("PROD") is True
    assert environment_is_development("testing") is True
    assert environment_is_hardened("staging", False) is True
    assert environment_is_hardened("canary", False) is True
    assert environment_is_hardened("", False) is True
    assert environment_is_hardened("development", False) is False
    assert environment_is_hardened("development", True) is True
    assert public_documentation_enabled("production") is False
    assert public_metrics_enabled("production") is False
    assert public_documentation_enabled("development") is True


def test_production_cannot_start_with_mfa_disabled() -> None:
    probe = _production_probe(mfa_explicitly_disabled=True)
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected RuntimeError for disabled MFA")
    except RuntimeError as exc:
        assert "MFA" in str(exc)
        assert "production-grade-password" not in str(exc)


def test_production_starts_when_mfa_is_not_disabled() -> None:
    Settings.validate_for_startup(_production_probe())


def test_development_startup_remains_usable() -> None:
    probe = Settings.__new__(Settings)
    for key, value in {
        "environment": "development",
        "auth_password": "ci-test-password-not-for-production",
        "session_cookie_secure": False,
        "https_enabled": False,
        "cors_origins": CORS,
        "seed_demo_data": False,
        "require_oidc": False,
        "auth_mode": "password",
        "oidc_is_configured": False,
        "redis_required": False,
        "redis_url": "",
        "rate_limit_login_per_minute": 10,
        "rate_limit_api_per_minute": 300,
        "mfa_explicitly_disabled": True,
    }.items():
        object.__setattr__(probe, key, value)
    Settings.validate_for_startup(probe)


def test_production_docs_and_openapi_are_not_public(monkeypatch) -> None:
    previous = settings.environment
    object.__setattr__(settings, "environment", "production")
    try:
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404
    finally:
        object.__setattr__(settings, "environment", previous)


def test_development_docs_remain_available() -> None:
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_production_metrics_are_not_anonymous(monkeypatch) -> None:
    previous = settings.environment
    origin = {"Origin": "http://localhost:3000"}
    object.__setattr__(settings, "environment", "production")
    try:
        assert client.get("/metrics").status_code == 404
        client.post("/api/v1/auth/logout", headers=origin)
        login = client.post(
            "/api/v1/auth/login",
            json={"operator": "admin", "password": TEST_AUTH_PASSWORD},
            headers=origin,
        )
        assert login.status_code == 200, login.text
        assert client.get("/metrics").status_code == 200
        client.post("/api/v1/auth/logout", headers=origin)
        viewer = client.post(
            "/api/v1/auth/login",
            json={"operator": "viewer", "password": TEST_AUTH_PASSWORD},
            headers=origin,
        )
        assert viewer.status_code == 200, viewer.text
        assert client.get("/metrics").status_code == 404
    finally:
        client.post("/api/v1/auth/logout", headers=origin)
        object.__setattr__(settings, "environment", previous)


def test_production_refuses_in_memory_rate_limit_fallback() -> None:
    probe = _production_probe(redis_required=False, redis_url="")
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected RuntimeError for in-memory Redis fallback")
    except RuntimeError as exc:
        assert "REDIS" in str(exc).upper()

    previous_required = settings.redis_required
    previous_url = settings.redis_url
    object.__setattr__(settings, "redis_required", True)
    object.__setattr__(settings, "redis_url", "")
    limiter = CompositeRateLimiter()
    try:
        limiter.allow("cp5-memory", 10)
        raise AssertionError("expected RateLimitStoreUnavailable")
    except RateLimitStoreUnavailable:
        pass
    finally:
        object.__setattr__(settings, "redis_required", previous_required)
        object.__setattr__(settings, "redis_url", previous_url)


def test_invalid_api_keys_fail_closed() -> None:
    previous = settings.api_key
    object.__setattr__(settings, "api_key", "checkpoint5-machine-key-value-32chars")
    try:
        client.post("/api/v1/auth/logout")
        denied = client.get("/api/v1/fleet/aircraft")
        assert denied.status_code == 401
        wrong = client.get("/api/v1/fleet/aircraft", headers={"X-API-Key": "wrong-key"})
        assert wrong.status_code == 401
        assert "API key" in wrong.json()["detail"]
        assert "checkpoint5-machine-key-value-32chars" not in wrong.text
        ok = client.get(
            "/api/v1/fleet/aircraft",
            headers={"X-API-Key": "checkpoint5-machine-key-value-32chars"},
        )
        assert ok.status_code == 200
    finally:
        object.__setattr__(settings, "api_key", previous)
        client.post("/api/v1/auth/logout")


def test_api_key_cannot_obtain_administrator_wildcard(monkeypatch) -> None:
    previous = settings.api_key
    object.__setattr__(settings, "api_key", "checkpoint5-machine-key-value-32chars")
    monkeypatch.setenv("MERCURY_API_KEY_ROLE", "Administrator")
    try:
        client.post("/api/v1/auth/logout")
        response = client.get(
            "/api/v1/fleet/aircraft",
            headers={"X-API-Key": "checkpoint5-machine-key-value-32chars"},
        )
        assert response.status_code == 401
        assert configured_machine_role() == Role.VIEWER.value
        assert has_permissions(configured_machine_role(), ("admin.system",)) is False
        probe = _production_probe(
            api_key="checkpoint5-machine-key-value-32chars!!",
            api_key_role="Administrator",
            api_key_org_id="org-aviation-east",
        )
        try:
            Settings.validate_for_startup(probe)
            raise AssertionError("expected RuntimeError for Administrator API key role")
        except RuntimeError as exc:
            assert "API_KEY_ROLE" in str(exc) or "Administrator" in str(exc)
    finally:
        object.__setattr__(settings, "api_key", previous)


def test_api_key_identity_is_not_a_cookie_session() -> None:
    previous = settings.api_key
    object.__setattr__(settings, "api_key", "checkpoint5-machine-key-value-32chars")
    try:
        request = _request(
            "GET",
            "/api/v1/fleet/aircraft",
            extra_headers=[(b"x-api-key", b"checkpoint5-machine-key-value-32chars")],
        )
        session = resolve_api_key_session(request)
        assert session is not None
        assert session["auth_method"] == "api_key"
        assert session["operator"] == MACHINE_OPERATOR
        assert session["role"] != Role.ADMINISTRATOR.value
        cookie = _request(
            "GET",
            "/api/v1/fleet/aircraft",
            cookie="mercury_session=abc",
            extra_headers=[(b"x-api-key", b"checkpoint5-machine-key-value-32chars")],
        )
        # Cookie presence is the interactive CSRF target; API-key resolver still returns a machine session,
        # but require_session prefers the cookie when it is valid.
        assert resolve_api_key_session(cookie) is not None
        assert resolve_api_key_session(cookie)["operator"] == MACHINE_OPERATOR
    finally:
        object.__setattr__(settings, "api_key", previous)


def test_fake_authorization_header_cannot_bypass_csrf() -> None:
    previous = settings.api_key
    object.__setattr__(settings, "api_key", "checkpoint5-machine-key-value-32chars")
    try:
        fake = _request(
            "POST",
            "/api/v1/findings",
            origin="https://evil.example",
            cookie="mercury_session=abc",
            authorization="Bearer totally-fake",
        )
        assert csrf_blocked(fake, cors_origins=CORS, require_origin_when_cookie=True) is True
        both = _request(
            "POST",
            "/api/v1/findings",
            origin="https://evil.example",
            cookie="mercury_session=abc",
            authorization="Bearer checkpoint5-machine-key-value-32chars",
        )
        assert csrf_blocked(both, cors_origins=CORS, require_origin_when_cookie=True) is True
        header_only = _request(
            "POST",
            "/api/v1/findings",
            origin="https://evil.example",
            extra_headers=[(b"x-api-key", b"wrong-key")],
        )
        assert csrf_blocked(header_only, cors_origins=CORS, require_origin_when_cookie=True) is True
    finally:
        object.__setattr__(settings, "api_key", previous)


def test_redis_and_mfa_errors_do_not_expose_secrets() -> None:
    probe = _production_probe(mfa_explicitly_disabled=True, redis_url="redis://:super-secret-pass@127.0.0.1:6379/0")
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected MFA startup failure")
    except RuntimeError as exc:
        text = str(exc)
        assert "super-secret-pass" not in text
        assert "production-grade-password" not in text
    assert "super-secret-pass" not in redact_redis_url("redis://:super-secret-pass@127.0.0.1:6379/0")


def test_production_demo_api_key_is_refused() -> None:
    probe = _production_probe(api_key="changeme", api_key_org_id="org-aviation-east")
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected forbidden API key")
    except RuntimeError as exc:
        assert "API_KEY" in str(exc)
        assert "changeme" not in str(exc)
