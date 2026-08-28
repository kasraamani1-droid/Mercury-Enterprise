"""Machine API-key authentication (optional alternative to session cookies).

When MERCURY_API_KEY is empty, behavior is unchanged (session-only).
When set, matching X-API-Key or Authorization: Bearer <key> authenticates a
service principal scoped to MERCURY_API_KEY_ORG_ID.

Machine principals never receive Administrator / wildcard access.
"""

from __future__ import annotations

import logging
import os
import secrets
import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import Request

from ..core.config import settings
from .authorization import Role, parse_role

# Reserved login-directory name for machine principals (not a human operator).
MACHINE_OPERATOR = "api-key"
_FORBIDDEN_ROLES = frozenset({"administrator", "admin", "*"})
logger = logging.getLogger("mercury.security.api_key")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def configured_machine_org_id() -> str:
    return (os.getenv("MERCURY_API_KEY_ORG_ID") or "org-aviation-east").strip()


def configured_machine_site_id() -> str:
    return (os.getenv("MERCURY_API_KEY_SITE_ID") or "site-cyul").strip()


def _requested_machine_role() -> str:
    return (os.getenv("MERCURY_API_KEY_ROLE") or "Operator").strip() or "Operator"


def api_key_role_is_forbidden(role: str | None) -> bool:
    raw = (role or "").strip()
    if raw.lower() in _FORBIDDEN_ROLES:
        return True
    return parse_role(raw) == Role.ADMINISTRATOR


def configured_machine_role() -> str:
    """Least-privilege machine role. Administrator / wildcard are never granted."""
    requested = _requested_machine_role()
    if api_key_role_is_forbidden(requested):
        return Role.VIEWER.value
    role = parse_role(requested)
    if role == Role.ADMINISTRATOR:
        return Role.VIEWER.value
    return role.value


def api_key_configured() -> bool:
    return bool((settings.api_key or "").strip())


def extract_api_key(request: Request) -> str | None:
    header = request.headers.get("x-api-key")
    if header and header.strip():
        return header.strip()
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        return token or None
    return None


def api_key_matches(provided: str | None) -> bool:
    expected = (settings.api_key or "").strip()
    if not expected or not provided:
        return False
    if len(provided) != len(expected):
        # Still compare to reduce trivial timing leaks on length (best-effort).
        secrets.compare_digest(provided, provided)
        return False
    return secrets.compare_digest(provided, expected)


def machine_session(
    *,
    organization_id: str | None = None,
    site_id: str | None = None,
    scopes: str = "",
    api_key_id: str = "",
) -> dict[str, datetime | str]:
    now = _utcnow()
    return {
        "operator": MACHINE_OPERATOR,
        "role": configured_machine_role(),
        "organization_id": organization_id or configured_machine_org_id(),
        "site_id": site_id or configured_machine_site_id(),
        "created_at": now,
        "expires_at": now + timedelta(seconds=max(60, settings.session_ttl_seconds)),
        "auth_method": "api_key",
        "api_key_scopes": scopes,
        "api_key_id": api_key_id,
    }


def _resolve_database_api_key(provided: str | None) -> dict[str, datetime | str] | None:
    if not provided or len(provided) < 8:
        return None
    from sqlalchemy import select

    from ..database import SessionLocal
    from ..org.models import OrgSite
    from ..platform.models import PlatformApiKey

    digest = hashlib.sha256(provided.encode("utf-8")).hexdigest()
    db = SessionLocal()
    try:
        candidates = list(
            db.scalars(
                select(PlatformApiKey).where(
                    PlatformApiKey.key_prefix == provided[:8],
                    PlatformApiKey.status == "active",
                )
            ).all()
        )
        row = next((item for item in candidates if secrets.compare_digest(item.key_hash, digest)), None)
        if row is None or (row.expires_at is not None and row.expires_at <= _utcnow()):
            return None
        site = db.scalars(
            select(OrgSite)
            .where(
                OrgSite.organization_id == row.organization_id,
                OrgSite.status == "active",
            )
            .order_by(OrgSite.name)
        ).first()
        if site is None:
            return None
        row.last_used_at = _utcnow()
        db.add(row)
        db.commit()
        return machine_session(
            organization_id=row.organization_id,
            site_id=site.id,
            scopes=row.scopes,
            api_key_id=row.id,
        )
    except Exception:
        db.rollback()
        logger.exception("Database API key authentication failed closed (secret not logged)")
        return None
    finally:
        db.close()


def resolve_api_key_session(request: Request) -> dict[str, datetime | str] | None:
    provided = extract_api_key(request)
    database_session = _resolve_database_api_key(provided)
    if database_session is not None:
        return database_session
    if not api_key_configured():
        return None
    if not api_key_matches(provided):
        if provided:
            logger.warning("API key authentication failed (secret not logged)")
        return None
    if api_key_role_is_forbidden(_requested_machine_role()):
        logger.warning("API key authentication refused privileged machine role (secret not logged)")
        return None
    return machine_session()
