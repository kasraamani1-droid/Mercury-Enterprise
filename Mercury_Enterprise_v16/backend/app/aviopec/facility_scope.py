"""Canonical facility authorization boundary for AVIOPEC (Checkpoint 7).

Authoritative operational facility identity is ``org_sites.id``.

Compatibility boundary (do not treat as a second authz root):
- ``platform_facilities`` remains the AEOS/platform building register.
- A platform facility is usable for AVIOPEC authorization **only** when
  ``platform_facilities.site_id`` points at an ``org_sites`` row in the
  **same** organization.
- Unmapped, foreign, unknown, or org-mismatched identifiers fail closed
  (return ``None``). Callers must deny access — never fall back to the
  raw platform facility id as an authorization boundary.

Cross-organization facility access is always denied. Empty/missing
organization or facility context fails closed.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..org.models import OrgSite
from ..platform.models import PlatformFacility


def resolve_org_site_id(db: Session, organization_id: str, facility_id: str | None) -> str | None:
    """Return the canonical ``org_sites.id`` for this organization, or None.

    Resolution order (deterministic):
    1. ``facility_id`` is an ``org_sites.id`` owned by ``organization_id``.
    2. ``facility_id`` is a ``platform_facilities.id`` owned by the same org
       with a mapped ``site_id`` that itself resolves to an org-owned site.

    Fail closed on empty org/facility, unknown ids, foreign org ownership,
    missing ``site_id`` mapping, or mapped site owned by another org.
    """
    target = str(facility_id or "").strip()
    org_id = str(organization_id or "").strip()
    if not target or not org_id:
        return None

    site = db.get(OrgSite, target)
    if site is not None:
        if site.organization_id != org_id:
            return None
        return site.id

    facility = db.get(PlatformFacility, target)
    if facility is None:
        return None
    if facility.organization_id != org_id:
        return None
    mapped = str(facility.site_id or "").strip()
    if not mapped:
        return None
    linked = db.get(OrgSite, mapped)
    if linked is None or linked.organization_id != org_id:
        return None
    return linked.id


def same_canonical_facility(
    db: Session,
    organization_id: str,
    left_facility_id: str | None,
    right_facility_id: str | None,
) -> bool:
    """True when both identifiers resolve to the same org-owned org_sites.id."""
    left = resolve_org_site_id(db, organization_id, left_facility_id)
    right = resolve_org_site_id(db, organization_id, right_facility_id)
    return bool(left and right and left == right)
