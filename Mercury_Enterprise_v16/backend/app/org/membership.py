"""Operational membership and workspace helpers.

A membership is operational only when status is ACTIVE, dates are in force,
and (if site-scoped) the active site matches. Historical rows stay in the
table after expiry/termination so aviation records remain attributable.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from .models import Membership

MEMBERSHIP_STATUS_ACTIVE = "ACTIVE"
MEMBERSHIP_STATUSES = frozenset(
    {"INVITED", "ACTIVE", "SUSPENDED", "EXPIRED", "TERMINATED", "REVOKED"}
)
MEMBERSHIP_TYPE_EMPLOYEE = "COMPANY_EMPLOYEE"
MEMBERSHIP_TYPES = frozenset(
    {
        "COMPANY_EMPLOYEE",
        "CONTRACTOR",
        "INDIVIDUAL",
        "STUDENT",
        "INSTRUCTOR",
        "CUSTOMER",
        "OEM_USER",
        "SUPPLIER",
        "EXTERNAL_AUDITOR",
        "AVIATION_AUTHORITY",
        "RECRUITER",
        "EMPLOYER",
        "AVIOPEC_SUPPORT",
        "AVIOPEC_PLATFORM_ADMIN",
    }
)
WORKSPACE_KIND_ORGANIZATION = "ORGANIZATION"
WORKSPACE_KINDS = frozenset(
    {"ORGANIZATION", "INDIVIDUAL", "TRAINING", "AUTHORITY", "SUPPORT", "AUDIT_ROOM"}
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def canonical_membership_status(raw: object) -> str:
    text = str(raw or "").strip().upper()
    if text == "PENDING":
        return "INVITED"
    if text in MEMBERSHIP_STATUSES:
        return text
    return text


def is_active_status(raw: object) -> bool:
    return canonical_membership_status(raw) == MEMBERSHIP_STATUS_ACTIVE


def membership_is_operational(row: Membership | None, *, now: datetime | None = None) -> bool:
    if row is None:
        return False
    if not is_active_status(row.status):
        return False
    moment = _naive(now) or _utcnow()
    effective = _naive(getattr(row, "effective_at", None))
    expires = _naive(getattr(row, "expires_at", None))
    if effective is not None and effective > moment:
        return False
    if expires is not None and expires <= moment:
        return False
    return True


def membership_allows_site(row: Membership, site_id: str | None) -> bool:
    scoped = str(getattr(row, "site_id", None) or "").strip()
    if not scoped:
        return True
    if not site_id:
        return True
    return scoped == str(site_id).strip()


def workspace_kind_of(row: Membership | None) -> str:
    raw = str(getattr(row, "workspace_kind", None) or "").strip().upper()
    if raw in WORKSPACE_KINDS:
        return raw
    mtype = str(getattr(row, "membership_type", None) or "").strip().upper()
    if mtype == "INDIVIDUAL":
        return "INDIVIDUAL"
    if mtype in {"STUDENT", "INSTRUCTOR"}:
        return "TRAINING"
    if mtype == "AVIATION_AUTHORITY":
        return "AUTHORITY"
    if mtype == "AVIOPEC_SUPPORT":
        return "SUPPORT"
    return WORKSPACE_KIND_ORGANIZATION


def pick_operational_membership(
    rows: list[Membership],
    *,
    organization_id: str,
    site_id: str | None = None,
) -> Membership | None:
    org = str(organization_id or "").strip()
    matches = [row for row in rows if str(row.organization_id) == org and membership_is_operational(row)]
    if site_id:
        site_ok = [row for row in matches if membership_allows_site(row, site_id)]
        if site_ok:
            return site_ok[0]
        return None
    return matches[0] if matches else None


def deny_inactive_membership(*, membership_status: object, expires_at: object = None) -> None:
    canonical = canonical_membership_status(membership_status)
    if canonical == "INVITED":
        raise HTTPException(status_code=403, detail="Membership is not active")
    if canonical == "SUSPENDED":
        raise HTTPException(status_code=403, detail="Membership is suspended")
    if canonical in {"EXPIRED", "TERMINATED", "REVOKED"}:
        raise HTTPException(status_code=403, detail=f"Membership is {canonical.lower()}")
    if expires_at is not None:
        expires = _naive(expires_at) if isinstance(expires_at, datetime) else None
        if expires is not None and expires <= _utcnow():
            raise HTTPException(status_code=403, detail="Membership is expired")
    raise HTTPException(status_code=403, detail="Membership is not active")


def session_workspace_fields(row: Membership | None, organization_id: str, site_id: str) -> dict[str, Any]:
    return {
        "organization_id": organization_id,
        "site_id": site_id,
        "workspace_kind": workspace_kind_of(row),
        "membership_id": str(row.id) if row is not None else "",
        "membership_type": str(getattr(row, "membership_type", None) or MEMBERSHIP_TYPE_EMPLOYEE),
    }
