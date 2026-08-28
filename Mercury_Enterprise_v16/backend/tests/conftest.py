import os
import sys
from pathlib import Path

# Must run before importing app (Settings reads env at import time).
TEST_AUTH_PASSWORD = "ci-test-password-not-for-production"
os.environ["MERCURY_AUTH_PASSWORD"] = TEST_AUTH_PASSWORD
# The isolated pytest database persists between runs for speed. Pin the
# test-only MFA key material so ciphertext never depends on host secrets.
os.environ["COOKIE_SECRET"] = "ci-test-cookie-secret-not-for-production-2026"
os.environ["JWT_SECRET"] = "ci-test-jwt-secret-not-for-production-2026"
os.environ.setdefault("MERCURY_ENV", "development")
# Isolate SQLite tests from a running local server that may hold mercury.db.
# PostgreSQL DATABASE_URL is left unchanged. Set MERCURY_TEST_KEEP_DATABASE_URL=1 to skip.
_db_url = os.environ.get("DATABASE_URL", "").strip()
if os.environ.get("MERCURY_TEST_KEEP_DATABASE_URL", "").strip() not in {"1", "true", "yes"}:
    if not _db_url.startswith(("postgresql", "postgres")):
        _test_db = Path(__file__).resolve().parent / "_mercury_pytest.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{_test_db.as_posix()}"
# Do not inherit a host MERCURY_MFA_REQUIRED=true / HTTPS_ENABLED=true from local
# demo investigation. Individual MFA tests re-enable those via monkeypatch.
# Production fail-closed logic is still exercised by those tests.
os.environ["MERCURY_MFA_REQUIRED"] = "false"
os.environ["HTTPS_ENABLED"] = "false"
# Disable app-layer rate limits for the test suite (individual tests re-enable as needed).
os.environ["MERCURY_RATE_LIMIT_LOGIN_PER_MINUTE"] = "0"
os.environ["MERCURY_RATE_LIMIT_API_PER_MINUTE"] = "0"
os.environ.setdefault("MERCURY_METRICS_ENABLED", "true")
os.environ.setdefault("MERCURY_AUDIT_API_ACCESS", "false")
# SQLite cannot hold the request transaction and a second Event Fabric session.
# Production dual-write stays on unless this env is set.
os.environ.setdefault("MERCURY_EVENT_FABRIC_DUAL_WRITE", "0")
# Fast Argon2id parameters for the test suite (production defaults remain OWASP).
os.environ.setdefault("MERCURY_ARGON2_TIME_COST", "1")
os.environ.setdefault("MERCURY_ARGON2_MEMORY_KIB", "8192")
os.environ.setdefault("MERCURY_ARGON2_PARALLELISM", "1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import engine, ensure_schema
from app.main import (
    seed_components,
    seed_demo,
    seed_fleet,
    seed_logistics,
    seed_maintenance,
    seed_organizations,
    seed_personnel,
    seed_planning,
    seed_platform,
    seed_aeos_domains,
    seed_fabric,
    seed_ecosystem,
    seed_network,
    seed_twin,
    seed_plugins,
    seed_event_fabric,
    seed_publications,
    seed_work_orders,
    seed_aviopec_demo,
)

ensure_schema()


def reset_test_mfa_enrollments() -> None:
    """Discard MFA state that may have been encrypted by an older test key."""
    from sqlalchemy import text

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM platform_mfa_enrollments"))


reset_test_mfa_enrollments()
seed_organizations()
seed_fleet()
seed_components()
seed_publications()
seed_personnel()
seed_maintenance()
seed_work_orders()
seed_planning()
seed_logistics()
seed_platform()
seed_aeos_domains()
seed_fabric()
seed_ecosystem()
seed_network()
seed_twin()
seed_plugins()
seed_event_fabric()
seed_aviopec_demo()
seed_demo()


def expire_active_temporary_access() -> None:
    """Revoke active temp grants so PermissionService overlays do not leak across tests."""
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.platform.models import PlatformTemporaryAccess

    db = SessionLocal()
    try:
        rows = list(
            db.scalars(
                select(PlatformTemporaryAccess).where(PlatformTemporaryAccess.status == "active")
            ).all()
        )
        if not rows:
            return
        for row in rows:
            row.status = "revoked"
        db.commit()
    finally:
        db.close()


import pytest


@pytest.fixture(autouse=True)
def _revoke_temp_access_after_test():
    yield
    expire_active_temporary_access()
