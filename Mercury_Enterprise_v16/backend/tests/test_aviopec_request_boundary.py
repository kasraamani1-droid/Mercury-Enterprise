"""Checkpoint 4 — trusted-proxy rate limits, CSRF origin, SameSite=None/Secure."""

from __future__ import annotations

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.config import Settings, parse_rate_limit_value, settings
from app.main import app
from app.security.client_ip import resolve_client_ip
from app.security.csrf import csrf_blocked, origin_is_allowed
from app.security.rate_limit import SlidingWindowRateLimiter, classify_rate_limit_path, client_key, rate_limiter

client = TestClient(app)
CORS = ["http://localhost:3000", "http://127.0.0.1:3000"]
TRUSTED_ORIGIN = "https://trusted.example"


def _logout() -> None:
    client.post("/api/v1/auth/logout")


def _login() -> None:
    _logout()
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "operator", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text


def _request(
    method: str,
    path: str,
    *,
    origin: str | None = None,
    referer: str | None = None,
    cookie: str | None = None,
    authorization: str | None = None,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if origin:
        headers.append((b"origin", origin.encode("utf-8")))
    if referer:
        headers.append((b"referer", referer.encode("utf-8")))
    if cookie:
        headers.append((b"cookie", cookie.encode("utf-8")))
    if authorization:
        headers.append((b"authorization", authorization.encode("utf-8")))
    if extra_headers:
        headers.extend(extra_headers)
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": headers,
            "query_string": b"",
        }
    )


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
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        object.__setattr__(probe, key, value)
    return probe


# --- Trusted proxy ---


def test_direct_client_spoofed_xff_cannot_change_identity() -> None:
    peer = "203.0.113.50"
    spoofed = resolve_client_ip(
        peer,
        x_forwarded_for="198.51.100.1, 198.51.100.2",
        trusted_proxies=[],
    )
    assert spoofed == peer
    assert client_key(peer, "8.8.8.8") == peer


def test_trusted_proxy_uses_forwarded_client_address() -> None:
    assert (
        resolve_client_ip(
            "10.0.0.1",
            x_forwarded_for="203.0.113.10",
            trusted_proxies=["10.0.0.1"],
        )
        == "203.0.113.10"
    )
    assert (
        resolve_client_ip(
            "10.0.0.1",
            x_forwarded_for="",
            forwarded='for=203.0.113.11;proto=https',
            trusted_proxies=["10.0.0.1/32"],
        )
        == "203.0.113.11"
    )


def test_untrusted_proxy_headers_are_ignored() -> None:
    assert (
        resolve_client_ip(
            "203.0.113.9",
            x_forwarded_for="1.2.3.4",
            x_real_ip="8.8.8.8",
            trusted_proxies=["10.0.0.1"],
        )
        == "203.0.113.9"
    )


def test_malformed_forwarded_address_is_ignored() -> None:
    assert (
        resolve_client_ip(
            "10.0.0.1",
            x_forwarded_for="not-an-ip",
            trusted_proxies=["10.0.0.1"],
        )
        == "10.0.0.1"
    )
    assert (
        resolve_client_ip(
            "10.0.0.1",
            x_forwarded_for="not-an-ip, 203.0.113.12",
            trusted_proxies=["10.0.0.1"],
        )
        == "203.0.113.12"
    )


def test_proxy_chain_uses_right_to_left_untrusted_hop() -> None:
    # Leftmost 198.51.100.1 is a spoof injected by the real client 203.0.113.10.
    chosen = resolve_client_ip(
        "10.0.0.1",
        x_forwarded_for="198.51.100.1, 203.0.113.10, 10.0.0.2",
        trusted_proxies=["10.0.0.0/8"],
    )
    assert chosen == "203.0.113.10"
    ipv6 = resolve_client_ip(
        "2001:db8::1",
        x_forwarded_for="2001:db8::cafe",
        trusted_proxies=["2001:db8::1"],
    )
    assert ipv6 == "2001:db8::cafe"


def test_spoofed_xff_does_not_split_login_rate_limit_bucket() -> None:
    rate_limiter.reset()
    previous = settings.rate_limit_login_per_minute
    object.__setattr__(settings, "rate_limit_login_per_minute", 2)
    try:
        codes = []
        for index in range(5):
            response = client.post(
                "/api/v1/auth/login",
                json={"operator": "operator", "password": "wrong-password"},
                headers={"X-Forwarded-For": f"198.51.100.{index}"},
            )
            codes.append(response.status_code)
        assert 429 in codes
    finally:
        object.__setattr__(settings, "rate_limit_login_per_minute", previous)
        rate_limiter.reset()


# --- Rate limit ---


def test_production_refuses_zero_or_disabled_rate_limits() -> None:
    probe = _production_probe(rate_limit_login_per_minute=0, rate_limit_api_per_minute=300)
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected RuntimeError for disabled login rate limit")
    except RuntimeError as exc:
        assert "RATE_LIMIT" in str(exc)
    assert parse_rate_limit_value("unlimited", 10) == 0
    assert parse_rate_limit_value("disabled", 10) == 0
    assert parse_rate_limit_value("false", 10) == 0


def test_valid_production_rate_limit_accepted_and_enforced() -> None:
    Settings.validate_for_startup(_production_probe())
    limiter = SlidingWindowRateLimiter()
    assert limiter.allow("cp4-valid", 2) is True
    assert limiter.allow("cp4-valid", 2) is True
    assert limiter.allow("cp4-valid", 2) is False


def test_mfa_and_step_up_remain_on_login_rate_limit_bucket() -> None:
    assert classify_rate_limit_path("/api/v1/auth/login") == "login"
    assert classify_rate_limit_path("/api/v1/auth/mfa/verify") == "login"
    assert classify_rate_limit_path("/api/v1/auth/mfa/challenge") == "login"
    assert classify_rate_limit_path("/api/v1/auth/mfa/step-up") == "login"


# --- CSRF ---


def test_cookie_post_with_valid_origin_succeeds() -> None:
    _login()
    response = client.post("/api/v1/auth/logout", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200, response.text


def test_cookie_post_with_foreign_origin_rejected() -> None:
    _login()
    response = client.post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert "csrf" in response.json()["detail"].lower()
    _logout()


def test_put_patch_delete_receive_csrf_protection() -> None:
    _login()
    headers = {"Origin": "https://evil.example"}
    assert client.put("/api/v1/auth/session", headers=headers).status_code == 403
    assert client.patch("/api/v1/auth/session", headers=headers).status_code == 403
    assert client.delete("/api/v1/auth/session", headers=headers).status_code == 403
    get_ok = client.get("/api/v1/auth/session", headers=headers)
    assert get_ok.status_code == 200
    _logout()


def test_origin_comparison_is_exact_scheme_host_port() -> None:
    allowed = [TRUSTED_ORIGIN]
    assert origin_is_allowed(TRUSTED_ORIGIN, cors_origins=allowed) is True
    assert origin_is_allowed("https://trusted.example:443", cors_origins=allowed) is True
    assert origin_is_allowed("https://trusted.example.attacker.com", cors_origins=allowed) is False
    assert origin_is_allowed("https://attacker.com?trusted.example", cors_origins=allowed) is False
    assert origin_is_allowed("https://trusted.example:444", cors_origins=allowed) is False
    assert origin_is_allowed("http://trusted.example", cors_origins=allowed) is False


def test_missing_origin_with_cookie_rejected_in_production() -> None:
    request = _request("POST", "/api/v1/findings", cookie="mercury_session=abc")
    assert csrf_blocked(request, cors_origins=CORS, require_origin_when_cookie=True) is True
    referer_ok = _request(
        "POST",
        "/api/v1/findings",
        cookie="mercury_session=abc",
        referer="http://localhost:3000/ops",
    )
    assert csrf_blocked(referer_ok, cors_origins=CORS, require_origin_when_cookie=True) is False
    missing_dev = _request("POST", "/api/v1/findings", cookie="mercury_session=abc")
    assert csrf_blocked(missing_dev, cors_origins=CORS, require_origin_when_cookie=False) is False


def test_cookieless_api_key_is_exempt_from_csrf_origin() -> None:
    previous = settings.api_key
    object.__setattr__(settings, "api_key", "checkpoint4-machine-key")
    try:
        bearer = _request(
            "POST",
            "/api/v1/findings",
            origin="https://evil.example",
            authorization="Bearer checkpoint4-machine-key",
        )
        assert csrf_blocked(bearer, cors_origins=CORS, require_origin_when_cookie=True) is False
        both = _request(
            "POST",
            "/api/v1/findings",
            origin="https://evil.example",
            cookie="mercury_session=abc",
            authorization="Bearer checkpoint4-machine-key",
        )
        assert csrf_blocked(both, cors_origins=CORS, require_origin_when_cookie=True) is True
    finally:
        object.__setattr__(settings, "api_key", previous)


# --- Cookies ---


def test_samesite_none_without_secure_is_refused() -> None:
    probe = Settings.__new__(Settings)
    for key, value in {
        "environment": "development",
        "auth_password": "ci-test-password-not-for-production",
        "session_cookie_samesite": "none",
        "session_cookie_secure": False,
        "https_enabled": False,
        "cors_origins": CORS,
        "seed_demo_data": False,
        "require_oidc": False,
        "auth_mode": "password",
        "oidc_is_configured": False,
        "redis_required": False,
        "rate_limit_login_per_minute": 10,
        "rate_limit_api_per_minute": 300,
    }.items():
        object.__setattr__(probe, key, value)
    try:
        Settings.validate_for_startup(probe)
        raise AssertionError("expected RuntimeError for SameSite=None without Secure")
    except RuntimeError as exc:
        assert "samesite" in str(exc).lower()
        assert "secure" in str(exc).lower()


def test_samesite_none_with_secure_is_accepted() -> None:
    probe = Settings.__new__(Settings)
    for key, value in {
        "environment": "development",
        "auth_password": "ci-test-password-not-for-production",
        "session_cookie_samesite": "none",
        "session_cookie_secure": True,
        "https_enabled": False,
        "cors_origins": CORS,
        "seed_demo_data": False,
        "require_oidc": False,
        "auth_mode": "password",
        "oidc_is_configured": False,
        "redis_required": False,
        "rate_limit_login_per_minute": 10,
        "rate_limit_api_per_minute": 300,
    }.items():
        object.__setattr__(probe, key, value)
    Settings.validate_for_startup(probe)


def test_existing_login_session_cookie_flags_remain() -> None:
    _logout()
    response = client.post(
        "/api/v1/auth/login",
        json={"operator": "operator", "password": TEST_AUTH_PASSWORD},
    )
    assert response.status_code == 200
    cookie = (response.headers.get("set-cookie") or "").lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    _logout()
