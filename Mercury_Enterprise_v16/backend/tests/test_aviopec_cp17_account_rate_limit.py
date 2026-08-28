from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.security.rate_limit import login_account_key, rate_limiter


def test_account_limiter_blocks_rotating_source_ips() -> None:
    previous = settings.rate_limit_login_per_minute
    object.__setattr__(settings, "rate_limit_login_per_minute", 2)
    rate_limiter.reset()
    clients = [
        TestClient(app, client=(f"198.51.100.{index}", 50000 + index))
        for index in range(1, 4)
    ]
    try:
        responses = [
            client.post(
                "/api/v1/auth/login",
                json={"operator": "target-account", "password": "wrong-password"},
            )
            for client in clients
        ]
        assert [response.status_code for response in responses] == [401, 401, 429]
        assert responses[-1].json() == {
            "detail": "Rate limit exceeded",
            "retry_after_seconds": 60,
        }
        assert responses[-1].headers["Retry-After"] == "60"
    finally:
        for client in clients:
            client.close()
        object.__setattr__(settings, "rate_limit_login_per_minute", previous)
        rate_limiter.reset()


def test_account_limiter_does_not_merge_distinct_usernames() -> None:
    previous = settings.rate_limit_login_per_minute
    object.__setattr__(settings, "rate_limit_login_per_minute", 1)
    rate_limiter.reset()
    clients = [
        TestClient(app, client=("198.51.100.10", 50010)),
        TestClient(app, client=("198.51.100.11", 50011)),
    ]
    try:
        first = clients[0].post(
            "/api/v1/auth/login",
            json={"operator": "first-account", "password": "wrong-password"},
        )
        second = clients[1].post(
            "/api/v1/auth/login",
            json={"operator": "second-account", "password": "wrong-password"},
        )
        assert first.status_code == 401
        assert second.status_code == 401
    finally:
        for client in clients:
            client.close()
        object.__setattr__(settings, "rate_limit_login_per_minute", previous)
        rate_limiter.reset()


def test_account_bucket_key_does_not_disclose_username() -> None:
    key = login_account_key("sensitive.user")
    assert key.startswith("login-account:")
    assert "sensitive.user" not in key
    assert key == login_account_key(" sensitive.user ")
    assert key != login_account_key("Sensitive.User")
