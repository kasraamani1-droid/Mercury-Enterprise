"""CP14: the persistent pytest database uses deterministic MFA key material."""

from __future__ import annotations

import os

from app.core.config import settings
from app.security.mfa import decrypt_totp_secret, encrypt_totp_secret
from conftest import TEST_AUTH_PASSWORD


def test_pytest_auth_and_mfa_key_material_is_explicit_and_deterministic() -> None:
    assert settings.auth_password == TEST_AUTH_PASSWORD
    assert settings.cookie_secret == os.environ["COOKIE_SECRET"]
    assert settings.jwt_secret == os.environ["JWT_SECRET"]
    assert "not-for-production" in settings.cookie_secret
    assert "not-for-production" in settings.jwt_secret


def test_totp_cipher_round_trip_uses_pinned_test_key_without_plaintext() -> None:
    secret = b"cp14-deterministic-test-secret"

    cipher = encrypt_totp_secret(secret)

    assert secret.decode("ascii") not in cipher
    assert decrypt_totp_secret(cipher) == secret
